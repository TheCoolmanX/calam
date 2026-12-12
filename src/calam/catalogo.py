"""I modelli che Calam sa usare: nome breve, da dove si scaricano, quali file servono, quanto pesano.

Le dimensioni sono quelle dei file scaricati (controllate su Hugging Face il 12/12/2026); servono a mostrare il peso
anche senza internet. Prima di scaricare il gestore chiede comunque la dimensione vera.
"""

from __future__ import annotations

from dataclasses import dataclass

from calam import modelli


@dataclass(frozen=True)
class Modello:
    nome: str                     # nome breve, quello dei comandi (calam modelli scarica cohere)
    titolo: str
    repos: tuple[str, ...]        # il primo è quello da cui si scarica, gli altri sono nomi vecchi o copie valide
    uso: str
    mega: int                     # dimensione del download in MB
    licenza: str
    solo: tuple[str, ...] | None = None    # file da scaricare (tutti se None)
    salta: tuple[str, ...] | None = None   # file da non scaricare

    @property
    def repo(self) -> str:
        return self.repos[0]


COHERE = Modello(
    "cohere", "Cohere Transcribe 2.0", (modelli.COHERE,),
    "trascrive le sue 14 lingue con la scheda video; il più preciso", 4300, "Apache-2.0",
    salta=("assets/*", "tests/*"))
WHISPER_LARGE = Modello(
    "whisper-large", "Whisper Large V3", modelli.WHISPER_TRASCRIZIONE,
    "trascrive le lingue che Cohere non conosce, con la scheda video", 3090, "MIT")
WHISPER_TURBO = Modello(
    "whisper-turbo", "Whisper Large V3 Turbo", modelli.WHISPER_TURBO,
    "riconosce la lingua di ogni file", 1620, "MIT")
WHISPER_SMALL = Modello(
    "whisper-small", "Whisper small", modelli.WHISPER_SMALL,
    "trascrive le altre lingue sui PC senza scheda video", 490, "MIT")
PARAKEET = Modello(
    "parakeet", "Parakeet TDT 0.6B v3 (compresso)", (modelli.PARAKEET,),
    "trascrive 25 lingue europee sui PC senza scheda video", 670, "CC-BY-4.0",
    solo=("config.json", "vocab.txt", "nemo128.onnx", "*.int8.onnx"))

CATALOGO = (COHERE, WHISPER_LARGE, WHISPER_TURBO, WHISPER_SMALL, PARAKEET)
NOMI = tuple(m.nome for m in CATALOGO)


class ModelloSconosciuto(Exception):
    pass


def per_nome(nome: str) -> Modello:
    for m in CATALOGO:
        if m.nome == nome.strip().lower():
            return m
    raise ModelloSconosciuto(f"Non conosco il modello «{nome}». Quelli che conosco: {', '.join(NOMI)}.")
