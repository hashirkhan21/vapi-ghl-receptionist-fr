# Réceptionniste IA pour artisans : Vapi + GoHighLevel, en français

A French-speaking AI phone receptionist for electricians and plumbers in France. **Vapi** runs the
call, a small **Python webhook** runs the tools, **GoHighLevel** holds the calendar, contacts and
pipeline, and **n8n** alerts the agency if GoHighLevel fails during a call.

The business is fictional ("Atelier Moreau", Lyon) so everything runs without accounts.

## What it does on a call

| Caller says | Agent does |
| --- | --- |
| « Ça sent le gaz », « il y a de la fumée » | Safety first (no switches, leave, call 112), then live transfer to the artisan |
| « Grosse fuite, ça coule partout », « plus de courant » | Asks the postal code, checks the area, **transfers right away** to the artisan's emergency number with a spoken one-line summary |
| « Un devis pour un chauffe-eau », « installer une borne » | Postal code, area check, offers 2 real free slots from the GoHighLevel calendar, books, **SMS confirmation** |
| « Combien pour changer un tableau ? », even when pushed | **No price, no range, no "ballpark"**: books a quote visit instead |
| A postal code outside the area | Says so politely, no booking, no transfer |
| « Je veux parler à M. Moreau » | Transfer |
| Hangs up after a few seconds | Text-back SMS so the lead isn't lost |
| An emergency at night, for an artisan with no on-call service | Safety advice, takes the details, promises a priority callback at opening time and alerts the team (per artisan: `after_hours_emergencies` = `transfer` or `callback`) |

After every call the summary, transcript, recording link, tags and pipeline stage go into
GoHighLevel (once per call, even if Vapi resends the report).

## How it fits together

```mermaid
flowchart LR
    Caller((Client)) -->|appel| Vapi
    Vapi -->|tool-calls| WH[Webhook Python<br>app/server.py]
    WH --> T[triage_issue<br>check_service_area<br>find_slots<br>book_visit<br>price_policy]
    T <--> GHL[(GoHighLevel<br>agenda, contacts,<br>pipeline, SMS)]
    Vapi -->|transferCall| Artisan((Artisan d'astreinte))
    Vapi -->|end-of-call-report| WH -->|note, tags, étape| GHL
    WH -.->|si GHL échoue| N8N[n8n → email agence]
```

- **`app/tools.py`**: the 5 tools. Each returns a short French instruction for the model, so what the
  agent says always matches what the CRM did (it only says « c'est confirmé » after a real booking).
- **`app/triage.py`**: danger / emergency / standard rules on the caller's words, the safety net behind
  the model so a gas smell is never booked as a quote next week.
- **`app/frtext.py`**: postal codes said as digits, pairs or words (« soixante-neuf zéro zéro trois » →
  69003), French phone numbers, slots spoken as « jeudi 7 janvier à 9 h », euro amount detection.
- **`app/ghl.py`**: GoHighLevel API v2 client (contacts upsert, free slots, appointments, notes, tags,
  opportunities, SMS) with retries, plus an in-memory fake used by the demo and tests.
- **`app/crm_sync.py`**: end-of-call report → GoHighLevel, idempotent by call id, with the text-back SMS.
- **`app/alerts.py`** + **`n8n/crm-failure-alert.json`**: if GoHighLevel fails, the agent never confirms
  the slot, tells the caller the team will call back, and the agency gets the caller's details by email.
- **`clients/*.json`**: one file per artisan (service area, emergency number, hours, calendar and
  pipeline ids). **A new artisan = one JSON file, one Vapi number, one GoHighLevel sub-account.**
- **`scripts/build_assistant.py`**: renders the Vapi assistant per artisan and can push it.

## Voice stack (French, low latency)

| Part | Choice | Why |
| --- | --- | --- |
| Platform | Vapi | Tool calls to our webhook, warm transfer with summary, per-artisan assistants, any voice and model |
| Speech-to-text | Deepgram nova-3, `fr` | fast streaming French, custom keywords (disjoncteur, chauffe-eau) |
| Model | GPT-4.1 mini (switchable) | quick first token, reliable tool calls in French |
| Voice | ElevenLabs Flash v2.5, native French voice | lowest-latency ElevenLabs model, natural French |
| Turn-taking | `startSpeakingPlan.waitSeconds 0.4`, interruptions after 2 words, background denoising | snappy without cutting callers off |

Retell is a close second and the tools/webhook would carry over. GoHighLevel's own Voice AI is simpler
to switch on but gives less control over triage, transfers and testing.

## Try it (no accounts needed)

```bash
pip install -r requirements-dev.txt
pytest -q                                   # 77 tests
python scripts/simulate_calls.py            # 5 calls through the real webhook → what lands in GoHighLevel
python scripts/run_evals.py --backend replay  # score the 12 French test calls
uvicorn app.server:app --reload             # webhook on :8000, in-memory CRM when GHL_TOKEN is empty
```

Read the 12 test calls turn by turn, in French, in [`samples/transcripts.md`](samples/transcripts.md).

[`samples/sample-run.md`](samples/sample-run.md) is the simulator's output: an emergency transfer, a
booking with SMS, a price question, a caller who hangs up (text-back), and a GoHighLevel outage
(nothing confirmed, n8n alert with the caller's details).

## The French test calls

[`evals/scenarios.json`](evals/scenarios.json) has 12 calls, starting with the 3 acceptance calls
(emergency, standard booking, pricing question), then gas smell, out of area, emergency out of area,
power cut, postal code in words, "I want the artisan", a caller who quotes a competitor's price, a
calendar failure and a vague problem. Every call is checked for the right tools and arguments, the
triage result, required and forbidden phrases, transfer or not, **no amount in euros in any turn**,
and no turn over 30 words.

```bash
python scripts/run_evals.py --backend openai   # the real prompt + tools against the model (needs OPENAI_API_KEY)
python scripts/run_evals.py --backend replay   # hand-written transcripts, or calls exported from Vapi
```

The hand-written replay set has **two deliberate mistakes** so you can see the scorer catch them
(10/12, [`samples/scorecard-replay.md`](samples/scorecard-replay.md)): the agent quotes "90 to 120
euros" when pushed, and transfers an out-of-area emergency.

## Deploy

```bash
docker build -t receptionist . && docker run -p 8000:8000 --env-file .env receptionist
```

Any host with HTTPS works (Railway, Render, Fly.io, a small VPS). Point each Vapi assistant's server URL at
`https://<host>/vapi/webhook` and set the same `VAPI_SERVER_SECRET` on both sides.

## Setup

[`docs/ghl-setup.md`](docs/ghl-setup.md): Private Integration scopes, calendar, the "Appels IA"
pipeline, the missed-call text-back and email confirmation workflows, French phone numbers, the n8n
alert, and the pass criteria for the 3 live test calls.

## What has and hasn't been tested

- Tested here: the webhook with Vapi-shaped payloads, every tool, the end-of-call sync, retries and
  failure paths, the GoHighLevel client against a mocked HTTP transport, the assistant builder, the live
  eval backend against a mocked OpenAI API. 77 tests, CI on Python 3.11 and 3.13, plus a Docker build
  that starts the webhook and checks `/health`.
- The n8n alert workflow was imported into a self-hosted n8n 2.50.20 and sent real alert emails to a local
  test mail server ([`samples/n8n-alert-run.md`](samples/n8n-alert-run.md)).
- **Not yet run on a live phone line, a live Vapi assistant, a real GoHighLevel sub-account or a live
  model.** The test calls are scripted text and the data is fictional. Voice latency and French
  pronunciation need a real call to judge.
