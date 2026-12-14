"""Texte prêt à être lu à voix haute : nombres, heures, monnaies et abréviations écrits en toutes lettres.

Pocket TTS lit mal les chiffres (constaté par un essai réel : « 25 robots » devient incompréhensible, alors que
« vingt-cinq robots » est parfait). La conversion existe pour le français et l'anglais ; pour les autres langues,
l'interface conseille d'écrire les nombres en lettres.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable

SPACES = "[   ]"
MAX_SPOKEN = 10**12


def _digits(text: str, zero_to_nine: list[str]) -> str:
    return " ".join(zero_to_nine[int(char)] for char in text)


# Chiffres romains de 1 à 39, en majuscules : siècles, rois, chapitres. Au-delà (L, C, D, M), trop de sigles et de
# mots se confondent avec un nombre (« Le », « Ce », « CD », « MM. »).
ROMAN = r"\b(?=[IVX])(X{0,3}(?:IX|IV|V?I{0,3}))"


def _roman(numeral: str) -> int:
    values = [{"I": 1, "V": 5, "X": 10}[char] for char in numeral]
    return sum(-value if value < following else value for value, following in zip(values, [*values[1:], 0]))


def _roman_numbers(text: str, rulers: str, ruler: Callable[[str, int], str]) -> str:
    """« Louis XIV », « chapitre IV ». Une lettre seule n'est un nombre qu'après un nom de souverain (« Henri V »),
    et jamais devant un point : « George V. Smith » est une initiale."""
    text = re.sub(rf"\b({rulers}) {ROMAN}(?!\w)(?!(?<= [IVX])\.\s)", lambda m: ruler(m[1], _roman(m[2])), text)
    return re.sub(rf"(?=\w\w){ROMAN}(?!\w)", lambda m: str(_roman(m[1])), text)


# --- Français -------------------------------------------------------------------------------------------

_FR = (
    "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf"
).split()
_FR_TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _french_below_100(n: int) -> str:
    if n < 20:
        return _FR[n]
    if n >= 80:
        return "quatre-vingts" if n == 80 else f"quatre-vingt-{_FR[n - 80]}"
    ten, unit = (6, n - 60) if n >= 70 else divmod(n, 10)
    if unit == 0:
        return _FR_TENS[ten]
    return f"{_FR_TENS[ten]} et {_FR[unit]}" if unit in (1, 11) else f"{_FR_TENS[ten]}-{_FR[unit]}"


def _french_below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    if hundreds == 0:
        return _french_below_100(rest)
    words = "cent" if hundreds == 1 else f"{_FR[hundreds]} cent{'s' if rest == 0 else ''}"
    return f"{words} {_french_below_100(rest)}" if rest else words


def french_number(n: int) -> str:
    if n >= MAX_SPOKEN:
        return _digits(str(n), _FR)
    if n < 1000:
        return _french_below_1000(n)
    words = []
    for size, name in ((10**9, "milliard"), (10**6, "million")):
        count, n = divmod(n, size)
        if count:
            words.append(f"{_french_below_1000(count)} {name}{'s' if count > 1 else ''}")
    thousands, n = divmod(n, 1000)
    if thousands:
        # « quatre-vingts » et « deux cents » perdent leur s devant mille.
        count = re.sub(r"(vingt|cent)s$", r"\1", _french_below_1000(thousands))
        words.append("mille" if thousands == 1 else f"{count} mille")
    if n:
        words.append(_french_below_1000(n))
    return " ".join(words)


def french_ordinal(n: int) -> str:
    if n == 1:
        return "premier"
    words = re.sub(r"(vingt|cent|million|milliard)s$", r"\1", french_number(n))
    if words.endswith("cinq"):
        return f"{words}uième"
    if words.endswith("neuf"):
        return f"{words[:-1]}vième"
    return f"{words.removesuffix('e')}ième"


def _french_decimal(decimals: str) -> str:
    zeros = len(decimals) - len(decimals.lstrip("0"))
    rest = decimals[zeros:]
    return " ".join(["zéro"] * zeros + ([french_number(int(rest))] if rest else []))


_FR_UNITS = {
    "%": "pour cent",
    "€": "euros",
    "$": "dollars",
    "£": "livres",
    "FCFA": "francs C F A",
    "km/h": "kilomètres à l'heure",
    "km": "kilomètres",
    "cm": "centimètres",
    "mm": "millimètres",
    "kg": "kilos",
    "°C": "degrés",
    "°": "degrés",
}
_FR_WORDS: tuple[tuple[str, str], ...] = (
    (r"\bMM\.\s", "Messieurs "),
    (r"\bM\.\s(?=[A-ZÀ-Ý])", "Monsieur "),
    (r"\bMme\b\.?", "Madame"),
    (r"\bMlle\b\.?", "Mademoiselle"),
    (r"\bDr\b\.?", "Docteur"),
    (r"\bSt\b(?=[ -][A-ZÀ-Ý])", "Saint"),
    (r"\bSte\b(?=[ -][A-ZÀ-Ý])", "Sainte"),
    (r"\betc\.", "et cetera"),
    (r"\b[nN]°\s?(?=\d)", "numéro "),
    (r"\s&\s", " et "),
    (r"\s\+\s", " plus "),
    (r"\s=\s", " égale "),
)


_FR_RULERS = (
    "Louis|Henri|Charles|Philippe|Georges|Édouard|Guillaume|Jacques|Napoléon|Jean|Pie|Léon|Benoît|Grégoire|Alexandre|"
    "Alphonse|Ferdinand|Frédéric|Gustave|Baudouin|Ptolémée|Ramsès|Thoutmôsis|Hassan|Mohammed"
)
_PLAIN_SUFFIX = {"ᵉ": "e", "ᵉʳ": "er", "ʳᵉ": "re"}


def _spoken_french(text: str) -> str:
    for pattern, replacement in _FR_WORDS:
        text = re.sub(pattern, replacement, text)

    # « XVIe siècle », « François Ier », « Louis XIV ».
    suffixes = rf"{ROMAN}(ère|re|er|ʳᵉ|ᵉʳ|ème|e|ᵉ)(?!\w)"
    text = re.sub(suffixes, lambda m: f"{_roman(m[1])}{_PLAIN_SUFFIX.get(m[2], m[2])}", text)
    text = _roman_numbers(text, _FR_RULERS, lambda name, n: f"{name} {n}")

    def hour(match: re.Match[str]) -> str:
        hours, minutes = int(match[1]), int(match[2] or 0)
        if hours > 24 or minutes > 59:
            return match[0]
        count = "une" if hours == 1 else re.sub(r"\bun$", "une", french_number(hours))
        spoken = f"{count} heure{'s' if hours > 1 else ''}"
        return f"{spoken} {french_number(minutes)}" if minutes else spoken

    text = re.sub(rf"\b(\d{{1,2}}){SPACES}?[hH](?:{SPACES}?(\d{{2}}))?\b", hour, text)
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", hour, text)
    text = re.sub(r"\b1(?:re|ère)\b", "première", text)
    text = re.sub(r"\b2nde?\b", lambda m: "seconde" if m[0].endswith("e") else "second", text)
    text = re.sub(r"\b(\d{1,6})(?:er|e|ème|eme)\b", lambda m: french_ordinal(int(m[1])), text)

    units = "|".join(re.escape(unit) for unit in sorted(_FR_UNITS, key=len, reverse=True))
    number = rf"(\d{{1,3}}(?:{SPACES}\d{{3}})+(?!\d)|\d+)(?:[,.](\d+))?(?:{SPACES}?({units})(?![A-Za-zÀ-ÿ]))?"

    def spoken(match: re.Match[str]) -> str:
        whole, decimals, unit = re.sub(SPACES, "", match[1]), match[2], match[3]
        if len(whole) > 1 and whole.startswith("0"):
            words = _digits(whole, _FR)
        else:
            words = french_number(int(whole))
        name = _FR_UNITS.get(unit or "", "")
        if unit in ("€", "$", "£") and decimals and len(decimals) == 2:
            cents = f" {french_number(int(decimals))}" if int(decimals) else ""
            return f"{words} {_singular(name, whole)}{cents}"
        if decimals:
            words += f" virgule {_french_decimal(decimals)}"
        return f"{words} {_singular(name, whole)}" if name else words

    return re.sub(number, spoken, _space_out_digits(text))


def _singular(name: str, whole: str) -> str:
    """« un euro », « un kilomètre à l'heure »."""
    if int(whole) > 1 or name in ("pour cent", "percent"):
        return name
    first, *rest = name.split(" ")
    return " ".join([first.removesuffix("s"), *rest])


# --- Anglais --------------------------------------------------------------------------------------------

_EN = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen"
).split()
_EN_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def _english_below_100(n: int) -> str:
    if n < 20:
        return _EN[n]
    ten, unit = divmod(n, 10)
    return f"{_EN_TENS[ten - 2]}-{_EN[unit]}" if unit else _EN_TENS[ten - 2]


def _english_below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    if hundreds == 0:
        return _english_below_100(rest)
    words = f"{_EN[hundreds]} hundred"
    return f"{words} {_english_below_100(rest)}" if rest else words


def english_number(n: int) -> str:
    if n >= MAX_SPOKEN:
        return _digits(str(n), _EN)
    if n < 1000:
        return _english_below_1000(n)
    words = []
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        count, n = divmod(n, size)
        if count:
            words.append(f"{_english_below_1000(count)} {name}")
    if n:
        words.append(_english_below_1000(n))
    return " ".join(words)


def english_year(n: int) -> str:
    """Lecture d'une année : « nineteen eighty-five », « two thousand six », « twenty forty-six »."""
    century, rest = divmod(n, 100)
    if century % 10 == 0 and rest < 10:
        return english_number(n)
    if rest == 0:
        return f"{_english_below_100(century)} hundred"
    return f"{_english_below_100(century)} {'oh ' if rest < 10 else ''}{_english_below_100(rest)}"


_EN_ORDINALS = {
    "one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth",
}  # fmt: skip


def english_ordinal(n: int) -> str:
    head, last = re.match(r"(.*[ -])?(\w+)$", english_number(n)).groups()  # type: ignore[union-attr]
    if last in _EN_ORDINALS:
        last = _EN_ORDINALS[last]
    else:
        last = f"{last[:-1]}ieth" if last.endswith("y") else f"{last}th"
    return f"{head or ''}{last}"


_EN_UNITS = {
    "%": "percent",
    "€": "euros",
    "km/h": "kilometers per hour",
    "mph": "miles per hour",
    "km": "kilometers",
    "cm": "centimeters",
    "mm": "millimeters",
    "kg": "kilograms",
    "°C": "degrees",
    "°F": "degrees",
    "°": "degrees",
}
_EN_PREFIXES = {"$": "dollars", "£": "pounds", "€": "euros"}
_EN_WORDS: tuple[tuple[str, str], ...] = (
    (r"\bMr\b\.?", "Mister"),
    (r"\bMrs\b\.?", "Missus"),
    (r"\bMs\b\.?", "Miz"),
    (r"\bDr\b\.?(?=\s[A-Z])", "Doctor"),
    (r"\betc\.", "et cetera"),
    (r"\b[nN]o\.\s?(?=\d)", "number "),
    (r"\s&\s", " and "),
    (r"\s\+\s", " plus "),
    (r"\s=\s", " equals "),
)


# « Louis XIV » se lit « Louis the fourteenth », mais « chapter IV » se lit « chapter four ».
_EN_RULERS = (
    "Louis|Henry|Charles|Elizabeth|George|Edward|William|James|Richard|Philip|Napoleon|John Paul|Benedict|Pius|Francis|"
    "Leo|Gregory|Alexander|Nicholas|Catherine|Frederick|Ptolemy|Ramses|Ramesses|Amenhotep|Thutmose|Hassan|Mohammed"
)


def _spoken_english(text: str) -> str:
    for pattern, replacement in _EN_WORDS:
        text = re.sub(pattern, replacement, text)
    text = _roman_numbers(text, _EN_RULERS, lambda name, n: f"{name} the {english_ordinal(n)}")

    def hour(match: re.Match[str]) -> str:
        hours, minutes = int(match[1]), int(match[2])
        if hours > 24 or minutes > 59:
            return match[0]
        if minutes == 0:
            return f"{english_number(hours)}{'' if match[3] else ' o clock'}"
        return f"{english_number(hours)} {'oh ' if minutes < 10 else ''}{english_number(minutes)}"

    text = re.sub(r"\b(\d{1,2}):(\d{2})\b(?=(\s?[ap]\.?m)?)", hour, text)
    text = re.sub(r"\b(\d{1,6})(?:st|nd|rd|th)\b", lambda m: english_ordinal(int(m[1])), text)

    def money(match: re.Match[str]) -> str:
        whole, decimals, name = match[2].replace(",", ""), match[3], _EN_PREFIXES[match[1]]
        cents = f" {english_number(int(decimals))}" if decimals and int(decimals) else ""
        return f"{english_number(int(whole))} {_singular(name, whole)}{cents}"

    text = re.sub(r"([$£€])\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{2}))?\b", money, text)

    units = "|".join(re.escape(unit) for unit in sorted(_EN_UNITS, key=len, reverse=True))
    number = rf"(\d{{1,3}}(?:,\d{{3}})+(?!\d)|\d+)(?:\.(\d+))?(?:{SPACES}?({units})(?![A-Za-z]))?"

    def spoken(match: re.Match[str]) -> str:
        whole, decimals, name = match[1].replace(",", ""), match[2], _EN_UNITS.get(match[3] or "", "")
        n = int(whole)
        if len(whole) > 1 and whole.startswith("0"):
            words = _digits(whole, _EN)
        elif not name and not decimals and len(match[1]) == 4 and 1100 <= n < 2100:
            words = english_year(n)
        else:
            words = english_number(n)
        if decimals:
            words += f" point {_digits(decimals, _EN)}"
        return f"{words} {_singular(name, whole) if not decimals else name}" if name else words

    return re.sub(number, spoken, _space_out_digits(text))


# --- Commun ---------------------------------------------------------------------------------------------

_LANGUAGES: dict[str, Callable[[str], str]] = {"fr": _spoken_french, "en": _spoken_english}


def _space_out_digits(text: str) -> str:
    """« 4K », « MP3 » : les chiffres sont lus à part. « 10-12 » devient « 10 12 »."""
    text = re.sub(r"(?<=\d)\s?[-–]\s?(?=\d)", " ", text)
    return re.sub(r"(?<=[A-Z])(?=\d)|(?<=\d)(?=[A-Z](?!FA|C\b|F\b))", " ", text)


def _clean(text: str) -> str:
    """Retire ce qui ne se lit pas : émojis, caractères de contrôle et marques de mise en forme."""
    text = unicodedata.normalize("NFC", text).replace("…", "...").replace("—", ", ").replace("–", "-")
    kept = "".join(
        char if char in "\n\t°€$£%&+=" or unicodedata.category(char)[0] not in "CS" else " " for char in text if char not in "*#_~`|<>‍️"
    )
    return re.sub(r"[ \t]+", " ", kept).strip()


def converts_numbers(language: str) -> bool:
    return language in _LANGUAGES


def spoken_text(text: str, language: str) -> str:
    """Le texte exact envoyé à la voix."""
    cleaned = _clean(text)
    convert = _LANGUAGES.get(language)
    result = convert(cleaned) if convert else cleaned
    return re.sub(r"[ \t]+", " ", result).replace(" ,", ",").strip()


def has_speech(text: str) -> bool:
    return any(char.isalpha() for char in text)


def paragraphs(text: str) -> list[str]:
    """Une ligne vide sépare deux paragraphes, avec un silence entre les deux."""
    return [" ".join(part.split()) for part in re.split(r"\n\s*\n", text) if part.strip()]
