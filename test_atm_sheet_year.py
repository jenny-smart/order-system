"""ATM 檔年度：銀行入帳屬於哪一年就用哪一年的 ATM 檔（1 月對帳 12 月入帳寫在前一年度檔）。"""
from datetime import date
from unittest.mock import patch

from memo_system import atm


def _workday_calendar(monkeypatch):
    # 只排除週末，讓測試不依賴辦公日曆
    monkeypatch.setattr(atm, "previous_workday", lambda d: d.fromordinal(d.toordinal() - (3 if d.weekday() == 0 else 1)))


def test_bank_window_years_crosses_new_year(monkeypatch):
    _workday_calendar(monkeypatch)
    assert atm.bank_window_years(date(2027, 1, 4)) == [2026, 2027]   # 週一：12/30 起
    assert atm.bank_window_years(date(2027, 1, 20)) == [2027]
    assert atm.bank_window_years(date(2026, 12, 2)) == [2026]


def test_january_years():
    assert atm.january_years(date(2027, 1, 15)) == [2026, 2027]
    assert atm.january_years(date(2027, 2, 1)) == [2027]


def test_sheet_config_uses_sheet_year():
    calls = []

    def fake_root(cat, area, file_index=0, year=None):
        calls.append((cat, area, file_index, year))
        return f"ID-{year}"

    with patch("year_roots.root_file_id", fake_root):
        assert atm._atm_sheet_config("台北")["spreadsheet_id"] == "ID-None"
        with atm.sheet_year(2026):
            assert atm._atm_sheet_config("台北")["spreadsheet_id"] == "ID-2026"
            assert atm._atm_sheet_config("新竹")["spreadsheet_id"] == "ID-2026"
        assert atm.current_sheet_year() is None
    assert calls[-1] == ("名冊薪資", "新竹", 1, 2026)


def test_auto_match_runs_each_year_when_window_crosses(monkeypatch):
    _workday_calendar(monkeypatch)
    seen = []

    def one(**kw):
        seen.append((atm.current_sheet_year(), kw["row_spec"]))
        return {"success": 1, "matched_rows": [5], "review": [{"列號": 5}], "errors": ["x"]}

    monkeypatch.setattr(atm, "_auto_match_bank_rows_one", one)
    result = atm.auto_match_bank_rows("台北", today=date(2027, 1, 4))
    assert seen == [(2026, ""), (2027, "")]
    assert result["success"] == 2
    assert [r["年度"] for r in result["review"]] == [2026, 2027]
    assert result["errors"] == ["2026 年度檔：x", "2027 年度檔：x"]

    seen.clear()
    atm.auto_match_bank_rows("台北", row_spec="12", today=date(2027, 1, 4))   # 有列號：只跑一次
    atm.auto_match_bank_rows("台北", today=date(2026, 11, 10))                # 不跨年：只跑一次
    with atm.sheet_year(2026):
        atm.auto_match_bank_rows("台北", today=date(2027, 1, 4))             # 已指定年度：只跑一次
    assert seen == [(None, "12"), (None, ""), (2026, "")]


def test_match_and_reconcile_per_year_uses_same_sheet(monkeypatch):
    _workday_calendar(monkeypatch)
    log = []

    class WS:
        def __init__(self, year):
            self.year = year

        def get_all_values(self):
            return []

    monkeypatch.setattr(atm, "auto_match_bank_rows",
                        lambda **kw: log.append(("match", atm.current_sheet_year())) or {"matched_rows": [3]})
    monkeypatch.setattr(atm, "get_atm_worksheet", lambda region: WS(atm.current_sheet_year()))
    monkeypatch.setattr(atm, "rows_ready_for_reconcile", lambda rows: [3])
    monkeypatch.setattr(atm, "process_atm_rows",
                        lambda **kw: log.append(("reconcile", atm.current_sheet_year(), kw["row_spec"])) or {"success": 1})
    item = atm.match_and_reconcile("台北", session=object(), today=date(2027, 1, 4))
    assert log == [("match", 2026), ("reconcile", 2026, "3"), ("match", 2027), ("reconcile", 2027, "3")]
    assert item["reconcile"]["success"] == 2


def test_merge_results():
    merged = atm.merge_results([{"a": 1, "b": [1], "c": {"x": 1}, "d": "s"}, {"a": 2, "b": [2], "c": {"x": 3}, "d": ""}])
    assert merged == {"a": 3, "b": [1, 2], "c": {"x": 4}, "d": "s"}
