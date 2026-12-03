"""ATM 待付款雲端排程（order-system 直接跑，N/O 一律 清潔／服務費用）。"""
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

from memo_system import atm, memo
from shared import atm_unpaid_schedule as sched

WORKFLOW = Path(__file__).parent / ".github" / "workflows" / "atm-unpaid-schedule.yml"


def test_run_uses_prod_and_hides_customer_details(capsys):
    def fake_sync(date_until):
        print("  - LC00999999 王小明 $4800")  # 逐筆訊息不能進公開的 Actions 紀錄
        return {"台北": {"pasted": 2, "skipped_duplicates": 5, "status_check": {"flagged": 1},
                         "normalized": {"no_filled": 3}},
                "台中": {"pasted": 0, "skipped_duplicates": 1}}

    logged = []
    with patch.object(memo, "set_env") as set_env, \
            patch.object(atm, "run_scheduled_unpaid_sync", side_effect=fake_sync) as sync, \
            patch.object(sched, "_log", lambda *a: logged.append(a)):
        assert sched.run("prod", "2026-12-03") == 0
    set_env.assert_called_once_with("prod")
    sync.assert_called_once_with(date_until="2026-12-03")
    out = capsys.readouterr().out
    assert "王小明" not in out and "LC00999999" not in out
    assert "台北：新增 2 筆、略過重複 5 筆、已取消標記 1 筆、N/O 補值 3 列" in out
    assert "台中：新增 0 筆" in out
    status, message = logged[0]
    assert status == "成功" and "LC00999999" in message  # 明細只進私人執行 Log


def test_run_failure_returns_1(capsys):
    logged = []
    with patch.object(memo, "set_env"), \
            patch.object(atm, "run_scheduled_unpaid_sync", side_effect=RuntimeError("台北：登入失敗")), \
            patch.object(sched, "_log", lambda *a: logged.append(a)):
        assert sched.run("prod", "2026-12-03") == 1
    assert "登入失敗" in capsys.readouterr().out
    assert logged[0][0] == "失敗"


def test_main_blank_date_means_today():
    with patch.object(sched, "run", return_value=0) as run:
        assert sched.main(["--env", "prod", "--date", ""]) == 0
    run.assert_called_once_with("prod", None)


def test_workflow_runs_order_system_module_with_secrets():
    wf = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    inputs = wf[True]["workflow_dispatch"]["inputs"]  # PyYAML 把 on 讀成 True
    assert "scheduled_slot" in inputs  # Cloud Schedule Router 派送時會帶
    step = wf["jobs"]["sync"]["steps"][-1]
    assert "shared.atm_unpaid_schedule" in step["run"]
    for key in ("GOOGLE_SERVICE_ACCOUNT_JSON", "TAIPEI_EMAIL", "TAIPEI_PASSWORD",
                "TAICHUNG_EMAIL", "TAICHUNG_PASSWORD"):
        assert key in step["env"]


def test_new_unpaid_rows_fill_n_and_o():
    """排程貼上的新列：I:O 一次寫入，N＝清潔、O＝服務費用。"""
    ws = Mock()
    ws.get_all_values.return_value = [["日期"] + [""] * 19, ["11/02"] + [""] * 19]
    ws.row_count = 100
    rows = [{"year_month": "2026.12", "order_no": "LC1", "name": "甲", "net_amount": 4800, "last_code": ""}]
    with patch.object(atm, "get_atm_worksheet", return_value=ws), \
            patch.object(atm, "normalize_atm_rows", return_value={"no_filled": 0}):
        result = atm.paste_atm_unpaid_list("台北", rows)
    assert result["pasted"] == 1
    updates = ws.batch_update.call_args.args[0]
    i_to_o = next(u for u in updates if u["range"].startswith("I"))
    assert i_to_o["range"] == "I7:O7"
    assert i_to_o["values"][0][-2:] == ["清潔", "服務費用"]
