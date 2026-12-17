-- Le righe di telemetria delle versioni 0.x di Calam (vedi src/calam/telemetria.py). Niente indirizzi IP.
CREATE TABLE IF NOT EXISTS eventi (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ricevuto TEXT NOT NULL,          -- quando è arrivato (UTC)
  installazione TEXT NOT NULL,     -- numero a caso dell'installazione: non dice di chi è
  versione TEXT NOT NULL,
  tipo TEXT NOT NULL,              -- avvio, file, modello_caricato, errore_giro, …
  quando TEXT,                     -- l'ora del PC, come l'ha scritta Calam
  dati TEXT NOT NULL               -- il resto della riga, in JSON
);
CREATE INDEX IF NOT EXISTS eventi_tipo ON eventi (tipo, ricevuto);
CREATE INDEX IF NOT EXISTS eventi_installazione ON eventi (installazione, ricevuto);

CREATE TABLE IF NOT EXISTS pc (
  installazione TEXT PRIMARY KEY,
  versione TEXT NOT NULL,
  dati TEXT NOT NULL,              -- Windows, processore, memoria, schede video, in JSON
  primo TEXT NOT NULL,
  ultimo TEXT NOT NULL
);
