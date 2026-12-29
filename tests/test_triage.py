import pytest

from app.triage import triage


@pytest.mark.parametrize("text,cat", [
    ("ça sent très fort le gaz dans la cuisine", "danger"),
    ("il y a de la fumée qui sort de la prise", "danger"),
    ("des étincelles au tableau électrique", "danger"),
    ("grosse fuite d'eau sous l'évier, ça coule partout", "emergency"),
    ("un tuyau a éclaté, c'est inondé", "emergency"),
    ("plus de courant dans toute la maison", "emergency"),
    ("le disjoncteur saute dès que je le remonte", "emergency"),
    ("mes toilettes sont bouchées", "emergency"),
    ("je voudrais un devis pour un chauffe-eau neuf", "standard"),
    ("installer une borne de recharge", "standard"),
    ("le robinet goutte, rien d'urgent", "standard"),
    ("petite fuite, pas urgent, quand vous pouvez", "standard"),
    ("j'ai un problème chez moi", "unclear"),
])
def test_categories(text, cat):
    assert triage(text).category == cat


def test_danger_wins_over_standard_words():
    t = triage("je voulais un devis mais là ça sent le gaz")
    assert t.category == "danger" and "112" in t.next_step
