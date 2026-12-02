# -*- coding: utf-8 -*-
"""未配班成立保留單：剛成立就被派到檸檬人 → 先取消再重新成單（2026-12-02）。"""
import unittest
from unittest.mock import patch

from shared import unassigned_staff as us


def row(no, day, period, staff, notice=""):
    return {"order_no": no, "purchase_id": no, "service_date": day, "period": period, "staff": staff,
            "cancel_eligible": True, "notice": notice}


class Harness:
    def __init__(self, unassigned, staff_for):
        self.rows, self.cancelled, self.plans = [], [], []
        self.unassigned = dict(unassigned)  # (date, group) → {name: hours}
        self.staff_for = staff_for          # (第幾次成立, person) → 專員字串
        self.n = 0

    def finder(self, *a, **k):
        return [r for r in self.rows if r["order_no"] not in self.cancelled]

    def canceller(self, env, e, p, rows, n):
        self.cancelled += [r["order_no"] for r in rows]
        return [{**r, "ok": True} for r in rows]

    def scan(self, _get, _s, _e):
        busy = {n for r in self.finder() for n in us._staff_names(r["staff"])}
        out = {}
        for key, people in self.unassigned.items():
            left = {n: h for n, h in people.items() if n not in busy}
            if left:
                out[key] = left
        return out

    def creator(self, **kw):
        res = []
        for p in kw["plan"]:
            self.n += 1
            self.plans.append((p["service_date"], p["group"], p["person"]))
            no = f"N{self.n}"
            self.rows.append(row(no, p["service_date"], p["period"], self.staff_for(self.n, p["person"])))
            res.append({"success": True, "order_no": no, "service_date": p["service_date"], "group": p["group"]})
        return res

    def run(self):
        with patch.object(us, "scan_range", side_effect=self.scan):
            return us.merge_and_create(env_name="prod", backend_email="e", backend_password="p", lookup_result={},
                                       region="台北", address="x", date_start="2027-01-22", date_end="2027-02-04",
                                       get_html=lambda d: "", finder=self.finder, canceller=self.canceller,
                                       creator=self.creator)


class RebuildTest(unittest.TestCase):
    def test_new_reserve_with_lemon_is_cancelled_and_rebuilt_with_fewer_people(self):
        # 上午 2 位未配班；第 1 次後台派了 陳大文＋檸檬人1，第 2 次（1 人）派到陳大文
        h = Harness({("2027-01-23", "上午"): {"陳大文": 3, "王小美": 3}},
                    lambda n, person: "陳大文 X 檸檬人1" if n == 1 else "陳大文")
        out = h.run()
        self.assertEqual(h.plans, [("2027-01-23", "上午", 2), ("2027-01-23", "上午", 1)])
        self.assertEqual(h.cancelled, ["N1"])
        self.assertEqual([c["order_no"] for c in out["created"] if c["success"]], ["N2"])

    def test_only_lemon_available_gives_up(self):
        h = Harness({("2027-01-23", "下午"): {"林阿花": 3}}, lambda n, person: "檸檬人2")
        out = h.run()
        self.assertEqual(h.plans, [("2027-01-23", "下午", 1)])
        self.assertEqual(h.cancelled, ["N1"])
        self.assertEqual([(c["success"], c["message"]) for c in out["created"]],
                         [(False, "後台只派得到檸檬人，已取消、不再成立")])

    def test_lemon_keep_note_untouched(self):
        h = Harness({}, lambda n, person: "")
        h.rows.append(row("K1", "2027-01-27", "09:00-12:00", "林小芳 X 檸檬人2", notice="**2-3**檸檬人勿動"))
        out = h.run()
        self.assertEqual(h.cancelled, [])
        self.assertEqual(out, {"cancelled": [], "created": []})


if __name__ == "__main__":
    unittest.main()
