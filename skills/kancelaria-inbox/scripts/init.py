# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Tworzy pusty katalog danych kancelarii i rejestr SQLite. Nie nadpisuje istniejącej bazy."""

import argparse
import sqlite3
from settings import data_root, BASE

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--katalog", help="katalog danych (domyślnie zmienna KANCELARIA_DIR)")
r = data_root(ap.parse_args().katalog)
p = r / ".data/kancelaria.db"
if p.exists():
    raise SystemExit(f"Baza {p} istnieje. Nie nadpisuję.")
r.mkdir(parents=True, exist_ok=True)
for f in ["inbox", "do-zatwierdzenia", "odrzucone", "sprawy", ".data"]:
    (r / f).mkdir(exist_ok=True)
with sqlite3.connect(p) as db:
    db.executescript((BASE / "assets/schema.sql").read_text(encoding="utf8"))
print(f"Utworzono pusty rejestr: {p}")
