"""Guardrails for Cairn Reorder desk: risk flags, low-risk proposals, and validation.

Every check runs on the server before anything is written. The table's
column limits only help people enter valid values; these rules decide.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from utils import labels

if TYPE_CHECKING:
    from utils import store

FLAGS = ["Over cap", "Low confidence", "New supplier", "Demand spike", "Due today"]


def money(value: float) -> str:
    if abs(value) >= 1e4:
        return f"{value / 1e4:,.1f} 万美元"
    return f"{value:,.0f} 美元"


def enrich(proposals: pd.DataFrame, policies: pd.DataFrame) -> pd.DataFrame:
    """Add value, days to stockout, risk flags, and the low-risk mark."""
    frame = proposals.copy()
    policy = policies.loc[frame["category"]].set_axis(frame.index)
    today = date.today()
    frame["value"] = frame["proposed_qty"] * frame["unit_cost"]
    frame["days_to_stockout"] = (
        (frame["on_hand"] + frame["on_order"]) / (frame["weekly_forecast"] / 7)
    ).round()
    frame["arrives"] = pd.Timestamp(today) + pd.to_timedelta(
        frame["lead_time_days"], unit="D"
    )
    frame["stockout_date"] = pd.Timestamp(today) + pd.to_timedelta(
        frame["days_to_stockout"], unit="D"
    )
    checks = {
        "Over cap": frame["value"] > policy["order_cap"],
        "Low confidence": frame["confidence"] * 100 < policy["min_confidence"],
        "New supplier": frame["new_supplier"].astype(bool),
        "Demand spike": frame["demand_spike"].astype(bool),
        "Due today": frame["cutoff"].dt.date == today,
    }
    frame["flags"] = [
        [flag for flag in FLAGS if checks[flag].loc[proposal]]
        for proposal in frame.index
    ]
    frame["low_risk"] = (
        (frame["value"] <= policy["auto_approve_limit"])
        & ~checks["Over cap"]
        & ~checks["Low confidence"]
        & ~checks["New supplier"]
        & ~checks["Demand spike"]
    )
    return frame


def validate(
    decision: store.Decision, proposal: pd.Series, policies: pd.DataFrame
) -> str | None:
    """Why ``decision`` can't be written, or ``None`` when it can."""
    policy = policies.loc[proposal["category"]]
    if decision.action == "reject":
        return None if decision.note.strip() else "请填写驳回原因。"
    if decision.action == "hold":
        return None
    quantity = decision.final_qty
    if quantity <= 0:
        return "请至少订购一箱，或驳回提案。"
    if quantity % proposal["case_pack"]:
        return f"订购数量须为整箱，每箱 {proposal['case_pack']} 件。"
    value = quantity * proposal["unit_cost"]
    if value > policy["order_cap"]:
        category = labels.CATEGORIES.get(proposal["category"], proposal["category"])
        return f"{money(value)} 超过{category}的订单上限 {money(policy['order_cap'])}。"
    change = abs(quantity / proposal["proposed_qty"] - 1) * 100
    if change > policy["max_change_pct"] and not decision.note.strip():
        return f"数量变动超过 {policy['max_change_pct']:.0f}%，请填写原因。"
    return None


def acceptance(decisions: pd.DataFrame) -> float:
    """Share of decisions that approved the agent's proposal unchanged."""
    if decisions.empty:
        return float("nan")
    return float(np.mean(decisions["action"] == "Approved"))
