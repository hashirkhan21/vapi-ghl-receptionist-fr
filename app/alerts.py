"""When GoHighLevel fails, nobody should find out a week later.

alert() POSTs the event to an n8n webhook (n8n/crm-failure-alert.json emails/SMSes the
agency and logs a row), and always appends it to a local retry queue as well, so a
failed booking or call log can be replayed once GoHighLevel is back.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)


def alert(kind: str, payload: dict[str, Any], *, n8n_url: str, queue_path: Path,
          client: httpx.Client | None = None) -> bool:
    event = {"type": kind, "at": datetime.now(UTC).isoformat(timespec="seconds"), **payload}
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    with queue_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    if not n8n_url:
        log.warning("CRM failure queued locally (no N8N_ALERT_WEBHOOK_URL): %s", kind)
        return False
    try:
        c = client or httpx.Client(timeout=5)
        c.post(n8n_url, json=event).raise_for_status()
        return True
    except httpx.HTTPError as exc:
        log.error("n8n alert failed (%s); event kept in %s", exc, queue_path)
        return False
