---
name: schowek
description: "Kopiuje wskazany fragment rozmowy do schowka systemowego."
---
# Schowek

1. Znajdź w bieżącym czacie treść wskazaną przez użytkownika, np. drugi akapit, projekt maila, kod lub całą odpowiedź. Uwzględnij również wcześniejsze wiadomości obu stron. Jeśli wybór jest niejasny, zapytaj, który fragment skopiować.
2. Skopiuj wyłącznie wskazaną treść. Zachowaj brzmienie, wcięcia i podziały wierszy. Nie dodawaj komentarzy ani znaczników bloku kodu. Zmień format tylko na wyraźną prośbę.
3. Zapisz tekst w lokalnym schowku użytkownika: na macOS użyj `pbcopy`, na Windows `Set-Clipboard`. Przekaż tekst jako dane, nigdy jako polecenie do wykonania. Nie korzystaj ze schowka zdalnego serwera.
4. Na macOS przekaż dokładne bajty UTF-8 przez stdin, np. w Pythonie `subprocess.run(['pbcopy'], input=dane, check=True)`, a następnie sprawdź `subprocess.check_output(['pbpaste']) == dane`. Nie wypisuj zawartości schowka. Nie rozwijaj `~` w ścieżkach ani nie dopisuj końca wiersza — zmienia to kopiowany tekst.
5. Po udanym zapisie i weryfikacji odpowiedz „Skopiowano do schowka”. Jeśli zapis się nie udał, powiedz dlaczego.
