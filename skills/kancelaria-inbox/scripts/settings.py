import os
import sys
import json
import shutil
from pathlib import Path

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")
BASE = Path(__file__).resolve().parents[1]


CONFIG = BASE / "config.json"


def config_value(key):
    return json.loads(CONFIG.read_text(encoding="utf8")).get(key) if CONFIG.is_file() else None


def data_root(katalog=None):
    """Katalog danych: --katalog, potem KANCELARIA_DIR, potem `katalog` w config.json.
    Ścieżka nie jest wpisana w kod: skrypt nie może zgadywać, gdzie leżą akta."""
    raw = katalog or os.environ.get("KANCELARIA_DIR")
    if not raw and CONFIG.is_file():
        raw = json.loads(CONFIG.read_text(encoding="utf8")).get("katalog")
    if not raw:
        raise SystemExit(
            f"Brak katalogu danych. Wpisz ścieżkę w polu \"katalog\" pliku {CONFIG}"
            " albo ustaw KANCELARIA_DIR."
        )
    root = Path(raw).expanduser()
    if (
        not root.is_absolute()
        or root.resolve() == Path.home()
        or root.resolve() == BASE
        or BASE in root.resolve().parents
    ):
        raise SystemExit(
            f"Nieprawidłowy katalog danych {raw!r}: wymagana ścieżka bezwzględna,"
            " inna niż katalog domowy i poza katalogiem skilla."
        )
    return root.resolve()


def marker():
    opt = os.environ.get("KANCELARIA_MARKER")
    if opt:
        return str(Path(opt).expanduser())
    exe = "marker_single.exe" if os.name == "nt" else "marker_single"
    local = Path(sys.executable).parent / exe
    if local.is_file():
        return local
    base = (
        Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
        / "environments/pdf-marker"
    )
    if (base / "active.json").is_file():
        gen = json.loads((base / "active.json").read_text(encoding="utf8"))[
            "generation"
        ]
        managed = base / gen / "venv" / ("Scripts" if os.name == "nt" else "bin") / exe
        if managed.is_file():
            return managed
    return shutil.which(exe) or exe
