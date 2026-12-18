"""Fiabilité des réponses : seuil de confiance et glossaire ECE, repris d'AIPM-ECE/AIPM
(agents/src/aipm_agents/reponse.py et la fonction F4 « Glossaire ECE » de leur README).

- **Seuil de confiance** : avant d'appeler le modèle, le code mesure si les extraits trouvés
  couvrent vraiment la question. Sous le seuil, Marcus refuse poliment et renvoie vers le tuteur
  au lieu d'inventer (comme `MESSAGE_REFUS` d'AIPM-ECE). AIPM-ECE compare un score d'embeddings
  e5 ; Marcus cherche par mots-clés (BM25, scores sans plafond), donc la confiance est ici la part
  des mots de la question (pondérés par leur rareté, IDF) présents dans les extraits : 0 à 1.
- **Glossaire ECE** : termes, sigles et noms des modèles de l'école (data/glossaire_ece.csv).
  Les termes reconnus dans la question sont définis pour le modèle et montrés sous la réponse.
"""

from __future__ import annotations

import csv
import os
import re
from functools import lru_cache

from . import config
from .retriever import normalize, tokenize

SEUIL = float(os.getenv("AIPM_SEUIL_CONFIANCE", "0.35"))
MESSAGE_REFUS = (
    "Je ne trouve pas de réponse fiable dans mes documents validés pour cette question. "
    "Reformule-la avec d'autres mots, ou pose-la à ton tuteur : il pourra t'aider."
)
GLOSSAIRE_ECE = config.DATA_DIR / "glossaire_ece.csv"
# Mots qui ne disent rien du sujet (« trouver mes PREMIERS clients ») : ils ne comptent pas dans la
# confiance, sinon une question claire est refusée parce que les fiches ne les emploient pas.
GENERIQUES = set(
    tokenize(
        "trouver premier premiere premiers premieres dernier nouveau nouvelle bon bonne bien mieux meilleur "
        "meilleure vraiment faire avoir mettre savoir pouvoir vouloir devoir aller falloir petit petite grand "
        "grande vite rapidement facilement concretement exactement possible exemple chose choses truc trucs"
    )
)
RACINE = 6  # « organiser » est couvert par « organisation » : mêmes 6 premières lettres


# ------------------------------------------------------------------ glossaire ECE
@lru_cache(maxsize=1)
def glossaire() -> list[dict]:
    if not GLOSSAIRE_ECE.exists():
        return []
    with GLOSSAIRE_ECE.open(encoding="utf-8-sig", newline="") as f:
        termes = []
        for r in csv.DictReader(f):
            formes = [r["terme"]] + [v for v in r.get("variantes", "").split("|") if v.strip()]
            motif = (
                r"(?<![a-z0-9])("
                + "|".join(re.escape(normalize(x.strip())) for x in formes)
                + r")(?![a-z0-9])"
            )
            termes.append({**r, "motif": re.compile(motif)})
        return termes


def termes_dans(texte: str, maximum: int = 4) -> list[dict]:
    """Les entrées du glossaire citées dans le texte, dans l'ordre d'apparition."""
    t = normalize(texte)
    trouves = sorted(
        ((m.start(), g) for g in glossaire() if (m := g["motif"].search(t))), key=lambda x: x[0]
    )
    return [g for _, g in trouves][:maximum]


def definitions_pour_modele(termes: list[dict]) -> str:
    if not termes:
        return ""
    return "Définitions (glossaire ECE) :\n" + "\n".join(
        f"- {g['terme']} : {g['definition']}"
        + (f" Modèle de l'école : {g['modele_ece']}." if g["modele_ece"] else "")
        for g in termes
    )


# ------------------------------------------------------------------ seuil de confiance
def confiance(
    question: str, extraits: list, idf: dict[str, float], termes: list[dict] | None = None
) -> float:
    """Part de la question couverte par les extraits, de 0 à 1.

    Chaque mot utile de la question pèse son IDF (un mot rare compte plus que « projet ») ; un mot
    absent de toute la base pèse le maximum, car rien ne peut y répondre. Les mots d'un terme du
    glossaire ECE comptent comme couverts : la définition est fournie au modèle. Les mots généraux
    (GENERIQUES) ne comptent pas ; un mot est couvert si les extraits en ont un de même racine."""
    mots = set(tokenize(question))
    mots = (mots - GENERIQUES) or mots
    if not mots:
        return 0.0
    couverts_glossaire = set()
    for g in termes or []:
        for forme in [g["terme"]] + g.get("variantes", "").split("|"):
            couverts_glossaire |= set(tokenize(forme))
    dans_extraits = set()
    for h in extraits:
        dans_extraits |= set(tokenize(h.chunk.get("titre", "") + " " + h.chunk.get("texte", "")))
    plafond = max(idf.values(), default=1.0)
    poids = {m: idf.get(m, plafond) for m in mots}
    total = sum(poids.values())
    racines = {m[:RACINE] for m in dans_extraits if len(m) >= RACINE}
    couvert = sum(
        p
        for m, p in poids.items()
        if m in dans_extraits
        or m in couverts_glossaire
        or (len(m) >= RACINE and m[:RACINE] in racines)
    )
    return round(couvert / total, 2) if total else 0.0


def niveau(c: float | None) -> tuple[str, str]:
    """(libellé, couleur Streamlit) pour afficher la confiance."""
    if c is None:
        return "", "gray"
    if c >= 0.75:
        return f"Confiance {round(c * 100)} %", "green"
    if c >= SEUIL:
        return f"Confiance {round(c * 100)} %", "orange"
    return f"Confiance {round(c * 100)} %", "red"
