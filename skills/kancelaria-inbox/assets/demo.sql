-- Fikcyjne sprawy demonstracyjne. Ładuje je scripts/samples.py.
BEGIN;
INSERT INTO sprawy(id,rodzaj,sygnatura,skrot,folder) VALUES (1,'emerytura','VIII U 101/24','Kura','00001-Kura-emerytura'),(2,'zaplata','I C 123/26','Kowalski','00002-Kowalski-zaplata'),(3,'umowa','X GC 22/26','Alfa','00003-Alfa-umowa');
INSERT INTO podmioty(id,typ,imie,nazwisko,nazwa) VALUES (1,'osoba fizyczna','Krystyna','Kura',NULL),(2,'osoba fizyczna','Jan','Kowalski',NULL),(3,'organizacja',NULL,NULL,'Alfa sp. z o.o.'),(4,'organizacja',NULL,NULL,'ZUS'),(5,'organizacja',NULL,NULL,'Beta DEMO sp. z o.o.');
INSERT INTO strony(sprawa_id,podmiot_id,rola,czy_klient) VALUES(1,1,'odwołująca',1),(1,4,'organ rentowy',0),(2,2,'powód',1),(2,5,'pozwany',0),(3,3,'dostawca',1),(3,5,'odbiorca',0);
COMMIT;
