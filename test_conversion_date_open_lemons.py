import unittest
from unittest.mock import Mock, patch

import quick_order as q


class ConversionDateOpenLemonsTest(unittest.TestCase):
    def call(self, **kw):
        return q._change_original_date_opening_lemons(
            object(), 'b', 'LC1', '2026-12-12', '09:00-12:00', 2, phone='0912345678', **kw)

    def test_direct_change_does_not_open_lemons(self):
        with patch.object(q, '_update_order_service_date', return_value=(True, '已改為 2026-12-12')), \
             patch.object(q, 'ensure_lemon_cleaner_shifts') as shift:
            ok, _msg, _pre, added = self.call()
        self.assertTrue(ok)
        self.assertEqual(added, [])
        shift.assert_not_called()

    def test_opens_lemons_on_new_date_then_retries(self):
        change = Mock(side_effect=[(False, '後台未改成功'), (True, '已改為 2026-12-12')])
        lemons = {'success': True, 'assigned': ['檸檬人1', '檸檬人2'], 'assigned_ids': ['1', '2']}
        with patch.object(q, '_update_order_service_date', change), \
             patch.object(q, 'ensure_lemon_cleaner_shifts', return_value=lemons) as shift:
            ok, msg, _pre, added = self.call()
        self.assertTrue(ok)
        self.assertEqual(added, [('1', '檸檬人1'), ('2', '檸檬人2')])
        self.assertEqual(shift.call_args.kwargs['service_date'], '2026-12-12')
        self.assertEqual(shift.call_args.kwargs['person_count'], '2')
        self.assertEqual(change.call_count, 2)
        self.assertIn('檸檬人1', msg)

    def test_retry_failure_releases_opened_lemons(self):
        change = Mock(return_value=(False, '後台未改成功'))
        lemons = {'success': True, 'assigned': ['檸檬人1'], 'assigned_ids': ['1']}
        with patch.object(q, '_update_order_service_date', change), \
             patch.object(q, 'ensure_lemon_cleaner_shifts', return_value=lemons), \
             patch.object(q, 'release_unused_lemon_shifts', return_value={'message': '已取消勾班'}) as rel:
            ok, msg, _pre, added = self.call()
        self.assertFalse(ok)
        self.assertEqual(added, [])
        self.assertTrue(rel.call_args.kwargs['order_failed'])
        self.assertIn('已取消勾班', msg)

    def test_no_auto_lemon_keeps_original_failure(self):
        with patch.object(q, '_update_order_service_date', return_value=(False, '後台未改成功')), \
             patch.object(q, 'ensure_lemon_cleaner_shifts') as shift:
            ok, _msg, _pre, _added = self.call(allow_auto_lemon_shift=False)
        self.assertFalse(ok)
        shift.assert_not_called()


if __name__ == '__main__':
    unittest.main()
