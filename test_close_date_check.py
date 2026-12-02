# -*- coding: utf-8 -*-
"""近日期訂單檢查：代客／自訂組合、門檻天數、今天以前與保留帳號排除、查詢參數與並行、進度、合併訂單排除。"""
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from shared import close_date_check as cdc
from shared.proxy_reserve import RESERVE_PHONE

TODAY = date(2026, 12, 2)


def card(no, service="2026-12-05 (六)", period="09:00 - 13:00", phone="0953655686", name="廖彗妤",
         proxy=None, address="台北市大安區復興南路一段1號", status="已付款"):
    proxy_div = f"<div>代客預訂：{proxy}</div>" if proxy is not None else ""
    return f"""<tr><td>{no}</td><td>{proxy_div}<div>{name}</div><div>{phone}</div><div>a@b.tw</div>
<a href="https://chat.line.biz/Uoa/chat/U{no}">LINE</a><div>{address}</div><div>居家清潔</div></td>
<td><div>{service}</div><div>{period}</div></td>
<td><div>總金額：4,800</div><div>付款方式：信用卡</div><div>付款狀態：{status}</div>
<a href="/purchase/edit/9{no[2:]}">修改</a></td></tr>"""


def page(*cards):
    return "<table><tbody>" + "".join(cards) + "</tbody></table>"


def items(*cards):
    from shared.line_compare_sheet import parse_list_html

    return parse_list_html(page(*cards))


class FindCloseOrdersTest(unittest.TestCase):
    def test_proxy_plus_self_booked_is_flagged(self):
        pairs = cdc.find_close_orders(items(
            card("LC1", service="2026-12-05 (六)", proxy="瑋萱"),
            card("LC2", service="2026-12-07 (一)"),
        ), TODAY)
        self.assertEqual(len(pairs), 1)
        p = pairs[0]
        self.assertEqual((p["訂單A"], p["訂單B"], p["相差天數"]), ("LC1", "LC2", 2))
        self.assertEqual((p["類型"], p["A來源"], p["B來源"]), ("代客預訂＋客人自訂", "代客預訂：瑋萱", "客人自訂"))
        self.assertEqual(p["訂購人"], "廖彗妤")
        self.assertTrue(p["標示"].startswith("🟡"))
        self.assertEqual(p["地址"], "台北市大安區復興南路一段1號")

    def test_two_self_booked_same_slot_is_red(self):
        pairs = cdc.find_close_orders(items(card("LC1"), card("LC2")), TODAY)
        self.assertEqual(len(pairs), 1)
        self.assertTrue(pairs[0]["標示"].startswith("🔴"))
        self.assertEqual(pairs[0]["類型"], "客人自訂＋客人自訂")

    def test_same_day_other_period_is_orange(self):
        pairs = cdc.find_close_orders(items(card("LC1"), card("LC2", period="14:00 - 17:00")), TODAY)
        self.assertTrue(pairs[0]["標示"].startswith("🟠"))

    def test_both_proxy_is_not_flagged(self):
        pairs = cdc.find_close_orders(items(card("LC1", proxy="瑋萱"), card("LC2", proxy="Jenny")), TODAY)
        self.assertEqual(pairs, [])

    def test_gap_threshold_and_weekly_customer(self):
        weekly = items(card("LC1", service="2026-12-03 (四)"), card("LC2", service="2026-12-10 (四)"))
        self.assertEqual(cdc.find_close_orders(weekly, TODAY), [])  # 剛好 7 天：固定每週
        near = items(card("LC1", service="2026-12-03 (四)"), card("LC2", service="2026-12-09 (三)"))
        pairs = cdc.find_close_orders(near, TODAY)
        self.assertEqual(pairs[0]["相差天數"], 6)
        self.assertTrue(pairs[0]["標示"].startswith("⚪"))
        self.assertEqual(cdc.find_close_orders(near, TODAY, max_gap=3), [])

    def test_past_orders_reserve_account_and_other_phones_are_ignored(self):
        pairs = cdc.find_close_orders(items(
            card("LC1", service="2026-12-01 (二)"),  # 今天以前
            card("LC2", service="2026-12-02 (三)", phone="0911111111"),
            card("LC3", service="2026-12-03 (四)", phone=RESERVE_PHONE),
            card("LC4", service="2026-12-03 (四)", phone=RESERVE_PHONE),
            card("LC5", service="2026-12-03 (四)", phone="0922222222"),
        ), TODAY)
        self.assertEqual(pairs, [])

    def test_all_pairs_within_gap_and_sorted_by_level(self):
        pairs = cdc.find_close_orders(items(
            card("LC1", service="2026-12-03 (四)", proxy="瑋萱"),
            card("LC2", service="2026-12-04 (五)", proxy="Jenny"),
            card("LC3", service="2026-12-06 (日)"),
            card("LC9", service="2026-12-20 (日)", phone="0911111111"),
            card("LC8", service="2026-12-20 (日)", phone="0911111111"),
        ), TODAY)
        self.assertEqual([(p["訂單A"], p["訂單B"]) for p in pairs],
                         [("LC8", "LC9"), ("LC1", "LC3"), ("LC2", "LC3")])

    def test_same_customer_different_address_is_not_flagged(self):
        stats = {}
        # 劉育維：同一天、不同地址；英鼎：相差 1 天、不同地址
        pairs = cdc.find_close_orders(items(
            card("LC00220655", service="2026-12-24 (四)", period="14:00 - 18:00", phone="0988056193",
                 name="劉育維", address="新北市板橋區華江一路362號2樓"),
            card("LC00220653", service="2026-12-24 (四)", period="09:00 - 16:00", phone="0988056193",
                 name="劉育維", address="新北市板橋區華江一路280號7樓"),
            card("LC00220310", service="2026-12-28 (一)", phone="0958402867",
                 name="英鼎資產股份有限公司", address="台北市士林區至誠路二段76號11樓"),
            card("LC00220316", service="2026-12-29 (二)", phone="0958402867",
                 name="英鼎資產股份有限公司", address="台北市松山區南京東路五段21-6號7樓"),
        ), TODAY, stats=stats)
        self.assertEqual(pairs, [])
        self.assertEqual(stats, {"diff_address": 2})

    def test_same_address_with_tai_variant_or_missing_is_kept(self):
        pairs = cdc.find_close_orders(items(
            card("LC1", address="臺北市大安區復興南路一段1號"), card("LC2", address="台北市大安區復興南路一段1號")), TODAY)
        self.assertEqual(len(pairs), 1)
        pairs = cdc.find_close_orders(items(card("LC1"), card("LC2", address="")), TODAY)
        self.assertEqual(pairs[0]["地址"], "台北市大安區復興南路一段1號")


class BookerNameTest(unittest.TestCase):
    def test_company_and_english_names_are_not_service_type(self):
        for name in ("英鼎資產股份有限公司", "Mary Chen", "王小明"):
            pairs = cdc.find_close_orders(items(card("LC1", name=name), card("LC2", name=name)), TODAY)
            self.assertEqual(pairs[0]["訂購人"], name)

    def test_proxy_card_skips_proxy_line(self):
        text = "LC00220310\n代客預訂：瑋萱\n英鼎資產股份有限公司\n0958402867\na@b.tw\n居家清潔"
        self.assertEqual(cdc.booker_name(text), "英鼎資產股份有限公司")

    def test_no_name_line_uses_fallback(self):
        self.assertEqual(cdc.booker_name("LC1\n0958402867\n居家清潔", "備援"), "備援")


class FetchTest(unittest.TestCase):
    def test_service_date_chunks_statuses_and_dedupe(self):
        seen = []

        def fake_get(session, url, params=None, **kw):
            seen.append((params["clean_date_s"], params["clean_date_e"], params["purchase_status"], params["date_s"]))
            html = page(card("LC1"), card("LC2", status="待付款")) if params["page"] == "1" else page()
            return SimpleNamespace(text=html, raise_for_status=lambda: None)

        with patch("memo_system.memo.session_get", side_effect=fake_get):
            rows = cdc.fetch_upcoming_orders(MagicMock(), date(2026, 12, 2), date(2026, 12, 10))
        firsts = [s for s in seen if s[3] == ""]
        self.assertEqual(sorted({s[:3] for s in firsts}), [
            ("2026-12-02", "2026-12-08", "0"), ("2026-12-02", "2026-12-08", "1"),
            ("2026-12-09", "2026-12-10", "0"), ("2026-12-09", "2026-12-10", "1"),
        ])
        self.assertEqual(sorted(r["order_no"] for r in rows), ["LC1", "LC2"])

    def test_range_is_limited(self):
        with self.assertRaises(ValueError):
            cdc.fetch_upcoming_orders(MagicMock(), date(2026, 12, 3), date(2026, 12, 2))
        with self.assertRaises(ValueError):
            cdc.fetch_upcoming_orders(MagicMock(), date(2026, 12, 1), date(2027, 3, 31))

    def test_progress_and_merge_order_are_deterministic(self):
        def fake_get(session, url, params=None, **kw):
            if params["page"] != "1":
                return SimpleNamespace(text=page(), raise_for_status=lambda: None)
            # 同一張單在兩種狀態都出現時，固定採「已付款」（STATUSES 第一個）
            html = page(card("LC1", status="已付款" if params["purchase_status"] == "1" else "待付款"))
            return SimpleNamespace(text=html, raise_for_status=lambda: None)

        calls = []
        with patch("memo_system.memo.session_get", side_effect=fake_get):
            rows = cdc.fetch_upcoming_orders(MagicMock(), date(2026, 12, 2), date(2026, 12, 15),
                                             progress=lambda *a: calls.append(a))
        self.assertEqual(calls[0], (cdc.PHASE_FETCH, 0, 4, 0))
        self.assertEqual(calls[-1], (cdc.PHASE_FETCH, 4, 4, 1))
        self.assertEqual([c[1] for c in calls], [0, 1, 2, 3, 4])
        self.assertEqual([(r["order_no"], r["purchase_status_text"]) for r in rows], [("LC1", "已付款")])

    def test_failed_chunk_fails_whole_check(self):
        def fake_get(session, url, params=None, **kw):
            if params["clean_date_s"] == "2026-12-09":
                raise RuntimeError("timeout")
            return SimpleNamespace(text=page(), raise_for_status=lambda: None)

        with patch("memo_system.memo.session_get", side_effect=fake_get), self.assertRaises(RuntimeError):
            cdc.fetch_upcoming_orders(MagicMock(), date(2026, 12, 2), date(2026, 12, 10))

    def test_check_queries_from_today(self):
        with patch.object(cdc, "fetch_upcoming_orders", return_value=items(card("LC1"), card("LC2"))) as fetch, \
                patch("memo_system.memo.parse_edit_page", return_value={"customer_memo": "", "service_date": ""}):
            result = cdc.check(MagicMock(), TODAY, days=30, max_gap=6)
        self.assertEqual(fetch.call_args.args[1:], (TODAY, date(2026, 12, 31)))
        self.assertEqual((result["orders"], len(result["pairs"]), result["merged_excluded"], result["address_excluded"]),
                         (2, 1, 0, 0))


class MergedOrderTest(unittest.TestCase):
    """走真正的 memo.enrich_items_from_detail，只假造後台明細頁（parse_edit_page）。"""

    def _run(self, memos, cards, progress=None, fail=()):
        self.read = []

        def fake_edit(session, edit_url, phone=""):
            no = "LC" + edit_url.rsplit("/", 1)[-1][1:]
            self.read.append(no)
            if no in fail:
                raise RuntimeError("timeout")
            return {"customer_memo": memos.get(no, ""), "service_date": "", "phone": "", "address": ""}

        its = items(*cards)
        pairs = cdc.find_close_orders(its, TODAY)
        with patch("memo_system.memo.parse_edit_page", side_effect=fake_edit):
            return cdc.exclude_merged(MagicMock(), pairs, its, progress=progress)

    def test_list_items_have_edit_url(self):
        self.assertTrue(items(card("LC00220571"))[0]["edit_url"].endswith("/purchase/edit/900220571"))

    def test_same_day_pair_with_merge_memo_is_excluded(self):
        for memo_text in ("榮耀西門大樓\nLC1＋LC2合併4人4小時", "LC1＋LC2合併訂單，2人-09-13點＋1人-14-17點",
                          "合併LC1+LC2 3人6小時服務"):
            kept, excluded = self._run({"LC1": memo_text}, [card("LC1"), card("LC2", proxy="瑋萱")])
            self.assertEqual((kept, excluded), ([], 1), memo_text)

    def test_orders_mentioned_in_merge_memo_are_merged_too(self):
        # 只有主單 LC1 有備註；LC2／LC3 那組也要排除
        kept, excluded = self._run({"LC1": "合併LC1+LC2+LC3 3人6小時服務"},
                                   [card("LC1"), card("LC2", proxy="瑋萱"), card("LC3", period="14:00 - 17:00")])
        self.assertEqual((kept, excluded), ([], 3))

    def test_same_day_pair_without_merge_memo_is_kept_with_memo_column(self):
        kept, excluded = self._run({"LC1": "請帶拖鞋"}, [card("LC1"), card("LC2")])
        self.assertEqual((len(kept), excluded), (1, 0))
        self.assertTrue(kept[0]["標示"].startswith("🔴"))
        self.assertEqual(kept[0]["客人備註"], "A：請帶拖鞋／B：（空白）")

    def test_unread_detail_is_marked_not_silently_kept(self):
        logs = []
        its = items(card("LC1"), card("LC2"))
        pairs = cdc.find_close_orders(its, TODAY)

        def fake_edit(session, edit_url, phone=""):
            raise RuntimeError("timeout")

        with patch("memo_system.memo.parse_edit_page", side_effect=fake_edit):
            kept, excluded = cdc.exclude_merged(MagicMock(), pairs, its, log=logs.append)
        self.assertEqual(excluded, 0)
        self.assertEqual(kept[0]["客人備註"], "A：（未讀到客人備註）／B：（未讀到客人備註）")
        self.assertTrue(any("讀不到客人備註" in x for x in logs))

    def test_only_same_day_orders_are_read_and_other_gaps_kept(self):
        calls = []
        kept, excluded = self._run(
            {"LC1": "LC1＋LC2合併訂單"},
            [card("LC1"), card("LC2", period="14:00 - 17:00"), card("LC3", service="2026-12-07 (一)")],
            progress=lambda *a: calls.append(a))
        self.assertEqual(sorted(self.read), ["LC1", "LC2"])  # LC3 不是同日組合，不讀明細
        self.assertEqual(excluded, 1)
        self.assertEqual(sorted((p["訂單A"], p["訂單B"], p["客人備註"]) for p in kept),
                         [("LC1", "LC3", ""), ("LC2", "LC3", "")])
        self.assertEqual(calls, [(cdc.PHASE_MEMO, 0, 2, 2), (cdc.PHASE_MEMO, 2, 2, 2)])

    def test_no_same_day_pairs_reads_nothing(self):
        with patch("memo_system.memo.parse_edit_page") as edit:
            its = items(card("LC1"), card("LC2", service="2026-12-07 (一)"))
            kept, excluded = cdc.exclude_merged(MagicMock(), cdc.find_close_orders(its, TODAY), its)
        edit.assert_not_called()
        self.assertEqual((len(kept), excluded), (1, 0))


class PhoneTest(unittest.TestCase):
    def test_phone_search_url(self):
        url = cdc.phone_search_url("https://b/", "0953-655-686")
        self.assertTrue(url.startswith("https://b/purchase?"))
        self.assertIn("phone=0953655686", url)


if __name__ == "__main__":
    unittest.main()
