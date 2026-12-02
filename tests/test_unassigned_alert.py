# -*- coding: utf-8 -*-
"""未配班提醒（2026-12-02）。"""
import unittest
from datetime import date

from shared import unassigned_alert as ua

GREY = 'style="background:#616161"'


def week_html(rows):
    """rows: [(MM-DD(週), {時段: [標籤...]})]"""
    periods = ["09:00-12:00", "14:00-17:00", "09:00-16:00"]
    head = "<tr><th>日期</th>" + "".join(f"<th>{p}</th>" for p in periods) + "</tr>"
    body = ""
    for label, cells in rows:
        tds = ""
        for p in periods:
            names = cells.get(p, [])
            tds += (f"<td><p {GREY}><span>未配班 {len(names)} 人</span>"
                    + "".join(f"<span>{n}</span>" for n in names) + "</p></td>") if names else "<td></td>"
        body += f"<tr><td>{label}</td>{tds}</tr>"
    return f"<table>{head}{body}</table>"


class RangesTest(unittest.TestCase):
    def test_parse_format_roundtrip_and_clean(self):
        text = "2027-02-10~2027-02-12; 2027-01-04～2027-01-01;壞掉;2027-02-10~2027-02-12"
        ranges = ua.parse_ranges(text)
        self.assertEqual(ranges, [("2027-01-01", "2027-01-04"), ("2027-02-10", "2027-02-12")])
        self.assertEqual(ua.format_ranges(ranges), "2027-01-01~2027-01-04;2027-02-10~2027-02-12")
        self.assertEqual(ua.clean_ranges([(date(2027, 1, 2), date(2027, 1, 3)), (None, date(2027, 1, 1))]),
                         [("2027-01-02", "2027-01-03")])

    def test_active_days_merges_and_skips_past(self):
        days = ua.active_days([("2027-01-01", "2027-01-03"), ("2027-01-03", "2027-01-04"),
                               ("2026-12-01", "2026-12-05")], date(2027, 1, 2))
        self.assertEqual(days, ["2027-01-02", "2027-01-03", "2027-01-04"])


class CheckTest(unittest.TestCase):
    def test_threshold_excludes_lemons_and_reads_each_week_once(self):
        html = week_html([
            ("01-23<br>(六)", {"09:00-12:00": ["4王小美3", "4陳大文3", "6檸檬人50"],
                               "14:00-17:00": ["4林阿花3", "6檸檬人10"]}),
            ("01-24<br>(日)", {"09:00-16:00": ["4甲甲7", "4乙乙7"]}),
        ])
        calls = []
        rows = ua.check("prod", "e", "p", [("2027-01-23", "2027-01-23"), ("2027-01-24", "2027-01-24")], 2,
                        date(2027, 1, 1), get_html=lambda d: calls.append(d) or html,
                        reserve_finder=lambda *a: [])
        self.assertEqual(calls, ["2027-01-18"])
        self.assertEqual([(r["日期"], r["時段"], r["人數"]) for r in rows],
                         [("2027-01-23", "上午", 2), ("2027-01-24", "全天", 2)])
        self.assertIn("王小美", rows[0]["未配班專員"])
        self.assertNotIn("檸檬人", rows[0]["未配班專員"])

    def test_no_ranges_no_backend(self):
        self.assertEqual(ua.check("prod", "e", "p", [], 2, date(2027, 1, 1),
                                  get_html=lambda d: self.fail("不應讀後台")), [])


class ReserveTest(unittest.TestCase):
    def test_reserves_count_toward_threshold_and_progress(self):
        html = week_html([("01-23<br>(六)", {"14:00-17:00": ["4林阿花3"], "09:00-12:00": ["4王小美3"]})])
        reserves = [
            {"order_no": "LC1", "service_date": "2027-01-23", "period": "14:00-17:00", "staff": "陳大文 X 檸檬人1"},
            {"order_no": "LC2", "service_date": "2027-01-24", "period": "09:00-11:00", "staff": "甲甲 X 乙乙"},
            {"order_no": "LC3", "service_date": "2027-01-24", "period": "18:00-21:00", "staff": "丙 X 丁"},
            {"order_no": "LC4", "service_date": "2027-02-01", "period": "09:00-12:00", "staff": "戊 X 己"},
        ]
        seen, steps = [], []
        rows = ua.check("prod", "e", "p", [("2027-01-23", "2027-01-24")], 2, date(2027, 1, 1),
                        get_html=lambda d: html, reserve_finder=lambda *a: seen.append(a[3]) or reserves,
                        progress=lambda f, t: steps.append(f))
        self.assertEqual(seen, [["2027-01-23", "2027-01-24"]])
        self.assertEqual([(r["日期"], r["時段"], r["人數"], r["未配班"], r["保留單"]) for r in rows],
                         [("2027-01-23", "下午", 2, 1, 1), ("2027-01-24", "上午", 2, 0, 2)])
        self.assertEqual(rows[0]["保留單專員"], "陳大文（LC1）")
        self.assertEqual(steps, sorted(steps))
        self.assertEqual(steps[-1], 1.0)

    def test_group_of_period(self):
        self.assertEqual([ua.group_of_period(p) for p in ("09:00-12:00", "13:00-17:00", "09:30-15:30", "18:00-21:00", "")],
                         ["上午", "下午", "全天", None, None])


class FakeWs:
    def __init__(self, values):
        self.values, self.updates, self.appends = values, [], []

    def get_all_values(self):
        return self.values

    def batch_update(self, data, value_input_option=None):
        self.updates += data

    def append_rows(self, rows, value_input_option=None):
        self.appends += rows


HEADER = ["執行系統", "執行功能", "區域", "項目", "值", "啟用", "說明", "備註"]


class SettingsTest(unittest.TestCase):
    def test_load_defaults_and_values(self):
        self.assertEqual(ua.load_settings(lambda: FakeWs([HEADER])), {"ranges": [], "threshold": 2})
        ws = FakeWs([HEADER, ["訂單系統", "未配班提醒", "台北", "日期區間", "2027-01-22~2027-02-04", "TRUE"],
                     ["訂單系統", "未配班提醒", "台北", "提醒人數", "3", "TRUE"],
                     ["訂單系統", "記錄未配班人員", "台北", "範圍天數", "14", "TRUE"]])
        self.assertEqual(ua.load_settings(lambda: ws), {"ranges": [("2027-01-22", "2027-02-04")], "threshold": 3})

    def test_save_appends_then_updates(self):
        ws = FakeWs([HEADER])
        ua.save_settings([("2027-02-10", "2027-02-12"), ("2027-01-22", "2027-02-04")], 2, lambda: ws)
        self.assertEqual([r[3:6] for r in ws.appends],
                         [["日期區間", "2027-01-22~2027-02-04;2027-02-10~2027-02-12", "TRUE"], ["提醒人數", "2", "TRUE"]])
        ws2 = FakeWs([HEADER] + [r for r in ws.appends])
        ua.save_settings([], 4, lambda: ws2)
        self.assertEqual(ws2.appends, [])
        self.assertEqual(ws2.updates, [{"range": "E2:F2", "values": [["", "TRUE"]]},
                                       {"range": "E3:F3", "values": [["4", "TRUE"]]}])
        with self.assertRaises(ValueError):
            ua.save_settings([], 0, lambda: ws2)


class SummaryTest(unittest.TestCase):
    def test_label_and_summary_show_date_and_count(self):
        rows = [{"日期": "2027-01-23", "時段": "上午", "人數": 2}, {"日期": "2027-01-24", "時段": "全天", "人數": 3},
                {"日期": "2027-01-25", "時段": "下午", "人數": 2}]
        self.assertEqual(ua.label(rows[0]), "01/23(六) 上午 2人")
        self.assertEqual(ua.summary_text(rows), "01/23(六) 上午 2人、01/24(日) 全天 3人、01/25(一) 下午 2人")
        self.assertEqual(ua.summary_text(rows, limit=2), "01/23(六) 上午 2人、01/24(日) 全天 3人、…等 3 個時段")


if __name__ == "__main__":
    unittest.main()
