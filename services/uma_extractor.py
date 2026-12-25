"""
================================================================================
Estrae dati dal PDF UMA (Anagrafe Macchine Agricole Regione Marche)
================================================================================

Questo modulo estrae i dati di macchine e attrezzature agricole da documenti
PDF UMA, includendo:
- Anagrafica azienda (CUAA, P.IVA, ragione sociale, indirizzo, PEC, telefono)
- Dati tecnici di ogni macchina (marca, modello, targa, potenza, consumi, ecc.)
- Dati di utilizzo (data carico, tipo uso, possesso, scadenza contratto)

Gestisce due formati di PDF:
1. Formato con blocco strutturato "Marca: ... Modello: ... Matr. Telaio: ..."
2. Formato a colonne con intestazione e valori su riga successiva

Autore: Credit Advisory Marche
================================================================================
"""
import re
from datetime import datetime
import pdfplumber

def pulisci(txt):
    """
    Pulisce una stringa rimuovendo newline e spazi doppi.

    Parametri:
        txt: Stringa da pulire (può essere None).

    Restituisce:
        Stringa pulita, oppure stringa vuota se l'input è None o vuoto.
    """
    if not txt:
        return ""
    txt = txt.replace("\n", " ")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def trova_campo(testo, pattern, default="N/D"):
    """
    Cerca un pattern regex nel testo e restituisce il primo gruppo catturato.

    Parametri:
        testo (str): Testo in cui cercare.
        pattern (str): Espressione regolare con almeno un gruppo di cattura.
        default (str): Valore restituito se non c'è match (default: "N/D").

    Restituisce:
        Il contenuto del primo gruppo catturato, oppure default.
    """
    m = re.search(pattern, testo, re.IGNORECASE)
    return m.group(1).strip() if m else default


def estrai_anagrafica_uma(testo_pagina1):
    """
    Estrae i dati anagrafici dell'azienda dalla prima pagina del PDF UMA.

    Recupera: CUAA, P.IVA, ragione sociale, forma giuridica, indirizzo,
    comune, PEC, telefono.

    Parametri:
        testo_pagina1 (str): Testo della prima pagina del PDF UMA.

    Restituisce:
        dict con i dati anagrafici estratti.
    """
    anag = {}
    anag['cuaa'] = pulisci(trova_campo(testo_pagina1, r'CUAA\s*\([^)]*\)[^\n]*\n\s*([A-Z0-9]{11,})'))
    anag['partita_iva'] = pulisci(trova_campo(testo_pagina1, r'Partita\s+IVA\s*/\s*Codice\s+Fiscale\s*([A-Z0-9]+)'))
    anag['denominazione'] = pulisci(trova_campo(testo_pagina1, r'RAGIONE\s+SOCIALE\s*\n\s*([^\n]+)'))
    anag['forma_giuridica'] = pulisci(trova_campo(testo_pagina1, r'FORMA\s+GIURIDICA\s*\n\s*([^\n]+)'))
    anag['indirizzo'] = pulisci(trova_campo(testo_pagina1, r'INDIRIZZO\s+E\s+NUMERO\s+CIVICO\s*\n\s*([^\n]+)'))
    anag['comune'] = pulisci(trova_campo(testo_pagina1, r'COMUNE\s+PROV\s+C\.A\.P\.\s*\n\s*([^\n]+)'))
    anag['pec'] = pulisci(trova_campo(testo_pagina1, r'INDIRIZZO\s+EMAIL\s+INDIRIZZO\s+PEC\s*\n\s*[^\n]+\s+([^\n]+)'))
    anag['telefono'] = pulisci(trova_campo(testo_pagina1, r'NUMERO\s+TELEFONO\s*\n\s*([^\n]+)'))
    return anag

def estrai_da_testo_pagina(testo):
    """
    Estrae i dati di una singola macchina dal testo di una pagina UMA.

    Supporta due formati:
    1. Blocco strutturato "Marca: ... Modello: ... Matr. Telaio: ..."
    2. Formato a colonne (gestito da _parsing_colonne)

    Parametri:
        testo (str): Testo della pagina UMA relativa a una macchina.

    Restituisce:
        dict con campi: tipologia, marca, targa, matricola, telaio, trazione,
        potenza_cv, potenza_kw, consumi_gasolio_l, tipo_carburante, data_carico,
        anno, tipo_uso, tipo_possesso, in_uso_ditta_proprietaria,
        scadenza_contratto, valore.
    """
    dati = {}
    # Tipologia esistente (prima riga con Tipologia:)
    m = re.search(r'(?:ATTREZZATURE|MACCHINE OPERATRICI|MACCHINARI AGRICOLI|VEICOLO)\s*-\s*Tipologia:\s*([^\n]+)', testo)
    dati['tipologia'] = pulisci(m.group(1)) if m else "N/D"
    dati['marca'] = 'N/D'
    dati['targa'] = 'N/D'

    # Parsing strutturato blocco: Marca: ... Modello: ... Matr. Telaio: ...
    m = re.search(r'Marca\s*:\s*(.*?)\s*Modello\s*:\s*(.*?)\s*Matr\.?\s*Telaio\s*:\s*(.*)', testo, re.IGNORECASE | re.DOTALL)
    if m:
        marca_val = pulisci(m.group(1))
        modello_agg = pulisci(m.group(2))
        targa_val = pulisci(m.group(3))

        # Marca: se vuoto o solo etichette residue -> N/D
        etichette = {'N/D', '', 'Marca', 'Modello', 'Matr', 'Telaio', 'Targa', 'Peso', 'Tara', 'Trazione', 'Rimorchio'}
        if not marca_val or marca_val in etichette:
            marca_val = 'N/D'
        dati['marca'] = marca_val

        # Tipologia: concatenare esistente + aggiuntivo, deduplicare parole duplicate consecutive
        if modello_agg and modello_agg not in etichette:
            base = dati['tipologia'] if dati['tipologia'] != 'N/D' else ''
            combinato = f"{base} {modello_agg}".strip()
            parole = combinato.split()
            dedup = []
            for p in parole:
                if not dedup or dedup[-1] != p:
                    dedup.append(p)
            dati['tipologia'] = ' '.join(dedup) if dedup else 'N/D'
        else:
            dati['tipologia'] = dati['tipologia'] if dati['tipologia'] != 'N/D' else 'N/D'

        # Targa: valore dopo Matr. Telaio:
        if not targa_val or targa_val in etichette:
            targa_val = 'N/D'
        dati['targa'] = targa_val
    else:
        # Parsing formato colonne: intestazione "Modello Marca Matricola Telaio Trazione Targa Peso Tara"
        # seguita dai valori su riga successiva
        _parsing_colonne(testo, dati)

    # Helper: verifica se un valore catturato è solo un'etichetta di colonna
    ETICHETTE_COLONNA = {
        'Modello', 'Marca', 'Matricola', 'Telaio', 'Trazione', 'Targa', 'Peso', 'Tara',
        'Rimorchio', 'MOTORE', 'UTILIZZO', 'PROVENIENZA', 'SCARICO', 'DOCUMENTI',
        'Nessun', 'elemento', 'presente', 'CARICATO', 'SCARICATO', 'VEICOLO',
        'Potenza', 'cavalli', 'Kilowatt', 'Consumo', 'Orario', 'Tipo', 'Carburante',
        'Data', 'Contratto', 'Nuovo/usato', 'Anno', 'prima', 'Iscrizione', 'precedente', 'targa'
    }

    def _estrai_campo(pattern, default="N/D"):
        mm = re.search(pattern, testo)
        if not mm:
            return default
        val = pulisci(mm.group(1))
        # Se il valore è esattamente un'etichetta di colonna o ne contiene solo, scarta
        parole_val = val.split()
        if parole_val and all(p.upper() in {e.upper() for e in ETICHETTE_COLONNA} for p in parole_val):
            return default
        return val if val else default

    # Matricola
    dati['matricola'] = _estrai_campo(r'Matricola\s+([^\n]{0,60})')

    # Telaio
    dati['telaio'] = _estrai_campo(r'Telaio\s+([^\n]{0,60})')

    # Trazione
    dati['trazione'] = _estrai_campo(r'Trazione\s+([^\n]{0,60})')

    # Targa (fallback solo se non già estratta dal blocco Marca/Modello/Telaio)
    mm = re.search(r'Targa\s+([^\n]{0,60})', testo)
    if mm:
        val_targa = pulisci(mm.group(1))
        parole_val = val_targa.split()
        if dati['targa'] == 'N/D' and not (parole_val and all(p.upper() in {e.upper() for e in ETICHETTE_COLONNA} for p in parole_val)):
            dati['targa'] = val_targa if val_targa else 'N/D'

    dati['potenza_cv'] = _estrai_campo(r'Potenza\s+cavalli\s+([^\n]{0,30})')
    dati['potenza_kw'] = _estrai_campo(r'Potenza\s+Kilowatt\s+([^\n]{0,30})')
    dati['consumi_gasolio_l'] = _estrai_campo(r'Consumo\s+Orario\s+([^\n]{0,30})')
    dati['tipo_carburante'] = _estrai_campo(r'Tipo\s+Carburante\s+([^\n]{0,60})')

    m = re.search(r'Data\s+di\s+carico.*?(\d{2}/\d{2}/\d{4})', testo, re.DOTALL)
    dati['data_carico'] = m.group(1) if m else "N/D"

    # Calcolo anno: differenza tra anno corrente e anno di carico
    anno_calc = 'N/D'
    if dati.get('data_carico') and dati['data_carico'] != 'N/D':
        m_anno = re.search(r'(\d{4})', dati['data_carico'])
        if m_anno:
            anno_corrente = datetime.now().year
            anno_calc = str(anno_corrente - int(m_anno.group(1)))
    dati['anno'] = anno_calc

    # Parsing coordinato blocco UTILIZZO: intestazioni su una riga, valori sulla successiva
    # Esempio:
    #   UTILIZZO
    #   Data di carico Tipo di uso Tipo di Possesso In uso Ditta Proprietaria Scadenza
    #   Contratto
    #   17/12/2020 Conto proprio PROPRIETA SI
    m_utilizzo = re.search(
        r'UTILIZZO.*?(\d{2}/\d{2}/\d{4})\s+(.+?)\s+(\S+)\s+(SI|NO)\b',
        testo, re.DOTALL
    )
    if m_utilizzo:
        if dati.get('data_carico') == 'N/D':
            dati['data_carico'] = m_utilizzo.group(1)
        dati['tipo_uso'] = pulisci(m_utilizzo.group(2))
        dati['tipo_possesso'] = m_utilizzo.group(3)
        dati['in_uso_ditta_proprietaria'] = m_utilizzo.group(4)
    else:
        # Fallback: singole regex (potrebbero catturare intestazioni su PDF diversi)
        dati['tipo_uso'] = _estrai_campo(r'Tipo\s+di\s+uso\s+([^\n]{0,60})')
        dati['tipo_possesso'] = _estrai_campo(r'Tipo\s+di\s+Possesso\s+([^\n]{0,60})')
        dati['in_uso_ditta_proprietaria'] = _estrai_campo(r'In\s+uso\s+Ditta\s+Proprietaria\s+([^\n]{0,10})')
    m = re.search(r'Scadenza\s+Contratto.*?(\d{2}/\d{2}/\d{4})', testo, re.DOTALL)
    dati['scadenza_contratto'] = m.group(1) if m else "N/D"

    # Campo Valore (es. valore economico del mezzo)
    m = re.search(r'Valore\s*:\s*([^\n]{0,60})', testo, re.IGNORECASE)
    dati['valore'] = pulisci(m.group(1)) if m else "N/D"

    return dati


def _parsing_colonne(testo, dati):
    """
    Estrae Marca e Targa dal formato colonne del PDF UMA.

    Cerca l'intestazione 'Modello Marca Matricola Telaio Trazione Targa Peso Tara'
    seguita dai valori su riga successiva.

    Parametri:
        testo (str): Testo della pagina UMA.
        dati (dict): Dizionario dati da aggiornare con marca e targa trovate.
    """
    m_col = re.search(r'Modello\s+Marca\s+Matricola\s+Telaio\s+Trazione\s+Targa\s+Peso\s+Tara', testo, re.IGNORECASE)
    if not m_col:
        return

    after = testo[m_col.end():]
    # Taglia alla prossima sezione (MOTORE, UTILIZZO, ecc.)
    after = re.split(r'MOTORE|UTILIZZO|PROVENIENZA|SCARICO|DOCUMENTI', after, maxsplit=1)[0]
    after = pulisci(after)
    # Rimuove residue di intestazione secondaria
    after = re.sub(r'Rimorchio\s+Rimorchio\s*', '', after)

    tokens = after.split()
    if len(tokens) < 2:
        return

    # Primo token = Modello (ignorato, già abbiamo la tipologia)
    # Cerco Marca: token maiuscoli consecutivi dopo il primo
    # e Targa: pattern alfanumerico con slash o simile
    marca_tokens = []
    targa_val = 'N/D'

    i = 1
    while i < len(tokens):
        t = tokens[i]
        # Pattern targa: alfanumerico con slash, oppure 2 lettere + cifre
        if re.match(r'^[A-Z0-9]+[/\-][A-Z0-9]+$', t) or re.match(r'^[A-Z]{2}\d+', t):
            targa_val = t
            break
        # Token che sembra etichetta di colonna -> salta
        if t.upper() in {'MATRICOLA', 'TELAIO', 'TRAZIONE', 'PESO', 'TARA', 'RIMORCHIO', 'VEICOLO', 'MOTORE', 'UTILIZZO'}:
            i += 1
            continue
        marca_tokens.append(t)
        i += 1

    if marca_tokens:
        dati['marca'] = ' '.join(marca_tokens)
    if targa_val != 'N/D':
        dati['targa'] = targa_val


def elabora_pdf_uma(file_path):
    """
    Elabora un PDF UMA e restituisce anagrafica azienda e elenco macchine.

    Scorre tutte le pagine del PDF:
    - Pagina 0: estrae l'anagrafica azienda
    - Pagine successive: estrae i dati di ogni macchina (saltando quelle scaricate)

    Parametri:
        file_path (str): Percorso del file PDF UMA.

    Restituisce:
        dict con chiavi: anagrafica (dict), macchine (list[dict]).

    Solleva:
        FileNotFoundError: Se il file non esiste.
    """
    import os
    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError(f"File non trovato: {file_path}")

    macchine = []
    anagrafica = {}

    with pdfplumber.open(file_path) as pdf:
        for i, pagina in enumerate(pdf.pages):
            testo = pagina.extract_text() or ""
            if i == 0:
                anagrafica = estrai_anagrafica_uma(testo)
            if 'MACCHINARIO' in testo and 'Num.' in testo:
                # Controllo SCARICO: se c'è una data dopo SCARICO, la macchina è dismessa -> salta
                m_scarico = re.search(r'SCARICO.*?(\d{2}/\d{2}/\d{4})', testo, re.IGNORECASE | re.DOTALL)
                if m_scarico:
                    continue
                m_num = re.search(r'MACCHINARIO\s*Num\.\s*(\d+)', testo)
                num_macchinario = m_num.group(1) if m_num else str(i + 1)
                dati_macchina = estrai_da_testo_pagina(testo)
                dati_macchina['num_macchinario'] = num_macchinario
                dati_macchina['pagina'] = i + 1
                macchine.append(dati_macchina)

    return {'anagrafica': anagrafica, 'macchine': macchine}


def salva_json(risultato, output_path="uma_aziendale.json"):
    """
    Salva il risultato dell'estrazione UMA su file JSON.

    Parametri:
        risultato (dict): Dizionario con anagrafica e macchine.
        output_path (str): Percorso del file di output
            (default: uma_aziendale.json).
    """
    import json
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(risultato, f, ensure_ascii=False, indent=2)
