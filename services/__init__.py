"""
================================================================================
Pacchetto servizi di estrazione e report
================================================================================

Contiene i moduli di servizio dell'applicazione Credit Advisory:
- fattura_service.py:   estrazione fatture elettroniche XML FatturaPA
- llm_classifier.py:    classificazione prodotti tramite LLM (OpenAI/OpenRouter)
- pdf_extractor.py:     estrazione dati da Fascicolo AGEA PDF
- uma_extractor.py:     estrazione dati da PDF UMA (parco macchine)
- visura_extractor.py:  estrazione beni immobili da Visura Catastale/Camerale
- report_service.py:    generazione PDF report consulenza credito BPOL/ISMEA
- ocr_llm_service.py:   OCR + LLM per documenti non strutturati (Scheda 2)
- bdn_registro_service.py: estrazione Registri BDN Zootecnica (ovini, suini, caprini)
================================================================================
"""
# Pacchetto servizi di estrazione e report