"""Legge audio e video con ffmpeg: 16 kHz, mono, numeri decimali da -1 a 1 (il formato che vogliono tutti i modelli)."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np

FREQUENZA = 16_000

ESTENSIONI = frozenset(
    {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac", ".wma",
     ".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}
)


SENZA_FINESTRA = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # dalla finestra di Calam: niente console nera


# Un file che dichiara più audio di quanto se ne legge è rovinato o troncato (registrazione interrotta, copia a metà):
# si avvisa quando manca almeno questo, in secondi e in parte della durata. Sotto, sono gli arrotondamenti dei
# formati (prove del 18/12: mp3 e m4a interi danno la durata giusta al centesimo, rovinati a metà ne perdono un quarto).
MANCA_SECONDI = 5.0
MANCA_PARTE = 0.02


class AudioIllegibile(Exception):
    """Il file non si apre o non contiene audio."""
    codice = "illeggibile"


class SenzaAudio(AudioIllegibile):
    """Un video che si apre ma non ha una traccia audio: non c'è niente da trascrivere."""
    codice = "senza_audio"


def programma(nome: str) -> str:
    percorso = shutil.which(nome)
    if percorso is None:
        raise AudioIllegibile(f"{nome} non è installato: serve per leggere audio e video.")
    return percorso


def durata(file: Path) -> float:
    """Durata in secondi della traccia audio, letta senza decodificare il file: quella che il file dichiara.
    Se il file è un video senza audio solleva `SenzaAudio`."""
    esito = subprocess.run(
        [programma("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration:format=duration",
         "-of", "json", str(file)],
        capture_output=True, text=True, timeout=60, creationflags=SENZA_FINESTRA,
    )
    try:
        info = json.loads(esito.stdout or "{}")
    except ValueError:
        info = {}
    tracce = info.get("streams") or []
    sonore = [t for t in tracce if t.get("codec_type") == "audio"]
    if tracce and not sonore:
        if any(t.get("codec_type") == "video" for t in tracce):
            raise SenzaAudio(f"{file.name} è un video senza audio.")
        raise AudioIllegibile(f"{file.name} non contiene audio.")
    secondi = _numero(sonore[0].get("duration")) if sonore else None
    if secondi is None:
        secondi = _numero((info.get("format") or {}).get("duration"))
    if secondi is None:
        raise AudioIllegibile(f"Non riesco a leggere {file.name}: {_motivo(esito.stderr)}")
    if secondi <= 0:
        raise AudioIllegibile(f"{file.name} non contiene audio.")
    return max(secondi, _durata_wav(file) or 0.0)


def mancano(dichiarati: float, letti: float) -> float:
    """Quanti secondi di audio il file dichiara ma non si leggono (0 se i conti tornano)."""
    differenza = dichiarati - letti
    return round(differenza, 1) if differenza > max(MANCA_SECONDI, MANCA_PARTE * dichiarati) else 0.0


def _numero(valore) -> float | None:
    try:
        return float(valore)
    except (TypeError, ValueError):
        return None


def _durata_wav(file: Path) -> float | None:
    """La durata scritta nell'intestazione di un WAV. ffprobe la accorcia alla misura del file, quindi da lui un WAV
    troncato sembra intero: l'intestazione invece dice quanto doveva essere lungo."""
    if file.suffix.lower() != ".wav":
        return None
    try:
        with file.open("rb") as f:
            if f.read(12)[8:12] != b"WAVE":
                return None
            byte_al_secondo = None
            while True:
                testa = f.read(8)
                if len(testa) < 8:
                    return None
                nome, misura = testa[:4], struct.unpack("<I", testa[4:])[0]
                if nome == b"fmt ":
                    fmt = f.read(misura)
                    byte_al_secondo = struct.unpack("<I", fmt[8:12])[0] if len(fmt) >= 12 else None
                    f.seek(misura % 2, 1)
                elif nome == b"data":
                    if not byte_al_secondo or misura in (0, 0xFFFFFFFF):  # 0 o il massimo: registrazione in corso
                        return None
                    return misura / byte_al_secondo
                else:
                    f.seek(misura + misura % 2, 1)
    except (OSError, struct.error):
        return None


def carica(file: Path, inizio: float = 0.0, lunghezza: float | None = None) -> np.ndarray:
    """Decodifica il file (o solo un tratto, da `inizio` per `lunghezza` secondi) in un array float32 a 16 kHz."""
    comando = [programma("ffmpeg"), "-v", "error", "-nostdin"]
    if inizio > 0:
        comando += ["-ss", f"{inizio:.3f}"]
    comando += ["-i", str(file)]
    if lunghezza is not None:
        comando += ["-t", f"{lunghezza:.3f}"]
    comando += ["-vn", "-ac", "1", "-ar", str(FREQUENZA), "-f", "f32le", "-"]
    if lunghezza is None:
        try:
            lunghezza = durata(file) - inizio
        except (AudioIllegibile, subprocess.SubprocessError):
            lunghezza = 0.0   # se il file è rotto lo dice ffmpeg, qui sotto
    with tempfile.TemporaryFile() as errori:   # in un file: così ffmpeg non si ferma ad aspettare che si leggano
        with subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=errori, bufsize=0,
                              creationflags=SENZA_FINESTRA) as p:
            try:
                audio = _leggi_campioni(p.stdout, int(lunghezza * FREQUENZA))
            except BaseException:
                p.kill()
                raise
        errori.seek(0)
        stderr = errori.read()
    if b"does not contain any stream" in stderr:
        raise SenzaAudio(f"{file.name} è un video senza audio.")
    if p.returncode != 0:
        raise AudioIllegibile(f"Non riesco a leggere {file.name}: {_motivo(stderr.decode('utf-8', 'replace'))}")
    if audio.size == 0:
        raise AudioIllegibile(f"{file.name} non contiene audio.")
    return audio


PEZZO = 256 * 1024   # byte per lettura: chiedendo tutto lo spazio ogni volta, Windows ci mette dieci volte tanto


def _leggi_campioni(flusso, attesi: int) -> np.ndarray:
    """I campioni float32 che arrivano da ffmpeg, scritti subito nel loro posto. Raccoglierli e poi unirli voleva il
    doppio della memoria (460 MB per un'ora di audio), e con il PC pieno la lettura falliva (22/12). `attesi` è una
    stima: se l'audio è più lungo lo spazio cresce."""
    minimo = 10 * FREQUENZA
    try:
        audio = np.empty(max(attesi, 0) + minimo, dtype=np.float32)
    except MemoryError:   # un file rovinato può dichiarare una durata assurda
        audio = np.empty(60 * minimo, dtype=np.float32)
    letti = 0   # in byte
    while True:
        if letti == audio.nbytes:
            audio = np.concatenate([audio, np.empty(max(audio.size // 4, minimo), dtype=np.float32)])
        n = flusso.readinto(memoryview(audio).cast("B")[letti:letti + PEZZO])
        if not n:
            return audio[: letti // audio.itemsize]
        letti += n


def pezzo_mp3(file: Path, inizio: float, lunghezza: float) -> bytes:
    """Un tratto del file in MP3 mono leggero, da riascoltare nel pannello Testo: la finestra legge l'MP3 di ogni
    formato, anche dei video. Vuoto se dopo `inizio` non c'è più audio."""
    comando = [programma("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{max(inizio, 0.0):.3f}", "-i", str(file),
               "-t", f"{lunghezza:.3f}", "-vn", "-ac", "1", "-ar", "24000", "-c:a", "libmp3lame", "-b:a", "48k",
               "-f", "mp3", "-"]
    esito = subprocess.run(comando, capture_output=True, creationflags=SENZA_FINESTRA)
    if esito.returncode != 0:
        raise AudioIllegibile(f"Non riesco a leggere {file.name}: {_motivo(esito.stderr.decode('utf-8', 'replace'))}")
    return esito.stdout


def raccogli(percorsi: list[Path]) -> list[Path]:
    """File audio e video da trascrivere: i file indicati più quelli dentro le cartelle indicate (senza sottocartelle).
    I file che non sono audio o video (per esempio le trascrizioni già fatte) restano fuori."""
    trovati: list[Path] = []
    for p in percorsi:
        if p.is_dir():
            trovati += sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in ESTENSIONI)
        elif p.suffix.lower() in ESTENSIONI or not p.exists():
            trovati.append(p)
    visti: set[Path] = set()
    unici = []
    for f in trovati:
        chiave = f.resolve()
        if chiave not in visti:
            visti.add(chiave)
            unici.append(f)
    return unici


def _motivo(stderr: str) -> str:
    righe = [r.strip() for r in stderr.strip().splitlines() if r.strip()]
    return righe[-1] if righe else "formato non riconosciuto"
