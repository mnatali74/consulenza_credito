"""
================================================================================
Report Service - Generazione PDF del report di consulenza credito
================================================================================

Questo modulo genera un report PDF professionale per la consulenza del credito
agricolo, seguendo lo standard BPOL / ISMEA.

Il report include le seguenti sezioni:
1. Dati Anagrafici Azienda
2. Consistenza Colturale e Territoriale
3. Consistenza Allevamento (BDN)
4. Terreni Gestiti per Proprietario (Scadenze Affitto)
5. Centrale Rischi e Esposizioni Bancarie
6. Valutazione e Raccomandazioni (BPOL/ISMEA)

Utilizza la libreria ReportLab per la generazione del PDF.

Autore: Credit Advisory Marche
================================================================================
"""
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable


class ReportService:
    """
    Servizio per la generazione del report di consulenza credito in formato PDF.

    Il report è strutturato in sezioni numerate e include tabelle stilizzate
    con intestazioni colorate, righe alternate e griglia.

    Parametri:
        output_path (str): Percorso del file PDF di output da generare.
    """

    def __init__(self, output_path):
        self.output_path = output_path
        self.styles = getSampleStyleSheet()
        self._setup_styles()

    # -----------------------------------------------------------------------
    def _setup_styles(self):
        """
        Configura gli stili paragrafo personalizzati per il report.

        Definisce tre stili:
        - TitoloReport: titolo principale (20pt, blu)
        - Sottotitolo: sottotitolo (12pt, grigio)
        - Sezione: intestazione di sezione (14pt, blu)
        """
        self.styles.add(ParagraphStyle(
            name='TitoloReport',
            parent=self.styles['Title'],
            fontSize=20,
            textColor=colors.HexColor('#0d6efd'),
            spaceAfter=10,
        ))
        self.styles.add(ParagraphStyle(
            name='Sottotitolo',
            parent=self.styles['Normal'],
            fontSize=12,
            textColor=colors.HexColor('#6c757d'),
            spaceAfter=20,
        ))
        self.styles.add(ParagraphStyle(
            name='Sezione',
            parent=self.styles['Heading2'],
            fontSize=14,
            textColor=colors.HexColor('#0d6efd'),
            spaceBefore=15,
            spaceAfter=8,
        ))

    # -----------------------------------------------------------------------
    def genera_report(self, azienda, particelle, allevamenti, finanziamenti, scheda=None):
        """
        Genera il report PDF completo di consulenza credito.

        Parametri:
            azienda: Oggetto Azienda con i dati anagrafici.
            particelle: Lista di oggetti ParticellaCatastale.
            allevamenti: Lista di oggetti Allevamento.
            finanziamenti: Lista di oggetti Finanziamento.
            scheda: Oggetto SchedaRilevazione opzionale (dati JSON).

        Restituisce:
            str: Percorso del file PDF generato.
        """
        doc = SimpleDocTemplate(
            self.output_path,
            pagesize=A4,
            leftMargin=20*mm,
            rightMargin=20*mm,
            topMargin=20*mm,
            bottomMargin=20*mm,
            title=f'Report Credito - {azienda.denominazione or azienda.cuaa}',
            author='Credit Advisory Marche',
        )

        story = []

        # ---------------------------------------------------------------
        # Intestazione del report (titolo, sottotitolo, linea separatrice)
        # ---------------------------------------------------------------
        story.append(Paragraph('DARE CREDITO ALL\'IMPRESA', self.styles['TitoloReport']))
        story.append(Paragraph('Report di Consulenza Finanziaria Agricola - Regione Marche | Standard BPOL / ISMEA', self.styles['Sottotitolo']))
        story.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#0d6efd'), spaceAfter=15))

        # ---------------------------------------------------------------
        # Sezione 1 - Dati Anagrafici Azienda
        # ---------------------------------------------------------------
        story.append(Paragraph('1. Dati Anagrafici Azienda', self.styles['Sezione']))
        dati_anagrafici = [
            ['Denominazione', azienda.denominazione or 'N/D'],
            ['CUAA', azienda.cuaa],
            ['Partita IVA', azienda.partita_iva or 'N/D'],
            ['Forma Giuridica', azienda.forma_giuridica or 'N/D'],
            ['Titolare', azienda.titolare or 'N/D'],
            ['ATECO', azienda.ateco or 'N/D'],
            ['Indirizzo', azienda.indirizzo or 'N/D'],
            ['Comune / Prov.', f"{azienda.comune or 'N/D'} / {azienda.provincia or 'N/D'}"],
            ['PEC', azienda.pec or 'N/D'],
        ]
        tabella = Table(dati_anagrafici, colWidths=[40*mm, 120*mm])
        tabella.setStyle(TableStyle([
            ('FONTNAME', (0,0), (0,-1), 'Helvetica-Bold'),
            ('FONTNAME', (1,0), (1,-1), 'Helvetica'),
            ('FONTSIZE', (0,0), (-1,-1), 9),
            ('BOTTOMPADDING', (0,0), (-1,-1), 4),
            ('TOPPADDING', (0,0), (-1,-1), 4),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#dee2e6')),
            ('BACKGROUND', (0,0), (0,-1), colors.HexColor('#f8f9fa')),
        ]))
        story.append(tabella)
        story.append(Spacer(1, 10))

        # ---------------------------------------------------------------
        # Sezione 2 - Consistenza Colturale e Territoriale
        # ---------------------------------------------------------------
        story.append(Paragraph('2. Consistenza Colturale e Territoriale', self.styles['Sezione']))
        sup_totale = sum((p.superficie_ha or 0) for p in particelle)
        story.append(Paragraph(f'Superficie totale aziendale: <b>{sup_totale:.2f} Ha</b> ({len(particelle)} particelle)', self.styles['Normal']))
        story.append(Spacer(1, 5))

        dati_particelle = [['Comune', 'Foglio', 'Particella', 'Sup. (ha)', 'Conduzione', 'Proprietario', 'Fine Affitto']]
        for p in particelle:
            dati_particelle.append([
                p.comune or 'N/D',
                p.foglio or 'N/D',
                p.particella or 'N/D',
                f"{(p.superficie_ha or 0):.2f}",
                p.forma_conduzione or 'N/D',
                p.proprietario or 'N/D',
                p.data_fine or '-',
            ])
        tabella_p = Table(dati_particelle, colWidths=[25*mm, 15*mm, 20*mm, 18*mm, 25*mm, 35*mm, 22*mm], repeatRows=1)
        tabella_p.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0d6efd')),
            ('TEXTCOLOR', (0,0), (-1,0), colors.white),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('FONTNAME', (0,1), (-1,-1), 'Helvetica'),
            ('FONTSIZE', (0,0), (-1,-1), 7.5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 3),
            ('TOPPADDING', (0,0), (-1,-1), 3),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#dee2e6')),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8f9fa')]),
        ]))
        story.append(tabella_p)
        story.append(Spacer(1, 10))

        # ---------------------------------------------------------------
        # Sezione 3 - Consistenza Allevamento (BDN)
        # ---------------------------------------------------------------
        story.append(Paragraph('3. Consistenza Allevamento (BDN)', self.styles['Sezione']))
        if allevamenti:
            dati_zoo = [['Specie', 'Categoria', 'Capi', 'UBA', 'Tipo Produzione']]
            for z in allevamenti:
                dati_zoo.append([
                    z.specie_allevata or 'N/D',
                    z.categoria or 'N/D',
                    str(z.consistenza_capi or 'N/D'),
                    str(z.uba or 'N/D'),
                    z.tipo_produzione or 'N/D',
                ])
            tabella_z = Table(dati_zoo, colWidths=[30*mm, 25*mm, 15*mm, 15*mm, 75*mm], repeatRows=1)
            tabella_z.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0d6efd')),
                ('TEXTCOLOR', (0,0), (-1,0), colors.white),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('FONTNAME', (0,1), (-1,-1), 'Helvetica'),
                ('FONTSIZE', (0,0), (-1,-1), 8),
                ('BOTTOMPADDING', (0,0), (-1,-1), 3),
                ('TOPPADDING', (0,0), (-1,-1), 3),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#dee2e6')),
                ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8f9fa')]),
            ]))
            story.append(tabella_z)
        else:
            story.append(Paragraph('Nessun dato zootecnico disponibile.', self.styles['Normal']))
        story.append(Spacer(1, 10))

        # ---------------------------------------------------------------
        # Sezione 4 - Terreni Gestiti per Proprietario (Scadenze Affitto)
        # ---------------------------------------------------------------
        story.append(Paragraph('4. Terreni Gestiti per Proprietario (Scadenze Affitto)', self.styles['Sezione']))
        story.append(Paragraph('Questa scheda evidenzia il controllo fondiario dell\'azienda.', self.styles['Normal']))
        story.append(Spacer(1, 5))

        per_proprietario = {}
        for p in particelle:
            prop = p.proprietario or 'N/D'
            per_proprietario.setdefault(prop, []).append(p)

        for proprietario, terreni in per_proprietario.items():
            story.append(Paragraph(f'<b>{proprietario}</b> ({len(terreni)} particella(e))', self.styles['Normal']))
            dati_prop = [['Comune', 'Foglio', 'Particella', 'Sup. (ha)', 'Conduzione', 'Fine Affitto']]
            for t in terreni:
                dati_prop.append([
                    t.comune or 'N/D',
                    t.foglio or 'N/D',
                    t.particella or 'N/D',
                    f"{(t.superficie_ha or 0):.2f}",
                    t.forma_conduzione or 'N/D',
                    t.data_fine or '-',
                ])
            tabella_prop = Table(dati_prop, colWidths=[30*mm, 20*mm, 25*mm, 20*mm, 25*mm, 30*mm], repeatRows=1)
            tabella_prop.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#6c757d')),
                ('TEXTCOLOR', (0,0), (-1,0), colors.white),
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('FONTNAME', (0,1), (-1,-1), 'Helvetica'),
                ('FONTSIZE', (0,0), (-1,-1), 7.5),
                ('BOTTOMPADDING', (0,0), (-1,-1), 3),
                ('TOPPADDING', (0,0), (-1,-1), 3),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#dee2e6')),
            ]))
            story.append(tabella_prop)
            story.append(Spacer(1, 5))

        # ---------------------------------------------------------------
        # Sezione 5 - Valutazione e Raccomandazioni (BPOL/ISMEA)
        # ---------------------------------------------------------------
        story.append(Paragraph('5. Valutazione e Raccomandazioni (BPOL/ISMEA)', self.styles['Sezione']))
        raccomandazioni = [
            'Garanzie ISMEA: valutare l\'accesso a garanzie dirette o fideiussioni ISMEA per migliorare le condizioni del finanziamento.',
            'DSCR: calcolare il Debt Service Coverage Ratio per verificare la sostenibilità del debito.',
            'Controllo Fondiario: verificare la coincidenza tra scadenze affitto e piano di rimborso del finanziamento.',
            'Piano di Coltivazione: allineare il piano colturale con la superficie effettivamente condotta.',
            'Business Plan Bancabile: predisporre un piano economico-finanziario con flussi di cassa prospettici.',
        ]
        for r in raccomandazioni:
            story.append(Paragraph(f'• {r}', self.styles['Normal']))

        # ---------------------------------------------------------------
        # Spazio finale, linea separatrice e footer del report
        # ---------------------------------------------------------------
        story.append(Spacer(1, 20))
        story.append(HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#dee2e6'), spaceAfter=10))
        story.append(Paragraph('Report generato automaticamente dal sistema Credit Advisory - Regione Marche', self.styles['Normal']))

        doc.build(story)
        return self.output_path