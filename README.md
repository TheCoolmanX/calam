**Italiano** · [English](README.en.md)

<p align="center">
  <img src="docs/immagini/intestazione.png" width="100%" alt="Calam. A sinistra il logo, quattro barrette dell'audio e il pennino di un calamo, e il nome. Sotto: Trascrive lezioni e riunioni lunghe sul tuo PC. Per Windows, open source. Niente va su internet. A destra un foglio con l'onda di una riunione, già scritta in nero fino al pennino, e sotto la frase trascritta.">
</p>

<p align="center">
  <b>Registrazione e trascrizione di lezioni e riunioni, in locale, su Windows.</b><br>
  Gratuito e open source. Nessun account, nessun abbonamento.
</p>

<p align="center">
  <a href="https://github.com/TheCoolmanX/calam/releases/latest"><img src="docs/immagini/scarica.png" width="350" alt="Scarica per Windows (Windows 10 e 11, gratuito)"></a>
</p>

<p align="center">
  <a href="#installazione">Installazione</a> ·
  <a href="#prestazioni">Prestazioni</a> ·
  <a href="#lingue-e-modelli">Lingue e modelli</a> ·
  <a href="#privacy-e-telemetria">Privacy</a> ·
  <a href="#risoluzione-dei-problemi">Problemi</a> ·
  <a href="#sviluppo">Sviluppo</a>
</p>

<p align="center">
  <img src="docs/immagini/coda.png" width="100%" alt="La schermata Coda mentre Calam trascrive. In alto l'ora in cui finisce e il riepilogo: 5 file, 5 ore e 24 minuti di audio. Sotto, la linea del tempo dei file e l'onda del file in corso, scritta in nero fino al pennino al 62 per cento. Poi le scelte Cosa salvare e la tabella dei file con lingua, durata e stato: uno fatto, uno in corso, due in attesa, uno che non si apre. A destra il testo che si scrive man mano, con l'orario di ogni paragrafo.">
</p>

> [!NOTE]
> **Stato del progetto: anteprima (0.6.0).** La versione 1.0 è prevista per fine febbraio 2027. La registrazione è stata
> aggiunta nella 0.6: prima di usarla per una lezione importante, fai una prova breve.

## Funzionalità

- **Trascrizione in locale** di file audio e video, su scheda video NVIDIA o su processore.
- **Scelta automatica del modello** in base al PC e alla lingua, con circa 100 lingue supportate.
- **Registrazione** dal microfono e dall'audio del PC, con trascrizione automatica alla fine.
- **Revisione del testo**: ricerca, correzione, riascolto e tratti incerti evidenziati.
- **Riconoscimento di chi parla**, fino a quattro persone.
- **Esportazione** in testo semplice, testo con orari e sottotitoli `.srt`.
- **Coda di file** con pausa, riordino e ripresa alla riapertura.
- **Riga di comando**, utilizzabile anche dagli assistenti AI.

## Come funziona

<p align="center">
  <img src="docs/immagini/come-funziona.png" width="100%" alt="Come funziona, in tre passi. Uno: trascini i file, audio, video o cartelle intere, oppure registri con Calam; aspettano in coda. Due: Calam scrive in qualsiasi sua lingua; il modello riconosce da solo la lingua, e Calam misura quanto era sicuro: sotto l'onda due tratti segnati, con l'avviso Audio difficile: ricontrolla 21:00 e 52:00. Tre: trovi il testo accanto all'audio, con lo stesso nome, e se vuoi anche orari e sottotitoli; niente viene sovrascritto.">
</p>

1. Trascina nella Coda file audio, video o cartelle intere, oppure registra con Calam.
2. Premi **Trascrivi**. Calam riconosce la lingua ed elabora un file dopo l'altro.
3. Trovi la trascrizione accanto al file originale, con lo stesso nome.

## Installazione

### Requisiti

- Windows 10 o 11.
- Consigliata: scheda video NVIDIA con almeno 6 GB di memoria. Senza, Calam usa il processore.
- Connessione a internet per il primo avvio:

| Configurazione | Download iniziale |
|---|---|
| Con scheda video NVIDIA | circa 7 GB (motore 2,8 GB, modello 4,3 GB), con 10 GB liberi sul disco |
| Solo processore | circa 1,3 GB (motore 0,4 GB, modello 0,9 GB) |

### Procedura

1. Scarica `Calam-<versione>-installa.exe` (circa 55 MB) dall'[ultima
   release](https://github.com/TheCoolmanX/calam/releases/latest) ed eseguilo. Non servono i diritti di amministratore.
2. Al primo avvio conferma il download del motore, scegli le lingue da trascrivere e scarica il modello consigliato.
3. Completata la configurazione, la trascrizione funziona anche senza internet.

Per disinstallare Calam usa le App di Windows.

### Avvisi di Windows

L'installer non ha ancora una firma digitale, quindi Windows può segnalarlo:

- **«Windows ha protetto il PC»** (SmartScreen): premi **Ulteriori informazioni**, poi **Esegui comunque**.
- **Controllo intelligente delle app** (Windows 11): blocca i programmi non firmati senza permettere eccezioni. Finché è
  attivo, Calam non si può installare.

<details>
<summary>Verifica del file, opzioni dell'installer e aggiornamenti</summary>

- **Verifica del file.** Confronta l'impronta SHA-256 (`Get-FileHash Calam-<versione>-installa.exe` in PowerShell) con
  quella pubblicata nella [release](https://github.com/TheCoolmanX/calam/releases). L'installer è generato da GitHub
  Actions a partire da questo repository ([workflow](.github/workflows/installer.yml)).
- **Opzioni dell'installer**, attive di default: la voce «Trascrivi con Calam» nel menu del tasto destro (su Windows 11
  sotto «Mostra altre opzioni») e il comando `calam` nel terminale.
- **Aggiornamenti.** Il pulsante Aggiorna scarica la nuova versione, ne verifica l'impronta e la installa. Le
  pre-release sono proposte solo se attivi Impostazioni › Calam › «Versioni di prova» (modalità Esperto).
- **Compilazione dell'installer**: vedi [installer/LEGGIMI.md](installer/LEGGIMI.md).

</details>

## Prestazioni

Tempo necessario per trascrivere un'ora di audio:

| Configurazione | Modello | Tempo |
|---|---|---|
| Scheda video NVIDIA | Cohere | **circa 1 minuto** |
| Processore, profilo «Il più veloce» (predefinito) | Cohere nano | **circa 5 minuti** |
| Processore, profilo «Il più preciso» (16 GB di RAM) | Cohere | **circa 12 minuti** |

I tempi con la scheda video sono misurati su una RTX 4060 Laptop da 8 GB, dove una lezione di 2 ore e 33 minuti richiede 1
minuto e 40 secondi. Le stime mostrate nell'app si adattano al tuo PC dopo la prima trascrizione.

Le schede video AMD e Intel non sono ancora supportate: su questi PC Calam usa il processore.

<p align="center">
  <img src="docs/immagini/promesse.png" width="100%" alt="Tre promesse, nessuna sacrificata alle altre. Uno, privata e affidabile: niente account, l'audio e i testi non lasciano il PC, la telemetria parte solo se la accendi tu. Due, la più precisa: il modello migliore per ogni lingua. Tre, molto veloce: con una scheda video NVIDIA un'ora di audio in circa un minuto. Il grafico mostra il tempo per un'ora di audio: circa 1 minuto con la scheda video, sempre con il modello migliore; solo con il processore circa 5 minuti con Il più veloce e 12 con Il più preciso.">
</p>

## Registrazione

<p align="center">
  <img src="docs/immagini/registrazioni.png" width="100%" alt="La schermata Registrazioni mentre Calam registra. A sinistra il registratore: Sto registrando, microfono e audio del PC, il tempo 45:17, l'onda della voce, i livelli del microfono e dell'audio del PC, i pulsanti Pausa e Ferma e trascrivi. A destra l'elenco Registrate con Calam: sei registrazioni con data, durata e stato (in registrazione, trascritta, si trascrive al 42 per cento, in coda) e i pulsanti per aprire il testo, ascoltare e aprire la cartella.">
</p>

Calam registra dal solo microfono (per esempio una lezione in aula) oppure dal microfono e dall'audio del PC insieme (per
esempio una riunione su Teams o Zoom). Con **«Ferma e trascrivi»** la registrazione passa in coda e viene trascritta.

- Quando registri anche l'audio del PC, usa le cuffie: con le casse il microfono lo riprende una seconda volta.
- Il microfono è attivo solo durante la registrazione o la prova del livello (pulsante «Prova»).
- L'audio viene salvato durante la registrazione. Se l'app si chiude in modo imprevisto, lo recupera alla riapertura.
- La cartella predefinita è `Documenti\Calam\Registrazioni` e si può cambiare. Se Documenti è sincronizzata con OneDrive,
  lo sono anche le registrazioni.

Prima di registrare altre persone, informale.

## Revisione del testo

<p align="center">
  <img src="docs/immagini/testo.png" width="100%" alt="Il pannello Testo allargato, con una lezione trascritta. In alto i pulsanti Cerca e Correggi e l'avviso 2 tratti incerti, con le frecce per andarci. Nella ricerca c'è Ferrari, 1 di 3, con Sostituisci con. Nel testo le parole trovate sono evidenziate; il paragrafo delle 3:40 si sta ascoltando ed è evidenziato, con sotto il lettore: pausa, posizione, durata e velocità. Un tratto incerto è segnato in giallo.">
</p>

- **Tratti incerti**: i passaggi in cui il modello era poco sicuro sono evidenziati e raggiungibili con le frecce.
- **Riascolto**: l'orario di ogni paragrafo avvia l'audio da quel punto.
- **Cerca e sostituisci** (Ctrl+F), sulla singola occorrenza o su tutto il testo.
- **Correzione** dei paragrafi: la modifica viene riportata nel testo, negli orari e nei sottotitoli già salvati.

La correzione è disponibile per i file trascritti dalla versione 0.5 in poi.

## Riconoscimento di chi parla

<p align="center">
  <img src="docs/immagini/persone.png" width="100%" alt="La Coda con «Chi parla». Sopra la tabella dei file la riga Cosa salvare: Orari, Sottotitoli, Chi parla (acceso) e la levetta Testo pulito (accesa). A destra il pannello delle persone di una riunione: la terza persona si chiama Sara e parla 2 minuti, con la sua prima frase per riconoscerla e la scelta È la stessa di; sotto, il pulsante Salva e riscrivi i file. Poi Chi dice cosa: ogni paragrafo con l'orario e una tendina con il nome di chi lo dice, Marta o Luca, da cambiare se il riconoscimento ha sbagliato.">
</p>

Attivando **«Chi parla»**, Calam distingue fino a quattro persone e indica chi pronuncia ogni paragrafo («Persona 1: …»).
Dopo la trascrizione puoi assegnare i nomi, unire due voci della stessa persona e correggere le attribuzioni sbagliate.

Per un'ora di audio richiede circa 10 secondi in più con la scheda video e un minuto e mezzo con il processore.

## Lingue e modelli

La lingua viene riconosciuta automaticamente e si può impostare a mano per ogni file. Il modello dipende dalla lingua e
dal PC:

| Lingue | Scheda video NVIDIA | Processore |
|---|---|---|
| Italiano, inglese, francese, tedesco, spagnolo, portoghese, greco, olandese, polacco, cinese, giapponese, coreano, vietnamita, arabo | Cohere Transcribe 2.0 | Cohere nano, o Cohere con «Il più preciso» |
| Quasi tutte le altre lingue europee | Whisper Large V3 | Parakeet |
| Altre lingue (circa 100 in totale) | Whisper Large V3 | Whisper Turbo |

Per le lingue non supportate da Cohere un'ora di audio richiede circa 6 minuti con la scheda video e fino a 15 con il
processore. I modelli aggiuntivi si scaricano solo quando servono.

Per rendere più affidabile il risultato, Calam:

- **corregge le ripetizioni anomale**, un difetto noto di questi modelli, che a volte ripetono la stessa parola decine di
  volte. Le ripetizioni reali di chi parla restano;
- **segnala l'audio difficile**, indicando i minuti da ricontrollare, e avvisa se la lingua riconosciuta sembra sbagliata;
- **gestisce i file danneggiati**: passa al successivo se un file non si apre e trascrive la parte leggibile se è
  incompleto.

## File generati

| File | Contenuto |
|---|---|
| `lezione.txt` | testo della trascrizione (sempre) |
| `lezione - orari.txt` | testo con gli orari (facoltativo) |
| `lezione.srt` | sottotitoli (facoltativo) |

I file vengono salvati accanto all'originale o in una cartella a scelta, senza mai sovrascrivere quelli esistenti: se
`lezione.txt` esiste già, Calam crea `lezione (2).txt`. Di default il testo è ripulito da esitazioni e ripetizioni;
disattivando «Testo pulito» la trascrizione è parola per parola.

## Interfaccia

<p align="center">
  <img src="docs/immagini/benvenuto.png" width="49%" alt="Il benvenuto: Prepariamo Calam per questo PC. A sinistra il PC trovato: RTX 4060 Laptop GPU da 8 GB, 16 GB di memoria, 118 GB liberi per i modelli. A destra la domanda Che lingue trascrivi?, con le 14 lingue di Cohere da segnare (qui italiano e inglese) e Un'altra lingua. Sotto, Come trascrive Calam: con la scheda video il modello migliore, circa 50 secondi per un'ora di audio, 4,3 GB da scaricare. In fondo il pulsante Scarica e prepara.">
  <img src="docs/immagini/modelli.png" width="49%" alt="La schermata Modelli su un PC senza scheda video, nel foglio Come trascrivere: due scelte, Il più veloce (consigliata, circa 5 minuti per un'ora di audio, pronta) e Il più preciso (circa 12 minuti, da scaricare 4,3 GB), ognuna con una riga che dice cosa cambia e i voti di qualità e velocità.">
</p>
<p align="center">
  <img src="docs/immagini/impostazioni.png" width="49%" alt="La schermata Impostazioni: velocità e qualità, tipo di testo (pulito o parola per parola), cosa salvare (testo, testo con orari, sottotitoli), dove salvare (accanto all'audio o in una cartella) e l'avviso a fine coda.">
  <img src="docs/immagini/scuro.png" width="49%" alt="La Coda nel tema scuro e in modalità Esperto: fondo di legno scuro, testo color carta. Quattro file fatti: uno senza avvisi, uno con l'avviso Audio difficile, uno con Forse è un'altra lingua, che si rifà scegliendo la lingua nella riga, e uno con File incompleto. Un video senza audio non è riuscito. La tabella mostra anche il modello. A destra il testo, con due tratti incerti evidenziati.">
</p>

L'interfaccia è in italiano e in inglese, con tema chiaro e scuro, e ha due modalità:

- **Facile** (predefinita): mostra le funzioni principali e sceglie modello e impostazioni in automatico.
- **Esperto**: aggiunge la scelta del modello per ogni file, il confronto tra i modelli e la loro gestione (download,
  verifica, eliminazione, importazione da Buzz o dalla cache di Hugging Face, modelli Whisper aggiuntivi).

## Privacy e telemetria

La trascrizione avviene interamente sul PC. Audio, registrazioni, testi e nomi dei file non vengono mai inviati.

Calam si collega a internet solo per:

| Motivo | Servizio | Quando |
|---|---|---|
| Download del motore | PyPI, pytorch.org | al primo avvio, dopo la tua conferma |
| Download dei modelli | Hugging Face | dopo la tua conferma |
| Controllo e download degli aggiornamenti | GitHub | controllo all'avvio (disattivabile), download dopo la tua conferma |
| Telemetria | [servizio di Calam](servizio/telemetria) | solo se la attivi |

### Telemetria

La telemetria è **facoltativa e disattivata di default**. Serve a trovare gli errori e a migliorare le stime dei tempi sui
diversi PC. Sarà rimossa nella versione 1.0.

| Dati inviati | Dati mai inviati |
|---|---|
| Versione di Calam, impostazioni e modelli usati | Audio e registrazioni |
| Durata e lingua dei file, tempi di elaborazione | Testi trascritti |
| Errori | Nomi e percorsi dei file |
| Versione di Windows, processore, memoria, scheda video | Nome utente |

I dati sono associati a un identificativo casuale e l'indirizzo IP non viene conservato. Al primo avvio Calam chiede se
vuoi attivarla e «Vedi cosa manda» mostra i dati prima dell'invio. Puoi cambiare scelta in Impostazioni › Prova › «Manda il
rapporto da solo»: disattivandola vengono eliminati l'identificativo e i dati non ancora inviati.

## Risoluzione dei problemi

| Problema | Soluzione |
|---|---|
| Windows blocca l'installazione | Vedi [Avvisi di Windows](#avvisi-di-windows). |
| La scheda video NVIDIA non viene usata | Se in alto a destra compare «Processore», controlla che la scheda abbia almeno 6 GB di memoria, aggiorna il driver NVIDIA e riavvia Calam. |
| Il testo è sbagliato o in un'altra lingua | Imposta la lingua nella riga del file e ripeti la trascrizione. |

Per altri problemi apri una [issue](https://github.com/TheCoolmanX/calam/issues) e, se possibile, allega il rapporto
diagnostico: Impostazioni › Prova › «Salva il rapporto» crea un file di testo sul Desktop. Come la telemetria, non contiene
audio, testi o nomi di file; non viene inviato in automatico e puoi leggerlo prima di allegarlo.

## Uso con gli assistenti AI

Gli assistenti che possono usare il terminale, come **Claude Code**, **Codex**, **Cursor** e **Gemini CLI**, possono
trascrivere con Calam. L'elaborazione resta locale: l'assistente riceve il testo, non l'audio.

Avvia Calam almeno una volta, poi aggiungi questo testo alle istruzioni dell'assistente (`CLAUDE.md` per Claude Code,
`AGENTS.md` per Codex) o incollalo in chat:

```text
Sul mio PC c'è Calam, che trascrive audio e video in locale. D'ora in poi, quando c'è da trascrivere,
usa Calam dal terminale: calam trascrivi "<file o cartella>"
Il testo esce accanto al file, con lo stesso nome (.txt). Per orari e sottotitoli aggiungi
--formati txt,orari,srt; per una riunione --chi-parla. Gli altri comandi: calam trascrivi --help
```

Le chat nel browser, come quelle di Claude e ChatGPT, non possono avviare programmi sul PC.

## Riga di comando

<details>
<summary>I comandi</summary>

```
calam trascrivi "C:\Registrazioni\lezione.mp4"
calam trascrivi "C:\Registrazioni"                 # tutti i file della cartella
calam trascrivi lezione.mp4 --formati txt,orari,srt  # testo, testo con orari, sottotitoli
calam trascrivi lezione.mp4 --lingua en            # lingua scelta (di base la riconosce il modello)
calam trascrivi lezione.mp4 --profilo veloce       # senza scheda video: veloce o preciso (calam pc mostra i tempi)
calam trascrivi lezione.mp4 --modello whisper      # Whisper anche per le lingue di Cohere
calam trascrivi lezione.mp4 --cpu                  # solo processore, come su un PC senza scheda video
calam trascrivi lezione.mp4 --parola-per-parola    # tiene esitazioni e ripetizioni
calam trascrivi riunione.mp4 --chi-parla           # chi parla, fino a 4 persone: «Persona 1: …»
calam trascrivi lezione.mp4 --intestazione         # modello, lingua, data e ora in cima al testo
calam lingua "C:\Registrazioni"                    # dice solo la lingua di ogni file

calam pc                                           # scheda video, memoria, spazio e modelli consigliati
calam modelli                                      # quali modelli ci sono, dove e quanto pesano
calam modelli scarica cohere whisper-turbo         # mostra quanto pesano e li scarica
calam modelli importa                              # porta in Calam quelli di Buzz o Hugging Face, toglie i doppioni
calam modelli verifica                             # controlla che nessun file manchi o sia rovinato
calam modelli cancella whisper-large               # libera spazio (riscarica per riaverlo)
calam modelli cartella "D:\Modelli"                 # sposta tutti i modelli in un'altra cartella
```

Senza installazione: `python -m calam …` dalla cartella `src`.

</details>

## Sviluppo

Requisiti: Windows 10 o 11, Python 3.12 o più recente, [uv](https://github.com/astral-sh/uv) e
[ffmpeg](https://ffmpeg.org) nel PATH.

```
uv venv --python 3.13
uv pip install -e .
python -m unittest discover -s tests -t .
```

<details>
<summary>Modelli, dati di prova e immagini</summary>

- I modelli sono in `%USERPROFILE%\.calam\models`, o nella cartella impostata con `calam modelli cartella`. Quelli
  mancanti vengono cercati anche nelle cache di Hugging Face e di Buzz.
- I test usano solo suoni generati al momento, non registrazioni reali.
- L'interfaccia si può aprire nel browser con dati di prova: `src/calam/interfaccia/index.html?prova=1` (parametri:
  `schermo=modelli`, `tema=scuro`, `modalita=esperto`, `lingua=en`).
- Le immagini di questa pagina sono generate dalle pagine HTML in
  [docs/immagini/sorgenti](docs/immagini/sorgenti) con `sh docs/immagini/sorgenti/scatta.sh` (richiede Chrome).

</details>

Le modifiche di ogni versione sono descritte nelle [release](https://github.com/TheCoolmanX/calam/releases).

## Modelli, licenze e crediti

- Calam: [GPL-3.0](LICENSE). I crediti completi dell'installer sono in [installer/crediti.txt](installer/crediti.txt).
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0): Apache-2.0.
- [Whisper](https://github.com/openai/whisper) (via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)): MIT.
- [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) di NVIDIA: CC-BY-4.0.
- [Sortformer 4spk v2](https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2) di NVIDIA: CC-BY-4.0. Il
  codice che lo fa girare ([src/calam/sortformer.py](src/calam/sortformer.py)) è riscritto da
  [NVIDIA NeMo](https://github.com/NVIDIA/NeMo) (Apache-2.0), così Calam non ha bisogno di NeMo.
- [FFmpeg](https://ffmpeg.org) legge audio e video. L'installer ne include una build LGPL di
  [BtbN](https://github.com/BtbN/FFmpeg-Builds); FFmpeg è un marchio di Fabrice Bellard.
- [uv](https://github.com/astral-sh/uv) di Astral (MIT o Apache-2.0) prepara Python al primo avvio.
- Caratteri inclusi nella finestra e usati nelle immagini di questa pagina, licenza
  [SIL Open Font License 1.1](src/calam/interfaccia/caratteri):
  [IM Fell English](https://fonts.google.com/specimen/IM+Fell+English) di Igino Marini (titoli) e
  [Atkinson Hyperlegible Next](https://fonts.google.com/specimen/Atkinson+Hyperlegible+Next) del Braille Institute
  (testo).
- La finestra usa [pywebview](https://pywebview.flowrl.com) (BSD-3-Clause); la registrazione usa
  [SoundCard](https://github.com/bastibe/SoundCard) (BSD-3-Clause).
