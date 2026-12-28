"""Calam: trascrizione locale di lezioni e riunioni lunghe.

Il motore (questo pacchetto) è separato dall'interfaccia: la riga di comando e, più avanti, la finestra lo usano e basta.
"""

import os

# La libreria di calcolo di numpy e scipy riserva memoria per ogni processore all'apertura: 1,3 GB su un PC con 22 (28/12).
# Calam i conti pesanti li fa con PyTorch, che non la usa. Va detto prima di importare numpy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

__version__ = "0.6.1"
