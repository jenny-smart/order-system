# -*- coding: utf-8 -*-
"""清潔異動回寫：加收／退款金流不得空白；扣／回／返儲值金金流＝儲值金（2026-11-30）。"""
import pytest

from memo_system import change_order as co

LETTERS = "A B C D E F G H I J K L M N O P Q R S T U V W X Y Z AA AB AC AD AE".split()


def raw(**cells):
    row = [""] * len(LETTERS)
    for key, value in cells.items():
        row[LETTERS.index(key)] = value
    return row


@pytest.mark.parametrize("status", ["待扣儲值金", "已扣儲值金", "待回儲值金", "待返儲值金", "已返儲值金"])
def test_stored_value_flow_is_always_stored_value(status):
    assert co.payment_flow_for(status, raw(R="")) == "儲值金"
    assert co.missing_payment_flow(status, raw(R="")) == ""


@pytest.mark.parametrize("status,word", [("待收款", "加收金流"), ("已收款", "加收金流"), ("已加收", "加收金流"),
                                         ("待退款", "退款金流"), ("已退款", "退款金流"), ("已部分退款", "退款金流"),
                                         ("VIP待退券", "退款金流")])
def test_blank_r_is_flagged(status, word):
    assert word in co.missing_payment_flow(status, raw(R=""))
    assert co.missing_payment_flow(status, raw(R="ATM")) == ""


def test_refund_atm_variants_normalized():
    assert co.payment_flow_for("已退款", raw(R="藍新ATM")) == "ATM"
    assert co.payment_flow_for("已收款", raw(R="信用卡")) == "信用卡"


def test_apply_refuses_blank_flow_before_touching_form():
    form = {}
    with pytest.raises(RuntimeError, match="加收金流不得空白"):
        co.apply_sheet_row_to_form(form, {}, {"raw": raw(B="已收款", G="LC1", N="840", M="2026/11/20"), "status": "已收款"})
    assert form == {}


def test_non_flow_statuses_not_flagged():
    for status in ("車馬費發票", "已處理發票"):
        assert co.missing_payment_flow(status, raw()) == ""
