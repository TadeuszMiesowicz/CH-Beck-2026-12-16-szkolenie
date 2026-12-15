# Kancelaria Inbox: instalacja

## Wymagania

1. [uv](https://docs.astral.sh/uv/). Sam pobiera Pythona 3.12+ i zależności zadeklarowane w nagłówkach skryptów (sieć potrzebna przy pierwszym uruchomieniu). Nie twórz ręcznie venv i nie instaluj pakietów.
2. OCR dla skanów (opcjonalnie): Tesseract z językami `pol+eng` w PATH (sprawdź `tesseract --list-langs`) albo Marker (`marker-pdf==2.2.1` w osobnym środowisku). Skrypt szuka `marker_single` w PATH i w środowisku Hermesa `pdf-marker`. Inną lokalizację podaj w `KANCELARIA_MARKER`. Bez OCR obsłużysz DOCX i tekstowe PDF-y.
3. Katalog danych na lokalnym dysku z obsługą twardych dowiązań.

## Instalacja

1. Skopiuj folder `kancelaria-inbox` do `skills/` profilu Hermesa (lub katalogu skilli innego klienta).
2. Domyślna lokalizacja `~/Kancelaria-Szkolenie` w `config.json` powinna być nowym katalogiem poza repozytorium. Zmienna `KANCELARIA_DIR` ma pierwszeństwo, a `--katalog` działa tylko dla jednego polecenia. Przed startem sprawdź, czy nie wskazują prawdziwych akt. Zostaw `powiadomienia_email` puste. Skill sam nie wysyła wiadomości.
3. Z katalogu skilla przygotuj pusty rejestr:

```sh
uv run scripts/init.py
```

Rejestr powstaje pusty. W ćwiczeniu wypełnisz go poleceniem z następnej sekcji. `init.py` nie nadpisuje istniejącej bazy.

## Demo

Do pustego rejestru możesz załadować trzy fikcyjne sprawy i trzy dokumenty w `inbox/`:

```sh
uv run scripts/samples.py
uv run scripts/importuj.py lista
```

Potem w rozmowie: „Użyj kancelaria-inbox i pokaż listę plików”, a następnie „Zaimportuj skan.pdf”. Przy jednoznacznym dopasowaniu plik trafi do sprawy bez pytania.

## Test

```sh
uv run tests/test_demo.py
```

Test tworzy własne dane tymczasowe i nie dotyka katalogu danych. Kod testowano na macOS, nie na Windows.
