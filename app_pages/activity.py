"""Activity: the audit log of every decision, and how far planners trust the agent."""

import pandas as pd
from utils import charts, labels, rules, store, ui

import streamlit as st

CHART_HEIGHT = 280

decisions = store.load_decisions()
recent = decisions[
    decisions["decided_at"] >= pd.Timestamp.today() - pd.Timedelta(days=30)
]
approved = recent[recent["action"].str.startswith("Approved")]
edited = recent[recent["action"] == "Approved with changes"]
edit_size = (edited["final_qty"] / edited["agent_qty"] - 1).abs().median() * 100

with st.container(horizontal=True):
    st.metric(
        "审批数量",
        f"{len(recent):,}",
        f"{recent['reviewer'].nunique()} 位计划员",
        delta_color="gray",
        delta_arrow="off",
        delta_description="近 30 天",
        icon=":material/fact_check:",
        border=True,
    )
    st.metric(
        "已批准金额",
        rules.money(approved["value"].sum()),
        f"{len(approved):,} 笔采购订单",
        delta_color="gray",
        delta_arrow="off",
        icon=":material/local_shipping:",
        border=True,
    )
    st.metric(
        "按建议批准率",
        f"{rules.acceptance(recent):.0%}",
        f"{len(edited) / max(len(recent), 1):.0%} 有调整",
        delta_color="gray",
        delta_arrow="off",
        icon=":material/smart_toy:",
        border=True,
    )
    st.metric(
        "典型数量变动",
        f"{edit_size:.0f}%",
        "调整数量时",
        delta_color="gray",
        delta_arrow="off",
        icon=":material/tune:",
        help="调整后批准的提案中，订购数量变动幅度的中位数。",
        border=True,
    )

trend_col, category_col = st.columns([3, 2])
with trend_col.container(border=True, height="stretch"):
    ui.card_header("每日审批数量", "按审批结果汇总补货提案")
    st.echarts_chart(
        charts.decisions_per_day(recent),
        height=CHART_HEIGHT,
        alt="每日审批数量及各结果分布",
    )
with category_col.container(border=True, height="stretch"):
    ui.card_header(
        "各类别建议采纳率",
        "按建议数量批准的提案占比",
    )
    st.echarts_chart(
        charts.acceptance_by_category(recent),
        height=CHART_HEIGHT,
        alt="各商品类别中按建议数量批准的提案占比",
    )

with st.container(border=True):
    controls = ui.card_header(
        "审批日志",
        "按时间倒序展示审批决定、建议数量和最终数量",
    )
    log = pd.DataFrame(
        {
            "decided_at": decisions["decided_at"],
            "po": decisions["proposal_id"],
            "product": decisions["product"],
            "location": decisions["location"],
            "reviewer": decisions["reviewer"],
            "action": decisions["action"],
            "agent_qty": decisions["agent_qty"],
            "final_qty": decisions["final_qty"],
            "change": (decisions["final_qty"] / decisions["agent_qty"] - 1) * 100,
            "value": decisions["value"],
            "note": decisions["note"].fillna(""),
        }
    )
    controls.download_button(
        "导出 CSV",
        log.to_csv(index=False),
        file_name="cairn_reorder_audit_log.csv",
        mime="text/csv",
        icon=":material/download:",
        on_click="ignore",
    )
    st.dataframe(
        log.assign(
            product=log["product"].replace(labels.PRODUCTS),
            location=log["location"].replace(labels.LOCATIONS),
            reviewer=log["reviewer"].replace(labels.REVIEWERS),
            action=[[labels.OUTCOMES[action]] for action in decisions["action"]],
        ),
        column_config={
            "_index": "行号",
            "decided_at": st.column_config.DatetimeColumn(
                "审批时间", format=labels.DATE_FORMAT, pinned=True
            ),
            "po": "采购单号",
            "product": "商品",
            "location": "配送中心",
            "reviewer": "审批人",
            "action": st.column_config.MultiselectColumn(
                "审批结果",
                options=[labels.OUTCOMES[action] for action in ui.ACTION_BADGES],
                color=list(ui.ACTION_BADGES.values()),
            ),
            "agent_qty": st.column_config.NumberColumn("建议数量", format="localized"),
            "final_qty": st.column_config.NumberColumn("最终数量", format="localized"),
            "change": st.column_config.NumberColumn("变动幅度", format="%+.0f%%"),
            "value": st.column_config.NumberColumn("金额（美元）", format="localized"),
            "note": st.column_config.TextColumn("备注", width="large"),
        },
        hide_index=True,
        height=420,
        alt="补货提案的审批日志",
    )
