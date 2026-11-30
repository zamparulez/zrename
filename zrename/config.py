# ZRename - rinomina documenti in base al contenuto
# Copyright (C) 2026 ZRename contributors
# Questo programma è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
# della GNU Affero General Public License come pubblicata dalla Free Software Foundation,
# versione 3 della licenza o (a tua scelta) qualsiasi versione successiva.
# Distribuito senza alcuna garanzia. Vedi il file LICENSE.
"""Gestione impostazioni salvate in %APPDATA%\\ZRename."""
from __future__ import annotations

import json
import os
from pathlib import Path

APP_NAME = "ZRename"

DEFAULTS = {
    "template": "{tipo} {oggetto} {nome} {data}",
    "name_mode": "first",          # first | full | none
    "recursive": False,
    "pages": 2,
    "tesseract_path": "",
    "ocr_lang": "ita+eng",
    "theme": "light",
}


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    p = Path(base) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def _file() -> Path:
    return data_dir() / "settings.json"


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        saved = json.loads(_file().read_text(encoding="utf-8"))
        cfg.update({k: v for k, v in saved.items() if k in DEFAULTS})
    except Exception:
        pass
    if cfg.get("template") == "{tipo} {nome}":      # vecchio default -> nuovo
        cfg["template"] = DEFAULTS["template"]
    return cfg


def save(cfg: dict) -> None:
    _file().write_text(json.dumps({k: cfg[k] for k in DEFAULTS if k in cfg}, indent=2, ensure_ascii=False), encoding="utf-8")
