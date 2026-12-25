"""
================================================================================
Estrae dati dal Fascicolo Aziendale AGEA (PDF)
================================================================================

Versione leggera: una sola passata, solo sezioni necessarie.
Niente scansione costosa di tutte le pagine per l'uso suolo.

Estrae:
- Anagrafica azienda (CUAA, P.IVA, denominazione, titolare, indirizzo, ecc.)
- Particelle catastali (comune, foglio, particella, superficie, conduzione, proprietario)
- Dati zootecnici (specie, capi, UBA)
- Riepilogo colture (produzione standard)

Autore: Credit Advisory Marche
================================================================================
"""
import json
import os
import re
import pdfplumber

HEADER_PIANO = "PIANO DI COLTIVAZIONE - PARTICELLE CATASTALI"
HEADER_ZOOTECNICA = "COMPOSIZIONE ZOOTECNICA"
HEADER_CATASTALE = "Elenco delle particelle catastali"


def pulisci_stringa(txt):
    """
    Pulisce una stringa rimuovendo caratteri di nuova linea e spazi doppi.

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


def converti_superficie(sup_str):
    """
    Converte una stringa di superficie catastale (formato "ha,aa,ca") in ettari decimali.

    Esempio: "01,23,45" -> 1.2345 ettari, 123.45 are.

    Parametri:
        sup_str: Stringa nel formato "ha,aa,ca" oppure "N/D".

    Restituisce:
        Tupla (ettari_decimali, are_decimali, stringa_originale).
    """
    if not sup_str or sup_str == "N/D":
        return 0.0, 0.0, "N/D"
    parti = sup_str.split(",")
    if len(parti) == 3 and all(p.isdigit() for p in parti):
        ha = int(parti[0]); aa = int(parti[1]); ca = int(parti[2])
        ettari_decimali = ha + (aa / 100.0) + (ca / 10000.0)
        are_decimali = (ha * 100.0) + aa + (ca / 100.0)
        return round(ettari_decimali, 4), round(are_decimali, 2), sup_str
    return 0.0, 0.0, sup_str


def estrai_anagrafica(pdf):
    """
    Estrae i dati anagrafici dell'azienda dalla prima pagina del fascicolo AGEA.

    Recupera: CUAA, P.IVA, denominazione, forma giuridica, titolare (CF e nome),
    data/comune/provincia di nascita, indirizzo, CAP, comune, provincia, PEC,
    email, telefono, ATECO, REA, data iscrizione RI, data stampa.

    Parametri:
        pdf: Oggetto pdfplumber aperto.

    Restituisce:
        dict con tutti i campi anagrafici estratti (valore 'N/D' se non trovato).
    """
    pag1 = pdf.pages[0]
    testo = pag1.extract_text() or ""

    def trova_campo(pattern, default="N/D"):
        match = re.search(pattern, testo, re.IGNORECASE)
        return match.group(1).strip() if match else default

    titolare_raw = trova_campo(r"Titolare o Rappresentante legale\s*:\s*(.*?)(?=\n|Data di nascita)")
    titolare_cf = "N/D"
    titolare_nome = "N/D"
    if titolare_raw and titolare_raw != "N/D":
        if "-" in titolare_raw:
            parti_tit = titolare_raw.split("-", 1)
            titolare_cf = parti_tit[0].strip()
            titolare_nome = parti_tit[1].strip()
        else:
            titolare_nome = titolare_raw.strip()

    ateco_raw = trova_campo(r"Attività\s*(?:agricola\s*)?\((?:codice\s*e\s*descrizione\s*)?(?:codici\s*)?ATECO\)\s*:(.*?)(?=\n|RECAPITO|Denominazione|Data inizio)")
    ateco_pulito = ateco_raw
    if ateco_pulito and ateco_pulito != "N/D":
        ateco_pulito = ateco_pulito.split(":")[0].strip() if ":" in ateco_pulito else ateco_pulito.strip()

    # Parsifica indirizzo in: indirizzo, CAP, comune, provincia
    # Gestisce formati come:
    #   "VIA SALARIA INFERIORE 153 63100 ASCOLI PICENO (AP)"
    #   "VIA ROMA 10 00100 ROMA RM"
    #   "VIA XX SETTEMBRE 5 00184"
    indirizzo_raw = trova_campo(r"Indirizzo\s*:\s*(.*?)(?=\n|PEC|Mail|Telefono)")
    indirizzo_pulito = "N/D"
    cap = "N/D"
    comune = "N/D"
    provincia = "N/D"
    if indirizzo_raw and indirizzo_raw != "N/D":
        testo_ind = indirizzo_raw.strip()
        # Cerca CAP (5 cifre consecutive)
        m_cap = re.search(r'\b(\d{5})\b', testo_ind)
        if m_cap:
            cap = m_cap.group(1)
            # Indirizzo = tutto prima del CAP
            indirizzo_pulito = testo_ind[:m_cap.start()].strip()
            # Dopo il CAP: comune e provincia (opzionalmente tra parentesi)
            dopo_cap = testo_ind[m_cap.end():].strip()
            # Rimuovi parentesi quadre o tonde intorno alla provincia
            m_prov = re.search(r'\(?([A-Z]{2})\)?\s*$', dopo_cap)
            if m_prov:
                provincia = m_prov.group(1)
                dopo_cap = dopo_cap[:m_prov.start()].strip()
            # Il resto è il comune
            if dopo_cap:
                comune = dopo_cap.strip()
        else:
            indirizzo_pulito = testo_ind

    # Estrazione CUAA con logica ditta individuale vs società
    cuaa_raw = trova_campo(r"CUAA[^A-Z0-9]*([A-Z0-9]+)")
    if cuaa_raw and cuaa_raw != "N/D":
        if cuaa_raw.isdigit():
            cuaa_val = cuaa_raw[:11]  # Partita IVA / società
        else:
            cuaa_val = cuaa_raw[:16]  # Codice fiscale / ditta individuale
    else:
        cuaa_val = "N/D"

    return {
        "cuaa": cuaa_val,
        "partita_iva": trova_campo(r"Partita IVA\s*:\s*(\d+)"),
        "denominazione": trova_campo(r"Denominazione\s*:\s*(.*?)(?=\n|Forma giuridica)"),
        "forma_giuridica": trova_campo(r"Forma giuridica\s*:\s*(.*?)(?=\n|Titolare)"),
        "titolare_cf": titolare_cf,
        "titolare_nome": titolare_nome,
        "data_nascita": trova_campo(r"Data di nascita\s*:([\d/]+)"),
        "comune_nascita": trova_campo(r"Comune di nascita\s*:\s*(.*?)(?=\s+Prov\s*:)"),
        "provincia_nascita": trova_campo(r"Prov\s*:\s*([A-Z]{2})"),
        "indirizzo": indirizzo_pulito,
        "cap": cap,
        "comune": comune,
        "provincia": provincia,
        "pec": trova_campo(r"PEC\s*:\s*([\w\.\-]+@[\w\.\-]+)"),
        "mail": trova_campo(r"Mail\s*:\s*([\w\.\-]+@[\w\.\-]+)"),
        "telefono": trova_campo(r"Telefono\s*:\s*([\d\s]+)"),
        "ateco": ateco_pulito,
        "numero_rea": trova_campo(r"Numero REA\s*(.*?)(?=\n|Attività)"),
        "data_iscrizione_ri": trova_campo(r"Data iscrizione registro\s*:\s*([\d/]+)"),
        "data_stampa": trova_campo(r"Data Stampa:([\d/]+)"),
    }


def estrai_riepilogo_colture(pdf):
    """
    Estrae il riepilogo colture dalla pagina con 'Coltura/Specie'.

    Cerca righe contenenti specie, dimensione, unità di misura e produzione standard.

    Parametri:
        pdf: Oggetto pdfplumber aperto.

    Restituisce:
        Lista di dizionari con chiavi: specie, dimensione, um, produzione_standard.
    """
    colture = []
    for pagina in pdf.pages:
        testo = pagina.extract_text() or ""
        if "Coltura/Specie" in testo and "Produzione standard" in testo:
            for line in testo.split("\n"):
                line = line.strip()
                if not line:
                    continue
                parti = line.split()
                if len(parti) >= 4:
                    try:
                        importo = float(parti[-1])
                        um = parti[-2]
                        dimensione = float(parti[-3])
                        specie = " ".join(parti[:-3])
                        colture.append({
                            "specie": specie,
                            "dimensione": dimensione,
                            "um": um,
                            "produzione_standard": importo,
                        })
                    except ValueError:
                        continue
    return colture


def estrai_zootecnia(pdf):
    """
    Estrae i dati dalla sezione COMPOSIZIONE ZOOTECNICA.

    Legge le tabelle presenti nelle pagine che contengono l'intestazione
    'COMPOSIZIONE ZOOTECNICA' e restituisce i dati di ogni allevamento.

    Parametri:
        pdf: Oggetto pdfplumber aperto.

    Restituisce:
        Lista di dizionari con dati zootecnici (codice, indirizzo, specie,
        modalità, tipo produzione, ecc.).
    """
    dataset = []
    for pagina in pdf.pages:
        testo = pagina.extract_text() or ""
        if HEADER_ZOOTECNICA in testo.upper():
            tables = pagina.extract_tables()
            for table in tables:
                for row in table:
                    row_clean = [pulisci_stringa(c) for c in row if c]
                    if row_clean and not any("Codice" in c for c in row_clean):
                        if len(row) >= 8:
                            dataset.append({
                                "codice_allevamento": pulisci_stringa(row[0]),
                                "indirizzo": pulisci_stringa(row[1]),
                                "specie_allevata": pulisci_stringa(row[2]),
                                "modalita_allevamento": pulisci_stringa(row[3]) if len(row) > 3 else "N/D",
                                "tipo_produzione": pulisci_stringa(row[4]) if len(row) > 4 else "N/D",
                                "auto_latte": pulisci_stringa(row[5]) if len(row) > 5 else "N/D",
                                "tipo_allevamento": pulisci_stringa(row[6]) if len(row) > 6 else "N/D",
                                "data_inizio": pulisci_stringa(row[7]) if len(row) > 7 else "N/D",
                                "proprietario_detentore": pulisci_stringa(row[8]) if len(row) > 8 else "N/D",
                                "data_aggiornamento_bdn": pulisci_stringa(row[9]) if len(row) > 9 else "N/D",
                                "dettaglio_capi": pulisci_stringa(row[10]) if len(row) > 10 else "N/D",
                            })
    return dataset


def estrai_particelle_catastali(pdf):
    """
    Estrae particelle dalla sezione 'Elenco delle particelle catastali'.

    Raggruppa per protocollo di contratto con proprietario, date inizio/fine affitto, canone.
    Parsa ogni riga catastale estrarendo comune, foglio, particella, superfici,
    forma di conduzione e proprietario.

    Parametri:
        pdf: Oggetto pdfplumber aperto.

    Restituisce:
        Lista di dizionari con dati delle particelle e dettaglio uso suolo.
    """
    dataset = []
    in_section = False
    protocollo_corrente = None

    for pagina in pdf.pages:
        testo = pagina.extract_text() or ""

        if HEADER_CATASTALE in testo:
            in_section = True
        if not in_section:
            continue

        for line in testo.split("\n"):
            line = line.strip()
            if not line:
                continue
            if line.startswith("AGEA.CAA"):
                protocollo_corrente = line.strip()
                continue
            if 'Protocollo' in line or 'COMUNE' in line or 'Sup.' in line or 'Cond.' in line:
                continue

            match = re.match(r'^(\d+)\)\s*(.+)$', line)
            if not match:
                continue

            progressivo = match.group(1)
            resto = match.group(2)

            try:
                parti = resto.split()
                if len(parti) < 8:
                    continue

                # Comune = parole alfabetiche prima del primo numero
                idx_primo_numero = -1
                for i, p in enumerate(parti):
                    if p.isdigit():
                        idx_primo_numero = i
                        break
                if idx_primo_numero < 1:
                    continue

                comune = ' '.join(parti[:idx_primo_numero])
                resto_parti = parti[idx_primo_numero:]

                # Cerca la particella: primo token di 5 cifre (formato catastale 00100)
                idx_part = -1
                for i, p in enumerate(resto_parti):
                    if p.isdigit() and len(p) == 5:
                        idx_part = i
                        break

                if idx_part < 0:
                    continue

                # Il foglio è il token immediatamente prima della particella (se esiste)
                foglio = resto_parti[idx_part - 1] if idx_part > 0 else ''
                particella = resto_parti[idx_part]
                sezione = ''

                # Trova forma_conduzione
                FORME = ('AFFITTO', 'PROPRIETA', 'PROPRIETÀ', 'COMODATO', 'USO', 'CONCESSO')
                idx_forma = -1
                for i, p in enumerate(parti):
                    if p.upper() in FORME:
                        idx_forma = i
                        break
                if idx_forma < 0:
                    continue

                forma_conduzione = parti[idx_forma]
                dopo_forma = parti[idx_forma + 1:]

                parziale = ''
                data_inizio = ''
                data_fine = ''
                proprietario_parti = []
                date_pattern = re.compile(r'\d{2}/\d{2}/\d{4}')
                si_no_pattern = re.compile(r'^(SI|NO)$', re.IGNORECASE)

                j = 0
                while j < len(dopo_forma):
                    p = dopo_forma[j]
                    if si_no_pattern.match(p):
                        parziale = p.upper()
                        j += 1
                        if j + 1 < len(dopo_forma):
                            data_inizio = dopo_forma[j]
                            data_fine = dopo_forma[j + 1]
                            j += 2
                        break
                    elif date_pattern.match(p):
                        data_inizio = p
                        if j + 1 < len(dopo_forma) and date_pattern.match(dopo_forma[j + 1]):
                            data_fine = dopo_forma[j + 1]
                            j += 2
                        break
                    else:
                        proprietario_parti.append(p)
                        j += 1

                proprietario = ' '.join(proprietario_parti)

                # Superfici
                sup_pattern = re.compile(r'\d{2},\d{2},\d{2}')
                sup_matches = sup_pattern.findall(resto)
                sup_cat = sup_matches[0] if len(sup_matches) > 0 else ''
                sup_graf = sup_matches[1] if len(sup_matches) > 1 else ''
                sup_cond = sup_matches[2] if len(sup_matches) > 2 else ''

                sup_ha, sup_aa, _ = converti_superficie(sup_cat)
                sup_graf_ha, _, _ = converti_superficie(sup_graf)
                sup_cond_ha, _, _ = converti_superficie(sup_cond)

                dataset.append({
                    'id': len(dataset) + 1,
                    'progressivo': progressivo,
                    'comune': comune,
                    'sezione': sezione,
                    'foglio': foglio,
                    'particella': particella,
                    'superficie_catastale': sup_cat,
                    'superficie_ha': sup_ha,
                    'superficie_aa': sup_aa,
                    'superficie_grafica': sup_graf,
                    'superficie_condotta': sup_cond,
                    'forma_conduzione': forma_conduzione,
                    'proprietario': proprietario,
                    'parziale': parziale,
                    'data_inizio': data_inizio,
                    'data_fine': data_fine,
                    'protocollo_agea': protocollo_corrente or '',
                    'canone': '',
                    'dettaglio_uso': {
                        'cod_occupazione': 'N/D', 'occupazione_suolo': 'N/D',
                        'cod_destinazione': 'N/D', 'destinazione_uso': 'N/D',
                        'cod_uso': 'N/D', 'uso': 'N/D',
                        'cod_qualita': 'N/D', 'qualita': 'N/D',
                        'cod_varieta': 'N/D', 'varieta': 'N/D',
                    },
                })
            except Exception:
                continue

    return dataset




def elabora_pdf_fascicolo(file_path):
    """
    Elabora un PDF fascicolo AGEA con una sola passata.

    Chiama in sequenza tutte le funzioni di estrazione:
    - estrai_anagrafica()
    - estrai_zootecnia()
    - estrai_riepilogo_colture()
    - estrai_particelle_catastali()

    Parametri:
        file_path (str): Percorso del file PDF da elaborare.

    Restituisce:
        dict con chiavi: anagrafica, zootecnia, particelle, riepilogo_colture.

    Solleva:
        FileNotFoundError: Se il file non esiste.
    """
    if not file_path or not os.path.exists(file_path):
        raise FileNotFoundError(f"File non trovato: {file_path}")

    with pdfplumber.open(file_path) as pdf:
        anagrafica_data = estrai_anagrafica(pdf)
        zootecnia_data = estrai_zootecnia(pdf)
        riepilogo_colture = estrai_riepilogo_colture(pdf)
        particelle_catastali = estrai_particelle_catastali(pdf)

    return {
        "anagrafica": anagrafica_data,
        "zootecnia": zootecnia_data,
        "particelle": particelle_catastali,
        "riepilogo_colture": riepilogo_colture,
    }


def salva_json(risultato, output_path="fascicolo_aziendale.json"):
    """
    Salva il risultato dell'estrazione su file JSON.

    Parametri:
        risultato (dict): Dizionario con i dati estratti.
        output_path (str): Percorso del file di output
            (default: fascicolo_aziendale.json).
    """
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(risultato, f, ensure_ascii=False, indent=2)
