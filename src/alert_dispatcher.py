"""KRI alert dispatcher generating Slack/Teams webhook payloads (dry-run by default)."""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import DEFAULT_ALERT_PAYLOAD_PATH, SQL_KRI_QUERIES_PATH, get_database_url
from src.db import create_db_engine, init_schema, load_named_sql_queries, query_dataframe

_SEVERITY_RANK: dict[str, int] = {"GREEN": 0, "AMBER": 1, "RED": 2}


def build_kri_alert_payload(
    database_url: str | None = None,
    reporting_date: str | None = None,
) -> dict[str, Any]:
    """Build Slack and Microsoft Teams compatible alert payloads for RED/escalated KRIs."""
    resolved_url = get_database_url(database_url)
    queries = load_named_sql_queries(SQL_KRI_QUERIES_PATH)
    generated_at = datetime.now(UTC).isoformat(timespec="seconds")

    engine = create_db_engine(resolved_url)
    try:
        init_schema(engine)
        trends_df = query_dataframe(engine, queries["kri_period_trends"])
    finally:
        engine.dispose()

    if trends_df.empty:
        return {
            "generated_at": generated_at,
            "reporting_date": reporting_date or "unmeasured",
            "alert_count": 0,
            "alerts": [],
            "slack_blocks": [],
            "teams_facts": [],
        }

    target_date = (
        reporting_date
        if reporting_date is not None
        else str(trends_df["reporting_date"].astype(str).max())
    )
    sub = trends_df[trends_df["reporting_date"].astype(str) == target_date]

    alerts: list[dict[str, Any]] = []
    for _, row in sub.iterrows():
        curr_status = str(row["alert_status"])
        prev_raw = row["prev_alert_status"]
        prev_status = str(prev_raw) if prev_raw is not None and not pd.isna(prev_raw) else None
        escalated = (
            prev_status is not None
            and _SEVERITY_RANK.get(curr_status, 0) > _SEVERITY_RANK.get(prev_status, 0)
        )
        if curr_status == "RED" or escalated:
            qoq = row["qoq_change"]
            alerts.append(
                {
                    "kri_code": str(row["kri_code"]),
                    "kri_name": str(row["kri_name"]),
                    "kri_value": float(row["kri_value"]),
                    "prev_alert_status": prev_status,
                    "alert_status": curr_status,
                    "trigger_type": "ESCALATION" if escalated else "CRITICAL",
                    "qoq_change": None if qoq is None or pd.isna(qoq) else float(qoq),
                }
            )

    header_text = f"KRI Risk Alerts — {target_date} ({len(alerts)} active triggers)"
    slack_blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": header_text}},
    ]
    teams_facts: list[dict[str, str]] = []
    for alert in alerts:
        transition = (
            f"{alert['prev_alert_status']} -> {alert['alert_status']}"
            if alert["prev_alert_status"]
            else alert["alert_status"]
        )
        line = (
            f"[{alert['trigger_type']}] {alert['kri_code']} ({alert['kri_name']}): "
            f"{alert['kri_value']:.2f} ({transition})"
        )
        slack_blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": line}})
        teams_facts.append({"name": alert["kri_code"], "value": line})

    return {
        "generated_at": generated_at,
        "reporting_date": target_date,
        "alert_count": len(alerts),
        "alerts": alerts,
        "slack_blocks": slack_blocks,
        "teams_facts": teams_facts,
    }


def dispatch_kri_alerts(
    database_url: str | None = None,
    reporting_date: str | None = None,
    output_path: Path | None = DEFAULT_ALERT_PAYLOAD_PATH,
    webhook_url: str | None = None,
    send: bool = False,
) -> dict[str, Any]:
    """Generate alert payload and write JSON in dry-run mode (or POST when send=True)."""
    payload = build_kri_alert_payload(database_url=database_url, reporting_date=reporting_date)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    target_webhook = webhook_url or os.getenv("ALERT_WEBHOOK_URL")
    delivered = False
    mode = "dry_run"
    if send and target_webhook:
        req = urllib.request.Request(
            target_webhook,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            delivered = 200 <= int(resp.status) < 300
        mode = "webhook"

    return {
        "reporting_date": payload["reporting_date"],
        "alert_count": payload["alert_count"],
        "output_path": str(output_path) if output_path is not None else None,
        "mode": mode,
        "delivered": delivered,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build and optionally dispatch Slack/Teams KRI alert payloads."
    )
    parser.add_argument("--db-url", type=str, default=None)
    parser.add_argument("--reporting-date", type=str, default=None)
    parser.add_argument("--output", type=Path, default=DEFAULT_ALERT_PAYLOAD_PATH)
    parser.add_argument("--webhook-url", type=str, default=None)
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()

    out = dispatch_kri_alerts(
        database_url=args.db_url,
        reporting_date=args.reporting_date,
        output_path=args.output,
        webhook_url=args.webhook_url,
        send=args.send,
    )
    print(
        f"Alerts: date={out['reporting_date']} count={out['alert_count']} "
        f"mode={out['mode']} delivered={out['delivered']} output={out['output_path']}"
    )


if __name__ == "__main__":
    main()
