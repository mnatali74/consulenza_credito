"""
================================================================================
Scheda 2 - OCR + LLM per estrazione dati non strutturati
================================================================================

Questo modulo implementa una pipeline di estrazione intelligente da documenti
immagine o PDF scansionati, combinando:
- Tesseract OCR per il riconoscimento ottico dei caratteri (lingua italiana)
- OpenAI LLM per l'estrazione di note qualitative, dati mancanti, rischi e raccomandazioni

Utilizzato principalmente nella Scheda 2 (non ancora pienamente integrata
nelle route principali dell'applicazione).

Autore: Credit Advisory Marche
================================================================================
"""
import os
import json
import pytesseract
from PIL import Image
from openai import OpenAI


class OCRLLMService:
    """
    Servizio che combina OCR (Tesseract) e LLM (OpenAI) per l'estrazione
    di informazioni da documenti non strutturati.

    Parametri:
        api_key (str, opzionale): Chiave API OpenAI. Se non fornita,
            il client LLM non sarà inizializzato.
        model (str): Nome del modello OpenAI da usare (default: gpt-4o-mini).
    """

    def __init__(self, api_key=None, model='gpt-4o-mini'):
        self.api_key = api_key
        self.model = model
        # Inizializza il client OpenAI solo se è disponibile una chiave
        self.client = OpenAI(api_key=api_key) if api_key else None

    # -----------------------------------------------------------------------
    def ocr_image(self, image_path):
        """
        Esegue OCR su un'immagine o un file PDF.

        Parametri:
            image_path (str): Percorso al file immagine o PDF da elaborare.

        Restituisce:
            str: Testo estratto tramite OCR, oppure messaggio di errore.
        """
        try:
            image = Image.open(image_path)
            text = pytesseract.image_to_string(image, lang='ita')
            return text.strip()
        except Exception as e:
            return f"Errore OCR: {str(e)}"

    # -----------------------------------------------------------------------
    def estrai_note_qualitative(self, testo, contesto='azienda agricola'):
        """
        Invia il testo OCR al LLM per estrarre note qualitative e dati mancanti.

        Il modello restituisce un JSON con:
        - note_qualitative: note principali per il credito agrario
        - dati_mancanti: oggetto con chiave-valore dei dati mancanti
        - rischi: lista di rischi identificati
        - punti_forza: lista di punti di forza
        - raccomandazioni: lista di raccomandazioni operative

        Parametri:
            testo (str): Testo estratto tramite OCR.
            contesto (str): Contesto aziendale per il prompt (default: 'azienda agricola').

        Restituisce:
            dict con le chiavi sopra elencate, oppure dict con errore se LLM non configurato.
        """
        if not self.client:
            return {
                'errore': 'Chiave API OpenAI non configurata',
                'note': '',
                'dati_estratti': {}
            }

        prompt = f"""
Sei un esperto consulente agricolo della Regione Marche. Analizza il seguente testo estratto tramite OCR da documenti aziendali (fascicolo, visure, contratti, corrispondenza) dell'azienda "{contesto}".

Estrai:
1. Note qualitative rilevanti per il credito agrario (es. condizioni dei terreni, stato degli allevamenti, problemi strutturali, opportunità)
2. Dati mancanti non presenti nei documenti ufficiali (es. accordi verbali di affitto, scadenze informali, note sul proprietario)
3. Osservazioni su rischi e punti di forza per una richiesta di finanziamento

Testo OCR:
---
{testo}
---

Rispondi in formato JSON con queste chiavi:
- "note_qualitative": stringa con le note principali
- "dati_mancanti": oggetto con chiave-valore dei dati mancanti trovati
- "rischi": lista di stringhe
- "punti_forza": lista di stringhe
- "raccomandazioni": lista di stringhe
"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=1500,
            )
            contenuto = response.choices[0].message.content
            try:
                return json.loads(contenuto)
            except json.JSONDecodeError:
                return {
                    'note_qualitative': contenuto,
                    'dati_mancanti': {},
                    'rischi': [],
                    'punti_forza': [],
                    'raccomandazioni': []
                }
        except Exception as e:
            return {
                'errore': str(e),
                'note': '',
                'dati_estratti': {}
            }

    # -----------------------------------------------------------------------
    def processa_documento(self, image_path, azienda_nome='', api_key=None):
        """
        Pipeline completa: esegue OCR sul documento e poi invia il testo al LLM
        per l'estrazione di note qualitative.

        Parametri:
            image_path (str): Percorso al file immagine/PDF.
            azienda_nome (str): Nome dell'azienda per il contesto del prompt.
            api_key (str, opzionale): Chiave API OpenAI (sovrascrive quella dell'istanza).

        Restituisce:
            dict con 'testo_ocr' e 'llm' (risultato dell'estrazione LLM).
        """
        if api_key:
            self.api_key = api_key
            self.client = OpenAI(api_key=api_key)

        testo = self.ocr_image(image_path)
        risultato_llm = self.estrai_note_qualitative(testo, contesto=azienda_nome)

        return {
            'testo_ocr': testo,
            'llm': risultato_llm,
        }