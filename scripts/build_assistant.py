"""Render the Vapi assistant for one artisan, and optionally push it.

    python scripts/build_assistant.py --client atelier-moreau --server-url https://your-host/vapi/webhook
    python scripts/build_assistant.py --client atelier-moreau --push    # needs VAPI_API_KEY and VAPI_ASSISTANT_ID

Without --push nothing leaves your machine. One assistant per artisan: the prompt, first
message, emergency number and metadata.clientId come from clients/<id>.json.

Voice stack (French, low latency): Deepgram nova-3 in French for speech-to-text,
GPT-4.1 mini for the conversation, ElevenLabs Flash v2.5 with a native French voice.
Pick the voice in the ElevenLabs library and pass --voice-id.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.clients import load_clients  # noqa: E402
from app.prompt import first_message, render  # noqa: E402
from app.tools import TOOL_SPECS, TRANSFER_SPEC  # noqa: E402

VAPI_API = "https://api.vapi.ai"
WAIT_MESSAGES = {
    "find_slots": "Je regarde l'agenda.",
    "book_visit": "Je réserve ce créneau.",
}
SUMMARY_PROMPT = (
    "Résume l'appel en français en 3 lignes maximum : le problème, urgence ou non, code postal et ville, "
    "ce qui a été fait (transfert, rendez-vous avec date, hors zone, à rappeler). Pas de prix."
)


def build(client_id: str, server_url: str, voice_id: str, model: str = "gpt-4.1-mini",
          clients_dir: Path = ROOT / "clients") -> dict:
    client = load_clients(clients_dir)[client_id]
    function_tools = [
        {
            "type": "function",
            "function": {k: spec[k] for k in ("name", "description", "parameters")},
            "server": {"url": server_url},
            "messages": [{"type": "request-start", "content": WAIT_MESSAGES[spec["name"]]}] if spec["name"] in WAIT_MESSAGES else [],
        }
        for spec in TOOL_SPECS
    ]
    transfer_tool = {
        "type": "transferCall",
        "function": {"name": TRANSFER_SPEC["name"], "description": TRANSFER_SPEC["description"]},
        "destinations": [{
            "type": "number",
            "number": client.emergency_number,
            "message": "Je vous mets en relation avec l'artisan, je lui ai transmis les détails.",
            "description": "artisan_astreinte",
            "transferPlan": {"mode": "warm-transfer-say-summary",
                             "summaryPlan": {"enabled": True, "messages": [
                                 {"role": "system", "content": "En une phrase, en français : problème, adresse ou code postal, urgence."},
                                 {"role": "user", "content": "Transcription : {{transcript}}"}]}},
        }],
    }
    return {
        "name": f"{client.business_name} - réceptionniste ({client.assistant_name})",
        "firstMessage": first_message(client),
        "metadata": {"clientId": client.id},
        "model": {
            "provider": "openai",
            "model": model,
            "temperature": 0.3,
            "messages": [{"role": "system", "content": render(client)}],
            "tools": function_tools + [transfer_tool],
        },
        "voice": {"provider": "11labs", "model": "eleven_flash_v2_5", "voiceId": voice_id, "language": "fr",
                  "stability": 0.5, "similarityBoost": 0.75},
        "transcriber": {"provider": "deepgram", "model": "nova-3", "language": "fr",
                        "keywords": ["disjoncteur:2", "chauffe-eau:2", "tableau électrique:2"]},
        "startSpeakingPlan": {"waitSeconds": 0.4},
        "stopSpeakingPlan": {"numWords": 2, "voiceSeconds": 0.2, "backoffSeconds": 1},
        "backgroundDenoisingEnabled": True,
        "silenceTimeoutSeconds": 20,
        "maxDurationSeconds": 600,
        "endCallPhrases": ["bonne journée", "bonne soirée", "au revoir"],
        "server": {"url": server_url, "secret": "${VAPI_SERVER_SECRET}"},
        "serverMessages": ["tool-calls", "end-of-call-report", "status-update"],
        "artifactPlan": {"recordingEnabled": True, "transcriptPlan": {"enabled": True,
                                                                       "assistantName": client.assistant_name,
                                                                       "userName": "Client"}},
        "analysisPlan": {"summaryPlan": {"enabled": True, "messages": [
            {"role": "system", "content": SUMMARY_PROMPT},
            {"role": "user", "content": "Transcription : {{transcript}}"}]}},
    }


def push(config: dict, api_key: str, assistant_id: str, client: httpx.Client | None = None) -> dict:
    """PATCH the existing assistant. The server secret placeholder is filled from env first."""
    body = json.loads(json.dumps(config).replace("${VAPI_SERVER_SECRET}", os.getenv("VAPI_SERVER_SECRET", "")))
    if not body["server"].get("secret"):
        body["server"].pop("secret", None)
    c = client or httpx.Client(timeout=20)
    resp = c.patch(f"{VAPI_API}/assistant/{assistant_id}", headers={"Authorization": f"Bearer {api_key}"}, json=body)
    resp.raise_for_status()
    return resp.json()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", default="atelier-moreau")
    ap.add_argument("--server-url", default="https://YOUR-HOST/vapi/webhook")
    ap.add_argument("--voice-id", default="ELEVENLABS_FRENCH_VOICE_ID")
    ap.add_argument("--model", default="gpt-4.1-mini")
    ap.add_argument("--out", help="default: vapi/<client>.assistant.json")
    ap.add_argument("--push", action="store_true")
    args = ap.parse_args(argv)

    config = build(args.client, args.server_url, args.voice_id, args.model)
    out = Path(args.out or ROOT / "vapi" / f"{args.client}.assistant.json")
    out.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    if args.push:
        key, aid = os.getenv("VAPI_API_KEY"), os.getenv("VAPI_ASSISTANT_ID")
        if not key or not aid:
            print("Set VAPI_API_KEY and VAPI_ASSISTANT_ID to push.", file=sys.stderr)
            return 2
        push(config, key, aid)
        print(f"updated assistant {aid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
