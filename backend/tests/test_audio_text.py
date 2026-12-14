"""Conversion du texte avant lecture : les nombres doivent être écrits comme on les prononce."""

from __future__ import annotations

import pytest

from app.audio.text import english_number, english_ordinal, french_number, french_ordinal, paragraphs, spoken_text


@pytest.mark.parametrize(
    ("number", "words"),
    [
        (0, "zéro"), (16, "seize"), (17, "dix-sept"), (21, "vingt et un"), (22, "vingt-deux"), (61, "soixante et un"),
        (70, "soixante-dix"), (71, "soixante et onze"), (77, "soixante-dix-sept"), (80, "quatre-vingts"),
        (81, "quatre-vingt-un"), (91, "quatre-vingt-onze"), (99, "quatre-vingt-dix-neuf"), (100, "cent"), (101, "cent un"),
        (200, "deux cents"), (280, "deux cent quatre-vingts"), (1000, "mille"), (1985, "mille neuf cent quatre-vingt-cinq"),
        (2046, "deux mille quarante-six"), (80_000, "quatre-vingt mille"), (200_000, "deux cent mille"),
        (1_000_000, "un million"), (2_500_000, "deux millions cinq cent mille"), (3_000_000_000, "trois milliards"),
    ],
)  # fmt: skip
def test_french_numbers(number: int, words: str) -> None:
    assert french_number(number) == words


@pytest.mark.parametrize(
    ("number", "words"),
    [(1, "premier"), (2, "deuxième"), (4, "quatrième"), (5, "cinquième"), (9, "neuvième"), (11, "onzième"),
     (21, "vingt et unième"), (30, "trentième"), (80, "quatre-vingtième"), (100, "centième"), (1000, "millième")],
)  # fmt: skip
def test_french_ordinals(number: int, words: str) -> None:
    assert french_ordinal(number) == words


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("En 2046, 25 robots.", "En deux mille quarante-six, vingt-cinq robots."),
        ("Il paie 1250 € à 14h30.", "Il paie mille deux cent cinquante euros à quatorze heures trente."),
        ("Il paie 1 250 €.", "Il paie mille deux cent cinquante euros."),
        ("Soit 12,5 % de plus.", "Soit douze virgule cinq pour cent de plus."),
        ("Prix : 3,50 €", "Prix : trois euros cinquante"),
        ("1 € et 1 km", "un euro et un kilomètre"),
        ("5 000 FCFA", "cinq mille francs C F A"),
        ("À 1h du matin, 21h, 8:05", "À une heure du matin, vingt et une heures, huit heures cinq"),
        ("Le 1er jour, la 1re fois, le 3e acte, au 2ème étage", "Le premier jour, la première fois, le troisième acte, au deuxième étage"),
        ("M. Diallo et Mme Sow, n° 7", "Monsieur Diallo et Madame Sow, numéro sept"),
        ("Une vidéo 4K à 90 km/h", "Une vidéo quatre K à quatre-vingt-dix kilomètres à l'heure"),
        ("Il fait 35°C", "Il fait trente-cinq degrés"),
        ("3,14 et 0,05", "trois virgule quatorze et zéro virgule zéro cinq"),
        ("Appelez le 07", "Appelez le zéro sept"),
        ("10-12 personnes", "dix douze personnes"),
        ("Bonjour 👋🏽 **Awa** !", "Bonjour Awa !"),
        ("Attends… oui — non", "Attends... oui, non"),
        ("Rien à changer, vraiment.", "Rien à changer, vraiment."),
        ("Au XVIe siècle, au XXIᵉ et au Ier", "Au seizième siècle, au vingt et unième et au premier"),
        ("François Ier, Louis XIV, Henri V", "François premier, Louis quatorze, Henri cinq"),
        ("Chapitre IV, page XX.", "Chapitre quatre, page vingt."),
        # Ni les mots, ni les sigles, ni les initiales ne sont des chiffres romains.
        ("Ce VIP, Le CD, XL, MIX, Malcolm X, Georges V. Smith", "Ce VIP, Le CD, XL, MIX, Malcolm X, Georges V. Smith"),
    ],
)
def test_french_text(text: str, spoken: str) -> None:
    assert spoken_text(text, "fr") == spoken


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("In 2046, 25 robots.", "In twenty forty-six, twenty-five robots."),
        ("In 1985 and 2006", "In nineteen eighty-five and two thousand six"),
        ("It costs $1,250.50 today", "It costs one thousand two hundred fifty dollars fifty today"),
        ("$1 or 12.5%", "one dollar or twelve point five percent"),
        ("At 2:30 pm, 9:05 and 8:00", "At two thirty pm, nine oh five and eight o clock"),
        ("The 1st, 22nd and 40th", "The first, twenty-second and fortieth"),
        ("Mr. Smith & Mrs. Jones", "Mister Smith and Missus Jones"),
        ("1,500,000 people", "one million five hundred thousand people"),
        ("Louis XIV, Henry V and chapter IV", "Louis the fourteenth, Henry the fifth and chapter four"),
        ("I am James V. Smith, a VIP", "I am James V. Smith, a VIP"),
    ],
)
def test_english_text(text: str, spoken: str) -> None:
    assert spoken_text(text, "en") == spoken


def test_english_numbers() -> None:
    assert english_number(999_999) == "nine hundred ninety-nine thousand nine hundred ninety-nine"
    assert english_ordinal(101) == "one hundred first"


def test_other_languages_keep_their_digits() -> None:
    assert spoken_text("25 robots 🤖", "es") == "25 robots"


def test_paragraphs() -> None:
    assert paragraphs("Un\ndeux\n\n  \n trois ") == ["Un deux", "trois"]
    assert paragraphs("  \n ") == []
