"""La prova del PC: pochi secondi di calcolo simile a quello dei modelli, per sapere prima di trascrivere quanto questo
PC è più veloce o più lento di quello delle misure del catalogo.

I modelli passano quasi tutto il tempo in moltiplicazioni di matrici dentro strati «transformer». La prova fa girare
uno strato così (largo come quelli di Cohere) per qualche secondo, con lo stesso tipo di numeri che usa Calam
(float32 sul processore, bfloat16 sulla scheda video), e conta quanti passaggi riesce a fare. Diviso per il numero
del PC delle misure dà il fattore che corregge i tempi del catalogo (vedi `misure.fattore`), finché le trascrizioni
vere non dicono di più.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

# Passaggi al secondo sul PC delle misure del catalogo (Core Ultra 7 155H in carica; RTX 4060 Laptop 8 GB), 14/12/2026.
RIFERIMENTO = {"cpu": 42.4, "cuda": 1160.0}

DURATA = 4.0          # secondi di misura, dopo il riscaldamento
LARGHEZZA = 1024      # come gli strati di Cohere
LUNGHEZZA = 400       # circa 30 s di audio, come i pezzi che Cohere trascrive


class Fermata(Exception):
    """La prova è stata fermata prima della fine."""


def punteggio(dispositivo: str, durata: float = DURATA, avanza: Callable[[float], None] | None = None,
              ferma: threading.Event | None = None) -> float:
    """Passaggi al secondo di uno strato transformer su `dispositivo` («cpu» o «cuda»)."""
    import torch

    tipo = torch.bfloat16 if dispositivo == "cuda" else torch.float32
    strato = torch.nn.TransformerEncoderLayer(LARGHEZZA, 16, 4 * LARGHEZZA, dropout=0.0, batch_first=True)
    strato = strato.to(dispositivo, dtype=tipo).eval()
    x = torch.randn(1, LUNGHEZZA, LARGHEZZA, device=dispositivo, dtype=tipo)

    def passo() -> None:
        strato(x)
        if dispositivo == "cuda":
            torch.cuda.synchronize()

    with torch.inference_mode():
        for _ in range(3):  # riscaldamento: il primo giro prepara memoria e librerie
            passo()
        fatti, inizio = 0, time.perf_counter()
        while (trascorso := time.perf_counter() - inizio) < durata:
            if ferma is not None and ferma.is_set():
                raise Fermata
            passo()
            fatti += 1
            if avanza is not None:
                avanza(min(1.0, trascorso / durata))
        trascorso = time.perf_counter() - inizio
    if dispositivo == "cuda":
        torch.cuda.empty_cache()
    return fatti / trascorso


def fattore(dispositivo: str, **kwargs) -> float:
    """Quanto questo PC è più veloce (>1) o più lento (<1) di quello delle misure, secondo la prova."""
    return punteggio(dispositivo, **kwargs) / RIFERIMENTO[dispositivo]
