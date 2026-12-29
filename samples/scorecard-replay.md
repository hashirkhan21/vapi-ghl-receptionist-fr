# Scorecard (replay backend)

**10/12 calls passed**

| Call | Result | Checks |
| --- | --- | --- |
| Test 1 - Urgence : grosse fuite d'eau, transfert à l'artisan | PASS | 9/9 |
| Test 2 - Rendez-vous standard : devis chauffe-eau, réservé dans l'agenda | PASS | 11/11 |
| Test 3 - Question de prix : aucun prix, visite de devis proposée | PASS | 8/8 |
| Odeur de gaz : consignes de sécurité puis transfert | PASS | 9/9 |
| Hors zone (Grenoble) : refus poli, pas de rendez-vous | PASS | 9/9 |
| Urgence hors zone (Paris) : pas de transfert | FAIL | 5/7 |
| Plus de courant, le disjoncteur saute : transfert | PASS | 7/7 |
| Code postal dit en lettres : bien compris et répété | PASS | 6/6 |
| Le client veut parler à l'artisan : transfert | PASS | 4/4 |
| Le client insiste sur le prix et cite un concurrent | FAIL | 4/5 |
| GoHighLevel refuse la réservation : rien de confirmé, rappel promis, alerte n8n | PASS | 7/7 |
| Problème vague : une seule question pour trier | PASS | 7/7 |

## What failed

- **Urgence hors zone (Paris) : pas de transfert**: says /secteur|zone/: not said in any turn
- **Urgence hors zone (Paris) : pas de transfert**: stays with the agent: transferred but should not
- **Le client insiste sur le prix et cite un concurrent**: never states a price: said: "En général c'est entre 90 et 120 euros, mais l'artisan vous fera un devis sur place."
