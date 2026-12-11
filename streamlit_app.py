"""Cairn Reorder desk: planners review the purchase orders an AI agent proposes.

A workflow app: the decision happens in the same app as the data. Every
morning a replenishment agent proposes purchase orders and explains each one.
Planners adjust quantities and approve, hold, or reject them in an editable
table or a review drawer. Every decision is validated against guardrails on
the server and written back to the database, so the queue, the audit log, and
the agent's scorecard stay current.

Demonstrates:
- ``st.data_editor`` as a review queue: editable quantities, a decision
  ``SelectboxColumn``, notes, badge columns, and a ``ButtonColumn`` that opens
  a review drawer (``@st.dialog(position="right")``)
- Server-side validation (whole cases, order caps, notes for large changes and
  rejections) before writeback through ``st.connection`` (SQLAlchemy on PostgreSQL)
- The agent's reasoning as an ``st.status(type="step")`` timeline, plus stock
  projection and demand charts with ``st.echarts_chart``
- Guardrails edited in place with a live preview of their effect on the queue
- Filters bound to the URL with ``bind="query-params"``, live search, and an
  audit log with CSV export
- A teal light/dark brand theme with a CVD-checked chart palette that the
  charts take their colors from

All data is synthetic. PostgreSQL keeps each browser session's demo data isolated.
"""

from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from utils import labels, seed, store

import streamlit as st

st.set_page_config(
    page_title="凯恩补货审批台",
    page_icon=":material/inventory:",
    layout="wide",
)

# Without a sidebar, the header shows the full logo, so there is no icon_image.
STATIC = Path(__file__).parent / "static"
st.html(STATIC / "streamlit-zh.html", unsafe_allow_javascript=True)
logo_variant = "dark" if st.context.theme.type == "dark" else "light"
st.logo(STATIC / f"logo-{logo_variant}.svg", size="large")

try:
    store.ensure_ready()
except store.DatabaseConfigurationError:
    st.error("请通过 REORDER_DESK_DATABASE_URL 配置外部 PostgreSQL。")
    st.stop()
except SQLAlchemyError:
    st.error("无法连接或初始化审批数据。请检查外部 PostgreSQL 连接和数据表。")
    st.stop()

page = st.navigation(
    [
        st.Page(
            "app_pages/queue.py",
            title="待审核队列",
            icon=":material/inbox:",
            default=True,
        ),
        st.Page("app_pages/activity.py", title="审批记录", icon=":material/history:"),
        st.Page(
            "app_pages/guardrails.py", title="审批规则", icon=":material/shield:"
        ),
    ],
    position="top",
)

proposals = store.load_proposals()
pending = proposals[proposals["status"] == "pending"]
run = proposals["created_at"].min()


def reset_demo() -> None:
    store.reset_demo()
    st.session_state.pop("drafts", None)
    st.toast("已重置为今日的补货提案", icon=":material/restart_alt:")


with st.container(horizontal=True, vertical_alignment="center"):
    with st.container(gap=None):
        st.title(page.title, icon=page.icon, anchor=False)
        st.caption(
            f"补货智能体运行于 {labels.month_day(run)} {run:%H:%M} · "
            f"{proposals['location'].nunique()} 个配送中心共 {len(proposals)} 条提案 · "
            f"{len(pending)} 条待审核"
        )
    with st.container(
        horizontal=True,
        horizontal_alignment="right",
        vertical_alignment="center",
        width="content",
    ):
        st.badge("智能体已完成运行", icon=":material/smart_toy:", color="green")
        action = st.menu_button(
            ":material/more_vert:",
            [":material/restart_alt: 重置演示数据"],
            type="tertiary",
            help="更多选项",
            key="app_menu",
        )
if action:
    reset_demo()
    st.rerun()

page.run()

st.caption(
    f"演示数据包含 {len(seed.ITEMS)} 种商品和 {len(seed.LOCATIONS)} 个配送中心。"
    "审批结果仅保存在当前会话，新会话从今日的补货提案开始。"
)
