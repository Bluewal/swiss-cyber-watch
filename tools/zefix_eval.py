"""The commercial register's API against the head offices of the site (workflow "AI shadow test", test "zefix"). Changes
nothing. Names already public only: the register's and those of entities.json. One slow pass, never scheduled."""
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import zefix  # noqa: E402
from common import FeedError  # noqa: E402

SHOWN = {"Geneva": "Genève", "Zurich": "Zürich", "Lucerne": "Luzern", "Biel": "Biel/Bienne"}


def main() -> int:
    auth = zefix.account()
    if not auth:
        raise SystemExit("ZEFIX_USER or ZEFIX_PASSWORD missing")
    for form in ("Visilab", "visilab*", "*visilab*"):
        try:
            found = zefix.search(form, auth)
        except FeedError as exc:
            print(f"{form}: {exc}")
            if str(exc) in ("HTTP 401", "HTTP 403"):
                raise SystemExit("the account is not open yet, or the password is wrong") from None
            continue
        print(f"{form}: {len(found)} companies, fields {sorted(found[0]) if found else '-'}: "
              + "; ".join(f"{c.get('name')} -> {c.get('legalSeat')}" for c in found[:12]))
        time.sleep(1)
    load = lambda f: json.loads((ROOT / f).read_text(encoding="utf-8"))
    known = {**load("collector/entities.json")["seats"],
             **{e["org"]: SHOWN.get(e["place"], e["place"]) for e in load("site/data/register-2026.json")["incidents"]
                if e["org"] and e["head_office"]}}
    count, refused, wrong, tried = Counter(), [], 0, 0
    towns = {zefix.town(s) for s in known.values()}
    for name, seat in known.items():
        try:
            found = {zefix.town(t): c for t, c in zefix.seats(name, zefix.search(name, auth)).items()}
        except FeedError as exc:
            count["error"] += 1
            print(f"error    | {name}: {exc}")
            if count["error"] >= 5:
                raise SystemExit("too many errors: stopped") from None
            continue
        finally:
            time.sleep(1)
        kind = "unknown" if not found else "confirmed" if zefix.town(seat) in found else "refused"
        count[kind] += 1
        if kind == "refused":
            refused.append(f"{name} ({seat}): " + ", ".join(f"{c} -> {t}" for t, c in list(found.items())[:4]))
        if found:
            others = towns - {zefix.town(seat)}
            tried += len(others)
            wrong += len(others & set(found))
    checked = count["confirmed"] + count["refused"]
    lines = [f"{dict(count)}", f"right seats refused: {count['refused']} of {checked}",
             f"wrong seats accepted: {wrong} of {tried}", *refused]
    print("\n".join(lines))
    if os.environ.get("REPORT_MD"):
        Path(os.environ["REPORT_MD"]).write_text("## Zefix\n\n" + "\n".join(f"- {x}" for x in lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
