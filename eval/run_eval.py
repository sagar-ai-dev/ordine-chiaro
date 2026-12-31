"""python -m eval.run_eval [dev|test|fresh]

Codes starting with "?" mean: a person must decide (unknown or ambiguous product).
The number that matters most is "wrong and not flagged": an error nobody would see."""
import json
import sys
from pathlib import Path

from ordine.pipeline import OrderReader


def evaluate(name: str, use_history: bool = True) -> dict:
    reader = OrderReader(history=None if use_history else {})
    r = dict(lines=0, ready=0, ready_correct=0, review=0, review_right_guess=0, missed=0, problems=[])
    for case in json.loads((Path(__file__).parent / f"{name}.json").read_text(encoding="utf-8")):
        want = case["expected"]
        r["lines"] += len(want)
        got = [l for l in reader.read(case["message"], case["customer"]) if l.status != "note"]
        r["missed"] += max(0, len(want) - len(got))
        for l in got:
            right = l.code in want and l.qty is not None and abs(want[l.code] - l.qty) < 1e-6
            if l.status == "ok":
                r["ready"] += 1
                r["ready_correct"] += right
                if not right:
                    r["problems"].append(f"NOT FLAGGED {l.raw!r} -> {l.code} {l.qty}")
            else:
                r["review"] += 1
                r["review_right_guess"] += right
                r["problems"].append(f"review {l.raw!r} -> {l.code} {l.qty} {l.reasons}")
    return r


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "dev"
    for use_history in (True, False):
        r = evaluate(name, use_history)
        print(f"\n{name}, history {'on' if use_history else 'off'}: {r['lines']} lines")
        print(f"  ready without a person  {r['ready']}/{r['lines']}")
        print(f"  wrong and not flagged   {r['ready'] - r['ready_correct']}")
        print(f"  sent to review          {r['review']} (first guess right in {r['review_right_guess']})")
        print(f"  missed lines            {r['missed']}")
        if use_history:
            print("  " + "\n  ".join(r["problems"]))
