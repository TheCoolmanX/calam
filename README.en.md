[Italiano](README.md) · **English**

<p align="center">
  <img src="docs/immagini/en-intestazione.png" width="100%" alt="Calam. On the left the logo, four audio bars and the nib of a reed pen, and the name. Below: Turns long lectures and meetings into text. On your Windows PC. Open source. Nothing goes online. On the right a sheet with the waveform of a meeting, inked up to the pen nib, and the transcribed sentence underneath.">
</p>

<p align="center">
  <b>Local recording and transcription of lectures and meetings, on Windows.</b><br>
  Free and open source. No account, no subscription.
</p>

<p align="center">
  <a href="https://github.com/TheCoolmanX/calam/releases/latest"><img src="docs/immagini/en-scarica.png" width="350" alt="Download for Windows (Windows 10 and 11, free)"></a>
</p>

<p align="center">
  <a href="#installation">Installation</a> ·
  <a href="#performance">Performance</a> ·
  <a href="#languages-and-models">Languages and models</a> ·
  <a href="#privacy-and-telemetry">Privacy</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#development">Development</a>
</p>

<p align="center">
  <img src="docs/immagini/en-coda.png" width="100%" alt="The Queue screen while Calam transcribes. At the top the time it will be done and a summary: 5 files, 5 hours 24 minutes of audio. Below, the timeline of the files and the waveform of the current file, inked up to the pen nib at 62 percent. Then the What to save choices and the table of files with language, length and status: one done, one in progress, two waiting, one that cannot be opened. On the right the text being written, with the time of each paragraph.">
</p>

> [!NOTE]
> **Project status: preview (0.6.0).** Version 1.0 is planned for the end of February 2027. Recording was added in 0.6:
> make a short test before using it for an important lecture.

## Features

- **Local transcription** of audio and video files, on an NVIDIA graphics card or on the processor.
- **Automatic model selection** based on the PC and the language, with about 100 languages supported.
- **Recording** from the microphone and the PC audio, transcribed automatically when you stop.
- **Text review**: search, correction, playback and highlighted unsure passages.
- **Speaker recognition**, up to four people.
- **Export** to plain text, text with timestamps and `.srt` subtitles.
- **File queue** with pause, reordering and resume when the app reopens.
- **Command line**, which AI assistants can use too.

## How it works

<p align="center">
  <img src="docs/immagini/en-come-funziona.png" width="100%" alt="How it works, in three steps. One: drop in audio, video or whole folders, or record with Calam; they wait in a queue. Two: Calam writes in any of its languages; the model finds the language on its own, and Calam measures how sure it was: under the waveform two marked stretches, with the warning Hard audio: check 21:00 and 52:00. Three: the text is next to the audio, with the same name, plus timestamps and subtitles if you want them; nothing is overwritten.">
</p>

1. Drop audio files, video files or whole folders into the Queue, or record with Calam.
2. Press **Transcribe**. Calam detects the language and processes one file after another.
3. Find the transcript next to the original file, with the same name.

## Installation

### Requirements

- Windows 10 or 11.
- Recommended: an NVIDIA graphics card with at least 6 GB of memory. Without one, Calam uses the processor.
- An internet connection for the first launch:

| Setup | Initial download |
|---|---|
| With an NVIDIA graphics card | about 7 GB (engine 2.8 GB, model 4.3 GB), with 10 GB free on disk |
| Processor only | about 1.3 GB (engine 0.4 GB, model 0.9 GB) |

### Steps

1. Download `Calam-<version>-installa.exe` (about 55 MB) from the [latest
   release](https://github.com/TheCoolmanX/calam/releases/latest) and run it. Administrator rights are not required.
2. On first launch, confirm the engine download, choose the languages to transcribe and download the recommended model.
3. Once setup is complete, transcription also works offline.

To uninstall Calam, use Windows Apps.

### Windows warnings

The installer has no digital signature yet, so Windows may flag it:

- **"Windows protected your PC"** (SmartScreen): click **More info**, then **Run anyway**.
- **Smart App Control** (Windows 11): blocks unsigned programs and allows no exceptions. While it is on, Calam cannot be
  installed.

<details>
<summary>File verification, installer options and updates</summary>

- **File verification.** Compare the SHA-256 hash (`Get-FileHash Calam-<version>-installa.exe` in PowerShell) with the one
  published in the [release](https://github.com/TheCoolmanX/calam/releases). The installer is built by GitHub Actions
  from this repository ([workflow](.github/workflows/installer.yml)).
- **Installer options**, on by default: the "Transcribe with Calam" entry in the right-click menu (on Windows 11 under
  "Show more options") and the `calam` command in the terminal.
- **Updates.** The Update button downloads the new version, verifies its hash and installs it. Pre-releases are offered
  only if you turn on Settings › Calam › "Test versions" (Expert mode).
- **Building the installer**: see [installer/LEGGIMI.md](installer/LEGGIMI.md) (in Italian).

</details>

## Performance

Time needed to transcribe one hour of audio:

| Setup | Model | Time |
|---|---|---|
| NVIDIA graphics card | Cohere | **about 1 minute** |
| Processor, "The fastest" profile (default) | Cohere nano | **about 5 minutes** |
| Processor, "The most accurate" profile (16 GB of RAM) | Cohere | **about 12 minutes** |

Graphics card times were measured on an RTX 4060 Laptop with 8 GB, where a lecture of 2 hours 33 minutes takes 1 minute 40
seconds. The estimates shown in the app adapt to your PC after the first transcription.

AMD and Intel graphics cards are not supported yet: on those PCs Calam uses the processor.

<p align="center">
  <img src="docs/immagini/en-promesse.png" width="100%" alt="Three promises, none traded away for the others. One, private and reliable: no account, your audio and texts never leave your PC, telemetry runs only if you turn it on. Two, the most accurate: the best model for each language. Three, very fast: with an NVIDIA graphics card one hour of audio in about a minute. The chart shows the time for one hour of audio: about 1 minute with a graphics card, always with the best model; with the processor only about 5 minutes with The fastest and 12 with The most accurate.">
</p>

## Recording

<p align="center">
  <img src="docs/immagini/en-registrazioni.png" width="100%" alt="The Recordings screen while Calam records. On the left the recorder: Recording, microphone and PC audio, the time 45:17, the waveform of the voice, the levels of the microphone and of the PC audio, the buttons Pause and Stop and transcribe. On the right the list Recorded with Calam: six recordings with date, length and status (recording, transcribed, transcribing at 42 percent, in the queue) and the buttons to open the text, listen and open the folder.">
</p>

Calam records from the microphone alone (for example a lecture in class) or from the microphone and the PC audio together
(for example a meeting on Teams or Zoom). With **"Stop and transcribe"** the recording joins the queue and is transcribed.

- When recording the PC audio too, use headphones: with speakers the microphone picks it up a second time.
- The microphone is active only while recording or testing the level ("Test" button).
- Audio is saved while recording. If the app closes unexpectedly, it recovers the recording at the next start.
- The default folder is `Documents\Calam\Registrazioni` and can be changed. If Documents syncs with OneDrive, so do the
  recordings.

Let other people know before recording them.

## Reviewing the text

<p align="center">
  <img src="docs/immagini/en-testo.png" width="100%" alt="The Text panel, enlarged, with a transcribed lecture. At the top the buttons Search and Correct and the note 2 unsure passages, with arrows to reach them. The search shows Ferrari, 1 of 3, with Replace with. In the text the words found are highlighted; the paragraph at 3:40 is playing and highlighted, with the player below it: pause, position, length and speed. An unsure passage is marked in yellow.">
</p>

- **Unsure passages**: the points where the model was not confident are highlighted and reachable with the arrows.
- **Playback**: the time of each paragraph starts the audio from that point.
- **Search and replace** (Ctrl+F), for a single match or the whole text.
- **Correction** of paragraphs: the change is applied to the text, timestamps and subtitles already saved.

Correction is available for files transcribed with version 0.5 or later.

## Speaker recognition

<p align="center">
  <img src="docs/immagini/en-persone.png" width="100%" alt="The Queue with Who speaks. Above the table of files the row What to save: Times, Subtitles, Who speaks (on) and the Clean text switch (on). On the right the speakers panel of a meeting: the third speaker is called Sara and speaks 2 minutes, with her first sentence to recognise her and the choice Same person as; below, the button Save and rewrite the files. Then Who says what: each paragraph with its time and a drop-down with the name of who says it, Marta or Luca, to change if the recognition got it wrong.">
</p>

With **"Who speaks"** on, Calam tells up to four people apart and shows who says each paragraph ("Speaker 1: …"). After the
transcription you can assign names, merge two voices of the same person and fix wrong attributions.

One hour of audio takes about 10 seconds more with a graphics card and a minute and a half more with the processor.

## Languages and models

The language is detected automatically and can be set by hand for each file. The model depends on the language and the PC:

| Languages | NVIDIA graphics card | Processor |
|---|---|---|
| Italian, English, French, German, Spanish, Portuguese, Greek, Dutch, Polish, Chinese, Japanese, Korean, Vietnamese, Arabic | Cohere Transcribe 2.0 | Cohere nano, or Cohere with "The most accurate" |
| Most other European languages | Whisper Large V3 | Parakeet |
| Other languages (about 100 in total) | Whisper Large V3 | Whisper Turbo |

For languages Cohere does not support, one hour of audio takes about 6 minutes with a graphics card and up to 15 with the
processor. Additional models are downloaded only when needed.

To make the result more reliable, Calam:

- **fixes abnormal repetitions**, a known flaw of these models, which sometimes repeat the same word dozens of times. A
  speaker's real repetitions are kept;
- **flags difficult audio**, pointing out the minutes to check, and warns you if the detected language looks wrong;
- **handles damaged files**: it moves on if a file cannot be opened and transcribes the readable part if it is incomplete.

## Output files

| File | Content |
|---|---|
| `lecture.txt` | transcript (always) |
| `lecture - orari.txt` | transcript with timestamps (optional) |
| `lecture.srt` | subtitles (optional) |

Files are saved next to the original or in a folder of your choice, and existing ones are never overwritten: if
`lecture.txt` already exists, Calam creates `lecture (2).txt`. By default hesitations and repetitions are removed from the
text; with "Clean text" off the transcript is word for word.

## Interface

<p align="center">
  <img src="docs/immagini/en-modelli.png" width="49%" alt="The Models screen on a PC without a graphics card, How to transcribe: two choices, The fastest (recommended, about 5 minutes for one hour of audio, ready) and The most accurate (about 12 minutes, 4.3 GB to download), each with a line on what changes and quality and speed ratings.">
  <img src="docs/immagini/en-scuro.png" width="49%" alt="The Queue in the dark theme and in Expert mode: dark wood background, paper-coloured text. Four files done: one without warnings, one with the warning Hard audio, one with Maybe another language, which you redo by choosing the language in its row, and one with Incomplete file. A video without audio has failed. The table also shows the model. On the right the text, with two unsure passages highlighted.">
</p>

The interface is available in Italian and English, with a light and a dark theme, and has two modes:

- **Simple** (default): shows the main features and picks the model and settings automatically.
- **Expert**: adds the choice of model for each file, the comparison between models and their management (download,
  verification, removal, import from Buzz or the Hugging Face cache, additional Whisper models).

## Privacy and telemetry

Transcription happens entirely on your PC. Audio, recordings, texts and file names are never sent.

Calam connects to the internet only for:

| Purpose | Service | When |
|---|---|---|
| Engine download | PyPI, pytorch.org | on first launch, after you confirm |
| Model download | Hugging Face | after you confirm |
| Update check and download | GitHub | check at startup (can be turned off), download after you confirm |
| Telemetry | [Calam service](servizio/telemetria) | only if you turn it on |

### Telemetry

Telemetry is **optional and off by default**. It helps find errors and improve the time estimates on different PCs. It will
be removed in version 1.0.

| Data sent | Data never sent |
|---|---|
| Calam version, settings and models used | Audio and recordings |
| Length and language of files, processing times | Transcripts |
| Errors | File names and paths |
| Windows version, processor, memory, graphics card | User name |

Data is linked to a random identifier and the IP address is not stored. On first launch Calam asks whether you want to turn
it on, and "See what it sends" shows the data before anything is sent. You can change your choice in Settings › Testing ›
"Send the report by itself": turning it off deletes the identifier and the data not sent yet.

## Troubleshooting

| Problem | Solution |
|---|---|
| Windows blocks the installation | See [Windows warnings](#windows-warnings). |
| The NVIDIA graphics card is not used | If the top right corner says "Processor", check that the card has at least 6 GB of memory, update the NVIDIA driver and restart Calam. |
| The text is wrong or in another language | Set the language in the file's row and transcribe it again. |

For other problems open an [issue](https://github.com/TheCoolmanX/calam/issues) and, if possible, attach the diagnostic
report: Settings › Testing › "Save the report" creates a text file on the Desktop. Like telemetry, it contains no audio,
transcripts or file names; it is not sent automatically, and you can read it before attaching it.

## Using Calam with AI assistants

Assistants that can use the terminal, such as **Claude Code**, **Codex**, **Cursor** and **Gemini CLI**, can transcribe with
Calam. Processing stays local: the assistant receives the text, not the audio.

Start Calam at least once, then add this text to the assistant's instructions (`CLAUDE.md` for Claude Code, `AGENTS.md` for
Codex) or paste it in the chat:

```text
Calam is installed on my PC and transcribes audio and video locally. From now on, when something needs
transcribing, use Calam from the terminal: calam trascrivi "<file or folder>"
The text is saved next to the file, with the same name (.txt). For timestamps and subtitles add
--formati txt,orari,srt; for a meeting add --chi-parla. Other options: calam trascrivi --help
```

Browser chats, such as those of Claude and ChatGPT, cannot start programs on your PC.

## Command line

The commands are in Italian.

<details>
<summary>The commands</summary>

```
calam trascrivi "C:\Registrazioni\lezione.mp4"     # transcribe a file
calam trascrivi "C:\Registrazioni"                 # every file in the folder
calam trascrivi lezione.mp4 --formati txt,orari,srt  # text, text with timestamps, subtitles
calam trascrivi lezione.mp4 --lingua en            # set the language (by default the model detects it)
calam trascrivi lezione.mp4 --profilo veloce       # without a graphics card: veloce or preciso (calam pc shows the times)
calam trascrivi lezione.mp4 --modello whisper      # Whisper for Cohere's languages too
calam trascrivi lezione.mp4 --cpu                  # processor only, as on a PC without a graphics card
calam trascrivi lezione.mp4 --parola-per-parola    # keep hesitations and repetitions
calam trascrivi riunione.mp4 --chi-parla           # who is speaking, up to 4 people: "Persona 1: …"
calam trascrivi lezione.mp4 --intestazione         # model, language, date and time at the top of the text
calam lingua "C:\Registrazioni"                    # only tell the language of each file

calam pc                                           # graphics card, memory, space and recommended models
calam modelli                                      # which models there are, where, and their size
calam modelli scarica cohere whisper-turbo         # show their size and download them
calam modelli importa                              # move in models from Buzz or Hugging Face, remove duplicates
calam modelli verifica                             # check that no file is missing or damaged
calam modelli cancella whisper-large               # free up space (download again to get it back)
calam modelli cartella "D:\Modelli"                 # move every model to another folder
```

Without installing: `python -m calam …` from the `src` folder.

</details>

## Development

Requirements: Windows 10 or 11, Python 3.12 or later, [uv](https://github.com/astral-sh/uv) and
[ffmpeg](https://ffmpeg.org) in the PATH.

```
uv venv --python 3.13
uv pip install -e .
python -m unittest discover -s tests -t .
```

<details>
<summary>Models, sample data and images</summary>

- Models are in `%USERPROFILE%\.calam\models`, or in the folder set with `calam modelli cartella`. Missing ones are also
  looked up in the Hugging Face and Buzz caches.
- Tests use only sounds generated on the spot, not real recordings.
- The interface can be opened in a browser with sample data: `src/calam/interfaccia/index.html?prova=1` (parameters:
  `schermo=modelli`, `tema=scuro`, `modalita=esperto`, `lingua=en`).
- The images on this page are generated from the HTML pages in [docs/immagini/sorgenti](docs/immagini/sorgenti) with
  `sh docs/immagini/sorgenti/scatta.sh` (requires Chrome).

</details>

The changes in each version are described in the [releases](https://github.com/TheCoolmanX/calam/releases).

## Models, licences and credits

- Calam: [GPL-3.0](LICENSE). Full installer credits in [installer/crediti.txt](installer/crediti.txt).
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0): Apache-2.0.
- [Whisper](https://github.com/openai/whisper) (via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)): MIT.
- [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) by NVIDIA: CC-BY-4.0.
- [Sortformer 4spk v2](https://huggingface.co/nvidia/diar_streaming_sortformer_4spk-v2) by NVIDIA: CC-BY-4.0. The
  code that runs it ([src/calam/sortformer.py](src/calam/sortformer.py)) is rewritten from
  [NVIDIA NeMo](https://github.com/NVIDIA/NeMo) (Apache-2.0), so Calam does not need NeMo.
- [FFmpeg](https://ffmpeg.org) reads audio and video. The installer includes an LGPL build by
  [BtbN](https://github.com/BtbN/FFmpeg-Builds); FFmpeg is a trademark of Fabrice Bellard.
- [uv](https://github.com/astral-sh/uv) by Astral (MIT or Apache-2.0) sets up Python on first launch.
- Fonts included in the window and used in the images on this page, under the
  [SIL Open Font License 1.1](src/calam/interfaccia/caratteri):
  [IM Fell English](https://fonts.google.com/specimen/IM+Fell+English) by Igino Marini (headings) and
  [Atkinson Hyperlegible Next](https://fonts.google.com/specimen/Atkinson+Hyperlegible+Next) by the Braille Institute
  (text).
- The window uses [pywebview](https://pywebview.flowrl.com) (BSD-3-Clause); recording uses
  [SoundCard](https://github.com/bastibe/SoundCard) (BSD-3-Clause).
