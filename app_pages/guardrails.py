"""Guardrails: the limits every decision is checked against, edited in place.

The preview recomputes the queue with the unsaved limits on every edit, so a
planner sees the effect before anything is written.
"""

import pandas as pd
from utils import labels, rules, store, ui

import streamlit as st

policies = store.load_policies()
proposals = store.load_proposals()
open_proposals = proposals[proposals["status"].isin(("pending", "held"))]
COLUMNS = ["auto_approve_limit", "order_cap", "max_change_pct", "min_confidence"]


def discard() -> None:
    st.session_state.policy_version = st.session_state.get("policy_version", 0) + 1


def counted(frame: pd.DataFrame, flag: str | None) -> int:
    """Low-risk proposals, or proposals with ``flag``."""
    if flag is None:
        return int(frame["low_risk"].sum())
    return int(frame["flags"].map(lambda flags: flag in flags).sum())


editor_col, preview_col = st.columns([3, 2])
with editor_col.container(border=True, height="stretch"):
    updated = policies["updated_at"].max()
    reviewer = policies.loc[policies["updated_at"].idxmax(), "updated_by"]
    reviewer = labels.REVIEWERS.get(reviewer, reviewer)
    ui.card_header(
        "按商品类别设置审批阈值",
        f"{reviewer} 于 {labels.month_day(updated)} 更新。编辑单元格并查看预览后保存。",
    )
    display_policies = policies[COLUMNS].rename(index=labels.CATEGORIES)
    edited = st.data_editor(
        display_policies,
        key=f"policies_{st.session_state.get('policy_version', 0)}",
        disabled=["_index"],
        column_config={
            "_index": st.column_config.TextColumn("商品类别"),
            "auto_approve_limit": st.column_config.NumberColumn(
                "快捷批准金额上限（美元）",
                format="localized",
                min_value=0,
                max_value=100_000,
                step=500,
                help="金额符合此上限且无其他风险的提案可一键批准。",
            ),
            "order_cap": st.column_config.NumberColumn(
                "订单金额上限（美元）",
                format="localized",
                min_value=1_000,
                max_value=500_000,
                step=1_000,
                help="超过此金额的订单无法批准。",
            ),
            "max_change_pct": st.column_config.NumberColumn(
                "须备注的数量变动阈值",
                format="%d%%",
                min_value=0,
                max_value=100,
                step=5,
                help="数量变动超过此比例时须填写备注。",
            ),
            "min_confidence": st.column_config.NumberColumn(
                "最低置信度",
                format="%d%%",
                min_value=50,
                max_value=99,
                step=1,
                help="低于此置信度的提案会被标记。",
            ),
        },
        alt="各商品类别的审批阈值",
    ).set_axis(policies.index)
    st.table(
        {
            ":material/auto_awesome: 快捷批准金额上限": "金额在上限内、置信度达标且无风险标记的提案可一键批准。",
            ":material/block: 订单金额上限": "超过此金额时，请减少订购数量或驳回提案。",
            ":material/edit_note: 须备注的数量变动阈值": "数量变动超过此比例时，须在审批日志中注明原因。",
            ":material/help: 最低置信度": "低于此置信度的提案会被标记，且不属于低风险提案。",
        },
        border="horizontal",
        alt="审批阈值说明",
    )

    problems = [
        f"**{labels.CATEGORIES.get(category, category)}**的快捷批准金额上限不能超过订单金额上限。"
        for category, row in edited.iterrows()
        if row["auto_approve_limit"] > row["order_cap"]
    ]
    for problem in problems:
        st.markdown(f":red[:material/error:] {problem}")
    changed = not edited.equals(policies[COLUMNS])
    with st.container(horizontal=True, horizontal_alignment="right"):
        st.button(
            "放弃更改",
            type="tertiary",
            icon=":material/undo:",
            on_click=discard,
            disabled=not changed,
            key="discard_policies",
        )
        save = st.button(
            "保存规则",
            type="primary",
            icon=":material/save:",
            disabled=not changed or bool(problems),
            key="save_policies",
        )

before = rules.enrich(open_proposals, policies)
after = rules.enrich(open_proposals, edited.assign(updated_by="", updated_at=updated))
with preview_col.container(border=True, height="stretch"):
    ui.card_header(
        "对待处理提案的影响",
        f"当前有 {len(open_proposals)} 条待审核或已暂缓提案，"
        + ("预览使用编辑后的规则。" if changed else "预览使用已保存的规则。"),
    )
    for label, flag, icon, color in (
        ("可一键批准的低风险提案", None, ":material/auto_awesome:", "normal"),
        ("超过订单金额上限", "Over cap", ":material/block:", "inverse"),
        ("低于最低置信度", "Low confidence", ":material/help:", "inverse"),
    ):
        now, then = counted(after, flag), counted(before, flag)
        st.metric(
            label,
            now,
            (now - then) if now != then else None,
            delta_color=color,
            delta_description="与已保存规则相比",
            icon=icon,
            border=True,
        )

# Checked again on the server: a disabled button is only a hint.
if save and changed and not problems:
    store.save_policies(edited, ui.reviewer())
    discard()
    st.toast("审批规则已保存，并已应用到审核队列。", icon=":material/shield:")
    st.rerun()
