"""
================================================================================
Servizio per la classificazione automatica dei prodotti tramite LLM
================================================================================

Questo modulo consente di classificare automaticamente i prodotti riportati
sulle fatture elettroniche, suggerendo la categoria corretta tra quelle
predefinite per il settore agricolo.

Supporta due provider LLM:
- OpenAI (tramite chiave OPENAI_API_KEY)
- OpenRouter (https://openrouter.ai) con modello predefinito
  google/gemma-4-26b-a4b-it:free

Quando un prodotto non è già censito nel database, l'IA ne suggerisce la
categoria e, se nessuna categoria si adatta, restituisce "Altro" con una
sottocategoria specifica suggerita.

Autore: Credit Advisory Marche
================================================================================
"""
import json
import os
import re
import openai
from typing import Optional, Dict, List

# ---------------------------------------------------------------------------
# Categorie predefinite per il settore agricolo (14 voci)
# ---------------------------------------------------------------------------
# Queste categorie vengono presentate al modello LLM per la classificazione.
# Se nessuna si adatta al prodotto, il modello può restituire "Altro".
CATEGORIE_AGRICOLE = [
    "Sementi e piantine",           # 0
    "Concimi e fertilizzanti",      # 1
    "Fitosanitari e agrofarmaci",   # 2
    "Carburanti e lubrificanti",    # 3
    "Macchine e attrezzature agricole",  # 4
    "Ricambi e manutenzione macchine",   # 5
    "Materiale per zootecnia",      # 6
    "Mangimi e integratori",        # 7
    "Energia e riscaldamento",      # 8
    "Servizi professionali",        # 9
    "Assicurazioni",                # 10
    "Consulenza e tecnici",         # 11
    "Utenze",                       # 12
    "Altro",                        # 13 (categoria jolly)
]

# ---------------------------------------------------------------------------
# Configurazione OpenRouter
# ---------------------------------------------------------------------------
# OpenRouter è un aggregatore di modelli LLM che espone un'API compatibile
# con OpenAI. Il modello predefinito è gratuito e ottimizzato per l'italiano.
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_MODEL = "google/gemma-4-26b-a4b-it:free"


class LLMClassifier:
    """
    Classe principale per la classificazione di prodotti agricoli tramite LLM.

    Supporta il switch tra OpenAI e OpenRouter tramite il parametro
    use_openrouter. Quando use_openrouter=True, il client OpenAI viene
    istanziato puntando all'endpoint di OpenRouter.

    Parametri:
        api_key (str, opzionale): Chiave API. Se non fornita, viene letta
            dalla variabile d'ambiente OPENROUTER_API_KEY o OPENAI_API_KEY
            a seconda del valore di use_openrouter.
        model (str, opzionale): Nome del modello LLM. Se non fornito, si usa
            DEFAULT_OPENROUTER_MODEL per OpenRouter o OPENAI_MODEL per OpenAI.
        use_openrouter (bool): Se True, usa OpenRouter; altrimenti usa OpenAI.
    """

    def __init__(self, api_key: str = None, model: str = None, use_openrouter: bool = False):
        # Determina quale variabile d'ambiente leggere in base al provider
        env_key_name = 'OPENROUTER_API_KEY' if use_openrouter else 'OPENAI_API_KEY'
        self.api_key = api_key or os.environ.get(env_key_name, '')

        # Sceglie il modello predefinito in base al provider
        self.model = model or (DEFAULT_OPENROUTER_MODEL if use_openrouter else os.environ.get('OPENAI_MODEL', 'gpt-4o-mini'))

        self.use_openrouter = use_openrouter
        self.client = None

        # Inizializza il client OpenAI solo se è disponibile una chiave API
        if self.api_key:
            if self.use_openrouter:
                # OpenRouter richiede base_url diverso da OpenAI ufficiale
                self.client = openai.OpenAI(api_key=self.api_key, base_url=OPENROUTER_BASE_URL)
            else:
                openai.api_key = self.api_key
                self.client = openai.OpenAI(api_key=self.api_key)

    # -----------------------------------------------------------------------
    def classifica_prodotto(self, descrizione: str, importo: float = None) -> Dict:
        """
        Classifica un prodotto agricolo tramite LLM.

        Invia una descrizione prodotto (e opzionalmente l'importo) al modello
        LLM configurato e ottiene in risposta la categoria suggerita, un
        eventuale sottocategoria (quando categoria è "Altro"), un codice
        alfanumerico, il livello di confidenza e una motivazione.

        Parametri:
            descrizione (str): Descrizione testuale del prodotto dalla fattura.
            importo (float, opzionale): Importo della riga di fattura.

        Restituisce:
            dict con le chiavi:
                - categoria_suggerita (str): Una delle CATEGORIE_AGRICOLE o "Altro"
                - sottocategoria_suggerita (str|null): Sottocategoria se "Altro"
                - codice_suggerito (str|null): Codice breve alfanumerico
                - confidenza (str): "alta", "media" o "bassa"
                - motivazione (str): Spiegazione in italiano
        """
        # Se il client non è inizializzato (manca chiave API), restituisce fallback
        if not self.client:
            return {
                'categoria_suggerita': 'Altro',
                'sottocategoria_suggerita': None,
                'codice_suggerito': None,
                'confidenza': 'bassa',
                'motivazione': 'LLM non configurato (manca OPENAI_API_KEY)',
            }

        try:
            # Costruisce il prompt per il modello LLM
            prompt = f"""Classifica il seguente prodotto agricolo per una fattura elettronica italiana.

Descrizione prodotto: {descrizione}
Importo: {importo if importo else 'N/D'} EUR

Categorie disponibili:
{chr(10).join(f'- {c}' for c in CATEGORIE_AGRICOLE)}

Rispondi SOLO con un JSON valido con questi campi:
- categoria: una delle categorie sopra (o "Altro" se nessuna si adatta)
- sottocategoria: se categoria è "Altro", indica una sottocategoria specifica (es. "Consulenza informatica", "Spese bancarie", "Manutenzione straordinaria"); altrimenti null
- codice: un codice breve alfanumerico (es. SEM-001, CON-002, ALT-001)
- confidenza: "alta", "media", o "bassa"
- motivazione: breve spiegazione in italiano"""

            # Chiama l'API di completamento chat
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Sei un esperto di contabilità agricola italiana. Classifica prodotti da fatture elettroniche."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,      # Bassa temperatura per risposte deterministiche
                max_tokens=300,       # Limite di token per la risposta
            )

            contenuto = response.choices[0].message.content

            # Tenta di parsire la risposta come JSON
            try:
                risultato = json.loads(contenuto)
            except json.JSONDecodeError:
                # Se il JSON non è valido, prova a estrarlo con regex
                match = re.search(r'\{.*\}', contenuto, re.DOTALL)
                if match:
                    risultato = json.loads(match.group())
                else:
                    risultato = {
                        'categoria': 'Altro',
                        'codice': None,
                        'confidenza': 'bassa',
                        'motivazione': 'Impossibile parsare risposta LLM',
                    }

            # Restituisce il risultato normalizzato
            return {
                'categoria_suggerita': risultato.get('categoria', 'Altro'),
                'sottocategoria_suggerita': risultato.get('sottocategoria'),
                'codice_suggerito': risultato.get('codice'),
                'confidenza': risultato.get('confidenza', 'bassa'),
                'motivazione': risultato.get('motivazione', ''),
            }

        except Exception as e:
            # In caso di errore di rete o API, restituisce fallback sicuro
            return {
                'categoria_suggerita': 'Altro',
                'sottocategoria_suggerita': None,
                'codice_suggerito': None,
                'confidenza': 'bassa',
                'motivazione': f'Errore LLM: {str(e)}',
            }

    # -----------------------------------------------------------------------
    def cerca_prodotto_esistente(self, descrizione: str, prodotti_esistenti: List[Dict]) -> Optional[Dict]:
        """
        Cerca se un prodotto simile esiste già nel catalogo prodotti.

        Prima tenta un match testuale esatto o parziale (case-insensitive).
        Se non trova nulla e il client LLM è disponibile, chiede al modello
        di verificare se esiste un prodotto equivalente (matching fuzzy).

        Parametri:
            descrizione (str): Descrizione del prodotto da cercare.
            prodotti_esistenti (list[dict]): Lista di prodotti già censiti.

        Restituisce:
            dict del prodotto trovato, oppure None se non esiste.
        """
        if not prodotti_esistenti:
            return None

        desc_lower = descrizione.lower().strip()
        for p in prodotti_esistenti:
            p_desc = (p.get('descrizione') or '').lower().strip()
            # Match esatto, o una descrizione contiene l'altra
            if desc_lower == p_desc or desc_lower in p_desc or p_desc in desc_lower:
                return p

        # Matching fuzzy tramite LLM (solo se disponibile)
        if self.client and prodotti_esistenti:
            try:
                lista_prodotti = chr(10).join(
                    f"- {p.get('descrizione', '')} (codice: {p.get('codice', 'N/D')})"
                    for p in prodotti_esistenti[:20]  # Limita a 20 per non sovraccaricare il prompt
                )
                prompt = f"""L'utente vuole inserire questo prodotto: "{descrizione}"

Prodotti già censiti nel database:
{lista_prodotti}

Esiste già un prodotto equivalente o molto simile? Rispondi con SOLO:
- "SÍ: <descrizione prodotto esistente>" se trovate una corrispondenza
- "NO" se non c'è corrispondenza"""

                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "Aiuta a identificare prodotti duplicati in un catalogo agricolo."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,   # Molto bassa per risposte deterministiche
                    max_tokens=100,
                )
                risposta = response.choices[0].message.content.strip()
                if risposta.startswith("SÍ:"):
                    nome_trovato = risposta[3:].strip()
                    for p in prodotti_esistenti:
                        if p.get('descrizione', '').lower().strip() == nome_trovato.lower().strip():
                            return p
            except Exception:
                # Se il LLM fallisce, restituisce None (non blocca il flusso)
                pass

        return None


# ---------------------------------------------------------------------------
# Istanza globale del classificatore (usata dalle route di app.py)
# ---------------------------------------------------------------------------
# Viene inizializzata senza argomenti: legge le chiavi dalle variabili d'ambiente.
# Le route possono creare istanze dedicate con chiave OpenRouter per azienda.
llm_classifier = LLMClassifier()
