"""Find the catalogue product a customer means, using spelling similarity and order history."""
import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer

DATA = Path(__file__).parent.parent / "data"


@dataclass(frozen=True)
class Product:
    code: str
    name: str
    unit: str        # the unit the warehouse sells
    pack_size: float # how many `piece` are inside one unit
    piece: str
    aliases: tuple[str, ...]


def load_catalog(path: Path = DATA / "catalog.csv") -> dict[str, Product]:
    with open(path, encoding="utf-8") as f:
        return {r["code"]: Product(r["code"], r["name"], r["unit"], float(r["pack_size"]), r["piece"],
                                   tuple(a for a in r["aliases"].split("|") if a)) for r in csv.DictReader(f)}


def load_history(path: Path = DATA / "history.csv") -> dict[str, dict[str, tuple[float, int]]]:
    out = defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["customer"]][r["code"]] = (float(r["usual_qty"]), int(r["times"]))
    return dict(out)


class Matcher:
    HISTORY_BONUS = 0.15

    def __init__(self, catalog: dict[str, Product]):
        self.labels, self.codes = [], []
        for p in catalog.values():
            for label in (p.name, *p.aliases):
                self.labels.append(label.lower())
                self.codes.append(p.code)
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        self.matrix = self.vec.fit_transform(self.labels)

    def rank(self, text: str, bought: dict | None = None, k: int = 5) -> list[tuple[str, float, float]]:
        """Best products as (code, final score, text similarity)."""
        sims = (self.matrix @ self.vec.transform([text.lower()]).T).toarray().ravel()
        best = defaultdict(float)
        for code, s in zip(self.codes, sims):
            best[code] = max(best[code], float(s))
        rows = [(c, s + (self.HISTORY_BONUS if bought and c in bought and s > 0.2 else 0), s) for c, s in best.items()]
        return sorted(rows, key=lambda r: -r[1])[:k]
