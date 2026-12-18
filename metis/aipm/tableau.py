"""Tableau de bord du projet : une case par agent, et l'export que l'étudiant emporte.

L'export est une page HTML autonome : on l'ouvre dans le navigateur et
« Imprimer → Enregistrer en PDF » donne le PDF (aucune bibliothèque à installer).
"""

from __future__ import annotations

import html
import re

from .memoire import CHAMPS, inactifs, taches_inactives

# Les missions du tableau de bord, dans l'ordre d'affichage. Chaque case est remplie par
# un sous-agent précis ; le Chef de projet lui confie la « mission » quand on lance l'équipe.
CASES = [
    {
        "cle": "cadrage",
        "lit": [],
        "agent": "Chef de projet",
        "sous_agent": "Cadrage",
        "icone": "🎯",
        "titre": "Cadrage",
        "mission": "Fais le cadrage de mon projet : objectif, périmètre (ce qu'on fait et ce qu'on "
        "ne fait pas), utilisateurs et critères de réussite.",
    },
    {
        "cle": "planning",
        "lit": ["cadrage", "mvp", "methode"],
        "agent": "Chef de projet",
        "sous_agent": "Planning et jalons",
        "icone": "🗓️",
        "titre": "Planning",
        "mission": "Fais le planning de mon projet en grandes étapes.",
    },
    {
        "cle": "methode",
        "lit": [],
        "agent": "Chef de projet",
        "sous_agent": "Méthode de travail",
        "icone": "🔁",
        "titre": "Méthode de travail",
        "mission": "Quelle méthode de travail et quelle organisation d'équipe recommandes-tu pour mon projet ?",
    },
    {
        "cle": "risques",
        "lit": ["faisabilite", "technologies"],
        "agent": "Chef de projet",
        "sous_agent": "Risques",
        "icone": "⚠️",
        "titre": "Risques",
        "mission": "Quels sont les principaux risques de mon projet et comment les réduire ?",
    },
    {
        "cle": "faisabilite",
        "lit": [],
        "agent": "Ingénieur technique",
        "sous_agent": "Faisabilité",
        "icone": "🛠️",
        "titre": "Faisabilité",
        "mission": "Mon projet est-il faisable avec notre équipe, notre durée et notre budget ?",
    },
    {
        "cle": "technologies",
        "lit": ["faisabilite"],
        "agent": "Ingénieur technique",
        "sous_agent": "Choix des technologies",
        "icone": "🧰",
        "titre": "Technologies recommandées",
        "mission": "Quelles technologies recommandes-tu pour chaque partie de mon projet ?",
    },
    {
        "cle": "mvp",
        "lit": ["technologies"],
        "agent": "Ingénieur technique",
        "sous_agent": "Prototype (MVP)",
        "icone": "🧪",
        "titre": "Prototype (MVP)",
        "mission": "Quel prototype minimum (MVP) faire en premier ?",
    },
    {
        "cle": "marche",
        "lit": [],
        "agent": "Marketing",
        "sous_agent": "Étude de marché",
        "icone": "📣",
        "titre": "Marché et clients",
        "mission": "Comment faire mon étude de marché pour vérifier que ma cible a vraiment ce besoin ?",
    },
    {
        "cle": "concurrence",
        "lit": ["marche"],
        "agent": "Marketing",
        "sous_agent": "Concurrence",
        "icone": "🥊",
        "titre": "Concurrents",
        "mission": "Qui sont mes concurrents et les alternatives, et comment me différencier ?",
    },
    {
        "cle": "pitch",
        "lit": ["marche", "concurrence"],
        "agent": "Marketing",
        "sous_agent": "Pitch",
        "icone": "🎤",
        "titre": "Pitch",
        "mission": "Écris le pitch de mon projet en quelques phrases, pour un jury.",
    },
    {
        "cle": "budget",
        "lit": ["technologies", "mvp"],
        "agent": "Comptable",
        "sous_agent": "Budget prévisionnel",
        "icone": "💶",
        "titre": "Budget",
        "mission": "Quel budget prévisionnel prévoir pour la première année ?",
    },
    {
        "cle": "financement",
        "lit": ["budget"],
        "agent": "Comptable",
        "sous_agent": "Financements",
        "icone": "🏦",
        "titre": "Financements",
        "mission": "Quelles aides et quels financements existent pour mon projet ?",
    },
    {
        "cle": "rentabilite",
        "lit": ["budget"],
        "agent": "Comptable",
        "sous_agent": "Rentabilité",
        "icone": "📈",
        "titre": "Rentabilité",
        "mission": "Comment calculer quand mon projet sera rentable (seuil de rentabilité) ?",
    },
    {
        "cle": "statut",
        "lit": ["budget"],
        "agent": "Juriste",
        "sous_agent": "Statut juridique",
        "icone": "⚖️",
        "titre": "Statut juridique",
        "mission": "Quel statut juridique choisir pour lancer mon projet ?",
    },
    {
        "cle": "propriete",
        "lit": ["technologies"],
        "agent": "Juriste",
        "sous_agent": "Propriété intellectuelle",
        "icone": "🔒",
        "titre": "Protéger l'idée",
        "mission": "Comment protéger mon idée, ma marque et mon code ?",
    },
    {
        "cle": "rgpd",
        "lit": ["technologies"],
        "agent": "Juriste",
        "sous_agent": "Contrats et RGPD",
        "icone": "📄",
        "titre": "RGPD et contrats",
        "mission": "Quelles règles RGPD et quels contrats prévoir pour mon projet ?",
    },
]
PAR_CLE = {c["cle"]: c for c in CASES}

# Les services du bureau : chacun a un sous-chef (l'agent) et ses sous-agents.
# Le service « Organisation » est celui du Chef de projet lui-même.
SERVICES = [
    ("Technique", "Ingénieur technique"),
    ("Organisation", "Chef de projet"),
    ("Marché", "Marketing"),
    ("Finances", "Comptable"),
    ("Juridique", "Juriste"),
]

# Ordre de travail quand on lance l'équipe : service par service, et dans un service une
# sous-tâche passe après celles qu'elle lit (« lit ») — le Comptable attend les choix techniques.
ORDRE = [
    "faisabilite",
    "technologies",
    "mvp",
    "cadrage",
    "methode",
    "planning",
    "risques",
    "marche",
    "concurrence",
    "pitch",
    "budget",
    "financement",
    "rentabilite",
    "statut",
    "propriete",
    "rgpd",
]
assert sorted(ORDRE) == sorted(c["cle"] for c in CASES)


def resume_case(case: dict, longueur: int = 320) -> str:
    """Le travail d'une case en une ligne courte (tableaux et markdown aplatis)."""
    texte = re.sub(r"\|?\s*:?-{2,}:?\s*\|?", " ", case["texte"])
    texte = re.sub(r"[|*#>`]+", " ", texte)
    texte = re.sub(r"\s+", " ", texte).strip()
    return texte[:longueur] + ("…" if len(texte) > longueur else "")


def travail_des_autres(memoire: dict, cle: str) -> tuple[str, list[str]]:
    """Ce qu'une mission doit lire du travail déjà fait (texte pour l'agent, titres lus)."""
    lus, morceaux = [], []
    for autre in PAR_CLE[cle]["lit"]:
        case = memoire["tableau"].get(autre)
        if case and tache_active(memoire, autre):
            info = PAR_CLE[autre]
            lus.append(f"{info['icone']} {info['titre']}")
            morceaux.append(f"[{info['titre']} – {info['agent']}] {resume_case(case)}")
    if not morceaux:
        return "", []
    return (
        "Travail déjà fait par tes collègues (tiens-en compte, sans le recopier) :\n"
        + "\n".join(morceaux)
    ), lus


def case_pour(agent: str, sous_agent: str) -> str | None:
    """La case du tableau qui correspond à une réponse (pour ranger aussi les réponses de la Discussion)."""
    return next(
        (c["cle"] for c in CASES if c["agent"] == agent and c["sous_agent"] == sous_agent), None
    )


def tache_active(memoire: dict, cle: str) -> bool:
    """Une sous-tâche travaille si son agent est actif et si elle n'a pas été coupée pour ce projet."""
    return (
        cle in PAR_CLE
        and PAR_CLE[cle]["agent"] not in inactifs(memoire)
        and cle not in taches_inactives(memoire)
    )


def cases_actives(memoire: dict) -> list[dict]:
    """Les sous-tâches actives pour ce projet (agent actif et sous-tâche non coupée)."""
    return [c for c in CASES if tache_active(memoire, c["cle"])]


def tableau_actif(memoire: dict) -> dict:
    """Le travail des sous-tâches actives (ce que lit la synthèse et ce qu'on exporte)."""
    return {cle: case for cle, case in memoire["tableau"].items() if tache_active(memoire, cle)}


def avancement(memoire: dict) -> tuple[int, int]:
    """(cases remplies, total) des agents actifs : la barre de progression du projet."""
    cases = cases_actives(memoire)
    return sum(c["cle"] in memoire["tableau"] for c in cases), len(cases)


def _markdown_simple(texte: str) -> str:
    """Markdown d'Hermes -> HTML simple (gras, listes, tableaux), assez pour un export lisible."""
    lignes, sortie, dans_table = texte.splitlines(), [], False
    for ligne in lignes:
        l = re.sub(r"&lt;br\s*/?&gt;", "<br>", html.escape(ligne.strip()), flags=re.IGNORECASE)
        l = re.sub(
            r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', l
        )  # liens officiels
        l = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", l)
        l = re.sub(r"\*(.+?)\*", r"<i>\1</i>", l)
        if l.startswith("|"):
            cellules = [c.strip() for c in l.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cellules if c):
                continue
            if not dans_table:
                sortie.append("<table>")
                dans_table = True
            sortie.append("<tr>" + "".join(f"<td>{c}</td>" for c in cellules) + "</tr>")
            continue
        if dans_table:
            sortie.append("</table>")
            dans_table = False
        if re.match(r"^([-*•]|\d+[.)])\s", l):
            sortie.append(f"<div class='puce'>{l}</div>")
        elif l:
            sortie.append(f"<p>{l}</p>")
    if dans_table:
        sortie.append("</table>")
    return "\n".join(sortie)


def export_pdf(memoire: dict) -> bytes | None:
    """Le plan en PDF, imprimé par Microsoft Edge (déjà installé sous Windows) en mode sans fenêtre.
    Renvoie None si Edge est introuvable : l'appli propose alors le fichier HTML (à imprimer en PDF)."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    edge = next(
        (
            c
            for c in (
                shutil.which("msedge"),
                shutil.which("chrome"),
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            )
            if c and Path(c).exists()
        ),
        None,
    )
    if not edge:
        return None
    with tempfile.TemporaryDirectory() as dossier:
        page, pdf = Path(dossier) / "plan.html", Path(dossier) / "plan.pdf"
        page.write_text(export_html(memoire), encoding="utf-8")
        try:
            subprocess.run(
                [
                    edge,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-pdf-header-footer",
                    f"--user-data-dir={Path(dossier) / 'profil'}",
                    f"--print-to-pdf={pdf}",
                    page.as_uri(),
                ],
                timeout=60,
                capture_output=True,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return pdf.read_bytes() if pdf.exists() and pdf.stat().st_size > 0 else None


def export_html(memoire: dict) -> str:
    p = memoire["projet"]
    nom = html.escape(p.get("nom", "Mon projet"))
    fiche = "".join(
        f"<tr><th>{html.escape(lib)}</th><td>{html.escape(p[cle])}</td></tr>"
        for cle, lib, _ in CHAMPS
        if p.get(cle)
    )
    cases = []
    for c in cases_actives(memoire):
        case = memoire["tableau"].get(c["cle"])
        if not case:
            cases.append(
                f"<section><h2>{c['icone']} {c['titre']}</h2><p class='vide'>Pas encore traité.</p></section>"
            )
            continue
        alerte = f"<p class='alerte'>⚠️ {html.escape(case['alerte'])}</p>" if case["alerte"] else ""
        sources = ", ".join(html.escape(s) for s in case["sources"])
        cases.append(
            f"<section><h2>{c['icone']} {c['titre']} <small>— {c['agent']}, {case['date']}</small></h2>"
            f"{_markdown_simple(case['texte'])}{alerte}"
            f"<p class='src'>Sources : {sources or 'aucune'}</p></section>"
        )
    synthese = (
        (
            f"<section class='synth'><h2>🧭 Synthèse et prochaines étapes</h2>"
            f"{_markdown_simple(memoire['synthese'])}</section>"
        )
        if memoire.get("synthese")
        else ""
    )
    if memoire.get("bilans"):
        synthese += (
            "<section><h2>Bilans des sous-chefs</h2>"
            + "".join(
                f"<h3>{html.escape(agent)}</h3>{_markdown_simple(texte)}"
                for agent, texte in memoire["bilans"].items()
                if agent not in inactifs(memoire)
            )
            + "</section>"
        )
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>{nom} – plan Marcus</title><style>
body{{font-family:Arial,sans-serif;max-width:820px;margin:32px auto;color:#0f172a;line-height:1.45}}
h1{{margin-bottom:0}} .sous{{color:#64748b;margin-top:4px}}
table{{border-collapse:collapse;width:100%;margin:8px 0}} th,td{{border:1px solid #cbd5e1;padding:5px 8px;text-align:left;vertical-align:top}}
th{{background:#eef2f7;width:30%}} section{{border-top:2px solid #e2e8f0;margin-top:18px;padding-top:6px;break-inside:avoid}}
h2 small{{font-weight:400;color:#64748b;font-size:.7em}} .alerte{{background:#fef9c3;padding:6px 8px;border-radius:6px}}
.src,.vide{{color:#64748b;font-size:.85em}} a{{color:#1d4ed8}}
@media print{{body{{margin:0;max-width:none}} section{{break-inside:avoid}}}} .puce{{margin:2px 0 2px 12px}} .synth{{background:#eff6ff;padding:8px 14px;border-radius:8px}}
</style></head><body>
<h1>{nom}</h1><p class="sous">Plan préparé avec Marcus, l'équipe d'agents IA · mis à jour le {memoire.get("maj", "")}</p>
<table>{fiche}</table>{synthese}{"".join(cases)}
<p class="src">Conseils générés par une IA locale (Hermes 3) à partir de fiches sourcées : à faire valider par ton tuteur ou un professionnel.</p>
</body></html>"""
