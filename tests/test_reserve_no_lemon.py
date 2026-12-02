# -*- coding: utf-8 -*-
"""未配班成立保留單：成立後盡量把後台派到的檸檬人換成未配班正式專員（2026-12-02）。"""
import unittest
from unittest.mock import patch

from shared import unassigned_staff as us

GREY = 'style="background:#616161"'
# 成單後班表：上午 09:00-12:00 還有王小美（未配班），另有檸檬人5
HTML = (
    "<table><tr><th>日期</th><th>09:00-11:00</th><th>09:00-12:00</th></tr>"
    "<tr><td>01-23<br>(六)</td><td></td>"
    f"<td><p {GREY}><span>未配班 2 人</span><span>4王小美3</span><span>6檸檬人50</span></p></td></tr>"
    "</table>"
)


class PickTest(unittest.TestCase):
    def test_replaces_lemon_with_unassigned_staff_only(self):
        current = ["陳大文(3)", "檸檬人1(0)"]
        slots = [
            {"陳大文(3)": "11", "王小美(3)": "12"},
            {"檸檬人1(0)": "21", "檸檬人5(0)": "25", "陳大文(3)": "11", "王小美(3)": "12",
             "李四四(5)": "14", "張三三(4)": "13"},
        ]
        # 李四四 不在未配班、張三三 被重疊訂單占用、陳大文 已在本單 → 只能換王小美
        picks = us.pick_lemon_replacements(current, slots, {"王小美", "張三三", "陳大文"}, {"張三三"})
        self.assertEqual(picks, {1: ("王小美", "12")})

    def test_higher_rating_first_and_no_duplicates(self):
        current = ["檸檬人1(0)", "檸檬人2(0)"]
        slot = {"甲(3)": "1", "乙(5)": "2"}
        picks = us.pick_lemon_replacements(current, [slot, dict(slot)], {"甲", "乙"})
        self.assertEqual(picks, {0: ("乙", "2"), 1: ("甲", "1")})

    def test_no_candidate_keeps_lemon(self):
        self.assertEqual(us.pick_lemon_replacements(["檸檬人1(0)"], [{"檸檬人2(0)": "9"}], {"甲"}), {})


class FakeResp:
    status_code = 302


class FakeSession:
    def __init__(self):
        self.posts = []

    def post(self, url, params=None, data=None, **_k):
        self.posts.append((url, params, data))
        return FakeResp()


class ReplaceTest(unittest.TestCase):
    def _run(self, edit_pages, occupied=()):
        import quick_order as qo

        pages = iter(edit_pages)
        session = FakeSession()
        with patch.object(qo, "_fetch_order_edit_id", return_value="900"), \
             patch.object(qo, "_get_schedule_edit_info", side_effect=lambda *a: next(pages)), \
             patch.object(qo, "_get_occupied_staff_for_period", return_value=set(occupied)):
            out = us.replace_reserve_lemons(session, "https://b", "LC900", "2027-01-23", "09:00-12:00", "上午",
                                            lambda _d: HTML)
        return session, out

    def test_swaps_lemon_slot(self):
        slots = [{"陳大文(3)": "11"}, {"檸檬人1(0)": "21", "王小美(3)": "12"}]
        session, out = self._run([("csrf", ["11", "21"], slots), ("csrf", ["11", "12"], slots)])
        self.assertEqual(out["staff"], "陳大文 X 王小美")
        self.assertEqual(out["changed"], ["檸檬人1→王小美"])
        data = session.posts[0][2]
        self.assertIn(("shiftId[0]", "11"), data)
        self.assertIn(("shiftId[1]", "12"), data)

    def test_no_lemon_no_post(self):
        slots = [{"陳大文(3)": "11"}]
        session, out = self._run([("csrf", ["11"], slots)])
        self.assertEqual(session.posts, [])
        self.assertEqual(out, {"changed": [], "staff": "", "message": ""})

    def test_occupied_candidate_not_used(self):
        slots = [{"檸檬人1(0)": "21", "王小美(3)": "12"}]
        session, out = self._run([("csrf", ["21"], slots)], occupied={"王小美"})
        self.assertEqual(session.posts, [])
        self.assertIn("沒有可換", out["message"])


class CreateUsesReplacedStaffTest(unittest.TestCase):
    def test_finish_and_result_get_replaced_staff(self):
        plan = [{"service_date": "2027-01-23", "group": "上午", "person": 1}]

        def stored(env, region, lookup, address, ctype, slots, hour, person="2", extra_fields=None):
            d, p = slots[0].split("_", 1)
            return {"orders": [{"order_no": "LC1", "slot": slots[0], "date": d, "period_s": p, "staff": "檸檬人5"}],
                    "unavailable": [], "not_created": []}

        finished, calls = [], []

        def replace(session, base_url, order_no, day, period, group, get_html):
            calls.append((order_no, day, period, group))
            return {"changed": ["檸檬人5→王小美"], "staff": "王小美", "message": "已換掉檸檬人：檸檬人5→王小美"}

        results = us.create_reserve_orders(
            env_name="dev", lookup_result={"session": object(), "base_url": "b"}, region="台北", address="x",
            plan=plan, get_html=lambda _d: HTML, create_stored=stored,
            finish=lambda *a: finished.append(a[5]) or {"customer_memo_ok": True},
            log_rows=lambda *_a: None, replace_lemons=replace)
        self.assertEqual(calls, [("LC1", "2027-01-23", "09:00-12:00", "上午")])
        self.assertEqual(finished, ["王小美"])
        self.assertEqual(results[0]["staff"], "王小美")

    def test_replace_error_does_not_fail_order(self):
        plan = [{"service_date": "2027-01-23", "group": "上午", "person": 1}]

        def stored(env, region, lookup, address, ctype, slots, hour, person="2", extra_fields=None):
            d, p = slots[0].split("_", 1)
            return {"orders": [{"order_no": "LC1", "slot": slots[0], "date": d, "period_s": p, "staff": "王小美"}],
                    "unavailable": [], "not_created": []}

        def boom(*_a):
            raise RuntimeError("後台登入已失效")

        logs = []
        results = us.create_reserve_orders(
            env_name="dev", lookup_result={"session": object(), "base_url": "b"}, region="台北", address="x",
            plan=plan, get_html=lambda _d: HTML, create_stored=stored,
            finish=lambda *a: {"customer_memo_ok": True}, log_rows=lambda *_a: None,
            replace_lemons=boom, log=logs.append)
        self.assertTrue(results[0]["success"])
        self.assertEqual(results[0]["staff"], "王小美")
        self.assertTrue(any("檢查檸檬人失敗" in m for m in logs))


if __name__ == "__main__":
    unittest.main()
