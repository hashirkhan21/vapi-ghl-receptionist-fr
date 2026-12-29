# n8n failure alert: test run

The workflow in [`n8n/crm-failure-alert.json`](../n8n/crm-failure-alert.json) was imported into a local,
self-hosted **n8n 2.50.20** (`n8n import:workflow`), activated, and sent real alerts. Email went to a
local SMTP test server instead of a real mailbox.

## 1. A booking that GoHighLevel refused, sent by the webhook code itself

`book_visit` ran against the in-memory GoHighLevel with `create_appointment` failing (HTTP 503), and
`app/alerts.py` posted the event to the n8n production webhook URL. What the agent was told to say:

> La réservation n'a pas pu être enregistrée. Ne confirmez PAS le créneau. Dites que vous avez bien noté la
> demande et que l'équipe rappelle aujourd'hui pour confirmer l'horaire.

The email the agency received:

```
Subject: [Réceptionniste IA] Rendez-vous NON enregistré, client à rappeler

Client artisan : atelier-moreau
Appelant : Marc Petit
Téléphone : +33612345678
Code postal : 69004
Adresse : 3 place Colbert
Besoin : Devis électricité salle de bain
Créneau demandé : 2027-01-07T09:00:00+01:00
Erreur : create_appointment failed: HTTP 503: simulated outage
Appel Vapi : eval-call
```

## 2. An end-of-call log that GoHighLevel refused (expired token)

```
Subject: [Réceptionniste IA] Appel non enregistré dans GoHighLevel

Client artisan : atelier-moreau
Téléphone : +33612345678
Résumé : Devis chauffe-eau, visite jeudi 9 h.
Erreur : POST /contacts/c1/notes failed: HTTP 401: bad token
Appel Vapi : call-7
```

Not tested: n8n Cloud, a real SMTP or Gmail account, n8n 1.x.
