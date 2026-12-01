from unittest.mock import Mock

import pytest

from memo_system import change_order


def _login_page():
    resp = Mock(text='<form><input name="_token" value="t"></form>', url="https://backend.lemonclean.com.tw/login")
    resp.raise_for_status = Mock()
    return resp


def test_phone_lookup_raises_instead_of_no_data_when_logged_out():
    session = Mock()
    session.get.return_value = _login_page()
    with pytest.raises(change_order.BackendLoginExpired):
        change_order.fetch_upcoming_paid_orders_by_phone("0926118362", session)


def test_order_no_lookup_raises_when_logged_out():
    session = Mock()
    session.get.return_value = _login_page()
    with pytest.raises(change_order.BackendLoginExpired):
        change_order.fetch_order_basic("LC00221209", session)


def test_member_balance_raises_login_expired_not_json_error():
    session = Mock()
    session.get.return_value = _login_page()
    with pytest.raises(change_order.BackendLoginExpired):
        change_order.fetch_member_balance("0926118362", session)
