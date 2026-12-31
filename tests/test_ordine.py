import random

import httpx
import pytest
from fastapi.testclient import TestClient

from eval.run_eval import evaluate
from ordine import llm
from ordine.parser import parse_message
from ordine.pipeline import OrderReader

GINO, PUB, ADIGE = "Pizzeria Da Gino", "Pub Il Cinghiale", "Trattoria Adige"


@pytest.fixture(scope="module")
def reader():
    return OrderReader()


@pytest.mark.parametrize("text,qty,unit,product", [
    ("2,5 kg parmigiano", 2.5, "kg", "parmigiano"),
    ("patatine x8", 8, None, "patatine"),
    ("6 sacchi farina 00", 6, "sacco", "farina 00"),
    ("mezzo kg gorgonzola", 0.5, "kg", "gorgonzola"),
])
def test_parser(text, qty, unit, product):
    line = parse_message(text)[0]
    assert (line.qty, line.unit, line.text) == (qty, unit, product)


def test_decimal_comma_does_not_split_but_list_comma_does():
    assert len(parse_message("2,5 kg speck, 3 kg cotto")) == 2


def test_bottles_become_crates(reader):
    line = reader.read("60 bottiglie acqua naturale", GINO)[0]
    assert (line.code, line.qty, line.status) == ("BEV001", 5, "ok")


def test_history_picks_the_right_onion(reader):
    assert reader.read("2 cipolle", GINO)[0].code == "VER006"
    assert reader.read("2 cipolle", ADIGE)[0].code == "VER007"


@pytest.mark.parametrize("text,customer,reason", [
    ("200 kg mozzarella julienne", GINO, "insolita"),
    ("60 lattine cola", PUB, "interi"),
    ("8 kg pollo, anzi 10", ADIGE, "corretto"),
    ("3 kg triglie", "", "non riconosciuto"),
    ("4 sacchi cipolla", "", "Ambiguo"),
    ("lievito", GINO, "mancante"),
    ("5 kg cotto, 2 kg cotto", GINO, "ripetuto"),
])
def test_doubts_go_to_a_person(reader, text, customer, reason):
    line = reader.read(text, customer)[-1]
    assert line.status == "review" and any(reason in r for r in line.reasons)


def test_italian_thousands_are_not_read_as_one(reader):
    line = reader.read("1.000 tovaglioli", "")[0]
    assert line.qty == 1000 and line.status == "review"


def test_odd_input_never_crashes(reader):
    rnd = random.Random(1)
    for _ in range(500):
        reader.read("".join(rnd.choice("abcx 0123456789,.;-\n/½٣ékgct") for _ in range(40)), "")


def test_free_text_is_kept_as_a_note(reader):
    assert reader.read("il campanello non funziona", GINO)[0].status == "note"


@pytest.mark.parametrize("name", ["dev", "test", "fresh"])
def test_no_silent_errors(name):
    r = evaluate(name)
    assert r["ready"] == r["ready_correct"] and r["missed"] == 0


def test_llm_can_only_choose_a_listed_product(reader, monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://llm")
    monkeypatch.setenv("LLM_MODEL", "m")
    line = reader.read("10 kg prosciutto", "")[0]

    def ask(content, status=200):
        t = httpx.MockTransport(lambda _: httpx.Response(status, json={"choices": [{"message": {"content": content}}]}))
        return llm.suggest(line, httpx.Client(transport=t))
    assert ask('{"code": "SAL001"}') == "SAL001"
    assert ask('{"code": "INVENTED"}') is None
    assert ask("not json") is None
    assert ask("", 500) is None


def test_api_saves_and_learns(tmp_path, monkeypatch):
    from ordine import app as web
    from ordine.store import Store
    monkeypatch.setattr(web, "store", Store(str(tmp_path / "t.db")))
    monkeypatch.setattr(web, "reader", OrderReader())
    c = TestClient(web.app)
    body = {"customer": PUB, "message": "salsa della casa 4"}
    first = c.post("/api/read", json=body).json()["lines"][0]
    assert first["status"] == "review"
    line = {"raw": first["raw"], "phrase": first["phrase"], "code": "POM002", "qty": 4, "corrected": True}
    saved = c.post("/api/orders", json={**body, "lines": [line]})
    assert saved.status_code == 201 and saved.json()["lines"] == [{"code": "POM002", "qty": 4, "unit": "ct"}]
    again = c.post("/api/read", json=body).json()["lines"][0]
    assert (again["code"], again["status"]) == ("POM002", "ok")
    assert c.post("/api/orders", json={**body, "lines": [{**line, "code": "X"}]}).status_code == 422
    assert c.post("/api/orders", json={**body, "lines": [{**line, "qty": 0}]}).status_code == 422
    assert c.get("/api/orders/99").status_code == 404


def test_grams_are_never_read_as_kilos():
    from ordine.pipeline import OrderReader
    reader = OrderReader()
    for message in ("200 g parmigiano", "300 gr speck", "2 etti di speck", "parmigiano 500 grammi"):
        assert reader.read(message)[0].status == "review", message
    assert reader.read("2 kg parmigiano")[0].status == "ok"
