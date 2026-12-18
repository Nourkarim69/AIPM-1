"""Configuration centrale de Marcus (chemins, modèle, paramètres de recherche).

Toutes les valeurs peuvent être changées par variables d'environnement
(voir .env.example) sans toucher au code.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INDEX_DIR = DATA_DIR / "index"
CHUNKS_FILE = INDEX_DIR / "chunks.json"
REGISTRY_FILE = DATA_DIR / "registre_sources.csv"
GLOSSARY_FILE = DATA_DIR / "glossaire.csv"
FEEDBACK_FILE = DATA_DIR / "feedback" / "feedback.jsonl"


def _load_dotenv() -> None:
    """Charge un fichier .env simple (CLE=valeur) s'il existe, sans dépendance."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

# --- Génération (LLM) ---
# "auto" : utilise Claude si ANTHROPIC_API_KEY est définie, sinon mode hors ligne.
# "claude" : force l'appel à Claude (clé API ou profil `ant auth login`).
# "offline" : pas de LLM, affiche seulement les extraits trouvés (démo sans internet).
MODE = os.getenv("AIPM_MODE", "auto").lower()
MODEL = os.getenv("AIPM_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("AIPM_EFFORT", "low")  # low | medium | high : plus haut = plus lent et plus cher
MAX_TOKENS = int(os.getenv("AIPM_MAX_TOKENS", "16000"))

# --- Version agents : modèle Hermes en local via Ollama (gratuit) ---
OLLAMA_URL = os.getenv("AIPM_OLLAMA_URL", "http://localhost:11434/api/chat")
HERMES_MODEL = os.getenv("AIPM_HERMES_MODEL", "hermes3:3b")
# Autre fournisseur, sans toucher au code : « ollama » (par défaut, local et gratuit) ou « openai »
# pour toute API compatible OpenAI (LM Studio, OpenRouter, OpenAI…). Exemple dans .env.example.
LLM_API = os.getenv("AIPM_LLM_API", "ollama").lower()
LLM_URL = os.getenv(
    "AIPM_LLM_URL", ""
)  # ex. http://localhost:1234/v1 ou https://openrouter.ai/api/v1
LLM_KEY = os.getenv("AIPM_LLM_KEY", "")  # clé de l'API (vide pour un serveur local)
HERMES_TIMEOUT = int(os.getenv("AIPM_HERMES_TIMEOUT", "180"))  # secondes
# Longueur maximale d'une réponse (en tokens) : un petit modèle a tendance à trop écrire,
# et une réponse courte arrive aussi plus vite.
HERMES_MAX_TOKENS = int(os.getenv("AIPM_HERMES_MAX_TOKENS", "450"))
# Taille du contexte : assez pour la consigne + 3 extraits (~700 tokens) + la réponse.
# Plus grand, le modèle déborde de la carte graphique et devient très lent (voir llm.py).
HERMES_NUM_CTX = int(os.getenv("AIPM_HERMES_NUM_CTX", "2048"))
HERMES_KEEP_ALIVE = os.getenv("AIPM_HERMES_KEEP_ALIVE", "2h")  # durée où le modèle reste chargé
AGENT_TOP_K = int(os.getenv("AIPM_AGENT_TOP_K", "3"))  # extraits donnés à un agent

# --- Recherche (retrieval) ---
CHUNK_SIZE = int(os.getenv("AIPM_CHUNK_SIZE", "1000"))  # caractères par extrait
CHUNK_OVERLAP = int(os.getenv("AIPM_CHUNK_OVERLAP", "150"))
TOP_K = int(os.getenv("AIPM_TOP_K", "6"))
# En dessous de ce score BM25, on considère que les sources soutiennent mal la réponse.
LOW_SUPPORT_SCORE = float(os.getenv("AIPM_LOW_SUPPORT_SCORE", "4.0"))


def llm_enabled() -> bool:
    if MODE == "offline":
        return False
    if MODE == "claude":
        return True
    return bool(os.getenv("ANTHROPIC_API_KEY"))
