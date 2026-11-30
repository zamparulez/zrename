from zrename.namer import suggest, compose, sanitize, extract_date

VISITA = """
STUDIO MEDICO ASSOCIATO
REFERTO DI VISITA CARDIOLOGICA
Paziente: ROSSI ANDREA   Data di nascita: 01/02/1985
Data visita: 12/03/2024
Anamnesi: nulla di rilevante. Esame obiettivo nella norma. Diagnosi: nessuna.
"""

FATTURA = """
Spett.le Bianchi Maria
FATTURA N. 123 del 5 aprile 2024
Imponibile 100,00 IVA 22% Totale fattura 122,00
"""

BOLLETTA = """
Bolletta energia elettrica   POD IT001E123
Intestatario: Giulia Verdi
Consumi 250 kWh   Potenza impegnata 3 kW   emessa il 02/05/2023
"""

def test_visita():
    s = suggest(VISITA)
    assert s.doc_type == "Visita medica"
    assert compose(s, "{tipo} {nome}") == "Visita medica Andrea"
    assert compose(s) == "Visita medica cardiologica Andrea 2024-03-12"
    assert s.date_iso == "2024-03-12"       # non la data di nascita
    assert compose(s, "{tipo} {nome} {data}", "full") == "Visita medica Andrea Rossi 2024-03-12"

def test_fattura():
    s = suggest(FATTURA)
    assert s.doc_type == "Fattura"
    assert compose(s, "{tipo} {nome}") == "Fattura Maria"
    assert s.date_iso == "2024-04-05"

def test_bolletta():
    s = suggest(BOLLETTA)
    assert s.doc_type == "Bolletta luce"
    assert compose(s, "{tipo} {nome} {data}") == "Bolletta luce Giulia 2023-05-02"

def test_sanitize():
    assert sanitize('a<b>:"c"/d?') == "abcd"
    assert sanitize("CON") == "_CON"

def test_unknown_uses_title():
    s = suggest("Regolamento interno del condominio Aurora\nxxxx")
    assert compose(s).startswith("Regolamento interno")

SCONTRINO = """
UNIEURO S.P.A.
Via Piero Maroncelli 10 Forli
DOCUMENTO COMMERCIALE di vendita o prestazione
CAVO HDMI 2M            12,90
TV LED 55" 55C645 TCL  599,00
TOTALE COMPLESSIVO     611,90
Pagamento elettronico  611,90
12-05-2024
"""

def test_scontrino_tv():
    s = suggest(SCONTRINO)
    assert s.doc_type == "Scontrino"
    assert s.issuer == "Unieuro"
    assert compose(s) == "Scontrino TV TCL 2024-05-12"
    assert compose(s, "{tipo} {emittente} {oggetto}") == "Scontrino Unieuro TV TCL"

if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok", n)
