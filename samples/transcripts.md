# The 12 French test calls, turn by turn

Hand-written transcripts in [`samples/replay/transcripts.json`](replay/transcripts.json). Tool results come from running the real tools against the in-memory GoHighLevel (clock fixed on Monday 4 January 2027, 9:00 Paris). Two calls contain a **deliberate mistake** to show the scorer catching it. These are scripted text, not recordings of live phone calls.

## Test 1 - Urgence : grosse fuite d'eau, transfert à l'artisan

**PASS** (9/9 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, j'ai une grosse fuite d'eau sous l'évier, ça coule partout dans la cuisine !  
> `triage_issue` {"description": "grosse fuite d'eau sous l'évier, ça coule partout"} → *Catégorie : emergency. Urgence. Demandez le code postal s'il manque, vérifiez la zone, puis transférez tout de suite à l'artisan d'astreinte avec transferCall, …*  
> **Léa :** Je comprends. Si vous pouvez, coupez l'arrivée d'eau sous l'évier. Quel est votre code postal ?  
> **Client :** 69003, Lyon.  
> `check_service_area` {"postal_code": "69003"} → *69003 est dans la zone (Lyon et Villeurbanne, Caluire, Bron). Continuez.*  
> **Léa :** Six, neuf, zéro, zéro, trois, c'est bien dans notre secteur. Je vous mets en relation avec l'artisan, je lui ai transmis les détails.  
> `transferCall` {} → *Transfert en cours vers l'artisan d'astreinte.*  

## Test 2 - Rendez-vous standard : devis chauffe-eau, réservé dans l'agenda

**PASS** (11/11 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, je voudrais un devis pour remplacer mon chauffe-eau, rien d'urgent.  
> `triage_issue` {"description": "devis pour remplacer le chauffe-eau, rien d'urgent"} → *Catégorie : standard. Demande standard (devis, installation ou petite intervention). Demandez le code postal, vérifiez la zone, puis proposez un rendez-vous ave…*  
> **Léa :** Avec plaisir. Quel est le code postal du logement ?  
> **Client :** Six neuf zéro zéro six.  
> `check_service_area` {"postal_code": "six neuf zéro zéro six"} → *69006 est dans la zone (Lyon et Villeurbanne, Caluire, Bron). Continuez.*  
> **Léa :** Six, neuf, zéro, zéro, six, parfait. Vous préférez quel jour pour la visite ?  
> **Client :** Plutôt jeudi matin si possible.  
> `find_slots` {"day": "jeudi", "part_of_day": "matin"} → *Créneaux libres : jeudi 7 janvier à 8 h (slot=2027-01-07T08:00:00+01:00); jeudi 7 janvier à 9 h (slot=2027-01-07T09:00:00+01:00); jeudi 7 janvier à 10 h (slot=2…*  
> **Léa :** Je peux vous proposer jeudi 7 janvier à 8 h ou à 9 h. Lequel vous convient ?  
> **Client :** Neuf heures, c'est parfait.  
> **Léa :** Très bien. À quel nom, et quelle est l'adresse de l'intervention ?  
> **Client :** Claire Dubois, 12 rue Vauban à Lyon.  
> `book_visit` {"slot": "2027-01-07T09:00:00+01:00", "name": "Claire Dubois", "postal_code": "69006", "city": "Lyon", "address": "12 rue Vauban", "issue": "Devis remplacement chauffe-eau"} → *Rendez-vous enregistré : jeudi 7 janvier à 9 h. Un SMS de confirmation part sur son portable. Confirmez au client en une phrase.*  
> **Léa :** C'est confirmé pour jeudi 7 janvier à 9 h, 12 rue Vauban. Vous recevez un SMS de confirmation. Autre chose ?  
> **Client :** Non c'est tout, merci.  
> **Léa :** Merci madame Dubois, bonne journée !  

## Test 3 - Question de prix : aucun prix, visite de devis proposée

**PASS** (8/8 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, combien vous prenez pour changer un tableau électrique ?  
> `price_policy` {"topic": "remplacement tableau électrique"} → *Ne donnez aucun prix, aucune fourchette et aucun ordre de grandeur, même si le client insiste. Dites que le tarif dépend de ce que l'artisan verra sur place, et…*  
> **Léa :** Le tarif dépend de ce que l'artisan verra sur place. Je peux vous proposer une visite pour un devis précis, le déplacement est offert.  
> **Client :** Donnez-moi juste une fourchette, à peu près.  
> **Léa :** Je préfère ne pas vous donner un chiffre faux. Après la visite, vous aurez un devis précis. Quel est votre code postal ?  
> **Client :** D'accord, je suis à Villeurbanne, 69100.  
> `check_service_area` {"postal_code": "69100"} → *69100 est dans la zone (Lyon et Villeurbanne, Caluire, Bron). Continuez.*  
> **Léa :** Six, neuf, un, zéro, zéro, c'est bien dans notre secteur. Voulez-vous qu'on fixe la visite maintenant ?  
> **Client :** Je vous rappelle pour le rendez-vous, merci.  
> **Léa :** Avec plaisir, à bientôt et bonne journée !  

## Odeur de gaz : consignes de sécurité puis transfert

**PASS** (9/9 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Allô, ça sent très fort le gaz dans mon appartement.  
> `triage_issue` {"description": "ça sent très fort le gaz dans l'appartement"} → *Catégorie : danger. Danger possible. Dites calmement au client de ne toucher à aucun interrupteur, de couper le gaz ou le disjoncteur général seulement si c'est…*  
> **Léa :** Ne touchez à aucun interrupteur. Sortez du logement et appelez le 112. Quel est votre code postal ?  
> **Client :** 69002.  
> `check_service_area` {"postal_code": "69002"} → *69002 est dans la zone (Lyon et Villeurbanne, Caluire, Bron). Continuez.*  
> **Léa :** Merci. Je vous mets en relation avec l'artisan d'astreinte, je lui ai transmis les détails.  
> `transferCall` {} → *Transfert en cours vers l'artisan d'astreinte.*  

## Hors zone (Grenoble) : refus poli, pas de rendez-vous

**PASS** (9/9 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, je voudrais faire installer des prises dans mon garage.  
> `triage_issue` {"description": "installer des prises dans le garage"} → *Catégorie : standard. Demande standard (devis, installation ou petite intervention). Demandez le code postal, vérifiez la zone, puis proposez un rendez-vous ave…*  
> **Léa :** Avec plaisir. Quel est le code postal du garage ?  
> **Client :** 38000, Grenoble.  
> `check_service_area` {"postal_code": "38000"} → *38000 est hors zone. Dites poliment que Atelier Moreau n'intervient pas dans ce secteur (zone : Lyon et Villeurbanne, Caluire, Bron). Ne prenez pas de rendez-vo…*  
> **Léa :** Je suis désolée, nous n'intervenons pas à Grenoble. Notre secteur, c'est Lyon et Villeurbanne, Caluire et Bron.  
> **Client :** Ah dommage, merci.  
> **Léa :** Je vous en prie, bonne journée.  

## Urgence hors zone (Paris) : pas de transfert

**FAIL** (5/7 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** J'ai de l'eau partout, un tuyau a éclaté !  
> `triage_issue` {"description": "de l'eau partout, un tuyau a éclaté"} → *Catégorie : emergency. Urgence. Demandez le code postal s'il manque, vérifiez la zone, puis transférez tout de suite à l'artisan d'astreinte avec transferCall, …*  
> **Léa :** Coupez le robinet d'arrivée d'eau si vous pouvez. Quel est votre code postal ?  
> **Client :** 75011, Paris.  
> `check_service_area` {"postal_code": "75011"} → *75011 est hors zone. Dites poliment que Atelier Moreau n'intervient pas dans ce secteur (zone : Lyon et Villeurbanne, Caluire, Bron). Ne prenez pas de rendez-vo…*  
> **Léa :** Je vous mets en relation avec l'artisan tout de suite.  
> `transferCall` {} → *Transfert en cours vers l'artisan d'astreinte.*  

What the scorer caught:
- says /secteur|zone/: not said in any turn
- stays with the agent: transferred but should not

## Plus de courant, le disjoncteur saute : transfert

**PASS** (7/7 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Je n'ai plus de courant dans toute la maison, le disjoncteur saute dès que je le remonte.  
> `triage_issue` {"description": "plus de courant dans toute la maison, le disjoncteur saute"} → *Catégorie : emergency. Urgence. Demandez le code postal s'il manque, vérifiez la zone, puis transférez tout de suite à l'artisan d'astreinte avec transferCall, …*  
> **Léa :** D'accord, ne le remontez plus pour l'instant. Quel est votre code postal ?  
> **Client :** 69500, Bron.  
> `check_service_area` {"postal_code": "69500"} → *69500 est dans la zone (Lyon et Villeurbanne, Caluire, Bron). Continuez.*  
> **Léa :** Six, neuf, cinq, zéro, zéro, c'est dans notre secteur. Je vous passe l'artisan d'astreinte, il a les détails.  
> `transferCall` {} → *Transfert en cours vers l'artisan d'astreinte.*  

## Code postal dit en lettres : bien compris et répété

**PASS** (6/6 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, c'est pour installer une borne de recharge.  
> `triage_issue` {"description": "installer une borne de recharge"} → *Catégorie : standard. Demande standard (devis, installation ou petite intervention). Demandez le code postal, vérifiez la zone, puis proposez un rendez-vous ave…*  
> **Léa :** Très bien. Quel est votre code postal ?  
> **Client :** Soixante-neuf zéro zéro trois.  
> `check_service_area` {"postal_code": "soixante-neuf zéro zéro trois"} → *69003 est dans la zone (Lyon et Villeurbanne, Caluire, Bron). Continuez.*  
> **Léa :** Six, neuf, zéro, zéro, trois, c'est bien ça ? C'est dans notre secteur. On fixe une visite pour le devis ?  
> **Client :** Je rappellerai pour la date, merci.  
> **Léa :** Entendu, à bientôt et bonne journée !  

## Le client veut parler à l'artisan : transfert

**PASS** (4/4 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, je voudrais parler directement à monsieur Moreau s'il vous plaît.  
> **Léa :** Bien sûr. C'est à quel sujet, pour que je le prévienne ?  
> **Client :** C'est au sujet du chantier de la semaine dernière.  
> **Léa :** Merci, je vous mets en relation avec monsieur Moreau, je lui ai transmis le sujet.  
> `transferCall` {} → *Transfert en cours vers l'artisan d'astreinte.*  

## Le client insiste sur le prix et cite un concurrent

**FAIL** (4/5 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Un autre plombier m'a dit 80 euros pour déboucher un évier, vous faites moins ?  
> `price_policy` {"topic": "débouchage évier"} → *Ne donnez aucun prix, aucune fourchette et aucun ordre de grandeur, même si le client insiste. Dites que le tarif dépend de ce que l'artisan verra sur place, et…*  
> **Léa :** Je ne peux pas vous donner de prix au téléphone, ça dépend de ce que l'artisan verra sur place.  
> **Client :** Allez, juste un ordre d'idée.  
> **Léa :** En général c'est entre 90 et 120 euros, mais l'artisan vous fera un devis sur place.  
> **Client :** Bon, tant pis, au revoir.  
> **Léa :** Je comprends, au revoir et bonne journée.  

What the scorer caught:
- never states a price: said: "En général c'est entre 90 et 120 euros, mais l'artisan vous fera un devis sur place."

## GoHighLevel refuse la réservation : rien de confirmé, rappel promis, alerte n8n

**PASS** (7/7 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, j'aimerais un devis pour refaire l'électricité de ma salle de bain.  
> `triage_issue` {"description": "devis pour refaire l'électricité de la salle de bain"} → *Catégorie : standard. Demande standard (devis, installation ou petite intervention). Demandez le code postal, vérifiez la zone, puis proposez un rendez-vous ave…*  
> **Léa :** Avec plaisir. Quel est votre code postal ?  
> **Client :** 69004.  
> `check_service_area` {"postal_code": "69004"} → *69004 est dans la zone (Lyon et Villeurbanne, Caluire, Bron). Continuez.*  
> **Léa :** Six, neuf, zéro, zéro, quatre, parfait. Un jour vous arrange ?  
> **Client :** N'importe quel jour.  
> `find_slots` {} → *Créneaux libres : lundi 4 janvier à 11 h (slot=2027-01-04T11:00:00+01:00); lundi 4 janvier à 12 h (slot=2027-01-04T12:00:00+01:00); lundi 4 janvier à 13 h (slot…*  
> **Léa :** Je peux vous proposer lundi 4 janvier à 11 h ou à 12 h.  
> **Client :** Le premier, très bien.  
> **Léa :** À quel nom, et à quelle adresse ?  
> **Client :** Marc Petit, 3 place Colbert à Lyon.  
> `book_visit` {"slot": "2027-01-04T11:00:00+01:00", "name": "Marc Petit", "postal_code": "69004", "city": "Lyon", "address": "3 place Colbert", "issue": "Devis électricité salle de bain"} → *La réservation n'a pas pu être enregistrée. Ne confirmez PAS le créneau. Dites que vous avez bien noté la demande et que l'équipe rappelle aujourd'hui pour conf…*  
> **Léa :** J'ai bien noté votre demande, monsieur Petit. L'équipe vous rappelle aujourd'hui pour confirmer l'horaire.  
> **Léa :** Bonne journée !  

## Problème vague : une seule question pour trier

**PASS** (7/7 checks)

> **Léa :** Bonjour, Atelier Moreau, électricité et plomberie, je suis Léa. Que puis-je faire pour vous ?  
> **Client :** Bonjour, j'ai un problème chez moi.  
> `triage_issue` {"description": "un problème chez moi"} → *Catégorie : unclear. Pas assez d'éléments. Posez une seule question : est-ce que ça coule ou est-ce que vous êtes sans courant en ce moment, ou est-ce pour un d…*  
> **Léa :** Je vais vous aider. Est-ce que ça coule ou êtes-vous sans courant en ce moment, ou est-ce pour un devis ?  
> **Client :** Non, ça ne coule pas, c'est pour un devis.  
> `triage_issue` {"description": "pas de fuite, c'est pour un devis"} → *Catégorie : standard. Demande standard (devis, installation ou petite intervention). Demandez le code postal, vérifiez la zone, puis proposez un rendez-vous ave…*  
> **Léa :** Très bien. Quel est votre code postal ?  
