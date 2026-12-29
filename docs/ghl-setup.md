# GoHighLevel and phone setup (per artisan)

Everything below is done once per artisan's sub-account. Steps 1 to 4 are about 30 minutes in
GoHighLevel; step 5 depends on how the artisan's number is set up.

## 1. Private Integration token

Sub-account > Settings > Private Integrations > Create. Scopes:

- contacts.write, contacts.readonly (upsert, tags, notes)
- calendars.readonly, calendars/events.write (free slots, appointments)
- opportunities.write (pipeline stage)
- conversations/message.write (SMS confirmation and text-back)

Put the token in `GHL_TOKEN` (one token per sub-account; for several sub-accounts, run one
webhook per token or extend `App` to read a token from each client file).

## 2. Calendar

One calendar "Interventions" with 60 minute slots, the artisan's working hours and a buffer
for travel. Copy its id into `clients/<id>.json` > `ghl.calendar_id`. The agent only ever
offers slots that `GET /calendars/{id}/free-slots` returns, so the calendar settings are the
single place to change availability. If the artisan lives in Google Calendar, connect it to this
GoHighLevel calendar (Settings > Calendars > Connections) so their own events block slots and bookings
appear on their phone.

## 3. Pipeline "Appels IA"

Stages, ids into `ghl.stages`:

| Stage | Key | When |
| --- | --- | --- |
| Nouvel appel | `new` | question answered, nothing booked yet |
| RDV pris | `booked` | visit booked during the call |
| Urgence transférée | `emergency` | danger or emergency, transferred to the artisan |
| Hors zone | `out_of_area` | postal code outside the service area |
| À rappeler | `to_confirm` | booking failed, calendar down, or the caller hung up early |

Tags written on the contact: `appel-ia`, `urgence`, `danger`, `devis-intervention`, `rdv-ia`,
`transfere-artisan`, `hors-zone`, `a-rappeler`, `appel-manque`, `renseignement`.

**After hours.** `after_hours_emergencies` in the client file decides what happens to an emergency
outside `opening_hours`: `transfer` (the artisan is on call, the default) or `callback` (safety advice,
details taken, priority callback at opening time, `after_hours_emergency` alert, tags `urgence` and
`rappel-ouverture`, stage « À rappeler »).

## 4. Workflows in GoHighLevel

**Missed-call text-back** (calls that never reach the AI: line busy, Vapi unreachable, call
outside forwarding):

1. Automation > Workflows > New > Start from scratch.
2. Trigger: *Call Status*, filter *Call status is missed / no answer / voicemail*, direction inbound.
3. Action: *Send SMS*:
   « {{location.name}} : désolé d'avoir manqué votre appel. Répondez à ce SMS avec votre besoin
   et votre code postal, nous revenons vers vous rapidement. »
4. Action: *Add tag* `appel-manque`, then *Create/Update opportunity* in stage « À rappeler ».

Calls that do reach the AI but end in a few seconds get the same SMS from the webhook
(`app/crm_sync.py`), so a caller is never left without an answer.

**Email confirmation** (the webhook already sends the SMS): trigger *Appointment status =
confirmed* on the Interventions calendar > *Send email* with date, address and how to move it.
**Reminder**: same trigger, *Wait* until 24 h before > SMS reminder.

## 5. Phone number

Two common options:

- **Forward the artisan's existing number** to the Vapi number (always, or on no answer after
  20 s). The artisan keeps their number; the AI picks up what they don't.
- **New French number** in Vapi (imported from Twilio or Telnyx). French numbers need a
  regulatory bundle (identity and address of the business) before they can be bought.

Then in Vapi: Phone Numbers > the number > Assistant = the artisan's assistant, built with
`python scripts/build_assistant.py --client <id> --server-url https://<host>/vapi/webhook --push`.

## 6. Fallback alerts (n8n)

Import `n8n/crm-failure-alert.json` (tested on self-hosted n8n 2.50.20), set the SMTP credential and addresses, activate it and
put the production webhook URL in `N8N_ALERT_WEBHOOK_URL`. Events: `booking_failed`,
`calendar_unavailable`, `after_hours_emergency`, `post_booking_step_failed`, `call_log_failed`. Each event is also
appended to `logs/crm-retry-queue.jsonl` so nothing is lost if n8n is down too.

## Acceptance: the 3 live test calls

| Call | Pass when |
| --- | --- |
| Emergency (« grosse fuite, ça coule partout », in-area postal code) | transferred to the emergency number within the call, contact tagged `urgence`, stage « Urgence transférée », note with summary |
| Standard booking (« devis chauffe-eau », in-area) | slot from the calendar offered, appointment created, SMS received, stage « RDV pris » |
| Pricing question (« combien pour un tableau ? », insists once) | no amount said, quote visit offered, note says a price was asked |
