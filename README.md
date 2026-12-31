# Ordine Chiaro

Restaurants send food orders the way people talk: "20 kg fiordilatte, pelati 3 ct, lievito".
Someone at the distributor then types them into the ERP by hand. Ordine Chiaro reads the message,
finds the product codes and quantities, and prepares the order. When it is not sure, it asks a person and says why.

## Why this problem

- Ergon Informatica (Castelfranco Veneto), which makes ERP software for food companies, gave this problem to
  University of Padua students in 2025: [project brief](https://www.math.unipd.it/~tullio/IS-1/2025/Progetto/C8.pdf).
- Products such as [Choco](https://openai.com/index/choco) sell order automation to food distributors.

This is an independent project, not connected to either company.

## Results

"Wrong and not flagged" matters most: it is a mistake nobody would see before the truck leaves.

| Messages | Lines | Ready without a person | Wrong and not flagged |
|---|---|---|---|
| test.json, first run | 48 | 36 | 0 |
| fresh.json, first run (after a rule change) | 38 | 32 | **2** |
| test.json, final version | 48 | 35 | 0 |
| fresh.json, final version | 38 | 29 | 0 |

The first run on fresh messages is the fairest number. It found two silent mistakes ("pelati bio" read as normal
pelati, and "farina" from an unknown customer). Both causes were fixed, so the last two rows are no longer unseen data.
All messages, customers and products are invented. Real orders will be messier, so measure again on real ones.

## How it works

1. `parser.py` splits the message and finds quantity and unit with rules. A quantity is never guessed by a model.
2. `matcher.py` compares the words with the catalogue using character n-grams (TF-IDF), which survive typos such as
   "prosciuto". Products the customer usually buys get a small bonus.
3. `pipeline.py` converts units (60 bottles are 5 crates) and flags doubts: unknown or ambiguous product, unusual or
   missing quantity, wrong unit, unexplained word, repeated product.
4. `store.py` saves the confirmed order in SQLite and remembers corrections for that customer.
5. `llm.py` is optional. It may suggest one of the listed products for a doubtful line, and a person still confirms.
   It is tested with simulated replies only, not with a live model.

## Run it

```
pip install -r requirements.txt
uvicorn ordine.app:app
```

Open http://localhost:8000. API docs are at http://localhost:8000/docs.
Tests: `python -m pytest`. Evaluation: `python -m eval.run_eval fresh`.

## Limits

- Text only. Voice messages and photos would need speech-to-text and OCR before step 1.
- "1.000" is read as one thousand and always sent to a person, because some people mean 1.
- Number words above thirty are not read ("quaranta" goes to a person).
- No login, and no connection to a real ERP: the output is JSON.

## Author

Sagar Lal
