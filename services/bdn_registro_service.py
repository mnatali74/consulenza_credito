"""
================================================================================
Servizio di estrazione dati da Registro BDN Zootecnica (Ovini, Caprini, Suini)
================================================================================

Questo modulo consente di estrarre i dati da registri di carico e scarico
aziendale per ovicaprini e suini, rilasciati dalla BDN (Banca Dati Nazionale).

Supporta:
- Estrazione anagrafica azienda (codice identificazione, CF, detentore, proprietario, indirizzo, specie)
- Estrazione tabella riepilogo animali per anno (numero ovini, caprini, suini, totale)
- Estrazione dettaglio animali singoli (codice, data nascita, sesso, razza, ingresso, uscita, destinazione, ecc.)
- Calcolo fascia di età per specie (ovini, suini, caprini)
- Verifica corrispondenza CUAA tra azienda e documento caricato

Autore: Credit Advisory Marche
================================================================================
"""

import os
import re
import json
from datetime import datetime
from typing import Dict, List, Optional, Tuple


def _pulizia_testo(txt: str) -> str:
    """Pulisce una stringa rimuovendo spazi e caratteri superflui."""
    if not txt:
        return ""
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _estrai_codice_azienda(testo: str) -> Optional[str]:
    """
    Estrae il codice identificazione azienda (CUAA) dal testo del registro.

    Cerca pattern come:
      - 'Codice di identificazione azienda: 0 0 7 A P 3 1 5'  (ovini)
      - 'Codice azienda: 007AP315'                              (suini)
    """
    testo_spaziati = re.sub(r"(\w)\s+(\w)", r"\1\2", testo)

    patterns = [
        r'Codice\s+di\s+identificazione\s+azienda\s*[:：]\s*([A-Z0-9]{6,16})',
        r'Codice\s+azienda\s*[:：]\s*([A-Z0-9]{6,16})',
        r'Codice\s+fiscale\s+dell\'allevamento\s*[:：]\s*([A-Z0-9]{11,16})',
        r'Codice\s+fiscale\s*[:：]\s*([A-Z0-9]{11,16})',
    ]

    for pattern in patterns:
        m = re.search(pattern, testo_spaziati, re.IGNORECASE)
        if m:
            val = m.group(1).strip().upper()
            if len(val) >= 11:
                return val
            return val

    return None


def _estrai_cf(testo: str) -> Optional[str]:
    """Estrae il codice fiscale dell'allevamento/detentore."""
    patterns = [
        r'Codice\s+fiscale\s+dell\'allevamento\s*[:：]\s*([A-Z0-9]{11,16})',
        r'Codice\s+fiscale\s*[:：]\s*([A-Z0-9]{11,16})',
        r'CF\s*[:：]\s*([A-Z0-9]{11,16})',
    ]
    testo_pulito = re.sub(r"(\w)\s+(\w)", r"\1\2", testo)
    for pattern in patterns:
        m = re.search(pattern, testo_pulito, re.IGNORECASE)
        if m:
            return m.group(1).strip().upper()
    return None


def _estrai_specie(testo: str) -> List[str]:
    """Estrae le specie detenute (Ovini, Caprini, Suini, Bovini)."""
    specie = []
    testo_upper = testo.upper()
    if 'OVINI' in testo_upper:
        specie.append('Ovini')
    if 'CAPRINI' in testo_upper:
        specie.append('Caprini')
    if 'SUINI' in testo_upper:
        specie.append('Suini')
    if 'BOVINI' in testo_upper:
        specie.append('Bovini')
    return specie


def _estrai_riepilogo_anni(testo: str) -> List[Dict]:
    """
    Estrae la tabella riepilogo animali per anno dal registro ovicaprini.

    Cerca righe tipo:
      Anno 2026 2025 2024 ...
      Numero Ovini 1518 1550 1603 ...
      Numero Caprini 0 0 0 ...
      Totale animali 1518 1550 1603 ...
    """
    riepilogo = []

    m_sezione = re.search(
        r'Numero complessivo di animali rilevato nel corso degli anni.*?(?=\n\n|\Z)',
        testo, re.DOTALL | re.IGNORECASE
    )
    if not m_sezione:
        return riepilogo

    sezione = m_sezione.group(0)
    righe = sezione.split('\n')

    anni = []
    dati_ovini = []
    dati_caprini = []
    dati_totale = []

    for riga in righe:
        riga_pulita = _pulizia_testo(riga)
        if not riga_pulita:
            continue

        if riga_pulita.startswith('Anno'):
            parti = riga_pulita.split()
            for p in parti[1:]:
                if p.isdigit() and len(p) == 4:
                    anni.append(int(p))

        elif 'Numero Ovini' in riga_pulita:
            parti = riga_pulita.replace('Numero Ovini', '').split()
            for p in parti:
                if p.isdigit():
                    dati_ovini.append(int(p))

        elif 'Numero Caprini' in riga_pulita:
            parti = riga_pulita.replace('Numero Caprini', '').split()
            for p in parti:
                if p.isdigit():
                    dati_caprini.append(int(p))

        elif 'Totale animali' in riga_pulita:
            parti = riga_pulita.replace('Totale animali', '').split()
            for p in parti:
                if p.isdigit():
                    dati_totale.append(int(p))

    max_len = max(len(anni), len(dati_ovini), len(dati_caprini), len(dati_totale))
    for i in range(max_len):
        anno = anni[i] if i < len(anni) else None
        ovini = dati_ovini[i] if i < len(dati_ovini) else None
        caprini = dati_caprini[i] if i < len(dati_caprini) else None
        totale = dati_totale[i] if i < len(dati_totale) else None
        if anno is not None:
            riepilogo.append({
                'anno': anno,
                'numero_ovini': ovini,
                'numero_caprini': caprini,
                'totale_animali': totale,
            })

    return riepilogo


def calcola_fascia_eta(data_nascita_str: Optional[str], data_riferimento_str: Optional[str], specie: str) -> Optional[str]:
    """
    Calcola la fascia di età di un animale in base alla data di nascita e alla data di riferimento.

    Fasce per Ovini/Caprini:
      - Agnello: 0-6 mesi
      - Agnellone: 6-12 mesi
      - Adulto: 1-4 anni
      - Anziano: >4 anni

    Fasce per Suini:
      - Suinello: 0-2 mesi
      - Grasso: 2-6 mesi
      - Adulto: >6 mesi

    Parametri:
        data_nascita_str: Stringa data (dd/mm/yyyy o similar)
        data_riferimento_str: Stringa data di riferimento (dd/mm/yyyy)
        specie: Specie animale ('Ovini', 'Caprini', 'Suini')

    Restituisce:
        Stringa con la fascia di età, o None se non calcolabile.
    """
    if not data_nascita_str:
        return None

    try:
        data_nascita = None
        for fmt in ['%d/%m/%Y', '%d/%m/%y', '%Y-%m-%d', '%d-%m-%Y']:
            try:
                data_nascita = datetime.strptime(data_nascita_str.strip(), fmt)
                break
            except ValueError:
                continue

        if data_nascita is None:
            return None

        if data_riferimento_str:
            data_rif = None
            for fmt in ['%d/%m/%Y', '%d/%m/%y', '%Y-%m-%d', '%d-%m-%Y']:
                try:
                    data_rif = datetime.strptime(data_riferimento_str.strip(), fmt)
                    break
                except ValueError:
                    continue
            if data_rif is None:
                data_rif = datetime.now()
        else:
            data_rif = datetime.now()

        eta_giorni = (data_rif - data_nascita).days
        eta_anni = eta_giorni / 365.25

        specie_upper = (specie or '').upper()

        if specie_upper in ('OVINI', 'CAPRINI'):
            if eta_giorni <= 180:
                return 'Agnello (0-6 mesi)'
            elif eta_giorni <= 365:
                return 'Agnellone (6-12 mesi)'
            elif eta_anni <= 4:
                return 'Adulto (1-4 anni)'
            else:
                return 'Anziano (>4 anni)'

        elif specie_upper == 'SUINI':
            if eta_giorni <= 60:
                return 'Suinello (0-2 mesi)'
            elif eta_giorni <= 180:
                return 'Grasso (2-6 mesi)'
            else:
                return 'Adulto (>6 mesi)'

        else:
            if eta_giorni <= 180:
                return 'Giovane (0-6 mesi)'
            elif eta_anni <= 4:
                return 'Adulto (1-4 anni)'
            else:
                return 'Anziano (>4 anni)'

    except Exception:
        return None


def _estrai_anagrafica_registro(testo: str, tipo_registro: str) -> Dict:
    """
    Estrae i dati anagrafici dell'azienda dal registro BDN.

    Restituisce un dizionario con: codice_azienda, cf, detentore, proprietario,
    indirizzo, comune, provincia, cap, specie, denominazione.
    """
    anagrafica = {
        'codice_azienda': _estrai_codice_azienda(testo),
        'cf': _estrai_cf(testo),
        'specie': _estrai_specie(testo),
        'tipo_registro': tipo_registro,
        'detentore': None,
        'proprietario': None,
        'indirizzo': None,
        'comune': None,
        'provincia': None,
        'cap': None,
        'denominazione': None,
        'localita': None,
    }

    m_det = re.search(
        r'Detentore\s*:\s*Cognome/Nome\s*o\s*Ragione Sociale\s*:\s*([^\n]+)',
        testo, re.IGNORECASE
    )
    if m_det:
        anagrafica['detentore'] = _pulizia_testo(m_det.group(1))

    m_prop = re.search(
        r'Proprietario\s*:\s*Cognome/Nome\s*o\s*Ragione Sociale\s*:\s*([^\n]+)',
        testo, re.IGNORECASE
    )
    if m_prop:
        anagrafica['proprietario'] = _pulizia_testo(m_prop.group(1))

    m_ind = re.search(
        r'Indirizzo\s*:\s*Via:\s*([^\n]+?)\s*Localita.*?:\s*([^\n]+?)\s*CAP:\s*(\d{5})\s*Comune:\s*([^\n]+?)\s*Provincia:\s*([^\n]+)',
        testo, re.IGNORECASE
    )
    if m_ind:
        anagrafica['indirizzo'] = _pulizia_testo(m_ind.group(1))
        anagrafica['localita'] = _pulizia_testo(m_ind.group(2))
        anagrafica['cap'] = m_ind.group(3).strip()
        anagrafica['comune'] = _pulizia_testo(m_ind.group(4))
        anagrafica['provincia'] = _pulizia_testo(m_ind.group(5))

    if not anagrafica['indirizzo']:
        m_ind2 = re.search(
            r'Indirizzo\s*:\s*([^\n]+?)\s*Cap:\s*(\d{5})\s*Località:\s*([^\n]+?)\s*Comune:\s*([^\n]+?)\s*Provincia:\s*([^\n]+)',
            testo, re.IGNORECASE
        )
        if m_ind2:
            anagrafica['indirizzo'] = _pulizia_testo(m_ind2.group(1))
            anagrafica['cap'] = m_ind2.group(2).strip()
            anagrafica['localita'] = _pulizia_testo(m_ind2.group(3))
            anagrafica['comune'] = _pulizia_testo(m_ind2.group(4))
            anagrafica['provincia'] = _pulizia_testo(m_ind2.group(5))

    m_den = re.search(r'Denominazione\s*[:：]\s*([^\n]+)', testo, re.IGNORECASE)
    if m_den:
        anagrafica['denominazione'] = _pulizia_testo(m_den.group(1))

    return anagrafica


def _estrai_animali_singoli_ovini(testo_pagine: List[str]) -> List[Dict]:
    """
    Estrae gli animali singoli dalla tabella del registro ovicaprini.

    Colonne: N., Data nascita, Codice Identificazione Auricolare,
             Codice Identificazione Elettronico, Data Genotipo, Specie, Sesso,
             Razza, Data Ingresso, Genotipo/Provenienza, Data di morte/vendita,
             Destinazione, Trasportatore, Mezzo trasporto, Motivi
    """
    animali = []

    pattern_riga = re.compile(
        r'^(\d+)\s+'
        r'(\d{2}/\d{2}/\d{2,4})\s+'
        r'(IT\d{9,})\s+'
        r'(038\d{9,})\s+'
        r'(\d{2}/\d{2}/\d{2})\s+'
        r'(Ovini|Caprini|Suini)\s+'
        r'([MF])\s+'
        r'(.+?)\s+'
        r'(\d{2}/\d{2}/\d{2,4})\s+'
        r'(.+?)\s+'
        r'(?:(\d{2}/\d{2}/\d{2,4})\s+)?'
        r'(.+?)$',
        re.MULTILINE
    )

    for testo in testo_pagine:
        for match in pattern_riga.finditer(testo):
            gruppi = match.groups()
            animale = {
                'numero_progressivo': gruppi[0],
                'data_nascita': gruppi[1],
                'codice_identificazione': gruppi[2],
                'codice_elettronico': gruppi[3],
                'data_genotipo': gruppi[4],
                'specie': gruppi[5],
                'sesso': gruppi[6],
                'razza': _pulizia_testo(gruppi[7]),
                'data_ingresso': gruppi[8],
                'genotipo_provenienza': _pulizia_testo(gruppi[9]),
                'data_uscita': gruppi[10] if gruppi[10] else None,
                'destinazione': _pulizia_testo(gruppi[11]) if gruppi[11] else '',
                'motivo_uscita': None,
                'trasportatore': None,
                'mezzo_trasporto': None,
            }
            animali.append(animale)

    return animali


def _estrai_animali_singoli_suini(testo_pagine: List[str]) -> List[Dict]:
    """
    Estrae gli animali singoli dalla tabella del registro suini.

    Colonne: N., Codice Identificazione Auricolare, Marchio Precedente,
             Data di nascita, Sex, Razza, Data Ingresso, Provenienza,
             Data di morte o vendita, Destinazione
    """
    animali = []

    pattern_riga = re.compile(
        r'^(\d+)\s+'
        r'(IT\d{9,})\s+'
        r'(.+?)\s+'
        r'(\d{2}/\d{2}/\d{2,4})\s+'
        r'([MF])\s+'
        r'(.+?)\s+'
        r'(\d{2}/\d{2}/\d{2,4})\s+'
        r'(.+?)\s+'
        r'(?:(\d{2}/\d{2}/\d{2,4})\s+)?'
        r'(.+?)$',
        re.MULTILINE
    )

    for testo in testo_pagine:
        for match in pattern_riga.finditer(testo):
            gruppi = match.groups()
            animale = {
                'numero_progressivo': gruppi[0],
                'codice_identificazione': gruppi[1],
                'marchio_precedente': _pulizia_testo(gruppi[2]),
                'data_nascita': gruppi[3],
                'sesso': gruppi[4],
                'razza': _pulizia_testo(gruppi[5]),
                'data_ingresso': gruppi[6],
                'provenienza': _pulizia_testo(gruppi[7]),
                'data_uscita': gruppi[8] if gruppi[8] else None,
                'destinazione': _pulizia_testo(gruppi[9]) if gruppi[9] else '',
                'specie': 'Suini',
                'codice_elettronico': None,
                'data_genotipo': None,
                'genotipo_provenienza': None,
                'motivo_uscita': None,
                'trasportatore': None,
                'mezzo_trasporto': None,
            }
            animali.append(animale)



def verifica_cuaa_match(cuaa_azienda: Optional[str], cuaa_documento: Optional[str]) -> Tuple[bool, str]:
    """
    Verifica se il CUAA/CF dell'azienda corrisponde a quello del documento.

    Parametri:
        cuaa_azienda: CUAA o CF dell'azienda dal database
        cuaa_documento: Codice identificazione azienda o CF estratto dal PDF

    Restituisce:
        Tupla (match: bool, messaggio: str)
    """
    if not cuaa_azienda or not cuaa_documento:
        return False, "Dati CUAA/CF mancanti per il confronto."

    a = re.sub(r'\s+', '', (cuaa_azienda or '')).upper().strip()
    d = re.sub(r'\s+', '', (cuaa_documento or '')).upper().strip()

    if not a or not d:
        return False, "CUAA/CF vuoto dopo normalizzazione."

    if a == d:
        return True, "CUAA/CF corrispondente."

    if a in d or d in a:
        return True, "CUAA/CF corrispondente (containment match)."

    return False, f"Difformità: azienda={a}, documento={d}."


def elabora_registro_ovini(file_path: str) -> Dict:
    """
    Elabora un PDF di Registro di Carico e Scarico per Ovini/Caprini.

    Parametri:
        file_path: Percorso del file PDF.

    Restituisce:
        Dizionario con anagrafica, riepilogo_anni, animali_singoli,
        totale_animali, tipo_registro, errore.
    """
    if not file_path or not os.path.exists(file_path):
        return {'errore': f'File non trovato: {file_path}'}

    try:
        import pdfplumber
    except ImportError:
        return {'errore': 'pdfplumber non installato.'}

    testo_pagine = []
    anagrafica = {}
    riepilogo_anni = []
    animali_singoli = []

    with pdfplumber.open(file_path) as pdf:
        for i, pagina in enumerate(pdf.pages):
            testo = pagina.extract_text() or ''
            testo_pagine.append(testo)

            if i == 0:
                anagrafica = _estrai_anagrafica_registro(testo, 'ovini')

            if not riepilogo_anni:
                riepilogo_anni = _estrai_riepilogo_anni(testo)

            # Estrae animali dalle tabelle della pagina (più robusto del regex su testo)
            try:
                tabelle = pagina.extract_tables()
                for tabella in tabelle:
                    for riga in tabella:
                        if not riga or len(riga) < 3:
                            continue
                        # Cerca righe che iniziano con numero progressivo e contengono codice IT
                        primo_campo = str(riga[0] or '').strip()
                        if not primo_campo.isdigit():
                            continue
                        # Cerca un codice IT nelle prime colonne
                        codice_it = None
                        codice_elett = None
                        for campo in riga[:6]:
                            if campo and str(campo).strip().startswith('IT'):
                                codice_it = str(campo).strip()
                                break
                        if not codice_it:
                            continue
                        for campo in riga[:6]:
                            if campo and str(campo).strip().startswith('038'):
                                codice_elett = str(campo).strip()
                                break

                        # Estrae campi per indice (basato sulla struttura tabellare tipica)
                        animale = {
                            'numero_progressivo': primo_campo,
                            'data_nascita': str(riga[1]).strip() if len(riga) > 1 and riga[1] else '',
                            'codice_identificazione': codice_it,
                            'codice_elettronico': codice_elett or '',
                            'data_genotipo': str(riga[4]).strip() if len(riga) > 4 and riga[4] else '',
                            'specie': str(riga[6]).strip() if len(riga) > 6 and riga[6] else '',
                            'sesso': str(riga[7]).strip() if len(riga) > 7 and riga[7] else '',
                            'razza': _pulizia_testo(str(riga[8])) if len(riga) > 8 and riga[8] else '',
                            'data_ingresso': str(riga[9]).strip() if len(riga) > 9 and riga[9] else '',
                            'genotipo_provenienza': _pulizia_testo(str(riga[10])) if len(riga) > 10 and riga[10] else '',
                            'data_uscita': str(riga[11]).strip() if len(riga) > 11 and riga[11] else None,
                            'destinazione': _pulizia_testo(str(riga[12])) if len(riga) > 12 and riga[12] else '',
                            'motivo_uscita': None,
                            'trasportatore': None,
                            'mezzo_trasporto': None,
                        }
                        if animale['codice_identificazione']:
                            animali_singoli.append(animale)
            except Exception:
                continue

    data_riferimento = datetime.now().strftime('%d/%m/%Y')
    for animale in animali_singoli:
        animale['fascia_eta'] = calcola_fascia_eta(
            animale.get('data_nascita'),
            data_riferimento,
            animale.get('specie', 'Ovini')
        )
        animale['data_riferimento'] = data_riferimento

    return {
        'anagrafica': anagrafica,
        'riepilogo_anni': riepilogo_anni,
        'animali_singoli': animali_singoli,
        'totale_animali': len(animali_singoli),
        'tipo_registro': 'ovini',
    }


def elabora_registro_suini(file_path: str) -> Dict:
    """
    Elabora un PDF di Registro Aziendale di Carico e Scarico di Suini.

    Parametri:
        file_path: Percorso del file PDF.

    Restituisce:
        Dizionario con stessa struttura di elabora_registro_ovini.
    """
    if not file_path or not os.path.exists(file_path):
        return {'errore': f'File non trovato: {file_path}'}

    try:
        import pdfplumber
    except ImportError:
        return {'errore': 'pdfplumber non installato.'}

    testo_pagine = []
    anagrafica = {}
    riepilogo_anni = []
    animali_singoli = []

    with pdfplumber.open(file_path) as pdf:
        for i, pagina in enumerate(pdf.pages):
            testo = pagina.extract_text() or ''
            testo_pagine.append(testo)

            if i == 0:
                anagrafica = _estrai_anagrafica_registro(testo, 'suini')

            # Estrae animali dalle tabelle della pagina
            try:
                tabelle = pagina.extract_tables()
                for tabella in tabelle:
                    for riga in tabella:
                        if not riga or len(riga) < 3:
                            continue
                        # Cerca righe che iniziano con numero progressivo e contengono codice IT
                        primo_campo = str(riga[0] or '').strip()
                        if not primo_campo.isdigit():
                            continue
                        codice_it = None
                        for campo in riga[:6]:
                            if campo and str(campo).strip().startswith('IT'):
                                codice_it = str(campo).strip()
                                break
                        if not codice_it:
                            continue

                        # Struttura tabella suini: N., Codice IT, Marchio, Data nascita, Sex, Razza, Data ingresso, Provenienza, Data uscita, Destinazione
                        animale = {
                            'numero_progressivo': primo_campo,
                            'codice_identificazione': codice_it,
                            'codice_elettronico': '',
                            'marchio_precedente': _pulizia_testo(str(riga[2])) if len(riga) > 2 and riga[2] else '',
                            'data_nascita': str(riga[3]).strip() if len(riga) > 3 and riga[3] else '',
                            'sesso': str(riga[4]).strip() if len(riga) > 4 and riga[4] else '',
                            'razza': _pulizia_testo(str(riga[5])) if len(riga) > 5 and riga[5] else '',
                            'data_ingresso': str(riga[6]).strip() if len(riga) > 6 and riga[6] else '',
                            'provenienza': _pulizia_testo(str(riga[7])) if len(riga) > 7 and riga[7] else '',
                            'data_uscita': str(riga[8]).strip() if len(riga) > 8 and riga[8] else None,
                            'destinazione': _pulizia_testo(str(riga[9])) if len(riga) > 9 and riga[9] else '',
                            'specie': 'Suini',
                            'data_genotipo': None,
                            'genotipo_provenienza': None,
                            'motivo_uscita': None,
                            'trasportatore': None,
                            'mezzo_trasporto': None,
                        }
                        if animale['codice_identificazione']:
                            animali_singoli.append(animale)
            except Exception:
                continue

    data_riferimento = datetime.now().strftime('%d/%m/%Y')
    for animale in animali_singoli:
        animale['fascia_eta'] = calcola_fascia_eta(
            animale.get('data_nascita'),
            data_riferimento,
            animale.get('specie', 'Suini')
        )
        animale['data_riferimento'] = data_riferimento

    return {
        'anagrafica': anagrafica,
        'riepilogo_anni': riepilogo_anni,
        'animali_singoli': animali_singoli,
        'totale_animali': len(animali_singoli),
        'tipo_registro': 'suini',
    }


def salva_capi_nel_db(animali: List[Dict], azienda_id: int, db_session, registro_tipo: str = 'bdn') -> Dict:
    """
    Salva gli animali singoli nel database (tabella capo_allevamento).

    Parametri:
        animali: Lista di dizionari con dati animali.
        azienda_id: ID dell'azienda nel database.
        db_session: Sessione SQLAlchemy attiva.
        registro_tipo: Tipo di registro ('ovini', 'suini', 'bdn').

    Restituisce:
        Dizionario con inserite, saltate, errori.
    """
    from models import CapoAllevamento

    inserite = 0
    saltate = 0
    errori = []

    for animale in animali:
        codice_id = animale.get('codice_identificazione') or ''
        if not codice_id:
            saltate += 1
            continue

        esistente = CapoAllevamento.query.filter_by(
            azienda_id=azienda_id,
            codice_identificazione=codice_id,
        ).first()

        if esistente:
            saltate += 1
            continue

        try:
            capo = CapoAllevamento(
                azienda_id=azienda_id,
                specie=animale.get('specie'),
                codice_identificazione=codice_id,
                codice_elettronico=animale.get('codice_elettronico'),
                data_nascita=animale.get('data_nascita'),
                sesso=animale.get('sesso'),
                razza=animale.get('razza'),
                data_ingresso=animale.get('data_ingresso'),
                data_uscita=animale.get('data_uscita'),
                motivo_uscita=animale.get('motivo_uscita'),
                destinazione=animale.get('destinazione'),
                trasportatore=animale.get('trasportatore'),
                mezzo_trasporto=animale.get('mezzo_trasporto'),
                data_riferimento=animale.get('data_riferimento'),
                fascia_eta=animale.get('fascia_eta'),
                registro_tipo=registro_tipo,
                numero_progressivo=animale.get('numero_progressivo'),
                dati_extra=json.dumps({
                    'genotipo_provenienza': animale.get('genotipo_provenienza'),
                    'marchio_precedente': animale.get('marchio_precedente'),
                    'provenienza': animale.get('provenienza'),
                }, ensure_ascii=False) if any([
                    animale.get('genotipo_provenienza'),
                    animale.get('marchio_precedente'),
                    animale.get('provenienza'),
                ]) else None,
            )
            db_session.add(capo)
            inserite += 1
        except Exception as e:
            errori.append(f'Errore capo {codice_id}: {str(e)}')

    try:
        db_session.commit()
    except Exception as e:
        db_session.rollback()
        errori.append(f'Errore commit: {str(e)}')

    return {
        'inserite': inserite,
        'saltate': saltate,
        'errori': errori,
    }