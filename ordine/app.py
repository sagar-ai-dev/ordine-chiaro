"""Web app and REST API: uvicorn ordine.app:app"""
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import llm
from .pipeline import OrderReader, to_dict
from .store import Store

app = FastAPI(title="Ordine Chiaro")
store = Store(os.getenv("ORDERS_DB", "orders.db"))
reader = OrderReader(learned=store.learned())


class Message(BaseModel):
    customer: str = Field("", max_length=100)
    message: str = Field(min_length=1, max_length=5000)


class Line(BaseModel):
    raw: str
    phrase: str = ""
    code: str
    qty: float = Field(gt=0, le=100000)
    corrected: bool = False


class Confirmed(Message):
    lines: list[Line] = Field(min_length=1)


@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "index.html")


@app.get("/api/catalog")
def catalog():
    return {"customers": list(reader.history),
            "products": [{"code": p.code, "name": p.name, "unit": p.unit} for p in reader.catalog.values()]}


@app.post("/api/read")
def read(m: Message):
    lines = reader.read(m.message, m.customer)
    if llm.enabled():
        for line in lines:
            if line.status == "review" and any(r.startswith(("Ambiguo", "Prodotto non")) for r in line.reasons):
                code = llm.suggest(line)
                if code:
                    line.reasons.append(f"Suggerimento AI: {reader.catalog[code].name}")
    return {"lines": to_dict(lines)}


@app.post("/api/orders", status_code=201)
def confirm(o: Confirmed):
    for l in o.lines:
        if l.code not in reader.catalog:
            raise HTTPException(422, f"Codice sconosciuto: {l.code}")
    lines = [{**l.model_dump(), "unit": reader.catalog[l.code].unit} for l in o.lines]
    order_id = store.save(o.customer, o.message, lines)
    reader.learned.update(store.learned())
    return store.order(order_id)


@app.get("/api/orders/{order_id}")
def get_order(order_id: int):
    order = store.order(order_id)
    if not order:
        raise HTTPException(404, "Ordine non trovato")
    return order
