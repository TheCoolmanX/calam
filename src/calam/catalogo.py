"""I modelli che Calam sa usare: nome breve, da dove si scaricano, quali file servono, quanto pesano.

Le dimensioni sono quelle dei file scaricati (controllate su Hugging Face il 12/12/2026); servono a mostrare il peso
anche senza internet. Prima di scaricare il gestore chiede comunque la dimensione vera.
"""

from __future__ import annotations

from dataclasses import dataclass

from calam import impostazioni, modelli


# Qualità: quanto il testo si discosta da quello di Cohere sugli stessi 10 minuti (12/12, una lezione in inglese e
# una riunione in italiano). Cohere è il riferimento perché nei test alla cieca di novembre scriveva meglio di tutti.
OTTIMA = "ottima"
MOLTO_BUONA = "molto buona"
BUONA = "buona"
DISCRETA = "discreta"
DA_MISURARE = "da misurare"


@dataclass(frozen=True)
class Modello:
    nome: str                     # nome breve, quello dei comandi (calam modelli scarica cohere)
    titolo: str
    repos: tuple[str, ...]        # il primo è quello da cui si scarica, gli altri sono nomi vecchi o copie valide
    uso: str
    mega: int                     # dimensione del download in MB
    licenza: str
    lingue: str = ""
    qualita: str = DA_MISURARE
    gpu: float | None = None      # volte il tempo reale con la scheda video (None = da misurare)
    cpu: float | None = None      # volte il tempo reale sul processore
    solo: tuple[str, ...] | None = None    # file da scaricare (tutti se None)
    salta: tuple[str, ...] | None = None   # file da non scaricare
    aggiunto: bool = False        # aggiunto dall'utente da Hugging Face (un Whisper in formato faster-whisper)
    tipo: str = "trascrittore"    # o "persone": non trascrive, riconosce chi parla

    @property
    def repo(self) -> str:
        return self.repos[0]

    def velocita(self, dispositivo: str) -> float | None:
        return self.gpu if dispositivo == "cuda" else self.cpu


COHERE = Modello(
    "cohere", "Cohere Transcribe 2.0", (modelli.COHERE,),
    "il più preciso; per le sue lingue con la scheda video", 4300, "Apache-2.0",
    lingue="14 lingue", qualita=OTTIMA, gpu=75, cpu=5, salta=("assets/*", "tests/*"))
COHERE_NANO = Modello(
    "cohere-nano", "Cohere Transcribe 2.0 nano", (modelli.COHERE_NANO,),
    "versione piccola di Cohere: senza scheda video è il modello del più veloce", 920, "Apache-2.0",
    lingue="14 lingue", qualita=MOLTO_BUONA, gpu=200, cpu=13, salta=("assets/*", "tests/*"))
WHISPER_LARGE = Modello(
    "whisper-large", "Whisper Large V3", modelli.WHISPER_TRASCRIZIONE,
    "per le lingue che Cohere non conosce, con la scheda video", 3090, "MIT",
    lingue="circa 100 lingue", qualita=MOLTO_BUONA, gpu=10)
WHISPER_TURBO = Modello(
    "whisper-turbo", "Whisper Large V3 Turbo", modelli.WHISPER_TURBO,
    "senza scheda video, per le lingue che né Cohere né Parakeet conoscono",
    1620, "MIT", lingue="circa 100 lingue", qualita=MOLTO_BUONA, gpu=30, cpu=4)
WHISPER_SMALL = Modello(
    "whisper-small", "Whisper small", modelli.WHISPER_SMALL,
    "leggero, per i PC con poca memoria: fuori dai profili, si sceglie a mano in Esperto", 490, "MIT",
    lingue="circa 100 lingue", qualita=DISCRETA, cpu=4)
PARAKEET = Modello(
    "parakeet", "Parakeet TDT 0.6B v3", (modelli.PARAKEET,),
    "il più veloce sul processore, per 25 lingue europee", 2510, "CC-BY-4.0",
    lingue="25 lingue europee", qualita=MOLTO_BUONA, gpu=55, cpu=15,
    solo=("config.json", "generation_config.json", "processor_config.json", "tokenizer.json", "tokenizer_config.json",
          "model.safetensors"))

SORTFORMER = Modello(
    "sortformer", "Sortformer 4spk v2", (modelli.SORTFORMER,),
    "riconosce chi parla, fino a 4 persone", 471, "CC-BY-4.0",
    lingue="tutte", gpu=110, cpu=24, solo=(modelli.FILE_SORTFORMER,), tipo="persone")

CATALOGO = (COHERE, COHERE_NANO, WHISPER_LARGE, WHISPER_TURBO, WHISPER_SMALL, PARAKEET, SORTFORMER)
NOMI = tuple(m.nome for m in CATALOGO)


class ModelloSconosciuto(Exception):
    pass


PREFISSO_AGGIUNTI = "hf:"
QUALITA_VOTO = {OTTIMA: 5, MOLTO_BUONA: 4, BUONA: 3, DISCRETA: 2}


def aggiunti() -> tuple[Modello, ...]:
    """I modelli che l'utente ha aggiunto da Hugging Face (in Esperto), ricordati nelle impostazioni."""
    trovati = []
    for voce in impostazioni.leggi().get("modelli_aggiunti") or ():
        try:
            repo, mega = str(voce["repo"]), int(voce.get("mega") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        trovati.append(Modello(PREFISSO_AGGIUNTI + repo.lower(), repo.split("/")[-1], (repo,),
                               "aggiunto da te da Hugging Face", mega, str(voce.get("licenza") or "non indicata"),
                               lingue="circa 100 lingue", aggiunto=True))
    return tuple(trovati)


def tutti() -> tuple[Modello, ...]:
    return CATALOGO + aggiunti()


def per_nome(nome: str) -> Modello:
    for m in tutti():
        if m.nome == nome.strip().lower():
            return m
    raise ModelloSconosciuto(f"Non conosco il modello «{nome}». Quelli che conosco: {', '.join(NOMI)}.")
