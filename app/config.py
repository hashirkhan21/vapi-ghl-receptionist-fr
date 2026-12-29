"""Settings come from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    vapi_secret: str = ""
    ghl_token: str = ""  # Private Integration token of the GHL sub-account; empty = in-memory fake CRM
    clients_dir: Path = Path("clients")
    default_client: str = "atelier-moreau"
    n8n_alert_url: str = ""  # n8n webhook that alerts the agency when GoHighLevel fails
    call_log_path: Path = Path("logs/calls.jsonl")
    fallback_queue_path: Path = Path("logs/crm-retry-queue.jsonl")

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            vapi_secret=os.getenv("VAPI_SERVER_SECRET", ""),
            ghl_token=os.getenv("GHL_TOKEN", ""),
            clients_dir=Path(os.getenv("CLIENTS_DIR", "clients")),
            default_client=os.getenv("DEFAULT_CLIENT", "atelier-moreau"),
            n8n_alert_url=os.getenv("N8N_ALERT_WEBHOOK_URL", ""),
            call_log_path=Path(os.getenv("CALL_LOG_PATH", "logs/calls.jsonl")),
            fallback_queue_path=Path(os.getenv("CRM_RETRY_QUEUE_PATH", "logs/crm-retry-queue.jsonl")),
        )
