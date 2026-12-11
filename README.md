# Calam

Trascrizione locale di lezioni e riunioni lunghe, per Windows. Lavora sulla scheda video quando c'è, sceglie il
modello migliore per ogni lingua e non manda niente su internet.

> Stato: primo motore da riga di comando (versione 0.1). L'app con la finestra arriva con la versione 1.0.
> Le decisioni di progetto sono in [docs/progetto.md](docs/progetto.md).

## Cosa fa oggi

- Trascrive file audio e video (mp3, m4a, wav, mp4, mkv, …), uno alla volta, anche intere cartelle.
- Riconosce la lingua ascoltando inizio, metà e fine del file; se non è chiara la chiede.
- Usa **Cohere Transcribe 2.0** per le sue 14 lingue (italiano, inglese, francese, tedesco, spagnolo, portoghese,
  greco, olandese, polacco, cinese, giapponese, coreano, vietnamita, arabo).
- Salva il testo accanto all'audio con lo stesso nome (`lezione.txt`, oppure `lezione (2).txt` se esiste già).
- Si adatta alla memoria libera della scheda video; se un file è rovinato lo segnala e passa al successivo.

Su una RTX 4060 (8 GB) un'ora di audio si trascrive in circa un minuto.

## Uso

```
calam trascrivi "C:\Registrazioni\lezione.mp4"
calam trascrivi "C:\Registrazioni"                 # tutti i file della cartella
calam trascrivi lezione.mp4 --lingua en            # lingua scelta, niente riconoscimento
calam trascrivi lezione.mp4 --parola-per-parola    # tiene esitazioni e ripetizioni
calam trascrivi lezione.mp4 --intestazione         # modello, lingua, data e ora in cima al testo
calam lingua "C:\Registrazioni"                    # dice solo la lingua di ogni file
```

Senza installazione: `python -m calam …` dalla cartella `src`.

## Requisiti (per ora)

- Windows 10 o 11, Python 3.12 o più recente, [ffmpeg](https://ffmpeg.org) nel PATH.
- Scheda video NVIDIA con almeno 6 GB per Cohere (senza, funziona sul processore ma molto più lentamente).
- I modelli devono essere già sul disco: Calam li cerca nella sua cartella (`%USERPROFILE%\.calam\models`), nella
  cache di Hugging Face e in quella di Buzz. Il gestore dei modelli, che li scarica, arriva con la versione 1.0.

## Sviluppo

```
uv venv --python 3.13
uv pip install -e .
python -m unittest discover -s tests -t .
```

I test non usano registrazioni personali: solo suoni generati al momento.

## Modelli e licenze

- Calam: [GPL-3.0](LICENSE).
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0): Apache-2.0.
- [Whisper](https://github.com/openai/whisper) (via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)): MIT.
