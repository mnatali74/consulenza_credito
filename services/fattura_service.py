"""
================================================================================
Servizio per l'estrazione e gestione delle fatture elettroniche
================================================================================

Questo modulo consente di estrarre dati da file XML FatturaPA (formato SDI)
e da archivi ZIP organizzati per anno/tipo (emesse/ricevute).

Supporta:
- Parsing di file XML FatturaPA v1.2
- Estrazione di anagrafica cedente/cessionario, dati documento, righe, pagamenti
- Filtro automatico per CF/P.IVA/CUAA dell'azienda
- Salvataggio nel database evitando duplicati (numero + anno)

Autore: Credit Advisory Marche
================================================================================
"""
import zipfile
import os
import re
import xml.etree.ElementTree as ET
from typing import List, Dict, Optional

# Namespace FatturaPA v1.2
NS = {'ns3': 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'}


def _find_local(elem, tag_name):
    """
    Trova un elemento figlio per nome locale ignorando il namespace XML.

    Utile per navigare i documenti FatturaPA che usano namespace complessi
    (es. {http://...}FatturaElettronicaHeader).

    Parametri:
        elem: Elemento XML genitore.
        tag_name (str): Nome del tag da cercare (senza namespace).

    Restituisce:
        L'elemento figlio trovato, oppure None se non esiste.
    """
    if elem is None:
        return None
    for child in elem:
        tag = child.tag
        if '}' in tag:
            tag = tag.split('}')[-1]
        if tag == tag_name:
            return child
    return None


def _findall_local(elem, tag_name):
    """
    Trova tutti gli elementi figli con un dato nome locale, ignorando il namespace.

    Parametri:
        elem: Elemento XML genitore.
        tag_name (str): Nome del tag da cercare (senza namespace).

    Restituisce:
        Lista di elementi figlio corrispondenti.
    """
    if elem is None:
        return []
    result = []
    for child in elem:
        tag = child.tag
        if '}' in tag:
            tag = tag.split('}')[-1]
        if tag == tag_name:
            result.append(child)
    return result


def _get_text(elem, path):
    """
    Estrae il testo da un elemento XML seguendo un percorso di nomi locali.

    Il percorso è una stringa con nomi separati da '/' (es. 'DatiAnagrafici/Anagrafica/Denominazione').

    Parametri:
        elem: Elemento XML di partenza.
        path (str): Percorso dei tag separati da '/'.

    Restituisce:
        Il testo dell'elemento trovato, oppure None se il percorso non esiste.
    """
    if elem is None:
        return None
    parts = path.split('/')
    current = elem
    for part in parts:
        current = _find_local(current, part)
        if current is None:
            return None
    if current.text:
        return current.text.strip()
    return None


def _get_float(val):
    """
    Converte un valore in float, gestendo None e stringhe vuote.

    Parametri:
        val: Valore da convertire (stringa o numero).

    Restituisce:
        float o None se la conversione non è possibile.
    """
    if val is None or val == '':
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _get_int(val):
    """
    Converte un valore in int, gestendo None e stringhe vuote.

    Parametri:
        val: Valore da convertire (stringa o numero).

    Restituisce:
        int o None se la conversione non è possibile.
    """
    if val is None or val == '':
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def _estrai_dati_anagrafici(dati_anagrafici_elem):
    """
    Estrae i dati anagrafici (cedente o cessionario) da un elemento XML.

    Recupera IdFiscaleIVA (paese e codice), CodiceFiscale e i dati
    anagrafici (denominazione o nome/cognome).

    Parametri:
        dati_anagrafici_elem: Elemento XML 'DatiAnagrafici'.

    Restituisce:
        dict con chiavi: id_paese, id_codice, codice_fiscale, denominazione, nome, cognome.
    """
    if dati_anagrafici_elem is None:
        return {}
    id_fiscale = _find_local(dati_anagrafici_elem, 'IdFiscaleIVA')
    id_paese = None
    id_codice = None
    if id_fiscale is not None:
        id_paese = _get_text(id_fiscale, 'IdPaese')
        id_codice = _get_text(id_fiscale, 'IdCodice')
    codice_fiscale = _get_text(dati_anagrafici_elem, 'CodiceFiscale')
    anagrafica = _find_local(dati_anagrafici_elem, 'Anagrafica')
    denominazione = None
    nome = None
    cognome = None
    if anagrafica is not None:
        denominazione = _get_text(anagrafica, 'Denominazione')
        nome = _get_text(anagrafica, 'Nome')
        cognome = _get_text(anagrafica, 'Cognome')
    return {
        'id_paese': id_paese,
        'id_codice': id_codice,
        'codice_fiscale': codice_fiscale,
        'denominazione': denominazione,
        'nome': nome,
        'cognome': cognome,
    }


def parse_fattura_xml(xml_content: str) -> Optional[Dict]:
    """
    Parsa un file XML FatturaPA ed estrae tutti i dati rilevanti.

    Estrae:
    - Dati documento (tipo, data, numero, importo totale, divisa)
    - Anagrafica cedente e cessionario
    - Righe di dettaglio (descrizione, quantità, prezzo, IVA)
    - Dati di pagamento (condizioni, modalità)

    Parametri:
        xml_content (str): Contenuto testuale del file XML FatturaPA.

    Restituisce:
        dict con i dati estratti, oppure dict con chiave 'errore' in caso di parsing fallito.
    """
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as e:
        return {'errore': f'Errore parsing XML: {str(e)}'}

    # Root è già l'elemento FatturaElettronica (con o senza namespace)
    fattura_eletronica = root

    header = _find_local(fattura_eletronica, 'FatturaElettronicaHeader')
    body = _find_local(fattura_eletronica, 'FatturaElettronicaBody')

    cedente = None
    if header is not None:
        cedente_elem = _find_local(header, 'CedentePrestatore')
        if cedente_elem is not None:
            cedente = _estrai_dati_anagrafici(_find_local(cedente_elem, 'DatiAnagrafici'))

    cessionario = None
    if header is not None:
        cessionario_elem = _find_local(header, 'CessionarioCommittente')
        if cessionario_elem is not None:
            cessionario = _estrai_dati_anagrafici(_find_local(cessionario_elem, 'DatiAnagrafici'))
    data_fattura = None
    numero = None
    importo_totale = None
    divisa = 'EUR'

    # ---------------------------------------------------------------
    # Estrazione dati documento dal blocco DatiGeneraliDocumento
    # ---------------------------------------------------------------
    if body is not None:
        dati_generali = _find_local(body, 'DatiGenerali')
        if dati_generali is not None:
            dgd = _find_local(dati_generali, 'DatiGeneraliDocumento')
            if dgd is not None:
                tipo_documento = _get_text(dgd, 'TipoDocumento')
                divisa = _get_text(dgd, 'Divisa') or 'EUR'
                data_fattura = _get_text(dgd, 'Data')
                numero = _get_text(dgd, 'Numero')
                importo_totale = _get_float(_get_text(dgd, 'ImportoTotaleDocumento'))

    righe = []
    # ---------------------------------------------------------------
    # Estrazione righe di dettaglio dal blocco DatiBeniServizi
    # ---------------------------------------------------------------
    if body is not None:
        dbs = _find_local(body, 'DatiBeniServizi')
        if dbs is not None:
            for linea in _findall_local(dbs, 'DettaglioLinee'):
                    riga = {
                        'numero_linea': _get_int(_get_text(linea, 'NumeroLinea')),
                        'descrizione': _get_text(linea, 'Descrizione'),
                        'quantita': _get_float(_get_text(linea, 'Quantita')),
                        'unita_misura': _get_text(linea, 'UnitaMisura'),
                        'prezzo_unitario': _get_float(_get_text(linea, 'PrezzoUnitario')),
                        'prezzo_totale': _get_float(_get_text(linea, 'PrezzoTotale')),
                        'aliquota_iva': _get_float(_get_text(linea, 'AliquotaIVA')),
                    }
                    righe.append(riga)

    condizioni_pagamento = None
    modalita_pagamento = None
    # ---------------------------------------------------------------
    # Estrazione dati pagamento dal blocco DatiPagamento
    # ---------------------------------------------------------------
    if body is not None:
        dp = _find_local(body, 'DatiPagamento')
        if dp is not None:
            condizioni_pagamento = _get_text(dp, 'CondizioniPagamento')
            dettaglio_pag = _find_local(dp, 'DettaglioPagamento')
            if dettaglio_pag is not None:
                modalita_pagamento = _get_text(dettaglio_pag, 'ModalitaPagamento')

    return {
        'tipo_documento': tipo_documento,
        'data': data_fattura,
        'numero': numero,
        'importo_totale': importo_totale,
        'divisa': divisa,
        'cedente_prestatore': cedente,
        'cessionario_committente': cessionario,
        'condizioni_pagamento': condizioni_pagamento,
        'modalita_pagamento': modalita_pagamento,
        'righe': righe,
    }


def estrai_fatture_da_zip(zip_path: str, azienda_cf_piva: str = None) -> List[Dict]:
    """
    Estrae tutte le fatture da un archivio ZIP contenente file XML FatturaPA.
    Organizza per anno e tipo (emesse/ricevute).
    Se azienda_cf_piva è fornito, filtra solo le fatture dove l'azienda è cedente o cessionario.
    """
    risultati = []
    if not os.path.exists(zip_path):
        return [{'errore': f'Archivio non trovato: {zip_path}'}]

    with zipfile.ZipFile(zip_path, 'r') as z:
        for name in z.namelist():
            if name.endswith('/'):
                continue
            if not name.lower().endswith('.xml'):
                continue
            if 'informazioni_associate' in name:
                continue

            try:
                content = z.read(name).decode('utf-8', errors='replace')
                fattura = parse_fattura_xml(content)
                if fattura and 'errore' not in fattura:
                    tipo = 'ricevute' if 'ricevute' in name.lower() else 'emesse'
                    anno = None
                    match_anno = re.search(r'/(\d{4})/', name)
                    if match_anno:
                        anno = int(match_anno.group(1))

                    fattura['file_path'] = name
                    fattura['tipo'] = tipo
                    fattura['anno'] = anno
                    fattura['xml_content'] = content

                    if azienda_cf_piva:
                        cedente = fattura.get('cedente_prestatore', {}) or {}
                        cessionario = fattura.get('cessionario_committente', {}) or {}
                        match = False
                        for campo in ['id_codice', 'codice_fiscale']:
                            if cedente.get(campo) == azienda_cf_piva or cessionario.get(campo) == azienda_cf_piva:
                                match = True
                                break
                        if not match:
                            continue

                    risultati.append(fattura)
            except Exception as e:
                risultati.append({'errore': f'Errore file {name}: {str(e)}', 'file': name})

    return risultati


def salva_fatture_nel_db(fatture: List[Dict], azienda_id: int, db_session) -> Dict:
    """
    Salva le fatture estratte nel database, evitando duplicati.
    Restituisce un riepilogo dell'operazione.
    """
    from models import Fattura, RigaFattura

    inserite = 0
    saltate = 0
    errori = []

    for fattura in fatture:
        if 'errore' in fattura:
            errori.append(fattura['errore'])
            continue

        numero = fattura.get('numero')
        data = fattura.get('data')
        anno = fattura.get('anno') or (int(data[:4]) if data else None)

        esistente = Fattura.query.filter_by(
            azienda_id=azienda_id,
            numero=numero,
            anno=anno
        ).first()
        if esistente:
            saltate += 1
            continue

        try:
            f = Fattura(
                azienda_id=azienda_id,
                numero=numero,
                data=data,
                tipo=fattura.get('tipo'),  # 'emesse' o 'ricevute'
                tipo_documento=fattura.get('tipo_documento'),  # tipo documento XML (TD01, TD02, ...)
                importo=fattura.get('importo_totale'),
                fornitore_cliente=fattura.get('cessionario_committente', {}).get('denominazione')
                              or fattura.get('cedente_prestatore', {}).get('denominazione'),
                xml_sdi=fattura.get('xml_content'),
                anno=anno,
            )
            db_session.add(f)
            db_session.flush()

            for riga in fattura.get('righe', []):
                rf = RigaFattura(
                    fattura_id=f.id,
                    numero_linea=riga.get('numero_linea'),
                    descrizione=riga.get('descrizione'),
                    quantita=riga.get('quantita'),
                    unita_misura=riga.get('unita_misura'),
                    prezzo_unitario=riga.get('prezzo_unitario'),
                    prezzo_totale=riga.get('prezzo_totale'),
                    aliquota_iva=riga.get('aliquota_iva'),
                )
                db_session.add(rf)

            inserite += 1
        except Exception as e:
            db_session.rollback()
            errori.append(f'Errore fattura {numero}: {str(e)}')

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