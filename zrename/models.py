# ZRename - rinomina documenti in base al contenuto
# Copyright (C) 2026 ZRename contributors
# Questo programma è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
# della GNU Affero General Public License come pubblicata dalla Free Software Foundation,
# versione 3 della licenza o (a tua scelta) qualsiasi versione successiva.
# Distribuito senza alcuna garanzia. Vedi il file LICENSE.
from __future__ import annotations

import itertools
import os
from dataclasses import dataclass, field

_uid = itertools.count(1)


@dataclass
class Item:
    name: str                       # nome attuale (con estensione)
    path: str                       # percorso completo
    size: int = 0
    uid: str = field(default_factory=lambda: f"i{next(_uid)}")
    text: str | None = None         # testo letto (cache)
    new_name: str = ""
    doc_type: str = ""
    status: str = "In attesa"
    checked: bool = True

    @property
    def ext(self) -> str:
        return os.path.splitext(self.name)[1]

    @property
    def folder(self) -> str:
        return os.path.dirname(self.path)
