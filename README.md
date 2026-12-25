# consulenza_credito

Sistema di **Consulenza del Credito Agricolo** per l'analisi e la gestione di aziende agricole, con particolare focus sulla Regione Marche. L'applicazione consente di importare documenti aziendali (Fascicolo AGEA, PDF UMA, fatture elettroniche FatturaPA, visure catastali/camerali), estrarre dati strutturati tramite parsing e LLM, e generare report di consulenza credito secondo lo standard **BPOL / ISMEA**.

---


## 📋 Indice

1. [Descrizione del Progetto](#descrizione-del-progetto)
2. [Architettura e Stack Tecnologico](#architettura-e-stack-tecnologico)
3. [Struttura dei File](#struttura-dei-file)
4. [Modelli del Database (models.py)](#modelli-del-database)
5. [Servizi di Estrazione (services/)](#servizi-di-estrazione)
6. [Route dell'Applicazione (app.py)](#route-dellapplicazione)
7. [Flusso di Funzionamento](#flusso-di-funzionamento)
8. [Installazione e Avvio](#installazione-e-avvio)
9. [Variabili d'Ambiente (.env)](#variabili-dambiente)
10. [Template e Frontend](#template-e-frontend)
11. [API Endpoints](#api-endpoints)
12. [Limitazioni e Note](#limitazioni-e-note)

---

## 1. Descrizione del Progetto

**Credit Advisory Marche** è una web application Flask progettata per supportare consulenti agricoli e aziende nella raccolta, analisi e reportistica dei dati necessari per la richiesta di finanziamenti agricoli.

Il sistema supporta l'estrazione di dati da quattro fonti documentali principali:

| Fonte | Descrizione | Dati Estratti |
|-------|-------------|---------------|
| **Fascicolo Aziendale AGEA** (PDF) | Anagrafica azienda, particelle catastali, zootecnia, riepilogo colture | CUAA, P.IVA, titolare, indirizzo, superfici, conduzione, proprietario, capi, UBA, produzione standard |
| **PDF UMA** (Anagrafe Macchine Agricole Marche) | Parco macchine e attrezzature agricole | Marca, modello, targa, potenza kW/CV, consumi, tipo uso, possesso, valore, anno |
| **Fatture Elettroniche XML FatturaPA** (ZIP) | Fatture emesse e ricevute | Numero, data, tipo documento, importo, anagrafica cedente/cessionario, righe di dettaglio, IVA |
| **Visure Catastali/Camerali** (PDF/ZIP) | Beni immobili di proprietà | Soggetto, comune, foglio, particella, sub, categoria, rendita, diritto reale, quota, intestatario |

---

## 2. Architettura e Stack Tecnologico

### Stack Tecnologico

- **Backend**: Python 3.x + Flask (micro-framework web)
- **ORM / Database**: Flask-SQLAlchemy + Flask-Migrate (SQLite di default, configurabile)
- **Parsing PDF**: `pdfplumber` (estrazione testo e tabelle da PDF)
- **Parsing XML**: `xml.etree.ElementTree` (fatture elettroniche FatturaPA v1.2)
- **Generazione PDF Report**: `ReportLab` (report BPOL/ISMEA)
- **OCR**: `pytesseract` + Tesseract (lingua italiana)
- **LLM / AI**: `openai` Python SDK (OpenAI e OpenRouter) per classificazione prodotti e analisi OCR
- **Frontend**: Bootstrap 5.3, Bootstrap Icons, jQuery DataTables (tabelle in lingua italiana)
- **Gestione variabili d'ambiente**: `python-dotenv`

### Pattern Architetturali

- **Application Factory**: `create_app()` in `app.py` crea e configura l'istanza Flask
- **Modular Services**: Ogni fonte documentale ha un modulo dedicato in `services/`
- **Separazione delle responsabilità**: I servizi si occupano solo di estrazione/parsing, le route di `app.py` gestiscono HTTP, database e flash messages
- **Modelli SQLAlchemy**: Ogni entità è un modello con relazione `azienda_id` (chiave esterna verso `azienda`)
- **Deduplicazione**: Il sistema evita duplicati basandosi su chiavi naturali (numero+anno per fatture, comune+foglio+particella+sub per beni immobiliari, ecc.)

---

## 3. Struttura dei File

```
consulenza_credito/
├── app.py                      # Applicazione Flask (factory + tutte le route)
├── models.py                   # Modelli SQLAlchemy (database)
├── config.py                   # Configurazione centrale (variabili d'ambiente)
├── .env.example                # Esempio di file .env
├── README.md                   # Questo file
├── static/
│   ├── css/style.css           # Stili CSS custom
│   └── js/main.js              # JavaScript (DataTables, flash messages, salvataggio canone)
├── templates/                  # Template Jinja2 (HTML)
│   ├── base.html               # Template base (navbar, footer, flash)
│   ├── index.html              # Dashboard aziende
│   ├── scheda1.html            # Caricamento dati (fascicolo, UMA, fatture, visure)
│   ├── scheda2.html            # OCR + LLM (in fase di completamento)
│   ├── azienda.html            # Dettaglio azienda con riepiloghi
│   ├── modifica_azienda.html   # Modifica anagrafica azienda
│   ├── fatture.html            # Elenco fatture elettroniche
│   ├── import_fatture.html     # Import ZIP fatture + chiave OpenRouter
│   ├── dettaglio_fattura.html  # Dettaglio singola fattura con righe
│   ├── import_visura.html      # Import visura catastale/camerale
│   ├── beni_immobiliari.html   # Elenco beni immobiliari
│   ├── azienda_attrezzature.html # Elenco macchine/attrezzature UMA
│   ├── modifica_macchina.html  # Modifica macchina agricola
│   ├── terreni_proprietario.html # Terreni raggruppati per protocollo
│   ├── report.html             # Report di consulenza credito (stampabile)
│   ├── prodotti.html           # Catalogo prodotti
│   └── modifica_prodotto.html  # Modifica prodotto
└── services/                   # Pacchetto servizi di business logic
    ├── __init__.py
    ├── pdf_extractor.py        # Estrazione Fascicolo AGEA PDF
    ├── uma_extractor.py        # Estrazione PDF UMA (macchine agricole)
    ├── fattura_service.py      # Parsing XML FatturaPA da ZIP
    ├── visura_extractor.py     # Estrazione visure catastali/camerali
    ├── report_service.py       # Generazione PDF report BPOL/ISMEA
    ├── llm_classifier.py       # Classificazione prodotti tramite LLM
    └── ocr_llm_service.py      # OCR + LLM per documenti non strutturati
```

---

## 4. Modelli del Database (models.py)

Tutti i modelli ereditano da `db.Model` (Flask-SQLAlchemy) e includono una relazione con l'azienda di riferimento tramite `azienda_id`.

| Modello | Tabella | Descrizione |
|---------|---------|-------------|
| `Azienda` | `azienda` | Anagrafica centrale (CUAA, P.IVA, titolare, indirizzo, ATECO, REA, PEC, chiave OpenRouter, ecc.) |
| `ParticellaCatastale` | `particella_catastale` | Particelle dal Fascicolo AGEA (comune, foglio, particella, superficie, conduzione, proprietario, date affitto, canone) |
| `UsoSuolo` | `uso_suolo` | Dettaglio uso del suolo per particella (occupazione, destinazione, qualità, varietà) |
| `Allevamento` | `allevamento` | Dati zootecnici BDN (specie, categoria, capi, UBA, tipo produzione, indirizzo) |
| `Fattura` | `fattura` | Fatture elettroniche (numero, data, tipo emesse/ricevute, importo, controparte, anno) |
| `RigaFattura` | `riga_fattura` | Righe di dettaglio fattura (descrizione, quantità, prezzo unitario/totale, IVA) |
| `Macchina` | `macchina` | Mezzi agricoli dal PDF UMA (modello, marca, targa, potenza, consumi, anno, valore, possesso) |
| `Finanziamento` | `finanziamento` | Esposizioni bancarie (banca, tipo, importo, rata, residuo, scadenza, CRIF) |
| `Manodopera` | `manodopera` | Giornate di lavoro e costi manodopera (qualifica, costo giornaliero, periodo) |
| `SchedaRilevazione` | `scheda_rilevazione` | Scheda dati con JSON e note qualitative (stato: bozza, ecc.) |
| `CategoriaProdotto` | `categoria_prodotto` | 14 categorie predefinite per classificazione prodotti agricoli |
| `Prodotto` | `prodotto` | Catalogo prodotti con classificazione LLM e sottocategoria "Altro" |
| `BeneImmobiliare` | `bene_immobiliare` | Beni immobili da Visura Catastale/Camerale (foglio, particella, categoria, rendita, diritto reale, quota, intestatario) |
| `CapoAllevamento` | `capo_allevamento` | Singolo capo di bestiame dal Registro BDN Zootecnica (codice identificazione, data nascita, sesso, razza, ingresso, uscita, fascia età, motivo uscita) |

### Categorie Prodotto Predefinite (14 voci)

1. Sementi e piantine
2. Concimi e fertilizzanti
3. Fitosanitari e agrofarmaci
4. Carburanti e lubrificanti
5. Macchine e attrezzature agricole
6. Ricambi e manutenzione macchine
7. Materiale per zootecnia
8. Mangimi e integratori
9. Energia e riscaldamento
10. Servizi professionali
11. Assicurazioni
12. Consulenza e tecnici
13. Utenze
14. Altro (con sottocategoria specifica)

Le categorie vengono inizializzate automaticamente nel database al primo avvio se vuote.

---

## 5. Servizi di Estrazione (services/)

### 5.1 `pdf_extractor.py` — Fascicolo Aziendale AGEA

Estrae dal PDF del Fascicolo AGEA con una singola passata:

- **`estrai_anagrafica(pdf)`** — Dati anagrafici dalla prima pagina: CUAA (con logica per ditta individuale vs società), P.IVA, denominazione, forma giuridica, titolare (CF e nome separati), data/comune/provincia di nascita, indirizzo (parsato in via, CAP, comune, provincia), PEC, email, telefono, ATECO, REA, data iscrizione RI, data stampa.
- **`estraie_riepilogo_colture(pdf)`** — Produzione standard per coltura/specie (dimensione, unità di misura, valore).
- **`estrai_zootecnia(pdf)`** — Tabella composizione zootecnica (capi, UBA, specie, categoria, ecc.) dalle pagine con intestazione "COMPOSIZIONE ZOOTECNICA".
- **`estrai_particelle_catastali(pdf)`** — Particelle catastali con comune, foglio, particella, superfici (catastale, grafica, condotta in ettari), forma di conduzione, proprietario, date inizio/fine affitto, protocollo AGEA. Include dettaglio uso suolo (codici occupazione, destinazione, qualità, varietà).
- **`elabora_pdf_fascicolo(file_path)`** — Funzione principale che orchestra tutte le estrazioni sopra e restituisce un dizionario con `anagrafica`, `zootecnia`, `particelle`, `riepilogo_colture`.
- **`salva_json(risultato, output_path)`** — Salva il risultato su file JSON.

### 5.2 `uma_extractor.py` — PDF UMA (Anagrafe Macchine Agricole)

Estrae anagrafica azienda e dati macchine da PDF UMA. Supporta due formati di PDF:

- **Formato blocco strutturato**: "Marca: ... Modello: ... Matr. Telaio: ..."
- **Formato a colonne**: intestazione su una riga, valori sulla riga successiva

Funzioni principali:
- **`estrai_anagrafica_uma(testo_pagina1)`** — CUAA, P.IVA, ragione sociale, forma giuridica, indirizzo, comune, PEC, telefono.
- **`estrai_da_testo_pagina(testo)`** — Dati singola macchina: tipologia, marca, targa, matricola, telaio, trazione, potenza CV/kW, consumi gasolio, tipo carburante, data carico, anno, tipo uso, tipo possesso, in uso ditta proprietaria, scadenza contratto, valore.
- **`elabora_pdf_uma(file_path)`** — Scorre tutte le pagine: pagina 0 = anagrafica, pagine successive = macchine (salta quelle con data di scarico).
- **`salva_json(...)`** — Salvataggio su file JSON.

### 5.3 `fattura_service.py` — Fatture Elettroniche FatturaPA

Parsing di file XML FatturaPA v1.2 da archivi ZIP organizzati per anno/tipo (emesse/ricevute).

Funzioni principali:
- **`parse_fattura_xml(xml_content)`** — Estrae dati documento (tipo, data, numero, importo totale, divisa), anagrafica cedente e cessionario, righe di dettaglio (descrizione, quantità, prezzo, IVA), dati pagamento (condizioni, modalità).
- **`estrai_fatture_da_zip(zip_path, azienda_cf_piva)`** — Itera su tutti gli XML nello ZIP, filtra per CF/P.IVA/CUAA dell'azienda se fornito, rileva anno e tipo (emesse/ricevute) dal percorso del file nello ZIP.
- **`salva_fatture_nel_db(fatture, azienda_id, db_session)`** — Salva fatture nel DB evitando duplicati (numero + anno) e crea le relative RigaFattura.

### 5.4 `visura_extractor.py` — Visure Catastali / Camerali

Estrae beni immobili (fabbricati e terreni) da PDF di visura catastale/camerale, supportando singoli PDF e archivi ZIP con più PDF.

Funzioni principali:
- **`estrai_soggetto(testo_pagina1)`** — Nome, CF, comune/data di nascita, numero e data visura.
- **`estrai_sezioni_immobili(testo_pagina)`** — Rileva sezioni immobiliari per comune e tipo catastale (Fabbricati/Terreni).
- **`estrai_righe_immobili(...)`** — Righe di dettaglio immobile (foglio, particella, sub, categoria, classe, consistenza, rendita, indirizzo).
- **`estrai_intestazione(...)`** — Proprietari, diritti reali, quote (con matching su CF del soggetto).
- **`elabora_visura(file_path)`** — Elabora un singolo PDF visura.
- **`estrai_visure_da_zip(zip_path)`** — Elabora tutti i PDF in un archivio ZIP.
- **`salva_beni_nel_db(beni, azienda_id, db_session, cf_azienda, cf_riferimento)`** — Salva beni filtrando per CF dell'azienda, evitando duplicati.

### 5.5 `report_service.py` — Generazione PDF Report BPOL/ISMEA

Genera un report PDF professionale (ReportLab) con le seguenti sezioni:

1. **Dati Anagrafici Azienda** — Denominazione, CUAA, P.IVA, forma giuridica, titolare, ATECO, indirizzo, PEC
2. **Consistenza Colturale e Territoriale** — Superficie totale, elenco particelle con comune, foglio, particella, superficie, conduzione, proprietario, fine affitto
3. **Consistenza Allevamento (BDN)** — Specie, categoria, capi, UBA, tipo produzione
4. **Terreni Gestiti per Proprietario** — Raggruppamento per proprietario con scadenze affitto
5. **Valutazione e Raccomandazioni (BPOL/ISMEA)** — Garanzie ISMEA, DSCR, controllo fondiario, piano di coltivazione, business plan bancabile

Il report è stampabile direttamente dal browser (`window.print()`).

### 5.6 `llm_classifier.py` — Classificazione Prodotti tramite LLM

Classifica automaticamente i prodotti agricoli riportati sulle fatture elettroniche.

- Supporta due provider: **OpenAI** e **OpenRouter** (modello predefinito: `google/gemma-4-26b-a4b-it:free`)
- Restituisce categoria suggerita (tra le 14 predefinite o "Altro"), sottocategoria, codice alfanumerico, livello di confidenza (alta/media/bassa) e motivazione in italiano
- Include funzionalità di matching fuzzy per evitare prodotti duplicati nel catalogo
- Istanza globale `llm_classifier` utilizzata dalle route di `app.py`

### 5.7 `ocr_llm_service.py` — OCR + LLM (Scheda 2)

Pipeline per documenti non strutturati (immagini o PDF scansionati):

- **OCR** con Tesseract (lingua italiana)
- **LLM** per estrazione di note qualitative, dati mancanti, rischi, punti di forza e raccomandazioni
- Utilizzato principalmente nella Scheda 2 (non ancora pienamente integrata nelle route principali)

### 5.8 `bdn_registro_service.py` — Registri BDN Zootecnica (Ovini, Caprini, Suini)

Estrae dati da Registri di Carico e Scarico Aziendale per ovicaprini e suini, rilasciati dalla BDN.

Funzioni principali:

- **`estrai_codice_azienda(testo)`** — Estrae il codice identificazione azienda (CUAA) dal testo.
- **`estrai_cf(testo)`** — Estrae il codice fiscale dell'allevamento/detentore.
- **`estrai_specie(testo)`** — Rileva le specie presenti (Ovini, Caprini, Suini, Bovini).
- **`estrai_riepilogo_anni(testo)`** — Estrae il riepilogo animali per anno (numero ovini, caprini, totale).
- **`calcola_fascia_eta(data_nascita, data_riferimento, specie)`** — Calcola la fascia di età:
  - Ovini/Caprini: Agnello (0-6 mesi), Agnellone (6-12 mesi), Adulto (1-4 anni), Anziano (>4 anni)
  - Suini: Suinello (0-2 mesi), Grasso (2-6 mesi), Adulto (>6 mesi)
- **`verifica_cuaa_match(cuaa_azienda, cuaa_documento)`** — Verifica corrispondenza CUAA/CF tra azienda e documento.
- **`elabora_registro_ovini(file_path)`** — Elabora registro ovicaprini (anagrafica, riepilogo anni, animali singoli).
- **`elabora_registro_suini(file_path)`** — Elabora registro suini (anagrafica, capi singoli, movimenti).
- **`salva_capi_nel_db(animali, azienda_id, db_session, registro_tipo)`** — Salva capi nel DB evitando duplicati.

---

## 6. Route dell'Applicazione (app.py)

### Route Principali

| Route | Metodo | Descrizione |
|-------|--------|-------------|
| `/` | GET | Dashboard: elenco di tutte le aziende agricole |
| `/scheda1` | GET/POST | Caricamento dati: fascicolo PDF AGEA, UMA, fatture ZIP, visura catastale |
| `/azienda/<id>` | GET | Dettaglio azienda con anagrafica, particelle, allevamenti, colture, riepilogo fatture per anno e categoria |
| `/azienda/<id>/modifica` | GET/POST | Modifica dati anagrafici azienda |
| `/azienda/<id>/elimina` | POST | Elimina azienda e tutti i dati associati |
| `/azienda/<id>/report` | GET | Report di consulenza credito (stampabile) |
| `/azienda/<id>/fatture` | GET | Elenco fatture elettroniche |
| `/azienda/<id>/fatture/<fattura_id>` | GET | Dettaglio singola fattura con righe |
| `/azienda/<id>/import-fatture` | GET/POST | Import fatture da ZIP (con opzionale chiave OpenRouter) |
| `/azienda/<id>/beni-immobiliari` | GET | Elenco beni immobiliari |
| `/azienda/<id>/import-visura` | GET/POST | Import visura catastale/camerale (PDF o ZIP) |
| `/azienda/<id>/import-bdn-registro` | GET/POST | Import Registro BDN Zootecnica (ovini, suini, caprini) |
| `/azienda/<id>/attrezzature` | GET | Elenco macchine/attrezzature UMA |
| `/azienda/<id>/macchina/<macchina_id>/modifica` | GET/POST | Modifica dati macchina agricola |
| `/azienda/<id>/terreni-proprietario` | GET | Terreni raggruppati per protocollo di possesso con salvataggio canone |
| `/azienda/<id>/prodotti` | GET | Catalogo prodotti |
| `/azienda/<id>/prodotti/<prodotto_id>/modifica` | GET/POST | Modifica prodotto |
| `/scheda2` | GET/POST | OCR + LLM (in fase di completamento) |
| `/api/estrazione-fascicolo` | POST | API: estrazione fascicolo PDF (restituisce JSON) |
| `/api/classifica-prodotto` | POST | API: classificazione prodotto tramite LLM |
| `/api/prodotti-esistenti` | GET | API: elenco prodotti censiti |
| `/azienda/<id>/aggiorna-canone` | POST | API: aggiornamento canone affitto per protocollo |

### Logica di Classificazione Fatture

La funzione `_classifica_tipo_fattura()` determina se una fattura è "emesse" (entrata) o "ricevute" (uscita):

1. Analizza prima il campo `tipo` della fattura
2. Come fallback, usa il codice documento XML (TDxx):
   - **TD01, TD02, TD03, TD04, TD05, TD08, TD09, TD16** → emesse
   - **TD06, TD07, TD17, TD18, TD19, TD20** → ricevute

---

## 7. Flusso di Funzionamento

### Flusso Tipico di Utilizzo

1. **Creazione azienda**: L'utente carica un PDF del Fascicolo Aziendale AGEA dalla Scheda 1. Il sistema estrae l'anagrafica (CUAA, P.IVA, titolare, indirizzo, ecc.) e crea o aggiorna l'azienda nel database.

2. **Import dati aggiuntivi** (opzionale, stesso form della Scheda 1):
   - PDF UMA → importa macchine e attrezzature
   - ZIP fatture elettroniche → importa fatture filtrate per CF/P.IVA/CUAA
   - PDF/Visura catastale → importa beni immobiliari filtrati per CF
   - Registro BDN Zootecnica (PDF ovini/suini) → importa capi singoli con fascia di età, verifica CUAA

3. **Consultazione azienda**: Dalla dashboard, si accede al dettaglio di ogni azienda per visualizzare anagrafica, particelle, allevamenti, colture, riepilogo finanziario per anno e categoria prodotto.

4. **Gestione fatture**: Importazione di fatture da ZIP, visualizzazione elenco e dettaglio con righe, classificazione prodotti tramite LLM.

5. **Gestione beni immobiliari**: Importazione visure catastali, visualizzazione elenco beni con rendite, diritti reali e quote.

6. **Report di consulenza**: Generazione del report PDF BPOL/ISMEA con tutte le sezioni (anagrafica, territorio, zootecnia, terreni per proprietario, esposizioni bancarie, raccomandazioni).

### Gestione File di Grandi Dimensioni

Per file troppo grandi per l'upload HTTP (limite nginx 50 MB / errore 413), il sistema supporta il **caricamento tramite percorso file sul server**: l'utente inserisce il path assoluto del file già presente nel filesystem (es. caricato via VS Code o terminale), bypassando completamente nginx.

---

## 8. Installazione e Avvio

### Prerequisiti

- Python 3.10+
- Tesseract OCR installato sul sistema (`tesseract-ocr` con pacchetto lingua italiana `ita`)
- `pdfplumber`, `Flask`, `Flask-SQLAlchemy`, `Flask-Migrate`, `reportlab`, `openai`, `python-dotenv`, `Pillow`

### Passaggi

1. Clona il repository
2. Copia `.env.example` in `.env` e configura le variabili (vedi sezione 9)
3. Installa le dipendenze:
   ```bash
   pip install -r requirements.txt
   ```
4. Avvia l'applicazione:
   ```bash
   python app.py
   ```
5. Accedi a `http://localhost:5000`

Il database SQLite viene creato automaticamente al primo avvio (`database.db`).

---

## 9. Variabili d'Ambiente (.env)

| Variabile | Descrizione | Default |
|-----------|-------------|---------|
| `SECRET_KEY` | Chiave segreta per sessioni Flask | `dev-secret-key-change-in-production` |
| `DATABASE_URL` | URI database SQLAlchemy | `sqlite:///database.db` |
| `UPLOAD_FOLDER` | Cartella file caricati | `static/uploads` |
| `MAX_CONTENT_LENGTH` | Dimensione max upload HTTP (byte) | `52428800` (50 MB) |
| `OPENAI_API_KEY` | Chiave API OpenAI | (vuoto) |
| `OPENAI_MODEL` | Modello OpenAI predefinito | `gpt-4o-mini` |
| `OPENROUTER_API_KEY` | Chiave API OpenRouter | (esempio in `.env.example`) |
| `OPENROUTER_MODEL` | Modello OpenRouter predefinito | `google/gemma-4-26b-a4b-it:free` |

> **Nota**: La chiave OpenRouter può essere configurata globalmente nel `.env` oppure per singola azienda tramite l'interfaccia di import fatture (viene salvata sul modello `Azienda`).

---

## 10. Template e Frontend

L'interfaccia utente utilizza **Bootstrap 5.3** con **Bootstrap Icons** e **jQuery DataTables** (localizzato in italiano). Tutti i template estendono `base.html` che include:

- Navbar con link a Home, Scheda 1, Scheda 2 e elenco aziende
- Sistema di flash messages (alert di successo, errore, avviso, informazione)
- Footer con riferimento a "Credit Advisory - Regione Marche | BPOL / ISMEA"
- Stili custom in `static/css/style.css` (card, report container, media query per stampa)
- JavaScript in `static/js/main.js` (inizializzazione DataTables, auto-dismiss flash dopo 5 secondi)

Il report (`report.html`) è ottimizzato per la stampa tramite CSS `@media print` che nasconde navbar, footer e pulsanti.

---

## 11. API Endpoints

| Endpoint | Metodo | Descrizione |
|----------|--------|-------------|
| `/api/estrazione-fascicolo` | POST | Carica un PDF fascicolo e restituisce il JSON con tutti i dati estratti |
| `/api/classifica-prodotto` | POST | Riceve descrizione prodotto e restituisce classificazione LLM (categoria, sottocategoria, codice, confidenza, motivazione) |
| `/api/prodotti-esistenti` | GET | Restituisce l'elenco di tutti i prodotti censiti nel database |
| `/azienda/<id>/aggiorna-canone` | POST | Aggiorna il canone di affitto per un protocollo AGEA specifico (JSON) |

---

## 12. Limitazioni e Note

- **Scheda 2 (OCR + LLM)**: Presente nel codice ma non pienamente integrata nelle route principali; richiede una chiave API OpenAI configurata.
- **Finanziamenti e Manodopera**: I modelli esistono nel database ma non ci sono route dedicate per l'inserimento/modifica tramite interfaccia (dati da inserire direttamente in DB o da estendere).
- **Prodotti**: La classificazione LLM richiede una chiave API OpenAI o OpenRouter valida; senza chiave, il sistema restituisce fallback "Altro" con confidenza bassa.
- **Database**: SQLite di default, adatto per sviluppo e piccoli carichi di lavoro; per produzione è consigliato PostgreSQL.
- **Deduplicazione**: Le fatture vengono deduplicate per numero + anno; i beni immobiliari per comune + foglio + particella + sub.
- **Visure catastali**: L'estrazione si basa su regex specifiche al formato visura italiana; formati non standard potrebbero non essere parsati correttamente.

---

## 👥 Autore

**Credit Advisory Marche** — Sistema di consulenza del credito agricolo per la Regione Marche, standard BPOL / ISMEA.