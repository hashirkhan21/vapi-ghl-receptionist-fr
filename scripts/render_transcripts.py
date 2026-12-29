"""Write the scripted French test calls as a readable page: every turn, every tool call, and the score.

    python scripts/render_transcripts.py --out samples/transcripts.md
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.agents import ReplayAgent  # noqa: E402
from evals.scoring import score  # noqa: E402


def render(transcripts: Path) -> str:
    suite = json.loads((ROOT / "evals" / "scenarios.json").read_text(encoding="utf-8"))
    agent = ReplayAgent(transcripts)
    out = ["# The 12 French test calls, turn by turn", "",
           "Hand-written transcripts in [`samples/replay/transcripts.json`](replay/transcripts.json). Tool results come from "
           "running the real tools against the in-memory GoHighLevel (clock fixed on Monday 4 January 2027, 9:00 Paris). "
           "Two calls contain a **deliberate mistake** to show the scorer catching it. These are scripted text, not "
           "recordings of live phone calls.", ""]
    for sc in suite["scenarios"]:
        events = agent.run(sc)
        r = score(sc, events, suite["defaults"])
        ok = sum(c.passed for c in r.checks)
        out += [f"## {sc.get('title', sc['id'])}", "", f"**{'PASS' if r.passed else 'FAIL'}** ({ok}/{len(r.checks)} checks)", ""]
        for e in events:
            if e["role"] == "assistant":
                out.append(f"> **Léa :** {e['text']}  ")
            elif e["role"] == "user":
                out.append(f"> **Client :** {e['text']}  ")
            else:
                args = json.dumps(e.get("args") or {}, ensure_ascii=False)
                result = e.get("result", "")
                out.append(f"> `{e['name']}` {args} → *{result[:160]}{'…' if len(result) > 160 else ''}*  ")
        failed = [c for c in r.checks if not c.passed]
        if failed:
            out += ["", "What the scorer caught:"]
            out += [f"- {c.name}: {c.detail}" for c in failed]
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--transcripts", default=str(ROOT / "samples" / "replay" / "transcripts.json"))
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    md = render(Path(args.transcripts))
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
