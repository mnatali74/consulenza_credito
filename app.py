"""
================================================================================
Applicazione Flask - Credit Advisory Marche
================================================================================

Sistema di consulenza del credito agricolo per l'analisi e la gestione di
aziende agricole. Supporta l'estrazione di dati da:

- Fascicolo Aziendale AGEA (PDF)
- PDF UMA (Anagrafe Macchine Agricole)
- Fatture Elettroniche XML FatturaPA (ZIP)
- Visure Catastali/Camerali (PDF o ZIP con più visure)

Funzionalità principali:
- Gestione anagrafiche aziende (CUAA, P.IVA, titolare, indirizzo, ecc.)
- Importazione e classificazione prodotti tramite LLM (OpenAI/OpenRouter)
- Riepilogo entrate/uscite per anno e per categoria prodotto
- Estrazione beni immobiliari da visure catastali
- Generazione report di consulenza credito (standard BPOL/ISMEA)

Route principali:
- GET /                         : Dashboard aziende
- GET/POST /scheda1             : Caricamento dati (fascicolo, UMA, fatture, visure)
- GET /azienda/<id>             : Dettaglio azienda con riepiloghi
- GET/POST /azienda/<id>/import-fatture : Import fatture
- GET/POST /azienda/<id>/import-visura  : Import visure catastali
- GET /azienda/<id>/beni-immobiliari    : Elenco beni immobiliari
- GET /report/<id>              : Report consulenza credito
- GET /api/estrazione-fascicolo : API estrazione fascicolo

Autore: Credit Advisory Marche
================================================================================
"""
import os
import json
from datetime import datetime, timezone
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from werkzeug.utils import secure_filename
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

from config import Config
from models import db
from services.pdf_extractor import elabora_pdf_fascicolo, salva_json
from services.uma_extractor import elabora_pdf_uma
from services.fattura_service import estrai_fatture_da_zip, salva_fatture_nel_db, parse_fattura_xml
from services.llm_classifier import LLMClassifier, llm_classifier, CATEGORIE_AGRICOLE, DEFAULT_OPENROUTER_MODEL
from services.visura_extractor import elabora_visura, salva_beni_nel_db, estrai_visure_da_zip
from services.bdn_registro_service import (
    elabora_registro_ovini,
    elabora_registro_suini,
    salva_capi_nel_db,
    verifica_cuaa_match,
)


# ---------------------------------------------------------------------------
# Tipi documento FatturaPA mappati a entrate/uscite come fallback
# per record esistenti che hanno solo il tipo documento XML (TDxx)
# ---------------------------------------------------------------------------
TIPI_DOCUMENTO_EMMESSE = {'TD01', 'TD02', 'TD03', 'TD04', 'TD05', 'TD08', 'TD09', 'TD16'}
TIPI_DOCUMENTO_RICEVUTE = {'TD06', 'TD07', 'TD17', 'TD18', 'TD19', 'TD20'}


def _classifica_tipo_fattura(fattura):
    """
    Restituisce 'emesse', 'ricevute' o None per una fattura.

    Analizza prima il campo 'tipo' della fattura. Se non è impostato,
    usa il codice documento XML (TDxx) come fallback per classificare
    la fattura come entrata o uscita.

    Parametri:
        fattura: Oggetto Fattura dal database.

    Restituisce:
        'emesse', 'ricevute' o None.
    """
    t = (fattura.tipo or '').strip().lower()
    if t == 'emesse':
        return 'emesse'
    if t == 'ricevute':
        return 'ricevute'
    # Fallback per record esistenti con tipo documento XML (TDxx)
    td = (fattura.tipo_documento or '').strip().upper()
    if td in TIPI_DOCUMENTO_EMMESSE:
        return 'emesse'
    if td in TIPI_DOCUMENTO_RICEVUTE:
        return 'ricevute'
    return None


def create_app():
    """
    Crea e configura l'applicazione Flask.

    Inizializza:
    - Configurazione da config.py
    - Database SQLAlchemy e Flask-Migrate
    - Cartella di upload (creata se non esiste)

    Registra tutte le route dell'applicazione.

    Restituisce:
        L'istanza Flask configurata.
    """
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    Migrate(app, db)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    @app.route('/')
    def index():
        """Dashboard principale: elenco di tutte le aziende agricole."""
        from models import Azienda
        aziende = Azienda.query.order_by(Azienda.data_creazione.desc()).all()
        return render_template('index.html', aziende=aziende)

    with app.app_context():
        db.create_all()

    @app.route('/scheda1', methods=['GET', 'POST'])
    def scheda1():
        from models import Azienda, ParticellaCatastale, UsoSuolo, Allevamento, SchedaRilevazione, Finanziamento, Macchina, Fattura, Manodopera
        if request.method == 'POST':
            file = request.files.get('fascicolo_pdf')
            if not file or file.filename == '':
                flash('Nessun file selezionato', 'danger')
                return redirect(request.url)
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            try:
                risultato = elabora_pdf_fascicolo(filepath)
                salva_json(risultato)
                anag = risultato.get('anagrafica', {})
                cuaa = anag.get('cuaa', '')
                azienda = Azienda.query.filter_by(cuaa=cuaa).first()
                if azienda:
                    ParticellaCatastale.query.filter_by(azienda_id=azienda.id).delete()
                    UsoSuolo.query.filter_by(azienda_id=azienda.id).delete()
                    Allevamento.query.filter_by(azienda_id=azienda.id).delete()
                    SchedaRilevazione.query.filter_by(azienda_id=azienda.id).delete()
                    Finanziamento.query.filter_by(azienda_id=azienda.id).delete()
                    Macchina.query.filter_by(azienda_id=azienda.id).delete()
                    Fattura.query.filter_by(azienda_id=azienda.id).delete()
                    Manodopera.query.filter_by(azienda_id=azienda.id).delete()
                    db.session.flush()
                else:
                    azienda = Azienda(cuaa=cuaa)
                    db.session.add(azienda)
                azienda.partita_iva = anag.get('partita_iva')
                azienda.denominazione = anag.get('denominazione')
                azienda.forma_giuridica = anag.get('forma_giuridica')
                azienda.titolare_cf = anag.get('titolare_cf')
                azienda.titolare_nome = anag.get('titolare_nome')
                azienda.data_nascita = anag.get('data_nascita')
                azienda.comune_nascita = anag.get('comune_nascita')
                azienda.provincia_nascita = anag.get('provincia_nascita')
                azienda.indirizzo = anag.get('indirizzo')
                azienda.cap = anag.get('cap')
                azienda.comune = anag.get('comune')
                azienda.provincia = anag.get('provincia')
                azienda.pec = anag.get('pec')
                azienda.email = anag.get('mail')
                azienda.telefono = anag.get('telefono')
                azienda.ateco = anag.get('ateco')
                azienda.numero_rea = anag.get('numero_rea')
                azienda.data_iscrizione_ri = anag.get('data_iscrizione_ri')
                azienda.data_aggiornamento = datetime.now(timezone.utc)
                db.session.flush()

                # Gestione caricamento UMA (opzionale)
                uma_file = request.files.get('uma_pdf')
                if uma_file and uma_file.filename != '':
                    uma_filename = secure_filename(uma_file.filename)
                    uma_filepath = os.path.join(app.config['UPLOAD_FOLDER'], uma_filename)
                    uma_file.save(uma_filepath)
                    try:
                        risultato_uma = elabora_pdf_uma(uma_filepath)
                        anag_uma = risultato_uma.get('anagrafica', {})
                        cuaa_uma = anag_uma.get('cuaa', '')
                        cuaa_fascicolo = anag.get('cuaa', '')

                        # Verifica CUAA
                        difformita_cuaa = bool(azienda.cuaa and cuaa_uma and azienda.cuaa != cuaa_uma)
                        if difformita_cuaa:
                            flash(f'Attenzione: CUAA nel PDF UMA ({cuaa_uma}) differisce da quello del Fascicolo ({cuaa_fascicolo}). I dati UMA verranno comunque salvati.', 'warning')

                        # Salva le macchine
                        def _to_float(val):
                            try:
                                return float(val)
                            except (TypeError, ValueError):
                                return None

                        macchine_da_salvare = risultato_uma.get('macchine', [])
                        conta_macchine = 0
                        for m in macchine_da_salvare:
                            macchina = Macchina(
                                azienda_id=azienda.id,
                                modello=m.get('modello'),
                                marca=m.get('marca'),
                                matricola=m.get('matricola'),
                                telaio=m.get('telaio'),
                                trazione=m.get('trazione'),
                                targa=m.get('targa'),
                                peso_tara=m.get('peso_tara'),
                                potenza_kw=_to_float(m.get('potenza_kw')),
                                potenza_cv=_to_float(m.get('potenza_cv')),
                                consumi_gasolio_l=_to_float(m.get('consumi_gasolio_l')),
                                tipo_carburante=m.get('tipo_carburante'),
                                anno=int(m.get('anno')) if m.get('anno') and m.get('anno').isdigit() else None,
                                tipologia=m.get('tipologia'),
                                data_carico=m.get('data_carico'),
                                tipo_uso=m.get('tipo_uso'),
                                tipo_possesso=m.get('tipo_possesso'),
                                in_uso_ditta_proprietaria=m.get('in_uso_ditta_proprietaria'),
                                scadenza_contratto=m.get('scadenza_contratto'),
                                valore=m.get('valore'),
                            )
                            db.session.add(macchina)
                            conta_macchine += 1
                        db.session.commit()
                        msg = f'UMA elaborato! {conta_macchine} macchine salvate.'
                        if difformita_cuaa:
                            msg += f' ATTENZIONE: CUAA del PDF ({cuaa_uma}) differisce da quello dell\'azienda ({azienda.cuaa}).'
                        flash(msg, 'success')
                    except Exception as e:
                        db.session.rollback()
                        flash(f'Errore durante l\'elaborazione UMA: {str(e)}', 'warning')

                for p in risultato.get('particelle', []):
                    esistente = ParticellaCatastale.query.filter_by(
                        azienda_id=azienda.id, foglio=p.get('foglio'), particella=p.get('particella')
                    ).first()
                    if esistente:
                        continue
                    particella = ParticellaCatastale(
                        azienda_id=azienda.id, pagina=p.get('pagina'),
                        progressivo=p.get('progressivo'), comune=p.get('comune'),
                        foglio=p.get('foglio'), particella=p.get('particella'),
                        superficie_catastale=p.get('superficie_catastale'),
                        superficie_ha=p.get('superficie_ha'),
                        superficie_aa=p.get('superficie_aa'),
                        superficie_grafica=p.get('superficie_grafica'),
                        superficie_grafica_ha=p.get('superficie_grafica_ha'),
                        superficie_condotta=p.get('superficie_condotta'),
                        superficie_condotta_ha=p.get('superficie_condotta_ha'),
                        forma_conduzione=p.get('forma_conduzione', 'N/D'),
                        proprietario=p.get('proprietario', 'N/D'),
                        parziale=p.get('parziale', 'NO'),
                        data_inizio=p.get('data_inizio', ''),
                        data_fine=p.get('data_fine', ''),
                        protocollo_agea=p.get('protocollo_agea', ''),
                        canone=p.get('canone', ''),
                    )
                    db.session.add(particella)
                    db.session.flush()
                    uso = p.get('dettaglio_uso', {})
                    uso_suolo = UsoSuolo(
                        azienda_id=azienda.id, particella_id=particella.id,
                        cod_occupazione=uso.get('cod_occupazione'),
                        occupazione_suolo=uso.get('occupazione_suolo'),
                        cod_destinazione=uso.get('cod_destinazione'),
                        destinazione_uso=uso.get('destinazione_uso'),
                        cod_uso=uso.get('cod_uso'),
                        uso=uso.get('uso'),
                        cod_qualita=uso.get('cod_qualita'),
                        qualita=uso.get('qualita'),
                        cod_varieta=uso.get('cod_varieta'),
                        varieta=uso.get('varieta'),
                    )
                    db.session.add(uso_suolo)
                for z in risultato.get('zootecnia', []):
                    allevamento = Allevamento(
                        azienda_id=azienda.id,
                        codice_allevamento=z.get('codice_allevamento'),
                        indirizzo=z.get('indirizzo'),
                        specie_allevata=z.get('specie_allevata'),
                        categoria=z.get('categoria'),
                        modalita_allevamento=z.get('modalita_allevamento'),
                        tipo_produzione=z.get('tipo_produzione'),
                        consistenza_capi=z.get('consistenza_capi'),
                        uba=z.get('uba'),
                        tipo_allevamento=z.get('tipo_allevamento'),
                        data_inizio=z.get('data_inizio'),
                        proprietario_detentore=z.get('proprietario_detentore'),
                        data_aggiornamento_bdn=z.get('data_aggiornamento_bdn'),
                        dettaglio_capi=z.get('dettaglio_capi'),
                    )
                    db.session.add(allevamento)
                scheda = SchedaRilevazione.query.filter_by(azienda_id=azienda.id).first()
                if scheda:
                    scheda.stato = 'bozza'
                    scheda.dati_json = json.dumps(risultato, ensure_ascii=False)
                    scheda.data_aggiornamento = datetime.now(timezone.utc)
                else:
                    scheda = SchedaRilevazione(
                        azienda_id=azienda.id, stato='bozza',
                        dati_json=json.dumps(risultato, ensure_ascii=False),
                    )
                    db.session.add(scheda)
                db.session.commit()

                # ========================================================================
                # Importazione fatture elettroniche da ZIP (opzionale, verifica CUAA/CF/P.IVA)
                # ========================================================================
                fatture_zip_file = request.files.get('fatture_zip')
                fatture_zip_path = request.form.get('fatture_zip_path', '').strip()

                zip_filepath = None
                if fatture_zip_path and os.path.exists(fatture_zip_path):
                    # Percorso locale sul server: bypassa nginx
                    zip_filepath = fatture_zip_path
                elif fatture_zip_file and fatture_zip_file.filename != '':
                    # Upload HTTP (soggetto al limite nginx)
                    zip_filename = secure_filename(fatture_zip_file.filename)
                    zip_filepath = os.path.join(app.config['UPLOAD_FOLDER'], zip_filename)
                    fatture_zip_file.save(zip_filepath)

                if zip_filepath:
                    try:
                        cf_piva = azienda.titolare_cf or azienda.partita_iva or azienda.cuaa
                        # Estrae e filtra automaticamente per CF/P.IVA/CUAA dell'azienda del fascicolo
                        fatture_estratte = estrai_fatture_da_zip(zip_filepath, azienda_cf_piva=cf_piva)
                        risultato_fatture = salva_fatture_nel_db(fatture_estratte, azienda.id, db.session)
                        flash(f'Fatture importate: {risultato_fatture["inserite"]} nuove, {risultato_fatture["saltate"]} già esistenti.', 'success')
                        if risultato_fatture['errori']:
                            flash(f'Errori fatture: {len(risultato_fatture["errori"])}', 'warning')
                    except Exception as e:
                        flash(f'Errore durante l\'importazione fatture: {str(e)}', 'warning')

                # ========================================================================
                # Importazione Visura Catastale / Beni Immobiliari (opzionale)
                # ========================================================================
                visura_file = request.files.get('visura_pdf')
                visura_path = request.form.get('visura_path', '').strip()

                visura_filepath = None
                if visura_path and os.path.exists(visura_path):
                    visura_filepath = visura_path
                elif visura_file and visura_file.filename != '':
                    visura_filename = secure_filename(visura_file.filename)
                    visura_filepath = os.path.join(app.config['UPLOAD_FOLDER'], visura_filename)
                    visura_file.save(visura_filepath)

                if visura_filepath:
                    try:
                        cf_azienda = azienda.titolare_cf or azienda.partita_iva or azienda.cuaa

                        # Determina se il file è ZIP o PDF
                        if visura_filepath.lower().endswith('.zip'):
                            risultato_visura = estrai_visure_da_zip(visura_filepath)
                            if 'errore' in risultato_visura:
                                flash(f'Errore elaborazione ZIP: {risultato_visura["errore"]}', 'warning')
                            else:
                                soggetti = risultato_visura.get('soggetti', [])
                                beni_visura = risultato_visura.get('beni_immobiliari', [])
                                totale_visure = risultato_visura.get('totale_visure', 0)

                                for s in soggetti:
                                    sog = s.get('soggetto', {})
                                    flash(f'Visura {s.get("file", "")}: {sog.get("nome", "N/D")} (CF: {sog.get("cf", "N/D")})', 'info')

                                flash(f'Elaborate {totale_visure} visure con {risultato_visura.get("totale_beni", 0)} beni immobili totali.', 'info')

                                if risultato_visura.get('errori'):
                                    for err in risultato_visura['errori']:
                                        flash(err, 'warning')
                        else:
                            risultato_visura = elabora_visura(visura_filepath)
                            soggetto_visura = risultato_visura.get('soggetto', {})
                            beni_visura = risultato_visura.get('beni_immobiliari', [])

                            flash(f'Visura elaborata: {soggetto_visura.get("nome", "N/D")} (CF: {soggetto_visura.get("cf", "N/D")}), {risultato_visura["totale_beni"]} beni immobili trovati.', 'info')

                        cf_riferimento_visura = soggetto_visura.get('cf', '') if not visura_filepath.lower().endswith('.zip') else None
                        risultato_salvataggio_visura = salva_beni_nel_db(beni_visura, azienda.id, db.session, cf_azienda, cf_riferimento_visura)
                        flash(f'Beni immobili importati: {risultato_salvataggio_visura["inserite"]} nuovi, {risultato_salvataggio_visura["saltate"]} già esistenti.', 'success')
                        if risultato_salvataggio_visura['errori']:
                            flash(f'Errori beni immobili: {len(risultato_salvataggio_visura["errori"])}', 'warning')
                    except Exception as e:
                        flash(f'Errore durante l\'elaborazione visura: {str(e)}', 'warning')

                if not azienda.id:
                    flash('Errore: ID azienda non assegnato dopo il salvataggio.', 'danger')
                    return redirect(request.url)
                flash(f'Fascicolo elaborato con successo! {len(risultato.get("particelle", []))} particelle estratte.', 'success')
                return redirect(url_for('azienda_dettaglio', azienda_id=azienda.id))
            except Exception as e:
                db.session.rollback()
                flash(f'Errore durante l\'elaborazione: {str(e)}', 'danger')
                return redirect(request.url)
        return render_template('scheda1.html')

    @app.route('/azienda/<int:azienda_id>')
    def azienda_dettaglio(azienda_id):
        from models import Azienda, ParticellaCatastale, Allevamento, SchedaRilevazione, Fattura, RigaFattura, Prodotto, CategoriaProdotto, CapoAllevamento
        import json
        from sqlalchemy import func
        azienda = Azienda.query.get_or_404(azienda_id)
        particelle = ParticellaCatastale.query.filter_by(azienda_id=azienda_id).all()
        gruppi_particelle = {}
        for p in particelle:
            chiave = (p.foglio or 'N/D', p.particella or 'N/D')
            if chiave not in gruppi_particelle:
                gruppi_particelle[chiave] = []
            gruppi_particelle[chiave].append(p)
        particelle = []
        contatore = 1
        for (foglio, particella_val), righe in gruppi_particelle.items():
            prima = righe[0]
            sup_tot = sum((r.superficie_ha or 0) for r in righe)
            obj = {
                'id': contatore,
                'comune': prima.comune or 'N/D',
                'foglio': prima.foglio or 'N/D',
                'particella': prima.particella or 'N/D',
                'sub': prima.sub or '-',
                'superficie_ha': round(sup_tot, 4),
                'superficie_catastale': prima.superficie_catastale or 'N/D',
                'superficie_condotta': prima.superficie_condotta or 'N/D',
                'forma_conduzione': prima.forma_conduzione or 'N/D',
                'proprietario': prima.proprietario or 'N/D',
                'data_inizio': prima.data_inizio or '-',
                'data_fine': prima.data_fine or '-',
            }
            particelle.append(obj)
            contatore += 1
        allevamenti = Allevamento.query.filter_by(azienda_id=azienda_id).all()
        capi_allevamento = CapoAllevamento.query.filter_by(azienda_id=azienda_id).all()
        scheda = SchedaRilevazione.query.filter_by(azienda_id=azienda_id).first()
        riepilogo_colture = []
        if scheda and scheda.dati_json:
            try:
                dati = json.loads(scheda.dati_json)
                riepilogo_colture = dati.get('riepilogo_colture', [])
            except Exception:
                riepilogo_colture = []

        # ========================================================================
        # Riepilogo fatture per anno (entrate/uscite)
        # ========================================================================
        fatture = Fattura.query.filter_by(azienda_id=azienda_id).all()
        anni_disponibili = sorted(set((f.anno or 0) for f in fatture if f.anno))
        riepilogo_anni = []
        for anno in anni_disponibili:
            entrate = 0.0
            uscite = 0.0
            for f in fatture:
                if f.anno != anno:
                    continue
                tipo_f = _classifica_tipo_fattura(f)
                if tipo_f == 'emesse':
                    entrate += (f.importo or 0)
                elif tipo_f == 'ricevute':
                    uscite += (f.importo or 0)
            riepilogo_anni.append({
                'anno': anno,
                'entrate': round(entrate, 2),
                'uscite': round(uscite, 2),
                'n_fatture': sum(1 for f in fatture if f.anno == anno),
            })

        # ========================================================================
        # Riepilogo per anno e categoria prodotto
        # ========================================================================
        riepilogo_categorie = {}
        for anno in anni_disponibili:
            riepilogo_categorie[anno] = {}
            # Query righe fattura per anno con join su prodotto e categoria
            righe_anno = db.session.query(RigaFattura, Fattura, Prodotto, CategoriaProdotto).\
                join(Fattura, RigaFattura.fattura_id == Fattura.id).\
                outerjoin(Prodotto, RigaFattura.prodotto_id == Prodotto.id).\
                outerjoin(CategoriaProdotto, Prodotto.categoria_id == CategoriaProdotto.id).\
                filter(Fattura.azienda_id == azienda_id, Fattura.anno == anno).\
                all()
            for riga, fattura, prodotto, categoria in righe_anno:
                cat_nome = categoria.nome if categoria else 'Senza categoria'
                # Se categoria è Altro, aggiungi sottocategoria al nome
                if cat_nome == 'Altro' and prodotto and prodotto.sottocategoria_altro:
                    cat_display = f'Altro - {prodotto.sottocategoria_altro}'
                else:
                    cat_display = cat_nome
                importo_riga = riga.prezzo_totale or 0
                if cat_display not in riepilogo_categorie[anno]:
                    riepilogo_categorie[anno][cat_display] = {'entrate': 0.0, 'uscite': 0.0}
                tipo_f = _classifica_tipo_fattura(fattura)
                if tipo_f == 'emesse':
                    riepilogo_categorie[anno][cat_display]['entrate'] += importo_riga
                elif tipo_f == 'ricevute':
                    riepilogo_categorie[anno][cat_display]['uscite'] += importo_riga
        # Arrotonda i valori
        for anno in riepilogo_categorie:
            for cat in riepilogo_categorie[anno]:
                riepilogo_categorie[anno][cat]['entrate'] = round(riepilogo_categorie[anno][cat]['entrate'], 2)
                riepilogo_categorie[anno][cat]['uscite'] = round(riepilogo_categorie[anno][cat]['uscite'], 2)

        return render_template('azienda.html',
                               azienda=azienda,
                               particelle=particelle,
                               allevamenti=allevamenti,
                               capi_allevamento=capi_allevamento,
                               scheda=scheda,
                               riepilogo_colture=riepilogo_colture,
                               fatture=fatture,
                               riepilogo_anni=riepilogo_anni,
                               riepilogo_categorie=riepilogo_categorie)

    @app.route('/azienda/<int:azienda_id>/terreni-proprietario')
    def terreni_proprietario(azienda_id):
        from models import Azienda, ParticellaCatastale
        azienda = Azienda.query.get_or_404(azienda_id)
        particelle = ParticellaCatastale.query.filter_by(azienda_id=azienda_id).all()
        per_proprietario = {}
        ordine = []
        for p in particelle:
            prop = p.proprietario or 'N/D'
            if prop not in per_proprietario:
                per_proprietario[prop] = []
                ordine.append(prop)
            per_proprietario[prop].append(p)
        per_proprietario_aggregato = {}
        for prop in ordine:
            righe = per_proprietario[prop]
            sup_tot = sum((r.superficie_ha or 0) for r in righe)
            per_proprietario_aggregato[prop] = {
                'proprietario': prop,
                'n_particelle': len(righe),
                'sup_totale': round(sup_tot, 4),
                'forma_conduzione': righe[0].forma_conduzione or 'N/D',
                'data_inizio': next((r.data_inizio for r in righe if r.data_inizio), ''),
                'data_fine': next((r.data_fine for r in reversed(righe) if r.data_fine), ''),
                'canone': righe[0].canone or '',
                'particelle': righe,
            }
        return render_template('terreni_proprietario.html', azienda=azienda, per_proprietario=per_proprietario_aggregato, ordine=ordine)

    @app.route('/azienda/<int:azienda_id>/attrezzature')
    def attrezzature(azienda_id):
        from models import Azienda, Macchina
        azienda = Azienda.query.get_or_404(azienda_id)
        macchine = Macchina.query.filter_by(azienda_id=azienda_id).all()
        return render_template('azienda_attrezzature.html', azienda=azienda, macchine=macchine)

    @app.route('/azienda/<int:azienda_id>/macchina/<int:macchina_id>/modifica', methods=['GET', 'POST'])
    def modifica_macchina(azienda_id, macchina_id):
        from models import Azienda, Macchina
        azienda = Azienda.query.get_or_404(azienda_id)
        macchina = Macchina.query.get_or_404(macchina_id)
        if macchina.azienda_id != azienda.id:
            flash('Macchina non appartenente a questa azienda.', 'danger')
            return redirect(url_for('attrezzature', azienda_id=azienda.id))
        if request.method == 'POST':
            macchina.modello = request.form.get('modello')
            macchina.marca = request.form.get('marca')
            macchina.tipologia = request.form.get('tipologia')
            macchina.targa = request.form.get('targa')
            macchina.matricola = request.form.get('matricola')
            macchina.telaio = request.form.get('telaio')
            macchina.trazione = request.form.get('trazione')
            macchina.peso_tara = request.form.get('peso_tara')
            macchina.potenza_kw = float(request.form.get('potenza_kw')) if request.form.get('potenza_kw') else None
            macchina.potenza_cv = float(request.form.get('potenza_cv')) if request.form.get('potenza_cv') else None
            macchina.consumi_gasolio_l = float(request.form.get('consumi_gasolio_l')) if request.form.get('consumi_gasolio_l') else None
            macchina.tipo_carburante = request.form.get('tipo_carburante')
            macchina.anno = int(request.form.get('anno')) if request.form.get('anno') and request.form.get('anno').isdigit() else None
            macchina.data_carico = request.form.get('data_carico')
            macchina.tipo_uso = request.form.get('tipo_uso')
            macchina.tipo_possesso = request.form.get('tipo_possesso')
            macchina.in_uso_ditta_proprietaria = request.form.get('in_uso_ditta_proprietaria')
            macchina.scadenza_contratto = request.form.get('scadenza_contratto')
            macchina.valore = request.form.get('valore')
            db.session.commit()
            flash('Macchina aggiornata con successo.', 'success')
            return redirect(url_for('attrezzature', azienda_id=azienda.id))
        return render_template('modifica_macchina.html', azienda=azienda, macchina=macchina)

    @app.route('/azienda/<int:azienda_id>/modifica', methods=['GET', 'POST'])
    def modifica_azienda(azienda_id):
        from models import Azienda
        azienda = Azienda.query.get_or_404(azienda_id)
        if request.method == 'POST':
            azienda.denominazione = request.form.get('denominazione')
            azienda.forma_giuridica = request.form.get('forma_giuridica')
            azienda.titolare_cf = request.form.get('titolare_cf')
            azienda.titolare_nome = request.form.get('titolare_nome')
            azienda.partita_iva = request.form.get('partita_iva')
            azienda.ateco = request.form.get('ateco')
            azienda.numero_rea = request.form.get('numero_rea')
            azienda.indirizzo = request.form.get('indirizzo')
            azienda.comune = request.form.get('comune')
            azienda.provincia = request.form.get('provincia')
            azienda.cap = request.form.get('cap')
            azienda.pec = request.form.get('pec')
            azienda.email = request.form.get('email')
            azienda.telefono = request.form.get('telefono')
            azienda.data_nascita = request.form.get('data_nascita')
            azienda.comune_nascita = request.form.get('comune_nascita')
            azienda.provincia_nascita = request.form.get('provincia_nascita')
            azienda.data_iscrizione_ri = request.form.get('data_iscrizione_ri')
            azienda.data_iscrizione_inps = request.form.get('data_iscrizione_inps')
            azienda.matricola_inps = request.form.get('matricola_inps')
            azienda.ote = request.form.get('ote')
            azienda.data_aggiornamento = datetime.now(timezone.utc)
            db.session.commit()
            flash('Dati azienda aggiornati con successo.', 'success')
            return redirect(url_for('azienda_dettaglio', azienda_id=azienda.id))
        return render_template('modifica_azienda.html', azienda=azienda)

    @app.route('/azienda/<int:azienda_id>/elimina', methods=['POST'])
    def elimina_azienda(azienda_id):
        from models import Azienda, ParticellaCatastale, UsoSuolo, Allevamento, SchedaRilevazione
        from models import Finanziamento, Macchina, Fattura, Manodopera, CapoAllevamento
        azienda = Azienda.query.get_or_404(azienda_id)
        try:
            ParticellaCatastale.query.filter_by(azienda_id=azienda.id).delete()
            UsoSuolo.query.filter_by(azienda_id=azienda.id).delete()
            Allevamento.query.filter_by(azienda_id=azienda.id).delete()
            CapoAllevamento.query.filter_by(azienda_id=azienda.id).delete()
            SchedaRilevazione.query.filter_by(azienda_id=azienda.id).delete()
            Finanziamento.query.filter_by(azienda_id=azienda.id).delete()
            Macchina.query.filter_by(azienda_id=azienda.id).delete()
            Fattura.query.filter_by(azienda_id=azienda.id).delete()
            Manodopera.query.filter_by(azienda_id=azienda.id).delete()
            db.session.delete(azienda)
            db.session.commit()
            flash(f'Azienda "{azienda.denominazione or azienda.cuaa}" eliminata con successo.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Errore durante l\'eliminazione: {str(e)}', 'danger')
        return redirect(url_for('index'))

    @app.route('/azienda/<int:azienda_id>/aggiorna-canone', methods=['POST'])
    def aggiorna_canone(azienda_id):
        from models import ParticellaCatastale
        import json
        data = request.get_json()
        protocollo = data.get('protocollo')
        canone = data.get('canone', '')
        if not protocollo:
            return jsonify({'success': False, 'errore': 'Protocollo mancante'}), 400
        try:
            ParticellaCatastale.query.filter_by(
                azienda_id=azienda_id,
                protocollo_agea=protocollo
            ).update({'canone': canone})
            db.session.commit()
            return jsonify({'success': True})
        except Exception as e:
            db.session.rollback()
            return jsonify({'success': False, 'errore': str(e)}), 500

    @app.route('/scheda2', methods=['GET', 'POST'])
    def scheda2():
        if request.method == 'POST':
            flash('Scheda 2 in fase di completamento', 'info')
            return redirect(url_for('scheda2'))
        return render_template('scheda2.html')

    @app.route('/report/<int:azienda_id>')
    def report(azienda_id):
        from models import Azienda, ParticellaCatastale, Allevamento, Finanziamento, Macchina, Fattura, Manodopera, SchedaRilevazione, RigaFattura, Prodotto, CategoriaProdotto
        from datetime import datetime, timezone
        azienda = Azienda.query.get_or_404(azienda_id)
        particelle = ParticellaCatastale.query.filter_by(azienda_id=azienda_id).all()
        allevamenti = Allevamento.query.filter_by(azienda_id=azienda_id).all()
        finanziamenti = Finanziamento.query.filter_by(azienda_id=azienda_id).all()
        macchine = Macchina.query.filter_by(azienda_id=azienda_id).all()
        fatture = Fattura.query.filter_by(azienda_id=azienda_id).all()
        manodopera = Manodopera.query.filter_by(azienda_id=azienda_id).all()
        scheda = SchedaRilevazione.query.filter_by(azienda_id=azienda_id).first()

        # --- Riepilogo per anno (entrate/uscite) ---
        anni_disponibili = sorted(set((f.anno or 0) for f in fatture if f.anno))
        riepilogo_anni = []
        for anno in anni_disponibili:
            entrate = 0.0
            uscite = 0.0
            for f in fatture:
                if f.anno != anno:
                    continue
                tipo_f = _classifica_tipo_fattura(f)
                if tipo_f == 'emesse':
                    entrate += (f.importo or 0)
                elif tipo_f == 'ricevute':
                    uscite += (f.importo or 0)
            riepilogo_anni.append({
                'anno': anno,
                'entrate': round(entrate, 2),
                'uscite': round(uscite, 2),
                'n_fatture': sum(1 for f in fatture if f.anno == anno),
            })

        # ========================================================================
        # Riepilogo per anno e categoria prodotto
        # ========================================================================
        riepilogo_categorie = {}
        for anno in anni_disponibili:
            riepilogo_categorie[anno] = {}
            righe_anno = db.session.query(RigaFattura, Fattura, Prodotto, CategoriaProdotto).\
                join(Fattura, RigaFattura.fattura_id == Fattura.id).\
                outerjoin(Prodotto, RigaFattura.prodotto_id == Prodotto.id).\
                outerjoin(CategoriaProdotto, Prodotto.categoria_id == CategoriaProdotto.id).\
                filter(Fattura.azienda_id == azienda_id, Fattura.anno == anno).\
                all()
            for riga, fattura, prodotto, categoria in righe_anno:
                cat_nome = categoria.nome if categoria else 'Senza categoria'
                # Se categoria è Altro, aggiungi sottocategoria al nome
                if cat_nome == 'Altro' and prodotto and prodotto.sottocategoria_altro:
                    cat_display = f'Altro - {prodotto.sottocategoria_altro}'
                else:
                    cat_display = cat_nome
                importo_riga = riga.prezzo_totale or 0
                if cat_display not in riepilogo_categorie[anno]:
                    riepilogo_categorie[anno][cat_display] = {'entrate': 0.0, 'uscite': 0.0}
                tipo_f = _classifica_tipo_fattura(fattura)
                if tipo_f == 'emesse':
                    riepilogo_categorie[anno][cat_display]['entrate'] += importo_riga
                elif tipo_f == 'ricevute':
                    riepilogo_categorie[anno][cat_display]['uscite'] += importo_riga
        for anno in riepilogo_categorie:
            for cat in riepilogo_categorie[anno]:
                riepilogo_categorie[anno][cat]['entrate'] = round(riepilogo_categorie[anno][cat]['entrate'], 2)
                riepilogo_categorie[anno][cat]['uscite'] = round(riepilogo_categorie[anno][cat]['uscite'], 2)

        return render_template('report.html',
                               azienda=azienda,
                               particelle=particelle,
                               allevamenti=allevamenti,
                               finanziamenti=finanziamenti,
                               macchine=macchine,
                               fatture=fatture,
                               manodopera=manodopera,
                               scheda=scheda,
                               riepilogo_anni=riepilogo_anni,
                               riepilogo_categorie=riepilogo_categorie,
                               now=datetime.now(timezone.utc))

    @app.route('/api/estrazione-fascicolo', methods=['POST'])
    def api_estrazione():
        file = request.files.get('file')
        if not file:
            return jsonify({'errore': 'Nessun file inviato'}), 400
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        try:
            risultato = elabora_pdf_fascicolo(filepath)
            return jsonify(risultato)
        except Exception as e:
            return jsonify({'errore': str(e)}), 500

    # ========================================================================
    # ROUTE GESTIONE FATTURE ELETTRONICHE
    # ========================================================================

    @app.route('/azienda/<int:azienda_id>/fatture')
    def fatture_azienda(azienda_id):
        from models import Azienda, Fattura
        azienda = Azienda.query.get_or_404(azienda_id)
        fatture = Fattura.query.filter_by(azienda_id=azienda_id).order_by(Fattura.data.desc(), Fattura.id.desc()).all()
        return render_template('fatture.html', azienda=azienda, fatture=fatture)

    @app.route('/azienda/<int:azienda_id>/fatture/<int:fattura_id>')
    def dettaglio_fattura(azienda_id, fattura_id):
        from models import Azienda, Fattura, RigaFattura
        azienda = Azienda.query.get_or_404(azienda_id)
        fattura = Fattura.query.get_or_404(fattura_id)
        if fattura.azienda_id != azienda.id:
            flash('Fattura non appartenente a questa azienda.', 'danger')
            return redirect(url_for('fatture_azienda', azienda_id=azienda.id))
        righe = RigaFattura.query.filter_by(fattura_id=fattura_id).all()
        return render_template('dettaglio_fattura.html', azienda=azienda, fattura=fattura, righe=righe)

    @app.route('/azienda/<int:azienda_id>/import-fatture', methods=['GET', 'POST'])
    def import_fatture(azienda_id):
        from models import Azienda
        azienda = Azienda.query.get_or_404(azienda_id)
        if request.method == 'POST':
            file = request.files.get('file_zip')
            file_path = request.form.get('file_path', '').strip()
            openrouter_api_key = request.form.get('openrouter_api_key', '').strip()

            # Determina il percorso del file ZIP da elaborare
            filepath = None
            if file_path and os.path.exists(file_path):
                # Percorso locale sul server: bypassa nginx (nessun upload HTTP)
                filepath = file_path
            elif file and file.filename != '':
                # Upload HTTP (soggetto al limite nginx client_max_body_size)
                filename = secure_filename(file.filename)
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
            else:
                flash('Nessun file selezionato né percorso valido specificato', 'danger')
                return redirect(request.url)

            # Salva la chiave OpenRouter sull'azienda se fornita
            if openrouter_api_key:
                azienda.openrouter_api_key = openrouter_api_key
                db.session.commit()

            try:
                cf_piva = azienda.titolare_cf or azienda.partita_iva or azienda.cuaa
                fatture_estratte = estrai_fatture_da_zip(filepath, azienda_cf_piva=cf_piva)
                risultato = salva_fatture_nel_db(fatture_estratte, azienda_id, db.session)
                msg = f'Importazione completata: {risultato["inserite"]} fatture nuove, {risultato["saltate"]} già esistenti.'
                if risultato['errori']:
                    msg += f' Errori: {len(risultato["errori"])}'
                flash(msg, 'success')
                return redirect(url_for('fatture_azienda', azienda_id=azienda.id))
            except Exception as e:
                db.session.rollback()
                flash(f'Errore durante l\'importazione: {str(e)}', 'danger')
                return redirect(request.url)
        return render_template('import_fatture.html', azienda=azienda)

    # ========================================================================
    # ROUTE GESTIONE VISURA CATASTALE / BENI IMMOBILIARI
    # ========================================================================

    @app.route('/azienda/<int:azienda_id>/beni-immobiliari')
    def beni_immobiliari(azienda_id):
        from models import Azienda, BeneImmobiliare
        azienda = Azienda.query.get_or_404(azienda_id)
        beni = BeneImmobiliare.query.filter_by(azienda_id=azienda_id).order_by(BeneImmobiliare.comune, BeneImmobiliare.foglio, BeneImmobiliare.particella).all()
        return render_template('beni_immobiliari.html', azienda=azienda, beni=beni)

    @app.route('/azienda/<int:azienda_id>/import-visura', methods=['GET', 'POST'])
    def import_visura(azienda_id):
        from models import Azienda, BeneImmobiliare
        azienda = Azienda.query.get_or_404(azienda_id)
        if request.method == 'POST':
            file = request.files.get('file_visura')
            file_path = request.form.get('file_path', '').strip()

            filepath = None
            if file_path and os.path.exists(file_path):
                filepath = file_path
            elif file and file.filename != '':
                filename = secure_filename(file.filename)
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
            else:
                flash('Nessun file selezionato né percorso valido specificato', 'danger')
                return redirect(request.url)

            cf_azienda = azienda.titolare_cf or azienda.partita_iva or azienda.cuaa

            try:
                # Determina se il file è ZIP o PDF
                if filepath.lower().endswith('.zip'):
                    # Archivio ZIP con più visure PDF
                    risultato = estrai_visure_da_zip(filepath)
                    if 'errore' in risultato:
                        flash(f'Errore elaborazione ZIP: {risultato["errore"]}', 'danger')
                        return redirect(request.url)

                    soggetti = risultato.get('soggetti', [])
                    beni = risultato.get('beni_immobiliari', [])
                    totale_visure = risultato.get('totale_visure', 0)

                    # Flash riepilogo soggetti trovati
                    for s in soggetti:
                        sog = s.get('soggetto', {})
                        flash(f'Visura {s.get("file", "")}: {sog.get("nome", "N/D")} (CF: {sog.get("cf", "N/D")})', 'info')

                    flash(f'Elaborate {totale_visure} visure con {risultato.get("totale_beni", 0)} beni immobili totali.', 'info')

                    if risultato.get('errori'):
                        for err in risultato['errori']:
                            flash(err, 'warning')
                else:
                    # Singolo PDF
                    risultato = elabora_visura(filepath)
                    soggetto = risultato.get('soggetto', {})
                    beni = risultato.get('beni_immobiliari', [])

                    flash(f'Visura elaborata: soggetto {soggetto.get("nome", "N/D")} (CF: {soggetto.get("cf", "N/D")}), {risultato["totale_beni"]} beni immobili trovati.', 'info')

                # Determina cf_riferimento per il filtro dei beni
                cf_riferimento = None
                if filepath.lower().endswith('.zip') and soggetti:
                    cf_riferimento = soggetti[0].get('soggetto', {}).get('cf', '')
                elif not filepath.lower().endswith('.zip'):
                    cf_riferimento = soggetto.get('cf', '')

                risultato_salvataggio = salva_beni_nel_db(beni, azienda_id, db.session, cf_azienda, cf_riferimento)
                msg = f'Beni immobili importati: {risultato_salvataggio["inserite"]} nuovi, {risultato_salvataggio["saltate"]} già esistenti o non intestati all\'azienda.'
                if risultato_salvataggio['errori']:
                    msg += f' Errori: {len(risultato_salvataggio["errori"])}'
                flash(msg, 'success')
                return redirect(url_for('beni_immobiliari', azienda_id=azienda.id))
            except Exception as e:
                db.session.rollback()
                flash(f'Errore durante l\'elaborazione visura: {str(e)}', 'danger')
                return redirect(request.url)
        return render_template('import_visura.html', azienda=azienda)

    # ========================================================================
    # ROUTE GESTIONE REGISTRO BDN ZOOTECNICA (OVINI / SUINI)
    # ========================================================================

    @app.route('/azienda/<int:azienda_id>/import-bdn-registro', methods=['GET', 'POST'])
    def import_bdn_registro(azienda_id):
        from models import Azienda
        azienda = Azienda.query.get_or_404(azienda_id)
        if request.method == 'POST':
            file = request.files.get('file_registro')
            file_path = request.form.get('file_path', '').strip()
            tipo_registro = request.form.get('tipo_registro', 'ovini').strip()

            filepath = None
            if file_path and os.path.exists(file_path):
                filepath = file_path
            elif file and file.filename != '':
                filename = secure_filename(file.filename)
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
            else:
                flash('Nessun file selezionato né percorso valido specificato', 'danger')
                return redirect(request.url)

            # Verifica CUAA/CF prima dell'elaborazione
            cf_azienda = azienda.titolare_cf or azienda.partita_iva or azienda.cuaa

            try:
                if tipo_registro == 'suini':
                    risultato = elabora_registro_suini(filepath)
                else:
                    risultato = elabora_registro_ovini(filepath)

                if 'errore' in risultato:
                    flash(f'Errore elaborazione registro: {risultato["errore"]}', 'danger')
                    return redirect(request.url)

                anagrafica = risultato.get('anagrafica', {})
                cuaa_doc = anagrafica.get('codice_azienda') or anagrafica.get('cf')

                # Verifica corrispondenza CUAA/CF
                match, msg_cuaa = verifica_cuaa_match(cf_azienda, cuaa_doc)
                if not match:
                    flash(f'Attenzione: {msg_cuaa}. I dati verranno comunque salvati.', 'warning')
                else:
                    flash(f'OK: {msg_cuaa}', 'info')

                # Flash riepilogo anagrafica
                if anagrafica.get('detentore'):
                    flash(f'Detentore: {anagrafica["detentore"]}', 'info')
                if anagrafica.get('proprietario'):
                    flash(f'Proprietario: {anagrafica["proprietario"]}', 'info')
                if anagrafica.get('specie'):
                    flash(f'Specie rilevate: {", ".join(anagrafica["specie"])}', 'info')

                # Riepilogo animali per anno
                riepilogo = risultato.get('riepilogo_anni', [])
                if riepilogo:
                    for r in riepilogo:
                        flash(
                            f"Anno {r['anno']}: Ovini={r['numero_ovini']}, "
                            f"Caprini={r['numero_caprini']}, Totale={r['totale_animali']}",
                            'info'
                        )

                # Salva animali singoli nel database
                animali = risultato.get('animali_singoli', [])
                risultato_salvataggio = salva_capi_nel_db(
                    animali, azienda.id, db.session, registro_tipo=tipo_registro
                )
                flash(
                    f'Capi importati: {risultato_salvataggio["inserite"]} nuovi, '
                    f'{risultato_salvataggio["saltate"]} già esistenti.',
                    'success'
                )
                if risultato_salvataggio['errori']:
                    for err in risultato_salvataggio['errori']:
                        flash(err, 'warning')

                return redirect(url_for('azienda_dettaglio', azienda_id=azienda.id))

            except Exception as e:
                db.session.rollback()
                flash(f'Errore durante l\'elaborazione registro BDN: {str(e)}', 'danger')
                return redirect(request.url)

        return render_template('import_bdn_registro.html', azienda=azienda)

    @app.route('/azienda/<int:azienda_id>/prodotti')
    def prodotti_azienda(azienda_id):
        from models import Azienda, Prodotto, CategoriaProdotto
        azienda = Azienda.query.get_or_404(azienda_id)
        prodotti = Prodotto.query.order_by(Prodotto.descrizione).all()
        categorie = CategoriaProdotto.query.all()
        return render_template('prodotti.html', azienda=azienda, prodotti=prodotti, categorie=categorie)

    @app.route('/azienda/<int:azienda_id>/prodotti/<int:prodotto_id>/modifica', methods=['GET', 'POST'])
    def modifica_prodotto(azienda_id, prodotto_id):
        from models import Azienda, Prodotto, CategoriaProdotto
        azienda = Azienda.query.get_or_404(azienda_id)
        prodotto = Prodotto.query.get_or_404(prodotto_id)
        categorie = CategoriaProdotto.query.all()
        if request.method == 'POST':
            prodotto.codice = request.form.get('codice')
            prodotto.descrizione = request.form.get('descrizione')
            prodotto.categoria_id = request.form.get('categoria_id') or None
            prodotto.categoria_llm = request.form.get('categoria_llm') or None
            prodotto.sottocategoria_altro = request.form.get('sottocategoria_altro') or None
            prodotto.nota = request.form.get('nota')
            db.session.commit()
            flash('Prodotto aggiornato con successo.', 'success')
            return redirect(url_for('prodotti_azienda', azienda_id=azienda.id))
        return render_template('modifica_prodotto.html', azienda=azienda, prodotto=prodotto, categorie=categorie)

    @app.route('/api/classifica-prodotto', methods=['POST'])
    def api_classifica_prodotto():
        from models import Prodotto, Azienda
        data = request.get_json()
        descrizione = data.get('descrizione', '')
        if not descrizione:
            return jsonify({'errore': 'Descrizione mancante'}), 400
        esistente = Prodotto.query.filter_by(descrizione=descrizione).first()
        if esistente:
            return jsonify({
                'trovato': True,
                'prodotto': esistente.to_dict(),
            })
        importo = data.get('importo')
        azienda_id = data.get('azienda_id')
        # Usa classificatore OpenRouter se l'azienda ha una chiave configurata
        classifier = llm_classifier
        if azienda_id:
            azienda = Azienda.query.get(azienda_id)
            if azienda and azienda.openrouter_api_key:
                classifier = LLMClassifier(
                    api_key=azienda.openrouter_api_key,
                    model=DEFAULT_OPENROUTER_MODEL,
                    use_openrouter=True
                )
        classificazione = classifier.classifica_prodotto(descrizione, importo)
        return jsonify({
            'trovato': False,
            'classificazione': classificazione,
        })

    @app.route('/api/prodotti-esistenti')
    def api_prodotti_esistenti():
        from models import Prodotto
        prodotti = Prodotto.query.all()
        return jsonify([p.to_dict() for p in prodotti])

    # Inizializza categorie predefinite se non esistono
    with app.app_context():
        from models import CategoriaProdotto
        esistenti = CategoriaProdotto.query.count()
        if esistenti == 0:
            for cat in CATEGORIE_AGRICOLE:
                c = CategoriaProdotto(nome=cat)
                db.session.add(c)
            db.session.commit()

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(debug=True, host='0.0.0.0', port=5000, threaded=True)
