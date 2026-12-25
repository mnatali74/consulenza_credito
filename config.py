"""
================================================================================
Configurazione dell'applicazione Credit Advisory
================================================================================

Carica le variabili d'ambiente dal file .env e definisce la classe Config
con tutte le impostazioni necessarie per l'applicazione Flask.

Le variabili possono essere sovrascritte dall'ambiente di esecuzione
(es. Docker, codespace, variabili di sistema).
================================================================================
"""
import os
from dotenv import load_dotenv

# Carica le variabili dal file .env se presente
load_dotenv()


class Config:
    """Classe di configurazione centrale dell'applicazione."""

    # Chiave segreta per sessioni e token CSRF (cambiare in produzione!)
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

    # URI del database SQLAlchemy (default: SQLite locale)
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL', 'sqlite:///database.db')

    # Disabilita il tracciamento delle modifiche di SQLAlchemy (risparmia memoria)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Cartella dove salvare i file caricati (PDF, ZIP fatture, visure, ecc.)
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', 'static/uploads')

    # Dimensione massima consentita per upload HTTP (default 100 MB).
    # Deve essere <= client_max_body_size di nginx, altrimenti nginx restituisce 413
    # prima che Flask possa elaborare la richiesta.
    # Per file più grandi usare il campo "Percorso file sul server" (bypassa nginx).
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH', 100 * 1024 * 1024))  # 100 MB

    # Chiave API OpenAI (fallback se non si usa OpenRouter)
    OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '')

    # Modello OpenAI predefinito
    OPENAI_MODEL = os.environ.get('OPENAI_MODEL', 'gpt-4o-mini')