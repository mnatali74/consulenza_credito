"""
Estrae dati da Visura Catastale / Visura Camerale per soggetto.
Estrae beni immobili (fabbricati e terreni) con relativi proprietari, diritti reali e quote.
Supporta sia singoli PDF che archivi ZIP con più PDF.
"""
import os
import re
import io
import zipfile
import pdfplumber
from typing import Any, Dict, List, Optional, Tuple, Union


def pulisci(txt):
    if not txt:
        return ""
    txt = txt.replace("\n", " ")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def trova_campo(testo, pattern, default="N/D"):
    m = re.search(pattern, testo, re.IGNORECASE)
    return m.group(1).strip() if m else default


def estrai_soggetto(testo_pagina1):
    """
    Estrae i dati del soggetto individuato dalla visura catastale.

    Recupera: nome, codice fiscale, comune/data di nascita, numero visura,
    data visura.

    Parametri:
        testo_pagina1 (str): Testo della prima pagina della visura.

    Restituisce:
        dict con chiavi: nome, cf, comune_nascita, data_nascita,
        numero_visura, data_visura.
    """
    soggetto = {}

    m_nome = re.search(r'Soggetto individuato\s+([^\(]+?)\s*\(CF:\s*([^\)]+)\)', testo_pagina1)
    if m_nome:
        soggetto['nome'] = pulisci(m_nome.group(1))
        soggetto['cf'] = m_nome.group(2).strip()
    else:
        soggetto['nome'] = 'N/D'
        soggetto['cf'] = 'N/D'

    m_nascita = re.search(r'nata\s+in\s+([^\)]+?)\s*\([^)]*\)\s*il\s*(\d{2}/\d{2}/\d{4})', testo_pagina1)
    if m_nascita:
        soggetto['comune_nascita'] = pulisci(m_nascita.group(1))
        soggetto['data_nascita'] = m_nascita.group(2)
    else:
        m_nascita2 = re.search(r'nato\s+in\s+([^\)]+?)\s*\([^)]*\)\s*il\s*(\d{2}/\d{2}/\d{4})', testo_pagina1)
        if m_nascita2:
            soggetto['comune_nascita'] = pulisci(m_nascita2.group(1))
            soggetto['data_nascita'] = m_nascita2.group(2)
        else:
            soggetto['comune_nascita'] = 'N/D'
            soggetto['data_nascita'] = 'N/D'

    m_visura = re.search(r'Visura\s+n[:\.]*\s*([^\s\n]+)', testo_pagina1)
    soggetto['numero_visura'] = m_visura.group(1) if m_visura else 'N/D'

    m_data = re.search(r'Data:\s*(\d{2}/\d{2}/\d{4})', testo_pagina1)
    soggetto['data_visura'] = m_data.group(1) if m_data else 'N/D'

    return soggetto


def estrai_sezioni_immobili(testo_pagina):
    """
    Estrae le sezioni immobili da una pagina di visura.

    Rileva intestazioni del tipo:
    "N. Immobili siti nel Comune di X (Codice Y) Catasto dei Fabbricati/Terreni"

    Parametri:
        testo_pagina (str): Testo della pagina di visura.

    Restituisce:
        Lista di dizionari con chiavi: numero, comune, codice_comune,
        tipo_catastale, inizio (posizione nel testo).
    """
    sezioni = []
    pattern_sezione = re.compile(
        r'(\d+)\.\s*Immobili\s+siti\s+nel\s+Comune\s+di\s+([^(]+?)\s*\(Codice\s+([^)]+)\)\s*(Catasto\s+dei\s+(Fabbricati|Terreni))',
        re.IGNORECASE
    )
    for match in pattern_sezione.finditer(testo_pagina):
        sezione = {
            'numero': match.group(1),
            'comune': pulisci(match.group(2)),
            'codice_comune': match.group(3).strip(),
            'tipo_catastale': 'Fabbricati' if 'Fabbricati' in match.group(4) else 'Terreni',
            'inizio': match.end(),
        }
        sezioni.append(sezione)
    return sezioni


def estrai_righe_immobili(testo_pagina, sezione_inizio, sezione_fine=None):
    """
    Estrae le righe di immobili da una porzione di testo tra due sezioni.

    Parametri:
        testo_pagina (str): Testo completo della pagina.
        sezione_inizio (int): Posizione di inizio della sezione nel testo.
        sezione_fine (int, opzionale): Posizione di fine della sezione.

    Restituisce:
        Lista di dizionari con chiavi: numero_riga, foglio, particella_numero,
        sub, categoria, classe, consistenza, rendita_str, indirizzo.
    """
    if sezione_fine is None:
        sezione_fine = len(testo_pagina)

    testo_sezione = testo_pagina[sezione_inizio:sezione_fine]
    righe = []

    pattern_riga = re.compile(
        r'^(\d+)\s+(\d+)\s+(\d+)\s+([-\d]*)\s*(SEMINATIVO|[A-Z]\/\d+|[A-Z]+)\s*(\d+)?\s*([\d\.,\s]+)?\s*(Euro\s*[\d\.,]+)?\s*(.+)$',
        re.MULTILINE
    )

    for match in pattern_riga.finditer(testo_sezione):
        riga = {
            'numero_riga': match.group(1),
            'foglio': match.group(2),
            'particella_numero': match.group(3),
            'sub': match.group(4).strip() if match.group(4) else '',
            'categoria': match.group(5).strip() if match.group(5) else '',
            'classe': match.group(6).strip() if match.group(6) else '',
            'consistenza': match.group(7).strip() if match.group(7) else '',
            'rendita_str': match.group(8).strip() if match.group(8) else '',
            'indirizzo': pulisci(match.group(9)) if match.group(9) else '',
        }
        righe.append(riga)

    return righe


def estrai_intestazione(testo_pagina, sezione_inizio, sezione_fine=None, cf_soggetto=''):
    """
    Estrae i dati di intestazione (proprietari, diritti reali, quote) per una sezione immobiliare.

    Cerca specificamente il CF del soggetto della visura per attribuire
    il diritto reale e la quota di proprietà corretta.

    Parametri:
        testo_pagina (str): Testo completo della pagina.
        sezione_inizio (int): Posizione di inizio della sezione.
        sezione_fine (int, opzionale): Posizione di fine della sezione.
        cf_soggetto (str): CF del soggetto principale della visura.

    Restituisce:
        Lista di dizionari con chiavi: numero, nome, cf, codice_diritti,
        diritto_reale, quota.
    """
    if sezione_fine is None:
        sezione_fine = len(testo_pagina)

    testo_sezione = testo_pagina[sezione_inizio:sezione_fine]

    m_intest = re.search(r'Intestazione\s+degli\s+immobili\s+indicati\s+al\s+n\.\d+', testo_sezione)
    if not m_intest:
        return []

    inizio_intest = m_intest.end()
    testo_intest = testo_sezione[inizio_intest:]

    proprietari = []

    # Se abbiamo il CF del soggetto, cerchiamo direttamente quel CF nell'intestazione
    if cf_soggetto:
        # Pattern: CF[*] (codice_diritti) diritto_reale quota
        # Il CF può avere * alla fine
        cf_clean = cf_soggetto.replace('*', '')
        cf_pattern = re.escape(cf_clean)
        pattern = re.compile(
            cf_pattern + r'\*?\s*\((\d+)\)\s*([^\d]+?)\s*(\d+/\d+)',
            re.IGNORECASE
        )
        for match in pattern.finditer(testo_intest):
            proprietario = {
                'numero': '1',
                'nome': 'Soggetto visura',
                'cf': cf_soggetto.replace('*', ''),
                'codice_diritti': match.group(1).strip(),
                'diritto_reale': pulisci(match.group(2)),
                'quota': match.group(3).strip(),
            }
            proprietari.append(proprietario)

    # Se non troviamo nulla con il CF specifico, usiamo il pattern generico
    if not proprietari:
        pattern_prop = re.compile(
            r'(\d+)\s+(.+?)\s+([A-Z]{2}\d{6}[A-Z0-9\*]+)\s*\((\d+)\)\s*([^\d]+?)\s*(\d+/\d+)',
            re.IGNORECASE | re.DOTALL
        )
        for match in pattern_prop.finditer(testo_intest):
            proprietario = {
                'numero': match.group(1),
                'nome': pulisci(match.group(2)),
                'cf': match.group(3).strip().replace('*', ''),
                'codice_diritti': match.group(4).strip(),
                'diritto_reale': pulisci(match.group(5)),
                'quota': match.group(6).strip(),
            }
            proprietari.append(proprietario)

    return proprietari


def estrai_dati_derivanti(testo_pagina):
    """
    Estrae i dati derivanti da (successione, costituzione, ecc.).

    Parametri:
        testo_pagina (str): Testo della pagina di visura.

    Restituisce:
        Lista di stringhe con le descrizioni dei dati derivanti trovati.
    """
    derivanti = []
    pattern = re.compile(
        r'DATI\s+DERIVANTI\s+DA\s+(.+?)(?=\s+Pratica\s+n\.|$)',
        re.IGNORECASE
    )
    for match in pattern.finditer(testo_pagina):
        derivanti.append(pulisci(match.group(1)))
    return derivanti


def converti_rendita(valore_str):
    """
    Converte una stringa di rendita catastale in float.

    Rimuove 'Euro', punti separatori migliaia e sostituisce virgola con punto.

    Parametri:
        valore_str (str): Stringa contenente il valore della rendita.

    Restituisce:
        float o None se la conversione non è possibile.
    """
    if not valore_str or valore_str == 'N/D':
        return None
    try:
        v = valore_str.replace('Euro', '').replace('euro', '').strip()
        v = v.replace('.', '').replace(',', '.')
        return float(v)
    except (ValueError, AttributeError):
        return None


def elabora_visura(file_path):
    """
    Elabora un PDF di Visura Catastale/Camerale ed estrae i beni immobili.

    Analizza tutte le pagine del PDF, identifica le sezioni immobiliari
    (per comune e tipo catastale), estrae le righe di dettaglio e le
    associa ai proprietari trovati nell'intestazione.

    Parametri:
        file_path (str): Percorso del file PDF di visura.

    Restituisce:
        dict con chiavi: soggetto (dict), beni_immobiliari (list),
        totale_beni (int).

    Solleva:
        FileNotFoundError: Se il file non esiste.
    """
    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError(f"File non trovato: {file_path}")

    soggetto = {}
    beni = []
    numero_visura = 'N/D'
    data_visura = 'N/D'

    with pdfplumber.open(file_path) as pdf:
        testi_pagine = []
        for pagina in pdf.pages:
            testo = pagina.extract_text() or ''
            testi_pagine.append(testo)

        if testi_pagine:
            soggetto = estrai_soggetto(testi_pagine[0])
            numero_visura = soggetto.get('numero_visura', 'N/D')
            data_visura = soggetto.get('data_visura', 'N/D')

        cf_soggetto = soggetto.get('cf', '')

        for testo in testi_pagine:
            sezioni = estrai_sezioni_immobili(testo)

            for i, sezione in enumerate(sezioni):
                inizio = sezione['inizio']
                fine = sezioni[i + 1]['inizio'] if i + 1 < len(sezioni) else len(testo)

                righe = estrai_righe_immobili(testo, inizio, fine)
                proprietari = estrai_intestazione(testo, inizio, fine, cf_soggetto)
                derivanti = estrai_dati_derivanti(testo)

                for riga in righe:
                    bene = {
                        'numero_visura': numero_visura,
                        'data_visura': data_visura,
                        'comune': sezione['comune'],
                        'codice_comune': sezione['codice_comune'],
                        'tipo_catastale': sezione['tipo_catastale'],
                        'foglio': riga.get('foglio', ''),
                        'particella': riga.get('particella_numero', ''),
                        'sub': riga.get('sub', ''),
                        'categoria': riga.get('categoria', ''),
                        'classe': riga.get('classe', ''),
                        'consistenza': riga.get('consistenza', ''),
                        'rendita': converti_rendita(riga.get('rendita_str', '')),
                        'indirizzo': riga.get('indirizzo', ''),
                        'dati_derivanti_da': '; '.join(derivanti) if derivanti else '',
                        'note': '',
                    }

                    proprietari_soggetto = [
                        p for p in proprietari
                        if p.get('cf') == cf_soggetto
                    ]

                    if proprietari_soggetto:
                        p = proprietari_soggetto[0]
                        bene['diritto_reale'] = p.get('diritto_reale', 'Proprieta')
                        bene['quota_proprieta'] = p.get('quota', '')
                        bene['intestatario'] = p.get('nome', '')
                        bene['cf_intestatario'] = p.get('cf', '')
                    elif proprietari:
                        p = proprietari[0]
                        bene['diritto_reale'] = p.get('diritto_reale', 'N/D')
                        bene['quota_proprieta'] = p.get('quota', '')
                        bene['intestatario'] = p.get('nome', '')
                        bene['cf_intestatario'] = p.get('cf', '')
                    else:
                        bene['diritto_reale'] = 'N/D'
                        bene['quota_proprieta'] = 'N/D'
                        bene['intestatario'] = 'N/D'
                        bene['cf_intestatario'] = 'N/D'

                    beni.append(bene)

    return {
        'soggetto': soggetto,
        'beni_immobiliari': beni,
        'totale_beni': len(beni),
    }


def salva_beni_nel_db(beni, azienda_id, db_session, cf_azienda, cf_riferimento=None):
    """
    Salva i beni immobili nel database, filtrando per CF dell'azienda.

    Se cf_riferimento è fornito, lo usa per assegnare cf_intestatario quando
    mancante (es. quando il soggetto della visura è noto ma il CF non è
    stato estratto dall'intestazione dell'immobile).

    Parametri:
        beni (list[dict]): Elenco di beni immobili estratti.
        azienda_id (int): ID dell'azienda nel database.
        db_session: Sessione SQLAlchemy attiva.
        cf_azienda (str): CF/P.IVA/CUAA dell'azienda per il filtro.
        cf_riferimento (str, opzionale): CF di riferimento da usare come fallback.

    Restituisce:
        dict con chiavi: inserite (int), saltate (int), errori (list).
    """
    from models import BeneImmobiliare

    inserite = 0
    saltate = 0
    errori = []

    for bene in beni:
        cf_bene = bene.get('cf_intestatario') or ''

        # Tratta 'N/D' come mancante
        if cf_bene == 'N/D':
            cf_bene = ''

        # Se cf_intestatario è mancante ma abbiamo un cf_riferimento (es. soggetto della visura),
        # usiamolo per verificare se il bene appartiene all'azienda
        if not cf_bene and cf_riferimento:
            cf_bene = cf_riferimento
            bene['cf_intestatario'] = cf_riferimento

        # Filtra: salva solo se il CF corrisponde all'azienda
        if cf_bene != cf_azienda:
            saltate += 1
            continue

        try:
            esistente = BeneImmobiliare.query.filter_by(
                azienda_id=azienda_id,
                comune=bene.get('comune'),
                foglio=bene.get('foglio'),
                particella=bene.get('particella'),
                sub=bene.get('sub'),
            ).first()

            if esistente:
                saltate += 1
                continue

            b = BeneImmobiliare(
                azienda_id=azienda_id,
                numero_visura=bene.get('numero_visura'),
                data_visura=bene.get('data_visura'),
                comune=bene.get('comune'),
                codice_comune=bene.get('codice_comune'),
                tipo_catastale=bene.get('tipo_catastale'),
                foglio=bene.get('foglio'),
                particella=bene.get('particella'),
                sub=bene.get('sub'),
                categoria=bene.get('categoria'),
                classe=bene.get('classe'),
                consistenza=bene.get('consistenza'),
                rendita=bene.get('rendita'),
                indirizzo=bene.get('indirizzo'),
                diritto_reale=bene.get('diritto_reale'),
                quota_proprieta=bene.get('quota_proprieta'),
                intestatario=bene.get('intestatario'),
                cf_intestatario=bene.get('cf_intestatario'),
                dati_derivanti_da=bene.get('dati_derivanti_da'),
                note=bene.get('note'),
            )
            db_session.add(b)
            inserite += 1
        except Exception as e:
            errori.append(f'Errore bene {bene.get("foglio")}/{bene.get("particella")}: {str(e)}')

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


def estrai_visure_da_zip(zip_path: str) -> Dict:
    """
    Estrae tutti i beni immobili da un archivio ZIP contenente più PDF di Visura Catastale/Camerale.

    Itera su tutti i file PDF nello ZIP, li elabora uno per uno tramite
    elabora_visura() e aggrega i risultati.

    Parametri:
        zip_path (str): Percorso dell'archivio ZIP.

    Restituisce:
        dict con chiavi: soggetti (list), beni_immobiliari (list),
        totale_visure (int), totale_beni (int), errori (list).
    """
    from typing import List, Dict, Optional, Any

    tutti_beni = []
    soggetti_trovati = []
    errori = []
    totale_visure = 0

    if not os.path.exists(zip_path):
        return {
            'errore': f'Archivio non trovato: {zip_path}',
            'soggetti': [],
            'beni_immobiliari': [],
            'totale_visure': 0,
            'totale_beni': 0,
        }

    with zipfile.ZipFile(zip_path, 'r') as z:
        for name in z.namelist():
            if name.endswith('/'):
                continue
            if not name.lower().endswith('.pdf'):
                continue

            try:
                content = z.read(name)
                # Salva temporaneamente il PDF per elaborarlo con pdfplumber
                import tempfile
                with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tmp:
                    tmp.write(content)
                    tmp_path = tmp.name

                try:
                    risultato = elabora_visura(tmp_path)
                    if 'errore' in risultato:
                        errori.append(f'{name}: {risultato["errore"]}')
                        continue

                    soggetti_trovati.append({
                        'file': name,
                        'soggetto': risultato.get('soggetto', {}),
                    })
                    totale_visure += 1

                    # Aggiungi il nome del file sorgente a ogni bene
                    for bene in risultato.get('beni_immobiliari', []):
                        bene['file_sorgente'] = name
                        tutti_beni.append(bene)
                finally:
                    os.unlink(tmp_path)

            except Exception as e:
                errori.append(f'{name}: Errore elaborazione: {str(e)}')

    return {
        'soggetti': soggetti_trovati,
        'beni_immobiliari': tutti_beni,
        'totale_visure': totale_visure,
        'totale_beni': len(tutti_beni),
        'errori': errori,
    }