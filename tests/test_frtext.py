from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.frtext import mentions_price, normalize_fr_phone, parse_postal_code, spoken_slot


@pytest.mark.parametrize("said,code", [
    ("69003", "69003"), ("69 003", "69003"), ("c'est le 6 9 0 0 3", "69003"),
    ("soixante-neuf zéro zéro trois", "69003"), ("six neuf zéro zéro six", "69006"),
    ("soixante-quinze zéro onze", "75011"), ("quatre-vingt-treize cent", None),
    ("trente-huit mille", None), ("treize zéro zéro un", "13001"), ("zéro six zéro zéro zéro", "06000"),
    ("", None), ("je ne sais pas", None),
])
def test_postal_codes(said, code):
    assert parse_postal_code(said) == code


@pytest.mark.parametrize("raw,phone", [
    ("06 12 34 56 78", "+33612345678"), ("+33 6 12 34 56 78", "+33612345678"), ("0033612345678", "+33612345678"),
    ("04.78.00.00.00", "+33478000000"), ("12345", None), ("+15551234567", None),
])
def test_french_phone(raw, phone):
    assert normalize_fr_phone(raw) == phone


def test_spoken_slot():
    tz = ZoneInfo("Europe/Paris")
    assert spoken_slot(datetime(2027, 1, 7, 9, 0, tzinfo=tz)) == "jeudi 7 janvier à 9 h"
    assert spoken_slot(datetime(2027, 2, 1, 14, 30, tzinfo=tz)) == "lundi 1er février à 14 h 30"


@pytest.mark.parametrize("text,flag", [
    ("C'est entre 90 et 120 euros.", True), ("Comptez 150€ environ.", True), ("Ça fait cent euros.", True),
    ("Je ne peux pas donner de prix en euros au téléphone.", False), ("Le devis est offert.", False),
    ("Rendez-vous le 7 janvier à 9 h.", False),
])
def test_price_detection(text, flag):
    assert mentions_price(text) is flag
