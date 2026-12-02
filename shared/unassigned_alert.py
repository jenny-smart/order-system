# -*- coding: utf-8 -*-
"""未配班提醒：每 30 分鐘讀後台班表，設定的日期區間內某個（日期, 時段組）未配班正式專員
達到提醒人數（預設 2 人），網頁跳視窗提醒。

更新記錄：
2026-12-02
- 提醒視窗、頁面狀態列、桌面通知都同時列出日期與人數（例「01/23(六) 上午 2人」）。
- 新增（Jenny）。頁面：function/unassigned_alert_page.py（功能選單「未配班提醒」）。
  · 日期區間可設定多個；提醒人數預設 2（≥ 人數就提醒）。設定存主控表「參數設定」
    （執行系統＝訂單系統、執行功能＝未配班提醒），所有人共用；是否開啟提醒則是各自瀏覽器的事。
  · 未配班的算法沿用 shared/unassigned_staff.py：灰底「未配班」名單，不算檸檬人、晚上時段。
  · 只讀取、不修改後台。
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional, Tuple

from shared.unassigned_staff import GROUPS, parse_week_unassigned, summarize

SYSTEM, FUNCTION, AREA = "訂單系統", "未配班提醒", "台北"
RANGES_ITEM = "日期區間"
THRESHOLD_ITEM = "提醒人數"
DEFAULT_THRESHOLD = 2
CHECK_MINUTES = 30
PARAM_SHEET = "參數設定"

Range = Tuple[str, str]
_RANGE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})\s*[~～]\s*(\d{4}-\d{2}-\d{2})")


# ---------------------------------------------------------------------------
# 日期區間文字 ⇄ 清單（存在參數設定 E 欄，例「2027-01-22~2027-02-04;2027-02-10~2027-02-12」）
# ---------------------------------------------------------------------------
def clean_ranges(ranges) -> List[Range]:
    """去掉空白／不合法，起訖顛倒就對調，依開始日排序、去重複。"""
    out = set()
    for item in ranges or []:
        try:
            s, e = (date.fromisoformat(str(x)[:10]) for x in item)
        except (TypeError, ValueError):
            continue
        if e < s:
            s, e = e, s
        out.add((s.isoformat(), e.isoformat()))
    return sorted(out)


def parse_ranges(text: str) -> List[Range]:
    return clean_ranges(_RANGE_RE.findall(str(text or "")))


def format_ranges(ranges) -> str:
    return ";".join(f"{s}~{e}" for s, e in clean_ranges(ranges))


def active_days(ranges, today: date) -> List[str]:
    """所有區間（今天以前的去掉）合併後的日期清單。"""
    days = set()
    for s, e in clean_ranges(ranges):
        d, end = max(date.fromisoformat(s), today), date.fromisoformat(e)
        while d <= end:
            days.add(d.isoformat())
            d += timedelta(days=1)
    return sorted(days)


# ---------------------------------------------------------------------------
# 檢查
# ---------------------------------------------------------------------------
def scan_days(get_html: Callable[[str], str], days: List[str]) -> Dict[tuple, Dict[str, int]]:
    """只讀涵蓋到的週（後台一頁一週），每週讀一次。"""
    if not days:
        return {}
    wanted = set(days)
    weeks = sorted({(date.fromisoformat(d) - timedelta(days=date.fromisoformat(d).weekday())).isoformat()
                    for d in days})
    entries: List[Dict] = []
    for week in weeks:
        entries += parse_week_unassigned(get_html(week), week)
    return {k: v for k, v in summarize(entries).items() if k[0] in wanted and v}


def find_alerts(summary: Dict[tuple, Dict[str, int]], threshold: int = DEFAULT_THRESHOLD) -> List[Dict]:
    """未配班正式專員 ≥ threshold 的（日期, 時段組）。"""
    threshold = max(1, int(threshold or DEFAULT_THRESHOLD))
    rows = []
    for (day, group), people in sorted(summary.items(), key=lambda kv: (kv[0][0], GROUPS.index(kv[0][1]))):
        if len(people) >= threshold:
            rows.append({"日期": day, "時段": group, "人數": len(people),
                         "未配班專員": "、".join(f"{n}({h}h)" for n, h in sorted(people.items()))})
    return rows


_WEEKDAYS = "一二三四五六日"


def label(row: Dict) -> str:
    """「01/23(六) 上午 2人」。"""
    d = date.fromisoformat(row["日期"])
    return f"{d:%m/%d}({_WEEKDAYS[d.weekday()]}) {row['時段']} {row['人數']}人"


def summary_text(rows: List[Dict], limit: int = 0, sep: str = "、") -> str:
    """日期＋人數一起列；limit>0 時超過的寫「…等 N 個時段」。"""
    shown = rows[:limit] if limit else rows
    text = sep.join(label(r) for r in shown)
    return text + (f"{sep}…等 {len(rows)} 個時段" if limit and len(rows) > limit else "")


def _login_getter(env: str, email: str, password: str) -> Callable[[str], str]:
    """每次檢查重新登入（頁面開著好幾小時，舊連線會過期）。不動 memo 的全域設定。"""
    from function import cancel_order as co
    import quick_order as qo

    session, base_url = co._new_logged_in_session(env, email, password)

    def get_html(day: str) -> str:
        resp = session.get(f"{base_url}/schedule", params={"date": day, "staffId": ""},
                           headers=getattr(qo, "HEADERS", {}), allow_redirects=True, timeout=60)
        if resp.status_code != 200:
            raise RuntimeError(f"讀取班表失敗：{day} HTTP {resp.status_code}")
        return resp.text or ""

    return get_html


def check(env: str, email: str, password: str, ranges, threshold: int, today: date,
          get_html: Optional[Callable[[str], str]] = None) -> List[Dict]:
    days = active_days(ranges, today)
    if not days:
        return []
    get_html = get_html or _login_getter(env, email, password)
    return find_alerts(scan_days(get_html, days), threshold)


# ---------------------------------------------------------------------------
# 設定（主控表「參數設定」：A 執行系統／B 執行功能／C 區域／D 項目／E 值／F 啟用／G 說明）
# ---------------------------------------------------------------------------
def _cell(row: list, idx: int) -> str:
    return str(row[idx]).strip() if idx < len(row) else ""


def _worksheet():
    from shared.unassigned_settings import _master

    return _master().worksheet(PARAM_SHEET)


def parse_settings(values: List[list]) -> Dict:
    out = {"ranges": [], "threshold": DEFAULT_THRESHOLD}
    for row in values[1:]:
        if (_cell(row, 0), _cell(row, 1)) != (SYSTEM, FUNCTION) or _cell(row, 5).upper() == "FALSE":
            continue
        item, value = _cell(row, 3), _cell(row, 4)
        if item == RANGES_ITEM:
            out["ranges"] = parse_ranges(value)
        elif item == THRESHOLD_ITEM:
            try:
                out["threshold"] = max(1, int(float(value)))
            except ValueError:
                pass
    return out


def load_settings(worksheet_factory: Callable = None) -> Dict:
    return parse_settings((worksheet_factory or _worksheet)().get_all_values())


def save_settings(ranges, threshold: int, worksheet_factory: Callable = None) -> None:
    threshold = int(threshold)
    if threshold < 1:
        raise ValueError("提醒人數至少 1 人")
    ws = (worksheet_factory or _worksheet)()
    values = ws.get_all_values()
    items = {RANGES_ITEM: (format_ranges(ranges), "未配班提醒頁面設定（可多個，分號分隔）"),
             THRESHOLD_ITEM: (str(threshold), "未配班提醒頁面設定（同一時段未配班 ≥ 幾人就提醒）")}
    updates, appends = [], []
    for item, (value, note) in items.items():
        row_no = next((i for i, row in enumerate(values[1:], start=2)
                       if (_cell(row, 0), _cell(row, 1), _cell(row, 3)) == (SYSTEM, FUNCTION, item)), None)
        if row_no:
            updates.append({"range": f"E{row_no}:F{row_no}", "values": [[value, "TRUE"]]})
        else:
            appends.append([SYSTEM, FUNCTION, AREA, item, value, "TRUE", note, ""])
    if updates:
        ws.batch_update(updates, value_input_option="RAW")
    if appends:
        ws.append_rows(appends, value_input_option="RAW")
