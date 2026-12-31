"""Turn a free-text Italian order into lines: quantity + unit + product words.

Rules are used here, not a language model: a quantity must never be invented.
"""
import re
from dataclasses import dataclass

NUMBERS = {"un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7,
           "otto": 8, "nove": 9, "dieci": 10, "dodici": 12, "quindici": 15, "venti": 20, "trenta": 30,
           "mezzo": 0.5, "mezza": 0.5}
UNITS = {"kg": "kg kili chili chilo kilo kg. kgs", "l": "l lt litri litro", "ct": "ct cartone cartoni crt scatola scatole",
         "cassa": "cassa casse", "cassetta": "cassetta cassette", "sacco": "sacco sacchi", "busta": "busta buste",
         "latta": "latta latte barattolo barattoli", "fusto": "fusto fusti", "tanica": "tanica taniche",
         "vasetto": "vasetto vasetti", "mazzo": "mazzo mazzi mazzetti",
         "bottiglia": "bottiglia bottiglie bott", "lattina": "lattina lattine", "pz": "pz pezzi pezzo"}
UNIT_OF = {word: unit for unit, words in UNITS.items() for word in words.split()}
THOUSANDS = re.compile(r"\d{1,3}(?:\.\d{3})+")
_num = r"\d{1,3}(?:\.\d{3})+|(?!0\d)\d+(?:[.,]\d+)?|" + "|".join(sorted(NUMBERS, key=len, reverse=True))
_unit = "|".join(sorted(map(re.escape, UNIT_OF), key=len, reverse=True))
QTY = re.compile(rf"(?<![\w.,])(?:x\s*)?({_num})\s*(?:x(?=\s|$)\s*)?(?:({_unit})(?!\w))?(?![\w%])", re.I)
# Units that no product is sold in: "200 g" must never pass as 200 kg
SMALL_UNIT = re.compile(rf"(?<![\w.,])(?:{_num})\s*(g|gr|grammi|grammo|hg|etto|etti|ml|cl|dl|q|quintale|quintali)\b", re.I)
FILLER = re.compile(r"\b(ciao|buongiorno|buonasera|salve|grazie( mille)?|per favore|mi (mandi|porti|servono|serve|mandate)"
                    r"|ci (servono|serve|mandate)|vorrei|avrei bisogno|aggiungi|anche|poi|ordine|per domani|domani|di|del|della"
                    r"|dei|delle|solit[aoie]|come sempre|circa|e)\b", re.I)
CORRECTION = re.compile(r"\b(anzi|no aspetta|scusa|facciamo)\b", re.I)


@dataclass
class ParsedLine:
    raw: str
    text: str                 # product words only
    qty: float | None
    unit: str | None
    corrected: bool = False   # the customer changed their mind inside the line
    several: bool = False     # more than one quantity and no correction word
    thousands: bool = False   # written like 1.000, which some people use for 1 kg
    odd_unit: str | None = None   # a unit such as grams, which no product is sold in


def _value(token: str) -> float:
    if THOUSANDS.fullmatch(token):
        return float(token.replace(".", ""))      # Italian 1.000 is one thousand
    return NUMBERS.get(token.lower()) or float(token.replace(",", "."))


def split_message(message: str) -> list[str]:
    parts = re.split(r"\n|;|,(?!\d)|\.(?=\s|$)", message)
    out = []
    for part in parts:
        # "10 pelati e 5 farina": the word "e" starts a new line only when a number follows
        out += re.split(rf"\s+(?:e|più|piu)\s+(?=(?:{_num})\b)", part, flags=re.I)
    merged = []
    for part in (p.strip(" -•*\t") for p in out):
        if merged and part and CORRECTION.match(part):
            merged[-1] += " " + part           # "10 kg pollo, anzi 8" is one line
        elif part:
            merged.append(part)
    return merged


def parse_line(raw: str) -> ParsedLine:
    found = list(QTY.finditer(raw))
    corrected = bool(CORRECTION.search(raw)) and len(found) > 1
    chosen = found[-1] if corrected else (found[0] if found else None)
    qty = _value(chosen.group(1)) if chosen else None
    unit = next((UNIT_OF[m.group(2).lower()] for m in ([chosen] + found if chosen else []) if m.group(2)), None)
    odd = None if chosen and chosen.group(2) else SMALL_UNIT.search(raw)
    text = CORRECTION.sub(" ", FILLER.sub(" ", QTY.sub(" ", raw)))
    text = re.sub(r"[^\w\s']", " ", text)
    return ParsedLine(raw, re.sub(r"\s+", " ", text).strip().lower(), qty, unit, corrected,
                      len(found) > 1 and not corrected,
                      bool(chosen and THOUSANDS.fullmatch(chosen.group(1))), odd.group(1).lower() if odd else None)


def parse_message(message: str) -> list[ParsedLine]:
    return [parse_line(p) for p in split_message(message)]
