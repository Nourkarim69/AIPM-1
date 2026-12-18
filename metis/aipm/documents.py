"""Documents du projet importés par l'équipe (cahier des charges, compte rendu, présentation…).

Extraction reprise de PMA_Project (ayoubbelmaati, services/ingest.py) : PDF page par page,
Word en gardant l'ordre des paragraphes et des tableaux (titres repérés, cellules fusionnées
dédoublonnées), PowerPoint diapositive par diapositive avec tableaux et notes, texte brut.
Découpage en blocs d'environ 1 000 caractères avec chevauchement, comme chez eux.

Différences pour Marcus : tout reste sur le PC (pas de ChromaDB ni d'embeddings), les blocs sont
rangés dans le fichier du projet et cherchés par BM25 ; seuls les agents de CE projet les lisent.
"""

from __future__ import annotations

import io
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import PurePath

from .retriever import Hit, tokenize

FORMATS = {".pdf": "PDF", ".docx": "Word", ".pptx": "PowerPoint", ".txt": "Texte", ".md": "Texte"}
TAILLE_MAX = 10 * 1024 * 1024  # 10 Mo par fichier
MAX_DOCUMENTS = 8
MAX_BLOCS = 120  # par document
BLOC, CHEVAUCHEMENT, MIN_CARACTERES = 1000, 150, 40
PART_MIN = 0.5  # un extrait doit contenir au moins la moitié des mots de la question


class DocumentIllisible(Exception):
    pass


# ------------------------------------------------------------------ 1. extraction : [(page | None, texte)]
def _pdf(donnees: bytes):
    from pypdf import PdfReader

    try:
        lecteur = PdfReader(io.BytesIO(donnees))
        if lecteur.is_encrypted:
            raise DocumentIllisible("PDF protégé par un mot de passe.")
        return [(i, p.extract_text() or "") for i, p in enumerate(lecteur.pages, 1)]
    except DocumentIllisible:
        raise
    except Exception:
        raise DocumentIllisible("PDF illisible ou abîmé.") from None


def _docx(donnees: bytes):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(io.BytesIO(donnees))
    except Exception:
        raise DocumentIllisible("Fichier Word illisible (seul le format .docx est lu).") from None
    blocs = []
    for enfant in doc.element.body.iterchildren():  # garde l'ordre paragraphes / tableaux
        if enfant.tag.endswith("}p"):
            para = Paragraph(enfant, doc)
            texte = para.text.strip()
            if not texte:
                continue
            style = (para.style.name if para.style is not None else "") or ""
            blocs.append(f"## {texte}" if style.startswith(("Heading", "Titre")) else texte)
        elif enfant.tag.endswith("}tbl"):
            lignes = []
            for ligne in Table(enfant, doc).rows:
                cellules = []
                for c in ligne.cells:
                    t = c.text.strip().replace("\n", " ")
                    if not cellules or t != cellules[-1]:  # cellules fusionnées = doublons
                        cellules.append(t)
                if any(cellules):
                    lignes.append(" | ".join(cellules))
            if lignes:
                blocs.append("\n".join(lignes))
    return [(None, "\n\n".join(blocs))]


def _pptx(donnees: bytes):
    from pptx import Presentation

    try:
        presentation = Presentation(io.BytesIO(donnees))
    except Exception:
        raise DocumentIllisible("Présentation illisible (seul le format .pptx est lu).") from None
    sortie = []
    for i, diapo in enumerate(presentation.slides, 1):
        parties = []
        for forme in diapo.shapes:
            if forme.has_text_frame and forme.text_frame.text.strip():
                parties.append(forme.text_frame.text.strip())
            if getattr(forme, "has_table", False) and forme.has_table:
                for ligne in forme.table.rows:
                    parties.append(" | ".join(c.text.strip() for c in ligne.cells))
        if diapo.has_notes_slide and diapo.notes_slide.notes_text_frame is not None:
            if notes := diapo.notes_slide.notes_text_frame.text.strip():
                parties.append(notes)
        sortie.append((i, "\n\n".join(parties)))
    return sortie


def _texte(donnees: bytes):
    return [(None, donnees.decode("utf-8", errors="ignore"))]


EXTRACTEURS = {".pdf": _pdf, ".docx": _docx, ".pptx": _pptx, ".txt": _texte, ".md": _texte}


# ------------------------------------------------------------------ 2. découpage
def _propre(texte: str) -> str:
    texte = texte.replace("\r", "").replace("\x00", "")
    texte = re.sub(r"[ \t]+", " ", texte)
    return re.sub(r"\n{3,}", "\n\n", texte).strip()


def decouper(texte: str, taille: int = BLOC, chevauchement: int = CHEVAUCHEMENT) -> list[str]:
    """Regroupe les paragraphes en blocs d'environ `taille` caractères, avec chevauchement."""
    unites = []
    for para in re.split(r"\n\s*\n", texte):
        para = para.strip()
        while len(para) > taille:  # paragraphe géant : coupé par phrases puis par fenêtres
            coupe = para.rfind(". ", 0, taille)
            coupe = coupe + 1 if coupe > taille // 2 else taille
            unites.append(para[:coupe].strip())
            para = para[coupe:].strip()
        if para:
            unites.append(para)
    blocs, actuel = [], ""
    for u in unites:
        if actuel and len(actuel) + 2 + len(u) > taille:
            blocs.append(actuel)
            actuel = actuel[-chevauchement:].lstrip() + "\n\n" + u if chevauchement else u
        else:
            actuel = f"{actuel}\n\n{u}" if actuel else u
    if actuel:
        blocs.append(actuel)
    return [b for b in blocs if len(b) >= MIN_CARACTERES]


def lire(nom: str, donnees: bytes) -> dict:
    """Un fichier importé -> {nom, format, date, pages, blocs:[{page, texte}]}. Lève DocumentIllisible."""
    ext = PurePath(nom).suffix.lower()
    if ext not in EXTRACTEURS:
        raise DocumentIllisible(
            "Format non pris en charge : PDF, Word (.docx), PowerPoint (.pptx) ou texte."
        )
    if len(donnees) > TAILLE_MAX:
        raise DocumentIllisible("Fichier trop gros (10 Mo au plus).")
    pages = EXTRACTEURS[ext](donnees)
    blocs = [{"page": p, "texte": b} for p, t in pages for b in decouper(_propre(t))][:MAX_BLOCS]
    if not blocs:
        raise DocumentIllisible("Aucun texte trouvé (document scanné en image ?).")
    return {
        "nom": PurePath(nom).name[:120],
        "format": FORMATS[ext],
        "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "pages": len(pages),
        "blocs": blocs,
    }


def ajouter(mem: dict, doc: dict) -> str:
    """Range le document dans le projet (remplace un document du même nom)."""
    docs = [d for d in mem.setdefault("documents", []) if d["nom"] != doc["nom"]]
    if len(docs) >= MAX_DOCUMENTS:
        raise DocumentIllisible(
            f"{MAX_DOCUMENTS} documents au plus par projet : retire-en un d'abord."
        )
    mem["documents"] = docs + [doc]
    return doc["nom"]


def retirer(mem: dict, nom: str) -> None:
    mem["documents"] = [d for d in mem.get("documents", []) if d["nom"] != nom]


# ------------------------------------------------------------------ 3. recherche (BM25 sur les blocs du projet)
def chercher(mem: dict, question: str, k: int = 2) -> list[Hit]:
    blocs = [(d, b) for d in mem.get("documents", []) for b in d["blocs"]]
    if not blocs:
        return []
    docs = [Counter(tokenize(b["texte"])) for _, b in blocs]
    n, moyenne = len(docs), sum(sum(d.values()) for d in docs) / len(docs)
    df = Counter(t for d in docs for t in d)
    # IDF « lissé » : sur un petit corpus, un mot présent partout garde un poids positif
    idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) + 0.2 for t, f in df.items()}
    termes = tokenize(question)
    uniques = set(termes)
    if not uniques:
        return []
    scores = []
    for i, d in enumerate(docs):
        norme = 1.5 * (0.25 + 0.75 * sum(d.values()) / moyenne)
        if sum(1 for t in uniques if t in d) < max(1, math.ceil(PART_MIN * len(uniques))):
            continue
        s = sum(idf[t] * d[t] * 2.5 / (d[t] + norme) for t in termes if t in d)
        if s > 0:
            scores.append((s, i))
    scores.sort(reverse=True)
    sortie = []
    for s, i in scores[:k]:
        doc, bloc = blocs[i]
        where = f", page {bloc['page']}" if bloc.get("page") else ""
        sortie.append(
            Hit(
                {
                    "titre": f"Document du projet : {doc['nom']}{where}",
                    "texte": bloc["texte"],
                    "source": f"projet/{doc['nom']}",
                    "type": "projet",
                    "liens": [],
                },
                round(s, 2),
            )
        )
    return sortie
