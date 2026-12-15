# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "python-docx>=1.2,<2",
#   "PyYAML>=6,<7",
#   "pypdf>=6,<8",
#   "pypdfium2>=4,<6",
#   "pillow>=10,<13",
# ]
# ///
"""Import dokumentów z inbox/ do akt spraw. Operacje: lista, czytaj, zapisz, odloz, odrzuc."""

import argparse
import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
import yaml
from settings import config_value, data_root, marker

MARKER = marker()
# Domyślna porcja tekstu z `czytaj`: zwykle obejmuje nagłówek pisma (sygnatura,
# strony, data, przedmiot), a zostaje daleko poniżej limitu 10–30 tys. znaków,
# po którym środowiska agentów obcinają wyjście poleceń.
DEFAULT_ZNAKI = 4000
MAX_ZNAKI = 20000
SUFFIXES = (".pdf", ".docx")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def valid(p, folder):
    return (
        p.parent == folder
        and not p.name.startswith((".", "~", "-"))
        and not p.stem.lower().startswith("readme")
        and p.suffix.lower() in SUFFIXES
        and not p.is_symlink()
        and p.is_file()
    )


def address(p):
    """Jak wskazywać plik w poleceniach: sama nazwa dla inbox/, z prefiksem dla do-zatwierdzenia/."""
    return p.name if p.parent == IN else f"{p.parent.name}/{p.name}"


def files(folder):
    return sorted(address(p) for p in folder.iterdir() if valid(p, folder))


def find(arg, allowed):
    """Sama nazwa oznacza pierwszy dozwolony folder; `do-zatwierdzenia/NAZWA` wskazuje go jawnie."""
    prefix, _, name = arg.rpartition("/")
    folder = allowed[0] if not prefix else {IN.name: IN, STAGE.name: STAGE}.get(prefix)
    dozwolone = ", ".join(f"{f.name}/" for f in allowed)
    check(folder in allowed, f"Plik {arg!r}: dozwolone foldery to {dozwolone}")
    p = folder / name
    check(valid(p, folder) and p.name == name, f"Brak pliku {name!r} w {folder.name}/")
    return p


def version(p):
    st = p.stat()
    return f"{st.st_ino}:{st.st_size}:{st.st_mtime_ns}"


def extract(p):
    if p.suffix.lower() == ".docx":
        from docx import Document
        from docx.table import Table

        return "python-docx", "\n\n".join(
            "\n".join(" | ".join(c.text for c in row.cells) for row in el.rows)
            if isinstance(el, Table)
            else el.text
            for el in Document(p).iter_inner_content()
        )
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run(
                [MARKER, p, "--output_dir", tmp, "--disable_image_extraction"],
                env=dict(os.environ, TORCH_DEVICE="cpu", OMP_NUM_THREADS="3"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=420,
                check=True,
            )
            text = next(Path(tmp).rglob("*.md")).read_text(encoding="utf8")
            if text.strip():
                return "Marker", text
        except (OSError, StopIteration, subprocess.SubprocessError):
            pass
    from pypdf import PdfReader
    import pypdfium2 as pdfium

    pages = []
    pdf = pdfium.PdfDocument(p)
    methods = set()
    for i, page in enumerate(PdfReader(p).pages):
        text = page.extract_text().strip()
        if len(text) < 40:
            image = pdf[i].render(scale=3).to_pil()
            try:
                ocr = (
                    subprocess.run(
                        ["tesseract", "stdin", "stdout", "-l", "pol+eng"],
                        input=png(image),
                        capture_output=True,
                        check=True,
                        timeout=120,
                    )
                    .stdout.decode()
                    .strip()
                )
            except (OSError, subprocess.SubprocessError):
                raise ValueError(
                    f"Strona {i + 1} wymaga OCR, a Marker i Tesseract są niedostępne"
                    " lub zawiodły. Zainstaluj Tesseract (pol+eng) albo Marker."
                )
            text = ocr or text
            methods.add("Tesseract")
        else:
            methods.add("pypdf")
        check(text, f"Strona {i + 1} bez tekstu. Sprawdź ręcznie.")
        pages.append(text)
    return "+".join(sorted(methods)), "\n\n".join(pages)


def png(image):
    import io

    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def target(case, date, typ, ext, assets):
    try:
        date = datetime.date.fromisoformat(date).isoformat()
    except ValueError:
        raise ValueError(f"Nieprawidłowa data {date!r}, wymagany format RRRR-MM-DD")
    check(
        re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", typ),
        "Typ: małe litery ASCII, cyfry i myślniki",
    )
    folder = case["folder"]
    num, base = folder.split("-", 1)
    check(
        num == f"{case['id']:05d}" and re.fullmatch("[A-Za-z0-9-]+", base),
        "Nieprawidłowy folder",
    )
    d = ROOT / "sprawy" / folder
    if assets:
        d = d / "zasoby"
    check(d.resolve() == d and d.is_dir(), "Sprawdź katalog docelowy")
    return d / f"{date}-{base}-{typ}-{num}{ext}"


def text_path(p):
    """Tekst pliku: obok niego w do-zatwierdzenia/, a dla inbox/ w ukrytym cache bieżącego przebiegu."""
    return p.with_suffix(".md") if p.parent == STAGE else CACHE / (p.name + ".md")


def read_md(path):
    raw = path.read_text(encoding="utf8")
    if raw.startswith("---\n"):
        _, meta, body = raw.split("---\n", 2)
        return yaml.safe_load(meta) or {}, body.lstrip("\n")
    return {}, raw


def dump_md(meta, body):
    return "---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n\n" + body.strip() + "\n"


def unique(folder, name):
    """Wolna nazwa w folderze: przy kolizji pliku lub jego .md dodaje -2, -3…"""
    p, k = folder / name, 2
    while os.path.lexists(p) or os.path.lexists(p.with_suffix(".md")):
        p = folder / f"{Path(name).stem}-{k}{Path(name).suffix}"
        k += 1
    return p


def move_pair(p, md, dest):
    os.rename(p, dest)
    try:
        os.rename(md, dest.with_suffix(".md"))
    except Exception:
        os.rename(dest, p)
        raise
    return dict(oryginal=str(dest), md=str(dest.with_suffix(".md")))


def czytaj(name, znaki):
    check(1 <= znaki <= MAX_ZNAKI, f"--znaki: od 1 do {MAX_ZNAKI}")
    p = find(name, (IN, STAGE))
    t = text_path(p)
    meta, text = read_md(t) if t.exists() else ({}, None)
    if p.parent == IN and meta.get("zrodlo") != version(p):
        v = version(p)
        method, text = extract(p)
        check(text.strip() and v == version(p), "Pusty wynik lub plik zmienił się w trakcie odczytu")
        meta = dict(metoda=method, zrodlo=v)
        t.write_text(dump_md(meta, text), encoding="utf8")
        meta, text = read_md(t)
    check(text is not None, f"Brak tekstu {t}")
    return dict(
        plik=address(p),
        metoda=meta.get("metoda"),
        md=str(t),
        znaki_razem=len(text),
        pozostalo=max(0, len(text) - znaki),
        tekst=text[:znaki],
    )


def zapisz(db, name, case_id, date, typ, assets, proba):
    p = find(name, (IN, STAGE))
    src_md = text_path(p)
    check(src_md.is_file(), f"Brak tekstu dla {name}. Najpierw wykonaj czytaj.")
    case = db.execute("SELECT * FROM sprawy WHERE id=?", (case_id,)).fetchone()
    check(case, f"Nieznana sprawa {case_id}")
    dest = target(case, date, typ, p.suffix.lower(), assets)
    md = dest.with_suffix(".md")
    rel, mrel = str(dest.relative_to(ROOT)), str(md.relative_to(ROOT))
    check(not any(os.path.lexists(t) for t in (dest, md)), f"Kolizja nazw: {rel} już istnieje. Nic nie nadpisano.")
    if proba:
        return dict(plik=address(p), cel=rel, md=mrel, proba=True)
    meta, body = read_md(src_md)
    check(body.strip(), "Pusty tekst Markdown")
    payload = dump_md(
        dict(
            sprawa_id=case_id,
            data_dokumentu=dest.name[:10],
            typ=typ,
            oryginal=dest.name,
            metoda=meta.get("metoda"),
            zweryfikowano_tekst=False,
        ),
        body,
    )
    db.execute("BEGIN IMMEDIATE")
    linked = written = False
    try:
        os.link(p, dest)
        linked = True
        with md.open("x", encoding="utf8") as f:
            written = True
            f.write(payload)
        check(dest.samefile(p) and md.read_text(encoding="utf8") == payload, "Błąd weryfikacji zapisu")
        doc = db.execute(
            "INSERT INTO dokumenty(sprawa_id,data_dokumentu,typ,nazwa_oryginalna,sciezka_pliku,sciezka_md) VALUES(?,?,?,?,?,?)",
            (case_id, dest.name[:10], typ, p.name, rel, mrel),
        ).lastrowid
        db.commit()
    except Exception:
        if linked:
            dest.unlink(missing_ok=True)
        if written:
            md.unlink(missing_ok=True)
        raise
    p.unlink()
    src_md.unlink(missing_ok=True)
    return dict(dokument_id=doc, sprawa_id=case_id, oryginal=rel, md=mrel)


def odloz(db, name, propozycja):
    p = find(name, (IN,))
    t = text_path(p)
    check(t.is_file(), f"Brak tekstu dla {name}. Najpierw wykonaj czytaj.")
    nazwa = p.name
    if propozycja:
        case_id, date, typ, *extra = propozycja
        check(extra in ([], ["zasoby"]), "Propozycja: ID_SPRAWY DATA TYP [zasoby]")
        case = db.execute("SELECT * FROM sprawy WHERE id=?", (int(case_id),)).fetchone()
        check(case, f"Nieznana sprawa {case_id}")
        nazwa = target(case, date, typ, p.suffix.lower(), bool(extra)).name
    out = move_pair(p, t, unique(STAGE, nazwa))
    return dict(out, plik=f"{STAGE.name}/{Path(out['oryginal']).name}")


def odrzuc(name):
    p = find(name, (STAGE,))
    return move_pair(p, text_path(p), unique(REJECTED, p.name))


def slug(text):
    """ASCII z myślnikami: 'Alfa sp. z o.o.' -> 'Alfa-sp-z-o-o', 'Łukasz Żak' -> 'Lukasz-Zak'."""
    text = text.replace("ł", "l").replace("Ł", "L")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")


def nazwa_podmiotu(s):
    return s.get("nazwa") or " ".join(x for x in (s.get("imie"), s.get("nazwisko")) if x)


# Formy prawne obcinane z końca nazwy organizacji w skrócie sprawy (w bazie zostaje pełna nazwa).
FORMY_PRAWNE = re.compile(
    r"[\s,]+(?:"
    r"sp\.?\s*z\s*o\.?\s*o\.?|spółka z ograniczoną odpowiedzialnością"
    r"|p\.?\s*s\.?\s*a\.?|prosta spółka akcyjna"
    r"|s\.?\s*k\.?\s*a\.?|spółka komandytowo-akcyjna"
    r"|s\.?\s*a\.?|spółka akcyjna"
    r"|sp\.?\s*k\.?|spółka komandytowa"
    r"|sp\.?\s*j\.?|spółka jawna"
    r"|sp\.?\s*p\.?|spółka partnerska"
    r"|s\.?\s*c\.?|spółka cywilna"
    r")\s*$",
    re.IGNORECASE,
)


def bez_formy_prawnej(nazwa):
    """'ORLEN S.A.' -> 'ORLEN', 'Beta sp. z o.o. sp.k.' -> 'Beta'."""
    while True:
        krotsza = FORMY_PRAWNE.sub("", nazwa).strip()
        if not krotsza or krotsza == nazwa:
            return nazwa
        nazwa = krotsza


def nazwa_do_folderu(s):
    """Jedno nazwisko osoby albo nazwa organizacji bez formy prawnej, nigdy imię i nazwisko."""
    if s.get("nazwa"):
        return bez_formy_prawnej(s["nazwa"].strip())
    return s.get("nazwisko") or ""


def nowa_sprawa(db, dane, proba):
    try:
        d = json.loads(dane)
    except json.JSONDecodeError as e:
        raise ValueError(f"Dane sprawy to niepoprawny JSON: {e}")
    check(isinstance(d, dict), "Dane sprawy: oczekiwany obiekt JSON")
    rodzaj = d.get("rodzaj", "")
    check(re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", rodzaj), "rodzaj: małe litery ASCII, cyfry i myślniki, np. zaplata")
    strony = d.get("strony")
    check(isinstance(strony, list) and strony, "strony: niepusta lista uczestników")
    for s in strony:
        check(isinstance(s, dict) and nazwa_podmiotu(s), f"Uczestnik bez nazwy ani imienia i nazwiska: {s}")
        check(s.get("rola"), f"Uczestnik bez roli: {nazwa_podmiotu(s)}")
    klienci = [s for s in strony if s.get("klient") is True]
    check(klienci, "Wskaż klienta: co najmniej jeden uczestnik z \"klient\": true. Klienta wskazuje użytkownik.")
    # Oznaczenie sprawy nie musi być klientem (np. in-house: klient zawsze ten sam).
    oznaczone = [s for s in strony if s.get("oznaczenie") is True]
    check(len(oznaczone) == 1, "Wskaż dokładnie jednego uczestnika z \"oznaczenie\": true: jego nazwisko lub nazwa oznaczy sprawę.")
    base = slug(nazwa_do_folderu(oznaczone[0]))
    check(base, f"Uczestnik oznaczający sprawę ({nazwa_podmiotu(oznaczone[0])}) nie ma nazwiska ani nazwy organizacji")
    dopisek = d.get("dopisek")
    if dopisek:
        check(slug(dopisek), "dopisek: wymagane litery lub cyfry")
    skrot = base + (f"-{slug(dopisek)}" if dopisek else "")
    sygnatura = d.get("sygnatura")
    if sygnatura:
        dup = db.execute("SELECT id, folder FROM sprawy WHERE sygnatura=?", (sygnatura,)).fetchone()
        check(not dup, f"Sprawa o sygnaturze {sygnatura} już istnieje: {dup and dup['folder']}")
    nowe_id = (db.execute("SELECT max(id) FROM sprawy").fetchone()[0] or 0) + 1
    folder = f"{nowe_id:05d}-{skrot}-{rodzaj}"
    d_path = ROOT / "sprawy" / folder
    check(not os.path.lexists(d_path), f"Folder {folder} już istnieje")
    if proba:
        return dict(sprawa_id=nowe_id, skrot=skrot, folder=folder, klienci=[nazwa_podmiotu(k) for k in klienci], proba=True)
    db.execute("BEGIN IMMEDIATE")
    created = False
    try:
        sid = db.execute(
            "INSERT INTO sprawy(id,rodzaj,sygnatura,sad,data_otwarcia,skrot,folder) VALUES(?,?,?,?,date('now'),?,?)",
            (nowe_id, rodzaj, sygnatura, d.get("sad"), skrot, folder),
        ).lastrowid
        for s in strony:
            pid = None
            for key in ("pesel", "nip", "krs"):
                if s.get(key) and not pid:
                    row = db.execute(f"SELECT id FROM podmioty WHERE {key}=?", (s[key],)).fetchone()
                    pid = row and row["id"]
            if not pid:
                pid = db.execute(
                    "INSERT INTO podmioty(typ,imie,nazwisko,nazwa,pesel,nip,krs,adres) VALUES(?,?,?,?,?,?,?,?)",
                    tuple(s.get(k) for k in ("typ", "imie", "nazwisko", "nazwa", "pesel", "nip", "krs", "adres")),
                ).lastrowid
            db.execute(
                "INSERT INTO strony(sprawa_id,podmiot_id,rola,czy_klient) VALUES(?,?,?,?)",
                (sid, pid, s["rola"], 1 if s.get("klient") is True else 0),
            )
        (d_path / "zasoby").mkdir(parents=True)
        created = True
        db.commit()
    except Exception:
        if created:
            (d_path / "zasoby").rmdir()
            d_path.rmdir()
        raise
    return dict(sprawa_id=sid, skrot=skrot, folder=folder, strony=len(strony))


def dodaj_skrot(db):
    """Starsze bazy nie mają kolumny sprawy.skrot: dodaje ją i uzupełnia z nazwy folderu
    (<ID>-<skrót>-<rodzaj>). Pozostałe dane bez zmian; przy kolejnych wywołaniach nic nie robi."""
    if "skrot" in [c["name"] for c in db.execute("PRAGMA table_info(sprawy)")]:
        return
    db.execute("ALTER TABLE sprawy ADD COLUMN skrot TEXT")
    db.execute(
        "UPDATE sprawy SET skrot = substr(folder, 7, length(folder) - 6 - length(rodzaj) - 1)"
        " WHERE folder LIKE '_____-%-' || rodzaj"
    )
    db.commit()


def lista(db):
    q = db.execute
    return {
        "katalog": str(ROOT),
        "powiadomienia_email": config_value("powiadomienia_email") or None,
        "inbox": files(IN),
        "do_zatwierdzenia": files(STAGE),
        "sprawy": [dict(x) for x in q("SELECT * FROM sprawy")],
        "strony": [
            dict(x)
            for x in q(
                "SELECT s.sprawa_id,s.czy_klient,s.rola,p.* FROM strony s JOIN podmioty p ON s.podmiot_id=p.id"
            )
        ],
    }


def parse(argv):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--katalog",
        default=argparse.SUPPRESS,
        help="katalog danych (domyślnie KANCELARIA_DIR, potem config.json)",
    )
    ap = argparse.ArgumentParser(
        prog="importuj.py",
        parents=[common],
        description="Import dokumentów PDF/DOCX z inbox/ do akt spraw. "
        "Wynik: JSON na stdout, błędy na stderr.",
        epilog="Kody wyjścia: 0 sukces, 1 błąd operacji (opis na stderr), "
        "2 błędne argumenty. Przykład: uv run scripts/importuj.py "
        "zapisz 01-skan.pdf 2 2026-03-12 wezwanie",
    )
    sub = ap.add_subparsers(dest="akcja", required=True, metavar="AKCJA")
    sub.add_parser("lista", parents=[common], help="inbox/, do-zatwierdzenia/, sprawy, strony i adres powiadomień; nic nie zmienia")
    c = sub.add_parser("czytaj", parents=[common], help="tekst pliku z inbox/ lub do-zatwierdzenia/ (ekstrakcja przy pierwszym odczycie)")
    c.add_argument("plik", help="nazwa pliku w inbox/ albo do-zatwierdzenia/NAZWA")
    c.add_argument("--znaki", type=int, default=DEFAULT_ZNAKI, help=f"ile znaków zwrócić (domyślnie {DEFAULT_ZNAKI}, maks. {MAX_ZNAKI})")
    z = sub.add_parser("zapisz", parents=[common], help="plik i tekst do akt sprawy + wpis w rejestrze")
    z.add_argument("plik", help="nazwa pliku w inbox/ albo do-zatwierdzenia/NAZWA")
    z.add_argument("id_sprawy", type=int)
    z.add_argument("data", help="data sporządzenia RRRR-MM-DD")
    z.add_argument("typ", help="typ dokumentu, np. wyrok")
    z.add_argument("zasoby", nargs="?", choices=["zasoby"], help="zapis do zasoby/ zamiast akt głównych")
    z.add_argument("--proba", action="store_true", help="tylko pokaż docelowe ścieżki, nic nie przenoś")
    o = sub.add_parser("odloz", parents=[common], help="plik i tekst z inbox/ do do-zatwierdzenia/, opcjonalnie pod proponowaną nazwą")
    o.add_argument("plik", help="nazwa pliku w inbox/")
    o.add_argument("propozycja", nargs="*", metavar="ID_SPRAWY DATA TYP [zasoby]", help="proponowane przypisanie; bez niego plik zachowuje nazwę")
    n = sub.add_parser("nowa-sprawa", parents=[common], help="zakłada sprawę, uczestników i folder <ID>-<skrót>-<rodzaj>")
    n.add_argument("dane", help='JSON: {"rodzaj": "zaplata", "sygnatura": "I C 1/26", "sad": "...", "dopisek": "PZU", "strony": [{"nazwa": "ORLEN S.A.", "rola": "powód", "klient": true, "oznaczenie": true}, {"nazwa": "PZU S.A.", "rola": "pozwany"}]}')
    n.add_argument("--proba", action="store_true", help="tylko pokaż ID i nazwę folderu, nic nie zakładaj")
    r = sub.add_parser("odrzuc", parents=[common], help="plik i tekst z do-zatwierdzenia/ do odrzucone/")
    r.add_argument("plik", help="nazwa pliku w do-zatwierdzenia/")
    a = ap.parse_args(argv)
    if not hasattr(a, "katalog"):
        a.katalog = None
    if a.akcja == "odloz" and len(a.propozycja) not in (0, 3, 4):
        ap.error("odloz: propozycja to ID_SPRAWY DATA TYP [zasoby]")
    if a.akcja == "odloz" and a.propozycja and not a.propozycja[0].isdigit():
        ap.error("odloz: ID_SPRAWY musi być liczbą")
    return a


def run(db, a):
    if a.akcja == "lista":
        return lista(db)
    if a.akcja == "czytaj":
        return czytaj(a.plik, a.znaki)
    if a.akcja == "zapisz":
        return zapisz(db, a.plik, a.id_sprawy, a.data, a.typ, bool(a.zasoby), a.proba)
    if a.akcja == "odloz":
        return odloz(db, a.plik, a.propozycja)
    if a.akcja == "nowa-sprawa":
        return nowa_sprawa(db, a.dane, a.proba)
    return odrzuc(a.plik)


if __name__ == "__main__":
    a = parse(sys.argv[1:])
    try:
        ROOT = data_root(a.katalog)
        IN = ROOT / "inbox"
        STAGE = ROOT / "do-zatwierdzenia"
        REJECTED = ROOT / "odrzucone"
        CACHE = ROOT / ".data/cache"
        DB = ROOT / ".data/kancelaria.db"
        check(
            DB.is_file(),
            f"Brak bazy {DB}. Sprawdź katalog danych albo przygotuj go: "
            "uv run scripts/init.py",
        )
        for d in (STAGE, REJECTED, CACHE):
            d.mkdir(exist_ok=True)
        check(
            all(x.resolve() == x for x in [IN, STAGE, REJECTED, CACHE, DB]),
            "Niedozwolony link",
        )
        with sqlite3.connect(DB.as_uri() + "?mode=rw", uri=True) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            dodaj_skrot(db)
            result = run(db, a)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (Exception, SystemExit) as e:
        sys.exit(str(e))
