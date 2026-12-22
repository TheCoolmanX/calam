**Italiano** · [English](README.en.md)

<p align="center">
  <img src="docs/immagini/intestazione.png" width="100%" alt="Calam. A sinistra il logo, quattro barrette dell'audio e il pennino di un calamo, e il nome. Sotto: Trascrive lezioni e riunioni lunghe sul tuo PC. Per Windows, open source. Niente va su internet. A destra un foglio con l'onda di una riunione, già scritta in nero fino al pennino, e sotto la frase trascritta.">
</p>

<p align="center">
  Calam registra e trascrive lezioni e riunioni, anche di ore, direttamente sul tuo PC Windows.<br>
  Usa la scheda video quando c'è, sceglie il modello migliore per ogni lingua e non manda niente su internet.
</p>

<p align="center">
  <a href="https://github.com/TheCoolmanX/calam/releases/latest"><img src="docs/immagini/scarica.png" width="350" alt="Scarica per Windows (Windows 10 e 11, gratuito)"></a>
</p>

> [!NOTE]
> **Versione 0.6.0, anteprima.** La finestra ha già tutte le schermate previste per la 1.0 (benvenuto, coda,
> registrazioni, modelli, impostazioni, italiano e inglese). La trascrizione è provata a fondo su un PC con scheda video
> NVIDIA; su un PC senza scheda video è in prova, e con schede video piccole non è ancora stata provata. La
> registrazione è nuova: prima di una lezione importante fai una prova breve. Se qualcosa non va, apri una
> [segnalazione](https://github.com/TheCoolmanX/calam/issues). Nelle Impostazioni c'è un **rapporto di prova** (tempi,
> velocità ed errori, mai audio, testi o nomi di file) da salvare e mandare a mano, o da far partire da solo se lo accendi. La 1.0 è prevista per fine
> febbraio 2027.

<p align="center">
  <img src="docs/immagini/coda.png" width="100%" alt="La schermata Coda mentre Calam trascrive. In alto l'ora in cui finisce e il riepilogo: 5 file, 5 ore e 24 minuti di audio. Sotto, la linea del tempo dei file e l'onda del file in corso, scritta in nero fino al pennino al 62 per cento. Poi le scelte Cosa salvare e la tabella dei file con lingua, durata e stato: uno fatto, uno in corso, due in attesa, uno che non si apre. A destra il testo che si scrive man mano, con l'orario di ogni paragrafo.">
</p>

## Come funziona

<p align="center">
  <img src="docs/immagini/come-funziona.png" width="100%" alt="Come funziona, in tre passi. Uno: trascini i file, audio, video o cartelle intere, oppure registri con Calam; aspettano in coda. Due: Calam scrive in qualsiasi sua lingua; il modello riconosce da solo la lingua, e Calam misura quanto era sicuro: sotto l'onda due tratti segnati, con l'avviso Audio difficile: ricontrolla 21:00 e 52:00. Tre: trovi il testo accanto all'audio, con lo stesso nome, e se vuoi anche orari e sottotitoli; niente viene sovrascritto.">
</p>

## Novità della 0.6

- **Registrazioni.** Registri una lezione o una riunione dal microfono, o dal microfono e dall'audio del PC insieme
  (Teams, Zoom, una lezione online). Quando fermi, Calam la trascrive da solo.
- **Il testo si rivede in Calam.** Cerchi e sostituisci una parola, correggi un paragrafo, riascolti l'audio da un
  punto, vai ai tratti incerti. Calam riscrive il testo, gli orari e i sottotitoli.
- **«Trascrivi con Calam» nel tasto destro** di Esplora file, su audio, video e cartelle.
- **Meno memoria e apertura più rapida.** Preparare un'ora di audio per Cohere richiede circa 0,9 GB di memoria del PC
  invece di quasi 4, con lo stesso testo.
- Il PC non va in sospensione mentre Calam lavora, i file incompleti vengono segnalati e l'app si muove in modo più fluido.

Tutte le versioni sono nelle [Release](https://github.com/TheCoolmanX/calam/releases).

## Registrare

<p align="center">
  <img src="docs/immagini/registrazioni.png" width="100%" alt="La schermata Registrazioni mentre Calam registra. A sinistra il registratore: Sto registrando, microfono e audio del PC, il tempo 45:17, l'onda della voce, i livelli del microfono e dell'audio del PC, i pulsanti Pausa e Ferma e trascrivi. A destra l'elenco Registrate con Calam: sei registrazioni con data, durata e stato (in registrazione, trascritta, si trascrive al 42 per cento, in coda) e i pulsanti per aprire il testo, ascoltare e aprire la cartella.">
</p>

- Scegli cosa registrare: **il microfono**, oppure **il microfono e l'audio del PC** insieme. Con le cuffie viene
  meglio, perché con le casse il microfono riprende anche l'audio del PC.
- Il microfono si accende solo quando registri o premi «Prova», che mostra se ti sente senza registrare.
- Mentre registri vedi il tempo, l'onda e i livelli, e puoi mettere in pausa. Il tempo resta visibile in alto da ogni
  schermata.
- Quando premi «Ferma e trascrivi», la registrazione entra in coda e si trascrive da sola. Resta nell'elenco
  «Registrate con Calam», da cui riapri il testo quando vuoi.
- L'audio si salva in `Documenti\Calam\Registrazioni` (si può cambiare) mentre registri: se Calam si chiude di colpo,
  alla riapertura lo recupera. Non c'è un limite di durata. Se la tua cartella Documenti è sincronizzata con OneDrive,
  lo sono anche le registrazioni: per tenerle solo sul PC scegli un'altra cartella.

Prima di registrare altre persone, avvisale.

## Rivedere il testo

<p align="center">
  <img src="docs/immagini/testo.png" width="100%" alt="Il pannello Testo allargato, con una lezione trascritta. In alto i pulsanti Cerca e Correggi e l'avviso 2 tratti incerti, con le frecce per andarci. Nella ricerca c'è Ferrari, 1 di 3, con Sostituisci con. Nel testo le parole trovate sono evidenziate; il paragrafo delle 3:40 si sta ascoltando ed è evidenziato, con sotto il lettore: pausa, posizione, durata e velocità. Un tratto incerto è segnato in giallo.">
</p>

- **Tratti incerti**: i punti in cui il modello era poco sicuro sono evidenziati, con le frecce per passare dall'uno
  all'altro.
- **Ascolta da qui**: l'orario di ogni paragrafo fa partire l'audio da lì, con pausa e velocità.
- **Cerca** (Ctrl+F) e sostituisci, una volta o ovunque: comodo per un nome scritto male in tutta la lezione.
- **Correggi**: clicchi un paragrafo, lo riscrivi e salvi, e c'è «Annulla». Cambiano insieme il testo, gli orari e i
  sottotitoli già salvati.

Si correggono i file trascritti dalla 0.5 in poi; quelli di prima si possono cercare e ascoltare.

## Cosa fa

- Trascrive file audio e video (mp3, m4a, wav, mp4, mkv, …), uno alla volta, anche intere cartelle.
- Riconosce la lingua da solo, mentre trascrive. Se serve, la scegli tu per ogni file.
- Usa **Cohere Transcribe 2.0** per le sue 14 lingue (italiano, inglese, francese, tedesco, spagnolo, portoghese,
  greco, olandese, polacco, cinese, giapponese, coreano, vietnamita, arabo) e **Whisper** per le altre (circa 100).
  Senza scheda video usa **Cohere nano** (la versione piccola) per le stesse 14 lingue, o Cohere intero se scegli
  «Il più preciso» e il PC ha almeno 16 GB di memoria.
- Salva accanto all'audio, con lo stesso nome, il testo semplice (`lezione.txt`) e, se li accendi, il testo con un
  orario per ogni blocco di parlato (`lezione - orari.txt`) e i sottotitoli (`lezione.srt`). Se un file esiste già,
  scrive `lezione (2).txt`.
- **Riconosce chi parla** (se lo attivi): fino a quattro persone, con il nome davanti a
  quello che dicono («Persona 1: …») nel testo, negli orari e nei sottotitoli. Poi dai i nomi veri, unisci due
  persone che sono la stessa (per esempio chi ha cambiato microfono a metà) e correggi a mano chi dice un paragrafo
  quando il riconoscimento sbaglia (succede con due voci al telefono): Calam riscrive i file. Usa Sortformer di
  NVIDIA (471 MB): per un'ora di riunione circa 10 secondi con la scheda video, un minuto e mezzo con il processore.
- Si adatta alla memoria libera della scheda video. Se un file è rovinato, lo segnala e passa al successivo; se è
  incompleto, trascrive quello che c'è e te lo dice.
- Gestisce i modelli: dice quali servono al tuo PC, li scarica (un download interrotto riparte da dove era), li
  verifica, li cancella. Quelli già scaricati da Buzz o nella cache di Hugging Face li sposta dentro Calam senza
  riscaricarli.

<p align="center">
  <img src="docs/immagini/persone.png" width="100%" alt="La Coda con «Chi parla». Sopra la tabella dei file la riga Cosa salvare: Orari, Sottotitoli, Chi parla (acceso) e la levetta Testo pulito (accesa). A destra il pannello delle persone di una riunione: la terza persona si chiama Sara e parla 2 minuti, con la sua prima frase per riconoscerla e la scelta È la stessa di; sotto, il pulsante Salva e riscrivi i file. Poi Chi dice cosa: ogni paragrafo con l'orario e una tendina con il nome di chi lo dice, Marta o Luca, da cambiare se il riconoscimento ha sbagliato.">
</p>

## Cosa lo rende diverso

- **Niente ripetizioni infinite.** I modelli che scrivono una parola alla volta a volte si incastrano e ripetono la
  stessa parola decine di volte (in una lezione di prova «acidic» 75 volte di fila). Calam se ne accorge, rifà quel
  pezzo vietando al modello di ripetersi, e se resta qualcosa lo toglie, per tutti i modelli. Le ripetizioni vere di
  chi parla («no, no, no») restano.
- **Il modello giusto per ogni file.** Il modello riconosce da solo la lingua di ogni file, e Calam usa il più preciso
  per il tuo PC: scheda video, memoria, modelli già scaricati. I modelli per le altre lingue si scaricano solo se
  servono.
- **Ti dice dove ricontrollare.** Calam misura quanto il modello era sicuro di ogni parola. Se l'audio è difficile
  indica i minuti da riascoltare e segna i tratti incerti nel testo; se la trascrizione sembra sbagliata, per esempio perché la lingua non è tra quelle
  di Cohere, lo dice e propone di scegliere la lingua o un altro modello.
- **Tempi e punteggi del tuo PC, non di un laboratorio.** Per ogni modello mostra precisione, velocità e peso. La
  velocità all'inizio è una stima, e dopo la prima trascrizione diventa quella misurata sul tuo computer.
- **Aggiornamenti sicuri.** Con un clic Calam scarica la nuova versione, controlla l'impronta del file (SHA-256) prima
  di installarla e si riapre. Non lo fa mai mentre sta trascrivendo.
- **Un rapporto di prova senza segreti.** Se qualcosa non va, il rapporto contiene tempi, velocità ed errori, mai
  audio, testi o nomi di file, e lo mandi tu, a mano.

## Tre promesse

<p align="center">
  <img src="docs/immagini/promesse.png" width="100%" alt="Tre promesse, nessuna sacrificata alle altre. Uno, privata e affidabile: niente account, l'audio e i testi non lasciano il PC, la telemetria parte solo se la accendi tu. Due, la più precisa: il modello migliore per ogni lingua. Tre, molto veloce: con una scheda video NVIDIA un'ora di audio in circa un minuto. Il grafico mostra il tempo per un'ora di audio: circa 1 minuto con la scheda video, sempre con il modello migliore; solo con il processore circa 5 minuti con Il più veloce e 12 con Il più preciso.">
</p>

Su una RTX 4060 (8 GB) con Cohere un'ora di audio si trascrive in meno di un minuto, orari compresi (una lezione
di 2h33 in 1 minuto e 40 secondi). Con la scheda video Calam usa sempre il modello migliore; senza, si sceglie tra
il più veloce e il più preciso:

| Un'ora di audio | Tempo |
|---|---|
| Con la scheda video: Cohere | circa 1 minuto (6 per le lingue che Cohere non conosce, con Whisper Large V3) |
| Senza, il più veloce (predefinito): Cohere nano | circa 5 minuti |
| Senza, il più preciso: Cohere, con almeno 16 GB di memoria | circa 12 minuti |

Senza scheda video le lingue europee che Cohere non conosce le trascrive Parakeet, tutte le altre Whisper Turbo
(circa 15 minuti).

Sono misure fatte su un solo PC. Su un altro i tempi cambiano: dopo la prima trascrizione Calam li corregge con la
velocità vera del tuo. «Senza» vale anche per i PC con una scheda video AMD Radeon o Intel: per ora Calam usa solo le
schede NVIDIA, sulle altre lavora con il processore.

## Le schermate

La finestra si apre con `calam` (o `calam finestra`). La prima volta guarda il PC (scheda video, memoria, spazio) e
propone i modelli da scaricare, dicendo quanto pesano. Poi trascini dentro audio, video o cartelle e premi
Trascrivi.

<p align="center">
  <img src="docs/immagini/benvenuto.png" width="49%" alt="Il benvenuto: Prepariamo Calam per questo PC. A sinistra il PC trovato: RTX 4060 Laptop GPU da 8 GB, 16 GB di memoria, 118 GB liberi per i modelli. A destra la domanda Che lingue trascrivi?, con le 14 lingue di Cohere da segnare (qui italiano e inglese) e Un'altra lingua. Sotto, Come trascrive Calam: con la scheda video il modello migliore, circa 50 secondi per un'ora di audio, 4,3 GB da scaricare. In fondo il pulsante Scarica e prepara.">
  <img src="docs/immagini/modelli.png" width="49%" alt="La schermata Modelli su un PC senza scheda video, nel foglio Come trascrivere: due scelte, Il più veloce (consigliata, circa 5 minuti per un'ora di audio, pronta) e Il più preciso (circa 12 minuti, da scaricare 4,3 GB), ognuna con una riga che dice cosa cambia e i voti di qualità e velocità.">
</p>
<p align="center">
  <img src="docs/immagini/impostazioni.png" width="49%" alt="La schermata Impostazioni: velocità e qualità, tipo di testo (pulito o parola per parola), cosa salvare (testo, testo con orari, sottotitoli), dove salvare (accanto all'audio o in una cartella) e l'avviso a fine coda.">
  <img src="docs/immagini/scuro.png" width="49%" alt="La Coda nel tema scuro e in modalità Esperto: fondo di legno scuro, testo color carta. Quattro file fatti: uno senza avvisi, uno con l'avviso Audio difficile, uno con Forse è un'altra lingua, che si rifà scegliendo la lingua nella riga, e uno con File incompleto. Un video senza audio non è riuscito. La tabella mostra anche il modello. A destra il testo, con due tratti incerti evidenziati.">
</p>

- **Coda**: l'ora in cui finisce, una linea del tempo, la forma d'onda del file in corso e, a destra, il testo che
  si scrive mentre Calam trascrive. Puoi mettere in pausa, annullare un file, cambiare l'ordine trascinando le
  righe, scegliere la lingua di un file. Sopra i file, «Cosa salvare»: orari, sottotitoli, chi parla e testo pulito
  (spento, scrive parola per parola). Il testo si salva sempre. Se un testo va ricontrollato, la riga lo dice. Se chiudi Calam la coda resta e la ritrovi alla riapertura. A fine coda
  arriva una notifica di Windows.
- **Registrazioni**: il registratore e l'elenco di quello che hai registrato con Calam.
- **Modelli**: come trascrive Calam su questo PC (senza scheda video, il più veloce o il più preciso), con il tempo
  per un'ora di audio. In
  Esperto anche i singoli modelli: quanto pesano, a cosa servono; scarica, verifica, cancella, porta in Calam quelli
  già scaricati da altri programmi.
- **Impostazioni**: profilo, testo pulito o parola per parola, chi parla, cosa salvare (testo, testo con orari, sottotitoli) e
  dove, avvisi, tema chiaro o scuro, italiano o inglese, controllo degli aggiornamenti.
- **Punteggi** (in Esperto): per ogni modello precisione, velocità e peso, calcolati per il tuo PC; la velocità
  diventa quella vera dopo la prima trascrizione.

## Facile ed Esperto

Un interruttore in alto cambia quanto si vede. La disposizione resta la stessa.

- **Facile** mostra l'essenziale: Calam sceglie la lingua, il modello e le impostazioni giuste per il tuo PC.
- **Esperto** aggiunge il modello per ogni file, la quota di parole incerte, i singoli modelli e altre
  impostazioni (modello fisso per tutti i file, intestazione in cima al testo, avviso a ogni file, cartella dei
  modelli). Si può anche aggiungere un modello Whisper da Hugging Face.

## Installazione

L'installer per Windows (`Calam-<versione>-installa.exe`, circa 55 MB) è nelle
[Release](https://github.com/TheCoolmanX/calam/releases/latest). Installa Calam per il solo utente, senza diritti
di amministratore. Due caselle sono già spuntate:

- **«Trascrivi con Calam» nel tasto destro** di Esplora file (su Windows 11 sotto «Mostra altre opzioni»);
- **il comando `calam` nel terminale**, per la [riga di comando](#dalla-riga-di-comando) e per gli
  [assistenti AI](#pronto-per-lai-claude-chatgpt-codex).

Poi:

1. **Primo avvio.** Calam scarica il suo motore di trascrizione, una volta sola: circa 2,8 GB con una scheda video
   NVIDIA (5 GB sul disco), circa 400 MB senza. Lo dice prima e aspetta la conferma. Sui PC di prova ci è voluto
   meno di un minuto e mezzo.
2. **Benvenuto.** Segni le lingue che trascrivi e, senza scheda video, scegli tra il più veloce e il più preciso, con
   il tempo per un'ora di audio sul tuo PC. Calam scarica il modello di trascrizione, e da lì in poi internet non
   serve più.

Si disinstalla dalle App di Windows. L'installer delle Release lo costruisce GitHub Actions dal codice di questo repository
([il workflow](.github/workflows/installer.yml)). Le versioni di prova (pre-release, per esempio 0.6.0b3) le
propone il pulsante Aggiorna solo a chi accende Impostazioni › Calam › «Versioni di prova» (Esperto). Come costruire l'installer: [installer/LEGGIMI.md](installer/LEGGIMI.md).

### «Windows ha protetto il PC»

L'installer non ha ancora una firma digitale, quindi la prima
volta Windows SmartScreen può mostrare l'avviso «Windows ha protetto il PC». Per installare premi **Ulteriori
informazioni** e poi **Esegui comunque**. Per controllare il file, confronta la sua impronta SHA-256
(`Get-FileHash Calam-<versione>-installa.exe` in PowerShell) con quella scritta nella Release.

Su alcuni PC con Windows 11 è acceso il **Controllo intelligente delle app**, che blocca i programmi senza firma e non
lascia scegliere: finché è acceso, lì Calam non si installa.

## Pronto per l'AI: Claude, ChatGPT, Codex

Gli assistenti AI che lavorano sul tuo PC possono trascrivere con Calam: **Claude Code** (anche nell'app di Claude),
**Codex** di OpenAI (app, terminale o editor), **Cursor**, **Gemini CLI** e gli altri che usano il terminale. Calam
lavora in locale anche per loro: all'assistente arriva il testo, mai l'audio.

Serve la 0.4.1 o più recente, con la casella «Il comando calam nel terminale» lasciata spuntata nell'installer, e
Calam aperto almeno una volta. Poi copia questo nelle istruzioni dell'assistente (`CLAUDE.md` per Claude Code,
`AGENTS.md` per Codex) o mandalo in chat:

```text
Sul mio PC c'è Calam, che trascrive audio e video in locale. D'ora in poi, quando c'è da trascrivere,
usa Calam dal terminale: calam trascrivi "<file o cartella>"
Il testo esce accanto al file, con lo stesso nome (.txt). Per orari e sottotitoli aggiungi
--formati txt,orari,srt; per una riunione --chi-parla. Gli altri comandi: calam trascrivi --help
```

La chat di Claude o ChatGPT nel browser invece non può avviare programmi sul PC: serve un assistente che lavora sul
computer, come quelli sopra.

## Dalla riga di comando

Calam si usa anche dalla riga di comando.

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

## Requisiti per usarlo dal codice

- Windows 10 o 11, Python 3.12 o più recente, [ffmpeg](https://ffmpeg.org) nel PATH.
- Scheda video NVIDIA con almeno 6 GB per Cohere (senza, funziona sul processore ma molto più lentamente).
- Internet solo per scaricare i modelli (da Hugging Face). Calam li tiene in `%USERPROFILE%\.calam\models`, o
  nella cartella scelta con `calam modelli cartella`; se ne mancano, li cerca anche nella cache di Hugging Face e in
  quella di Buzz.

## Sviluppo

```
uv venv --python 3.13
uv pip install -e .
python -m unittest discover -s tests -t .
```

I test non usano registrazioni personali: solo suoni generati al momento.

L'interfaccia si apre anche in un browser, con dati di prova:
`src/calam/interfaccia/index.html?prova=1` (con `schermo=modelli`, `tema=scuro`, `modalita=esperto`, `lingua=en`).
Le immagini di questa pagina sono pagine HTML in [docs/immagini/sorgenti](docs/immagini/sorgenti), fotografate a
2000 px circa con Chrome: si rifanno tutte con `sh docs/immagini/sorgenti/scatta.sh`.

## Riservatezza

Calam non manda a nessuno l'audio, le registrazioni, i testi o i nomi dei file, e non chiede un account. Va su internet solo per:

- **controllare se c'è una versione nuova**, all'avvio, chiedendo a GitHub l'ultima Release (senza dati tuoi). Si
  spegne in Impostazioni › Calam › «Controlla da sola all'avvio» (Esperto);
- **scaricare quello che chiedi tu**: i componenti al primo avvio (Python e PyTorch, da PyPI e da pytorch.org), i
  modelli (da Hugging Face) e gli aggiornamenti (da GitHub), sempre dopo una tua conferma;
- **la telemetria, solo se la accendi tu** (fino alla 1.0; di base è spenta, e Calam te lo chiede all'inizio). Manda il
  rapporto di prova (tempi, velocità, modelli ed errori) e il PC in breve (Windows, processore, memoria, scheda
  video), con un numero a caso al posto del tuo nome. «Vedi cosa manda» mostra le righe vere prima di dire sì. Le
  riceve un servizio di Calam ([il codice](servizio/telemetria)) che non tiene l'indirizzo IP. Si spegne in
  Impostazioni › Prova › «Manda il rapporto da solo», e spegnendola il numero si cancella.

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
