"""Session-scoped reads and writeback on externally provisioned PostgreSQL."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, cast

import pandas as pd
from sqlalchemy import CursorResult, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

import streamlit as st
from streamlit.connections import SQLConnection
from utils import seed

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

ACTIONS = {"approve": "Approved", "hold": "Held", "reject": "Rejected"}
STATUSES = {"approve": "approved", "hold": "held", "reject": "rejected"}

class DatabaseConfigurationError(ValueError):
    pass


def connection() -> SQLConnection:
    """Use one pooled connection per app and scope all rows by session ID."""
    dsn = os.environ.get("REORDER_DESK_DATABASE_URL", "")
    try:
        url = make_url(dsn)
    except ArgumentError:
        raise DatabaseConfigurationError("Invalid PostgreSQL DSN.") from None
    if url.drivername not in ("postgresql", "postgresql+psycopg") or not url.host or not url.database:
        raise DatabaseConfigurationError("An external PostgreSQL host and database are required.")
    return st.connection(
        "reorder_desk",
        type="sql",
        url=url.set(drivername="postgresql+psycopg"),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )


def _session_id() -> str:
    if "reorder_session_id" not in st.session_state:
        st.session_state.reorder_session_id = uuid.uuid4().hex
    return st.session_state.reorder_session_id


def _insert(session: Session, table: str, rows: list[dict[str, object]]) -> None:
    if not rows:
        return
    session_id = _session_id()
    rows = [{**row, "session_id": session_id} for row in rows]
    columns = list(rows[0])
    session.execute(
        text(
            f"INSERT INTO {table} ({', '.join(columns)}) "
            f"VALUES ({', '.join(f':{column}' for column in columns)})"
        ),
        rows,
    )


def _seed_session(today: date, *, force: bool) -> None:
    scope = {"session_id": _session_id(), "today": today, "force": force}
    with connection().session as session:
        session.execute(
            text("INSERT INTO reorder_sessions (id) VALUES (:session_id) ON CONFLICT (id) DO NOTHING"),
            scope,
        )
        result = session.execute(
            text(
                "UPDATE reorder_sessions SET seeded_for = :today WHERE id = :session_id "
                "AND (seeded_for IS DISTINCT FROM :today OR :force)"
            ),
            scope,
        )
        if cast("CursorResult[Any]", result).rowcount == 0:
            return
        for table in ("reorder_proposals", "reorder_decisions", "reorder_policies"):
            session.execute(text(f"DELETE FROM {table} WHERE session_id = :session_id"), scope)
        generation = uuid.uuid4().hex
        _insert(
            session,
            "reorder_proposals",
            [{**row, "generation": generation} for row in seed.proposals(today)],
        )
        _insert(session, "reorder_decisions", seed.decision_history(today))
        _insert(
            session,
            "reorder_policies",
            [
                {
                    "category": category,
                    "auto_approve_limit": auto,
                    "order_cap": cap,
                    "max_change_pct": change,
                    "min_confidence": confidence,
                    "updated_by": "Cairn planning",
                    "updated_at": f"{today:%Y-%m-01}T09:00:00",
                }
                for category, (auto, cap, change, confidence) in seed.DEFAULT_POLICIES.items()
            ],
        )
        session.commit()


def reset_demo(today: date | None = None) -> None:
    """Replace the current session's data with a fresh run and history."""
    _seed_session(today or date.today(), force=True)


def ensure_ready() -> None:
    """Seed the current session when it first loads or the date rolls over."""
    _seed_session(date.today(), force=False)


def _read(sql: str) -> pd.DataFrame:
    with connection().engine.connect() as db:
        frame = pd.read_sql(text(sql), db, params={"session_id": _session_id()})
    return frame.drop(columns="session_id")


def load_proposals() -> pd.DataFrame:
    frame = _read("SELECT * FROM reorder_proposals WHERE session_id = :session_id")
    for column in ("created_at", "cutoff", "decided_at"):
        frame[column] = pd.to_datetime(frame[column])
    for column in ("reasoning", "history", "forecast"):
        frame[column] = frame[column].map(json.loads)
    return frame.set_index("id")


def load_decisions() -> pd.DataFrame:
    frame = _read(
        "SELECT * FROM reorder_decisions WHERE session_id = :session_id ORDER BY decided_at DESC"
    )
    frame["decided_at"] = pd.to_datetime(frame["decided_at"])
    return frame


def load_policies() -> pd.DataFrame:
    frame = _read("SELECT * FROM reorder_policies WHERE session_id = :session_id")
    frame["updated_at"] = pd.to_datetime(frame["updated_at"])
    return frame.set_index("category").loc[seed.CATEGORIES]


@dataclass(frozen=True)
class Decision:
    proposal_id: str
    action: str  # A key of ACTIONS
    final_qty: int
    note: str


def record_decisions(decisions: list[Decision], reviewer: str) -> tuple[int, int]:
    """Write decisions back and log them. Returns (written, already decided).

    A final decision or a proposal replaced by a reset is skipped.
    """
    proposals = load_proposals()
    now = datetime.now().isoformat(timespec="seconds")
    written = 0
    with connection().session as session:
        for decision in decisions:
            row = proposals.loc[decision.proposal_id]
            action = ACTIONS[decision.action]
            if action == "Approved" and decision.final_qty != row["proposed_qty"]:
                action = "Approved with changes"
            final = 0 if decision.action == "reject" else decision.final_qty
            result = session.execute(
                text(
                    "UPDATE reorder_proposals SET status = :status, final_qty = :final, "
                    "decided_by = :reviewer, decided_at = :now, note = :note "
                    "WHERE session_id = :session_id AND id = :id AND generation = :generation "
                    "AND status IN ('pending', 'held')"
                ),
                {
                    "status": STATUSES[decision.action],
                    "final": final,
                    "reviewer": reviewer,
                    "now": now,
                    "note": decision.note or None,
                    "id": decision.proposal_id,
                    "session_id": _session_id(),
                    "generation": row["generation"],
                },
            )
            if not cast("CursorResult[Any]", result).rowcount:
                continue
            written += 1
            _insert(
                session,
                "reorder_decisions",
                [
                    {
                        "proposal_id": decision.proposal_id,
                        "decided_at": now,
                        "reviewer": reviewer,
                        "action": action,
                        "product": row["product"],
                        "category": row["category"],
                        "location": row["location"],
                        "agent_qty": int(row["proposed_qty"]),
                        "final_qty": final,
                        "value": final * float(row["unit_cost"]),
                        "note": decision.note or None,
                    }
                ],
            )
        session.commit()
    return written, len(decisions) - written


def save_policies(policies: pd.DataFrame, reviewer: str) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with connection().session as session:
        for category, row in policies.iterrows():
            session.execute(
                text(
                    "UPDATE reorder_policies SET auto_approve_limit = :auto, order_cap = :cap, "
                    "max_change_pct = :change, min_confidence = :confidence, "
                    "updated_by = :reviewer, updated_at = :now "
                    "WHERE session_id = :session_id AND category = :category"
                ),
                {
                    "auto": float(row["auto_approve_limit"]),
                    "cap": float(row["order_cap"]),
                    "change": float(row["max_change_pct"]),
                    "confidence": float(row["min_confidence"]),
                    "reviewer": reviewer,
                    "now": now,
                    "category": category,
                    "session_id": _session_id(),
                },
            )
        session.commit()
