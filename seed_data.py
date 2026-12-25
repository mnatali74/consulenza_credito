"""
Script di popolamento dati di esempio (fittizi) per il database Credit Advisory Marche.

Inserisce dati fittizi nelle tabelle attualmente vuote o poco popolate per l'azienda
esistente, in modo da poter verificare la visualizzazione front end delle varie sezioni:

- Finanziamento      (esposizioni bancarie, usato in /report)
- Manodopera         (costi lavoro, usato in /report)
- CapoAllevamento    (capi singoli BDN, usato in /azienda/<id>)
- Prodotto           (catalogo prodotti, usato in /azienda/<id>/prodotti e riepilogo categorie)

Tutti i dati (nomi, codici, banche, indirizzi) sono puramente fittizi e non riferibili
a persone o entità reali.

Esegue in sicurezza: se i dati già esistono non li duplica.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from models import db, Azienda, Finanziamento, Manodopera, CapoAllevamento, Prodotto, CategoriaProdotto

app = create_app()

with app.app_context():
    azienda = Azienda.query.first()
    if not azienda:
        print("ERRORE: Nessuna azienda trovata nel database. Inserisci prima un'azienda.")
        sys.exit(1)

    print(f"Azienda di riferimento: {azienda.denominazione} (id={azienda.id}, CUAA={azienda.cuaa})\n")

    # ------------------------------------------------------------------
    # 1. FINANZIAMENTI
    # ------------------------------------------------------------------
    finanziamenti_esempio = [
        {
            "banca": "Banca Agricola Territoriale",
            "tipo": "Mutuo fondiario",
            "importo": 120000.00,
            "rata_mensile": 850.00,
            "residuo": 78000.00,
            "scadenza": "31/12/2030",
            "segnalazione_crif": "No",
            "note": "Mutuo per acquisto terreni agricoli e ristrutturazione fabbricati.",
        },
        {
            "banca": "Credito Cooperativo Appennino",
            "tipo": "Chirografario",
            "importo": 35000.00,
            "rata_mensile": 420.00,
            "residuo": 21000.00,
            "scadenza": "30/06/2027",
            "segnalazione_crif": "No",
            "note": "Finanziamento acquisto macchine agricole usate.",
        },
        {
            "banca": "Istituto di Credito Agrario Regionale",
            "tipo": "Apertura di credito",
            "importo": 25000.00,
            "rata_mensile": None,
            "residuo": 12000.00,
            "scadenza": "31/12/2025",
            "segnalazione_crif": "No",
            "note": "Fido di cassa per copertura stagionale.",
        },
        {
            "banca": "Banca Territoriale del Credito",
            "tipo": "Leasing",
            "importo": 45000.00,
            "rata_mensile": 520.00,
            "residuo": 32000.00,
            "scadenza": "31/03/2029",
            "segnalazione_crif": "No",
            "note": "Leasing trattore agricolo.",
        },
    ]

    inseriti_fin = 0
    for f in finanziamenti_esempio:
        esiste = Finanziamento.query.filter_by(
            azienda_id=azienda.id, banca=f["banca"], tipo=f["tipo"]
        ).first()
        if not esiste:
            fin = Finanziamento(
                azienda_id=azienda.id,
                banca=f["banca"],
                tipo=f["tipo"],
                importo=f["importo"],
                rata_mensile=f["rata_mensile"],
                residuo=f["residuo"],
                scadenza=f["scadenza"],
                segnalazione_crif=f["segnalazione_crif"],
                note=f["note"],
            )
            db.session.add(fin)
            inseriti_fin += 1
    db.session.commit()
    print(f"Finanziamenti inseriti: {inseriti_fin} (totale in tabella: {Finanziamento.query.filter_by(azienda_id=azienda.id).count()})")

    # ------------------------------------------------------------------
    # 2. MANODOPERA
    # ------------------------------------------------------------------
    manodopera_esempio = [
        {"giornate": 120, "qualifica": "Operaio generico", "costo_giornaliero": 85.00, "periodo": "2024"},
        {"giornate": 60, "qualifica": "Operaio specializzato", "costo_giornaliero": 110.00, "periodo": "2024"},
        {"giornate": 30, "qualifica": "Contadino stagionale", "costo_giornaliero": 70.00, "periodo": "2024"},
        {"giornate": 15, "qualifica": "Meccanico", "costo_giornaliero": 120.00, "periodo": "2024"},
    ]

    inseriti_man = 0
    for m in manodopera_esempio:
        md = Manodopera(
            azienda_id=azienda.id,
            giornate=m["giornate"],
            qualifica=m["qualifica"],
            costo_giornaliero=m["costo_giornaliero"],
            periodo=m["periodo"],
        )
        db.session.add(md)
        inseriti_man += 1
    db.session.commit()
    print(f"Manodopera inserita: {inseriti_man} (totale in tabella: {Manodopera.query.filter_by(azienda_id=azienda.id).count()})")

    # ------------------------------------------------------------------
    # 3. CAPO ALLEVAMENTO (singoli animali BDN)
    # ------------------------------------------------------------------
    capi_esempio = [
        {"specie": "Ovini", "codice_identificazione": "IT00000000001", "codice_elettronico": "900000000000001",
         "data_nascita": "01/03/2023", "sesso": "F", "razza": "Razza Fittizia A", "data_ingresso": "01/03/2023",
         "fascia_eta": "Adulto", "registro_tipo": "ovini", "numero_progressivo": "0001"},
        {"specie": "Ovini", "codice_identificazione": "IT00000000002", "codice_elettronico": "900000000000002",
         "data_nascita": "15/04/2024", "sesso": "F", "razza": "Razza Fittizia A", "data_ingresso": "15/04/2024",
         "fascia_eta": "Agnellone", "registro_tipo": "ovini", "numero_progressivo": "0002"},
        {"specie": "Ovini", "codice_identificazione": "IT00000000003", "codice_elettronico": "900000000000003",
         "data_nascita": "10/02/2022", "sesso": "M", "razza": "Razza Fittizia A", "data_ingresso": "10/02/2022",
         "fascia_eta": "Ariete", "registro_tipo": "ovini", "numero_progressivo": "0003"},
        {"specie": "Suini", "codice_identificazione": "IT00000000004", "codice_elettronico": None,
         "data_nascita": "05/01/2024", "sesso": "F", "razza": "Razza Fittizia B", "data_ingresso": "05/01/2024",
         "fascia_eta": "Suino da ingrasso", "registro_tipo": "suini", "numero_progressivo": "S0001"},
        {"specie": "Suini", "codice_identificazione": "IT00000000005", "codice_elettronico": None,
         "data_nascita": "20/02/2024", "sesso": "F", "razza": "Razza Fittizia B", "data_ingresso": "20/02/2024",
         "fascia_eta": "Suino da ingrasso", "registro_tipo": "suini", "numero_progressivo": "S0002"},
        {"specie": "Bovini", "codice_identificazione": "IT00000000006", "codice_elettronico": None,
         "data_nascita": "10/05/2021", "sesso": "F", "razza": "Razza Fittizia C", "data_ingresso": "10/05/2021",
         "fascia_eta": "Adulto", "registro_tipo": "bdn", "numero_progressivo": "B0001"},
    ]

    inseriti_capi = 0
    for c in capi_esempio:
        esiste = CapoAllevamento.query.filter_by(
            azienda_id=azienda.id,
            codice_identificazione=c["codice_identificazione"],
        ).first()
        if not esiste:
            capo = CapoAllevamento(
                azienda_id=azienda.id,
                specie=c["specie"],
                codice_identificazione=c["codice_identificazione"],
                codice_elettronico=c["codice_elettronico"],
                data_nascita=c["data_nascita"],
                sesso=c["sesso"],
                razza=c["razza"],
                data_ingresso=c["data_ingresso"],
                fascia_eta=c["fascia_eta"],
                registro_tipo=c["registro_tipo"],
                numero_progressivo=c["numero_progressivo"],
            )
            db.session.add(capo)
            inseriti_capi += 1
    db.session.commit()
    print(f"Capi allevamento inseriti: {inseriti_capi} (totale in tabella: {CapoAllevamento.query.filter_by(azienda_id=azienda.id).count()})")

    # ------------------------------------------------------------------
    # 4. PRODOTTI (catalogo con categorie)
    # ------------------------------------------------------------------
    categorie = {c.nome: c.id for c in CategoriaProdotto.query.all()}
    prodotti_esempio = [
        {"codice": "SEM-001", "descrizione": "Sementi di grano tenero tipo 00", "categoria": "Sementi e piantine"},
        {"codice": "CON-010", "descrizione": "Concime NPK 15-15-15 sacco 25 kg", "categoria": "Concimi e fertilizzanti"},
        {"codice": "FIT-005", "descrizione": "Fitosanitario per oidio su vite", "categoria": "Fitosanitari e agrofarmaci"},
        {"codice": "CAR-020", "descrizione": "Gasolio agricolo 1000 litri", "categoria": "Carburanti e lubrificanti"},
        {"codice": "MAN-030", "descrizione": "Trattore usato 110 CV", "categoria": "Macchine e attrezzature agricole"},
        {"codice": "MAN-045", "descrizione": "Filtro olio motore trattore", "categoria": "Ricambi e manutenzione macchine"},
        {"codice": "ZOO-002", "descrizione": "Mangime integratore ovini", "categoria": "Mangimi e integratori"},
        {"codice": "SER-015", "descrizione": "Consulenza agronomica annuale", "categoria": "Consulenza e tecnici"},
        {"codice": "ASS-001", "descrizione": "Polizza assicurativa grandine", "categoria": "Assicurazioni"},
        {"codice": "UTR-010", "descrizione": "Energia elettrica azienda agricola", "categoria": "Utenze"},
    ]

    inseriti_prod = 0
    for p in prodotti_esempio:
        cat_id = categorie.get(p["categoria"])
        esiste = Prodotto.query.filter_by(codice=p["codice"]).first()
        if not esiste:
            prod = Prodotto(
                codice=p["codice"],
                descrizione=p["descrizione"],
                categoria_id=cat_id,
                categoria_llm=None,
                sottocategoria_altro=None,
                nota="Inserito da script di seeding per test front end.",
            )
            db.session.add(prod)
            inseriti_prod += 1
    db.session.commit()
    print(f"Prodotti inseriti: {inseriti_prod} (totale in tabella: {Prodotto.query.count()})")

    print("\n--- Riepilogo finale tabelle per azienda id=%d ---" % azienda.id)
    print(f"  Finanziamento:    {Finanziamento.query.filter_by(azienda_id=azienda.id).count()}")
    print(f"  Manodopera:       {Manodopera.query.filter_by(azienda_id=azienda.id).count()}")
    print(f"  CapoAllevamento:  {CapoAllevamento.query.filter_by(azienda_id=azienda.id).count()}")
    print(f"  Prodotto:         {Prodotto.query.count()}")
    print("\nDati inseriti con successo. Puoi ora avviare l'app e visitare:")
    print(f"  http://localhost:5000/azienda/{azienda.id}")
    print(f"  http://localhost:5000/azienda/{azienda.id}/fatture")
    print(f"  http://localhost:5000/azienda/{azienda.id}/beni-immobiliari")
    print(f"  http://localhost:5000/azienda/{azienda.id}/attrezzature")
    print(f"  http://localhost:5000/azienda/{azienda.id}/prodotti")
    print(f"  http://localhost:5000/report/{azienda.id}")
