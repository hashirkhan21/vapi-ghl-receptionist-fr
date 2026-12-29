"""Render the French system prompt for one artisan."""

from __future__ import annotations

from pathlib import Path

from app.clients import Client

ROOT = Path(__file__).resolve().parents[1]


def render(client: Client, template: str | None = None) -> str:
    text = template or (ROOT / "prompts" / "system.md").read_text(encoding="utf-8")
    return text.format(
        assistant_name=client.assistant_name,
        business_name=client.business_name,
        trades=" et ".join(client.trades) or "artisan",
        service_area=client.service_label or ", ".join(sorted(client.service_postal_codes)),
    )


def first_message(client: Client) -> str:
    return f"Bonjour, {client.spoken_name}, je suis {client.assistant_name}. Que puis-je faire pour vous ?"
