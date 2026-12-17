# Telemetria delle versioni di prova

Un Cloudflare Worker che riceve la telemetria delle versioni 0.x di Calam e la scrive in un database D1.

## Cosa riceve

La telemetria parte solo se chi usa Calam la accende in Impostazioni, nel gruppo Prova. Di base è spenta.

Calam manda le stesse righe del rapporto di prova (`src/calam/prova.py`):

- tempi, velocità, modelli ed errori;
- il PC in breve: Windows, processore, memoria e schede video;
- un numero a caso che distingue le installazioni.

Non manda mai audio, testi trascritti o nomi di file.

Il servizio non tiene gli indirizzi IP: non li scrive nel database e i registri del Worker sono spenti (`[observability]` in `wrangler.toml`).

Nella 1.0 la telemetria sparisce da Calam.

## Metterlo in linea

Serve un account Cloudflare (va bene quello gratuito) e Node.js.

1. Accedi a Cloudflare dalla riga di comando:

   ```powershell
   npx wrangler login
   ```

2. Crea il database:

   ```powershell
   npx wrangler d1 create calam-telemetria
   ```

   Copia il `database_id` che ti dà e mettilo in `wrangler.toml`, al posto di `DA-RIEMPIRE`.

3. Crea le tabelle:

   ```powershell
   npx wrangler d1 execute calam-telemetria --remote --file schema.sql
   ```

4. Pubblica il Worker:

   ```powershell
   npx wrangler deploy
   ```

   Wrangler scrive l'indirizzo, per esempio `https://calam-telemetria.<nome>.workers.dev`.

5. Metti quell'indirizzo in `INDIRIZZO`, in `src/calam/telemetria.py`. Finché `INDIRIZZO` è vuoto, l'interruttore non compare in Calam.

## Leggere i dati

Contano solo le installazioni che hanno acceso la telemetria. Quante volte è stato scaricato l'installer lo dice GitHub, per ogni versione:

```powershell
gh api repos/TheCoolmanX/calam/releases --paginate --jq '.[] | "\(.tag_name) \([.assets[].download_count]|add // 0)"'
```

Le installazioni: quante in tutto, quante si sono fatte vive negli ultimi 30 giorni e negli ultimi 6 mesi:

```powershell
npx wrangler d1 execute calam-telemetria --remote --command "SELECT COUNT(*) tutte, SUM(ultimo > datetime('now','-30 days')) ultimi_30_giorni, SUM(ultimo > datetime('now','-6 months')) ultimi_6_mesi FROM pc"
```

Le installazioni nuove e le sessioni (ogni apertura di Calam), mese per mese:

```powershell
npx wrangler d1 execute calam-telemetria --remote --command "SELECT substr(ricevuto,1,7) mese, COUNT(*) sessioni, COUNT(DISTINCT installazione) installazioni_attive FROM eventi WHERE tipo='avvio' GROUP BY mese ORDER BY mese"
```

```powershell
npx wrangler d1 execute calam-telemetria --remote --command "SELECT substr(primo,1,7) mese, COUNT(*) nuove FROM pc GROUP BY mese ORDER BY mese"
```

Le installazioni attive negli ultimi 7 giorni, per versione:

```powershell
npx wrangler d1 execute calam-telemetria --remote --command "SELECT versione, COUNT(*) FROM pc WHERE ultimo > datetime('now','-7 days') GROUP BY versione"
```

I file non riusciti, con il motivo:

```powershell
npx wrangler d1 execute calam-telemetria --remote --command "SELECT versione, json_extract(dati,'$.modello'), json_extract(dati,'$.tipo_errore'), json_extract(dati,'$.messaggio') FROM eventi WHERE tipo='file' AND json_extract(dati,'$.stato')='errore' ORDER BY id DESC LIMIT 50"
```

La velocità vera di ogni modello (ore di audio per ora di lavoro), sul processore e sulla scheda video:

```powershell
npx wrangler d1 execute calam-telemetria --remote --command "SELECT json_extract(dati,'$.modello') m, json_extract(dati,'$.dispositivo') d, COUNT(*), SUM(json_extract(dati,'$.durata'))/SUM(json_extract(dati,'$.secondi')) FROM eventi WHERE tipo='file' AND json_extract(dati,'$.stato')='fatto' GROUP BY m, d"
```
