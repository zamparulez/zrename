# ZRename

Programma per Windows che **rinomina i documenti in base al contenuto**: legge PDF e immagini (testo nativo oppure OCR),
propone nomi come `Scontrino TV TCL 2024-05-12.pdf` o `Visita medica cardiologica Andrea 2024-03-12.pdf`,
mostra l'anteprima e con un clic applica tutto. C'è anche «Annulla ultima rinomina».

## Per gli utenti: installazione
1. Vai nella pagina **Releases** del repository e scarica `ZRename-Setup-x.y.z.exe`.
2. Eseguilo e segui la procedura (Tesseract OCR e la lingua italiana sono già inclusi).
   Windows può mostrare l'avviso SmartScreen perché l'installer non è firmato: *Ulteriori informazioni › Esegui comunque*.
3. Avvia **ZRename** dal menu Start.

In alternativa c'è `ZRename-Portable-x.y.z.zip`: estrai e lancia `ZRename.exe`, senza installare.

### Uso
1. **Aggiungi cartella…** (ripetibile) o **Aggiungi file…**.
2. Scegli lo **schema** del nome con i segnaposto `{tipo} {oggetto} {emittente} {nome} {data}`.
3. **Analizza contenuto** → anteprima. Doppio clic su «Nuovo nome» per correggere; spazio o clic su ☑ per escludere un file.
4. **Applica nuovi nomi**. I nomi doppi ricevono ` (2)`. Tasto destro: apri file, mostra nella cartella, vedi il testo letto.

Riconosce visite, referti, analisi, ricette, certificati, fatture, scontrini, bollette, contratti, estratti conto,
documenti d'identità, buste paga, CU/730/F24/IMU/TARI/ISEE, polizze, preventivi, multe, biglietti ecc.
L'oggetto (es. «TV TCL», «Lavatrice Bosch», «cardiologica») e l'emittente (es. «Unieuro») sono ricavati dal testo.

## Per gli sviluppatori
### Avvio da sorgente (VS Code)
1. `git clone` del repository e *File › Apri cartella…* in VS Code.
2. Doppio clic su `install_all.bat`: con winget installa Python 3.12 e Tesseract (se mancano), crea `.venv`, installa le librerie.
   (A mano: Python 3.10+, Tesseract da https://github.com/UB-Mannheim/tesseract/wiki, poi
   `py -3 -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements-dev.txt`.)
3. *Ctrl+Shift+P › Python: Select Interpreter* → `.venv`, poi **F5**.
4. Test: `pytest tests`.

### Creare l'exe e l'installer in locale
- `build.bat` → `dist\ZRename\ZRename.exe`.
- Per l'installer: installa [Inno Setup 6](https://jrsoftware.org/isdl.php), poi
  `"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=1.1.1 installer\ZRename.iss`
  → `installer\Output\ZRename-Setup-1.1.1.exe`.
  Per includere Tesseract copia la sua cartella in `dist\ZRename\tesseract\` (con `tessdata\ita.traineddata`) prima di compilare.

### Pubblicare su GitHub (release automatica)
```bash
git init
git add .
git commit -m "Prima versione"
git branch -M main
git remote add origin https://github.com/<utente>/ZRename.git
git push -u origin main

git tag v1.1.1
git push origin v1.1.1
```
Il workflow `.github/workflows/release.yml` (GitHub Actions) compila l'exe, include Tesseract + italiano, crea l'installer
e lo zip portatile e li allega alla **Release** `v1.1.1`. Puoi anche lanciarlo a mano da *Actions › Build installer Windows*.
Per le nuove versioni: modifica `zrename/__init__.py`, poi nuovo tag `v1.2.0`.

### Struttura
- `zrename/namer.py` – regole: tipi di documento, intestatario, data, oggetto, emittente (qui si aggiungono nuove categorie).
- `zrename/ocr_engine.py` – lettura PDF/immagini e OCR Tesseract.
- `zrename/gui.py` – interfaccia (Tkinter + tema sv-ttk, chiaro/scuro).
- `installer/ZRename.iss` – script Inno Setup.

## Note
- I file non vengono inviati a nessun servizio: tutto avviene sul tuo PC.

## Licenza
ZRename è software libero rilasciato con licenza **GNU AGPL-3.0-or-later** (vedi `LICENSE`), compatibile con la libreria
PyMuPDF che usa per leggere i PDF. Le licenze dei componenti di terze parti (Tesseract OCR, ecc.) sono in
`THIRD_PARTY_LICENSES.txt`. Chi distribuisce versioni modificate deve rendere disponibile il relativo codice sorgente con la stessa licenza.

## Crediti
Sviluppato con l'assistenza di Claude (Anthropic).
