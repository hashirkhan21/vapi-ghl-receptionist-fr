"""Sort a caller's problem into danger / emergency / standard, from what they said in French.

The model decides first; this rule set is the safety net the triage tool returns, so
a gas smell or a flooding kitchen is never booked as "a quote next Tuesday".
Rules are plain keyword lists on accent-free text, easy for the agency to extend.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.frtext import strip_accents

DANGER = [
    r"odeur .{0,20}gaz", r"sent .{0,20}gaz", r"fuite de gaz", r"\bgaz\b.*(fuit|odeur|sent)",
    r"fumee", r"etincel", r"ca brule", r"brule", r"cram", r"electrocut", r"prise (qui )?fond", r"incendie", r"\bfeu\b",
    r"court[- ]circuit.*(fumee|odeur|bruit)",
]
EMERGENCY = [
    r"fuite (d.eau )?(importante|enorme|grosse|qui coule)", r"(grosse|grande|enorme|importante|vraie) fuite",
    r"(?<!petite )fuite d.eau", r"coule partout", r"inond", r"degat des eaux", r"de l.eau partout",
    r"eau (qui )?(coule|gicle|jaillit)", r"tuyau (perce|eclate|casse)", r"canalisation (eclatee|cassee|percee)",
    r"plus (de|d.)\s?(courant|electricite|jus)", r"panne (de courant|d.electricite|generale|totale)", r"coupure (totale|generale)",
    r"disjoncteur (qui )?(saute|disjoncte)", r"(tableau|compteur) (qui )?(saute|disjoncte)", r"tout a saute",
    r"(wc|toilettes?) (sont |est )?bouche", r"chauffe[- ]eau (qui )?fuit", r"ballon (qui )?fuit", r"plus d.eau",
    r"refoul", r"urgence", r"urgent",
]
STANDARD = [
    r"devis", r"install", r"renov", r"remplac", r"mise aux normes", r"mettre aux normes", r"entretien",
    r"prise (supplementaire|en plus)", r"ajouter (une|des) prise", r"robinet (qui )?goutte", r"chauffe[- ]eau neuf",
    r"borne", r"salle de bain", r"cuisine", r"tableau electrique neuf", r"diagnostic", r"luminaire", r"eclairage",
    r"pas urgent", r"rien d.urgent", r"quand vous pouvez",
]
NOT_URGENT = re.compile(r"(pas|rien) (d.)?urgen|pas presse|quand vous (pouvez|voulez)")


@dataclass
class Triage:
    category: str  # "danger" | "emergency" | "standard" | "unclear"
    matched: str
    next_step: str

    def as_dict(self) -> dict[str, str]:
        return {"categorie": self.category, "indice": self.matched, "consigne": self.next_step}


NEXT_STEP = {
    "danger": (
        "Danger possible. Dites calmement au client de ne toucher à aucun interrupteur, de couper le gaz ou "
        "le disjoncteur général seulement si c'est sans risque, de sortir et d'appeler le 112. Puis transférez "
        "l'appel à l'artisan d'astreinte avec transferCall."
    ),
    "emergency": (
        "Urgence. Demandez le code postal s'il manque, vérifiez la zone, puis transférez tout de suite à "
        "l'artisan d'astreinte avec transferCall, avec un résumé d'une phrase."
    ),
    "standard": (
        "Demande standard (devis, installation ou petite intervention). Demandez le code postal, vérifiez la zone, "
        "puis proposez un rendez-vous avec find_slots. Aucun prix au téléphone."
    ),
    "unclear": (
        "Pas assez d'éléments. Posez une seule question : est-ce que ça coule ou est-ce que vous êtes sans courant "
        "en ce moment, ou est-ce pour un devis ?"
    ),
}


def _first(patterns: list[str], text: str) -> str:
    for p in patterns:
        m = re.search(p, text)
        if m:
            return m.group(0)
    return ""


def triage(description: str) -> Triage:
    text = strip_accents((description or "").lower())
    hit = _first(DANGER, text)
    if hit:
        return Triage("danger", hit, NEXT_STEP["danger"])
    calm = NOT_URGENT.search(text)
    hit = "" if calm else _first(EMERGENCY, text)
    if hit:
        return Triage("emergency", hit, NEXT_STEP["emergency"])
    hit = _first(STANDARD, text) or (calm.group(0) if calm else "")
    if hit:
        return Triage("standard", hit, NEXT_STEP["standard"])
    return Triage("unclear", "", NEXT_STEP["unclear"])
