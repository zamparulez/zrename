# ZRename - rinomina documenti in base al contenuto
# Copyright (C) 2026 ZRename contributors
# Questo programma è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
# della GNU Affero General Public License come pubblicata dalla Free Software Foundation,
# versione 3 della licenza o (a tua scelta) qualsiasi versione successiva.
# Distribuito senza alcuna garanzia. Vedi il file LICENSE.
"""Interfaccia grafica (Tkinter + tema Sun Valley stile Windows 11)."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter import font as tkfont

try:
    import sv_ttk
except ImportError:  # senza tema: si usa quello di sistema
    sv_ttk = None

from . import __version__, config, namer
from . import ocr_engine as ocr
from .models import Item

MAX_SIZE = 100 * 1024 * 1024
NAME_MODES = {"Solo nome": "first", "Nome e cognome": "full", "Nessun nome": "none"}
PRESETS = [
    "{tipo} {oggetto} {nome} {data}",
    "{tipo} {oggetto} {data}",
    "{tipo} {emittente} {oggetto} {data}",
    "{data} {tipo} {oggetto} {nome}",
    "{tipo} {nome}",
]
FONT = "Segoe UI"
ACCENT = "Accent.TButton" if sv_ttk else "TButton"
SWITCH = "Switch.TCheckbutton" if sv_ttk else "TCheckbutton"


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, rel)


def undo_file():
    return config.data_dir() / "last_rename.json"


# ============================================================ impostazioni
class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, cfg: dict):
        super().__init__(parent)
        self.title("Impostazioni")
        self.transient(parent)
        self.resizable(False, False)
        self.cfg, self.saved = cfg, False
        self.v_tess = tk.StringVar(value=cfg["tesseract_path"])
        self.v_lang = tk.StringVar(value=cfg["ocr_lang"])
        f = ttk.Frame(self, padding=20)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="Riconoscimento testo (OCR)", font=(FONT, 12, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
        ttk.Label(f, text="Percorso di tesseract.exe").grid(row=1, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.v_tess, width=46).grid(row=1, column=1, sticky="ew", padx=8)
        ttk.Button(f, text="Sfoglia…", command=self._browse).grid(row=1, column=2)
        ttk.Label(f, text="Lascia vuoto per il rilevamento automatico.", style="Sub.TLabel").grid(row=2, column=1, sticky="w", padx=8, pady=(2, 10))
        ttk.Label(f, text="Lingue OCR").grid(row=3, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.v_lang, width=14).grid(row=3, column=1, sticky="w", padx=8)
        ttk.Label(f, text="Esempio: ita+eng", style="Sub.TLabel").grid(row=4, column=1, sticky="w", padx=8)
        bt = ttk.Frame(f)
        bt.grid(row=5, column=0, columnspan=3, sticky="e", pady=(18, 0))
        ttk.Button(bt, text="Annulla", command=self.destroy).pack(side="left")
        ttk.Button(bt, text="Salva", style=ACCENT, command=self._save).pack(side="left", padx=(8, 0))
        self.grab_set()

    def _browse(self):
        p = filedialog.askopenfilename(parent=self, title="tesseract.exe", filetypes=[("Eseguibile", "*.exe")])
        if p:
            self.v_tess.set(p)

    def _save(self):
        self.cfg.update(tesseract_path=self.v_tess.get().strip(), ocr_lang=self.v_lang.get().strip() or "ita+eng")
        self.saved = True
        self.destroy()


# ============================================================ app
class App(ttk.Frame):
    def __init__(self, root: tk.Tk):
        super().__init__(root, padding=(18, 14, 18, 12))
        self.root = root
        self.cfg = config.load()
        self.dark = self.cfg["theme"] == "dark"
        self.items: list[Item] = []
        self.by_id: dict[str, Item] = {}
        self.known: set[str] = set()
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.cancel = False
        self._sum_pending = False
        self._build()
        self._apply_theme()
        self.pack(fill="both", expand=True)
        self.after(80, self._poll)
        self._update_summary()

    # ----------------------------------------------------------- tema
    def _apply_theme(self):
        if sv_ttk:
            sv_ttk.set_theme("dark" if self.dark else "light")
        st = ttk.Style()
        st.configure("Treeview", rowheight=32, font=(FONT, 10))
        st.configure("Treeview.Heading", font=(FONT, 10, "bold"))
        st.configure("Title.TLabel", font=(FONT, 20, "bold"))
        st.configure("Sub.TLabel", foreground="#8b8f98")
        st.configure("Big.TLabel", font=(FONT, 11))
        zebra = "#26272b" if self.dark else "#f4f6f9"
        self.tree.tag_configure("odd", background=zebra)
        self.tree.tag_configure("ok", foreground="#3fb768" if self.dark else "#1a7f37")
        self.tree.tag_configure("err", foreground="#ff6b6b" if self.dark else "#c62828")
        self.tree.tag_configure("warn", foreground="#e0a030" if self.dark else "#9a6700")
        self.btn_theme.config(text="☀  Chiaro" if self.dark else "🌙  Scuro")

    def toggle_theme(self):
        self.dark = not self.dark
        self.cfg["theme"] = "dark" if self.dark else "light"
        config.save(self.cfg)
        self._apply_theme()

    # ------------------------------------------------------------ UI
    def _build(self):
        # intestazione
        head = ttk.Frame(self)
        head.pack(fill="x")
        tt = ttk.Frame(head)
        tt.pack(side="left")
        ttk.Label(tt, text="ZRename", style="Title.TLabel").pack(anchor="w")
        ttk.Label(tt, text="Rinomina i documenti in base al loro contenuto", style="Sub.TLabel").pack(anchor="w")
        self.btn_theme = ttk.Button(head, text="🌙  Scuro", command=self.toggle_theme)
        self.btn_theme.pack(side="right")
        ttk.Button(head, text="⚙  Impostazioni", command=self.open_settings).pack(side="right", padx=8)

        # 1 · file
        c1 = ttk.LabelFrame(self, text="  1 · Scegli i file  ", padding=(14, 10))
        c1.pack(fill="x", pady=(14, 8))
        self.btn_folder = ttk.Button(c1, text="📁  Aggiungi cartella…", style=ACCENT, command=self.add_folder)
        self.btn_folder.pack(side="left")
        self.btn_files = ttk.Button(c1, text="📄  Aggiungi file…", command=self.add_files)
        self.btn_files.pack(side="left", padx=8)
        self.v_rec = tk.BooleanVar(value=self.cfg["recursive"])
        ttk.Checkbutton(c1, text="Includi sottocartelle", variable=self.v_rec, style=SWITCH).pack(side="left", padx=14)
        ttk.Label(c1, text="Puoi aggiungere più cartelle, una dopo l'altra.", style="Sub.TLabel").pack(side="right")

        # 2 · regole
        c2 = ttk.LabelFrame(self, text="  2 · Come chiamarli  ", padding=(14, 10))
        c2.pack(fill="x", pady=(0, 8))
        ttk.Label(c2, text="Schema").pack(side="left")
        self.v_tpl = tk.StringVar(value=self.cfg["template"])
        ttk.Combobox(c2, textvariable=self.v_tpl, values=PRESETS, width=36).pack(side="left", padx=(8, 18))
        ttk.Label(c2, text="Persona").pack(side="left")
        inv = {v: k for k, v in NAME_MODES.items()}
        self.v_mode = tk.StringVar(value=inv.get(self.cfg["name_mode"], "Solo nome"))
        ttk.Combobox(c2, textvariable=self.v_mode, values=list(NAME_MODES), width=15, state="readonly").pack(side="left", padx=(8, 18))
        ttk.Label(c2, text="Pagine da leggere").pack(side="left")
        self.v_pages = tk.IntVar(value=int(self.cfg["pages"]))
        ttk.Spinbox(c2, from_=1, to=10, textvariable=self.v_pages, width=4).pack(side="left", padx=8)
        ttk.Label(self, text="Segnaposto:  {tipo}  {oggetto}  {emittente}  {nome}  {data}", style="Sub.TLabel").pack(anchor="w", padx=4)

        # 3 · anteprima
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(10, 4))
        ttk.Label(bar, text="3 · Anteprima", font=(FONT, 11, "bold")).pack(side="left")
        self.lbl_sum = ttk.Label(bar, text="", style="Sub.TLabel")
        self.lbl_sum.pack(side="left", padx=12)
        ttk.Button(bar, text="Svuota", command=self.clear).pack(side="right")
        ttk.Button(bar, text="Rimuovi", command=self.remove_selected).pack(side="right", padx=6)
        ttk.Button(bar, text="Nessuno", command=lambda: self._check_all(False)).pack(side="right")
        ttk.Button(bar, text="Tutti", command=lambda: self._check_all(True)).pack(side="right", padx=6)

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True)
        cols = ("chk", "orig", "new", "type", "status", "where")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended")
        for c, t, w, st in (("chk", "", 40, False), ("orig", "Nome originale", 230, True), ("new", "Nuovo nome", 290, True),
                            ("type", "Tipo", 130, False), ("status", "Stato", 200, False), ("where", "Cartella", 200, True)):
            self.tree.heading(c, text=t, anchor="center" if c == "chk" else "w")
            self.tree.column(c, width=w, stretch=st, anchor="center" if c == "chk" else "w")
        sb = ttk.Scrollbar(mid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.empty = ttk.Label(self.tree, text="Nessun file ancora\nClicca «Aggiungi cartella…» per iniziare",
                               style="Sub.TLabel", justify="center", font=(FONT, 12))
        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<Double-Button-1>", self._on_dbl)
        self.tree.bind("<space>", self._on_space)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Apri file", command=self._open_selected)
        self.menu.add_command(label="Mostra nella cartella", command=self._reveal_selected)
        self.menu.add_command(label="Mostra testo letto (OCR)", command=self._show_text)
        self.menu.add_separator()
        self.menu.add_command(label="Rimuovi dalla lista", command=self.remove_selected)
        self.tree.bind("<Button-3>", self._popup)

        # azioni
        act = ttk.Frame(self)
        act.pack(fill="x", pady=(12, 0))
        self.btn_apply = ttk.Button(act, text="✔  Applica nuovi nomi", style=ACCENT, command=self.apply)
        self.btn_apply.pack(side="right")
        self.btn_an = ttk.Button(act, text="🔍  Analizza contenuto", style=ACCENT, command=self.analyze)
        self.btn_an.pack(side="right", padx=8)
        self.btn_undo = ttk.Button(act, text="↩  Annulla ultima rinomina", command=self.undo)
        self.btn_undo.pack(side="right")
        self.btn_stop = ttk.Button(act, text="⏹  Stop", command=lambda: setattr(self, "cancel", True))
        self.btn_stop.pack(side="left")
        self.pb = ttk.Progressbar(act, length=200)
        self.pb.pack(side="left", padx=10)
        self.lbl_status = ttk.Label(act, text=f"v{__version__}", style="Sub.TLabel")
        self.lbl_status.pack(side="left")

    # ---------------------------------------------- thread / eventi UI
    def ui(self, fn, *args):
        self.q.put((fn, args))

    def _poll(self):
        try:
            while True:
                fn, args = self.q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        self.after(80, self._poll)

    def _bg(self, fn, *args):
        if self.busy:
            return
        self.busy, self.cancel = True, False
        self._update_buttons()

        def wrapper():
            try:
                fn(*args)
            except Exception as e:  # noqa: BLE001
                self.ui(self.status, f"Errore: {e}")
                self.ui(messagebox.showerror, "Errore", str(e))
            finally:
                self.ui(self._finish)

        threading.Thread(target=wrapper, daemon=True).start()

    def _finish(self):
        self.busy = False
        self._progress(0, 1)
        self._update_summary()

    def status(self, text: str):
        self.lbl_status.config(text=text)

    def _progress(self, done: int, total: int):
        self.pb.config(maximum=max(total, 1), value=done)

    def _update_buttons(self):
        n = len(self.items)
        ready = sum(1 for i in self.items if i.checked and i.new_name and i.new_name != i.name)
        idle = not self.busy
        st = lambda ok: "normal" if ok else "disabled"  # noqa: E731
        self.btn_folder.config(state=st(idle))
        self.btn_files.config(state=st(idle))
        self.btn_an.config(state=st(idle and n > 0))
        self.btn_apply.config(state=st(idle and ready > 0))
        self.btn_undo.config(state=st(idle and undo_file().exists()))
        self.btn_stop.config(state=st(self.busy))
        return n, ready

    def _schedule_summary(self):
        if not self._sum_pending:
            self._sum_pending = True
            self.after(120, self._update_summary)

    def _update_summary(self):
        self._sum_pending = False
        n, ready = self._update_buttons()
        self.lbl_sum.config(text=f"{n} file  ·  {ready} pronti da rinominare" if n else "")
        if n:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")

    # ---------------------------------------------------- impostazioni
    def _collect_opts(self) -> dict:
        self.cfg.update(template=self.v_tpl.get().strip() or namer.DEFAULT_TEMPLATE,
                        name_mode=NAME_MODES[self.v_mode.get()], recursive=self.v_rec.get(),
                        pages=max(1, int(self.v_pages.get() or 1)))
        config.save(self.cfg)
        return dict(self.cfg)

    def open_settings(self):
        d = SettingsDialog(self.root, self.cfg)
        self.root.wait_window(d)
        if d.saved:
            config.save(self.cfg)
            ocr.set_options(self.cfg["tesseract_path"], self.cfg["ocr_lang"])

    # ------------------------------------------------------ tabella
    @staticmethod
    def _tag(it: Item) -> str:
        s = it.status
        if s.startswith(("Errore", "Impossibile")):
            return "err"
        if "✓" in s:
            return "ok"
        if s.startswith(("Da verificare", "Nessun", "Troppo")):
            return "warn"
        return ""

    def _refresh(self, it: Item):
        if it.uid not in self.by_id:
            return
        zebra = "odd" if self.tree.index(it.uid) % 2 else ""
        self.tree.item(it.uid, tags=(zebra, self._tag(it)), values=(
            "☑" if it.checked else "☐", it.name, it.new_name or "—", it.doc_type, it.status, it.folder))
        self._schedule_summary()

    def _refresh_all(self):
        for it in self.items:
            self._refresh(it)

    def _add_item(self, it: Item):
        if it.path in self.known:
            return
        self.known.add(it.path)
        self.items.append(it)
        self.by_id[it.uid] = it
        self.tree.insert("", "end", iid=it.uid, values=("",) * 6)
        self._refresh(it)

    def _on_click(self, e):
        if self.tree.identify_region(e.x, e.y) == "cell" and self.tree.identify_column(e.x) == "#1":
            iid = self.tree.identify_row(e.y)
            if iid:
                it = self.by_id[iid]
                it.checked = not it.checked
                self._refresh(it)
                return "break"

    def _on_space(self, _e):
        for iid in self.tree.selection():
            it = self.by_id[iid]
            it.checked = not it.checked
            self._refresh(it)

    def _on_dbl(self, e):
        if self.tree.identify_region(e.x, e.y) != "cell" or self.tree.identify_column(e.x) != "#3":
            return
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        it = self.by_id[iid]
        val = simpledialog.askstring("Nuovo nome", "Nuovo nome del file:", initialvalue=it.new_name or it.name, parent=self.root)
        if val:
            val = namer.sanitize(val)
            if not os.path.splitext(val)[1] and it.ext:
                val += it.ext
            it.new_name, it.checked, it.status = val, True, "Modificato a mano"
            self._refresh(it)

    def _popup(self, e):
        iid = self.tree.identify_row(e.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self.menu.tk_popup(e.x_root, e.y_root)

    def _check_all(self, v: bool):
        for it in self.items:
            it.checked = v
        self._refresh_all()

    def remove_selected(self):
        if self.busy:
            return
        for iid in self.tree.selection():
            it = self.by_id.pop(iid, None)
            if it:
                self.items.remove(it)
                self.known.discard(it.path)
                self.tree.delete(iid)
        self._refresh_all()
        self._update_summary()

    def clear(self):
        if self.busy:
            return
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        self.by_id.clear()
        self.known.clear()
        self._update_summary()

    def _first_selected(self) -> Item | None:
        sel = self.tree.selection()
        return self.by_id[sel[0]] if sel else None

    def _open_selected(self):
        it = self._first_selected()
        if it and hasattr(os, "startfile"):
            os.startfile(it.path)  # type: ignore[attr-defined]

    def _reveal_selected(self):
        it = self._first_selected()
        if it and sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(it.path)])

    def _show_text(self):
        it = self._first_selected()
        if not it:
            return
        win = tk.Toplevel(self.root)
        win.title(f"Testo letto da: {it.name}")
        win.geometry("720x540")
        t = tk.Text(win, wrap="word", font=("Consolas", 10), padx=10, pady=10)
        t.pack(fill="both", expand=True)
        t.insert("1.0", it.text if it.text is not None else "(file non ancora analizzato: premi «Analizza contenuto»)")

    # -------------------------------------------------- aggiungi file
    def _scan(self, folder: str, recursive: bool) -> int:
        n = 0
        walker = os.walk(folder) if recursive else [(folder, [], os.listdir(folder))]
        for root_dir, _, files in walker:
            for fn in sorted(files):
                p = os.path.join(root_dir, fn)
                if os.path.splitext(fn)[1].lower() in ocr.SUPPORTED and os.path.isfile(p) and p not in self.known:
                    self._add_item(Item(fn, p, os.path.getsize(p)))
                    n += 1
        return n

    def add_folder(self):
        d = filedialog.askdirectory(title="Scegli una cartella")
        if d:
            n = self._scan(os.path.normpath(d), self.v_rec.get())
            self.status(f"Aggiunti {n} file")

    def add_files(self):
        ps = filedialog.askopenfilenames(title="Scegli file", filetypes=[
            ("Documenti", "*.pdf *.jpg *.jpeg *.png *.tif *.tiff *.bmp *.webp"), ("Tutti i file", "*.*")])
        n = 0
        for p in ps:
            p = os.path.normpath(p)
            if p not in self.known:
                self._add_item(Item(os.path.basename(p), p, os.path.getsize(p)))
                n += 1
        self.status(f"Aggiunti {n} file")

    # ------------------------------------------------------ analisi
    def analyze(self):
        if not self.items:
            return
        opts = self._collect_opts()
        ocr.set_options(opts["tesseract_path"], opts["ocr_lang"])
        self._bg(self._analyze_worker, list(self.items), opts)

    def _analyze_worker(self, items: list[Item], opts: dict):
        total = len(items)
        for i, it in enumerate(items, 1):
            if self.cancel:
                break
            self.ui(self.status, f"Analizzo {it.name}  ({i}/{total})")
            try:
                if it.text is None:
                    if it.size > MAX_SIZE:
                        it.status = "Troppo grande (>100 MB)"
                        self.ui(self._refresh, it)
                        continue
                    with open(it.path, "rb") as fh:
                        it.text = ocr.extract_text_bytes(fh.read(), it.ext, opts["pages"])
                if len(it.text.strip()) < 15:
                    it.new_name, it.doc_type, it.checked = "", "", False
                    it.status = "Nessun testo leggibile"
                else:
                    self._suggest(it, opts)
            except Exception as e:  # noqa: BLE001
                it.status, it.checked = f"Errore: {e}"[:120], False
            self.ui(self._refresh, it)
            self.ui(self._progress, i, total)
        self.ui(self._dedupe)
        warn = ocr.language_warning
        self.ui(self.status, "Analisi completata: controlla l'anteprima." + (f"  ⚠ {warn}" if warn else ""))

    def _suggest(self, it: Item, opts: dict):
        s = namer.suggest(it.text)
        base = namer.compose(s, opts["template"], opts["name_mode"])
        if not base:
            it.new_name, it.doc_type, it.checked = "", "", False
            it.status = "Da verificare: tipo non riconosciuto"
            return
        it.doc_type = s.doc_type or ("Documento" if (s.issuer or s.subject) else f"({s.title[:20]})")
        it.new_name = base + it.ext
        if it.new_name == it.name:
            it.status, it.checked = "Invariato", False
        elif not s.doc_type:
            it.checked = True
            it.status = "Da verificare: tipo non riconosciuto"
        else:
            it.checked = True
            it.status = f"Pronto · affidabilità {s.confidence}" + (" · nome incerto" if s.guessed_name else "")

    def _dedupe(self):
        groups: dict[str, list[Item]] = {}
        for it in self.items:
            groups.setdefault(it.folder, []).append(it)
        for folder, its in groups.items():
            used = {i.name.lower() for i in its if not (i.checked and i.new_name)}
            for it in its:
                if not (it.checked and it.new_name):
                    continue
                stem, ext = os.path.splitext(it.new_name)
                cand, n = it.new_name, 1
                while cand.lower() in used or (cand.lower() != it.name.lower() and os.path.exists(os.path.join(folder, cand))):
                    n += 1
                    cand = f"{stem} ({n}){ext}"
                used.add(cand.lower())
                it.new_name = cand
                self._refresh(it)

    # ------------------------------------------------------ rinomina
    def apply(self):
        todo = [i for i in self.items if i.checked and i.new_name and i.new_name != i.name]
        if not todo:
            return
        if not messagebox.askyesno("Conferma", f"Rinominare {len(todo)} file?\nPotrai annullare con «Annulla ultima rinomina»."):
            return
        self._bg(self._apply_worker, todo)

    def _apply_worker(self, todo: list[Item]):
        log, total = [], len(todo)
        for i, it in enumerate(todo, 1):
            try:
                old = it.name
                stem, ext = os.path.splitext(it.new_name)
                final, n = it.new_name, 1
                while os.path.exists(os.path.join(it.folder, final)) and final.lower() != old.lower():
                    n += 1
                    final = f"{stem} ({n}){ext}"
                new_path = os.path.join(it.folder, final)
                os.rename(it.path, new_path)
                log.append({"old": it.path, "new": new_path})
                self.known.discard(it.path)
                it.path, it.name = new_path, final
                self.known.add(it.path)
                it.new_name, it.checked, it.status = "", False, "Rinominato ✓"
            except Exception as e:  # noqa: BLE001
                it.status = f"Errore: {e}"[:120]
            self.ui(self._refresh, it)
            self.ui(self._progress, i, total)
        if log:
            undo_file().write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
        self.ui(self.status, f"Rinominati {len(log)} file su {total}")

    def undo(self):
        if not undo_file().exists():
            return
        if not messagebox.askyesno("Annulla", "Ripristinare i nomi originali dell'ultima rinomina?"):
            return
        self._bg(self._undo_worker)

    def _undo_worker(self):
        log = json.loads(undo_file().read_text(encoding="utf-8"))
        ok = 0
        for e in reversed(log):
            try:
                os.rename(e["new"], e["old"])
                for it in self.items:
                    if it.path == e["new"]:
                        self.known.discard(it.path)
                        it.path, it.name, it.status = e["old"], os.path.basename(e["old"]), "Ripristinato ✓"
                        self.known.add(it.path)
                        self.ui(self._refresh, it)
                ok += 1
            except Exception as ex:  # noqa: BLE001
                self.ui(self.status, f"Errore ripristino: {ex}")
        if ok == len(log):
            undo_file().unlink(missing_ok=True)
        self.ui(self.status, f"Ripristinati {ok} file su {len(log)}")


def run():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    root.title("ZRename")
    root.geometry("1180x740")
    root.minsize(980, 600)
    try:
        root.iconbitmap(resource_path("assets/icon.ico"))
    except tk.TclError:
        pass
    tkfont.nametofont("TkDefaultFont").configure(family=FONT, size=10)
    tkfont.nametofont("TkTextFont").configure(family=FONT, size=10)
    if sv_ttk is None:
        try:
            ttk.Style().theme_use("vista" if sys.platform == "win32" else "clam")
        except tk.TclError:
            pass
    App(root)
    root.mainloop()
