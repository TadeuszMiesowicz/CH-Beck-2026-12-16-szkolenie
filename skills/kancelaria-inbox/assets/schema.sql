PRAGMA foreign_keys=ON;
 BEGIN;
 CREATE TABLE sprawy(id INTEGER PRIMARY KEY, rodzaj TEXT NOT NULL, sygnatura TEXT, sad TEXT, status TEXT DEFAULT 'otwarta', data_otwarcia DATE, data_zamkniecia DATE, skrot TEXT, folder TEXT NOT NULL UNIQUE);
 CREATE TABLE podmioty(id INTEGER PRIMARY KEY, typ TEXT, imie TEXT, nazwisko TEXT, nazwa TEXT, pesel TEXT, nip TEXT, krs TEXT, adres TEXT, email TEXT, telefon TEXT);
 CREATE TABLE strony(id INTEGER PRIMARY KEY, sprawa_id INTEGER NOT NULL REFERENCES sprawy, podmiot_id INTEGER NOT NULL REFERENCES podmioty, rola TEXT, czy_klient BOOLEAN NOT NULL CHECK(czy_klient IN (0,1)), UNIQUE(sprawa_id,podmiot_id,rola));
 CREATE TABLE dokumenty(id INTEGER PRIMARY KEY, sprawa_id INTEGER NOT NULL REFERENCES sprawy, data_dokumentu DATE NOT NULL, data_importu DATETIME DEFAULT CURRENT_TIMESTAMP, typ TEXT NOT NULL, nazwa_oryginalna TEXT NOT NULL, sciezka_pliku TEXT UNIQUE NOT NULL, sciezka_md TEXT UNIQUE NOT NULL);
 COMMIT;
