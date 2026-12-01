# -*- coding: utf-8 -*-
"""近日期訂單檢查：今天以後，同一位客人服務日期很接近、且至少一筆是客人自己下的（非代客預訂）訂單。

更新記錄：
2026-12-02（新增）
- 選從今天起查幾天（預設 30、最多 90）與門檻天數（預設 6），查已付款／待付款訂單後依電話比對。
- 列出代客預訂＋客人自訂、客人自訂＋客人自訂的日期接近組合；兩筆都是代客預訂的不列。只查詢，不修改後台。
"""
from datetime import datetime

import streamlit as st

from function.ui_common import step, info_panel


def render(backend_email, backend_password, env):
    from memo_system import memo
    from shared import close_date_check as cdc

    step("1", "近日期訂單檢查：非代客預訂且服務日期接近")
    info_panel("使用說明", [
        "只查服務日期在今天以後、付款狀態「已付款」「待付款」的訂單；後台帳密決定查哪一區。",
        "同一支電話的訂單放一組，任兩筆服務日期相差在門檻天數以內就列出（檸檬保留帳號的保留單不算）。",
        "兩筆都是代客預訂的不列；代客預訂＋客人自己在官網下的、或兩筆都是客人自己下的才列，可能是重複下單。",
        "🔴 同日同時段：疑似重複下單｜🟠 同日不同時段（也可能是刻意分兩段）｜🟡 相差 1～3 天｜⚪ 相差 4 天以上。",
        "固定每週服務的客人剛好相差 7 天是正常的，所以門檻預設 6 天。只查詢，不修改後台。",
    ])
    today = datetime.now(cdc.TZ).date()
    c1, c2 = st.columns(2)
    with c1:
        days = st.number_input("從今天起查幾天（含今天）", min_value=1, max_value=cdc.MAX_DAYS,
                               value=cdc.DEFAULT_DAYS, step=1, key="cdc_days")
    with c2:
        gap = st.number_input("相差幾天以內算接近", min_value=0, max_value=14,
                              value=cdc.DEFAULT_GAP, step=1, key="cdc_gap")

    if st.button("🔍 開始檢查", key="cdc_run", use_container_width=True):
        st.session_state.pop("cdc_result", None)
        logs = []
        try:
            if not str(backend_email or "").strip() or not str(backend_password or "").strip():
                raise ValueError("請先在上方輸入後台帳號密碼")
            memo.set_env(env)
            memo.set_runtime_credentials(backend_email.strip(), backend_password.strip())
            with st.spinner("查詢後台訂單中…"):
                session = memo.login()
                result = cdc.check(session, today, int(days), int(gap), log=logs.append)
            for p in result["pairs"]:
                p["電話查詢"] = cdc.phone_search_url(memo.BASE_URL, p["電話號碼"])
            st.session_state.cdc_result = {"result": result, "logs": logs, "gap": int(gap)}
        except Exception as exc:
            st.error(f"檢查失敗：{exc}")

    state = st.session_state.get("cdc_result")
    if not state:
        return
    result = state["result"]
    pairs = result["pairs"]
    st.caption(f"服務日期 {result['start']:%Y/%m/%d} ～ {result['end']:%Y/%m/%d}｜訂單 {result['orders']} 筆｜"
               f"相差 {state['gap']} 天以內 {len(pairs)} 組")
    with st.expander("查詢 LOG"):
        st.text("\n".join(state["logs"]) or "（無）")
    if not pairs:
        st.success("沒有日期接近的非代客預訂訂單。")
        return
    st.dataframe(
        pairs, use_container_width=True, hide_index=True,
        column_config={
            "LINE連結": st.column_config.LinkColumn("LINE連結", display_text="開啟對話"),
            "電話查詢": st.column_config.LinkColumn("電話查詢", display_text="後台訂單"),
        },
    )
