# L'installer di Calam

Un installer piccolo (qualche decina di MB) che contiene Calam, `uv` e ffmpeg. Python, PyTorch e gli altri
componenti li scarica Calam al primo avvio, scegliendo quelli giusti per il PC e dicendo prima quanto pesano.
Si installa per l'utente, senza diritti di amministratore, e si disinstalla dalle App di Windows.

## Cosa c'è qui

| File | A cosa serve |
|---|---|
| `costruisci.ps1` | costruisce tutto, fino a `uscita\Calam-<versione>-installa.exe` |
| `calam.iss` | lo script di Inno Setup 6 |
| `avvio\Calam.cs` | il programma di avvio `Calam.exe` (primo avvio e avvii successivi) |
| `comandi\calam.cmd` | il comando `calam` per il terminale e gli assistenti AI (vedi sotto, il PATH) |
| `escludi-scheda.txt`, `escludi-processore.txt` | quale ONNX Runtime togliere (`uv pip install --excludes`) |
| `crediti.txt` | le licenze dei programmi inclusi o scaricati; va nella cartella installata |
| `calam.ico` | l'icona, fatta da `crea-icona.ps1` a partire da `brand\calam-icona-app.svg` |

`costruisci.ps1` crea anche `scaricati\` (uv e ffmpeg, scaricati una volta sola), `costruzione\` e `uscita\`:
sono esclusi da git.

## Come si costruisce

Serve: Windows 10 o 11, [uv](https://docs.astral.sh/uv/) nel PATH, internet la prima volta (per uv e ffmpeg),
[Inno Setup 6](https://jrsoftware.org/isdl.php). Il compilatore C# per `Calam.exe` c'è già in Windows
(.NET Framework 4.8).

```powershell
winget install --id JRSoftware.InnoSetup -e          # una volta sola
powershell -ExecutionPolicy Bypass -File installer\costruisci.ps1
```

Il risultato è `installer\uscita\Calam-<versione>-installa.exe`. La versione viene da `pyproject.toml`.

Altre possibilità:

- `-SoloCartella`: prepara solo `installer\costruzione\app` (la cartella che finisce nell'installer), senza Inno
  Setup. Si può provare subito avviando `costruzione\app\Calam.exe`.
- `-UvVersione 0.13.10`: la versione di uv da includere (deve conoscere `--torch-backend` e `--excludes`).
- `-FfmpegRamo n9.1`: un ramo preciso di ffmpeg invece del più recente.

Per rifare l'icona: `powershell -ExecutionPolicy Bypass -File installer\crea-icona.ps1` (usa Microsoft Edge per
disegnare l'SVG, niente da scaricare).

## Cosa fa l'installer

- Copia in `%LOCALAPPDATA%\Programs\Calam`: `Calam.exe`, `uv\uv.exe`, `ffmpeg\` (ffmpeg.exe, ffprobe.exe e le loro
  librerie), `pacchetti\calam-<versione>-py3-none-any.whl`, i due file `escludi-*.txt`, licenza e crediti.
- Mette Calam nel menu Start e, se lo si sceglie, sul desktop. Italiano o inglese secondo la lingua di Windows.
- Se la casella è spuntata (lo è di base), mette `comandi\` nel PATH dell'utente: `comandi\calam.cmd` avvia
  `ambiente\Scripts\calam.exe` con ffmpeg nel PATH, così `calam` funziona in ogni terminale nuovo (e per Claude Code,
  Codex e simili). Prima del primo avvio dice di aprire Calam una volta. La disinstallazione, o un aggiornamento con
  la casella tolta, toglie la voce dal PATH.
- Se la casella è spuntata (lo è di base), aggiunge «Trascrivi con Calam» al tasto destro di Esplora file, in
  `HKCU\Software\Classes`, per le estensioni di `audio.ESTENSIONI` e per le cartelle (su Windows 11 sotto «Mostra
  altre opzioni»). `Calam.exe` passa i file a `calam-finestra`; se Calam è già aperto, i file vanno nella sua coda
  (`interfaccia/unica.py`: una finestra sola). La disinstallazione, o un aggiornamento con la casella tolta, toglie
  la voce.
- Se Calam è aperto, chiede di chiuderlo (anche per gli aggiornamenti, che si installano sopra la versione vecchia).
- Disinstallazione dalle App di Windows: toglie il programma, l'ambiente Python, Python e i file scaricati da uv;
  poi chiede se cancellare anche `%USERPROFILE%\.calam` (modelli, impostazioni, dati della finestra). La risposta
  predefinita è tenerli: i modelli pesano diversi GB. I modelli spostati in un'altra cartella dalle impostazioni
  di Calam restano comunque dove sono.

## Cosa fa `Calam.exe`

È un programma a finestre (C#, niente console nera), scritto per il .NET Framework che Windows ha già.

**Primo avvio.**

1. Riconosce la scheda video con `nvidia-smi`, come `src/calam/pc.py`: la scheda NVIDIA con più memoria.
   Usa PyTorch per la scheda video (`cu128`) se ha almeno 6 GB (come `MEMORIA_PER_COHERE_MB`), un driver dalla 528
   in su (CUDA 12) e capacità di calcolo almeno 7.5 (da Turing, RTX 20, in poi: PyTorch per CUDA 12.8 non
   comprende più le schede più vecchie). Altrimenti PyTorch per il processore (`cpu`).
2. Mostra una finestra che dice cosa ha trovato, cosa scaricherà e quanto pesa, e chiede conferma. Con la scheda
   video si può scegliere comunque «solo il processore». Controlla anche lo spazio libero sul disco.
3. Con uv, mostrando i passi, le righe di uv e il tempo passato:
   - `uv python install 3.13 --no-bin --no-registry` (Python dentro la cartella del programma, niente voci nel
     registro di Windows né collegamenti fuori);
   - `uv venv ambiente --python 3.13 --allow-existing`;
   - `uv pip install calam-….whl --torch-backend cu128|cpu --excludes escludi-….txt --reinstall-package calam`;
   - un controllo: `import calam, calam.interfaccia, torch, webview` e se PyTorch vede la scheda video.
4. Scrive `ambiente\calam-pronto.txt`, cancella i file scaricati da uv (`uv cache clean`) e apre Calam.

Le variabili per uv: `UV_PYTHON_INSTALL_DIR=<programma>\python`, `UV_CACHE_DIR=<programma>\scaricati`,
`UV_NO_CONFIG=1` (niente `uv.toml` dell'utente), `UV_PYTHON_PREFERENCE=only-managed` (al posto di `--managed-python`, che uv non accetta insieme), `UV_HTTP_TIMEOUT=300`.
Così tutto resta nella cartella del programma e la disinstallazione lo toglie.

**ONNX Runtime.** In `pyproject.toml` l'esclusione di `onnxruntime` sta in `[tool.uv] override-dependencies`, che
vale solo per `uv sync` nel repository: installando il wheel non c'è. L'installer usa `--excludes`:
con la scheda video toglie `onnxruntime` (resta `onnxruntime-gpu`, come nel repository); con il processore toglie
`onnxruntime-gpu` (circa 250 MB inutili senza CUDA) e resta `onnxruntime`, che chiede già faster-whisper.
`parakeet.py` sul processore usa solo `CPUExecutionProvider`, che c'è in tutti e due.

**Interruzioni e errori.** Se la finestra si chiude, manca la rete o uv sbaglia, la finestra dice cosa è successo e
offre «Riprova» e «Apri il registro» (`<programma>\preparazione.log`). Rilanciando Calam la preparazione riparte:
la scelta resta in `scelta.txt` e uv riusa quello che aveva già scaricato in `scaricati\`.

**Avvii successivi.** Se `ambiente\calam-pronto.txt` nomina il wheel presente, apre subito
`ambiente\Scripts\calam-finestra.exe` (lo script `calam-finestra` di `pyproject.toml`, senza console), con
`<programma>\ffmpeg` in testa al PATH del processo: `audio.py` trova così ffmpeg e ffprobe con `shutil.which`.
Non usa `pythonw -m calam`: sotto pythonw `sys.stdout` è `None` e `cli.main` lo riconfigura.

**Aggiornamenti.** Un installer nuovo mette un wheel nuovo: al primo avvio `Calam.exe` lo installa nell'ambiente
che c'è già, senza fare domande (scarica solo quello che è cambiato).

**Rifare la scelta.** `Calam.exe --prepara-di-nuovo` ripete la domanda (per esempio dopo aver aggiornato il driver
NVIDIA o cambiato scheda video).

## ffmpeg: fonte e licenza

Fonte: le build Windows di [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds), il file
`ffmpeg-n<versione>-latest-win64-lgpl-shared-<versione>.zip` dell'ultima versione stabile, controllato con
`checksums.sha256` dello stesso rilascio.

Perché questa: la variante **LGPL** contiene tutto quello che serve a Calam (decodificare audio e video) ed è
compatibile con la GPL-3.0 di Calam; la variante **shared** mette il codice comune in librerie usate da ffmpeg.exe e
ffprobe.exe insieme, quindi pesa molto meno di due programmi statici (le build «essentials» di gyan.dev sono GPL e
statiche: decine di MB per ciascun programma). `costruisci.ps1` rifiuta una build che contiene `--enable-gpl`.

Cosa va fatto per la licenza LGPL 2.1 o successiva:

- nella cartella installata ci sono `ffmpeg\LICENSE-ffmpeg.txt` (dallo zip) e `ffmpeg\LEGGIMI-ffmpeg.txt` con il
  nome del file e la versione esatta;
- il codice sorgente della stessa versione deve essere raggiungibile: la versione (per esempio
  `n9.1-3-g1234abcd`) indica il commit di <https://github.com/FFmpeg/FFmpeg>; per stare tranquilli conviene
  allegare alla Release di GitHub anche l'archivio dei sorgenti di quel commit;
- nei crediti (README e finestra «Informazioni», quando ci sarà):

  > Calam usa FFmpeg (https://ffmpeg.org) con licenza LGPL 2.1 o successiva, nella build di BtbN
  > (https://github.com/BtbN/FFmpeg-Builds). FFmpeg is a trademark of Fabrice Bellard, originator of the FFmpeg project.

Anche uv va citato: licenza MIT oppure Apache-2.0, di Astral (<https://github.com/astral-sh/uv>). Tutto è già
in `crediti.txt`.

## Cosa resta da provare a mano

Provato il 12/12/2026 sul PC di prova (RTX 4060):

- [x] `costruisci.ps1 -SoloCartella` con internet vero: uv 0.13.10 e ffmpeg n9.1 LGPL scaricati, impronte
      controllate, Calam.exe compilato con l'icona, cartella di 187 MB.
- [x] Calam.exe si apre con la domanda giusta per la scheda video (2,8 GB da scaricare, 6 GB sul disco). La casella
      «Usa solo il processore» era tagliata: ora la spiegazione sta in una riga sua e le misure seguono il carattere.

- [x] Installer con Inno Setup 6.7.3 (54 MB), installazione silenziosa per l'utente, voce nel menu Start e nelle App
      di Windows, reinstallazione sopra la versione già installata.
- [x] Primo avvio vero con la scheda video: circa un minuto e mezzo con una connessione veloce, «torch … cuda True»,
      4,8 GB sul disco (ambiente 4,76 GB, Python 0,06 GB; la stima era 6, ora 5). Corretto un errore che lo fermava:
      `--managed-python` insieme a `UV_PYTHON_PREFERENCE` fa rifiutare il comando a uv.

Resta da provare:

- [ ] La compilazione con ISCC e l'installer: lingue, icona, menu Start, desktop, voce nelle App di Windows.
- [ ] Il primo avvio vero su un PC con scheda NVIDIA e su uno senza: tempi, la riga «torch … cuda True/False» nel
      registro, il controllo dello spazio, e i **pesi** mostrati nella finestra. Sono stime in `Pesi` dentro
      `avvio\Calam.cs` (con la scheda video circa 2,8 GB da scaricare e 6 GB sul disco, perché PyTorch installato ne
      occupa 4; con il processore circa 400 MB e 1,5 GB): vanno corretti con i numeri veri (dimensione della
      cartella `scaricati\` prima della pulizia e di `ambiente\` e `python\` dopo).
- [ ] Un'interruzione a metà (staccare la rete o chiudere la finestra) e la ripresa rilanciando Calam.
- [ ] Una scheda NVIDIA con meno di 6 GB o vecchia (GTX 10): deve proporre il processore.
- [ ] Un aggiornamento: installare una versione nuova sopra la vecchia con l'ambiente già pronto.
- [ ] La disinstallazione: che tolga `ambiente`, `python` e `scaricati`, la domanda su `.calam`, e cosa succede
      se Calam è aperto.
- [ ] L'avviso di SmartScreen sull'installer scaricato da GitHub.
- [ ] L'icona della finestra di Calam: la finestra è di `pythonw.exe`, quindi nella barra delle applicazioni
      potrebbe comparire l'icona di Python invece di quella di Calam (si sistema nell'interfaccia, non qui).

## Testo per il README: l'avviso di Windows

> ### «Windows ha protetto il PC»
>
> L'installer di Calam non ha una firma digitale (costa diverse centinaia di euro l'anno e Calam è gratuito), quindi
> la prima volta Windows SmartScreen potrebbe mostrare l'avviso «Windows ha protetto il PC». Per installare Calam
> premi **Ulteriori informazioni** e poi **Esegui comunque**.
>
> Il programma è lo stesso che trovi nelle Release di questa pagina, costruito dal codice del repository con
> `installer/costruisci.ps1`. Se vuoi controllare il file, confronta la sua impronta SHA-256
> (`Get-FileHash Calam-<versione>-installa.exe` in PowerShell) con quella scritta nella Release.
>
> Al primo avvio Calam scarica Python e i componenti per il tuo PC: circa 2,8 GB con una scheda video NVIDIA,
> circa 400 MB senza. Te lo dice prima e aspetta la tua conferma.
