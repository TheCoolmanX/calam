[Italiano](README.md) · **English**

<p align="center">
  <img src="docs/immagini/en-intestazione.png" width="100%" alt="Calam. On the left the logo, four audio bars and the nib of a reed pen, and the name. Below: Turns long lectures and meetings into text. On your Windows PC. Open source. Nothing goes online. On the right a sheet with the waveform of a meeting, inked up to the pen nib, and the transcribed sentence underneath.">
</p>

<p align="center">
  Calam records and transcribes lectures and meetings, even hours long, right on your Windows PC.<br>
  It uses the graphics card when there is one, picks the best model for each language and sends nothing online.
</p>

<p align="center">
  <a href="https://github.com/TheCoolmanX/calam/releases/latest"><img src="docs/immagini/en-scarica.png" width="350" alt="Download for Windows (Windows 10 and 11, free)"></a>
</p>

> [!NOTE]
> **Version 0.6.0, preview.** The window already has every screen planned for 1.0 (welcome, queue, recordings, models,
> settings, Italian and English). Transcription has been tested thoroughly on a PC with an NVIDIA graphics card; on a
> PC without one it is being tested, and it has not yet been tried with small graphics cards. Recording is new: make a
> short test before an important lecture. If something goes wrong, please open an
> [issue](https://github.com/TheCoolmanX/calam/issues). Settings has a **test report** (times, speeds and errors,
> never audio, transcripts or file names) to save and send by hand, or to send by itself if you turn it on. Version 1.0 is planned for the end of February
> 2027.

<p align="center">
  <img src="docs/immagini/en-coda.png" width="100%" alt="The Queue screen while Calam transcribes. At the top the time it will be done and a summary: 5 files, 5 hours 24 minutes of audio. Below, the timeline of the files and the waveform of the current file, inked up to the pen nib at 62 percent. Then the What to save choices and the table of files with language, length and status: one done, one in progress, two waiting, one that cannot be opened. On the right the text being written, with the time of each paragraph.">
</p>

## How it works

<p align="center">
  <img src="docs/immagini/en-come-funziona.png" width="100%" alt="How it works, in three steps. One: drop in audio, video or whole folders, or record with Calam; they wait in a queue. Two: Calam writes in any of its languages; the model finds the language on its own, and Calam measures how sure it was: under the waveform two marked stretches, with the warning Hard audio: check 21:00 and 52:00. Three: the text is next to the audio, with the same name, plus timestamps and subtitles if you want them; nothing is overwritten.">
</p>

## New in 0.6

- **Recordings.** Record a lecture or a meeting from the microphone, or from the microphone and the PC audio together
  (Teams, Zoom, an online lecture). When you stop, Calam transcribes it on its own.
- **Review the text in Calam.** Search and replace a word, correct a paragraph, listen again from any point, jump to the
  unsure passages. Calam rewrites the text, the timestamps and the subtitles.
- **"Transcribe with Calam" in the right-click menu** of File Explorer, for audio, video and folders.
- **Less memory and a faster start.** Preparing one hour of audio for Cohere takes about 0.9 GB of the PC's memory
  instead of almost 4, with the same text.
- The PC does not go to sleep while Calam works, incomplete files are flagged and the app moves more smoothly.

Every version is in the [Releases](https://github.com/TheCoolmanX/calam/releases).

## Recording

<p align="center">
  <img src="docs/immagini/en-registrazioni.png" width="100%" alt="The Recordings screen while Calam records. On the left the recorder: Recording, microphone and PC audio, the time 45:17, the waveform of the voice, the levels of the microphone and of the PC audio, the buttons Pause and Stop and transcribe. On the right the list Recorded with Calam: six recordings with date, length and status (recording, transcribed, transcribing at 42 percent, in the queue) and the buttons to open the text, listen and open the folder.">
</p>

- Choose what to record: **the microphone**, or **the microphone and the PC audio** together. It works better with
  headphones, because with speakers the microphone also picks up the PC audio.
- The microphone turns on only when you record or press "Test", which shows whether it hears you without recording.
- While recording you see the time, the waveform and the levels, and you can pause. The time stays visible at the top
  from every screen.
- When you press "Stop and transcribe", the recording joins the queue and is transcribed on its own. It stays in the
  "Recorded with Calam" list, where you can open its text again at any time.
- The audio is saved in `Documents\Calam\Registrazioni` (you can change it) while you record: if Calam closes
  suddenly, it recovers it at the next start. There is no length limit. If your Documents folder syncs with OneDrive, so
  do the recordings: to keep them only on the PC choose another folder.

Before recording other people, let them know.

## Reviewing the text

<p align="center">
  <img src="docs/immagini/en-testo.png" width="100%" alt="The Text panel, enlarged, with a transcribed lecture. At the top the buttons Search and Correct and the note 2 unsure passages, with arrows to reach them. The search shows Ferrari, 1 of 3, with Replace with. In the text the words found are highlighted; the paragraph at 3:40 is playing and highlighted, with the player below it: pause, position, length and speed. An unsure passage is marked in yellow.">
</p>

- **Unsure passages**: the points where the model was not very sure are highlighted, with arrows to go from one to the
  next.
- **Listen from here**: the time of each paragraph starts the audio from there, with pause and speed.
- **Search** (Ctrl+F) and replace, once or everywhere: handy for a name misspelled through a whole lecture.
- **Correct**: click a paragraph, rewrite it and save, and there is an undo. The saved text, timestamps and subtitles
  change together.

You can correct files transcribed from 0.5 onwards; older ones can be searched and listened to.

## What it does

- Transcribes audio and video files (mp3, m4a, wav, mp4, mkv, …), one at a time, whole folders too.
- Finds the language on its own, while it transcribes. If needed, you choose it for each file.
- Uses **Cohere Transcribe 2.0** for its 14 languages (Italian, English, French, German, Spanish, Portuguese,
  Greek, Dutch, Polish, Chinese, Japanese, Korean, Vietnamese, Arabic) and **Whisper** for the others (about 100).
  Without a graphics card it uses **Cohere nano** (the small version) for the same 14 languages, or the full Cohere
  if you choose "The most accurate" and the PC has at least 16 GB of memory.
- Saves next to the audio, with the same name, the plain text (`lecture.txt`) and, if you turn them on, the text with a
  timestamp for each block of speech (`lecture - orari.txt`) and subtitles (`lecture.srt`). If a file already exists it
  writes `lecture (2).txt`.
- **Tells who is speaking** (if you turn it on): up to four people, with the name in front of
  what they say ("Speaker 1: …") in the text, the timestamps and the subtitles. Then you give the real names, merge
  two speakers who are the same person (for example someone who switched microphone halfway) and fix by hand who says
  a paragraph when the recognition gets it wrong (it happens with two voices on the phone): Calam rewrites the
  files. It uses NVIDIA's Sortformer (471 MB): for an hour of meeting about 10 seconds with the graphics card, a minute
  and a half on the processor.
- Adapts to the free memory on the graphics card. If a file is damaged, it says so and moves on to the next; if
  it is incomplete, it transcribes what is there and tells you.
- Manages the models: tells you which ones your PC needs, downloads them (an interrupted download resumes), checks
  and deletes them. Models already downloaded by Buzz or in the Hugging Face cache are moved into Calam without
  downloading them again.

<p align="center">
  <img src="docs/immagini/en-persone.png" width="100%" alt="The Queue with Who speaks. Above the table of files the row What to save: Times, Subtitles, Who speaks (on) and the Clean text switch (on). On the right the speakers panel of a meeting: the third speaker is called Sara and speaks 2 minutes, with her first sentence to recognise her and the choice Same person as; below, the button Save and rewrite the files. Then Who says what: each paragraph with its time and a drop-down with the name of who says it, Marta or Luca, to change if the recognition got it wrong.">
</p>

## What sets it apart

- **No endless repetitions.** Models that write one word at a time sometimes get stuck and repeat the same word
  dozens of times (in one test lecture, "acidic" 75 times in a row). Calam notices, redoes that piece while
  forbidding the model to repeat itself, and removes whatever is left, for every model. A speaker's real
  repetitions ("no, no, no") stay.
- **The right model for each file.** The model detects the language of each file by itself, and Calam uses the most
  accurate one for your PC: graphics card, memory, models already downloaded. Models for other languages are
  downloaded only when needed.
- **It tells you where to check.** Calam measures how sure the model was of each word. If the audio is hard it
  points out the minutes to listen to again and marks the unsure passages in the text; if the transcription looks wrong, for example because the language is
  not one of Cohere's, it says so and suggests choosing the language or another model.
- **Times and scores from your PC, not a lab.** Each model shows accuracy, speed and size. Speed starts as an
  estimate and becomes the one measured on your computer after the first transcription.
- **Safe updates.** With one click Calam downloads the new version, checks the file's fingerprint (SHA-256) before
  installing it and reopens. Never while it is transcribing.
- **A test report with no secrets.** If something goes wrong, the report holds times, speeds and errors, never audio,
  text or file names, and you send it yourself.

## Three promises

<p align="center">
  <img src="docs/immagini/en-promesse.png" width="100%" alt="Three promises, none traded away for the others. One, private and reliable: no account, your audio and texts never leave your PC, telemetry runs only if you turn it on. Two, the most accurate: the best model for each language. Three, very fast: with an NVIDIA graphics card one hour of audio in about a minute. The chart shows the time for one hour of audio: about 1 minute with a graphics card, always with the best model; with the processor only about 5 minutes with The fastest and 12 with The most accurate.">
</p>

On an RTX 4060 (8 GB) with Cohere, one hour of audio is transcribed in under a minute, timestamps included (a
2h33 lecture in 1 minute 40 seconds). With a graphics card Calam always uses the best model; without one, you
choose between the fastest and the most accurate:

| One hour of audio | Time |
|---|---|
| With a graphics card: Cohere | about 1 minute (6 for languages Cohere does not know, with Whisper Large V3) |
| Without, the fastest (default): Cohere nano | about 5 minutes |
| Without, the most accurate: Cohere, with at least 16 GB of memory | about 12 minutes |

Without a graphics card the European languages Cohere does not know go to Parakeet, all the others to Whisper Turbo
(about 15 minutes).

These were measured on one PC. On yours the times will differ: after the first transcription Calam corrects them
with the real speed of your PC. "Without" also applies to PCs with an AMD Radeon or Intel graphics card: for now
Calam only uses NVIDIA cards and works on the processor on the others.

## Screens

<p align="center">
  <img src="docs/immagini/en-modelli.png" width="49%" alt="The Models screen on a PC without a graphics card, How to transcribe: two choices, The fastest (recommended, about 5 minutes for one hour of audio, ready) and The most accurate (about 12 minutes, 4.3 GB to download), each with a line on what changes and quality and speed ratings.">
  <img src="docs/immagini/en-scuro.png" width="49%" alt="The Queue in the dark theme and in Expert mode: dark wood background, paper-coloured text. Four files done: one without warnings, one with the warning Hard audio, one with Maybe another language, which you redo by choosing the language in its row, and one with Incomplete file. A video without audio has failed. The table also shows the model. On the right the text, with two unsure passages highlighted.">
</p>

- **Queue**: when it will be done, a timeline, the waveform of the current file and, on the right, the text as it is
  written. Pause, cancel a file, drag rows to reorder, choose the language of a file. Above the files, "What to
  save": timestamps, subtitles, who speaks and clean text (off, it writes word for word). The text is always saved. If a text needs checking, its row says so. If you close Calam the queue
  stays. A Windows notification arrives when the queue is done.
- **Recordings**: the recorder and the list of what you recorded with Calam.
- **Models**: how Calam transcribes on this PC (without a graphics card, the fastest or the most accurate), with the
  time for one hour of audio. In
  Expert also the single models: size, purpose; download, check, delete, move in models from other programs.
- **Settings**: profile, clean text or word for word, who is speaking, what to save (text, text with timestamps, subtitles) and
  where, notifications, light or dark theme, Italian or English, update check.
- **Scores** (in Expert): accuracy, speed and size for each model, worked out for your PC; the speed becomes the
  real one after the first transcription.

**Simple and Expert.** A switch at the top changes how much you see; the layout stays the same. Simple shows the
essentials and Calam chooses for you. Expert adds the model for each file, the share of uncertain words, the single
models and more settings. In Expert you can also add a Whisper model from Hugging Face.

## Installing

The Windows installer (`Calam-<version>-installa.exe`, about 55 MB) is in the
[Releases](https://github.com/TheCoolmanX/calam/releases/latest). It installs Calam for the current user, without
administrator rights. Two boxes are already ticked:

- **"Transcribe with Calam" in the right-click menu** of File Explorer (on Windows 11 under "Show more options");
- **the `calam` command in the terminal**, for the [command line](#command-line) and for
  [AI assistants](#ai-ready-claude-chatgpt-codex).

Then:

1. **First launch.** Calam downloads its transcription engine, once: about 2.8 GB with an NVIDIA graphics card
   (5 GB on disk), about 400 MB without. It tells you first and waits for your OK. On the test PCs it took under a
   minute and a half.
2. **Welcome.** Tick the languages you transcribe and, without a graphics card, pick the fastest or the most
   accurate, with the time for one hour of audio on your PC. Calam downloads the transcription model, and from then
   on no internet is needed.

It uninstalls from Windows Apps. The Release installer is built by GitHub Actions from this repository's source
([the workflow](.github/workflows/installer.yml)). Test versions (pre-releases, e.g. 0.6.0b3) are offered by the
Update button only to those who turn on Settings › Calam › "Test versions" (Expert). How to build the installer (in Italian): [installer/LEGGIMI.md](installer/LEGGIMI.md).

### "Windows protected your PC"

The installer has no digital signature yet, so the first time
Windows SmartScreen may show "Windows protected your PC". To install, click **More info** and then **Run anyway**.
To check the file, compare its SHA-256 hash (`Get-FileHash Calam-<version>-installa.exe` in PowerShell) with the
one written in the Release.

On some Windows 11 PCs **Smart App Control** is on: it blocks unsigned programs and gives no choice. While it is on,
Calam cannot be installed there.

## AI ready: Claude, ChatGPT, Codex

AI assistants that work on your PC can transcribe with Calam: **Claude Code** (also in the Claude app), OpenAI's
**Codex** (app, terminal or editor), **Cursor**, **Gemini CLI** and the others that use the terminal. Calam works
locally for them too: the assistant gets the text, never the audio.

You need 0.4.1 or later, with the "calam command in the terminal" box left ticked in the installer, and Calam opened
at least once. Then copy this into the assistant's instructions (`CLAUDE.md` for Claude Code, `AGENTS.md` for Codex)
or send it in the chat:

```text
Calam is installed on my PC and transcribes audio and video locally. From now on, when something needs
transcribing, use Calam from the terminal: calam trascrivi "<file or folder>"
The text is saved next to the file, with the same name (.txt). For timestamps and subtitles add
--formati txt,orari,srt; for a meeting add --chi-parla. Other options: calam trascrivi --help
```

The Claude or ChatGPT chat in the browser cannot start programs on your PC: you need an assistant that works on the
computer, like the ones above.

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

## Running from the source

- Windows 10 or 11, Python 3.12 or newer, [ffmpeg](https://ffmpeg.org) in the PATH.
- An NVIDIA graphics card with at least 6 GB for Cohere (without one it runs on the processor, much more slowly).
- Internet only to download the models (from Hugging Face). Calam keeps them in `%USERPROFILE%\.calam\models`, or
  in the folder set with `calam modelli cartella`; if some are missing it also looks in the Hugging Face and Buzz
  caches.

```
uv venv --python 3.13
uv pip install -e .
python -m unittest discover -s tests -t .
```

The tests use no personal recordings, only sounds generated on the spot. The images on this page are HTML pages in
[docs/immagini/sorgenti](docs/immagini/sorgenti), shot with Chrome: `sh docs/immagini/sorgenti/scatta.sh` remakes them all.

## Privacy

Calam sends nobody your audio, your recordings, your texts or your file names, and asks for no account. It goes online only to:

- **check for a new version**, at start-up, asking GitHub for the latest Release (with no data of yours). It can be
  turned off in Settings › Calam › "Check by itself at startup" (Expert);
- **download what you ask for**: the components at first start (Python and PyTorch, from PyPI and pytorch.org), the
  models (from Hugging Face) and the updates (from GitHub), always after you confirm;
- **send telemetry, only if you turn it on** (until 1.0; it is off by default, and Calam asks you at the start). It sends the
  test report (times, speeds, models and errors) and a short description of the PC (Windows, processor, memory,
  graphics card), with a random number instead of your name. "See what it sends" shows the real lines before you
  say yes. They go to a Calam service ([the code](servizio/telemetria)) that does not keep the IP address. Turn it
  off in Settings › Testing › "Send the report by itself", and turning it off deletes the number.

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
