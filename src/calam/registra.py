"""Registrare dal microfono, e se si vuole anche l'audio del PC (Teams, Zoom, una lezione online).

Ogni fonte si scrive sul disco mentre si registra, in Ogg Opus: un file che si legge anche se si interrompe a metà
(il PC che si spegne, Calam che si chiude). Le parti stanno in una cartella `.in-corso` accanto alle registrazioni;
alla fine ffmpeg le unisce in un solo .m4a e la cartella se ne va. Se resta (Calam chiuso di colpo, disco pieno) le
parti sono ancora lì, e `unisci` si può rifare.

Il microfono e l'audio del PC arrivano da Windows (WASAPI, pacchetto `soundcard`), ognuno per conto suo: uno può aprirsi
prima dell'altro, o perdere qualche pezzetto per strada. Le tiene insieme un orologio solo (`_Orologio`): le parti
cominciano tutte dallo stesso istante, saltano le stesse pause, e chi resta indietro riempie il buco con silenzio."""

from __future__ import annotations

import contextlib
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import numpy as np

from calam import audio, sveglio

FREQUENZA = 48_000
BLOCCO = 4_800             # campioni letti alla volta: un decimo di secondo
BUCO = 0.15                # secondi: una parte rimasta indietro più di così ha perso dell'audio, e si riempie
FONTI = ("microfono", "entrambi")
CARTELLA_PARTI = ".in-corso"
MESI = {
    "it": ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
           "novembre", "dicembre"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
}
PAROLA = {"it": "Registrazione", "en": "Recording"}


class ErroreRegistrazione(Exception):
    """Il microfono non si apre, o ffmpeg non riesce a scrivere o a unire le parti. Il `codice` serve alla pagina per
    dirlo nella lingua dell'app: microfono, nessuno, pc, staccato, scrittura, vuota, unione."""

    def __init__(self, messaggio: str, codice: str | None = None):
        super().__init__(messaggio)
        self.codice = codice


def cartella_predefinita() -> Path:
    """Documenti\\Calam\\Registrazioni: la cartella Documenti vera di Windows, anche se sta su OneDrive."""
    documenti = None
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            from uuid import UUID

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

            u = UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")   # FOLDERID_Documents
            g = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
                documenti = Path(p.value)
                ctypes.windll.ole32.CoTaskMemFree(p)
        except (OSError, AttributeError, ValueError):
            documenti = None
    return (documenti or Path.home() / "Documents") / "Calam" / "Registrazioni"


def nome_per(quando: datetime, lingua: str = "it") -> str:
    """«Registrazione 19 dicembre 16.48» (in inglese «Recording 19 December 16.48»): si legge e si ordina a vista."""
    lingua = lingua if lingua in MESI else "it"
    return f"{PAROLA[lingua]} {quando.day} {MESI[lingua][quando.month - 1]} {quando:%H.%M}"


def file_libero(cartella: Path, nome: str, estensione: str = ".m4a") -> Path:
    f = cartella / f"{nome}{estensione}"
    n = 2
    while f.exists() or (cartella / CARTELLA_PARTI / f.stem).exists():
        f = cartella / f"{nome} ({n}){estensione}"
        n += 1
    return f


def livello(blocco: np.ndarray) -> float:
    """Quanto è forte un pezzo di audio, da 0 (silenzio) a 1: i decibel da -60 a 0, che è come lo sente l'orecchio."""
    if blocco.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(np.square(blocco, dtype=np.float64))))
    if rms <= 1e-6:
        return 0.0
    return float(min(1.0, max(0.0, (20 * np.log10(rms) + 60) / 60)))


# --- le fonti: il pacchetto soundcard (nelle prove se ne passa una finta) -------------------------------------------

def microfoni() -> list[dict]:
    """I microfoni di Windows: [{"id", "nome", "predefinito"}]. Vuoto se non ce n'è nessuno (o la scheda non va)."""
    try:
        import soundcard as sc
        base = sc.default_microphone()
        return [{"id": m.id, "nome": m.name, "predefinito": base is not None and m.id == base.id}
                for m in sc.all_microphones()]
    except Exception:   # niente scheda audio, servizio audio di Windows fermo
        return []


def apri_fonte(fonte: str, microfono: str | None = None):
    """Un registratore di soundcard (context manager con `.record(numframes)`) per «microfono» o «pc». Se il microfono
    scelto non c'è (staccato) si usa quello predefinito di Windows, come mostra il menu."""
    import warnings

    import soundcard as sc
    warnings.filterwarnings("ignore", module="soundcard")   # «data discontinuity»: il pezzo perso lo riempie _Parte
    try:
        if fonte == "pc":
            casse = sc.default_speaker()
            dispositivo = sc.get_microphone(id=str(casse.name), include_loopback=True)
        else:
            c_e = microfono and any(m.id == microfono for m in sc.all_microphones())
            dispositivo = sc.get_microphone(id=microfono) if c_e else sc.default_microphone()
    except Exception as e:
        raise ErroreRegistrazione(f"Non trovo {'l’audio del PC' if fonte == 'pc' else 'il microfono'}: {e}",
                                  "pc" if fonte == "pc" else "microfono") from e
    if dispositivo is None:
        raise ErroreRegistrazione("Non trovo nessun microfono.", "nessuno")
    return dispositivo.recorder(samplerate=FREQUENZA, channels=1, blocksize=BLOCCO // 10)


# --- la registrazione -----------------------------------------------------------------------------------------------

class _Orologio:
    """Quando si registra davvero: gli intervalli tra «parte» (o «riprendi») e «pausa», uguali per tutte le parti."""

    def __init__(self) -> None:
        self._intervalli: list[tuple[float, float]] = []   # chiusi: (inizio, fine)
        self._da: float | None = None                      # quello aperto
        self._blocco = threading.Lock()                    # lo leggono i fili delle parti mentre si preme Pausa

    @property
    def gira(self) -> bool:
        return self._da is not None

    def parti(self) -> None:
        with self._blocco:
            if self._da is None:
                self._da = time.monotonic()

    def ferma(self) -> None:
        with self._blocco:
            if self._da is not None:
                self._intervalli.append((self._da, time.monotonic()))
                self._da = None

    def _tutti(self, fino: float) -> list[tuple[float, float]]:
        with self._blocco:
            return self._intervalli + ([(self._da, fino)] if self._da is not None else [])

    def secondi(self, fino: float) -> float:
        """Quanto si è registrato, senza le pause, fino all'istante `fino`."""
        return sum(max(0.0, min(b, fino) - a) for a, b in self._tutti(fino))

    def tieni(self, dati: np.ndarray, fine: float) -> np.ndarray:
        """Di un blocco di audio finito all'istante `fine`, solo i campioni sentiti mentre si registrava."""
        inizio = fine - dati.size / FREQUENZA
        pezzi = []
        for a, b in self._tutti(fine):
            da = max(0, round((a - inizio) * FREQUENZA))
            fino = min(dati.size, round((b - inizio) * FREQUENZA))
            if fino > da:
                pezzi.append(dati[da:fino])
        return np.concatenate(pezzi) if pezzi else dati[:0]


class _Parte:
    """Una fonte che si scrive sul disco: legge a blocchi, misura il livello, passa l'audio a ffmpeg."""

    def __init__(self, nome: str, file: Path, apri: Callable[[], object], fermo: threading.Event, orologio: _Orologio):
        self.nome, self.file, self._apri = nome, file, apri
        self._fermo, self._orologio = fermo, orologio
        self.livello = 0.0
        self.campioni = 0           # registrati davvero (senza le pause): il microfono fa da orologio
        self.errore: BaseException | None = None
        self.pronta = threading.Event()
        self._filo = threading.Thread(target=self._gira, name=f"registra-{nome}", daemon=True)

    def avvia(self) -> None:
        self._filo.start()

    def aspetta(self) -> None:
        self._filo.join()

    def _gira(self) -> None:
        processo = None
        try:
            with sveglio.sveglio(), self._apri() as fonte:
                processo = subprocess.Popen(
                    [audio.programma("ffmpeg"), "-v", "error", "-nostdin", "-f", "s16le", "-ar", str(FREQUENZA),
                     "-ac", "1", "-i", "-", "-c:a", "libopus", "-b:a", "64k", "-application", "audio",
                     "-page_duration", "200000", "-y", str(self.file)],
                    stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=audio.SENZA_FINESTRA)
                self.pronta.set()
                while not self._fermo.is_set():
                    dati, ora, in_pari = self._leggi(fonte)
                    dati = self._orologio.tieni(dati, ora)   # niente prima che siano pronte tutte, niente in pausa
                    self.livello = livello(dati)
                    if not dati.size:
                        continue
                    buco = round(self._orologio.secondi(ora) * FREQUENZA) - self.campioni - dati.size
                    if in_pari and buco > BUCO * FREQUENZA:
                        dati = np.concatenate([np.zeros(buco, np.float32), dati])
                    self._scrivi(processo, dati)
        except BaseException as e:   # microfono staccato, ffmpeg che manca
            self.errore = e
        finally:
            self.pronta.set()
            if processo is not None:
                with contextlib.suppress(OSError):
                    processo.stdin.close()
                processo.wait(timeout=30)
                processo.stderr.close()


    @staticmethod
    def _leggi(fonte) -> tuple[np.ndarray, float, bool]:
        """Un blocco, l'istante in cui è finito, e se era il più recente (si è dovuto aspettare che arrivasse: se
        invece era già pronto ce ne sono altri dietro, e quello che manca può ancora arrivare)."""
        prima = time.monotonic()
        try:
            dati = np.asarray(fonte.record(numframes=BLOCCO), dtype=np.float32).reshape(-1)
        except Exception as e:
            raise ErroreRegistrazione(str(e) or type(e).__name__, "staccato") from e
        ora = time.monotonic()
        return dati, ora, ora - prima > 0.2 * BLOCCO / FREQUENZA

    def _scrivi(self, processo, dati: np.ndarray) -> None:
        try:
            processo.stdin.write((np.clip(dati, -1, 1) * 32767).astype("<i2").tobytes())
        except OSError as e:   # ffmpeg si è chiuso: disco pieno, cartella sparita
            raise ErroreRegistrazione(str(e) or type(e).__name__, "scrittura") from e
        self.campioni += dati.size


class Registrazione:
    """Una registrazione in corso: `avvia`, `pausa`, `ferma` (che unisce le parti e restituisce il file)."""

    def __init__(self, file: Path, fonte: str = "microfono", microfono: str | None = None,
                 apri: Callable[[str, str | None], object] = apri_fonte):
        if fonte not in FONTI:
            raise ValueError(fonte)
        self.file = file
        self.fonte = fonte
        self.cartella_parti = file.parent / CARTELLA_PARTI / file.stem
        self._fermo = threading.Event()
        self._orologio = _Orologio()
        nomi = ("microfono", "pc") if fonte == "entrambi" else ("microfono",)
        self.parti = [_Parte(n, self.cartella_parti / f"{n}.ogg", (lambda n=n: apri(n, microfono)), self._fermo,
                             self._orologio) for n in nomi]

    def avvia(self) -> None:
        self.cartella_parti.mkdir(parents=True, exist_ok=True)
        for p in self.parti:
            p.avvia()
        for p in self.parti:
            p.pronta.wait(10)
        errori = [p.errore for p in self.parti if p.errore is not None]
        if errori:
            self._fermo.set()
            for p in self.parti:
                p.aspetta()
            shutil.rmtree(self.cartella_parti, ignore_errors=True)
            raise ErroreRegistrazione(str(errori[0]).strip().splitlines()[0] if str(errori[0]).strip() else
                                      type(errori[0]).__name__, getattr(errori[0], "codice", None))
        self._orologio.parti()   # adesso ci sono tutte: si comincia insieme

    @property
    def secondi(self) -> float:
        return self.parti[0].campioni / FREQUENZA

    @property
    def livelli(self) -> dict[str, float]:
        return {p.nome: round(p.livello, 3) for p in self.parti}

    @property
    def errore(self) -> BaseException | None:
        return next((p.errore for p in self.parti if p.errore is not None), None)

    @property
    def in_pausa(self) -> bool:
        return not self._orologio.gira

    def pausa(self, si: bool) -> None:
        (self._orologio.ferma if si else self._orologio.parti)()

    def ferma(self) -> Path:
        """Smette di registrare e unisce le parti nel file finale."""
        self._fermo.set()
        for p in self.parti:
            p.aspetta()
        if not any(p.campioni for p in self.parti):
            shutil.rmtree(self.cartella_parti, ignore_errors=True)
        return unisci(self.cartella_parti, self.file)


def unisci(cartella_parti: Path, file: Path) -> Path:
    """Le parti di una registrazione (microfono.ogg, pc.ogg) in un solo .m4a; poi la cartella delle parti se ne va."""
    parti = [p for p in (cartella_parti / "microfono.ogg", cartella_parti / "pc.ogg") if p.is_file() and p.stat().st_size]
    if not parti:
        shutil.rmtree(cartella_parti, ignore_errors=True)
        raise ErroreRegistrazione("La registrazione è vuota: il microfono non ha mandato niente.", "vuota")
    comando = [audio.programma("ffmpeg"), "-v", "error", "-nostdin"]
    for p in parti:
        comando += ["-i", str(p)]
    if len(parti) == 2:   # la voce e il PC insieme, ognuno al suo volume (normalize=0: niente dimezzato)
        comando += ["-filter_complex", "[0:a][1:a]amix=inputs=2:duration=longest:normalize=0[a]", "-map", "[a]"]
    temporaneo = file.with_name(file.stem + ".parziale.m4a")
    comando += ["-ac", "1", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-y", str(temporaneo)]
    esito = subprocess.run(comando, capture_output=True, creationflags=audio.SENZA_FINESTRA)
    if esito.returncode != 0:   # le parti restano: si può riprovare
        temporaneo.unlink(missing_ok=True)
        righe = esito.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ErroreRegistrazione(righe[-1] if righe else "ffmpeg non riesce a unire la registrazione.",
                                  "unione")
    temporaneo.replace(file)
    shutil.rmtree(cartella_parti, ignore_errors=True)
    return file
