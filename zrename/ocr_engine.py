# ZRename - rinomina documenti in base al contenuto
# Copyright (C) 2026 ZRename contributors
# Questo programma è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
# della GNU Affero General Public License come pubblicata dalla Free Software Foundation,
# versione 3 della licenza o (a tua scelta) qualsiasi versione successiva.
# Distribuito senza alcuna garanzia. Vedi il file LICENSE.
"""Estrazione testo: PDF con testo -> lettura diretta; PDF scansiti e immagini -> Tesseract OCR."""
from __future__ import annotations

import io
import os
import shutil
import sys
import urllib.request
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:  # versioni vecchie di PyMuPDF
    import fitz  # type: ignore

import pytesseract
from PIL import Image, ImageOps

from . import config

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
SUPPORTED = IMAGE_EXT | {".pdf"}


class OcrError(Exception):
    pass


_opts = {"path": "", "lang": "ita+eng"}
_ready = False
_lang = "eng"
language_warning = ""


def set_options(tesseract_path: str = "", lang: str = "ita+eng") -> None:
    global _ready
    _opts["path"], _opts["lang"] = tesseract_path, lang
    _ready = False


def _candidates():
    if _opts["path"]:
        yield _opts["path"]
    exe_dir = Path(sys.argv[0]).resolve().parent
    base = Path(getattr(sys, "_MEIPASS", exe_dir))
    yield str(base / "tesseract" / "tesseract.exe")
    yield str(exe_dir / "tesseract" / "tesseract.exe")
    w = shutil.which("tesseract")
    if w:
        yield w
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        pf = os.environ.get(var)
        if pf:
            yield os.path.join(pf, "Tesseract-OCR", "tesseract.exe")
    la = os.environ.get("LOCALAPPDATA")
    if la:
        yield os.path.join(la, "Programs", "Tesseract-OCR", "tesseract.exe")


TESSDATA_URL = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/{}.traineddata"


def _prepare_tessdata(langs: list[str]) -> None:
    """Scarica automaticamente i dati lingua (ita, eng, osd) in %APPDATA%\\ZRename\\tessdata."""
    d = config.data_dir() / "tessdata"
    d.mkdir(exist_ok=True)
    for l in set(langs) | {"eng", "osd"}:
        f = d / f"{l}.traineddata"
        if f.exists():
            continue
        try:
            tmp = d / f"{l}.tmp"
            urllib.request.urlretrieve(TESSDATA_URL.format(l), tmp)
            tmp.replace(f)
        except Exception:  # noqa: BLE001  (offline: si userà ciò che è installato)
            pass
    if all((d / f"{l}.traineddata").exists() for l in set(langs) | {"eng"}):
        os.environ["TESSDATA_PREFIX"] = str(d)


def _ensure() -> None:
    global _ready, _lang, language_warning
    if _ready:
        return
    for c in _candidates():
        if c and os.path.isfile(c):
            pytesseract.pytesseract.tesseract_cmd = c
            break
    else:
        raise OcrError(
            "Tesseract OCR non trovato. Installalo (vedi README) oppure indica il percorso in Impostazioni."
        )
    wanted_langs = [l for l in _opts["lang"].split("+") if l]
    bundled = Path(pytesseract.pytesseract.tesseract_cmd).parent / "tessdata"
    if all((bundled / f"{l}.traineddata").exists() for l in set(wanted_langs) | {"eng"}):
        os.environ["TESSDATA_PREFIX"] = str(bundled)      # dati lingua inclusi nell'installer
    else:
        _prepare_tessdata(wanted_langs)
    try:
        avail = set(pytesseract.get_languages(config=""))
    except Exception as e:  # noqa: BLE001
        raise OcrError(f"Impossibile avviare Tesseract: {e}")
    wanted = [l for l in _opts["lang"].split("+") if l]
    ok = [l for l in wanted if l in avail]
    missing = [l for l in wanted if l not in avail]
    if not ok:
        ok = ["eng"] if "eng" in avail else sorted(avail)[:1]
    _lang = "+".join(ok)
    language_warning = (
        f"Lingua/e OCR mancante/i: {', '.join(missing)} (reinstalla Tesseract includendo i dati italiani)."
        if missing else ""
    )
    _ready = True


def _ocr_image(img: Image.Image) -> str:
    _ensure()
    img = ImageOps.exif_transpose(img)
    img = ImageOps.grayscale(img)
    if max(img.size) > 4000:
        img.thumbnail((4000, 4000))
    elif max(img.size) < 1000:
        img = img.resize((img.width * 2, img.height * 2))
    img = ImageOps.autocontrast(img)
    txt = pytesseract.image_to_string(img, lang=_lang, config="--psm 3")
    if len(txt.strip()) < 25:  # forse è ruotata
        try:
            osd = pytesseract.image_to_osd(img, output_type=pytesseract.Output.DICT)
            rot = int(osd.get("rotate", 0))
            if rot:
                txt2 = pytesseract.image_to_string(img.rotate(-rot, expand=True), lang=_lang, config="--psm 3")
                if len(txt2.strip()) > len(txt.strip()):
                    txt = txt2
        except Exception:  # noqa: BLE001
            pass
    return txt


def extract_text_bytes(data: bytes, ext: str, max_pages: int = 2) -> str:
    ext = ext.lower()
    if ext == ".pdf":
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            if doc.needs_pass:
                raise OcrError("PDF protetto da password")
            parts: list[str] = []
            for i, page in enumerate(doc):
                if i >= max_pages:
                    break
                t = page.get_text("text") or ""
                if len(t.strip()) < 40:  # pagina scansita: OCR
                    pix = page.get_pixmap(dpi=200, alpha=False)
                    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                    t = _ocr_image(img)
                parts.append(t)
            return "\n".join(parts)
        finally:
            doc.close()
    if ext in IMAGE_EXT:
        img = Image.open(io.BytesIO(data))
        img.load()
        return _ocr_image(img)
    raise OcrError(f"Formato non supportato: {ext}")


def extract_text_file(path: str, max_pages: int = 2) -> str:
    with open(path, "rb") as f:
        data = f.read()
    return extract_text_bytes(data, os.path.splitext(path)[1], max_pages)
