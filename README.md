# Réceptionniste IA pour artisans (électricité, plomberie) : Vapi + GoHighLevel

A French-speaking AI phone receptionist for electricians and plumbers in France, built on **Vapi**
with **GoHighLevel** as the CRM and calendar.

On every call it:

- answers in natural French and keeps turns short
- sorts the call: **danger** (gas smell, smoke) → safety advice + transfer, **emergency** (leak, no power)
  → live transfer to the artisan on call, **standard** (quote, installation) → booking
- asks for the postal code and checks it against the artisan's service area
- books a visit straight into the GoHighLevel calendar and sends an SMS confirmation
- never gives a price on the phone: it books a quote visit instead
- logs the summary, transcript, tags and pipeline stage in GoHighLevel after the call
- alerts the agency through an n8n webhook when GoHighLevel fails, instead of losing the booking

Work in progress: code, scripted French test calls and setup docs are being pushed now.
