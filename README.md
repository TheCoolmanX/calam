# Calam

Trascrizione locale di lezioni e riunioni lunghe, per Windows. Lavora sulla scheda video quando c'è, sceglie il
modello migliore per ogni lingua e non manda niente su internet.

> Stato: motore da riga di comando completo e prima finestra (versione 0.1). L'app per tutti arriva con la 1.0.
> Le decisioni di progetto sono in [docs/progetto.md](docs/progetto.md).

## Cosa fa oggi

- Trascrive file audio e video (mp3, m4a, wav, mp4, mkv, …), uno alla volta, anche intere cartelle.
- Riconosce la lingua ascoltando inizio, metà e fine del file; se non è chiara la chiede.
- Usa **Cohere Transcribe 2.0** per le sue 14 lingue (italiano, inglese, francese, tedesco, spagnolo, portoghese,
  greco, olandese, polacco, cinese, giapponese, coreano, vietnamita, arabo) e **Whisper** per le altre (circa 100).
  Senza scheda video usa Whisper, o **Parakeet** compresso nel profilo Veloce.
- Salva accanto all'audio, con lo stesso nome, il testo semplice (`lezione.txt`), il testo con un orario per ogni
  blocco di parlato (`lezione - orari.txt`) e i sottotitoli (`lezione.srt`). Se un file esiste già: `lezione (2).txt`.
- Si adatta alla memoria libera della scheda video; se un file è rovinato lo segnala e passa al successivo.
- Gestisce i modelli: dice quali servono al tuo PC, li scarica (un download interrotto riparte da dove era), li
  verifica, li cancella. Quelli già scaricati da Buzz o nella cache di Hugging Face li sposta dentro Calam senza
  riscaricarli.

Su una RTX 4060 (8 GB) con Cohere un'ora di audio si trascrive in meno di un minuto, orari compresi
(una lezione di 2h33 in 1 minuto e 40 secondi). Tre profili, Veloce, Equilibrato e Preciso, scelgono i modelli:

| Un'ora di audio | Con scheda video | Senza |
|---|---|---|
| Preciso (predefinito con la scheda video) | circa 1 minuto (6 per le lingue che Cohere non conosce) | circa 20 minuti |
| Equilibrato (predefinito senza) | circa 1 minuto (2) | circa 9 minuti |
| Veloce | circa 1 minuto (2) | circa 5 minuti, meno preciso |

## Uso

La finestra si apre con `calam` (o `calam finestra`): si trascinano dentro audio, video o cartelle e si preme
Trascrivi. In alto la coda con l'ora in cui finisce e una linea del tempo, sotto i file, a destra il testo.
Modalità Facile o Esperto (che mostra anche modello e probabilità della lingua), tema chiaro o scuro.

Dalla riga di comando:

```
calam trascrivi "C:\Registrazioni\lezione.mp4"
calam trascrivi "C:\Registrazioni"                 # tutti i file della cartella
calam trascrivi lezione.mp4 --formati txt,orari,srt  # testo, testo con orari, sottotitoli
calam trascrivi lezione.mp4 --lingua en            # lingua scelta, niente riconoscimento
calam trascrivi lezione.mp4 --profilo veloce       # veloce, equilibrato o preciso (calam pc mostra i tempi)
calam trascrivi lezione.mp4 --modello whisper      # Whisper anche per le lingue di Cohere
calam trascrivi lezione.mp4 --cpu                  # solo processore, come su un PC senza scheda video
calam trascrivi lezione.mp4 --parola-per-parola    # tiene esitazioni e ripetizioni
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

## Requisiti (per ora)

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

## Modelli e licenze

- Calam: [GPL-3.0](LICENSE).
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0): Apache-2.0.
- [Whisper](https://github.com/openai/whisper) (via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)): MIT.
- Caratteri inclusi nella finestra, licenza [SIL Open Font License 1.1](src/calam/interfaccia/caratteri):
  [IM Fell English](https://fonts.google.com/specimen/IM+Fell+English) di Igino Marini (titoli) e
  [Atkinson Hyperlegible Next](https://fonts.google.com/specimen/Atkinson+Hyperlegible+Next) del Braille Institute
  (testo). La finestra usa [pywebview](https://pywebview.flowrl.com) (BSD-3-Clause).
- [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) di NVIDIA: CC-BY-4.0. Versione ONNX
  compressa di [istupakov](https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx), con
  [onnx-asr](https://github.com/istupakov/onnx-asr) (MIT).
