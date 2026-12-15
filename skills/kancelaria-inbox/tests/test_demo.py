# /// script
# requires-python = ">=3.12"
# dependencies = ["python-docx>=1.2,<2"]
# ///
"""Test end-to-end na danych tymczasowych. Uruchom: uv run tests/test_demo.py"""

from pathlib import Path
import json
import os
import sqlite3
import subprocess
import tempfile

from docx import Document

root = Path(__file__).resolve().parents[1]


def run(file, *args):
    return subprocess.run(
        ["uv", "run", "--quiet", str(root / "scripts" / file), *args],
        capture_output=True,
        text=True,
        encoding="utf8",
    )


with tempfile.TemporaryDirectory() as tmp:
    r = Path(tmp) / "Dane testowe"
    p = run("importuj.py", "--help")
    assert p.returncode == 0 and "odloz" in p.stdout and "Kody wyjścia" in p.stdout
    assert run("importuj.py", "--katalog", str(r), "lista").returncode == 1  # brak bazy
    os.environ["KANCELARIA_DIR"] = str(r)
    assert run("init.py").returncode == 0
    assert run("init.py").returncode == 1  # nie nadpisuje
    assert run("samples.py").returncode == 0, "samples.py"

    def cmd(*args, fail=False, code=None):
        p = run("importuj.py", *args)
        assert (p.returncode != 0) == fail, (args, p.stderr, p.stdout)
        if code is not None:
            assert p.returncode == code, (args, p.returncode)
        if not fail:
            return json.loads(p.stdout)

    inbox, stage, rejected = r / "inbox", r / "do-zatwierdzenia", r / "odrzucone"
    db = sqlite3.connect(r / ".data/kancelaria.db")
    assert len(cmd("lista")["sprawy"]) == 3 and "powiadomienia_email" in cmd("lista")
    cmd("czytaj", "../README.md", fail=True)

    # 1. Jednoznaczne dopasowanie: czytaj -> zapisz prosto z inbox/
    for i, (name, typ, date, needle) in enumerate(
        [("skan.pdf", "decyzja", "2024-03-15", "Krystyna"), ("pismo.pdf", "wezwanie", "2026-03-12", "Kowalski")], 1
    ):
        data = (inbox / name).read_bytes()
        a = cmd("czytaj", name)
        print(name, a["metoda"], flush=True)
        assert needle in a["tekst"] and a["plik"] == name
        assert cmd("czytaj", name)["md"] == a["md"]  # drugi odczyt z cache, bez ekstrakcji
        cmd("zapisz", name, str(i), date, "Decyzja-ZUS", fail=True, code=1)
        cmd("zapisz", name, str(i), "15.03.2024", typ, fail=True, code=1)
        cmd("zapisz", name, "x", date, typ, fail=True, code=2)
        b = cmd("zapisz", name, str(i), date, typ, "--proba")
        dest = r / b["cel"]
        assert (inbox / name).exists() and not dest.exists()
        c = cmd("zapisz", name, str(i), date, typ)
        md = r / c["md"]
        assert dest.read_bytes() == data and needle in md.read_text(encoding="utf8")
        assert not (inbox / name).exists() and not Path(a["md"]).exists()
        cmd("zapisz", name, str(i), date, typ, fail=True)  # pliku już nie ma

    # 2. Wątpliwość: odloz z propozycją -> poprawka człowieka -> zapisz z do-zatwierdzenia/
    a = cmd("czytaj", "umowa.docx")
    o = cmd("odloz", "umowa.docx", "3", "2026-03-18", "umowa")
    staged, staged_md = Path(o["oryginal"]), Path(o["md"])
    assert staged.parent.name == "do-zatwierdzenia" and staged.name == "2026-03-18-Alfa-umowa-umowa-00003.docx"
    assert not (inbox / "umowa.docx").exists() and staged_md.exists()
    assert cmd("lista")["do_zatwierdzenia"] == [o["plik"]] == ["do-zatwierdzenia/" + staged.name]
    assert "Alfa" in cmd("czytaj", o["plik"])["tekst"]
    staged_md.write_text(staged_md.read_text(encoding="utf8") + "\nPOPRAWKA\n", encoding="utf8")
    cmd("zapisz", staged.name, "3", "2026-03-18", "umowa", fail=True)  # sama nazwa = inbox/
    c = cmd("zapisz", o["plik"], "3", "2026-03-18", "umowa")
    assert "POPRAWKA" in (r / c["md"]).read_text(encoding="utf8")
    assert not staged.exists() and not staged_md.exists()

    # 3. Powtarzające się nazwy ze skanera i odrzucenie
    doc = Document()
    for k in range(400):
        doc.add_paragraph(f"Akapit {k:03d} " + "tekst " * 10)
    for n in (1, 2):
        doc.save(inbox / "01-skan.docx")
        first = cmd("czytaj", "01-skan.docx")
        assert len(first["tekst"]) == 4000 and first["pozostalo"] > 0
        assert first["znaki_razem"] == first["pozostalo"] + 4000
        cmd("odloz", "01-skan.docx")
    assert cmd("lista")["do_zatwierdzenia"] == ["do-zatwierdzenia/01-skan-2.docx", "do-zatwierdzenia/01-skan.docx"]
    rej = cmd("odrzuc", "01-skan-2.docx")
    assert Path(rej["oryginal"]).parent.name == "odrzucone" and Path(rej["md"]).exists()
    cmd("odrzuc", "01-skan.docx")
    assert sorted(p.name for p in rejected.iterdir()) == ["01-skan-2.docx", "01-skan-2.md", "01-skan.docx", "01-skan.md"]
    assert not list(stage.iterdir()) and not list(inbox.iterdir())

    # 4. Pismo w sprawie spoza rejestru: odloz -> użytkownik wskazuje klienta -> nowa-sprawa -> zapisz
    d = Document()
    d.add_paragraph("Wniosek o stwierdzenie nabycia spadku, sygn. II Ns 5/26")
    d.save(inbox / "wniosek.docx")
    cmd("czytaj", "wniosek.docx")
    o = cmd("odloz", "wniosek.docx")
    dane = {
        "rodzaj": "spadek",
        "sygnatura": "II Ns 5/26",
        "strony": [
            {"typ": "osoba fizyczna", "imie": "Łukasz", "nazwisko": "Żak", "pesel": "90010112345", "rola": "uczestnik", "klient": True, "oznaczenie": True},
            {"typ": "osoba fizyczna", "imie": "Jan", "nazwisko": "Kowalski", "rola": "uczestnik"},
            {"typ": "organizacja", "nazwa": "Gamma sp. z o.o.", "rola": "uczestnik"},
        ],
    }
    bez_klienta = dict(dane, strony=[dict(s, klient=False) for s in dane["strony"]])
    cmd("nowa-sprawa", json.dumps(bez_klienta), fail=True, code=1)
    bez_oznaczenia = dict(dane, strony=[dict(s, oznaczenie=False) for s in dane["strony"]])
    cmd("nowa-sprawa", json.dumps(bez_oznaczenia), fail=True, code=1)
    dwa_oznaczenia = dict(dane, strony=[dane["strony"][0], dict(dane["strony"][1], oznaczenie=True), dane["strony"][2]])
    cmd("nowa-sprawa", json.dumps(dwa_oznaczenia), fail=True, code=1)
    cmd("nowa-sprawa", "{nie json", fail=True, code=1)
    p = cmd("nowa-sprawa", json.dumps(dane), "--proba")
    assert p["folder"] == "00004-Zak-spadek" and not (r / "sprawy" / p["folder"]).exists()
    ns = cmd("nowa-sprawa", json.dumps(dane))
    assert ns["sprawa_id"] == 4 and ns["skrot"] == "Zak" and (r / "sprawy" / ns["folder"] / "zasoby").is_dir()
    cmd("nowa-sprawa", json.dumps(dane), fail=True, code=1)  # ta sama sygnatura
    klienci = db.execute("select czy_klient from strony where sprawa_id=4 order by id").fetchall()
    assert [k[0] for k in klienci] == [1, 0, 0]
    c = cmd("zapisz", o["plik"], "4", "2026-04-01", "pismo-procesowe")
    assert c["oryginal"] == "sprawy/00004-Zak-spadek/2026-04-01-Zak-spadek-pismo-procesowe-00004.docx"

    # 5. In-house: klient zawsze ORLEN, oznaczenie i dopisek niezależne od klienta
    orlen = {"nazwa": "ORLEN S.A.", "nip": "7740001454", "rola": "powód", "klient": True, "oznaczenie": True}
    pzu = {"nazwa": "PZU S.A.", "rola": "pozwany"}
    ns = cmd("nowa-sprawa", json.dumps({"rodzaj": "zaplata", "dopisek": "PZU", "strony": [orlen, pzu]}))
    assert ns["skrot"] == "ORLEN-PZU" and ns["folder"] == "00005-ORLEN-PZU-zaplata"
    ns = cmd("nowa-sprawa", json.dumps({"rodzaj": "zaplata", "strony": [dict(orlen, oznaczenie=False), dict(pzu, oznaczenie=True)]}))
    assert ns["folder"] == "00006-PZU-zaplata"
    assert db.execute("select czy_klient from strony s join podmioty p on p.id=s.podmiot_id where s.sprawa_id=6 and p.nazwa='ORLEN S.A.'").fetchone()[0] == 1
    assert db.execute("select count(*) from podmioty where nip='7740001454'").fetchone()[0] == 1  # bez duplikatu
    assert db.execute("select skrot from sprawy where id=5").fetchone()[0] == "ORLEN-PZU"
    assert db.execute("select nazwa from podmioty where nip='7740001454'").fetchone()[0] == "ORLEN S.A."  # pełna nazwa w bazie
    for nazwa, skrot in [("Beta sp. z o.o. sp.k.", "Beta"), ("Gamma Spółka Akcyjna", "Gamma"), ("Delta S.K.A.", "Delta"), ("S.A.", "S-A")]:
        p = cmd("nowa-sprawa", json.dumps({"rodzaj": "x", "strony": [{"nazwa": nazwa, "rola": "r", "klient": True, "oznaczenie": True}]}), "--proba")
        assert p["skrot"] == skrot, (nazwa, p["skrot"])

    # Stara baza bez kolumny skrot: uzupełnienie z nazw folderów
    stara = sqlite3.connect(r / ".data/kancelaria.db")
    stara.executescript(
        "PRAGMA foreign_keys=OFF;"
        "CREATE TABLE s2(id INTEGER PRIMARY KEY, rodzaj TEXT NOT NULL, sygnatura TEXT, sad TEXT, status TEXT DEFAULT 'otwarta',"
        " data_otwarcia DATE, data_zamkniecia DATE, folder TEXT NOT NULL UNIQUE);"
        "INSERT INTO s2 SELECT id,rodzaj,sygnatura,sad,status,data_otwarcia,data_zamkniecia,folder FROM sprawy;"
        "DROP TABLE sprawy; ALTER TABLE s2 RENAME TO sprawy;"
    )
    stara.close()
    skroty = {s["folder"]: s["skrot"] for s in cmd("lista")["sprawy"]}
    assert skroty["00001-Kura-emerytura"] == "Kura" and skroty["00005-ORLEN-PZU-zaplata"] == "ORLEN-PZU"

    (inbox / "test.txt").write_text("Test")
    cmd("czytaj", "test.txt", fail=True)
    cmd("czytaj", "x.pdf", "--znaki", "999999", fail=True, code=1)
    cmd("nieznana", fail=True, code=2)
    cmd("odloz", "test.txt", "1", "2026-01-01", fail=True, code=2)

    assert db.execute("select count(*) from dokumenty").fetchone()[0] == 4
    assert not db.execute("pragma foreign_key_check").fetchall()
    print("OK")
