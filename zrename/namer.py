# ZRename - rinomina documenti in base al contenuto
# Copyright (C) 2026 ZRename contributors
# Questo programma è software libero: puoi ridistribuirlo e/o modificarlo secondo i termini
# della GNU Affero General Public License come pubblicata dalla Free Software Foundation,
# versione 3 della licenza o (a tua scelta) qualsiasi versione successiva.
# Distribuito senza alcuna garanzia. Vedi il file LICENSE.
"""Riconoscimento del tipo di documento, dell'intestatario e della data dal testo OCR."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date


def strip_accents(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def norm(s: str) -> str:
    return strip_accents(s).lower().replace("’", "'").replace("`", "'")


# --------------------------------------------------------------------------
# Tipi di documento: etichetta -> [(regex su testo normalizzato, peso)]
# --------------------------------------------------------------------------
DOC_TYPES: dict[str, list[tuple[str, int]]] = {
    "Visita medica": [(r"visita medica", 4), (r"visita specialistica", 4), (r"visita (cardiolog|ortoped|dermatolog|oculist|ginecolog|urolog|neurolog|pediatr|fisiatr|otorin|endocrin|gastro)", 4),
                      (r"visita", 2), (r"anamnesi", 3), (r"esame obiettivo", 3), (r"diagnosi", 2), (r"conclusioni", 1), (r"terapia consigliata", 3), (r"ambulatorio", 1)],
    "Referto": [(r"referto", 3), (r"esito dell'esame", 3), (r"risultato dell'esame", 3), (r"dott(\.|ore|oressa)?\s", 1), (r"radiologo", 2)],
    "Analisi del sangue": [(r"emocromo", 4), (r"glicemia", 3), (r"colesterolo", 3), (r"valori di riferimento", 3), (r"laboratorio analisi", 4), (r"emoglobina", 3), (r"creatinina", 3), (r"trigliceridi", 3)],
    "Ecografia": [(r"ecografia", 5), (r"ecografico", 3), (r"ecodoppler", 4)],
    "Radiografia": [(r"radiografia", 5), (r"\brx\b", 2), (r"radiogramma", 3)],
    "Risonanza magnetica": [(r"risonanza magnetica", 5), (r"\brmn?\b", 2)],
    "TAC": [(r"tomografia", 4), (r"\btac\b", 4)],
    "Ricetta medica": [(r"impegnativa", 4), (r"ricetta dematerializzata", 5), (r"ricetta medica", 5), (r"ricetta", 2), (r"codice nre", 4), (r"prescrizione", 2), (r"\bssn\b", 1), (r"esenzione", 1)],
    "Certificato medico": [(r"certificato medico", 6), (r"si certifica", 3), (r"certifica che", 3), (r"idoneita", 3), (r"malattia", 1), (r"prognosi", 3)],
    "Vaccinazione": [(r"vaccin", 4), (r"green pass", 3), (r"lotto del vaccino", 4)],
    "Tessera sanitaria": [(r"tessera sanitaria", 6), (r"team\s*-?\s*tessera", 3)],
    "Fattura": [(r"fattura", 4), (r"imponibile", 2), (r"partita iva", 1), (r"p\.\s?iva", 1), (r"totale fattura", 3), (r"fattura elettronica", 3), (r"numero fattura", 3)],
    "Ricevuta": [(r"ricevuta", 4), (r"ricevuta di pagamento", 4), (r"quietanza", 4), (r"pagamento ricevuto", 3)],
    "Scontrino": [(r"scontrino", 4), (r"documento commerciale", 5), (r"totale complessivo", 3), (r"importo pagato", 3), (r"\bresto\b", 2),
                  (r"pagamento elettronico", 3), (r"arrivederci", 2), (r"matricola rt|\brt\b", 3), (r"di vendita o prestazione", 4), (r"subtotale", 2), (r"carta di credito|bancomat|contanti", 1)],
    "Bolletta luce": [(r"energia elettrica", 4), (r"\bkwh\b", 3), (r"\bpod\b", 3), (r"bolletta", 2), (r"potenza impegnata", 3), (r"enel|a2a|edison|hera|sorgenia|iren", 1)],
    "Bolletta gas": [(r"gas naturale", 4), (r"\bpdr\b", 3), (r"\bsmc\b", 3), (r"bolletta", 2), (r"metano", 2)],
    "Bolletta acqua": [(r"servizio idrico", 5), (r"metri cubi", 2), (r"acquedotto", 3), (r"bolletta", 2), (r"\bmc\b", 1)],
    "Bolletta telefono": [(r"linea telefonica", 4), (r"fibra", 2), (r"wind\s?tre|vodafone|fastweb|tim\b|iliad|tiscali", 2), (r"canone mensile", 2), (r"bolletta", 2), (r"internet", 1)],
    "Contratto di locazione": [(r"contratto di locazione", 6), (r"locatore", 3), (r"conduttore", 3), (r"canone di locazione", 4), (r"affitto", 2)],
    "Contratto": [(r"contratto", 4), (r"le parti", 2), (r"stipulato", 2), (r"clausola", 2), (r"firma delle parti", 2), (r"recesso", 2), (r"art\.\s?\d+", 1)],
    "Estratto conto": [(r"estratto conto", 6), (r"saldo contabile", 4), (r"saldo disponibile", 3), (r"movimenti", 1), (r"\biban\b", 1)],
    "Bonifico": [(r"bonifico", 4), (r"\bcro\b", 2), (r"ordinante", 3), (r"\btrn\b", 2), (r"causale", 1)],
    "Carta d'identità": [(r"carta d.?identita", 6), (r"cittadinanza", 2), (r"statura", 3), (r"ministero dell.interno", 3), (r"stato civile", 2)],
    "Patente": [(r"patente di guida", 6), (r"motorizzazione", 3), (r"categoria\s+b\b", 1)],
    "Passaporto": [(r"passaporto", 5), (r"passport", 4)],
    "Libretto auto": [(r"carta di circolazione", 6), (r"targa", 2), (r"telaio", 3), (r"immatricolazione", 3)],
    "Bollo auto": [(r"tassa automobilistica", 5), (r"bollo auto", 5), (r"bollo", 2)],
    "Multa": [(r"codice della strada", 4), (r"violazione", 2), (r"verbale di accertamento", 5), (r"sanzione", 2), (r"contravvenzione", 4)],
    "Busta paga": [(r"busta paga", 6), (r"cedolino", 5), (r"retribuzione", 2), (r"trattenute", 3), (r"\btfr\b", 2), (r"netto in busta", 4), (r"contributi inps", 2)],
    "Certificazione Unica": [(r"certificazione unica", 6), (r"\bcu\s?20\d\d\b", 4)],
    "Dichiarazione dei redditi": [(r"modello 730", 6), (r"730-3", 5), (r"dichiarazione dei redditi", 4), (r"modello redditi", 5), (r"\bunico\b", 2)],
    "F24": [(r"modello f24", 6), (r"delega di pagamento", 3), (r"\bf24\b", 3)],
    "IMU": [(r"\bimu\b", 4), (r"imposta municipale", 5)],
    "TARI": [(r"\btari\b", 4), (r"tassa rifiuti", 5), (r"tributo rifiuti", 4)],
    "ISEE": [(r"\bisee\b", 5), (r"\bdsu\b", 3), (r"indicatore della situazione economica", 5)],
    "Polizza assicurativa": [(r"polizza", 4), (r"assicurazione", 2), (r"massimale", 3), (r"contraente", 2), (r"premio", 1), (r"rca\b", 2)],
    "Preventivo": [(r"preventivo", 5), (r"offerta economica", 3), (r"valido fino al", 1)],
    "Documento di trasporto": [(r"documento di trasporto", 6), (r"\bddt\b", 4), (r"causale del trasporto", 4)],
    "Verbale": [(r"verbale", 4), (r"ordine del giorno", 2), (r"si e riunit", 2)],
    "Atto notarile": [(r"notaio", 4), (r"rogito", 5), (r"repertorio", 2), (r"compravendita", 3)],
    "Biglietto": [(r"carta d.?imbarco", 5), (r"boarding pass", 5), (r"biglietto", 3), (r"\bvolo\b", 1), (r"treno", 1), (r"trenitalia|italo", 2)],
    "Prenotazione": [(r"conferma di prenotazione", 6), (r"prenotazione", 4), (r"check-?in", 1), (r"booking", 2)],
    "Curriculum Vitae": [(r"curriculum vitae", 6), (r"esperienze lavorative", 3), (r"esperienza professionale", 3), (r"istruzione e formazione", 3), (r"competenze", 1)],
    "Diploma": [(r"diploma", 4), (r"laurea", 3), (r"voto finale", 2), (r"universita", 1), (r"conseguito", 1)],
    "Lettera": [(r"cordiali saluti", 3), (r"distinti saluti", 3), (r"in attesa di un (vostro )?riscontro", 3), (r"oggetto:", 1)],
}

MIN_SCORE = 3

_COMPILED = {
    label: [(re.compile(r"(?<![a-z0-9])" + p), w) for p, w in kws]
    for label, kws in DOC_TYPES.items()
}


def classify(text: str) -> tuple[str, int]:
    t = norm(text)
    best_label, best_score = "", 0
    for label, kws in _COMPILED.items():
        score = 0
        for rx, w in kws:
            c = len(rx.findall(t))
            if c:
                score += w * min(c, 3)
        if score > best_score:
            best_label, best_score = label, score
    if best_score < MIN_SCORE:
        return "", best_score
    return best_label, best_score


# --------------------------------------------------------------------------
# Nomi di persona
# --------------------------------------------------------------------------
FIRST_NAMES = set((
    "andrea marco luca giuseppe giovanni antonio francesco mario luigi paolo roberto stefano alessandro davide matteo "
    "simone federico lorenzo riccardo fabio daniele giorgio massimo enrico claudio vincenzo salvatore angelo pietro carlo "
    "sergio michele gianluca giulio emanuele nicola alberto franco bruno valerio mauro maurizio gabriele filippo tommaso "
    "edoardo leonardo christian cristian diego fabrizio alessio manuel samuele ivan marcello domenico raffaele giacomo "
    "gianni gino aldo ettore renato rocco silvio tiziano umberto vittorio walter elia nicolo samuel thomas pasquale "
    "ernesto guido dario cesare orlando oscar adriano alfredo armando attilio benedetto cosimo damiano denis donato "
    "emilio fausto flavio gaetano gerardo graziano ignazio jacopo lino loris luciano manlio marino martino mattia "
    "maria anna giulia francesca chiara sara laura valentina alessandra elena martina silvia paola elisa federica "
    "roberta monica cristina simona barbara daniela stefania claudia giovanna rosa angela lucia teresa patrizia serena "
    "ilaria michela veronica alice giorgia arianna beatrice sofia aurora ginevra emma greta noemi camilla caterina "
    "carla antonella rita marta elisabetta manuela eleonora irene nicoletta lisa marina gabriella lorena raffaella "
    "sabrina tiziana katia debora jessica giada alessia erica nadia lara cinzia loredana rossella samanta samantha "
    "viviana fabiana domenica concetta carmela annamaria assunta bianca bruna carolina cecilia clara costanza "
    "diana donatella eva flavia franca gemma gianna grazia ida iolanda isabella letizia liliana lidia luisa margherita "
    "marisa mirella nella olga ornella paolina pia renata romina sandra silvana susanna tatiana tina vanessa vera "
    "vittoria wanda yuri zoe luna mia rebecca ludovica matilde lavinia"
).split())

_STOP = set((
    "data codice nato nata il via cf sesso luogo residente nascita fiscale tessera numero eta visita referto spett le "
    "spa srl medico dott dottor dottore dottoressa prof presso viale piazza corso tel telefono email pec iban fattura "
    "contratto di del della e per in con sig signor signora gentile paziente cliente utente intestatario nome cognome "
    "oggetto esame prestazione reparto ospedale struttura ambulatorio studio comune provincia anni societa azienda "
    "ditta indirizzo cap citta stato italia italiana pagina documento tipo ricetta impegnativa servizio sanitario "
    "regione azienda asl ats ausl ulss"
).split())

_W = r"[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'’]+(?![A-Za-zÀ-ÿ'’\d])"
_NAME = _W + r"(?:[ \t]+" + _W + r"){0,2}"
_LABELS = (
    r"cognome\s*(?:e|/)\s*nome|nome\s*(?:e|/)\s*cognome|paziente|assistit[oa]|intestatari[oa]|cliente|nominativo|utente|"
    r"beneficiari[oa]|dipendente|lavorator[ei]|titolare|contraente|assicurat[oa]|alunn[oa]|studente|candidat[oa]|"
    r"richiedente|signor[ae]?|sig\.?\s?ra|sig\.?|gentile|spett\.?le"
)
_PERSON_RE = re.compile(r"(?i:\b(" + _LABELS + r"))(?![A-Za-z])\.?[ \t]*[:\-]?\s{0,3}(" + _NAME + r")")
_NOME_COGNOME_FIELDS = re.compile(
    r"(?i:\bcognome)\s*[:\-]?\s*(" + _W + r")\s+(?i:nome)\s*[:\-]?\s*(" + _W + r")"
)


def _title(tok: str) -> str:
    return "'".join(p[:1].upper() + p[1:].lower() for p in tok.replace("’", "'").split("'"))


def _clean_tokens(raw: str) -> list[str]:
    out: list[str] = []
    for tok in raw.split():
        if norm(tok) in _STOP:
            break
        out.append(tok)
    return out


def _pick(tokens: list[str], surname_first: bool) -> tuple[str, str, bool]:
    low = [norm(t) for t in tokens]
    idx = [i for i, t in enumerate(low) if t in FIRST_NAMES]
    guessed = False
    if idx:
        g = idx[-1] if (surname_first and len(idx) > 1) else idx[0]
    else:
        guessed = True
        g = len(tokens) - 1 if (surname_first and len(tokens) > 1) else 0
    given = _title(tokens[g])
    rest = [_title(t) for i, t in enumerate(tokens) if i != g]
    return given, " ".join([given] + rest), guessed


def extract_person(text: str) -> tuple[str, str, bool]:
    """-> (nome, nome_cognome, incerto)."""
    m = _NOME_COGNOME_FIELDS.search(text)
    if m:
        surname, name = _title(m.group(1)), _title(m.group(2))
        if norm(surname) not in _STOP and norm(name) not in _STOP:
            return name, f"{name} {surname}", False
    for m in _PERSON_RE.finditer(text):
        label = norm(m.group(1))
        tokens = _clean_tokens(m.group(2))
        if not tokens or len(tokens[0]) < 2:
            continue
        return _pick(tokens, surname_first="cognome" in label.split()[0:1] or label.startswith("cognome"))
    return "", "", False


# --------------------------------------------------------------------------
# Date
# --------------------------------------------------------------------------
_MONTHS = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7,
           "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}
_DATE_NUM = re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?!\d)")
_DATE_TXT = re.compile(r"(?<!\d)(\d{1,2})\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})(?!\d)", re.I)


def _mk(d: int, m: int, y: int) -> str | None:
    if y < 100:
        y += 2000 if y <= (date.today().year % 100) + 1 else 1900
    try:
        dt = date(y, m, d)
    except ValueError:
        return None
    if not (1990 <= y <= date.today().year + 2):
        return None
    return dt.isoformat()


def extract_date(text: str) -> str:
    cands: list[tuple[int, str]] = []
    for m in _DATE_NUM.finditer(text):
        iso = _mk(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso:
            cands.append((m.start(), iso))
    for m in _DATE_TXT.finditer(text):
        iso = _mk(int(m.group(1)), _MONTHS[m.group(2).lower()], int(m.group(3)))
        if iso:
            cands.append((m.start(), iso))
    for pos, iso in sorted(cands):
        ctx = norm(text[max(0, pos - 30):pos])
        if "nascita" in ctx or re.search(r"\bnat[oa]\b", ctx) or "scadenza" in ctx:
            continue
        return iso
    return ""



# --------------------------------------------------------------------------
# Oggetto (prodotto/specialità) ed emittente
# --------------------------------------------------------------------------
_CATEGORIES = [
    ("TV", r"(?<![a-z0-9])(tv|televisor[ei]|smart ?tv|oled|qled|mini ?led)(?![a-z])"),
    ("Soundbar", r"soundbar"),
    ("Smartphone", r"smartphone|iphone|cellulare|galaxy (s|a|z)\d+"),
    ("Notebook", r"notebook|laptop|macbook|portatile"),
    ("PC", r"(?<![a-z])(pc|desktop|imac)(?![a-z])"),
    ("Tablet", r"tablet|ipad"),
    ("Monitor", r"(?<![a-z])monitor"),
    ("Lavatrice", r"lavatrice|lavasciuga"),
    ("Asciugatrice", r"asciugatrice"),
    ("Lavastoviglie", r"lavastoviglie"),
    ("Frigorifero", r"frigorifero|(?<![a-z])frigo(?![a-z])|congelatore"),
    ("Forno", r"(?<![a-z])forno"),
    ("Piano cottura", r"piano cottura"),
    ("Condizionatore", r"condizionatore|climatizzatore"),
    ("Aspirapolvere", r"aspirapolvere|robot aspira|scopa elettrica"),
    ("Cuffie", r"cuffie|airpods|auricolari"),
    ("Console", r"playstation|(?<![a-z])ps5|xbox|nintendo switch|console"),
    ("Fotocamera", r"fotocamera|reflex|mirrorless"),
    ("Stampante", r"stampante"),
    ("Smartwatch", r"smartwatch|apple watch"),
    ("Bicicletta", r"bicicletta|e-?bike|monopattino"),
    ("Materasso", r"materasso"),
    ("Divano", r"divano"),
    ("Occhiali", r"occhiali"),
    ("Pneumatici", r"pneumatic|(?<![a-z])gomme"),
]
_CAT_RX = [(c, re.compile(r)) for c, r in _CATEGORIES]

_BRANDS = (
    "tcl samsung lg sony apple xiaomi philips hisense panasonic bosch whirlpool dyson hp lenovo asus acer dell huawei "
    "google canon nikon beko electrolux indesit candy haier miele siemens hoover garmin jbl bose nintendo oppo realme "
    "oneplus motorola nokia microsoft logitech epson brother kenwood delonghi smeg ariston grundig sharp toshiba "
    "telefunken aiwa polaroid gopro dji fitbit michelin pirelli bridgestone continental goodyear"
).split()
_BRAND_SPECIAL = {"tcl": "TCL", "lg": "LG", "hp": "HP", "jbl": "JBL", "dji": "DJI", "oneplus": "OnePlus", "delonghi": "De'Longhi", "gopro": "GoPro"}
_BRAND_RX = [(b, re.compile(r"(?<![a-z0-9])" + b + r"(?![a-z0-9])")) for b in _BRANDS]


def _find_brand(lines: list[str]) -> str:
    blob = "\n".join(lines)
    for b, rx in _BRAND_RX:
        if rx.search(blob):
            return _BRAND_SPECIAL.get(b, b.capitalize())
    return ""


_SPECIALTIES = re.compile(
    r"(?<![a-z])(cardiolog\w*|ortoped\w*|dermatolog\w*|oculist\w*|ginecolog\w*|urolog\w*|neurolog\w*|pediatr\w*|"
    r"fisiatr\w*|otorin\w*|endocrinolog\w*|gastroenterolog\w*|odontoiatr\w*|dentist\w*|psicolog\w*|psichiatr\w*|"
    r"oncolog\w*|reumatolog\w*|pneumolog\w*|nutrizion\w*|allergolog\w*|angiolog\w*|fisioterap\w*)"
)
_MEDICAL = {"Visita medica", "Referto", "Ecografia", "Radiografia", "Risonanza magnetica", "TAC", "Ricetta medica", "Certificato medico"}


def extract_subject(text: str, doc_type: str = "") -> str:
    lines = [norm(l) for l in text.splitlines()]
    if doc_type in _MEDICAL:
        m = _SPECIALTIES.search("\n".join(lines))
        return m.group(1) if m else ""
    for cat, rx in _CAT_RX:
        for i, l in enumerate(lines):
            if rx.search(l):
                brand = _find_brand(lines[max(0, i - 1):i + 2]) or _find_brand(lines)
                return f"{cat} {brand}".strip()
    return ""


_LEGAL = re.compile(r"(?<![A-Za-z])(s\.?\s?p\.?\s?a\.?|s\.?\s?r\.?\s?l\.?s?\.?|s\.?\s?n\.?\s?c\.?|s\.?\s?a\.?\s?s\.?)(?![A-Za-z])", re.I)
_RECIPIENT = re.compile(r"^\W*(spett|cliente|intestat|destinatar|paziente|sig)", re.I)


def extract_issuer(text: str) -> str:
    for line in text.splitlines()[:30]:
        l = line.strip()
        if not l or _RECIPIENT.match(l):
            continue
        m = _LEGAL.search(l)
        if not m:
            continue
        name = (l[:m.start()] + " " + l[m.end():])
        name = re.sub(r"(?i)^\W*(ragione sociale|denominazione|societ[aà])\W*", "", name)
        name = re.sub(r"[^\w&'’ .\-]", " ", name)
        name = re.sub(r"\s+", " ", name).strip(" .-_")
        if len(name) < 2 or sum(c.isalpha() for c in name) < 2:
            continue
        if name.isupper():
            name = " ".join(w.capitalize() for w in name.split())
        return name[:40].strip()
    return ""

# --------------------------------------------------------------------------
# Risultato
# --------------------------------------------------------------------------
@dataclass
class Suggestion:
    doc_type: str = ""
    given: str = ""
    full: str = ""
    date_iso: str = ""
    score: int = 0
    guessed_name: bool = False
    title: str = ""
    source: str = "regole"
    subject: str = ""     # cosa riguarda: "TV TCL", "cardiologica"...
    issuer: str = ""      # chi emette: negozio, azienda, struttura

    @property
    def confidence(self) -> str:
        if not self.doc_type:
            return "bassa"
        if self.score >= 8 and not self.guessed_name:
            return "alta"
        return "media" if self.score >= 5 else "bassa"


def _title_from_text(text: str) -> str:
    for line in text.splitlines()[:25]:
        l = re.sub(r"\s+", " ", line).strip(" -_.:|*#")
        letters = sum(c.isalpha() for c in l)
        if letters >= 6 and len(l) <= 80 and letters / max(len(l), 1) > 0.7:
            if l.isupper():
                l = l.capitalize()
            return l[:50].strip()
    return ""


def suggest(text: str) -> Suggestion:
    label, score = classify(text)
    given, full, guessed = extract_person(text)
    return Suggestion(
        doc_type=label,
        given=given,
        full=full,
        date_iso=extract_date(text),
        score=score,
        guessed_name=guessed,
        title="" if label else _title_from_text(text),
        subject=extract_subject(text, label),
        issuer=extract_issuer(text),
    )


# --------------------------------------------------------------------------
# Composizione nome file
# --------------------------------------------------------------------------
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def sanitize(name: str, max_len: int = 120) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    name = name[:max_len].strip(" .")
    if name.lower() in _RESERVED:
        name = "_" + name
    return name


DEFAULT_TEMPLATE = "{tipo} {oggetto} {nome} {data}"
# tipi per cui, se manca l'oggetto, si usa l'emittente (es. "Fattura Unieuro")
ISSUER_TYPES = {"Fattura", "Scontrino", "Ricevuta", "Preventivo", "Contratto", "Polizza assicurativa",
                "Bolletta luce", "Bolletta gas", "Bolletta acqua", "Bolletta telefono"}


def compose(s: Suggestion, template: str = DEFAULT_TEMPLATE, name_mode: str = "first") -> str:
    tipo, oggetto = s.doc_type, s.subject
    if not tipo:
        if s.issuer or s.subject:
            tipo, oggetto = "Documento", (s.subject or s.issuer)
        else:
            tipo = s.title
    elif not oggetto and tipo in ISSUER_TYPES and "{emittente}" not in template:
        oggetto = s.issuer
    if not tipo:
        return ""
    nome = {"first": s.given, "full": s.full}.get(name_mode, "")
    out = (template.replace("{tipo}", tipo).replace("{oggetto}", oggetto).replace("{emittente}", s.issuer)
           .replace("{nome}", nome).replace("{data}", s.date_iso or ""))
    out = re.sub(r"\(\s*\)|\[\s*\]", "", out)
    out = re.sub(r"\s+", " ", out).strip(" -_.")
    return sanitize(out)
