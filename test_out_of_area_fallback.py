import unittest
from unittest.mock import Mock, patch

import orders  # noqa: F401
import quick_order as q

SLOT = '2026-12-30_09:00-18:00'


class OutOfAreaTest(unittest.TestCase):
    def test_lemons_added_but_still_missing_raises_out_of_area(self):
        with patch.object(q.orders, 'get_all_sections_raw', side_effect=['[]', '[]']), \
             patch.object(q, 'count_section_available', return_value=0), \
             patch.object(q, 'ensure_lemon_cleaner_shifts', return_value={'success': True, 'assigned': ['檸檬人1', '檸檬人2'], 'assigned_ids': ['1', '2']}), \
             patch.object(q, '_get_booking_token_for_payway', return_value='t'):
            with self.assertRaises(q.OutOfServiceAreaError):
                q._query_booking_slot_with_lemon_retry(object(), 'b', '信用卡', {'person': '2'}, 't', SLOT, True)

    def test_no_lemons_found_is_plain_failure(self):
        with patch.object(q.orders, 'get_all_sections_raw', side_effect=['[]', '[]']), \
             patch.object(q, 'count_section_available', return_value=0), \
             patch.object(q, 'ensure_lemon_cleaner_shifts', return_value={'success': False, 'assigned': []}), \
             patch.object(q, '_get_booking_token_for_payway', return_value='t'):
            with self.assertRaises(Exception) as ctx:
                q._query_booking_slot_with_lemon_retry(object(), 'b', '信用卡', {'person': '2'}, 't', SLOT, True)
        self.assertNotIsInstance(ctx.exception, q.OutOfServiceAreaError)

    def test_out_of_area_does_not_book_proxy_address(self):
        calls = []

        def impl(*args, **kwargs):
            calls.append(kwargs.get('address', args[4] if len(args) > 4 else None))
            raise q.OutOfServiceAreaError('無可預約人力')
        with patch.object(q, '_quick_create_order_impl', side_effect=impl):
            with self.assertRaises(q.OutOfServiceAreaError):
                q.quick_create_order('dev', '信用卡', '台北', {'session': Mock()}, '新北市林口區A路1號', '1', '2026-12-30', '09:00-18:00', '8', person='2')
        self.assertEqual(calls, ['新北市林口區A路1號'])  # 只約客人地址，不改用代約地址


if __name__ == '__main__':
    unittest.main()
