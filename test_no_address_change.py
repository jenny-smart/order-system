"""成單不能自行改地址：儲值金沒指定地址、批次地址欄有逗號都要停下來。"""
import unittest
from unittest.mock import patch

import orders  # noqa: F401
import quick_order as q


def _member(*addresses):
    return {"session": object(), "member_payload": {"storedValue": 1000, "member": {
        "memberAddressList": [{"id": str(i), "address": a} for i, a in enumerate(addresses, 1)]}}}


class StoredValueAddressTest(unittest.TestCase):
    def ctx(self, lookup, address=""):
        with patch.object(q, "quick_lookup_member", return_value=lookup), \
             patch.object(q, "calc_stored_value_plan", return_value={}):
            return q._stored_value_makeup_context("dev", "e", "p", "0912345678", "1", "2026-12-30",
                                                  "09:00-12:00", "3", "2", address, "台北", "", 60, balance_override=1000)

    def test_multiple_addresses_without_choice_stops(self):
        with self.assertRaises(Exception) as cm:
            self.ctx(_member("台北市A路1號", "新北市B路2號"))
        self.assertIn("不會自行挑選", str(cm.exception))

    def test_single_address_is_used(self):
        self.assertEqual(self.ctx(_member("台北市A路1號"))["address"], "台北市A路1號")

    def test_given_address_kept(self):
        self.assertEqual(self.ctx(_member("台北市A路1號", "新北市B路2號"), "新北市B路2號")["address"], "新北市B路2號")


class BatchCommaAddressTest(unittest.TestCase):
    def test_comma_address_is_not_truncated(self):
        import inspect
        src = inspect.getsource(orders)
        self.assertNotIn('str(row0["地址"]).strip().split(",")[0]', src)
        self.assertIn("系統不會自行截斷或挑選地址", src)


if __name__ == "__main__":
    unittest.main()
