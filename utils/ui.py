"""Shared UI pieces for Cairn Reorder desk: headers, badges, drafts, and the review drawer."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, TypeAlias, TypedDict

import streamlit as st
from utils import charts, labels, rules, store

if TYPE_CHECKING:
    import pandas as pd

    from streamlit.delta_generator import DeltaGenerator

BadgeColor: TypeAlias = Literal[
    "red", "orange", "yellow", "blue", "green", "violet", "gray", "primary"
]

PRIORITY_COLORS: dict[str, BadgeColor] = {
    "Critical": "red",
    "High": "orange",
    "Normal": "gray",
}
FLAG_COLORS: dict[str, BadgeColor] = {
    "Over cap": "red",
    "Low confidence": "orange",
    "New supplier": "violet",
    "Demand spike": "yellow",
    "Due today": "blue",
}
ACTION_BADGES: dict[str, BadgeColor] = {
    "Approved": "green",
    "Approved with changes": "blue",
    "Rejected": "orange",
    "Held": "gray",
}
REVIEW = ":material/side_navigation: 审核"


def reviewer() -> str:
    """The signed-in planner, or a guest name when the app has no sign-in."""
    name = st.user.get("name")
    return str(name) if name else "Guest planner"


def card_header(
    title: str, caption: str | None = None, *, help: str | None = None
) -> DeltaGenerator:
    """Render a card title row and return a right-aligned container for controls."""
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        with st.container(gap=None):
            st.markdown(f"**{title}**", help=help)
            if caption:
                st.caption(caption)
        controls = st.container(
            horizontal=True,
            horizontal_alignment="right",
            vertical_alignment="center",
            width="content",
        )
    return controls


class Draft(TypedDict, total=False):
    """An unsubmitted decision, with the queue table's column names."""

    order_qty: int | None
    decision: str | None  # Store the action code, independent of its display label.
    note: str | None


def drafts() -> dict[str, Draft]:
    """Unsubmitted decisions by proposal ID, kept across reruns and filters."""
    return st.session_state.setdefault("drafts", {})


def draft_quantity(proposal_id: str, proposal: pd.Series) -> int:
    """The drafted order quantity, or the agent's when there's no draft."""
    quantity = drafts().get(proposal_id, {}).get("order_qty")
    return int(proposal["proposed_qty"] if quantity is None else quantity)


def draft_decision(proposal_id: str, proposal: pd.Series) -> store.Decision | None:
    draft = drafts().get(proposal_id, {})
    action = draft.get("decision")
    if not action:
        return None
    return store.Decision(
        proposal_id=proposal_id,
        action=action.lower(),
        final_qty=draft_quantity(proposal_id, proposal),
        note=draft.get("note") or "",
    )


def _write(decision: store.Decision) -> bool:
    written, skipped = store.record_decisions([decision], reviewer())
    drafts().pop(decision.proposal_id, None)
    if skipped:
        st.toast(
            "此提案已处理，队列已更新。",
            icon=":material/sync_problem:",
        )
        return False
    st.toast(
        f"已{labels.DECISIONS[decision.action]} **{decision.proposal_id}**",
        icon=":material/check_circle:",
    )
    return written > 0


@st.dialog("审核补货提案", position="right", width=680, icon=":material/inventory:")
def review_drawer(proposal_id: str) -> None:
    proposals = rules.enrich(store.load_proposals(), store.load_policies())
    proposal = proposals.loc[proposal_id]
    policy = store.load_policies().loc[proposal["category"]]
    product = labels.PRODUCTS.get(proposal["product"], proposal["product"])
    location = labels.LOCATIONS.get(proposal["location"], proposal["location"])
    category = labels.CATEGORIES.get(proposal["category"], proposal["category"])
    supplier = labels.SUPPLIERS.get(proposal["supplier"], proposal["supplier"])

    # Dialogs scale headings down, so the product name uses the title size.
    st.title(product, anchor=False)
    with st.container(horizontal=True, gap="small"):
        st.badge(
            labels.PRIORITIES[proposal["priority"]],
            icon=":material/priority_high:",
            color=PRIORITY_COLORS[proposal["priority"]],
        )
        st.badge(proposal_id, icon=":material/receipt_long:", color="gray")
        st.badge(location, icon=":material/warehouse:", color="gray")
        st.badge(supplier, icon=":material/local_shipping:", color="gray")
        for flag in proposal["flags"]:
            st.badge(labels.FLAGS[flag], color=FLAG_COLORS[flag])

    cases = proposal["proposed_qty"] // proposal["case_pack"]
    with st.container(border=True):
        st.markdown(
            f":primary[:material/smart_toy:] 智能体建议订购 **{proposal['proposed_qty']:,} 件**"
            f"（{cases} 箱，每箱 {proposal['case_pack']} 件），合计 **{rules.money(proposal['value'])}**。"
            f"预计 **{labels.month_day(proposal['arrives'])}** 到货。若不补货，预计在 "
            f"**{labels.month_day(proposal['stockout_date'])}** 前后缺货。"
        )
        st.caption(
            f"置信度 {proposal['confidence']:.0%} · 截止于 "
            f"{labels.month_day(proposal['cutoff'])} {proposal['cutoff']:%H:%M} · "
            f"提案生成于 {labels.month_day(proposal['created_at'])} {proposal['created_at']:%H:%M}"
        )

    with st.container(horizontal=True):
        st.metric("现有库存", f"{proposal['on_hand']:,}", border=True)
        st.metric("每周需求", f"{proposal['weekly_forecast']:,.0f}", border=True)
        st.metric("库存可用天数", f"{proposal['days_to_stockout']:.0f}", border=True)
        st.metric("交货周期", f"{proposal['lead_time_days']} 天", border=True)

    draft = draft_decision(proposal_id, proposal)
    quantity = draft.final_qty if draft else int(proposal["proposed_qty"])

    with st.container(border=True):
        st.markdown("**库存预测**")
        st.echarts_chart(
            charts.stock_projection(proposal, quantity),
            height=240,
            alt=f"{product}在{location}下单和不下单时的库存预测",
        )
    with st.container(border=True):
        st.markdown("**需求预测**")
        st.echarts_chart(
            charts.demand(proposal),
            height=200,
            alt=f"{product}的每周销量及需求预测",
        )

    st.markdown("**智能体的建议依据**")
    for title, detail in proposal["reasoning"]:
        # A flagged step is still complete; its orange title draws the eye.
        label = f":orange[{title}]" if title.startswith(("风险提示", "Flagged")) else title
        with st.status(label, type="step", state="complete", expanded=True):
            st.markdown(detail)

    if proposal["status"] not in ("pending", "held"):
        reviewer_name = proposal["decided_by"]
        reviewer_name = labels.REVIEWERS.get(reviewer_name, reviewer_name)
        st.info(
            f"{reviewer_name}于 {labels.month_day(proposal['decided_at'])} "
            f"{proposal['decided_at']:%H:%M} "
            f"处理了此提案（{labels.STATUSES[proposal['status']]}）。",
            icon=":material/task_alt:",
        )
        return

    st.markdown("**审批决定**")
    with st.form(f"decide_{proposal_id}", border=False):
        final_qty = st.number_input(
            "订购数量",
            min_value=0,
            value=quantity,
            step=int(proposal["case_pack"]),
            help=f"须按整箱订购，每箱 {proposal['case_pack']} 件。"
            f"{category}的订单金额上限为 {rules.money(policy['order_cap'])}。",
            key=f"qty_{proposal_id}",
        )
        note = st.text_area(
            "备注",
            value=draft.note if draft else "",
            placeholder=f"驳回或数量变动超过 {policy['max_change_pct']:.0f}% 时必填",
            max_chars=300,
            height=80,
            key=f"note_{proposal_id}",
        )
        with st.container(horizontal=True, horizontal_alignment="right"):
            reject = st.form_submit_button(
                labels.DECISIONS["reject"],
                icon=":material/block:",
                key=f"reject_{proposal_id}",
            )
            hold = st.form_submit_button(
                labels.DECISIONS["hold"],
                icon=":material/pause_circle:",
                type="tertiary",
                key=f"hold_{proposal_id}",
            )
            approve = st.form_submit_button(
                labels.DECISIONS["approve"],
                icon=":material/check:",
                type="primary",
                key=f"approve_{proposal_id}",
            )
    action = "approve" if approve else "reject" if reject else "hold" if hold else None
    if action:
        decision = store.Decision(
            proposal_id=proposal_id,
            action=action,
            final_qty=int(final_qty or 0),
            note=note or "",
        )
        problem = rules.validate(decision, proposal, store.load_policies())
        if problem:
            st.error(problem, icon=":material/error:")
        else:
            _write(decision)
            st.rerun()
