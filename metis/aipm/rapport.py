"""Rapport de projet en Word (.docx), avec python-docx : la technologie d'export de PMA_Project
(ayoubbelmaati, services/plan.py, export_docx), étendue à tout ce que Marcus sait du projet :
fiche, synthèse du Chef de projet, travail de chaque service, Gantt numéroté et registre des risques.

Le document est modifiable : l'équipe peut le reprendre pour son rapport ou son dossier de soutenance.
"""

from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from . import gestion
from .memoire import CHAMPS
from .tableau import CASES, SERVICES, tableau_actif

COULEURS_NIVEAU = {"Faible": "CDEBDB", "Modéré": "F6E3B8", "Critique": "F3CDD4"}
ACCENT = RGBColor(0x4A, 0x5F, 0xA8)


def _fond(cellule, couleur: str) -> None:
    props = cellule._tc.get_or_add_tcPr()
    ombre = OxmlElement("w:shd")
    ombre.set(qn("w:val"), "clear")
    ombre.set(qn("w:color"), "auto")
    ombre.set(qn("w:fill"), couleur)
    props.append(ombre)


def _runs(paragraphe, texte: str) -> None:
    """Texte avec **gras** et liens [titre](url) rendus lisibles (titre puis adresse)."""
    texte = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1 (\2)", texte)
    for i, morceau in enumerate(re.split(r"\*\*(.+?)\*\*", texte)):
        if morceau:
            paragraphe.add_run(morceau.replace("*", "")).bold = bool(i % 2)


def _markdown(doc: Document, texte: str) -> None:
    """Le markdown des agents en Word : titres, puces, listes numérotées, tableaux, paragraphes."""
    table_lignes: list[list[str]] = []

    def vider_table():
        if not table_lignes:
            return
        n = max(len(l) for l in table_lignes)
        t = doc.add_table(rows=0, cols=n)
        t.style = "Light Grid Accent 1"
        for k, l in enumerate(table_lignes):
            cells = t.add_row().cells
            for c, v in zip(cells, l + [""] * (n - len(l))):
                _runs(c.paragraphs[0], v)
                if k == 0:
                    for r in c.paragraphs[0].runs:
                        r.bold = True
        table_lignes.clear()

    for brut in texte.splitlines():
        l = brut.strip()
        if l.startswith("|"):
            cellules = [c.strip() for c in l.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cellules if c):
                table_lignes.append(cellules)
            continue
        vider_table()
        if not l:
            continue
        if m := re.match(r"^(#{1,4})\s+(.*)", l):
            doc.add_heading(m.group(2).replace("*", ""), level=min(4, len(m.group(1)) + 1))
        elif m := re.match(r"^[-*•]\s+(.*)", l):
            _runs(doc.add_paragraph(style="List Bullet"), m.group(1))
        elif m := re.match(r"^\d+[.)]\s+(.*)", l):
            _runs(doc.add_paragraph(style="List Number"), m.group(1))
        else:
            _runs(doc.add_paragraph(), l)
    vider_table()


def _tableau(doc: Document, entetes: list[str], lignes: list[list[str]]):
    t = doc.add_table(rows=1, cols=len(entetes))
    t.style = "Light Shading Accent 1"  # le style du Gantt numéroté de PMA_Project
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for c, v in zip(t.rows[0].cells, entetes):
        c.text = v
    for l in lignes:
        for c, v in zip(t.add_row().cells, l):
            c.text = str(v)
    return t


def export_docx(mem: dict) -> bytes:
    p = mem.get("projet", {})
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Calibri", Pt(11)

    doc.add_heading(p.get("nom") or "Plan de projet", 0)
    sous = doc.add_paragraph()
    r = sous.add_run(
        f"Rapport préparé avec Marcus le {datetime.now():%d/%m/%Y}. À relire et valider avec le tuteur."
    )
    r.italic, r.font.color.rgb = True, ACCENT

    doc.add_heading("Fiche du projet", 1)
    _tableau(doc, ["Élément", "Réponse"], [[lib, p[cle]] for cle, lib, _ in CHAMPS if p.get(cle)])

    if mem.get("synthese"):
        doc.add_heading("Synthèse du Chef de projet", 1)
        _markdown(doc, mem["synthese"])

    cases = tableau_actif(mem)
    for service, agent in SERVICES:
        faites = [c for c in CASES if c["agent"] == agent and c["cle"] in cases]
        if not faites:
            continue
        doc.add_heading(f"Service {service} ({agent})", 1)
        for c in faites:
            doc.add_heading(c["titre"], 2)
            _markdown(doc, cases[c["cle"]].get("texte", ""))

    taches = gestion.taches_valides(mem.get("gantt", []))
    if taches:
        doc.add_heading("Gantt numéroté", 1)
        av = gestion.avancement_gantt(mem["gantt"])
        doc.add_paragraph(
            f"{av['terminees']} tâche(s) terminée(s) sur {av['total']}, {av['en_cours']} en cours, "
            f"{len(av['retard'])} en retard."
        )
        _tableau(
            doc,
            ["N°", "Tâche", "Début", "Fin", "Durée", "Responsable", "Statut", "Jira"],
            [
                [
                    t["num"],
                    t["tache"],
                    f"{t['debut']:%d/%m/%Y}",
                    f"{t['fin']:%d/%m/%Y}",
                    f"{(t['fin'] - t['debut']).days + 1} j",
                    t.get("responsable") or "À définir",
                    t.get("statut") or "À faire",
                    t.get("jira") or "—",
                ]
                for t in taches
            ],
        )

    risques = gestion.risques_valides(mem.get("risques", []))
    if risques:
        doc.add_heading("Registre des risques", 1)
        doc.add_paragraph(
            "Probabilité et impact notés de 1 à 3 ; criticité = probabilité × impact "
            "(6 et plus : critique ; 3 à 5 : modéré)."
        )
        t = _tableau(
            doc,
            ["Risque", "Catégorie", "P", "I", "Criticité", "Statut", "Action préventive"],
            [
                [
                    r["titre"],
                    r["categorie"],
                    r["probabilite"],
                    r["impact"],
                    f"{r['score']} · {r['niveau']}",
                    r.get("statut", ""),
                    r.get("preventif", ""),
                ]
                for r in sorted(risques, key=lambda x: -x["score"])
            ],
        )
        for ligne, r in zip(t.rows[1:], sorted(risques, key=lambda x: -x["score"])):
            _fond(ligne.cells[4], COULEURS_NIVEAU.get(r["niveau"], "FFFFFF"))

    if mem.get("faits"):
        doc.add_heading("Décisions retenues", 1)
        for f in mem["faits"]:
            doc.add_paragraph(f, style="List Bullet")

    sortie = BytesIO()
    doc.save(sortie)
    return sortie.getvalue()
