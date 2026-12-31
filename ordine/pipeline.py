"""Message -> order lines. Sure lines are ready; every doubt goes to a person, with the reason."""
import re
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher

from .matcher import Matcher, load_catalog, load_history
from .parser import ParsedLine, parse_message

MIN_MATCH = 0.50    # below this the product is not recognised
MIN_MARGIN = 0.08   # the best product must beat the second one by this much
UNUSUAL = 3         # times bigger or smaller than the customer's usual quantity


@dataclass
class OrderLine:
    raw: str
    phrase: str
    code: str | None
    product: str | None
    qty: float | None
    unit: str | None
    status: str                  # "ok", "review" or "note"
    reasons: list[str] = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)


class OrderReader:
    def __init__(self, catalog=None, history=None, learned=None):
        self.catalog = catalog or load_catalog()
        self.history = load_history() if history is None else history
        self.learned = learned if learned is not None else {}   # (customer, phrase) -> code, from past corrections
        self.matcher = Matcher(self.catalog)

    def read(self, message: str, customer: str = "") -> list[OrderLine]:
        lines = [self._line(p, customer) for p in parse_message(message) if p.text or p.qty is not None]
        seen = {}
        for line in lines:
            if line.code and line.status != "note":
                if line.code in seen:
                    for l in (line, seen[line.code]):
                        self._flag(l, "Prodotto ripetuto nello stesso ordine")
                seen[line.code] = line
        return lines

    @staticmethod
    def _flag(line: OrderLine, reason: str):
        line.status = "review"
        if reason not in line.reasons:
            line.reasons.append(reason)

    def _line(self, p: ParsedLine, customer: str) -> OrderLine:
        bought = self.history.get(customer, {})
        ranked = self.matcher.rank(p.text, bought) if p.text else []
        known = self.learned.get((customer, p.text))
        candidates = [{"code": c, "name": self.catalog[c].name, "score": round(s, 2)} for c, s, _ in ranked]
        similarity = ranked[0][2] if ranked else 0
        if p.qty is None and not known and similarity < MIN_MATCH:
            return OrderLine(p.raw, p.text, None, None, None, None, "note", ["Non sembra un prodotto: da leggere"])
        line = OrderLine(p.raw, p.text, None, None, p.qty, p.unit, "ok", [], candidates)
        if known:
            line.code = known
        elif similarity >= MIN_MATCH:
            line.code = ranked[0][0]
            if len(ranked) > 1 and ranked[0][1] - ranked[1][1] < MIN_MARGIN:
                self._flag(line, f"Ambiguo: {self.catalog[ranked[0][0]].name} o {self.catalog[ranked[1][0]].name}?")
        else:
            self._flag(line, "Prodotto non riconosciuto")
        if line.code:
            line.product = self.catalog[line.code].name
            same = [] if known else self._equally_possible(p.text, bought)
            if len(same) > 1 and not any(r.startswith("Ambiguo") for r in line.reasons):
                self._flag(line, "Ambiguo: " + " o ".join(self.catalog[c].name for c in same[:3]) + "?")
            extra = [] if known else self._unexplained(p.text, line.code)
            if extra:
                self._flag(line, f"Parola non riconosciuta: {', '.join(extra)}")
            self._quantity(line, p, bought.get(line.code))
        if p.corrected:
            self._flag(line, "Il cliente ha corretto la quantità")
        if p.thousands:
            self._flag(line, f"Letto come {p.qty:g}: confermare")
        if p.odd_unit:
            self._flag(line, f"Unità da convertire: scritto {p.odd_unit}")
        if p.several:
            self._flag(line, "Più quantità nella stessa riga")
        return line

    def _equally_possible(self, text: str, bought: dict) -> list[str]:
        """All products that contain every word written: "farina" alone fits more than one flour."""
        words, fits = text.split(), []
        for product in self.catalog.values():
            if text in product.aliases:
                return [product.code]
            labels = set(re.findall(r"\w+", " ".join((product.name, *product.aliases)).lower()))
            if all(any(SequenceMatcher(None, w, x).ratio() >= 0.85 for x in labels) for w in words):
                fits.append(product.code)
        usual = [c for c in fits if c in bought]
        return usual if len(usual) == 1 else fits

    def _unexplained(self, text: str, code: str) -> list[str]:
        """Words that look like nothing in the product: "salsa della casa" is not just any sauce."""
        product = self.catalog[code]
        labels = set(re.findall(r"\w+", " ".join((product.name, *product.aliases)).lower()))
        return [w for w in text.split() if len(w) > 2 and not w.isdigit()
                and max(SequenceMatcher(None, w, x).ratio() for x in labels) < 0.7]

    def _quantity(self, line: OrderLine, p: ParsedLine, usual: tuple[float, int] | None):
        product = self.catalog[line.code]
        line.unit = product.unit
        if p.qty is None:
            if usual:
                line.qty = usual[0]
                self._flag(line, "Quantità mancante: proposta quella abituale")
            else:
                self._flag(line, "Quantità mancante")
            return
        if p.unit and p.unit != product.unit:
            if p.unit == product.piece:
                line.qty = p.qty / product.pack_size      # 24 bottles -> 2 crates of 12
            else:
                self._flag(line, f"Unità diversa: scritto {p.unit}, venduto a {product.unit}")
        if line.qty <= 0:
            self._flag(line, "Quantità non valida")
        if product.unit != "kg" and line.qty != int(line.qty):
            self._flag(line, f"Non corrisponde a {product.unit} interi")
        if usual and not usual[0] / UNUSUAL <= line.qty <= usual[0] * UNUSUAL:
            self._flag(line, f"Quantità insolita: di solito {usual[0]:g}")


def to_dict(lines: list[OrderLine]) -> list[dict]:
    return [asdict(l) for l in lines]
