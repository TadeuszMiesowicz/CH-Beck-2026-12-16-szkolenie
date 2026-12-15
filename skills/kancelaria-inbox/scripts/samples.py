# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "python-docx>=1.2,<2",
#   "reportlab>=4,<6",
#   "pillow>=10,<13",
# ]
# ///
"""Dane demonstracyjne: trzy fikcyjne sprawy w rejestrze i trzy dokumenty w inbox/."""

import argparse
import sqlite3
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from settings import data_root, BASE

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--katalog", help="katalog danych (domyślnie zmienna KANCELARIA_DIR)")
ROOT = data_root(ap.parse_args().katalog)
folder = ROOT / "inbox"
if not (ROOT / ".data/kancelaria.db").exists():
    raise SystemExit("Najpierw uruchom init.py")
with sqlite3.connect(ROOT / ".data/kancelaria.db") as db:
    if db.execute("SELECT count(*) FROM sprawy").fetchone()[0]:
        raise SystemExit("Rejestr zawiera już sprawy. Dane demo ładuj tylko do pustej bazy.")
    db.executescript((BASE / "assets/demo.sql").read_text(encoding="utf8"))
    for (f,) in db.execute("SELECT folder FROM sprawy"):
        (ROOT / "sprawy" / f / "zasoby").mkdir(parents=True, exist_ok=True)
fonts = [
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
font = next((x for x in fonts if Path(x).exists()), None)
if not font:
    raise SystemExit("Potrzebna czcionka Arial lub DejaVu Sans")
pdfmetrics.registerFont(TTFont("Demo", font))
for name, lines in [
    (
        "skan.pdf",
        [
            "Decyzja ZUS",
            "15.03.2024",
            "Krystyna Kura",
            "Sygn. akt VIII U 101/24",
            "Przedmiot: emerytura.",
        ],
    ),
    (
        "pismo.pdf",
        [
            "Wezwanie do zapłaty",
            "12.03.2026",
            "Jan Kowalski",
            "Sygn. akt I C 123/26",
            "Kwota: 8 500,00 zł.",
        ],
    ),
    (
        "umowa.docx",
        [
            "Umowa handlowa",
            "18.03.2026",
            "Alfa sp. z o.o.",
            "Sygn. akt X GC 22/26",
            "Przedmiot: dostawa materiałów.",
        ],
    ),
]:
    p = folder / name
    if p.exists():
        raise FileExistsError(p)
    lines.append("DEMO — dokument fikcyjny")
    if p.suffix == ".docx":
        d = Document()
        [d.add_paragraph(l) for l in lines]
        d.save(p)
        continue
    c = Canvas(str(p), pagesize=(595, 842))
    if name == "skan.pdf":
        im = Image.new("RGB", (1785, 2526), "white")
        draw = ImageDraw.Draw(im)
        for i, l in enumerate(lines):
            draw.text(
                (150, 210 + i * 120), l, font=ImageFont.truetype(font, 51), fill="black"
            )
        c.drawImage(ImageReader(im), 0, 0, 595, 842)
    else:
        c.setFont("Demo", 17)
        for i, l in enumerate(lines):
            c.drawString(50, 760 - i * 40, l)
    c.save()
