"""Réponses validées (« skills ») : Marcus apprend des 👍, comme les skills de Hermes Agent.

Quand l'utilisateur met 👍 à une réponse, elle est gardée comme réponse validée pour ce projet.
Si une question presque identique revient (même agent, même sous-agent, mêmes mots importants),
Marcus redonne la réponse validée tout de suite, avec la mention « réponse validée », au lieu de
laisser Hermes 3B en écrire une nouvelle, peut-être moins bonne. Un 👎 retire la réponse.

Rien n'est envoyé en ligne : fichier data/cache/skills.json (non versionné, car il contient
les réponses sur les projets des utilisateurs).
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime

from . import config

FICHIER = config.DATA_DIR / "cache" / "skills.json"
SEUIL = 0.6  # part des mots importants en commun pour réutiliser une réponse (testé le 14/12)
VIDES = {
    "le",
    "la",
    "les",
    "l",
    "un",
    "une",
    "des",
    "de",
    "du",
    "d",
    "et",
    "ou",
    "a",
    "au",
    "aux",
    "en",
    "pour",
    "par",
    "sur",
    "dans",
    "avec",
    "mon",
    "ma",
    "mes",
    "ton",
    "ta",
    "tes",
    "notre",
    "nos",
    "votre",
    "vos",
    "son",
    "sa",
    "ses",
    "je",
    "tu",
    "il",
    "elle",
    "on",
    "nous",
    "vous",
    "ils",
    "elles",
    "me",
    "te",
    "se",
    "ce",
    "cet",
    "cette",
    "ces",
    "qui",
    "que",
    "quoi",
    "quel",
    "quelle",
    "quels",
    "quelles",
    "comment",
    "est",
    "c",
    "est-ce",
    "y",
    "il-y",
    "pas",
    "ne",
    "plus",
    "faire",
    "fait",
    "faut",
    "dois",
    "doit",
    "peux",
    "peut",
    "projet",
    "si",
    "suis",
    "es",
    "sont",
    "etre",
    "tout",
    "toute",
    "bien",
    "tres",
}


def mots(question: str) -> set[str]:
    q = unicodedata.normalize("NFKD", question.lower().replace("’", "'"))
    q = "".join(c for c in q if not unicodedata.combining(c))
    return {m for m in re.findall(r"[a-z0-9]+", q) if m not in VIDES and len(m) > 1}


def proximite(a: str, b: str) -> float:
    ma, mb = mots(a), mots(b)
    return len(ma & mb) / len(ma | mb) if ma and mb else 0.0


def nom_projet(contexte: str) -> str:
    m = re.search(r"Projet « (.+?) »", contexte or "")
    return m.group(1) if m else ""


def _lire() -> list[dict]:
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def _ecrire(skills: list[dict]) -> None:
    try:
        FICHIER.parent.mkdir(parents=True, exist_ok=True)
        FICHIER.write_text(json.dumps(skills, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def valider(question: str, agent: str, sous_agent: str, texte: str, contexte: str) -> None:
    """👍 : garde la réponse (remplace une réponse validée à la même question)."""
    projet = nom_projet(contexte)
    skills = [
        s
        for s in _lire()
        if not (
            s["agent"] == agent
            and s["sous_agent"] == sous_agent
            and s["projet"] == projet
            and proximite(s["question"], question) >= SEUIL
        )
    ]
    skills.append(
        {
            "question": question,
            "agent": agent,
            "sous_agent": sous_agent,
            "projet": projet,
            "texte": texte,
            "date": datetime.now().strftime("%d/%m/%Y"),
        }
    )
    _ecrire(skills[-200:])


def rejeter(question: str, agent: str, sous_agent: str, contexte: str) -> None:
    """👎 : une réponse jugée mauvaise n'est plus réutilisée."""
    projet = nom_projet(contexte)
    _ecrire(
        [
            s
            for s in _lire()
            if not (
                s["agent"] == agent
                and s["sous_agent"] == sous_agent
                and s["projet"] == projet
                and proximite(s["question"], question) >= SEUIL
            )
        ]
    )


def retrouver(question: str, agent: str, sous_agent: str, contexte: str) -> dict | None:
    """La réponse validée la plus proche pour ce projet, si elle est assez proche."""
    projet = nom_projet(contexte)
    candidats = [
        (proximite(s["question"], question), s)
        for s in _lire()
        if s["agent"] == agent and s["sous_agent"] == sous_agent and s["projet"] == projet
    ]
    if not candidats:
        return None
    score, meilleur = max(candidats, key=lambda c: c[0])
    return meilleur if score >= SEUIL else None


def nombre() -> int:
    return len(_lire())
