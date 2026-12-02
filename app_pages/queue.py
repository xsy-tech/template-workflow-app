"""Review queue: approve, adjust, hold, or reject the agent's purchase orders.

Edits in the table are drafts kept in Session State by proposal ID, so they
survive filtering and searching. Nothing is written until the planner submits,
and every draft is validated on the server first.
"""

from datetime import date

import pandas as pd
from utils import labels, rules, seed, store, ui

import streamlit as st

EDITOR_HEIGHT = 492
OPEN = ("pending", "held")
VIEWS = {"Awaiting review": ("pending",), "On hold": ("held",), "Decided": None}
VIEW_LABELS = {"Awaiting review": "待审核", "On hold": "已暂缓", "Decided": "已处理"}
DECISION_ACTIONS = {label: action for action, label in labels.DECISIONS.items()}

policies = store.load_policies()
queue = rules.enrich(store.load_proposals(), policies)
decisions = store.load_decisions()
today = pd.Timestamp(date.today())


def sync_drafts(ids: list[str], key: str) -> None:
    """Copy the table's edits into the drafts, keyed by proposal ID."""
    for position, changes in st.session_state[key]["edited_rows"].items():
        if "decision" in changes:
            action = DECISION_ACTIONS.get(changes["decision"])
            changes = {**changes, "decision": action}
        ui.drafts().setdefault(ids[int(position)], {}).update(changes)


def reset_editor() -> None:
    # A new key gives the table a fresh state; the drafts hold the edits.
    st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1


def accept_low_risk(ids: list[str]) -> None:
    for proposal_id in ids:
        ui.drafts()[proposal_id] = {
            "decision": "approve",
            "order_qty": int(queue.loc[proposal_id, "proposed_qty"]),
            "note": "",
        }
    reset_editor()


def clear_drafts() -> None:
    ui.drafts().clear()
    reset_editor()


def submit(ready: list[store.Decision]) -> None:
    # Validate again on the server: a disabled button is only a hint.
    current = store.load_policies()
    ready = [
        decision
        for decision in ready
        if rules.validate(decision, queue.loc[decision.proposal_id], current) is None
    ]
    written, skipped = store.record_decisions(ready, ui.reviewer())
    for decision in ready:
        ui.drafts().pop(decision.proposal_id, None)
    reset_editor()
    approved = sum(decision.action == "approve" for decision in ready)
    message = f"已提交 {written} 项审批"
    if approved:
        message += f" · 已发送 {approved} 笔采购订单"
    if skipped:
        message += f" · {skipped} 项已处理"
    st.toast(message, icon=":material/send:")


# KPI row
open_queue = queue[queue["status"].isin(OPEN)]
due_today = open_queue[open_queue["cutoff"].dt.normalize() == today]
decided_today = decisions[decisions["decided_at"].dt.normalize() == today]
approved_today = decided_today[decided_today["action"].str.startswith("Approved")]
recent = decisions[decisions["decided_at"] >= today - pd.Timedelta(days=30)]
earlier = recent[recent["decided_at"] < today - pd.Timedelta(days=15)]
later = recent[recent["decided_at"] >= today - pd.Timedelta(days=15)]
critical = int((open_queue["priority"] == "Critical").sum())
trend = (rules.acceptance(later) - rules.acceptance(earlier)) * 100

with st.container(horizontal=True):
    st.metric(
        "待处理提案",
        len(open_queue),
        f"{critical} 项紧急" if critical else 0,
        delta_color="red" if critical else "gray",
        delta_arrow="off",
        icon=":material/inbox:",
        border=True,
    )
    st.metric(
        "待处理金额",
        rules.money(open_queue["value"].sum()),
        f"{int(open_queue['low_risk'].sum())} 项低风险",
        delta_color="gray",
        delta_arrow="off",
        icon=":material/payments:",
        help="低风险提案符合该类别的快捷批准金额和置信度要求，且没有供应商或需求风险。",
        border=True,
    )
    st.metric(
        "今日截止",
        len(due_today),
        f"{due_today['cutoff'].min():%H:%M} 截止" if len(due_today) else 0,
        delta_color="orange" if len(due_today) else "gray",
        delta_arrow="off",
        icon=":material/schedule:",
        border=True,
    )
    st.metric(
        "今日已批准金额",
        rules.money(approved_today["value"].sum()),
        f"{len(approved_today)} 笔订单",
        delta_color="gray",
        delta_arrow="off",
        icon=":material/local_shipping:",
        border=True,
    )
    st.metric(
        "建议采纳率",
        f"{rules.acceptance(recent):.0%}",
        f"{trend:+.0f} 个百分点",
        delta_description="近 15 天",
        icon=":material/smart_toy:",
        help="近 30 天按建议数量批准的提案占比。",
        border=True,
    )

# Streamlit binds the displayed labels. Seed widget values from older English links.
if "view" not in st.session_state:
    old_view = st.query_params.get("view")
    if old_view in VIEWS:
        st.session_state.view = old_view
if "category" not in st.session_state:
    old_categories = [
        category
        for category in st.query_params.get_all("category")
        if category in labels.CATEGORIES
    ]
    if old_categories:
        st.session_state.category = old_categories

# Toolbar with filters bound to the URL
with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
    view = st.segmented_control(
        "队列视图",
        list(VIEWS),
        default="Awaiting review",
        format_func=VIEW_LABELS.__getitem__,
        required=True,
        key="view",
        bind="query-params",
        label_visibility="collapsed",
    )
    categories = st.pills(
        "商品类别",
        seed.CATEGORIES,
        format_func=labels.CATEGORIES.__getitem__,
        selection_mode="multi",
        key="category",
        bind="query-params",
        label_visibility="collapsed",
    )
    search = st.text_input(
        "搜索",
        placeholder="搜索商品、商品编码、供应商或采购单",
        type="search",
        live=True,
        icon=":material/search:",
        key="search",
        label_visibility="collapsed",
        width=320,
    )

statuses = VIEWS[view]
rows = (
    queue[queue["status"].isin(statuses)]
    if statuses
    else queue[~queue["status"].isin(OPEN)]
)
if categories:
    rows = rows[rows["category"].isin(categories)]
if search:
    display_names = (
        rows["product"].replace(labels.PRODUCTS)
        + " "
        + rows["location"].replace(labels.LOCATIONS)
        + " "
        + rows["supplier"].replace(labels.SUPPLIERS)
    )
    haystack = (
        rows.index.to_series()
        + " "
        + rows[["product", "sku", "supplier", "location"]].agg(" ".join, axis=1)
        + " "
        + display_names
    )
    rows = rows[haystack.str.contains(search, case=False, regex=False)]
priority_rank = {priority: rank for rank, priority in enumerate(seed.PRIORITIES)}
rows = rows.sort_values(
    ["priority", "cutoff", "days_to_stockout"],
    key=lambda column: (
        column.map(priority_rank) if column.name == "priority" else column
    ),
)

if rows.empty:
    st.info(
        "暂无匹配提案。请选择其他视图，或清除筛选条件和搜索关键词。",
        icon=":material/inbox:",
    )
    st.stop()

# Short lists get a short table: about 32px per row, plus the header and borders.
table_height = min(EDITOR_HEIGHT, 32 * (len(rows) + 1) + 4)

if statuses is None:
    # Decided proposals are read-only.
    decided = pd.DataFrame(
        {
            "review": ui.REVIEW,
            "po": rows.index,
            "product": rows["product"].replace(labels.PRODUCTS),
            "location": rows["location"].replace(labels.LOCATIONS),
            "status": [[labels.STATUSES[status]] for status in rows["status"]],
            "final_qty": rows["final_qty"],
            "value": rows["final_qty"] * rows["unit_cost"],
            "decided_by": rows["decided_by"].replace(labels.REVIEWERS),
            "decided_at": rows["decided_at"],
            "note": rows["note"].fillna(""),
        }
    )
    st.dataframe(
        decided,
        column_config={
            "_index": "行号",
            "review": st.column_config.ButtonColumn(
                "审核", type="tertiary", pinned=True, key="decided_click"
            ),
            "po": st.column_config.TextColumn("采购单号", pinned=True),
            "product": st.column_config.TextColumn("商品", pinned=True),
            "location": "配送中心",
            "status": st.column_config.MultiselectColumn(
                "审批决定",
                options=list(labels.STATUSES.values()),
                color=["green", "gray", "orange"],
            ),
            "final_qty": st.column_config.NumberColumn("订购数量", format="localized"),
            "value": st.column_config.NumberColumn("金额（美元）", format="localized"),
            "decided_by": "审批人",
            "decided_at": st.column_config.DatetimeColumn(
                "审批时间", format=labels.DATE_FORMAT
            ),
            "note": st.column_config.TextColumn("备注", width="large"),
        },
        hide_index=True,
        height=table_height,
        alt="今日已处理的补货提案",
    )
    click = st.session_state.get("decided_click")
    if click is not None:
        ui.review_drawer(decided["po"].iloc[click.row])
    st.stop()

drafts = ui.drafts()
ids = list(rows.index)
editor_key = f"queue_{st.session_state.get('editor_version', 0)}"
order_qty = [ui.draft_quantity(pid, rows.loc[pid]) for pid in ids]
table = pd.DataFrame(
    {
        "review": ui.REVIEW,
        "product": rows["product"].replace(labels.PRODUCTS),
        "location": rows["location"].replace(labels.LOCATIONS),
        "priority": [[labels.PRIORITIES[priority]] for priority in rows["priority"]],
        "days_left": rows["days_to_stockout"].astype(int),
        "agent_qty": rows["proposed_qty"],
        "order_qty": order_qty,
        "value": [qty * cost for qty, cost in zip(order_qty, rows["unit_cost"])],
        "decision": [
            labels.DECISIONS.get((drafts.get(pid, {}).get("decision") or "").lower())
            for pid in ids
        ],
        "note": [drafts.get(pid, {}).get("note") or "" for pid in ids],
        "confidence": (rows["confidence"] * 100).round(),
        "flags": [[labels.FLAGS[flag] for flag in flags] for flags in rows["flags"]],
        "po": ids,
    },
    index=rows.index,
)
st.data_editor(
    table,
    key=editor_key,
    on_change=sync_drafts,
    args=(ids, editor_key),
    column_config={
        "_index": "提案编号",
        "review": st.column_config.ButtonColumn(
            "审核",
            type="tertiary",
            pinned=True,
            key="review_click",
            help="查看智能体的建议依据并审核提案",
        ),
        "product": st.column_config.TextColumn("商品", pinned=True),
        "location": st.column_config.TextColumn("配送中心", width="small"),
        "priority": st.column_config.MultiselectColumn(
            "优先级",
            options=[labels.PRIORITIES[priority] for priority in seed.PRIORITIES],
            color=[ui.PRIORITY_COLORS[p] for p in seed.PRIORITIES],
            width="small",
        ),
        "days_left": st.column_config.NumberColumn(
            "库存可用天数",
            format="%d 天",
            help="按当前需求预测计算的缺货前天数",
            width="small",
        ),
        "agent_qty": st.column_config.NumberColumn(
            "建议数量",
            format="localized",
            help="智能体建议订购的件数",
            width="small",
        ),
        "order_qty": st.column_config.NumberColumn(
            "订购数量",
            format="localized",
            min_value=0,
            max_value=100_000,
            step=1,
            help="可调整订购数量，须按整箱订购。",
        ),
        "value": st.column_config.NumberColumn("金额（美元）", format="localized"),
        "decision": st.column_config.SelectboxColumn(
            "审批决定",
            options=list(labels.DECISIONS.values()),
            help="选择批准、暂缓或驳回，然后在下方提交。",
        ),
        "note": st.column_config.TextColumn(
            "备注", max_chars=300, width="medium", help="填写调整数量或驳回的原因"
        ),
        "confidence": st.column_config.ProgressColumn(
            "置信度", min_value=0, max_value=100, format="%d%%", width="small"
        ),
        "flags": st.column_config.MultiselectColumn(
            "风险标记",
            options=[labels.FLAGS[flag] for flag in rules.FLAGS],
            color=[ui.FLAG_COLORS[flag] for flag in rules.FLAGS],
            width="medium",
        ),
        "po": st.column_config.TextColumn("采购单号", width="small"),
    },
    placeholder="请选择",
    disabled=[
        column
        for column in table.columns
        if column not in ("order_qty", "decision", "note")
    ],
    hide_index=True,
    height=table_height,
    alt="补货智能体提出的采购单，可编辑订购数量、审批决定和备注",
)
# Decision bar: what will be written, and anything that blocks it
open_ids = set(queue.index[queue["status"].isin(OPEN)])
ready: list[store.Decision] = []
problems: list[str] = []
for proposal_id in list(drafts):
    if proposal_id not in open_ids:
        drafts.pop(proposal_id)
        continue
    decision = ui.draft_decision(proposal_id, queue.loc[proposal_id])
    if decision is None:
        continue
    problem = rules.validate(decision, queue.loc[proposal_id], policies)
    if problem:
        product = queue.loc[proposal_id, "product"]
        product = labels.PRODUCTS.get(product, product)
        problems.append(f"**{proposal_id}** {product} · {problem}")
    ready.append(decision)
low_risk = [
    pid
    for pid in ids
    if rows.loc[pid, "low_risk"]
    and rows.loc[pid, "status"] == "pending"
    and pid not in drafts
]

with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="center"):
        if ready:
            approvals = [d for d in ready if d.action == "approve"]
            value = sum(
                d.final_qty * queue.loc[d.proposal_id, "unit_cost"] for d in approvals
            )
            counts = {
                action: sum(d.action == action for d in ready)
                for action in ("approve", "hold", "reject")
            }
            parts = [
                f"{labels.DECISIONS[action]} {n} 项" for action, n in counts.items() if n
            ]
            st.markdown(
                f":primary[:material/edit_note:] **{len(ready)} 项待提交** · "
                f"{'、'.join(parts)} · 订单金额 {rules.money(value)}"
            )
        else:
            st.markdown(
                ":gray[:material/edit_note:] 在表格中选择**审批决定**，或点开**审核**查看建议依据。"
            )
        with st.container(
            horizontal=True, horizontal_alignment="right", width="content"
        ):
            # Opens the drawer for the top row, so a planner (or an agent using
            # the app) can work through the queue one proposal at a time.
            review_next = st.button(
                "审核下一项",
                icon=":material/play_arrow:",
                type="tertiary",
                help="打开当前视图中最紧急的提案",
                key="review_next",
            )
            st.button(
                f"批准 {len(low_risk)} 项低风险提案" if low_risk else "批准低风险提案",
                icon=":material/auto_awesome:",
                type="tertiary",
                on_click=accept_low_risk,
                args=(low_risk,),
                disabled=not low_risk,
                help="按建议数量批准当前显示的所有低风险提案",
                key="accept_low_risk",
            )
            st.button(
                "清除草稿",
                icon=":material/close:",
                type="tertiary",
                on_click=clear_drafts,
                disabled=not drafts,
                key="clear_drafts",
            )
            st.button(
                f"提交 {len(ready)} 项" if ready else "提交",
                icon=":material/send:",
                type="primary",
                on_click=submit,
                args=(ready,),
                disabled=not ready or bool(problems),
                key="submit",
            )
    for problem in problems:
        st.markdown(f":red[:material/error:] {problem}")

click = st.session_state.get("review_click")
if click is not None:
    ui.review_drawer(ids[click.row])
elif review_next:
    ui.review_drawer(ids[0])
