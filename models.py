"""
================================================================================
Modelli del database SQLAlchemy - Credit Advisory Marche
================================================================================

Definisce tutte le entità del sistema di consulenza del credito agricolo:

- Azienda: anagrafica azienda agricola (CUAA, P.IVA, titolare, indirizzo, ecc.)
- ParticellaCatastale: particelle dal Fascicolo AGEA con superficie e conduzione
- UsoSuolo: dettaglio uso del suolo per ogni particella
- Allevamento: dati zootecnici BDN (specie, capi, UBA)
- Fattura: fatture elettroniche (numero, data, tipo, importo)
- RigaFattura: righe di dettaglio delle fatture
- Macchina: mezzi agricoli dal PDF UMA
- Finanziamento: esposizioni bancarie
- Manodopera: giornate di lavoro e costi
- SchedaRilevazione: scheda dati con JSON
- CategoriaProdotto: categorie predefinite prodotti (14 voci)
- Prodotto: catalogo prodotti con classificazione LLM e sottocategoria "Altro"
- BeneImmobiliare: beni immobili da Visura Catastale/Camerale

Ogni modello eredita da db.Model (Flask-SQLAlchemy) e include una relazione
con l'azienda di riferimento tramite chiave esterna azienda_id.

Autore: Credit Advisory Marche
================================================================================
"""
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Azienda(db.Model):
    """
    Anagrafica azienda agricola (da Fascicolo AGEA + Visura Camerale).

    Rappresenta l'entità centrale del sistema. Contiene tutti i dati
    identificativi e fiscali dell'azienda, inclusa la chiave API OpenRouter
    per la classificazione automatica dei prodotti.

    Relazioni (una azienda ha molti):
        - particelle: ParticelleCatastale (1:N)
        - uso_suolo: UsoSuolo (1:N)
        - allevamenti: Allevamento (1:N)
        - fatture: Fattura (1:N)
        - macchine: Macchina (1:N)
        - finanziamenti: Finanziamento (1:N)
        - manodopera: Manodopera (1:N)
        - scheda_rilevazione: SchedaRilevazione (1:1)
        - beni_immobiliari: BeneImmobiliare (1:N)
    """
    __tablename__ = 'azienda'

    id = db.Column(db.Integer, primary_key=True)
    cuaa = db.Column(db.String(50), unique=True, nullable=False, index=True)
    partita_iva = db.Column(db.String(20), nullable=True)
    denominazione = db.Column(db.String(200), nullable=True)
    forma_giuridica = db.Column(db.String(100), nullable=True)
    titolare = db.Column(db.String(200), nullable=True)
    titolare_cf = db.Column(db.String(50), nullable=True)
    titolare_nome = db.Column(db.String(200), nullable=True)
    data_nascita = db.Column(db.String(20), nullable=True)
    comune_nascita = db.Column(db.String(100), nullable=True)
    provincia_nascita = db.Column(db.String(10), nullable=True)
    indirizzo = db.Column(db.String(300), nullable=True)
    comune = db.Column(db.String(100), nullable=True)
    provincia = db.Column(db.String(10), nullable=True)
    cap = db.Column(db.String(10), nullable=True)
    pec = db.Column(db.String(200), nullable=True)
    email = db.Column(db.String(200), nullable=True)
    telefono = db.Column(db.String(50), nullable=True)
    ateco = db.Column(db.String(100), nullable=True)
    numero_rea = db.Column(db.String(50), nullable=True)
    data_iscrizione_ri = db.Column(db.String(20), nullable=True)
    data_iscrizione_inps = db.Column(db.String(20), nullable=True)
    matricola_inps = db.Column(db.String(50), nullable=True)
    ote = db.Column(db.String(100), nullable=True)
    dimensione_ote = db.Column(db.Float, nullable=True)
    plv = db.Column(db.Float, nullable=True)
    openrouter_api_key = db.Column(db.String(500), nullable=True)
    data_creazione = db.Column(db.DateTime, default=datetime.utcnow)
    data_aggiornamento = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    particelle = db.relationship('ParticellaCatastale', backref='azienda', lazy='dynamic', cascade='all, delete-orphan')
    uso_suolo = db.relationship('UsoSuolo', backref='azienda', lazy='dynamic', cascade='all, delete-orphan')
    allevamenti = db.relationship('Allevamento', backref='azienda', lazy='dynamic', cascade='all, delete-orphan')
    fatture = db.relationship('Fattura', backref='azienda', lazy='dynamic', cascade='all, delete-orphan')
    macchine = db.relationship('Macchina', backref='azienda', lazy='dynamic', cascade='all, delete-orphan')
    finanziamenti = db.relationship('Finanziamento', backref='azienda', lazy='dynamic', cascade='all, delete-orphan')
    manodopera = db.relationship('Manodopera', backref='azienda', lazy='dynamic', cascade='all, delete-orphan')
    capi_allevamento = db.relationship('CapoAllevamento', back_populates='azienda', lazy='dynamic', cascade='all, delete-orphan')
    scheda_rilevazione = db.relationship('SchedaRilevazione', backref='azienda', uselist=False, cascade='all, delete-orphan')
    beni_immobiliari = db.relationship('BeneImmobiliare', back_populates='azienda', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id, 'cuaa': self.cuaa, 'partita_iva': self.partita_iva,
            'denominazione': self.denominazione, 'forma_giuridica': self.forma_giuridica,
            'titolare': self.titolare, 'data_nascita': self.data_nascita,
            'comune_nascita': self.comune_nascita, 'provincia_nascita': self.provincia_nascita,
            'indirizzo': self.indirizzo, 'comune': self.comune, 'provincia': self.provincia,
            'cap': self.cap, 'pec': self.pec, 'email': self.email, 'telefono': self.telefono,
            'ateco': self.ateco, 'numero_rea': self.numero_rea,
            'data_iscrizione_ri': self.data_iscrizione_ri, 'ote': self.ote,
            'dimensione_ote': self.dimensione_ote, 'plv': self.plv,
        }


class ParticellaCatastale(db.Model):
    """
    Particelle catastali dal Fascicolo AGEA.

    Rappresenta una particella catastale con relativi dati di superficie,
    forma di conduzione, proprietario e date di affitto.

    Relazioni:
        - uso_suolo: UsoSuolo (1:N, dettaglio uso del suolo per questa particella)
    """
    __tablename__ = 'particella_catastale'

    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    pagina = db.Column(db.Integer, nullable=True)
    progressivo = db.Column(db.String(20), nullable=True)
    comune = db.Column(db.String(100), nullable=True, index=True)
    sezione = db.Column(db.String(10), nullable=True)
    foglio = db.Column(db.String(20), nullable=True, index=True)
    particella = db.Column(db.String(20), nullable=True, index=True)
    sub = db.Column(db.String(20), nullable=True)
    superficie_catastale = db.Column(db.String(50), nullable=True)
    superficie_ha = db.Column(db.Float, nullable=True)
    superficie_aa = db.Column(db.Float, nullable=True)
    superficie_grafica = db.Column(db.String(50), nullable=True)
    superficie_grafica_ha = db.Column(db.Float, nullable=True)
    superficie_condotta = db.Column(db.String(50), nullable=True)
    superficie_condotta_ha = db.Column(db.Float, nullable=True)
    forma_conduzione = db.Column(db.String(50), nullable=True)
    proprietario = db.Column(db.String(200), nullable=True, index=True)
    parziale = db.Column(db.String(10), nullable=True)
    data_inizio = db.Column(db.String(20), nullable=True)
    data_fine = db.Column(db.String(20), nullable=True)
    protocollo_agea = db.Column(db.String(100), nullable=True)
    canone = db.Column(db.String(100), nullable=True)

    uso_suolo = db.relationship('UsoSuolo', backref='particella', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id, 'pagina': self.pagina,
            'progressivo': self.progressivo, 'comune': self.comune, 'sezione': self.sezione,
            'foglio': self.foglio, 'particella': self.particella, 'sub': self.sub,
            'superficie_catastale': self.superficie_catastale, 'superficie_ha': self.superficie_ha,
            'superficie_aa': self.superficie_aa, 'superficie_grafica': self.superficie_grafica,
            'superficie_condotta': self.superficie_condotta, 'forma_conduzione': self.forma_conduzione,
            'proprietario': self.proprietario, 'parziale': self.parziale,
            'data_inizio': self.data_inizio, 'data_fine': self.data_fine,
            'protocollo_agea': self.protocollo_agea,
        }


class UsoSuolo(db.Model):
    """
    Dettaglio uso del suolo per una particella catastale.

    Contiene i codici di occupazione, destinazione d'uso, qualità e varietà
    per ogni particella dell'azienda.

    Relazioni:
        - particella: ParticellaCatastale (N:1)
    """
    __tablename__ = 'uso_suolo'
    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    particella_id = db.Column(db.Integer, db.ForeignKey('particella_catastale.id'), nullable=True)
    cod_occupazione = db.Column(db.String(20), nullable=True)
    occupazione_suolo = db.Column(db.String(200), nullable=True)
    cod_destinazione = db.Column(db.String(20), nullable=True)
    destinazione_uso = db.Column(db.String(200), nullable=True)
    cod_uso = db.Column(db.String(20), nullable=True)
    uso = db.Column(db.String(200), nullable=True)
    cod_qualita = db.Column(db.String(20), nullable=True)
    qualita = db.Column(db.String(200), nullable=True)
    cod_varieta = db.Column(db.String(20), nullable=True)
    varieta = db.Column(db.String(200), nullable=True)

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id, 'particella_id': self.particella_id,
            'cod_occupazione': self.cod_occupazione, 'occupazione_suolo': self.occupazione_suolo,
            'cod_destinazione': self.cod_destinazione, 'destinazione_uso': self.destinazione_uso,
            'cod_uso': self.cod_uso, 'uso': self.uso, 'cod_qualita': self.cod_qualita,
            'qualita': self.qualita, 'cod_varieta': self.cod_varieta, 'varieta': self.varieta,
        }


class Allevamento(db.Model):
    """
    Dati zootecnici BDN (Banca Dati Nazionale).

    Rappresenta un allevamento con specie, categoria, consistenza capi, UBA
    e altre informazioni relative alla produzione animale.

    Relazioni:
        - azienda: Azienda (N:1)
    """
    __tablename__ = 'allevamento'
    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    codice_allevamento = db.Column(db.String(50), nullable=True)
    indirizzo = db.Column(db.String(300), nullable=True)
    specie_allevata = db.Column(db.String(100), nullable=True, index=True)
    categoria = db.Column(db.String(100), nullable=True)
    modalita_allevamento = db.Column(db.String(100), nullable=True)
    tipo_produzione = db.Column(db.String(100), nullable=True)
    consistenza_capi = db.Column(db.Integer, nullable=True)
    uba = db.Column(db.Float, nullable=True)
    tipo_allevamento = db.Column(db.String(100), nullable=True)
    data_inizio = db.Column(db.String(20), nullable=True)
    proprietario_detentore = db.Column(db.String(200), nullable=True)
    data_aggiornamento_bdn = db.Column(db.String(20), nullable=True)
    dettaglio_capi = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id,
            'codice_allevamento': self.codice_allevamento, 'indirizzo': self.indirizzo,
            'specie_allevata': self.specie_allevata, 'categoria': self.categoria,
            'modalita_allevamento': self.modalita_allevamento, 'tipo_produzione': self.tipo_produzione,
            'consistenza_capi': self.consistenza_capi, 'uba': self.uba,
            'tipo_allevamento': self.tipo_allevamento, 'data_inizio': self.data_inizio,
            'proprietario_detentore': self.proprietario_detentore,
            'data_aggiornamento_bdn': self.data_aggiornamento_bdn,
            'dettaglio_capi': self.dettaglio_capi,
        }


class CapoAllevamento(db.Model):
    """
    Singolo capo di bestiame censito dal Registro BDN Zootecnica (ovini, suini, caprini, bovini, ecc.).

    Memorizza i dati di ogni animale individuato singolarmente con data di nascita,
    ingresso, uscita, sesso, razza, motivo carico/scarico e fascia di età calcolata.

    Relazioni:
        - azienda: Azienda (N:1)
    """
    __tablename__ = 'capo_allevamento'

    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    specie = db.Column(db.String(50), nullable=True, index=True)  # Ovini, Caprini, Suini, Bovini, ecc.
    codice_identificazione = db.Column(db.String(50), nullable=True, index=True)  # Codice auricolare/elettronico
    codice_elettronico = db.Column(db.String(50), nullable=True)  # Codice identificazione elettronica (chip)
    data_nascita = db.Column(db.String(20), nullable=True)
    sesso = db.Column(db.String(10), nullable=True)  # M, F
    razza = db.Column(db.String(100), nullable=True)
    data_ingresso = db.Column(db.String(20), nullable=True)  # Data di ingresso in azienda
    data_uscita = db.Column(db.String(20), nullable=True)  # Data di morte o vendita
    motivo_uscita = db.Column(db.String(100), nullable=True)  # Causale uscita (W, V, M, ecc.)
    destinazione = db.Column(db.String(200), nullable=True)  # Destinazione uscita
    trasportatore = db.Column(db.String(100), nullable=True)  # Codice trasportatore
    mezzo_trasporto = db.Column(db.String(50), nullable=True)  # N. immatricolazione mezzo
    data_riferimento = db.Column(db.String(20), nullable=True)  # Data di riferimento per calcolo fascia età
    fascia_eta = db.Column(db.String(50), nullable=True)  # Fascia età calcolata (es. Agnello, Adulto, Anziano)
    registro_tipo = db.Column(db.String(30), nullable=True)  # Tipo registro: 'ovini', 'suini', 'caprini', 'bdn'
    numero_progressivo = db.Column(db.String(20), nullable=True)  # N. progressivo nel registro
    dati_extra = db.Column(db.Text, nullable=True)  # JSON con campi aggiuntivi specifici del registro

    azienda = db.relationship('Azienda', back_populates='capi_allevamento', lazy='select')

    def to_dict(self):
        return {
            'id': self.id,
            'azienda_id': self.azienda_id,
            'specie': self.specie,
            'codice_identificazione': self.codice_identificazione,
            'codice_elettronico': self.codice_elettronico,
            'data_nascita': self.data_nascita,
            'sesso': self.sesso,
            'razza': self.razza,
            'data_ingresso': self.data_ingresso,
            'data_uscita': self.data_uscita,
            'motivo_uscita': self.motivo_uscita,
            'destinazione': self.destinazione,
            'trasportatore': self.trasportatore,
            'mezzo_trasporto': self.mezzo_trasporto,
            'data_riferimento': self.data_riferimento,
            'fascia_eta': self.fascia_eta,
            'registro_tipo': self.registro_tipo,
            'numero_progressivo': self.numero_progressivo,
            'dati_extra': self.dati_extra,
        }


class Fattura(db.Model):
    """
    Fatture elettroniche (numero, data, tipo, importo).

    Memorizza i dati principali delle fatture importate da XML FatturaPA.
    Le righe di dettaglio sono gestite nel modello RigaFattura.

    Relazioni:
        - azienda: Azienda (N:1)
        - righe: RigaFattura (1:N)
    """
    __tablename__ = 'fattura'
    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    numero = db.Column(db.String(100), nullable=True)
    data = db.Column(db.String(20), nullable=True)
    tipo = db.Column(db.String(20), nullable=True)  # 'emesse' o 'ricevute'
    tipo_documento = db.Column(db.String(20), nullable=True)  # tipo documento XML (TD01, TD02, ...)
    importo = db.Column(db.Float, nullable=True)
    fornitore_cliente = db.Column(db.String(300), nullable=True)
    xml_sdi = db.Column(db.Text, nullable=True)
    anno = db.Column(db.Integer, nullable=True, index=True)

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id, 'numero': self.numero,
            'data': self.data, 'tipo': self.tipo, 'importo': self.importo,
            'fornitore_cliente': self.fornitore_cliente, 'anno': self.anno,
        }


class Macchina(db.Model):
    """
    Mezzi agricoli dal PDF UMA (Anagrafe Macchine Agricole Regione Marche).

    Contiene modello, marca, targa, potenza, consumi, tipo uso, possesso e valore.

    Relazioni:
        - azienda: Azienda (N:1)
    """
    __tablename__ = 'macchina'
    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    modello = db.Column(db.String(200), nullable=True)
    marca = db.Column(db.String(200), nullable=True)
    matricola = db.Column(db.String(100), nullable=True)
    telaio = db.Column(db.String(100), nullable=True)
    trazione = db.Column(db.String(100), nullable=True)
    targa = db.Column(db.String(50), nullable=True)
    peso_tara = db.Column(db.String(50), nullable=True)
    potenza_kw = db.Column(db.Float, nullable=True)
    potenza_cv = db.Column(db.Float, nullable=True)
    consumi_gasolio_l = db.Column(db.Float, nullable=True)
    tipo_carburante = db.Column(db.String(100), nullable=True)
    anno = db.Column(db.Integer, nullable=True)
    tipologia = db.Column(db.String(200), nullable=True)
    data_carico = db.Column(db.String(20), nullable=True)
    tipo_uso = db.Column(db.String(100), nullable=True)
    tipo_possesso = db.Column(db.String(100), nullable=True)
    in_uso_ditta_proprietaria = db.Column(db.String(10), nullable=True)
    scadenza_contratto = db.Column(db.String(20), nullable=True)
    valore = db.Column(db.String(100), nullable=True)

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id, 'modello': self.modello,
            'marca': self.marca, 'matricola': self.matricola, 'telaio': self.telaio,
            'trazione': self.trazione, 'targa': self.targa, 'peso_tara': self.peso_tara,
            'potenza_kw': self.potenza_kw, 'potenza_cv': self.potenza_cv,
            'consumi_gasolio_l': self.consumi_gasolio_l, 'tipo_carburante': self.tipo_carburante,
            'anno': self.anno, 'tipologia': self.tipologia,
            'data_carico': self.data_carico, 'tipo_uso': self.tipo_uso,
            'tipo_possesso': self.tipo_possesso,
            'in_uso_ditta_proprietaria': self.in_uso_ditta_proprietaria,
            'scadenza_contratto': self.scadenza_contratto,
            'valore': self.valore,
        }


class Finanziamento(db.Model):
    """
    Esposizioni bancarie dell'azienda.

    Contiene banca, tipo, importo, rata mensile, residuo, scadenza e segnalazione CRIF.

    Relazioni:
        - azienda: Azienda (N:1)
    """
    __tablename__ = 'finanziamento'
    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    banca = db.Column(db.String(200), nullable=True)
    tipo = db.Column(db.String(50), nullable=True)
    importo = db.Column(db.Float, nullable=True)
    rata_mensile = db.Column(db.Float, nullable=True)
    residuo = db.Column(db.Float, nullable=True)
    scadenza = db.Column(db.String(20), nullable=True)
    segnalazione_crif = db.Column(db.String(100), nullable=True)
    note = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id, 'banca': self.banca,
            'tipo': self.tipo, 'importo': self.importo, 'rata_mensile': self.rata_mensile,
            'residuo': self.residuo, 'scadenza': self.scadenza,
            'segnalazione_crif': self.segnalazione_crif, 'note': self.note,
        }


class Manodopera(db.Model):
    """
    Giornate di lavoro e costi di manodopera dell'azienda.

    Relazioni:
        - azienda: Azienda (N:1)
    """
    __tablename__ = 'manodopera'
    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    giornate = db.Column(db.Integer, nullable=True)
    qualifica = db.Column(db.String(20), nullable=True)
    costo_giornaliero = db.Column(db.Float, nullable=True)
    periodo = db.Column(db.String(50), nullable=True)

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id, 'giornate': self.giornate,
            'qualifica': self.qualifica, 'costo_giornaliero': self.costo_giornaliero,
            'periodo': self.periodo,
        }


class SchedaRilevazione(db.Model):
    """
    Scheda rilevazione dati con JSON e note qualitative.

    Memorizza i dati della Scheda 2 (OCR + LLM) e lo stato di compilazione.

    Relazioni:
        - azienda: Azienda (1:1)
    """
    __tablename__ = 'scheda_rilevazione'
    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, unique=True)
    stato = db.Column(db.String(30), default='bozza')
    dati_json = db.Column(db.Text, nullable=True)
    note_qualitative = db.Column(db.Text, nullable=True)
    data_compilazione = db.Column(db.DateTime, default=datetime.utcnow)
    data_aggiornamento = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id, 'stato': self.stato,
            'dati_json': self.dati_json, 'note_qualitative': self.note_qualitative,
        }


class CategoriaProdotto(db.Model):
    """
    Categorie prodotti per classificazione fatture (agricoltura).

    Contiene le 14 categorie predefinite usate per classificare i prodotti
    estratti dalle fatture elettroniche.

    Relazioni:
        - prodotti: Prodotto (1:N)
    """
    __tablename__ = 'categoria_prodotto'
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False, unique=True)
    descrizione = db.Column(db.String(300), nullable=True)
    codice_ateco = db.Column(db.String(20), nullable=True)

    prodotti = db.relationship('Prodotto', backref='categoria', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id, 'nome': self.nome, 'descrizione': self.descrizione,
            'codice_ateco': self.codice_ateco,
        }


class Prodotto(db.Model):
    """
    Catalogo prodotti censiti (da fatture o inseriti manualmente).

    Contiene descrizione, categoria, classificazione LLM e eventuale
    sottocategoria quando la categoria è "Altro".

    Relazioni:
        - categoria: CategoriaProdotto (N:1)
        - righe_fattura: RigaFattura (1:N)
    """
    __tablename__ = 'prodotto'
    id = db.Column(db.Integer, primary_key=True)
    codice = db.Column(db.String(50), nullable=True, index=True)  # codice interno o del fornitore
    descrizione = db.Column(db.String(300), nullable=False)
    categoria_id = db.Column(db.Integer, db.ForeignKey('categoria_prodotto.id'), nullable=True)
    categoria_llm = db.Column(db.String(100), nullable=True)  # classificazione suggerita da LLM
    sottocategoria_altro = db.Column(db.String(100), nullable=True)  # sottocategoria quando categoria è "Altro"
    nota = db.Column(db.Text, nullable=True)
    data_creazione = db.Column(db.DateTime, default=datetime.utcnow)

    righe_fattura = db.relationship('RigaFattura', backref='prodotto', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id, 'codice': self.codice, 'descrizione': self.descrizione,
            'categoria_id': self.categoria_id, 'categoria_nome': self.categoria.nome if self.categoria else None,
            'categoria_llm': self.categoria_llm, 'sottocategoria_altro': self.sottocategoria_altro, 'nota': self.nota,
        }


class BeneImmobiliare(db.Model):
    """
    Beni immobili di proprietà dell'azienda (da Visura Camerale/Catastale).

    Memorizza i dati estratti dalle visure catastali: comune, foglio,
    particella, categoria, rendita, diritto reale, quota e intestatario.

    Relazioni:
        - azienda: Azienda (N:1)
    """
    __tablename__ = 'bene_immobiliare'

    id = db.Column(db.Integer, primary_key=True)
    azienda_id = db.Column(db.Integer, db.ForeignKey('azienda.id'), nullable=False, index=True)
    numero_visura = db.Column(db.String(50), nullable=True)
    data_visura = db.Column(db.String(20), nullable=True)
    comune = db.Column(db.String(100), nullable=True, index=True)
    codice_comune = db.Column(db.String(10), nullable=True)
    tipo_catastale = db.Column(db.String(20), nullable=True)  # Fabbricati / Terreni
    foglio = db.Column(db.String(20), nullable=True)
    particella = db.Column(db.String(20), nullable=True, index=True)
    sub = db.Column(db.String(20), nullable=True)
    categoria = db.Column(db.String(20), nullable=True)  # es. A/2, F/2, SEMINATIVO
    classe = db.Column(db.String(10), nullable=True)
    consistenza = db.Column(db.String(50), nullable=True)  # vani, mq, ha are ca
    rendita = db.Column(db.Float, nullable=True)
    indirizzo = db.Column(db.String(300), nullable=True)
    diritto_reale = db.Column(db.String(50), nullable=True)  # Proprieta, Nuda proprieta, Usufrutto, ecc.
    quota_proprieta = db.Column(db.String(50), nullable=True)  # es. 1/2, 33/2430
    intestatario = db.Column(db.String(200), nullable=True)  # nome del proprietario nella visura
    cf_intestatario = db.Column(db.String(50), nullable=True)
    dati_derivanti_da = db.Column(db.String(300), nullable=True)
    note = db.Column(db.Text, nullable=True)

    azienda = db.relationship('Azienda', back_populates='beni_immobiliari')

    def to_dict(self):
        return {
            'id': self.id, 'azienda_id': self.azienda_id,
            'numero_visura': self.numero_visura, 'data_visura': self.data_visura,
            'comune': self.comune, 'codice_comune': self.codice_comune,
            'tipo_catastale': self.tipo_catastale, 'foglio': self.foglio,
            'particella': self.particella, 'sub': self.sub,
            'categoria': self.categoria, 'classe': self.classe,
            'consistenza': self.consistenza, 'rendita': self.rendita,
            'indirizzo': self.indirizzo, 'diritto_reale': self.diritto_reale,
            'quota_proprieta': self.quota_proprieta, 'intestatario': self.intestatario,
            'cf_intestatario': self.cf_intestatario,
            'dati_derivanti_da': self.dati_derivanti_da, 'note': self.note,
        }


class RigaFattura(db.Model):
    """
    Righe di dettaglio delle fatture elettroniche.

    Memorizza descrizione, quantità, prezzo unitario, prezzo totale e aliquota IVA
    per ogni riga di una fattura.

    Relazioni:
        - fattura: Fattura (N:1)
        - prodotto: Prodotto (N:1, opzionale)
    """
    __tablename__ = 'riga_fattura'
    id = db.Column(db.Integer, primary_key=True)
    fattura_id = db.Column(db.Integer, db.ForeignKey('fattura.id'), nullable=False, index=True)
    prodotto_id = db.Column(db.Integer, db.ForeignKey('prodotto.id'), nullable=True)
    numero_linea = db.Column(db.Integer, nullable=True)
    descrizione = db.Column(db.String(500), nullable=True)
    quantita = db.Column(db.Float, nullable=True)
    unita_misura = db.Column(db.String(20), nullable=True)
    prezzo_unitario = db.Column(db.Float, nullable=True)
    prezzo_totale = db.Column(db.Float, nullable=True)
    aliquota_iva = db.Column(db.Float, nullable=True)

    fattura = db.relationship('Fattura', backref='righe')

    def to_dict(self):
        return {
            'id': self.id, 'fattura_id': self.fattura_id, 'prodotto_id': self.prodotto_id,
            'numero_linea': self.numero_linea, 'descrizione': self.descrizione,
            'quantita': self.quantita, 'unita_misura': self.unita_misura,
            'prezzo_unitario': self.prezzo_unitario, 'prezzo_totale': self.prezzo_totale,
            'aliquota_iva': self.aliquota_iva,
        }