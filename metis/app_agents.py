"""Interface de Marcus : une équipe d'agents IA qui aide un étudiant ingénieur à lancer son projet.

Lancer : streamlit run app_agents.py

Cinq pages, dans l'ordre du parcours :
- Accueil : ce que fait Marcus, en 3 étapes, et les 5 agents de l'équipe.
- 1. Mon projet : Marcus retient le projet (mémoire) et tous les agents s'en servent.
- 2. Le bureau : le Chef de projet confie chaque service à un sous-chef (Ingénieur, Marketing,
  Comptable, Juriste), qui répartit les sous-tâches entre ses sous-agents et remet un bilan ;
  le Chef écrit la synthèse. Tout se voit en direct.
- Plan du projet : le résultat, rangé par service. Export à imprimer en PDF.
- 3. Questions : on pose une question, le bon agent répond pour CE projet.
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
import time
from datetime import date
from pathlib import Path

import streamlit as st
from aipm import (
    agenda,
    comptes,
    config,
    description,
    documents,
    equipe,
    fiabilite,
    gestion,
    jira,
    langue,
    memoire,
    rapport,
    skills,
    slack,
)
from aipm.agents.chef_projet import (
    agents_disponibles,
    aiguiller,
    bilan_service,
    missions,
    reponse_hors_sujet,
    synthese,
)
from aipm.feedback import save_feedback
from aipm.llm import HermesIndisponible, modeles_installes, prechauffer
from aipm.outils import calculer
from aipm.tableau import (
    CASES,
    PAR_CLE,
    SERVICES,
    avancement,
    case_pour,
    cases_actives,
    export_html,
    export_pdf,
    tableau_actif,
    tache_active,
    travail_des_autres,
)

LOGOS = Path(__file__).parent / "assets"
PREFERENCES = Path(__file__).parent / "data" / "preferences.json"


def preferences() -> dict:
    """Choix gardés pour les prochaines ouvertures : thème et langue (data/preferences.json)."""
    try:
        return json.loads(PREFERENCES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def garder_preference(cle: str, valeur: str) -> None:
    PREFERENCES.parent.mkdir(parents=True, exist_ok=True)
    PREFERENCES.write_text(
        json.dumps({**preferences(), cle: valeur}, ensure_ascii=False), encoding="utf-8"
    )


# Langue : français ou anglais (aipm/langue.py traduit tout ce que Streamlit affiche)
langue.installer(st)
if st.session_state.get("langue") not in langue.LANGUES:
    st.session_state.langue = preferences().get("langue", "fr")
langue.choisir(st.session_state.langue)
_ = langue.traduire
st.set_page_config(
    page_title=_("Marcus – l'équipe d'agents"),
    page_icon=str(LOGOS / "logo_icone.svg"),
    layout="wide",
)

# Chaque agent a des initiales et une couleur : on voit tout de suite qui parle, sans emoji.
STYLE = {
    "Chef de projet": ("CP", "#7aa2ff"),
    "Ingénieur technique": ("IT", "#38bdf8"),
    "Marketing": ("MK", "#f472b6"),
    "Comptable": ("CO", "#34d399"),
    "Juriste": ("JU", "#c4a5ff"),
    "Équipe Marcus": ("Mê", "#94a3b8"),
}
ROLES = {
    "Chef de projet": "Chef d'orchestre : lit ta demande, confie les missions et rassemble le travail "
    "en prochaines étapes.",
    "Ingénieur technique": "Vérifie la faisabilité, choisit les technologies et définit le prototype.",
    "Marketing": "Étudie le marché, la cible et les concurrents, prépare le pitch.",
    "Comptable": "Estime le budget, cherche des financements, calcule la rentabilité.",
    "Juriste": "Choisit le statut, protège l'idée, vérifie le RGPD et les contrats.",
}
# Les onglets du plan : un domaine = un agent
DOMAINES = [
    ("Organisation", "Chef de projet"),
    ("Technique", "Ingénieur technique"),
    ("Marché", "Marketing"),
    ("Finances", "Comptable"),
    ("Juridique", "Juriste"),
]

QUESTIONS = {
    "Chef de projet": "Comment faire le planning de mon projet sur 3 mois ?",
    "Ingénieur technique": "Est-ce faisable de faire une appli mobile de covoiturage à 4 étudiants en 3 mois ?",
    "Marketing": "Comment savoir si des clients veulent vraiment mon produit ?",
    "Comptable": "Combien coûte une appli la première année ?",
    "Juriste": "Quel statut juridique choisir pour lancer ma petite entreprise ?",
}
QUESTIONS_PROJET = {
    "Chef de projet": "Quels risques peuvent faire échouer {nom} ?",
    "Ingénieur technique": "Quelles technologies choisir pour {nom} ?",
    "Marketing": "Qui sont les concurrents de {nom} ?",
    "Comptable": "Comment financer {nom} ?",
    "Juriste": "Comment protéger l'idée de {nom} ?",
}

# ------------------------------------------------------------------ thèmes de couleur
# Chaque thème règle les couleurs de Streamlit (fond, texte, boutons) et celles de nos propres
# blocs (variables CSS --aipm-…). Le choix est gardé dans data/preferences.json.
# Couleurs des agents : même clarté et même saturation pour les 5, pour qu'aucune ne crie plus fort
# que les autres. Tons pastel sur fond sombre, tons moyens et un peu grisés sur fond clair.
_AGENTS_SOMBRE = {
    "Chef de projet": "#8fadeb",
    "Ingénieur technique": "#73bcd6",
    "Marketing": "#e39ab9",
    "Comptable": "#7cc6a2",
    "Juriste": "#b6a4e6",
    "Équipe Marcus": "#9aa3b2",
}
_AGENTS_CLAIR = {
    "Chef de projet": "#3f62c2",
    "Ingénieur technique": "#23799c",
    "Marketing": "#b04a78",
    "Comptable": "#2f7e5d",
    "Juriste": "#7155bd",
    "Équipe Marcus": "#667085",
}


def _theme(
    detail,
    logo,
    agents,
    base,
    *,
    fond,
    carte,
    barre,
    texte,
    accent,
    accent2,
    bord,
    muted,
    texte2,
    sur_accent,
    halo1,
    halo2,
    ok,
    led,
    eteint,
    survol,
    ombre,
):
    """Un thème complet à partir d'une palette : couleurs Streamlit + variables CSS --aipm-…"""
    sombre = base == "dark"
    return {
        "detail": detail,
        "logo": logo,
        "agents": agents,
        "streamlit": {
            "base": base,
            "primaryColor": accent,
            "backgroundColor": fond,
            "secondaryBackgroundColor": carte,
            "textColor": texte,
            "borderColor": bord,
            "linkColor": accent,
            "sidebar.backgroundColor": barre,
            "sidebar.secondaryBackgroundColor": carte,
            "sidebar.borderColor": bord,
        },
        "css": {
            "muted": muted,
            "texte2": texte2,
            "bord": bord,
            "carte": carte,
            "survol": survol,
            "accent": accent,
            "salle": barre,
            "bord2": bord,
            "bureau": carte,
            "led": led,
            "eteint": eteint,
            "reunion": texte2,
            "ok": ok,
            "fort": texte,
            "sur-accent": sur_accent,
            "grad": f"linear-gradient(135deg, {accent} 0%, {accent2} 100%)",
            "fond": (
                f"radial-gradient(1100px 520px at 12% -8%, {halo1}, transparent 60%), "
                f"radial-gradient(900px 480px at 100% 0%, {halo2}, transparent 55%)"
            ),
            "entete": fond + ("cc" if sombre else "d9"),
            "ombre": ombre,
        },
    }


# Charte « Lumière » du frontend AIPM-ECE (frontend/app/globals.css du dépôt AIPM-ECE/AIPM) :
# jour = blanc et gris très doux, nuit = graphite profond ; un seul bleu pour les actions et les sources.
THEMES = {
    "Sombre": _theme(
        "Graphite et bleu (charte AIPM)",
        "logo.svg",
        _AGENTS_SOMBRE,
        "dark",
        fond="#141416",
        carte="#1b1b1e",
        barre="#0f0f11",
        texte="#ededed",
        accent="#7aa2ff",
        accent2="#7aa2ff",
        bord="#2a2a2e",
        muted="#9a9aa0",
        texte2="#cfcfd2",
        sur_accent="#0f1424",
        halo1="transparent",
        halo2="transparent",
        ok="#5fd4a4",
        led="#3a3a40",
        eteint="#76767c",
        survol="#212125",
        ombre="0 1px 2px rgba(0,0,0,.3), 0 10px 30px rgba(0,0,0,.35)",
    ),
    "Clair": _theme(
        "Blanc et bleu (charte AIPM)",
        "logo_clair.svg",
        _AGENTS_CLAIR,
        "light",
        fond="#ffffff",
        carte="#ffffff",
        barre="#f8f8f7",
        texte="#1d1d1b",
        accent="#2f6bff",
        accent2="#2f6bff",
        bord="#e6e6e3",
        muted="#6f6f6a",
        texte2="#3c3c39",
        sur_accent="#ffffff",
        halo1="transparent",
        halo2="transparent",
        ok="#1a7f5a",
        led="#d9d9d5",
        eteint="#9a9a94",
        survol="#efefed",
        ombre="0 1px 2px rgba(0,0,0,.04), 0 8px 28px rgba(0,0,0,.06)",
    ),
}
CLAIRS = {
    "Clair",
    "Crème",
    "Contraste",
}  # anciens thèmes clairs enregistrés : ils deviennent « Clair »


def theme_enregistre() -> str:
    nom = preferences().get("theme", "Sombre")
    return nom if nom in THEMES else ("Clair" if nom in CLAIRS else "Sombre")


def basculer_theme() -> None:
    """Bouton soleil / lune : passe du mode sombre au mode clair, gardé pour les prochaines ouvertures."""
    st.session_state.theme = "Clair" if st.session_state.theme == "Sombre" else "Sombre"
    garder_preference("theme", st.session_state.theme)


if st.session_state.get("theme") not in THEMES:
    st.session_state.theme = theme_enregistre()
THEME = THEMES[st.session_state.theme]
# Streamlit envoie ses couleurs à la page au début de chaque exécution : si elles ont changé,
# on relance une fois pour que la page les reçoive.
_a_changer = {k: v for k, v in THEME["streamlit"].items() if st.get_option(f"theme.{k}") != v}
for _cle, _valeur in _a_changer.items():
    st._config.set_option(f"theme.{_cle}", _valeur)
if _a_changer:
    st.rerun()
for _agent, _couleur in THEME["agents"].items():
    STYLE[_agent] = (STYLE[_agent][0], _couleur)

st.markdown(
    "<style>:root {" + "".join(f"--aipm-{k}:{v};" for k, v in THEME["css"].items()) + "}</style>",
    unsafe_allow_html=True,
)
st.markdown(
    """
<style>
/* Polices de la charte AIPM (Inter, sinon celle du système : rien n'est téléchargé) */
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button, .stApp td, .stApp th {
    font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .aipm-pres b, .aipm-pas b {
    font-family: "Inter Tight", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
    letter-spacing: -.02em;}
.stApp {font-size: 15.5px;}
.block-container {padding-top: 3.4rem; max-width: 1040px;}
.aipm-muted {color:var(--aipm-muted); font-size:.9rem;}
.aipm-etape {color:var(--aipm-muted); font-size:.8rem; text-transform:uppercase; letter-spacing:.08em; margin-bottom:-.4rem;}
.aipm-badge {display:inline-flex; align-items:center; gap:.45rem; font-size:.85rem; font-weight:600;}
.aipm-pt {width:.55rem; height:.55rem; border-radius:50%; display:inline-block;}
.aipm-sous {color:var(--aipm-muted); font-weight:400;}
.aipm-avatar {width:2.6rem; height:2.6rem; min-width:2.6rem; border-radius:50%; display:flex; align-items:center;
              justify-content:center; font-weight:700; font-size:.9rem; border:1.5px solid;}
.aipm-agent {display:flex; gap:.8rem; align-items:flex-start;}
.aipm-nom {font-weight:600; font-size:1rem; margin-bottom:.1rem;}
.aipm-role {font-size:.86rem; color:var(--aipm-texte2); line-height:1.35;}
.aipm-tags {margin:.55rem 0 .2rem;}
.aipm-tag {display:inline-block; border:1px solid var(--aipm-bord); border-radius:6px; padding:.05rem .45rem;
           margin:.1rem .25rem .1rem 0; font-size:.76rem; color:var(--aipm-texte2);}
.aipm-pas {border:1px solid var(--aipm-bord); border-radius:10px; padding:.8rem 1rem; height:100%; background:var(--aipm-carte);}
.aipm-pas b {display:block; margin-bottom:.2rem;}
[class*="st-key-pas_"] {position:relative; height:100%;}
[class*="st-key-pas_"] .stElementContainer:has([data-testid="stPageLink"]) {position:absolute; inset:0 0 -1rem 0; z-index:2;
    margin:0; width:100% !important; height:calc(100% + 1rem) !important;}
[class*="st-key-pas_"] [data-testid="stPageLink"], [class*="st-key-pas_"] [data-testid="stPageLink"] div,
[class*="st-key-pas_"] [data-testid="stPageLink"] a {width:100% !important; height:100% !important; max-width:none;
    opacity:0; padding:0; margin:0;}
[class*="st-key-pas_"] .aipm-pas {transition:border-color .15s, background .15s, transform .15s;}
[class*="st-key-pas_"]:hover .aipm-pas {border-color:var(--aipm-accent); background:var(--aipm-survol); transform:translateY(-2px);}
.aipm-aller {display:block; margin-top:.5rem; font-size:.8rem; font-weight:600; color:var(--aipm-accent); opacity:.65;}
[class*="st-key-pas_"]:hover .aipm-aller {opacity:1;}
.aipm-pas.ferme {opacity:.55;}
[class*="st-key-pas_"]:hover .aipm-pas.ferme {transform:none; border-color:var(--aipm-bord); background:var(--aipm-carte);}
/* Accueil : bandeau et grande zone de question */
.st-key-bandeau_carte {background: color-mix(in srgb, var(--aipm-accent) 13%, var(--aipm-carte));
    border: 1px solid color-mix(in srgb, var(--aipm-accent) 35%, var(--aipm-bord)); border-radius: 20px;
    padding: 1.4rem 2rem 1.3rem; margin-bottom: 1.4rem;}
.aipm-etincelle {font-family:"Material Symbols Rounded"; font-size:2.1rem; color:var(--aipm-accent);}
.aipm-bandeau-titre {margin:.1rem 0 .4rem; font-size:1.7rem; font-weight:700; padding:0;}
.aipm-bandeau-texte {color:var(--aipm-texte2); font-size:1.02rem; line-height:1.6; max-width:46rem; margin:0;}
.st-key-bandeau_action a {background:var(--aipm-accent); border-radius:999px; padding:.45rem 1.1rem; justify-content:center;}
.st-key-bandeau_action a p, .st-key-bandeau_action a span {color:var(--aipm-sur-accent) !important; font-weight:600;}
.st-key-acc_question {background: var(--aipm-carte); border: 1px solid var(--aipm-bord); border-radius: 20px;
    min-height: 21rem; justify-content: flex-end; padding: 2rem clamp(1rem, 6vw, 4.5rem) 2.2rem; margin-bottom: 1.6rem;}
.aipm-question-titre {text-align:center; font-size:2rem; font-weight:700; margin:0 0 1.1rem; padding:0;}
.st-key-question_boite {border:1px solid var(--aipm-bord); border-radius:16px; background:var(--aipm-fond);
    padding:.5rem .8rem .55rem; gap:.2rem;}
.st-key-question_boite [data-testid="stTextInputRootElement"] {border:none; background:transparent;}
.st-key-question_boite input {font-size:1.05rem; background:transparent;}
.st-key-question_boite button[data-testid="stBaseButton-primary"] {border-radius:999px; width:2.7rem; height:2.7rem;
    padding:0; min-height:0;}
.st-key-question_boite .stColumn:last-child {display:flex; justify-content:flex-end;}
/* Barre de gauche façon PMI Infinity : toutes les lignes ont la même forme (liens et boutons) */
.st-key-sb_actions, .st-key-sb_menu, .st-key-sb_outils, .st-key-sb_recents {gap:2px !important;}
.st-key-sb_actions [data-testid="stPageLink"], .st-key-sb_menu [data-testid="stPageLink"],
[data-testid="stSidebar"] .st-key-sb_menu [data-testid="stElementContainer"] {margin:0 !important;}
.st-key-sb_actions button, .st-key-sb_menu button, .st-key-sb_outils button,
.st-key-sb_menu a[data-testid="stPageLink-NavLink"], [class*="st-key-sb_recent_"] button[kind="tertiary"] {
    display:flex; justify-content:flex-start !important; align-items:center; width:100%; min-height:2.1rem;
    padding:.3rem .65rem !important; margin:0; border-radius:8px; border:none; text-align:left;}
.st-key-sb_actions button > div, .st-key-sb_menu button > div, .st-key-sb_outils button > div,
[class*="st-key-sb_recent_"] button[kind="tertiary"] > div {justify-content:flex-start; width:100%; min-width:0;}
.st-key-sb_actions button > div > span, .st-key-sb_menu button > div > span, .st-key-sb_outils button > div > span,
[class*="st-key-sb_recent_"] button[kind="tertiary"] > div > span {gap:.7rem; min-width:0;}
.st-key-sb_menu a[data-testid="stPageLink-NavLink"] > span:first-child {margin-right:.7rem;}
[data-testid="stSidebar"] [data-testid="stIconMaterial"] {font-size:1.2rem;}
.st-key-sb_actions p, .st-key-sb_menu p, .st-key-sb_outils p, [class*="st-key-sb_recent_"] p {
    font-size:.93rem !important; line-height:1.3; margin:0;}
.st-key-sb_actions p, .st-key-sb_actions [data-testid="stIconMaterial"] {color:var(--aipm-accent) !important; font-weight:600;}
.st-key-sb_menu p, .st-key-sb_outils p {color:var(--aipm-fort); font-weight:500;}
.st-key-sb_actions button:hover, .st-key-sb_menu button:hover, .st-key-sb_outils button:hover,
.st-key-sb_menu a[data-testid="stPageLink-NavLink"]:hover, [class*="st-key-sb_recent_"]:hover {background:var(--aipm-survol);}
.st-key-sb_actions {padding-bottom:.5rem; border-bottom:1px solid var(--aipm-bord);}
[class*="st-key-sb_recent_"] {border-radius:8px; padding-right:.2rem;}
[class*="st-key-sb_recent_"] button[kind="tertiary"] p {white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.st-key-sb_recent_actif {background:color-mix(in srgb, var(--aipm-accent) 16%, transparent);}
.st-key-sb_recent_actif button[kind="tertiary"]:disabled {opacity:1; cursor:default;}
.st-key-sb_recent_actif button[kind="tertiary"]:disabled p {color:var(--aipm-fort) !important;}
[class*="st-key-sb_recent_"] [data-testid="stPopover"] button, .st-key-sb_compte [data-testid="stPopover"] button
    {border:none; background:transparent; padding:.2rem; min-height:auto;}
/* Barre remontée : moins de vide au-dessus du logo et en bas, le compte reste visible */
[data-testid="stSidebarHeader"] {height:2.4rem !important; min-height:0 !important; padding:.3rem .6rem 0 !important;
    margin-bottom:0 !important;}
[data-testid="stSidebarUserContent"] {padding-top:0 !important; padding-bottom:.4rem !important; margin-top:-.4rem;}
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {min-height:calc(100vh - 2.9rem); gap:.55rem;}
[data-testid="stLayoutWrapper"]:has(> .st-key-sb_compte) {margin-top:auto; position:sticky; bottom:0; z-index:5;}
.st-key-sb_compte {padding:.55rem 0 .35rem; background:var(--aipm-barre, var(--secondary-background-color));
    border-top:1px solid var(--aipm-bord);}
.aipm-compte {line-height:1.25;} .aipm-compte b {display:block; font-size:.93rem;}
.aipm-compte span {font-size:.78rem; color:var(--aipm-muted);}
.aipm-raison {display:flex; gap:.7rem; align-items:flex-start; padding:.65rem 0; border-top:1px solid var(--aipm-bord);
    line-height:1.5;}
.aipm-raison .material-symbols-rounded {font-family:"Material Symbols Rounded"; font-size:1.4rem; margin-top:.1rem;}
/* Plan en lecture rapide */
.aipm-actions {display:grid; grid-template-columns:repeat(auto-fit, minmax(10.5rem, 1fr)); gap:.7rem; margin:.3rem 0 1.2rem;}
.aipm-action {display:flex; gap:.6rem; align-items:flex-start; border:1px solid var(--aipm-bord); border-top:4px solid var(--c);
    background:color-mix(in srgb, var(--c) 7%, var(--aipm-carte));
    border-radius:12px; padding:.7rem .8rem; font-size:.9rem; line-height:1.4;}
.aipm-action small {color:var(--aipm-muted);}
.aipm-num {flex:none; width:1.6rem; height:1.6rem; border-radius:50%; background:var(--c); color:var(--aipm-sur-accent) !important;
    display:grid; place-items:center; font-weight:700; font-size:.85rem;}
.aipm-tuiles {display:grid; grid-template-columns:repeat(auto-fit, minmax(12rem, 1fr)); gap:.7rem; margin:.4rem 0 1rem;}
.aipm-tuile {display:flex; flex-direction:column; gap:.25rem; border-radius:12px; padding:.75rem .9rem; font-size:.9rem;
    line-height:1.45; background:color-mix(in srgb, var(--c) 10%, var(--aipm-carte)); border:1px solid var(--aipm-bord);
    border-left:4px solid var(--c);}
.aipm-tuile .material-symbols-rounded {color:var(--c) !important;}
.aipm-tuile .material-symbols-rounded, .aipm-case-titre .material-symbols-rounded, .aipm-exemple .material-symbols-rounded {
    font-family:"Material Symbols Rounded"; font-size:1.35rem; color:var(--aipm-accent);}
.aipm-case-titre {display:flex; align-items:center; gap:.55rem; font-size:1.02rem;}
.aipm-case-titre .material-symbols-rounded {color:var(--c) !important; background:color-mix(in srgb, var(--c) 16%, transparent);
    border-radius:10px; padding:.3rem;}
.aipm-points {margin:.2rem 0 .4rem 1.1rem; padding:0; font-size:.92rem; line-height:1.5;}
.aipm-points li {margin:.15rem 0;}
.aipm-exemple {display:flex; gap:.5rem; align-items:flex-start; font-size:.88rem; border-left:3px solid var(--aipm-accent);
    padding:.4rem .7rem; margin:.3rem 0; background:color-mix(in srgb, var(--aipm-accent) 6%, transparent); border-radius:0 8px 8px 0;}
[class*="st-key-case_"] table {font-size:.82rem;}
/* Pied de page */
/* Pied de page fixe : il reste en bas de l'écran pendant le défilement */
[data-testid="stLayoutWrapper"]:has(> .st-key-pied), [data-testid="stElementContainer"]:has(> .st-key-pied) {
    position:sticky; bottom:0; z-index:50; margin-top:2.5rem;}
.st-key-pied {border-top:1px solid var(--aipm-bord); padding:.35rem 0 .45rem;
    background:color-mix(in srgb, var(--aipm-fond, var(--background-color)) 94%, transparent); backdrop-filter:blur(6px);
    box-shadow:0 -6px 18px -14px rgba(0,0,0,.35);}
.st-key-pied [data-testid="stColumn"] {min-width:0;}
.st-key-pied_liens {flex-wrap:wrap !important; column-gap:.9rem !important; row-gap:0 !important;}
@media (max-width: 1100px) {
    .st-key-pied [data-testid="stElementContainer"]:has(.aipm-pied-droite), .aipm-marcus b {display:none;}
    .aipm-marcus img {width:34px; height:34px;}
}
.aipm-marcus {display:flex; align-items:center; gap:.4rem; white-space:nowrap;}
.aipm-marcus img {width:44px; height:44px; transition:transform .25s;}
.aipm-marcus img:hover {transform:rotate(-8deg) scale(1.1);}
.aipm-marcus b {font-size:.95rem; color:var(--aipm-fort); font-family:"Inter Tight", Inter, system-ui, sans-serif;}
.aipm-pied-droite {font-size:.76rem !important; white-space:nowrap; line-height:1.4 !important;} .aipm-pied-droite span {font-size:.72rem;}
[data-testid="stMainBlockContainer"] {padding-bottom:0 !important;}
.st-key-pied button {white-space:nowrap; padding:0 .2rem; min-height:auto;}
.st-key-pied button p {font-size:.82rem; color:var(--aipm-texte2);}
.st-key-pied button:hover p {color:var(--aipm-accent);}
.aipm-pied-droite {text-align:right; font-size:.85rem; color:var(--aipm-texte2); line-height:1.5;}
.aipm-pied-droite span {color:var(--aipm-muted); font-size:.8rem;}
.aipm-legende {display:flex; align-items:center; gap:.5rem; font-size:.85rem; color:var(--aipm-muted); margin:-.4rem 0 1rem;}
.aipm-legende span {display:inline-block; width:1.6rem; height:.8rem; border-radius:4px;}
.aipm-legende .pointille {border-left:2px dashed #e39ab9; width:.1rem; height:1rem; margin-left:1rem; border-radius:0;}
/* Bandeaux illustrés des pages */
.aipm-ill {display:flex; align-items:center; gap:1.1rem; margin:.2rem 0 1rem; padding:.75rem 1.1rem; border-radius:16px;
    background:linear-gradient(110deg, color-mix(in srgb, var(--c) 18%, var(--aipm-carte)), var(--aipm-carte) 70%);
    border:1px solid color-mix(in srgb, var(--c) 30%, var(--aipm-bord));}
.aipm-ill p {margin:0; font-size:1.02rem; font-weight:500; color:var(--aipm-fort);}
.aipm-ill-dessin {position:relative; flex:none; width:5.2rem; height:3.6rem;}
.aipm-ill-rond {position:absolute; left:.4rem; top:.1rem; width:3.4rem; height:3.4rem; border-radius:50%;
    background:color-mix(in srgb, var(--c) 30%, transparent);}
.aipm-ill-rond.b {left:2.9rem; top:1.9rem; width:1.5rem; height:1.5rem; background:color-mix(in srgb, var(--c) 55%, transparent);}
.aipm-ill .material-symbols-rounded {font-family:"Material Symbols Rounded"; position:absolute; line-height:1;}
.aipm-ill-grand {left:1.05rem; top:.75rem; font-size:2.1rem; color:var(--c);}
.aipm-ill-petit {font-size:.95rem; color:var(--c); opacity:.8; left:calc(3.5rem + var(--i) * .2rem);
    top:calc(var(--i) * .85rem - .1rem);}
/* Équipe */
.aipm-membres, .aipm-semaine {display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:.7rem; margin:.3rem 0 .8rem;}
.aipm-membre {display:flex; gap:.7rem; padding:.8rem; border-radius:14px; border:1px solid var(--aipm-bord);
    border-left:5px solid var(--c); background:color-mix(in srgb, var(--c) 8%, var(--aipm-carte));}
.aipm-membre > .material-symbols-rounded {font-family:"Material Symbols Rounded"; font-size:1.5rem; color:var(--c);
    background:color-mix(in srgb, var(--c) 18%, transparent); border-radius:12px; padding:.35rem; height:fit-content;}
.aipm-membre small, .aipm-semaine small {color:var(--aipm-muted);}
.aipm-tags {display:flex; flex-wrap:wrap; gap:.25rem; margin-top:.35rem;}
.aipm-tags span {font-size:.72rem; padding:.05rem .45rem; border-radius:99px; background:color-mix(in srgb, var(--c) 16%, transparent);}
.aipm-semaine > div {padding:.7rem .9rem; border-radius:14px; border:1px solid var(--aipm-bord); border-top:4px solid var(--c);
    background:var(--aipm-carte); display:flex; flex-direction:column;}
.aipm-semaine ul {margin:.35rem 0 0; padding-left:1.1rem; font-size:.88rem;}
.aipm-pres-grille {display:grid; grid-template-columns:repeat(auto-fit, minmax(11rem, 1fr)); gap:1rem; margin:.2rem 0 1.2rem;}
.aipm-services {grid-template-columns:repeat(auto-fit, minmax(14rem, 1fr));}
.aipm-pres {border:1px solid var(--aipm-bord); border-radius:12px; padding:.9rem 1rem; background:var(--aipm-carte);}
.aipm-pas {min-height:10rem;}
.aipm-pres b {display:block; margin:.3rem 0 .3rem; font-size:1.02rem;}
.aipm-pres .aipm-muted {font-size:.9rem; line-height:1.45;}
.aipm-pres .material-symbols-rounded {font-family:"Material Symbols Rounded"; font-size:1.7rem; line-height:1;
  color:var(--aipm-accent);}
.aipm-verdict {border:1px solid var(--c); border-left:6px solid var(--c); border-radius:12px; padding:.9rem 1.2rem;
  background:var(--aipm-carte); margin:.4rem 0 1rem;}
.aipm-verdict span {display:block; font-size:.78rem; letter-spacing:.06em; text-transform:uppercase; color:var(--aipm-muted);}
.aipm-verdict b {font-size:1.5rem; color:var(--c);}
/* Menu latéral : les étapes pas encore ouvertes restent grisées */
.st-key-sb_menu [data-testid="stPageLink"] a {border-radius:8px; padding:.2rem .5rem;}
/* Assistant flottant en bas à droite, sur toutes les pages */
.st-key-chatbot_bouton {position:fixed; bottom:5.2rem; right:1.6rem; z-index:999990; width:auto !important;}
.st-key-chatbot_bouton button {border-radius:999px; padding:.55rem 1.15rem; box-shadow:0 6px 22px rgba(0,0,0,.28);}
.st-key-chatbot_panneau {position:fixed; bottom:4.6rem; right:1.6rem; z-index:999989;
  width:min(470px, calc(100vw - 2rem)) !important; max-height:calc(100vh - 7rem); overflow-y:auto;
  background:var(--aipm-carte); border:1px solid var(--aipm-bord); border-radius:16px; padding:.9rem 1rem 1rem;
  box-shadow:0 14px 44px rgba(0,0,0,.35);}
.st-key-chatbot_panneau [data-testid="stChatMessage"] {padding:.5rem .4rem;}
.aipm-num {color:var(--aipm-accent); font-weight:700; font-size:.8rem; letter-spacing:.06em;}
.aipm-journal {font-size:.84rem; color:var(--aipm-texte2); margin:.15rem 0;}
div[data-testid="stButton"] button p {text-align:left;}
.aipm-sb-titre {font-size:.7rem; letter-spacing:.09em; text-transform:uppercase; color:var(--aipm-muted); margin:.5rem 0 .2rem .65rem; font-weight:600;}
.aipm-sb-etat {display:flex; align-items:center; gap:.4rem; font-size:.74rem; color:var(--aipm-muted); margin:-.55rem 0 .45rem .2rem;}
.aipm-sb-petits {gap:.18rem; flex-wrap:wrap; margin-top:-.35rem;}
.aipm-sb-petits span {margin-left:.3rem;}
.aipm-hibou-petit {transition:transform .2s;}
.aipm-hibou-petit:hover {transform:translateY(-3px) scale(1.25);}
.aipm-sb-hibou img {display:block; transition:transform .3s;}
.aipm-sb-hibou:hover img {transform:rotate(-10deg) scale(1.1);}
.aipm-hibou-petit.coupee {filter:grayscale(1);}
.aipm-sb-sous {display:flex; align-items:center; gap:.5rem; font-size:.85rem; margin:.2rem 0;}
.aipm-sb-sous span:nth-child(2) {flex:1;}
.aipm-badge > span:nth-child(2) {white-space:nowrap;}
.aipm-badge {align-items:baseline;}
/* --- finitions des thèmes : halo de fond, bandeau translucide, cartes, boutons */
.stApp {background-image: var(--aipm-fond); background-attachment: fixed;}
header[data-testid="stHeader"] {background: var(--aipm-entete); backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px); border-bottom: 1px solid var(--aipm-bord);}
section[data-testid="stSidebar"] {border-right: 1px solid var(--aipm-bord);}
.block-container h1 {color: var(--aipm-fort); font-weight: 800; padding-bottom: .1rem;}
div[data-testid="stVerticalBlockBorderWrapper"], .aipm-pas {box-shadow: var(--aipm-ombre);}
div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div > [data-testid="stVerticalBlock"]) {background: var(--aipm-carte);}
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
    background: var(--aipm-accent); color: var(--aipm-sur-accent); border: none; font-weight: 600;
    border-radius: 10px; box-shadow: none; transition: background .15s, filter .15s;}
button[data-testid="stBaseButton-primary"] p, button[data-testid="stBaseButton-primaryFormSubmit"] p {color: var(--aipm-sur-accent);}
button[data-testid="stBaseButton-primary"]:hover, button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    filter: brightness(1.08); color: var(--aipm-sur-accent);}
button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"] {
    transition: border-color .12s, transform .12s, background .12s;}
button[data-testid="stBaseButton-secondary"] {border-radius: 10px;}
button[data-testid="stBaseButton-secondary"]:hover {background: var(--aipm-survol);}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {border-radius: 10px;}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {background: var(--aipm-survol);}
.stApp a {color: var(--aipm-accent);}
[data-testid="stMetric"] {background: var(--aipm-carte); border: 1px solid var(--aipm-bord); border-radius: .8rem;
    padding: .7rem .9rem; box-shadow: var(--aipm-ombre);}
[data-testid="stProgress"] [role="progressbar"] > div > div > div {background-image: var(--aipm-grad);}
</style>
""",
    unsafe_allow_html=True,
)

EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⬀-⯿️]+\\s*")


def propre(texte: str) -> str:
    """Hermes écrit parfois « <br> » dans les tableaux : on le remplace par un séparateur lisible."""
    return re.sub(r"\s*<br\s*/?>\s*", " · ", texte, flags=re.IGNORECASE)


def sans_emoji(texte: str) -> str:
    return EMOJI.sub("", texte).strip()


@st.cache_resource(show_spinner="Chargement du modèle Hermes…")
def modele_pret() -> bool:
    """Charge Hermes une seule fois au lancement : la première question n'attend plus."""
    return prechauffer()


# ------------------------------------------------------------------ éléments réutilisés
def badge(nom: str, detail: str = "") -> str:
    _, couleur = STYLE.get(nom, ("", "#94a3b8"))
    sous = f'<span class="aipm-sous">· {detail}</span>' if detail else ""
    return (
        f'<span class="aipm-badge"><span class="aipm-pt" style="background:{couleur}"></span>'
        f'<span style="color:{couleur}">{nom}</span>{sous}</span>'
    )


def entete(nom: str, detail: str = "") -> None:
    st.markdown(badge(nom, detail), unsafe_allow_html=True)


def mes_projets(zone=st) -> None:
    """Liste « Mes projets » : chaque projet garde son plan ; on passe de l'un à l'autre en un clic."""
    noms = {d["id"]: d["nom"] for d in memoire.lister()}
    ouvert = memoire.actif()
    st.session_state.projet_choisi = ouvert if ouvert in noms else NOUVEAU
    zone.selectbox(
        "Mes projets",
        list(noms) + [NOUVEAU],
        key="projet_choisi",
        on_change=changer_projet,
        format_func=lambda i: "+ Nouveau projet" if i == NOUVEAU else noms[i],
        help="Chaque projet garde son plan et son journal. Passe de l'un à l'autre sans rien perdre.",
    )


def illustration(icone: str, couleur: str, texte: str, icones: tuple[str, ...] = ()) -> None:
    """Bandeau illustré d'une page : un grand pictogramme coloré, des formes décoratives, une phrase courte.
    Remplace les longs paragraphes d'introduction (lecture en un coup d'œil)."""
    petits = "".join(
        f'<span class="material-symbols-rounded aipm-ill-petit" style="--i:{k}">{x}</span>'
        for k, x in enumerate(icones)
    )
    st.markdown(
        f'<div class="aipm-ill" style="--c:{couleur}"><div class="aipm-ill-dessin">'
        f'<span class="aipm-ill-rond"></span><span class="aipm-ill-rond b"></span>'
        f'<span class="material-symbols-rounded aipm-ill-grand">{icone}</span>{petits}</div>'
        f"<p>{_(texte)}</p></div>",
        unsafe_allow_html=True,
    )


def etape(numero: int, titre: str) -> None:
    gauche, droite = st.columns([3, 1], vertical_alignment="bottom")
    gauche.markdown(f'<div class="aipm-etape">Étape {numero} sur 3</div>', unsafe_allow_html=True)
    gauche.title(titre)
    mes_projets(droite)


def agents_en_gras(texte: str) -> str:
    """« (Marketing) » ou « [Marketing] » écrit par Hermes -> « **Marketing** »."""
    alias = {
        "chef de projet": "Chef de projet",
        "ingénieur technique": "Ingénieur technique",
        "ingénieur": "Ingénieur technique",
        "technique": "Ingénieur technique",
        "marketing": "Marketing",
        "comptable": "Comptable",
        "finance": "Comptable",
        "juriste": "Juriste",
        "juridique": "Juriste",
    }

    def remplacer(m: re.Match) -> str:
        nom = alias.get(m.group(1).strip().lower())
        return f"— **{nom}**" if nom else m.group(0)

    return re.sub(r"[\[(]([^\[\]()]{4,25})[\])]", remplacer, texte)


def telecharger_plan(mem: dict, nom: str) -> None:
    """Plan en PDF (imprimé par Edge, ~2 s, à la demande) ; en HTML si Edge est introuvable."""
    fichier = f"plan_{nom or 'projet'}".replace(" ", "_")
    cle = (memoire.actif(), mem.get("maj"))
    pret = st.session_state.get("pdf_plan")
    if pret and pret[0] == cle:
        st.download_button(
            "Enregistrer le PDF",
            pret[1],
            file_name=fichier + ".pdf",
            mime="application/pdf",
            icon=":material/download:",
            use_container_width=True,
            type="primary",
        )
    elif st.button(
        "Plan en PDF",
        icon=":material/picture_as_pdf:",
        use_container_width=True,
        help="Le plan complet avec les liens des sources officielles, prêt à remettre au jury.",
    ):
        with st.spinner("Préparation du PDF…"):
            pdf = export_pdf(mem)
        if pdf:
            st.session_state.pdf_plan = (cle, pdf)
            st.rerun()
        st.download_button(
            "Télécharger en HTML",
            export_html(mem),
            file_name=fichier + ".html",
            mime="text/html",
            icon=":material/download:",
            use_container_width=True,
            help="PDF impossible ici : ouvre ce fichier, puis Imprimer → Enregistrer en PDF.",
        )


def bouton_word(mem: dict, nom: str, **options) -> None:
    """Rapport Word modifiable (python-docx, repris de PMA_Project) : fiche, plan, Gantt, risques."""
    st.download_button(
        "Rapport Word",
        rapport.export_docx(mem),
        icon=":material/description:",
        file_name=f"rapport_{nom or 'projet'}.docx".replace(" ", "_"),
        use_container_width=True,
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        help="Fiche, synthèse, travail de chaque service, Gantt et risques, à modifier dans Word.",
        **options,
    )


def journal(mem: dict, n: int) -> None:
    for e in reversed(mem["journal"][-n:]):
        quoi = sans_emoji(e["quoi"])
        st.markdown(
            f'<div class="aipm-journal"><span class="aipm-sous">{e["heure"]}</span> · '
            f"<b>{sans_emoji(e['qui'])}</b> {quoi}</div>",
            unsafe_allow_html=True,
        )


def contexte_question(mem: dict) -> str:
    """Ce que les agents doivent savoir : le projet, et la question précédente (pour « et pour le budget ? »)."""
    morceaux = []
    if resume := memoire.resume_projet(mem):
        morceaux.append("Projet de l'utilisateur : " + resume)
    if st.session_state.get("messages"):
        morceaux.append("Question précédente : " + st.session_state.messages[-1]["question"])
    return "\n".join(morceaux)


def lancer_agent(
    agent,
    question: str,
    contexte: str,
    mem: dict,
    sous_agent: str | None = None,
    verifier: bool = True,
    originale: str | None = None,
) -> dict:
    """Fait répondre un agent en direct, range sa réponse dans le plan et le journal."""
    zone = st.empty()
    zone.caption("L'agent cherche dans ses documents…")
    debut = time.time()
    r = agent.repondre(
        question,
        au_fil=lambda texte, z=zone: z.markdown(texte + " ▌"),
        contexte=contexte,
        sous_agent=sous_agent,
        verifier=verifier,
        originale=originale,
    )
    r["duree"] = time.time() - debut
    r["question_posee"], r["contexte"] = question, contexte  # pour garder la réponse si 👍
    zone.empty()
    if cle := case_pour(agent.nom, r["sous_agent"]):
        memoire.remplir_case(mem, r, question, cle)
    if r.get("refus"):
        memoire.noter(
            mem,
            agent.nom,
            f"refuse de répondre : sources trop faibles "
            f"(confiance {round(r['confiance'] * 100)} %)",
        )
        return r
    memoire.noter(mem, agent.nom, f"a répondu ({r['sous_agent']}, {r['duree']:.0f} s)")
    return r


def afficher_reponse(idx: int, r: dict, question: str) -> None:
    with st.container(border=True):
        entete(r["agent"], r["sous_agent"])
        if r.get("hors_ligne"):
            st.info(
                "Hermes ne répond pas : voici les extraits trouvés. Lance l'application Ollama."
            )
        if r.get("valide"):
            st.caption(
                f"Réponse validée par l'équipe (👍 le {r['valide']}) : réutilisée telle quelle."
            )
        if r.get("refus"):
            st.info(r["texte"], icon=":material/help:")
        else:
            st.markdown(propre(r["texte"]))
        if r["alerte"]:
            st.warning(r["alerte"])
        bas = st.columns([2, 3, 2], vertical_alignment="center")
        if r["sources"] and not r.get("refus"):
            with bas[0].popover(f"Sources ({len(r['sources'])})", icon=":material/menu_book:"):
                for i, h in enumerate(r["sources"], 1):
                    liens = h.chunk.get("liens") or []
                    st.markdown(
                        f"**[S{i}] {h.chunk['titre']}**  \n"
                        + (
                            "  \n".join(f"[{l['titre']}]({l['url']})" for l in liens)
                            if liens
                            else "Importé par ton équipe"
                            if h.chunk.get("type") == "projet"
                            else "Fiche Marcus, sans page officielle"
                        )
                    )
                    st.caption(h.chunk["texte"][:280] + "…")
        infos = []
        if (libelle := fiabilite.niveau(r.get("confiance"))[0]) and not r.get("calcul"):
            infos.append(f":{fiabilite.niveau(r['confiance'])[1]}-badge[{_(libelle)}]")
        if r.get("duree"):
            infos.append(_(f"Répondu en {r['duree']:.0f} s · Utile ?"))
        if infos:
            bas[1].markdown(
                " ".join(infos),
                help="Confiance : part de ta question couverte par les documents "
                f"trouvés. Sous {round(fiabilite.SEUIL * 100)} %, Marcus préfère ne pas répondre.",
            )
        if r.get("glossaire"):
            with st.expander(f"Glossaire ECE ({len(r['glossaire'])})", icon=":material/menu_book:"):
                for g in r["glossaire"]:
                    st.markdown(
                        f"**{g['terme']}** : {g['definition']}"
                        + (
                            f"  \nModèle de l'école : *{g['modele_ece']}*"
                            if g["modele_ece"]
                            else ""
                        )
                    )
        cle = f"avis_{idx}_{r['agent']}"
        if st.session_state.get(f"{cle}_envoye"):
            bas[2].caption("Merci pour ton avis.")
            return
        with bas[2]:
            avis = st.feedback("thumbs", key=cle)
        if avis is not None:
            valeur = "utile" if avis == 1 else "pas_utile"
            save_feedback(
                question,
                r["texte"],
                valeur,
                "",
                "Porteur de projet",
                r["agent"],
                [h.chunk["source"] for h in r["sources"]],
                "hermes",
            )
            # Skills : 👍 garde la réponse pour la réutiliser, 👎 la retire (pas pour un calcul, déjà exact)
            if not r.get("calcul") and not r.get("hors_ligne") and r.get("question_posee"):
                if avis == 1:
                    skills.valider(
                        r["question_posee"], r["agent"], r["sous_agent"], r["texte"], r["contexte"]
                    )
                else:
                    skills.rejeter(r["question_posee"], r["agent"], r["sous_agent"], r["contexte"])
            st.session_state[f"{cle}_envoye"] = True
            st.rerun()


def oublier_ecran() -> None:
    """Change de projet : on vide la discussion et le formulaire affichés."""
    st.session_state.messages = []
    st.session_state.brouillon_projet, st.session_state.chat_projet = {}, []
    st.session_state.chat_projet_multiples = {}
    for cle in [c for c in st.session_state if str(c).startswith("f_")]:
        del st.session_state[cle]


def changer_projet() -> None:
    """Liste « Mes projets » de la barre latérale."""
    choix = st.session_state.projet_choisi
    if choix == NOUVEAU:
        memoire.nouveau()
        st.session_state.aller_page = "cahier"
    else:
        memoire.ouvrir(choix)
    oublier_ecran()


# Scénario de démo pour le jury : chaque question montre une capacité de Marcus. Les réponses d'Hermes
# sont gardées sur le disque (aipm/cache.py) : si Ollama plante, la démo continue avec elles.
DEMO = [
    (
        "jveu lancer mon truc jsuis seul jfais comment pr la paperasse",
        "L'agent d'accueil déchiffre un message mal écrit et le confie au Juriste",
    ),
    (
        "Si je fais 2 000 € de prestations, combien de cotisations ?",
        "Calcul exact fait par le code, avec le taux officiel 2026 et son lien",
    ),
    (
        "On a choisi la micro-entreprise. Je vais facturer 40 000 € de prestations, dois-je facturer la TVA ?",
        "Mémoire (la décision est retenue) et seuils officiels de TVA",
    ),
    ("Comment protéger le nom GreenBox ?", "Tarifs INPI cités avec la page officielle"),
    (
        "Mon boîtier coûte 30 € à fabriquer, à quel prix le vendre avec une marge de 40 % ?",
        "Prix de vente : les deux façons de compter la marge",
    ),
    (
        "Fais-moi un rétroplanning pour le 20/03/2027",
        "Planning daté, calculé à partir d'aujourd'hui",
    ),
    (
        "Je faire de l'argent je fais comment",
        "Question floue : le bon sous-agent, sans chiffre inventé",
    ),
]


def lancer_demo() -> None:
    memoire.charger_exemple()
    oublier_ecran()
    st.session_state.demo = True
    st.session_state.force = "Automatique"
    st.session_state.aller_page = "gestion"
    st.session_state.chat_ouvert = True
    st.session_state.message_flash = (
        "Mode démo : projet GreenBox chargé, étude faite. Le scénario est dans l'assistant."
    )


def ajouter_fait() -> None:
    mem = memoire.charger()
    if memoire.retenir(mem, st.session_state.nouveau_fait):
        memoire.sauver(mem)
    st.session_state.nouveau_fait = ""


def oublier_fait(fait: str) -> None:
    memoire.oublier_fait(memoire.charger(), fait)


def changer_modele() -> None:
    config.HERMES_MODEL = st.session_state.modele
    modele_pret.clear()


def aller_vers(page: str) -> None:
    """Boutons de la barre latérale : changer de page au prochain affichage."""
    st.session_state.aller_page = page


def aller_rubrique(page: str, rubrique: str) -> None:
    """Ouvre une page (« cahier » ou « gestion ») sur une de ses rubriques."""
    st.session_state[
        {"cahier": "rubrique_cahier_demandee", "gestion": "rubrique_projet_demandee"}[page]
    ] = rubrique
    st.session_state.aller_page = page


def nouveau_projet() -> None:
    memoire.nouveau()
    oublier_ecran()
    st.session_state.aller_page = "cahier"


def ouvrir_projet(ident: str) -> None:
    memoire.ouvrir(ident)
    oublier_ecran()


def lancer_depuis_barre() -> None:
    st.session_state.lancer = "tout"
    st.session_state.aller_page = "faisabilite"


def demander_a(nom: str) -> None:
    """Bouton « Poser une question » d'un agent : ouvre l'assistant avec cet agent."""
    st.session_state.force = nom
    st.session_state.chat_ouvert = True


def nouvelle_discussion() -> None:
    st.session_state.messages = []
    st.session_state.chat_ouvert = True


def ouvrir_chat() -> None:
    st.session_state.chat_ouvert = True


def basculer_chat() -> None:
    st.session_state.chat_ouvert = not st.session_state.get("chat_ouvert", False)


# ================================================================== Accueil
def carte_agent(agent, mem: dict) -> None:
    initiales, couleur = STYLE.get(agent.nom, ("?", "#94a3b8"))
    cases = [
        (PAR_CLE[cle], case)
        for cle, case in mem["tableau"].items()
        if cle in PAR_CLE and case.get("agent") == agent.nom
    ]
    dossier = config.RAW_DIR / agent.dossier
    nb_fiches = len([f for f in dossier.glob("*") if f.is_file()]) if dossier.exists() else 0
    etat = f"{len(cases)} mission(s) faite(s) sur ton projet" if cases else "Pas encore sollicité"
    tags = "".join(f'<span class="aipm-tag">{sa.nom}</span>' for sa in agent.sous_agents)
    with st.container(border=True):
        st.markdown(
            f"""
<div class="aipm-agent">
  <div class="aipm-avatar" style="color:{couleur};border-color:{couleur};background:{couleur}14">{initiales}</div>
  <div>
    <div class="aipm-nom" style="color:{couleur}">{agent.nom}</div>
    <div class="aipm-role">{ROLES.get(agent.nom, "")}</div>
  </div>
</div>
<div class="aipm-tags">{tags}</div>
<div class="aipm-muted" style="font-size:.8rem">{nb_fiches} fiches de référence · {etat}</div>""",
            unsafe_allow_html=True,
        )
        b1, b2 = st.columns(2)
        b1.button(
            "Poser une question",
            key=f"demander_{agent.nom}",
            on_click=demander_a,
            args=(agent.nom,),
            use_container_width=True,
            icon=":material/forum:",
        )
        if cases:
            with b2.popover(
                "Voir son travail", use_container_width=True, icon=":material/description:"
            ):
                for info, c in cases:
                    st.markdown(f"**{info['titre']}** · {c['date']}")
                    st.markdown(c["texte"])
                    st.divider()


# ================================================================== disposition (réglée par l'admin)
# L'admin range l'interface par glisser-déposer (page Administration) : l'ordre des onglets, des
# blocs de la barre de gauche et de l'accueil, des étapes et des agents. Gardé dans data/disposition.json,
# il vaut pour tous les comptes.
DISPOSITION = Path(__file__).parent / "data" / "disposition.json"
ZONES = {
    "accueil": (
        "Blocs de la page d'accueil",
        {
            "bandeau": "Bandeau (présentation, action suivante)",
            "question": "Zone de question",
            "services": "Les services",
        },
        False,
    ),
    "agents": (
        "Ordre des agents (barre de gauche)",
        {
            a: a
            for a in ["Chef de projet", "Ingénieur technique", "Marketing", "Comptable", "Juriste"]
        },
        True,
    ),
}


def _disposition() -> dict:
    try:
        return json.loads(DISPOSITION.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ordre(zone: str) -> list[str]:
    """Ordre choisi par l'admin ; les éléments inconnus sont ignorés, les nouveaux ajoutés à la fin."""
    origine = list(ZONES[zone][1])
    choisi = [x for x in _disposition().get(zone, []) if x in origine]
    return choisi + [x for x in origine if x not in choisi]


def sauver_ordre(zone: str, nouvel: list[str]) -> None:
    donnees = _disposition()
    donnees[zone] = [x for x in nouvel if x in ZONES[zone][1]]
    DISPOSITION.parent.mkdir(parents=True, exist_ok=True)
    DISPOSITION.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")


def retablir_disposition() -> None:
    DISPOSITION.unlink(missing_ok=True)
    st.session_state.message_flash = "Disposition d'origine rétablie."


# Petit composant fait maison (Streamlit components v2) : une liste qu'on réordonne à la souris ou au doigt.
# Rien à télécharger, il marche hors ligne. Les libellés sont insérés en texte (jamais en HTML).
_TRI_JS = """
export default function(component) {
  const { data, parentElement, setTriggerValue } = component;
  let racine = parentElement.querySelector('.tri');
  if (!racine) {
    racine = document.createElement('div');
    racine.className = 'tri';
    parentElement.appendChild(racine);
    // État du glissement : l'élément tenu et l'ordre au départ. Le pointeur est suivi sur toute la
    // fenêtre, car déplacer l'élément dans la page lui ferait perdre les événements du pointeur.
    racine._etat = { el: null, depart: null };
    racine.addEventListener('pointerdown', (e) => {
      const el = e.target.closest ? e.target.closest('.item') : null;
      if (!el || e.button !== 0) return;
      racine._etat = { el, depart: racine._ordre() };
      el.classList.add('glisse');
      e.preventDefault();
    });
    window.addEventListener('pointermove', (e) => {
      const { el } = racine._etat;
      if (!el || !racine.isConnected) return;
      for (const x of racine.querySelectorAll('.item')) {
        if (x === el) continue;
        const r = x.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) continue;
        const apres = racine._horizontal ? e.clientX > r.left + r.width / 2 : e.clientY > r.top + r.height / 2;
        racine.insertBefore(el, apres ? x.nextSibling : x);
        racine._renumeroter();
        break;
      }
    });
    const lacher = () => {
      const { el, depart } = racine._etat;
      if (!el) return;
      el.classList.remove('glisse');
      racine._etat = { el: null, depart: null };
      const apres = racine._ordre();
      if (racine.isConnected && apres.join('|') !== depart.join('|')) racine._envoyer(apres);
    };
    window.addEventListener('pointerup', lacher);
    window.addEventListener('pointercancel', lacher);
    racine._ordre = () => [...racine.querySelectorAll('.item')].map((x) => x.dataset.id);
    racine._renumeroter = () => racine.querySelectorAll('.num').forEach((n, i) => { n.textContent = String(i + 1); });
  }
  racine._envoyer = (ordre) => setTriggerValue('ordre', ordre);
  racine._horizontal = !!data.horizontal;
  racine.classList.toggle('horizontal', racine._horizontal);
  racine.replaceChildren();
  data.items.forEach((it) => {
    const el = document.createElement('div');
    el.className = 'item';
    el.dataset.id = it.id;
    const poignee = document.createElement('span'); poignee.className = 'poignee'; poignee.textContent = '⠿';
    const num = document.createElement('span'); num.className = 'num';
    const lib = document.createElement('span'); lib.textContent = it.label;
    el.append(poignee, num, lib);
    racine.appendChild(el);
  });
  racine._renumeroter();
}
"""
_TRI_CSS = """
.tri {display:flex; flex-direction:column; gap:.4rem; font-family:inherit;}
.tri.horizontal {flex-direction:row; flex-wrap:wrap;}
.item {display:flex; align-items:center; gap:.55rem; padding:.5rem .8rem; border-radius:.6rem; cursor:grab;
       border:1px solid var(--st-border-color, rgba(128,128,128,.35)); user-select:none;
       background:var(--st-secondary-background-color); color:var(--st-text-color); font-size:.92rem;
       touch-action:none;}
.item:hover {border-color:var(--st-primary-color);}
.item.glisse {opacity:.6; border-style:dashed; border-color:var(--st-primary-color); cursor:grabbing;}
.poignee {opacity:.55; font-size:1rem; line-height:1;}
.num {font-size:.72rem; font-weight:700; color:var(--st-primary-color); min-width:.8rem;}
"""
_tri = st.components.v2.component("aipm_tri", css=_TRI_CSS, js=_TRI_JS)


def editeur_zone(zone: str) -> None:
    """Liste à réordonner pour une zone ; l'ordre est enregistré dès qu'on lâche l'élément."""
    titre, libelles, horizontal = ZONES[zone]
    st.markdown(f"**{titre}**")
    actuel = ordre(zone)
    res = _tri(
        data={"items": [{"id": x, "label": libelles[x]} for x in actuel], "horizontal": horizontal},
        key=f"tri_{zone}",
        on_ordre_change=lambda: None,
    )
    if res.ordre and list(res.ordre) != actuel:
        sauver_ordre(zone, list(res.ordre))
        st.session_state.message_flash = f"Nouvel ordre enregistré : {titre.lower()}."
        st.rerun()


def fermer_bandeau() -> None:
    st.session_state.bandeau_ferme = True


def _accueil_bandeau(mem: dict) -> None:
    """Bandeau d'accueil : ce que fait Marcus en une phrase, et l'action suivante du parcours."""
    if st.session_state.get("bandeau_ferme"):
        return
    with st.container(key="bandeau_carte"):
        haut = st.columns([12, 1])
        haut[0].markdown(
            '<span class="material-symbols-rounded aipm-etincelle">auto_awesome</span>',
            unsafe_allow_html=True,
        )
        haut[1].button(
            "",
            key="bandeau_fermer",
            icon=":material/close:",
            type="tertiary",
            on_click=fermer_bandeau,
            help="Masquer ce bandeau",
        )
        st.markdown(
            f'<h3 class="aipm-bandeau-titre">{_("Ton projet, piloté par l’IA")}</h3>'
            f'<p class="aipm-bandeau-texte">{_("Marcus étudie la faisabilité de ton idée, planifie le projet et repère les risques, à partir de sources vérifiées. Tout reste sur ton ordinateur.")}</p>',
            unsafe_allow_html=True,
        )
        nom = mem["projet"].get("nom", "mon projet")
        page, libelle = {
            0: (PAGE_CAHIER, "Créer ton premier projet"),
            1: (PAGE_FAISA, "Lancer l'étude de faisabilité"),
            2: (PAGE_FAISA, "Voir le verdict de l'étude"),
            3: (PAGE_GESTION, f"Ouvrir le projet {nom}"),
        }[gestion.phase(mem)]
        bas = st.columns([1.4, 1, 1, 1.2], vertical_alignment="center")
        with bas[0].container(key="bandeau_action"):
            st.page_link(page, label=libelle, icon=":material/arrow_forward:")
        bas[1].button(
            "Voir le tuto",
            icon=":material/tour:",
            on_click=lancer_visite,
            type="tertiary",
            help="Une visite guidée : une bulle explique chaque rubrique de l'écran.",
        )
        if memoire.exemple_disponible():
            bas[2].button(
                "Mode démo",
                icon=":material/slideshow:",
                on_click=lancer_demo,
                type="tertiary",
                help="Charge le projet exemple GreenBox et propose un scénario de questions.",
            )
        with bas[3]:
            mes_projets()


def envoyer_question_accueil() -> None:
    question = (st.session_state.get("question_accueil") or "").strip()
    if question:
        st.session_state.question_exemple = question
        st.session_state.chat_ouvert = True
    st.session_state.question_accueil = ""


def _accueil_question(mem: dict) -> None:
    """La grande zone de question : la question part à l'assistant, qui s'ouvre en bas à droite."""
    compte = utilisateur() or {}
    prenom = (compte.get("nom") or "").split(" ")[0]
    titre = _("Sur quoi avances-tu aujourd'hui") + (f", {prenom}" if prenom else "") + " ?"
    st.markdown(f'<h2 class="aipm-question-titre">{titre}</h2>', unsafe_allow_html=True)
    with st.container(key="question_boite"):
        st.text_input(
            "Ta question",
            key="question_accueil",
            label_visibility="collapsed",
            placeholder=_("Pose-moi une question sur ton projet"),
            on_change=envoyer_question_accueil,
        )
        bas = st.columns([1, 12, 1], vertical_alignment="center")
        bas[0].page_link(
            PAGE_CAHIER, label="", icon=":material/add:", help="Démarrer ou compléter un projet"
        )
        bas[2].button(
            "",
            key="question_envoyer",
            icon=":material/send:",
            type="primary",
            on_click=envoyer_question_accueil,
            help="Envoyer à l'assistant",
        )


# Les services de la plateforme : (icône Material, titre, texte court)
SERVICES_ACCUEIL = [
    ("fact_check", "Étude de faisabilité", "Un verdict clair avant de te lancer."),
    ("view_timeline", "Planning", "Gantt, WBS et jalons datés."),
    ("warning", "Gestion des risques", "Risques notés, actions prévues."),
    ("euro", "Budget et juridique", "Coûts, aides, statut, RGPD."),
    ("forum", "Assistant IA", "Des réponses sourcées, à tout moment."),
    ("hub", "Outils d'équipe", "Jira, Slack, Google Agenda."),
]


def _accueil_services(mem: dict) -> None:
    cartes = "".join(
        f'<div class="aipm-pres"><span class="material-symbols-rounded">{icone}</span>'
        f'<b>{_(titre)}</b><span class="aipm-muted">{_(texte)}</span></div>'
        for icone, titre, texte in SERVICES_ACCUEIL
    )
    st.markdown(
        f'<div class="aipm-pres-grille aipm-services">{cartes}</div>', unsafe_allow_html=True
    )


# ================================================================== visite guidée
_tableau_bord = st.components.v2.component(
    "metis_tableau_bord",
    css=(LOGOS / "tableau_bord.css").read_text(encoding="utf-8"),
    js=(LOGOS / "tableau_bord.js").read_text(encoding="utf-8"),
)
# Dictée : bouton micro (assets/dictee.js), voix -> texte par le navigateur (Edge, Chrome)
_dictee = st.components.v2.component(
    "metis_dictee",
    css=(LOGOS / "dictee.css").read_text(encoding="utf-8"),
    js=(LOGOS / "dictee.js").read_text(encoding="utf-8"),
)
MOTS_DICTEE = (
    "Dicter",
    "Parler au lieu d'écrire",
    "La dictée marche dans Edge ou Chrome.",
    "J'écoute… clique pour envoyer",
    "Clique pour arrêter et envoyer",
    "Parle, je t'écoute…",
    "Autorise le micro pour cette page (icône à gauche de l'adresse).",
    "Je n'ai rien entendu : réessaie en parlant près du micro.",
    "Aucun micro trouvé sur cet ordinateur.",
    "La dictée a besoin d'Internet (service vocal du navigateur).",
    "La dictée s'est arrêtée : réessaie.",
)


def micro(cle: str) -> str | None:
    """Bouton « Dicter » : renvoie le texte dicté (une seule fois), sinon None."""
    res = _dictee(
        data={
            "langue": "en-US" if langue.anglais() else "fr-FR",
            "mots": {m: _(m) for m in MOTS_DICTEE},
        },
        key=cle,
        on_texte_change=lambda: None,
    )
    return (res.texte or "").strip() or None


MOTS_TABLEAU = (
    "Actions (équipe, Gantt, risques, Jira)",
    "Activité des 14 derniers jours",
    "Activité par heure",
    "Activité par jour sur 14 jours",
    "Actualiser maintenant",
    "Aucun risque au registre.",
    "Aujourd'hui, heure par heure",
    "Dernières actions",
    "En direct · mis à jour à {}",
    "Journal du projet",
    "Personne cette semaine.",
    "Qui a travaillé (7 j)",
    "Rien pour l'instant : lance l'équipe au bureau.",
    "Risques par catégorie",
    "Réponses des agents",
    "Santé du projet",
    "Survole pour le détail",
    "action(s)",
    "aucune donnée",
    "il y a {} h",
    "il y a {} min",
    "réponse(s) d'agent",
    "à l'instant",
    "Ouvrir",
)
_visite = st.components.v2.component(
    "metis_visite", js=(LOGOS / "visite.js").read_text(encoding="utf-8")
)

# (rubrique repérée dans la page, icône Material, titre, texte). Sans rubrique : bulle au centre.
VISITE = [
    (
        None,
        "waving_hand",
        "Bienvenue dans Marcus !",
        "Je te fais faire le tour en une minute. Clique sur Suivant, ou Passer si tu connais déjà.",
    ),
    (
        ".st-key-sb_actions",
        "edit_square",
        "Pour commencer",
        "Une nouvelle discussion avec l'assistant, un nouveau projet ou un document à ajouter.",
    ),
    (
        ".st-key-sb_menu",
        "menu",
        "Le menu",
        "3 étapes : démarrer, étudier la faisabilité, gérer. Chacune s'ouvre quand la précédente est faite.",
    ),
    (
        ".st-key-acc_bandeau",
        "auto_awesome",
        "Marcus en bref",
        "Ce que fait Marcus, et le bouton de l'étape suivante de ton projet.",
    ),
    (
        ".st-key-acc_question",
        "chat",
        "Ta question",
        "Écris ici : l'assistant s'ouvre et le bon agent te répond.",
    ),
    (
        ".st-key-acc_services",
        "apps",
        "Les services",
        "Ce que fait la plateforme pour ton projet, de l'étude aux outils de l'équipe.",
    ),
    (
        ".st-key-chatbot_bouton",
        "forum",
        "L'assistant",
        "Pose tes questions à tout moment : le bon agent te répond pour ton projet, avec ses sources.",
    ),
    (
        ".st-key-theme_haut",
        "contrast",
        "Clair ou sombre",
        "Le soleil passe en mode clair, la lune en mode sombre.",
    ),
    (
        ".st-key-sb_recents",
        "history",
        "Éléments récents",
        "Tes projets. Le ⋮ du projet ouvert montre son avancement et ce que Marcus retient de tes décisions.",
    ),
    (
        ".st-key-sb_compte",
        "account_circle",
        "Ton compte",
        "En bas : ⋮ pour changer ton mot de passe ou te déconnecter. Tes projets ne sont visibles que par toi.",
    ),
    (
        None,
        "rocket_launch",
        "À toi de jouer !",
        "Commence par « 1. Démarrer un projet » : raconte ton idée dans le chat, Marcus remplit la fiche pour toi.",
    ),
]
VISITE_ADMIN = (
    ".st-key-sb_admin",
    "admin_panel_settings",
    "Pour l'admin",
    "Le tableau de bord et l'Administration (comptes, disposition de l'interface) ne sont visibles "
    "que par les admins. Le Mode démo charge le projet exemple pour le jury.",
)


def lancer_visite() -> None:
    st.session_state.visite = True
    st.session_state.visite_n = st.session_state.get("visite_n", 0) + 1


def visite_finie() -> None:
    """Fin de la visite (ou « Passer ») : elle ne se rouvrira plus toute seule pour ce compte."""
    st.session_state.visite = False
    comptes.marquer_visite(utilisateur()["identifiant"])


def visite_guidee() -> None:
    """La visite s'ouvre à la 1re connexion d'un compte, puis à la demande (« Voir le tuto »)."""
    u = utilisateur()
    if not st.session_state.get("visite") and comptes.visite_vue(u["identifiant"]):
        return
    etapes = VISITE[:-1] + ([VISITE_ADMIN] if est_admin() else []) + VISITE[-1:]
    c = THEME["css"]
    _visite(
        data={
            "tour": st.session_state.get("visite_n", 0),
            "etapes": [
                {"sel": s, "icone": i, "titre": _(ti), "texte": _(tx)} for s, i, ti, tx in etapes
            ],
            "mots": {m: _(m) for m in ("Passer", "Précédent", "Suivant", "C'est parti !")},
            "hibou": "data:image/svg+xml;base64,"
            + base64.b64encode((LOGOS / "marcus.svg").read_bytes()).decode(),
            "couleurs": {
                "accent": c["accent"],
                "grad": c["grad"],
                "carte": c["carte"],
                "texte": c["fort"],
                "muted": c["muted"],
                "bord": c["bord"],
                "surAccent": c["sur-accent"],
            },
        },
        key="visite",
        on_fini_change=visite_finie,
    )


def page_accueil() -> None:
    mem = memoire.charger()
    blocs = {
        "bandeau": _accueil_bandeau,
        "question": _accueil_question,
        "services": _accueil_services,
    }
    for bloc in ordre("accueil"):
        with st.container(key=f"acc_{bloc}"):
            blocs[bloc](mem)
    visite_guidee()


# ================================================================== 1. Mon projet
AUTRE = "Autre…"
NOUVEAU = "__nouveau__"


def cle_champ(nom: str) -> str:
    """Clé d'un champ du formulaire. Elle change quand le chat remplit le formulaire : Streamlit recrée
    alors les champs avec les nouvelles valeurs (sinon il garderait celles déjà affichées)."""
    return f"f_{nom}_v{st.session_state.get('version_formulaire', 0)}"


def liste(cle: str, valeur: str, zone=st) -> str:
    """Liste déroulante des choix connus + « Autre… » qui ouvre une zone de texte."""
    libelle = {c: l for c, l, _ in memoire.CHAMPS}[cle]
    options = memoire.CHOIX[cle]
    if cle in memoire.MULTIPLES:
        valeurs = [v.strip() for v in valeur.split(",") if v.strip()] if valeur else []
        connues = [v for v in valeurs if v in options]
        autres = ", ".join(v for v in valeurs if v not in options)
        choisis = zone.multiselect(
            libelle,
            options + [AUTRE],
            default=connues + ([AUTRE] if autres else []),
            key=cle_champ(cle),
            placeholder="Choisis un ou plusieurs…",
        )
        texte = ""
        if AUTRE in choisis:
            texte = zone.text_input(
                f"{libelle} : précise",
                autres,
                key=cle_champ(cle + "_autre"),
                placeholder="Écris ici…",
            )
        return ", ".join(
            [c for c in choisis if c != AUTRE] + ([texte.strip()] if texte.strip() else [])
        )
    toutes = options + [AUTRE]
    index = toutes.index(valeur) if valeur in options else (len(options) if valeur else None)
    choix = zone.selectbox(libelle, toutes, index=index, key=cle_champ(cle), placeholder="Choisis…")
    if choix == AUTRE:
        return zone.text_input(
            f"{libelle} : précise",
            "" if valeur in options else valeur,
            key=cle_champ(cle + "_autre"),
            placeholder="Écris ici…",
        ).strip()
    return choix or ""


def chat_projet(projet: dict, brouillon: dict, enregistre: dict | None = None) -> None:
    """Raconter son projet avec ses mots : Marcus remplit le formulaire (aipm/description.py)."""
    historique = st.session_state.setdefault("chat_projet", [])
    with st.container(border=True):
        st.markdown(
            "**Raconte ton projet** <span class='aipm-muted'>· Marcus remplit le formulaire pour toi</span>",
            unsafe_allow_html=True,
        )
        if not historique:
            st.caption(
                "Ex. : « On est 3, on veut faire une appli pour aider les étudiants à trouver une coloc. "
                "On sait faire du Python, on a 3 mois et pas de budget. »"
            )
        for role, texte in historique[-6:]:
            with st.chat_message(
                role,
                avatar=":material/person:" if role == "user" else str(LOGOS / "logo_icone.svg"),
            ):
                st.markdown(texte)
        message = st.chat_input("Décris ton projet avec tes mots…", key="chat_projet_in")
        message = message or micro("dictee_projet")
    if not message:
        return
    trouves = description.lire(message)
    if langue.anglais():  # en anglais : on relit la version en mots français
        for cle, valeur in description.lire(langue.vers_francais(message)).items():
            if cle not in ("nom", "idee"):
                trouves.setdefault(cle, valeur)
    # Ce que l'étudiant a déjà choisi ou tapé dans le formulaire est gardé (le chat complète, il n'efface pas)
    for cle, _, _ in memoire.CHAMPS:
        deja = st.session_state.get(cle_champ(cle))
        if isinstance(deja, list):
            deja = ", ".join(v for v in deja if v != AUTRE)
        if isinstance(deja, str) and deja.strip() and deja != AUTRE:
            brouillon[cle] = projet[cle] = deja.strip()
    # Autre idée que le projet enregistré, au 1er message du chat : les anciens champs (cible, équipe,
    # durée…) décrivent l'ancien projet. On les vide pour ne pas mélanger les deux, et on le dit.
    enregistre = enregistre or {}
    note = ""
    ancienne = (enregistre.get("idee") or "").strip()
    if (
        not historique
        and trouves.get("idee")
        and ancienne
        and trouves["idee"].strip().lower() != ancienne.lower()
    ):
        for cle, _, _ in memoire.CHAMPS:
            if cle not in trouves:
                brouillon[cle] = projet[cle] = ""
        nom = enregistre.get("nom") or "ton projet"
        note = (
            f"C'est une autre idée que ton projet enregistré « {nom} » : j'ai vidé ses anciens champs "
            "pour ne pas mélanger les deux. Si tu veux garder « "
            + nom
            + " », crée plutôt un nouveau "
            "projet (bouton « Nouveau » à gauche) avant d'enregistrer.\n\n"
        )
    # Plusieurs choix (cible, compétences) : ce que dit le chat REMPLACE l'ancien choix du projet
    # (sinon « pour les étudiants » s'ajoutait à « Grand public, Familles… » déjà enregistrés),
    # mais ce qu'il a compris dans les messages précédents se cumule (« on fait aussi du design »).
    dits = st.session_state.setdefault("chat_projet_multiples", {})
    for cle, valeur in trouves.items():
        if cle in memoire.MULTIPLES:
            dits[cle] = list(
                dict.fromkeys(
                    dits.get(cle, []) + [v.strip() for v in valeur.split(",") if v.strip()]
                )
            )
            valeur = ", ".join(dits[cle])
        brouillon[cle] = valeur
    if trouves:  # nouvelles clés : les champs du formulaire se recréent avec les valeurs comprises
        st.session_state.version_formulaire = st.session_state.get("version_formulaire", 0) + 1
    historique += [
        ("user", message),
        ("assistant", note + description.reponse(trouves, {**projet, **brouillon})),
    ]
    st.rerun()


RUBRIQUES_CAHIER = ["Fiche projet", "Équipe", "Documents", "Risques"]


def page_cahier() -> None:
    mem = memoire.charger()
    etape(
        1, "Démarrer un projet" + (f" : {mem['projet']['nom']}" if mem["projet"].get("nom") else "")
    )
    if demande := st.session_state.pop("rubrique_cahier_demandee", None):
        st.session_state.rubrique_cahier = demande
    st.session_state.setdefault("rubrique_cahier", "Fiche projet")
    rubrique = (
        st.segmented_control(
            "Rubrique", RUBRIQUES_CAHIER, key="rubrique_cahier", label_visibility="collapsed"
        )
        or "Fiche projet"
    )
    if rubrique == "Fiche projet":
        cahier_description(mem)
    elif rubrique == "Équipe":
        if not _sans_projet("l'équipe"):
            rubrique_equipe(mem)
    elif rubrique == "Documents":
        if not _sans_projet("la liste des documents"):
            documents_projet(mem)
    else:
        rubrique_risques(mem)
    if mem["projet"]:
        st.divider()
        bas = st.columns([2, 3], vertical_alignment="center")
        bas[0].page_link(
            PAGE_FAISA,
            label="Étape suivante : l'étude de faisabilité",
            icon=":material/arrow_forward:",
        )
        if gestion.phase(mem) >= 2:
            bas[1].caption(
                "L'étude est déjà faite. Si tu changes la fiche projet, relance-la pour mettre "
                "le verdict à jour."
            )


def _carte_membre(m: dict, chef: bool) -> str:
    icone, couleur = equipe.ROLES.get(m["role"], ((), "", "person", "#9aa3b2"))[2:]
    competences = "".join(
        f"<span>{html.escape(c.strip())}</span>" for c in m["competences"].split(",") if c.strip()
    )
    return (
        f'<div class="aipm-membre" style="--c:{couleur}"><span class="material-symbols-rounded">{icone}</span>'
        f"<div><b>{html.escape(m['nom'])}</b>{' 👑' if chef else ''}<br><small>{_(m['role'])}</small>"
        f'<div class="aipm-tags">{competences or "<i>" + _("compétences à préciser") + "</i>"}</div></div></div>'
    )


def _enregistrer_equipe(mem: dict, membres: list[dict], chef: str) -> None:
    membres = equipe.attribuer(membres, chef)
    mem["equipe"], mem["chef"] = (
        membres,
        equipe.chef_par_defaut(membres) if chef not in {m["nom"] for m in membres} else chef,
    )
    if membres:
        mem["projet"]["taille"] = equipe.taille(membres)
        if comp := equipe.competences_equipe(membres):
            mem["projet"]["competences"] = comp
    n = equipe.remplir_gantt(mem.get("gantt"), membres)
    memoire.noter(
        mem,
        "Équipe",
        f"{len(membres)} membre(s), chef de projet : {mem['chef'] or '?'}"
        + (f", {n} tâche(s) du Gantt attribuée(s)" if n else ""),
    )
    memoire.sauver(mem)
    st.session_state.version_equipe = st.session_state.get("version_equipe", 0) + 1
    st.session_state.message_flash = "Équipe enregistrée : rôles et chef de projet mis à jour."


def rubrique_equipe(mem: dict) -> None:
    illustration(
        "groups",
        "#3fb37f",
        "Ajoute ton équipe et ses compétences : Marcus propose les rôles et un chef.",
        ("person", "flag", "handshake"),
    )
    membres = equipe.membres_propres(mem.get("equipe", []))
    version = st.session_state.get("version_equipe", 0)
    roles = list(equipe.ROLES) + [equipe.ROLE_LIBRE]

    st.markdown(f"**{_('1. Les membres et leurs compétences')}**")
    lignes = [
        {
            "nom": m["nom"],
            "competences": [c.strip() for c in m["competences"].split(",") if c.strip()],
            "role": m["role"] if m["role"] != equipe.CHEF else "",
        }
        for m in membres
    ] or [
        {
            "nom": utilisateur()["nom"].split()[0] if utilisateur() else "",
            "competences": [],
            "role": "",
        }
    ]
    edite = st.data_editor(
        lignes,
        num_rows="dynamic",
        use_container_width=True,
        key=f"equipe_edit_{version}",
        column_order=["nom", "competences", "role"],
        column_config={
            "nom": st.column_config.TextColumn("Prénom", required=True, width="small"),
            "competences": st.column_config.MultiselectColumn(
                "Compétences",
                options=memoire.CHOIX["competences"],
                accept_new_options=True,
                width="large",
                help="Choisis dans la liste ou écris une compétence.",
            ),
            "role": st.column_config.SelectboxColumn(
                "Rôle",
                options=[r for r in roles if r != equipe.CHEF],
                help="Vide : Marcus le propose d'après les compétences.",
            ),
        },
    )
    saisis = equipe.membres_propres(
        [{**x, "competences": ", ".join(x.get("competences") or [])} for x in edite]
    )
    noms = [m["nom"] for m in saisis]

    st.markdown(f"**{_('2. Le chef de projet')}**")
    propose = equipe.chef_par_defaut(saisis)
    if noms:
        actuel = mem.get("chef") if mem.get("chef") in noms else propose
        chef = st.selectbox(
            "Chef de projet",
            noms,
            index=noms.index(actuel),
            key=f"chef_{version}",
            label_visibility="collapsed",
        )
        st.caption(
            ":material/auto_awesome: "
            + _("Proposé par Marcus : {}").format(propose)
            + f" ({_(equipe.pourquoi_chef(saisis, propose))})"
        )
    else:
        chef = ""
        st.caption(_("Ajoute au moins un membre."))
    b = st.columns([1, 1, 2])
    if b[0].button(
        "Enregistrer l'équipe",
        type="primary",
        icon=":material/save:",
        use_container_width=True,
        disabled=not noms,
    ):
        _enregistrer_equipe(mem, saisis, chef)
        st.rerun()
    if membres and b[1].button(
        "Reproposer les rôles",
        icon=":material/auto_awesome:",
        use_container_width=True,
        help="Efface les rôles choisis à la main et laisse Marcus les proposer.",
    ):
        _enregistrer_equipe(mem, [{**m, "role": ""} for m in saisis], chef)
        st.rerun()

    if not membres:
        return
    st.markdown(f"**{_('3. Qui fait quoi')}**")
    st.markdown(
        '<div class="aipm-membres">'
        + "".join(_carte_membre(m, m["nom"] == mem.get("chef")) for m in membres)
        + "</div>",
        unsafe_allow_html=True,
    )
    if manque := equipe.roles_manquants(membres):
        st.caption(
            ":material/smart_toy: "
            + _("Personne pour : {}. L'agent Marcus du domaine prend le relais.").format(
                ", ".join(_(r) for r in manque)
            )
        )
    aide_demarrage(mem, membres)


def aide_demarrage(mem: dict, membres: list[dict]) -> None:
    """Pour bien démarrer : la feuille de route du projet et la première semaine de chacun."""
    st.markdown(f"**{_('4. Pour bien démarrer')}**")
    phase = gestion.phase(mem)
    route = [
        ("Décrire le projet", bool(mem["projet"].get("idee")), PAGE_CAHIER),
        ("Former l'équipe et choisir le chef", bool(membres), PAGE_CAHIER),
        ("Lancer l'étude de faisabilité", phase >= 2, PAGE_FAISA),
        ("Planifier : Gantt et responsables", bool(mem.get("gantt")), PAGE_GESTION),
    ]
    cols = st.columns(len(route))
    for i, (col, (titre, fait, page)) in enumerate(zip(cols, route, strict=True), start=1):
        with col.container(border=True, key=f"route_{i}"):
            st.markdown(
                f"{':material/check_circle:' if fait else ':material/radio_button_unchecked:'} "
                f"**{i}.** {_(titre)}"
            )
            if not fait:
                st.page_link(page, label="Y aller", icon=":material/arrow_forward:")
    st.markdown(
        '<div class="aipm-semaine">'
        + "".join(
            f'<div style="--c:{equipe.ROLES.get(x["role"], ((), "", "person", "#9aa3b2"))[3]}"><b>{html.escape(x["nom"])}</b>'
            f"<small>{_(x['role'])}</small><ul>"
            + "".join(f"<li>{_(a)}</li>" for a in x["actions"])
            + "</ul></div>"
            for x in equipe.demarrage(membres)
        )
        + "</div>",
        unsafe_allow_html=True,
    )
    if st.button("Demander à Marcus un plan de démarrage", icon=":material/forum:"):
        st.session_state.question_exemple = (
            "Aide-nous à démarrer le projet : que doit faire chaque membre cette semaine, selon son rôle ? "
            "Équipe : " + equipe.resume(membres) + "."
        )
        st.session_state.chat_ouvert = True
        st.rerun()


def cahier_description(mem: dict) -> None:
    illustration(
        "edit_note",
        "#5b8def",
        "Décris ton projet une fois : les 5 agents s'y adaptent.",
        ("lightbulb", "groups", "euro"),
    )
    # Ce que l'étudiant a raconté dans le chat (pas encore enregistré) passe avant le projet enregistré
    brouillon = st.session_state.setdefault("brouillon_projet", {})
    p = {**mem["projet"], **brouillon}
    chat_projet(p, brouillon, mem["projet"])
    if not mem["projet"] and memoire.lister():
        st.info(
            "Nouveau projet : tes autres projets restent enregistrés (liste « Mes projets » en haut à droite)."
        )

    with st.container(border=True):
        st.markdown("**L'idée**")
        c1, c2 = st.columns([1, 2])
        valeurs = {
            "nom": c1.text_input(
                "Nom du projet",
                p.get("nom", ""),
                key=cle_champ("nom"),
                placeholder="Ex. : GreenBox",
            )
        }
        valeurs["idee"] = c2.text_input(
            "L'idée en une phrase *",
            p.get("idee", ""),
            key=cle_champ("idee"),
            placeholder="Ex. : un boîtier connecté qui prévient quand arroser ses plantes",
        )
        c1, c2 = st.columns(2)
        valeurs["type"] = liste("type", p.get("type", ""), c1)
        valeurs["cible"] = liste("cible", p.get("cible", ""), c2)
    with st.container(border=True):
        st.markdown("**L'équipe**")
        c1, c2 = st.columns([1, 2])
        valeurs["taille"] = liste("taille", p.get("taille", ""), c1)
        valeurs["competences"] = liste("competences", p.get("competences", ""), c2)
    with st.container(border=True):
        st.markdown("**Les moyens**")
        c1, c2, c3 = st.columns(3)
        valeurs["duree"] = liste("duree", p.get("duree", ""), c1)
        valeurs["budget"] = liste("budget", p.get("budget", ""), c2)
        valeurs["etape"] = liste("etape", p.get("etape", ""), c3)

    bas = st.columns([2, 3], vertical_alignment="center")
    if bas[0].button(
        "Enregistrer et passer à l'étude",
        type="primary",
        icon=":material/arrow_forward:",
        use_container_width=True,
    ):
        if not valeurs["idee"].strip():
            st.error("Écris au moins l'idée du projet en une phrase.")
        else:
            memoire.sauver_projet(valeurs)
            st.session_state.brouillon_projet, st.session_state.chat_projet = {}, []
            st.session_state.chat_projet_multiples = {}
            st.session_state.message_flash = (
                "Fiche projet enregistrée : place à l'étude de faisabilité."
            )
            st.switch_page(PAGE_FAISA)
    if mem["projet"]:
        bas[1].caption("Ce que les agents savent : " + memoire.resume_projet(mem))
        with st.popover("Supprimer ce projet", icon=":material/delete:"):
            st.write(
                f"Supprimer **{p.get('nom') or 'ce projet'}** et son plan ? Les autres projets restent."
            )
            if st.button("Oui, supprimer", type="primary"):
                memoire.oublier()
                oublier_ecran()
                st.rerun()


def documents_projet(mem: dict) -> None:
    """Documents de l'équipe (cahier des charges, comptes rendus…), lus par les agents (repris de PMA_Project)."""
    with st.container(border=True):
        st.markdown("**Documents du projet**")
        st.caption("PDF, Word, PowerPoint : les agents les lisent et les citent.")
        n = st.session_state.get("docs_n", 0)
        fichiers = st.file_uploader(
            "Ajouter des documents",
            type=["pdf", "docx", "pptx", "txt", "md"],
            accept_multiple_files=True,
            key=f"docs_{n}",
            label_visibility="collapsed",
        )
        if fichiers:
            ajoutes, erreurs = [], []
            for f in fichiers:
                try:
                    ajoutes.append(documents.ajouter(mem, documents.lire(f.name, f.getvalue())))
                except documents.DocumentIllisible as e:
                    erreurs.append(f"{f.name} : {e}")
            if ajoutes:
                memoire.noter(
                    mem,
                    "Documents",
                    f"{len(ajoutes)} document(s) importé(s) : " + ", ".join(ajoutes),
                )
                memoire.sauver(mem)
            st.session_state.docs_n = n + 1  # vide la zone de dépôt
            st.session_state.docs_msg = (ajoutes, erreurs)
            st.rerun()
        if msg := st.session_state.pop("docs_msg", None):
            if msg[0]:
                st.success(
                    f"{len(msg[0])} document(s) ajouté(s). Pose une question : les agents les liront."
                )
            for e in msg[1]:
                st.error(e)
        for d in mem.get("documents", []):
            c = st.columns([6, 1], vertical_alignment="center")
            c[0].markdown(
                f":material/description: **{d['nom']}** · {d['format']}, {len(d['blocs'])} extrait(s) "
                f"· ajouté le {d['date']}"
            )
            if c[1].button("Retirer", key=f"retirer_{d['nom']}", icon=":material/close:"):
                documents.retirer(mem, d["nom"])
                memoire.sauver(mem)
                st.rerun()


# ================================================================== 2. Étude de faisabilité
# Le Chef de projet confie l'étude à 4 sous-chefs, qui répartissent les sous-tâches entre leurs
# sous-agents puis lui remontent un bilan. Le Chef écrit la synthèse et son verdict décide de la suite.
def lancer_equipe(mem: dict, refaire: str | None) -> None:
    """Le Chef confie les sous-tâches service par service ; chaque sous-chef fait son bilan ; puis la synthèse.

    L'avancement s'affiche en direct ; à la fin, le verdict ouvre (ou non) la gestion de projet.
    """
    contexte = "Projet de l'utilisateur : " + memoire.resume_projet(mem)
    eteints = memoire.inactifs(mem)
    a_faire = [
        (a, c)
        for a, c in missions()
        if tache_active(mem, c["cle"]) and (not refaire or c["cle"] == refaire)
    ]
    services = list(dict.fromkeys(a.nom for a, _ in a_faire))
    etat = {
        "a_faire": {c["cle"] for _, c in a_faire},
        "faits": set(),
        "bilans_a_faire": {s for s in services if s != "Chef de projet"},
    }
    vue = st.empty()
    st.markdown("**En direct**")
    direct = st.empty()

    def afficher() -> None:
        faits, total = len(etat["faits"]), max(len(etat["a_faire"]), 1)
        if etat.get("phase") == "synthese":
            texte = _("Le Chef de projet rédige la synthèse et le verdict")
        elif etat.get("bilan"):
            texte = _("{} écrit le bilan de son service").replace("{}", _(etat["bilan"]))
        elif etat.get("en_cours"):
            c = PAR_CLE[etat["en_cours"]]
            texte = f"{_(c['agent'])} · {_(c['sous_agent'])}"
        else:
            texte = _("L'équipe se prépare")
        vue.progress(min(faits / total, 1.0), text=f"{faits}/{total} · {texte}")

    memoire.noter(
        mem,
        "Chef de projet",
        "lance l'équipe sur le projet"
        if not refaire
        else f"redemande : {PAR_CLE[refaire]['titre']}",
    )
    debut = time.time()
    try:
        for nom_service, agent_service in SERVICES:
            taches = [(a, c) for a, c in a_faire if a.nom == agent_service]
            if not taches:
                continue
            if agent_service != "Chef de projet":
                memoire.noter(
                    mem, "Chef de projet", f"confie le service {nom_service} à {agent_service}"
                )
            for agent, c in taches:
                etat["en_cours"] = c["cle"]
                afficher()
                with direct.container(border=True):
                    entete(agent.nom, f"{c['sous_agent']} — sous-tâche : {c['titre']}")
                    st.caption(f"« {c['mission']} »")
                    travail, lus = travail_des_autres(mem, c["cle"])
                    lus = [sans_emoji(t) for t in lus]
                    if lus:
                        st.caption("Lit d'abord le travail de ses collègues : " + ", ".join(lus))
                    memoire.noter(
                        mem, agent.nom, f"confie « {c['titre']} » au sous-agent {c['sous_agent']}"
                    )
                    lancer_agent(
                        agent,
                        c["mission"],
                        contexte + ("\n" + travail if travail else ""),
                        mem,
                        sous_agent=c["sous_agent"],
                        verifier=False,
                    )
                if c["cle"] in mem["tableau"]:
                    mem["tableau"][c["cle"]]["lus"] = lus
                etat["faits"].add(c["cle"])
                memoire.sauver(mem)
            etat["en_cours"] = None
            if agent_service != "Chef de projet":
                etat["bilan"] = agent_service
                afficher()
                with direct.container(border=True):
                    entete(agent_service, f"sous-chef — bilan du service {nom_service}")
                    zone = st.empty()
                    mem.setdefault("bilans", {})[agent_service] = bilan_service(
                        contexte,
                        mem["tableau"],
                        agent_service,
                        nom_service,
                        au_fil=lambda t, z=zone: z.markdown(t + " ▌"),
                    )
                etat["bilans_a_faire"].discard(agent_service)
                etat["bilan"] = None
                memoire.noter(
                    mem, agent_service, f"remet le bilan du service {nom_service} au Chef de projet"
                )
                memoire.sauver(mem)
        etat["phase"] = "synthese"
        afficher()
        with direct.container(border=True):
            entete("Chef de projet", "synthèse à partir des bilans des sous-chefs")
            zone = st.empty()
            mem["synthese"] = synthese(
                contexte,
                tableau_actif(mem),
                au_fil=lambda t, z=zone: z.markdown(t + " ▌"),
                bilans={a: b for a, b in mem.get("bilans", {}).items() if a not in eteints},
            )
        memoire.noter(mem, "Chef de projet", "a écrit la synthèse")
        mem["faisabilite"] = {
            **gestion.decision_etude(mem["synthese"]),
            "date": date.today().isoformat(),
        }
        if mem["faisabilite"]["decision"] == "go" and gestion.demarrer_gestion(mem):
            memoire.noter(
                mem, "Chef de projet", "Projet faisable : Gantt et risques de départ préparés"
            )
        memoire.sauver(mem)
    except HermesIndisponible as e:
        memoire.sauver(mem)
        st.error(f"Hermes ne répond pas : {e}")
        st.stop()
    st.session_state.message_flash = (
        f"L'équipe a fini en {(time.time() - debut) / 60:.0f} min : le verdict est rendu."
    )
    st.rerun()


def basculer(agent: str, cle: str | None = None) -> None:
    mem = memoire.charger()
    memoire.activer(mem, agent, st.session_state[cle or f"actif_{agent}"])


def interrupteurs_agents(mem: dict) -> None:
    """Interrupteurs : choisir les agents qui travaillent sur ce projet (le Chef reste toujours actif)."""
    eteints = memoire.inactifs(mem)
    with st.container(border=True):
        cols = st.columns([1.3, 1, 1, 1, 1], vertical_alignment="center")
        cols[0].markdown(
            '<div class="aipm-muted" style="font-size:.85rem"><b style="color:var(--aipm-fort)">Agents actifs</b>'
            "<br>Le Chef de projet dirige toujours.</div>",
            unsafe_allow_html=True,
        )
        for col, (_, agent) in zip(
            cols[1:], [s for s in SERVICES if s[1] != memoire.TOUJOURS_ACTIF]
        ):
            st.session_state[f"actif_{agent}"] = agent not in eteints
            col.toggle(
                agent.split()[0],
                key=f"actif_{agent}",
                on_change=basculer,
                args=(agent,),
                help=f"Désactivé : le {agent} ne travaille plus et ne répond plus pour ce projet.",
            )


def reinitialiser_projet(mem: dict) -> None:
    """« Réinitialiser projet » du schéma : on repart de la fiche, le plan et le pilotage sont effacés."""
    for cle, vide in (
        ("tableau", {}),
        ("bilans", {}),
        ("synthese", ""),
        ("gantt", []),
        ("risques", []),
        ("faisabilite", {}),
    ):
        mem[cle] = vide
    memoire.noter(mem, "Chef de projet", "Projet réinitialisé : étude, Gantt et risques effacés")
    memoire.sauver(mem)
    st.session_state.message_flash = (
        "Projet réinitialisé : revois la fiche projet puis relance l'étude."
    )


def verrou(texte: str, page, libelle: str) -> None:
    """Étape pas encore ouverte : on dit pourquoi et on renvoie vers l'étape à faire."""
    st.info(texte, icon=":material/lock:")
    st.page_link(page, label=libelle, icon=":material/arrow_forward:")


COULEURS_VERDICT = {
    "faisable": "#3fb37f",
    "reserves": "#e0a83a",
    "non_faisable": "#e5534b",
    "inconnu": "#9aa3b2",
}


def popover_reinitialiser(mem: dict, cle: str, zone=st) -> None:
    with zone.popover("Réinitialiser", icon=":material/restart_alt:", use_container_width=True):
        st.markdown("**Réinitialiser le projet**")
        st.caption(
            "Efface l'étude, le verdict, le Gantt et les risques. La fiche projet et ce que "
            "Marcus retient sont gardés."
        )
        if st.button("Oui, tout réinitialiser", type="primary", key=cle):
            reinitialiser_projet(mem)
            st.switch_page(PAGE_CAHIER)


ICONES_ETAT = {
    "bloque": ("block", "#e5534b"),
    "reserve": ("warning", "#e0a83a"),
    "ok": ("check_circle", "#3fb37f"),
}
NOMS_CHAMPS = {c: l for c, l, _ in memoire.CHAMPS}


def pourquoi_verdict(mem: dict, f: dict) -> None:
    """Pourquoi ce verdict : la raison du Chef, puis service par service ce qui bloque ou fait réserve."""
    raisons = gestion.raisons(mem)
    with st.container(border=True, key="pourquoi"):
        st.markdown("**" + _("Pourquoi ce verdict ?") + "**")
        if motif := gestion.raison_verdict(mem["synthese"]):
            st.markdown(f"{_('Raison principale (Chef de projet) :')} {motif}")
        lignes = []
        for r in raisons:
            icone, couleur = ICONES_ETAT[r["etat"]]
            a_revoir = (
                ", ".join(_(NOMS_CHAMPS[c]).lower() for c in r["leviers"])
                if r["etat"] != "ok"
                else ""
            )
            lignes.append(
                f'<div class="aipm-raison"><span class="material-symbols-rounded" style="color:{couleur}">{icone}</span>'
                f'<div><b>{_(r["service"])}</b> · <span style="color:{couleur}">{_(gestion.ETATS[r["etat"]])}</span>'
                f"<br>{html.escape(r['decision'])}"
                + (
                    f'<br><span class="aipm-muted">{_("Attention :")} {html.escape(r["attention"])}</span>'
                    if r["attention"]
                    else ""
                )
                + (
                    f'<br><span class="aipm-muted">{_("À revoir :")} {a_revoir}</span>'
                    if a_revoir
                    else ""
                )
                + "</div></div>"
            )
        if lignes:
            st.markdown("".join(lignes), unsafe_allow_html=True)
        elif not motif:
            st.caption(
                "Les bilans des services ne sont pas disponibles : relance l'étude pour les obtenir."
            )


PARAMETRES = [
    ("idee", "Périmètre"),
    ("duree", ""),
    ("budget", ""),
    ("taille", ""),
    ("competences", ""),
    ("cible", ""),
    ("type", ""),
]


def changer_parametres(mem: dict, ouvert: bool) -> None:
    """Changer les paramètres de départ de la fiche projet, puis relancer l'étude avec eux."""
    a_revoir = {c for r in gestion.raisons(mem) if r["etat"] != "ok" for c in r["leviers"]}
    p = mem["projet"]
    with st.expander(
        "Changer les paramètres de départ et relancer l'étude",
        icon=":material/tune:",
        expanded=ouvert,
    ):
        if a_revoir:
            st.caption(
                _("Les services signalent surtout :")
                + " "
                + ", ".join(_(NOMS_CHAMPS[c]).lower() for c in a_revoir)
                + "."
            )
        valeurs = {
            "idee": st.text_input(
                "L'idée en une phrase (réduire le périmètre si besoin)",
                p.get("idee", ""),
                key=cle_champ("idee"),
            )
        }
        c1, c2, c3 = st.columns(3)
        valeurs["duree"] = liste("duree", p.get("duree", ""), c1)
        valeurs["budget"] = liste("budget", p.get("budget", ""), c2)
        valeurs["taille"] = liste("taille", p.get("taille", ""), c3)
        c1, c2 = st.columns(2)
        valeurs["competences"] = liste("competences", p.get("competences", ""), c1)
        valeurs["cible"] = liste("cible", p.get("cible", ""), c2)
        valeurs["type"] = liste("type", p.get("type", ""), st)
        changes = {
            c: v for c, v in valeurs.items() if (v or "").strip() != (p.get(c) or "").strip()
        }
        if st.button(
            "Enregistrer et relancer l'étude",
            type="primary",
            icon=":material/restart_alt:",
            disabled=not changes or not valeurs["idee"].strip(),
            help="Garde la fiche projet avec ces nouveaux paramètres, efface l'ancienne étude et la relance.",
        ):
            memoire.sauver_projet({**p, **valeurs})
            mem = memoire.charger()
            memoire.noter(
                mem,
                "Chef de projet",
                "Paramètres changés : "
                + "; ".join(
                    f"{NOMS_CHAMPS[c]} : {p.get(c) or '—'} → {v or '—'}" for c, v in changes.items()
                ),
            )
            reinitialiser_projet(mem)
            st.session_state.version_formulaire = st.session_state.get("version_formulaire", 0) + 1
            st.session_state.lancer = "tout"
            st.session_state.message_flash = (
                "Nouveaux paramètres enregistrés : l'étude est relancée."
            )
            st.rerun()
        if not changes:
            st.caption("Change au moins un paramètre pour relancer l'étude.")


def decider(mem: dict, decision: str) -> None:
    mem["faisabilite"] = {
        **(mem.get("faisabilite") or gestion.decision_etude(mem["synthese"])),
        "decision": decision,
    }
    if decision == "go":
        gestion.demarrer_gestion(mem)
        memoire.noter(mem, "Chef de projet", "Gestion de projet démarrée")
    memoire.sauver(mem)


def page_faisabilite() -> None:
    mem = memoire.charger()
    nom = mem["projet"].get("nom", "")
    etape(2, "Étude de faisabilité" + (f" : {nom}" if nom else ""))
    if not mem["projet"]:
        verrou(
            "Décris d'abord ton projet : l'étude part de sa fiche.",
            PAGE_CAHIER,
            "Étape 1 : démarrer un projet",
        )
        return

    demande = st.session_state.pop("lancer", None)
    # Pas d'étape « lancer » : sans verdict, l'étude démarre (ou reprend) dès l'arrivée sur la page.
    # Une seule fois par projet et par session, pour ne pas boucler si le modèle ne répond pas.
    deja = st.session_state.setdefault("etude_auto", set())
    auto = not mem.get("synthese") and memoire.actif() not in deja
    if (demande or auto) and not modele_pret():
        st.error(
            "Ollama ne répond pas : lance l'application Ollama, l'étude démarrera ensuite toute seule.",
            icon=":material/power_off:",
        )
        return
    if demande or auto:
        deja.add(memoire.actif())
        lancer_equipe(mem, None if demande in (None, "tout") else demande)  # finit par st.rerun()

    if not mem.get("synthese"):
        st.warning("L'étude s'est arrêtée avant le verdict.", icon=":material/hourglass_empty:")
        if st.button("Reprendre l'étude", type="primary", icon=":material/play_arrow:"):
            st.session_state.lancer = "tout"
            st.rerun()
        return

    haut = st.columns([4, 1.3, 1.3], vertical_alignment="center")
    if haut[1].button(
        "Relancer",
        icon=":material/refresh:",
        use_container_width=True,
        help="Refait toute l'étude avec la fiche projet actuelle.",
    ):
        st.session_state.lancer = "tout"
        st.rerun()
    popover_reinitialiser(mem, "reinit_haut", haut[2])

    f = mem.get("faisabilite") or gestion.decision_etude(mem["synthese"])
    st.markdown(
        f'<div class="aipm-verdict" style="--c:{COULEURS_VERDICT[f["verdict"]]}">'
        f"<span>{_('Verdict de l’étude')}</span><b>{_(gestion.VERDICTS[f['verdict']])}</b></div>",
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        entete("Chef de projet", "Synthèse et prochaines étapes")
        st.markdown(agents_en_gras(mem["synthese"]))
    if mem.get("bilans"):
        with st.expander(
            f"Bilans des sous-chefs ({len(mem['bilans'])})", icon=":material/summarize:"
        ):
            for agent, bilan in mem["bilans"].items():
                entete(agent, "bilan du service")
                st.markdown(bilan)

    if f["verdict"] != "faisable":
        pourquoi_verdict(mem, f)

    if f.get("decision") == "go":
        st.success(
            "Le projet est faisable : la gestion de projet est ouverte. Marcus a préparé le Gantt et les "
            "risques de départ à partir de la fiche projet et de la base de connaissances.",
            icon=":material/rocket_launch:",
        )
        bas = st.columns([2, 1, 1])
        bas[0].page_link(
            PAGE_GESTION, label="Étape 3 : gestion de projet", icon=":material/arrow_forward:"
        )
        with bas[1].popover(
            "Journal de l'étude", icon=":material/history:", use_container_width=True
        ):
            journal(mem, 40)
        if f["verdict"] == "reserves":
            changer_parametres(mem, ouvert=False)
    elif f["verdict"] == "non_faisable":
        st.error(
            "Le projet n'est pas faisable en l'état : change les paramètres de départ ci-dessous "
            "(durée, budget, périmètre, équipe) et relance l'étude.",
            icon=":material/block:",
        )
        changer_parametres(mem, ouvert=True)
    else:
        st.warning(
            "Le Chef de projet n'a pas tranché clairement. Lis la synthèse, puis décide avec ton équipe.",
            icon=":material/help:",
        )
        choix = st.columns(2)
        if choix[0].button(
            "C'est faisable : démarrer la gestion de projet",
            type="primary",
            icon=":material/rocket_launch:",
            use_container_width=True,
        ):
            decider(mem, "go")
            st.switch_page(PAGE_GESTION)
        if choix[1].button(
            "Pas faisable : réinitialiser", icon=":material/restart_alt:", use_container_width=True
        ):
            reinitialiser_projet(mem)
            st.switch_page(PAGE_CAHIER)
        changer_parametres(mem, ouvert=False)


# ================================================================== Plan du projet


ICONES_CASE = {
    "cadrage": "target",
    "planning": "calendar_month",
    "methode": "groups",
    "risques": "warning",
    "faisabilite": "fact_check",
    "technologies": "memory",
    "mvp": "build",
    "marche": "storefront",
    "concurrence": "compare_arrows",
    "pitch": "campaign",
    "budget": "euro",
    "financement": "savings",
    "rentabilite": "trending_up",
    "statut": "account_balance",
    "propriete": "verified_user",
    "rgpd": "shield_lock",
}


def carte_mission(c: dict, case: dict | None) -> None:
    """Une sous-tâche en lecture rapide : icône, titre, 3 points (ou un tableau court), un exemple ;
    le texte complet et les sources sont dans « Lire tout »."""
    with st.container(border=True, key=f"case_{c['cle']}"):
        tete = st.columns([8, 1], vertical_alignment="center")
        tete[0].markdown(
            f'<div class="aipm-case-titre" style="--c:{STYLE.get(c["agent"], ("", "#5b8def"))[1]}"><span class="material-symbols-rounded">'
            f"{ICONES_CASE.get(c['cle'], 'task_alt')}</span><b>{_(c['titre'])}</b></div>",
            unsafe_allow_html=True,
        )
        if tete[1].button(
            "",
            key=f"refaire_{c['cle']}",
            type="tertiary",
            icon=":material/refresh:",
            help=f"Redemander cette sous-tâche au sous-agent {c['sous_agent']}",
        ):
            st.session_state.lancer = c["cle"]
            st.switch_page(PAGE_FAISA)
        if not case:
            st.caption(_("Pas encore traité"))
            return
        bref = gestion.en_bref(case["texte"])
        if bref["table"]:
            st.markdown(propre(bref["table"]))
        if bref["points"]:
            st.markdown(
                '<ul class="aipm-points">'
                + "".join(f"<li>{html.escape(x)}</li>" for x in bref["points"])
                + "</ul>",
                unsafe_allow_html=True,
            )
        if bref["exemple"]:
            st.markdown(
                f'<div class="aipm-exemple"><span class="material-symbols-rounded">lightbulb</span>'
                f"<span><b>{_('Exemple :')}</b> {html.escape(bref['exemple'])}</span></div>",
                unsafe_allow_html=True,
            )
        if case["alerte"]:
            st.caption(":material/warning: " + case["alerte"])
        with st.expander("Lire tout", icon=":material/article:"):
            st.markdown(propre(case["texte"]))
            st.caption(
                " · ".join(
                    [c["sous_agent"], case["date"]]
                    + (
                        [_("Sources :") + " " + " · ".join(dict.fromkeys(case["sources"]))]
                        if case["sources"]
                        else []
                    )
                )
            )


ICONES_BILAN = (
    ("D[ée]cision", "gavel", "Décision", "#5b8def"),
    ("D'abord", "flag", "D'abord", "#3fb37f"),
    ("Attention", "warning", "Attention", "#e0a83a"),
)


def tuiles_bilan(bilan: str) -> None:
    """Le bilan d'un sous-chef en 3 tuiles courtes : Décision, D'abord, Attention."""
    tuiles = []
    for motif, icone, titre, couleur in ICONES_BILAN:
        if texte := gestion._ligne_bilan(bilan, motif):
            tuiles.append(
                f'<div class="aipm-tuile" style="--c:{couleur}"><span class="material-symbols-rounded">{icone}</span>'
                f"<b>{_(titre)}</b><span>{html.escape(gestion._phrase(texte, 140))}</span></div>"
            )
    if tuiles:
        st.markdown(
            '<div class="aipm-tuiles">' + "".join(tuiles) + "</div>", unsafe_allow_html=True
        )
    else:
        st.markdown(bilan)


def actions_synthese(synthese: str) -> None:
    """La synthèse du Chef en cartes : le verdict, puis les 5 prochaines actions numérotées."""
    actions = []
    for l in synthese.splitlines():
        if m := re.match(r"^\s*(\d)[.)]\s*(.+)$", l):
            texte = re.sub(r"\*\*", "", m.group(2))
            qui = re.search(r"[\[(]([^\[\]()]{4,25})[\])]\s*\.?$", texte)
            agent = (
                agents_en_gras(qui.group(0)).replace("— ", "").replace("**", "").strip(" .()[]")
                if qui
                else ""
            )
            actions.append(
                (m.group(1), texte[: qui.start()].strip(" .—-") if qui else texte, agent)
            )
    if not actions:
        st.markdown(agents_en_gras(synthese))
        return
    cartes = "".join(
        f'<div class="aipm-action" style="--c:{STYLE.get(agent, ("", "#5b8def"))[1]}">'
        f'<span class="aipm-num">{n}</span><span>{html.escape(texte)}'
        + (f"<br><small>{html.escape(_(agent))}</small>" if agent else "")
        + "</span></div>"
        for n, texte, agent in actions
    )
    st.markdown(f'<div class="aipm-actions">{cartes}</div>', unsafe_allow_html=True)


RUBRIQUES_PROJET = ["Plan", "Charte", "Gantt", "WBS", "Outils"]


def page_gestion() -> None:
    mem = memoire.charger()
    nom = mem["projet"].get("nom", "")
    etape(3, "Gestion de projet" + (f" : {nom}" if nom else ""))
    ph = gestion.phase(mem)
    if ph < 3:
        if ph == 0:
            verrou("Décris d'abord ton projet.", PAGE_CAHIER, "Étape 1 : démarrer un projet")
        else:
            verrou(
                "La gestion de projet s'ouvre quand l'étude de faisabilité conclut que le projet est faisable.",
                PAGE_FAISA,
                "Étape 2 : étude de faisabilité",
            )
        return
    f = mem.get("faisabilite") or gestion.decision_etude(mem["synthese"])
    if not f.get("demarre"):  # 1re ouverture : Gantt et risques de départ
        gestion.demarrer_gestion(mem)
        mem["faisabilite"] = {**f, "demarre": date.today().isoformat()}
        memoire.noter(mem, "Chef de projet", "Gestion de projet démarrée")
        memoire.sauver(mem)
    illustration(
        "rocket_launch",
        "#8e6bd8",
        "Ton projet, piloté pas à pas. Tout se modifie.",
        ("view_timeline", "account_tree", "warning", "hub"),
    )
    if demande := st.session_state.pop("rubrique_projet_demandee", None):
        st.session_state.rubrique_projet = demande
    st.session_state.setdefault("rubrique_projet", "Plan")
    rubrique = (
        st.segmented_control(
            "Rubrique", RUBRIQUES_PROJET, key="rubrique_projet", label_visibility="collapsed"
        )
        or "Plan"
    )
    {
        "Plan": rubrique_plan,
        "Charte": rubrique_charte,
        "Gantt": rubrique_gantt,
        "WBS": rubrique_wbs,
        "Outils": rubrique_outils,
    }[rubrique](mem, nom)


def rubrique_plan(mem: dict, nom: str) -> None:
    faites, total = avancement(mem)
    st.progress(faites / total, text=f"{faites} sous-tâches sur {total} traitées par l'étude")
    st.markdown("**" + _("Tes 5 prochaines actions") + "**")
    actions_synthese(mem["synthese"])

    domaines = [(d, a) for d, a in DOMAINES if a not in memoire.inactifs(mem)]
    onglets = st.tabs(
        [
            f"{domaine}  ({sum(c['cle'] in mem['tableau'] for c in CASES if c['agent'] == agent and tache_active(mem, c['cle']))}/"
            f"{sum(c['agent'] == agent and tache_active(mem, c['cle']) for c in CASES)})"
            for domaine, agent in domaines
        ]
    )
    for onglet, (_domaine, agent) in zip(onglets, domaines):
        with onglet:
            entete(agent, ROLES.get(agent, ""))
            if bilan := mem.get("bilans", {}).get(agent):
                tuiles_bilan(bilan)
            cases = [c for c in CASES if c["agent"] == agent and tache_active(mem, c["cle"])]
            for i in range(0, len(cases), 2):
                cols = st.columns(2)
                for col, c in zip(cols, cases[i : i + 2]):
                    with col:
                        carte_mission(c, mem["tableau"].get(c["cle"]))
            coupees = [
                c["titre"] for c in CASES if c["agent"] == agent and not tache_active(mem, c["cle"])
            ]
            if coupees:
                st.caption(
                    "Sous-tâche(s) désactivée(s) pour ce projet : "
                    + ", ".join(coupees)
                    + ". Réactive-les dans la barre de gauche (L'équipe)."
                )

    st.write("")
    bas = st.columns([1, 1, 1, 1])
    with bas[0]:
        telecharger_plan(mem, nom)
    with bas[1]:
        bouton_word(mem, nom, key="word_plan")
    with bas[2].popover("Journal des agents", icon=":material/history:", use_container_width=True):
        journal(mem, 30)
    bas[3].button(
        "Poser une question",
        icon=":material/forum:",
        on_click=ouvrir_chat,
        use_container_width=True,
    )


def rubrique_charte(mem: dict, nom: str) -> None:
    st.caption(_("Les engagements de l'équipe, mis à jour tout seuls."))
    texte = gestion.charte(mem, _)
    with st.container(border=True):
        st.markdown(texte)
    st.download_button(
        "Télécharger la charte (Markdown)",
        texte,
        file_name=f"charte_{(nom or 'projet').replace(' ', '_')}.md",
        mime="text/markdown",
        icon=":material/download:",
    )


def rubrique_wbs(mem: dict, nom: str) -> None:
    st.caption(_("Le travail découpé par phase. ✓ : déjà préparé par l'étude."))
    lignes = [
        {
            **l,
            "intitule": l["intitule"] if l["niveau"] == 1 else _(l["intitule"]),
            "livrable": _(l["livrable"]),
        }
        for l in gestion.wbs(mem)
    ]
    c = THEME["css"]
    st.graphviz_chart(
        gestion.wbs_dot(lignes, bord=c["accent"], texte=c["fort"], fond=c["carte"]),
        use_container_width=True,
    )
    with st.expander("Détail : livrables, responsables, statuts", icon=":material/table_rows:"):
        st.dataframe(
            [
                {
                    "Code": l["code"],
                    "Lot": ("    " * (l["niveau"] - 1)) + l["intitule"],
                    "Livrable": l["livrable"],
                    "Responsable": _(l["responsable"]),
                    "Statut": _(l["statut"]),
                    "Préparé par l'étude": "✓" if l.get("etude") else "",
                }
                for l in lignes
            ],
            hide_index=True,
            use_container_width=True,
        )
    st.download_button(
        "Télécharger le WBS (CSV)",
        gestion.wbs_csv(gestion.wbs(mem)),
        file_name=f"wbs_{(nom or 'projet').replace(' ', '_')}.csv",
        mime="text/csv",
        icon=":material/download:",
    )


def rubrique_outils(mem: dict, nom: str) -> None:
    section_jira(mem, nom)

    st.subheader("Slack")
    texte = slack.message(mem)
    if msg := st.session_state.pop("slack_msg", None):
        getattr(st, msg[0])(msg[1])
    if slack.configure():
        if st.button(
            "Envoyer le point d'avancement dans Slack", type="primary", icon=":material/send:"
        ):
            try:
                slack.envoyer(texte)
            except slack.SlackErreur as e:
                st.session_state.slack_msg = ("error", str(e))
            else:
                memoire.noter(mem, "Slack", "Point d'avancement envoyé")
                memoire.sauver(mem)
                st.session_state.slack_msg = (
                    "success",
                    "Message envoyé dans le canal Slack de l'équipe.",
                )
            st.rerun()
    else:
        st.caption("Pas de webhook Slack (`AIPM_SLACK_WEBHOOK` dans `.env`) : copie le message.")
    st.code(texte, language=None, wrap_lines=True)

    st.subheader("Google Agenda")
    st.download_button(
        "Fichier agenda (.ics) : tâches et jalons",
        agenda.ics(mem),
        file_name=f"agenda_{(nom or 'projet').replace(' ', '_')}.ics",
        mime="text/calendar",
        icon=":material/calendar_month:",
    )
    st.caption("Google Agenda > Paramètres > Importer. Ou jalon par jalon :")
    for j in agenda.jalons(mem):
        ligne = st.columns([1, 4, 2], vertical_alignment="center")
        ligne[0].markdown(f"**{j['jour']:%d/%m/%Y}**")
        ligne[1].markdown(
            f"{_(j['titre'].split(' : ', 1)[1]) if ' : ' in j['titre'] else j['titre']} "
            f"<span class='aipm-muted'>· {_(j['tache'])}</span>",
            unsafe_allow_html=True,
        )
        ligne[2].link_button(
            "Ajouter à Google Agenda", j["lien"], icon=":material/event:", use_container_width=True
        )


# ================================================================== 3. Questions
def chatbot() -> None:
    """Assistant flottant, en bas à droite de toutes les pages : il s'ouvre et se ferme d'un clic,
    et le bon agent répond à la question pour le projet ouvert."""
    ouvert = st.session_state.get("chat_ouvert", False)
    with st.container(key="chatbot_bouton"):
        st.button(
            "Fermer" if ouvert else "Une question ?",
            key="chatbot_ouvrir",
            type="primary",
            icon=":material/close:" if ouvert else ":material/forum:",
            on_click=basculer_chat,
            help="L'assistant : pose une question, le bon agent répond pour ton projet.",
        )
    if ouvert:
        with st.container(key="chatbot_panneau"):
            chatbot_contenu()


def chatbot_contenu() -> None:
    mem = memoire.charger()
    nom = mem["projet"].get("nom", "")
    eteints = memoire.inactifs(mem)
    agents = [a for a in agents_disponibles() if a.nom not in eteints]
    if st.session_state.get("force") in eteints:
        st.session_state.force = "Automatique"
    tete = st.columns([2.4, 2.4, 0.7], vertical_alignment="center")
    tete[0].markdown("**Assistant Marcus**")
    tete[1].selectbox(
        "Qui répond ?",
        ["Automatique"] + [a.nom for a in agents],
        key="force",
        label_visibility="collapsed",
        help="Automatique : le Chef de projet choisit le bon agent selon ta question.",
    )
    if tete[2].button(
        "",
        key="chat_effacer",
        icon=":material/delete_sweep:",
        type="tertiary",
        help="Effacer la conversation",
        disabled=not st.session_state.messages,
    ):
        st.session_state.messages = []
        st.rerun()
    st.markdown(
        '<p class="aipm-muted" style="font-size:.85rem;margin:-.3rem 0 .2rem">'
        + (
            f"Les agents répondent pour <b>{nom or 'ton projet'}</b>. Tu peux enchaîner : « et pour le budget ? »"
            if mem["projet"]
            else "Astuce : décris d'abord ton projet pour des réponses adaptées."
        )
        + "</p>",
        unsafe_allow_html=True,
    )
    fil = st.container(height=400, border=False)
    with fil:
        if st.session_state.get("demo"):
            deja = {m["question"] for m in st.session_state.messages}
            with st.expander(
                "Scénario de démo",
                icon=":material/slideshow:",
                expanded=len(deja & {q for q, _ in DEMO}) < len(DEMO),
            ):
                for i, (q, montre) in enumerate(DEMO, 1):
                    c1, c2 = st.columns([5, 1], vertical_alignment="center")
                    c1.markdown(
                        f"**{i}.** {q}  \n<span class='aipm-muted' style='font-size:.85rem'>{montre}</span>",
                        unsafe_allow_html=True,
                    )
                    if c2.button(
                        "Poser" if q not in deja else "Refaire",
                        key=f"demo_{i}",
                        use_container_width=True,
                    ):
                        st.session_state.question_exemple = q
                        st.rerun()
                if st.button("Quitter le mode démo", type="tertiary"):
                    st.session_state.demo = False
                    st.rerun()
        elif not st.session_state.messages:
            exemples = [
                q.format(nom=nom)
                for a, q in (QUESTIONS_PROJET if nom else QUESTIONS).items()
                if a not in eteints
            ]
            st.caption("Exemples")
            for i, q in enumerate(exemples):
                if st.button(q, key=f"ex_{i}", use_container_width=True):
                    st.session_state.question_exemple = q
                    st.rerun()

        for idx, msg in enumerate(st.session_state.messages):
            with st.chat_message("user", avatar=":material/person:"):
                st.markdown(msg["question"])
            with st.chat_message("assistant", avatar=":material/hub:"):
                if msg.get("compris"):
                    st.caption(msg["compris"])
                if msg.get("note"):
                    st.info(msg["note"])
                for r in msg["reponses"]:
                    afficher_reponse(idx, r, msg["question"])

    dictee = micro("dictee_questions")
    question = (
        st.chat_input(
            "Écris ta question… Ex. : combien va me coûter mon projet ?", key="chat_question"
        )
        or st.session_state.pop("question_exemple", None)
        or dictee
    )
    if not question:
        return
    with fil:
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(question)
        with st.chat_message("assistant", avatar=":material/hub:"):
            # Mémoire : les décisions dites dans la question sont retenues AVANT de répondre,
            # pour que les agents en tiennent compte dès maintenant (et aux prochaines questions).
            # En anglais, la question est ramenée en mots français pour choisir l'agent et chercher
            # dans les fiches ; le modèle reçoit la question d'origine et répond en anglais.
            question_fr = langue.vers_francais(question)
            retenus = [f for f in memoire.extraire_faits(question_fr) if memoire.retenir(mem, f)]
            if retenus and mem["projet"]:
                memoire.sauver(mem)
                st.session_state.message_flash = "Retenu pour ce projet : " + " ; ".join(retenus)
            contexte = contexte_question(mem)
            force = st.session_state.get("force", "Automatique")
            # Agent d'accueil : déchiffre le message, reconnaît l'intention, choisit l'agent
            g = aiguiller(question_fr, None if force == "Automatique" else force, eteints)
            choisis, claire = g.agents, g.question or question_fr
            compris = (
                f"Compris : {g.compris}."
                if g.compris
                else (f"Compris : « {g.question} »" if g.question else "")
            )
            if langue.anglais():
                compris = ""  # la reformulation française n'aiderait pas le lecteur
            if compris:
                st.caption(compris)
            ecartes = [a.nom for a in choisis if a.nom in eteints]
            choisis = [a for a in choisis if a.nom not in eteints]
            note = ""
            if ecartes and not choisis:
                note = (
                    f"Cette question relève du {' et du '.join(ecartes)}, désactivé pour ce projet "
                    "(barre de gauche, « L'équipe »). Le Chef de projet répond à sa place."
                )
                st.info(note)
                choisis = [a for a in agents_disponibles() if a.nom == memoire.TOUJOURS_ACTIF]
            # Même calcul chez deux agents (cotisations : Comptable et Juriste) : un seul le fait
            if (
                len(avec_outil := [a for a in choisis if calculer(a.outils, question_fr, contexte)])
                > 1
            ):
                choisis = [a for a in choisis if a not in avec_outil[1:]]
            reponses = [] if choisis else [reponse_hors_sujet(question_fr)]
            if len(choisis) > 1:
                memoire.noter(
                    mem,
                    "Chef de projet",
                    "partage la question entre " + " et ".join(a.nom for a in choisis),
                )
            for agent in choisis:
                entete(agent.nom, "écrit…")
                reponses.append(
                    lancer_agent(
                        agent,
                        claire,
                        contexte,
                        mem,
                        g.sous_agent if len(choisis) == 1 and agent in g.agents else None,
                        originale=question if langue.anglais() else None,
                    )
                )
            memoire.sauver(mem)
            st.session_state.messages.append(
                {"question": question, "reponses": reponses, "note": note, "compris": compris}
            )
            st.rerun()


# ================================================================== comptes : connexion et administration
def utilisateur() -> dict | None:
    return st.session_state.get("utilisateur")


def est_admin() -> bool:
    return bool(utilisateur()) and utilisateur()["role"] == "admin"


def _dossier_session():
    """Chaque compte travaille dans son propre dossier de projets."""
    u = utilisateur()
    return comptes.dossier(u["identifiant"]) if u else comptes.DOSSIERS / "_personne"


memoire.choisir_dossier(_dossier_session)


def tableau_traduit(lignes: list[dict], champs: tuple, options=()) -> tuple[list[dict], callable]:
    """Pour un tableau modifiable : les valeurs françaises de ces colonnes s'affichent dans la langue
    choisie, et `retour` remet en français ce qui revient du tableau (le projet reste enregistré en français)."""
    if not langue.anglais():
        return lignes, lambda edites: edites
    connus = {l[c] for l in lignes for c in champs if isinstance(l.get(c), str)} | set(options)
    inverse = {_(v): v for v in connus}

    def changer(liste, f):
        return [{**l, **{c: f(l[c]) for c in champs if isinstance(l.get(c), str)}} for l in liste]

    return changer(lignes, _), lambda edites: changer(edites, lambda v: inverse.get(v, v))


def se_deconnecter() -> None:
    theme, choix_langue = st.session_state.get("theme"), st.session_state.get("langue")
    st.session_state.clear()
    st.session_state.theme, st.session_state.langue = theme, choix_langue


def changer_langue() -> None:
    st.session_state.langue = "en" if st.session_state.get("langue") == "fr" else "fr"
    garder_preference("langue", st.session_state.langue)


def selecteur_theme() -> None:
    """Boutons langue et soleil / lune fixés en haut à droite, sur toutes les pages."""
    st.markdown(
        "<style>.st-key-theme_haut {position:fixed; top:.55rem; right:3.6rem; z-index:999991; "
        "width:auto !important;} .st-key-theme_haut button {padding:.25rem .6rem; min-height:2.2rem;}"
        "</style>",
        unsafe_allow_html=True,
    )
    autre = "en" if langue.actuelle() == "fr" else "fr"
    st.markdown(
        "<style>.st-key-langue_haut {position:fixed; top:.55rem; right:6.4rem; z-index:999991; "
        "width:auto !important;} .st-key-langue_haut button {padding:.25rem .6rem; min-height:2.2rem; "
        "font-weight:600; letter-spacing:.04em;}"
        "</style>",
        unsafe_allow_html=True,
    )
    with st.container(key="langue_haut"):
        st.button(
            autre.upper(),
            on_click=changer_langue,
            key="bouton_langue",
            help="Passer en anglais" if autre == "en" else "Passer en français",
        )
    sombre = st.session_state.theme == "Sombre"
    with st.container(key="theme_haut"):
        st.button(
            "",
            key="bouton_theme",
            on_click=basculer_theme,
            icon=":material/light_mode:" if sombre else ":material/dark_mode:",
            help="Passer en mode clair" if sombre else "Passer en mode sombre",
        )


def page_connexion() -> None:
    """Deux accès (utilisateur / admin), chacun avec « Se connecter » et « Créer un compte »."""
    st.markdown(
        '<style>[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], '
        '[data-testid="stExpandSidebarButton"] {display:none}</style>',
        unsafe_allow_html=True,
    )
    selecteur_theme()
    centre = st.columns([1, 1.4, 1])[1]
    centre.image(str(LOGOS / THEME["logo"]), width=320)
    acces = (
        centre.segmented_control(
            "Accès",
            ["Utilisateur", "Admin"],
            default="Utilisateur",
            key="acces",
            label_visibility="collapsed",
            width="stretch",
        )
        or "Utilisateur"
    )
    admin = acces == "Admin"
    centre.caption(
        "Gère les comptes et suit les projets de tous."
        if admin
        else "Prépare ton projet avec l'équipe d'agents."
    )
    connexion, inscription = centre.tabs(["Se connecter", "Créer un compte"])

    with connexion.form(f"connexion_{acces}"):
        ident = st.text_input("Identifiant", key=f"cx_id_{acces}")
        mdp = st.text_input("Mot de passe", type="password", key=f"cx_mdp_{acces}")
        if st.form_submit_button(
            "Se connecter" + (" en admin" if admin else ""),
            type="primary",
            icon=":material/login:",
            use_container_width=True,
        ):
            compte = comptes.connecter(ident, mdp)
            if not compte:
                time.sleep(1)  # ralentit qui essaierait des mots de passe au hasard
                st.error("Identifiant ou mot de passe incorrect.")
            elif admin and compte["role"] != "admin":
                st.error("Ce compte n'a pas l'accès admin. Utilise l'accès Utilisateur.")
            else:
                st.session_state.utilisateur = compte
                st.rerun()

    if admin and comptes.nb_admins():
        inscription.info(
            "Un administrateur existe déjà. Pour avoir l'accès admin, crée un compte "
            "utilisateur et demande-lui de te passer administrateur (page Administration).",
            icon=":material/lock:",
        )
        return
    if admin:
        inscription.caption(
            "Aucun administrateur pour l'instant : ce compte sera le premier. "
            "Les projets déjà enregistrés sur ce PC lui seront rattachés."
        )
    with inscription.form(f"inscription_{acces}", clear_on_submit=False):
        nom = st.text_input("Ton nom", placeholder="Ex. : Nour", key=f"in_nom_{acces}")
        ident = st.text_input(
            "Identifiant",
            placeholder="Ex. : nour",
            key=f"in_id_{acces}",
            help="Sert à se connecter : lettres sans accent, chiffres, « . », « - » ou « _ ».",
        )
        mdp = st.text_input(
            "Mot de passe",
            type="password",
            key=f"in_mdp_{acces}",
            help=f"Au moins {comptes.MDP_MIN} caractères.",
        )
        mdp2 = st.text_input("Confirme le mot de passe", type="password", key=f"in_mdp2_{acces}")
        if st.form_submit_button(
            "Créer mon compte" + (" admin" if admin else ""),
            type="primary",
            icon=":material/person_add:",
            use_container_width=True,
        ):
            if mdp != mdp2:
                st.error("Les deux mots de passe ne sont pas les mêmes.")
            else:
                try:
                    comptes.creer(ident, nom, mdp, "admin" if admin else "utilisateur")
                except comptes.ErreurCompte as e:
                    st.error(str(e))
                else:
                    st.session_state.utilisateur = comptes.connecter(ident, mdp)
                    st.rerun()


def _appliquer(action, *args, succes: str) -> None:
    try:
        action(*args)
    except comptes.ErreurCompte as e:
        st.error(str(e))
    else:
        st.session_state.message_flash = succes
        st.rerun()


def page_admin() -> None:
    if not est_admin():
        st.error("Cette page est réservée aux administrateurs.")
        return
    st.title("Administration")
    st.markdown(
        "<div class=\"aipm-muted\">Les comptes de l'appli et l'avancement de chacun. Tout reste sur "
        "ce PC (data/comptes.json) ; les mots de passe sont chiffrés.</div>",
        unsafe_allow_html=True,
    )
    st.write("")
    tous = comptes.lister()
    projets = {c["identifiant"]: comptes.projets_de(c["identifiant"]) for c in tous}
    termines = sum(
        1
        for liste_p in projets.values()
        for p in liste_p
        if (a := avancement(p["memoire"]))[0] == a[1]
    )
    m = st.columns(4)
    m[0].metric("Comptes", len(tous))
    m[1].metric("Administrateurs", sum(c["role"] == "admin" for c in tous))
    m[2].metric("Projets", sum(len(v) for v in projets.values()))
    m[3].metric("Plans complets", termines)

    st.subheader("Comptes")
    moi = utilisateur()["identifiant"]
    for c in tous:
        ident = c["identifiant"]
        with st.container(border=True):
            col = st.columns([3.2, 1.6, 1.4, 1.2], vertical_alignment="center")
            col[0].markdown(f"**{c['nom']}** · `{ident}`" + (" · toi" if ident == moi else ""))
            col[0].caption(
                f"Créé le {c.get('cree', '?')} · dernière connexion : "
                f"{c.get('derniere_connexion') or 'jamais'}"
            )
            couleur = "var(--aipm-accent)" if c["role"] == "admin" else "var(--aipm-muted)"
            col[1].markdown(
                f'<span class="aipm-badge"><span class="aipm-pt" style="background:{couleur}"></span>'
                f"{comptes.ROLES[c['role']]}</span>",
                unsafe_allow_html=True,
            )
            col[2].caption(f"{len(projets[ident])} projet(s)")
            with col[3].popover("Gérer", icon=":material/settings:", use_container_width=True):
                role = st.radio(
                    "Rôle",
                    list(comptes.ROLES),
                    format_func=comptes.ROLES.get,
                    key=f"adm_role_{ident}",
                    index=list(comptes.ROLES).index(c["role"]),
                    horizontal=True,
                )
                if st.button(
                    "Changer le rôle", key=f"adm_brole_{ident}", disabled=role == c["role"]
                ):
                    _appliquer(comptes.changer_role, ident, role, succes=f"Rôle de {ident} changé.")
                st.divider()
                mdp = st.text_input("Nouveau mot de passe", type="password", key=f"adm_mdp_{ident}")
                if st.button(
                    "Réinitialiser le mot de passe", key=f"adm_bmdp_{ident}", disabled=not mdp
                ):
                    _appliquer(
                        comptes.changer_mdp, ident, mdp, succes=f"Mot de passe de {ident} changé."
                    )
                st.divider()
                if ident == moi:
                    st.caption("Tu ne peux pas supprimer ton propre compte.")
                else:
                    avec = st.checkbox(
                        "Supprimer aussi ses projets", value=True, key=f"adm_proj_{ident}"
                    )
                    sur = st.checkbox(
                        f"Je confirme la suppression de {ident}", key=f"adm_sur_{ident}"
                    )
                    if st.button(
                        "Supprimer le compte",
                        key=f"adm_bsup_{ident}",
                        type="primary",
                        disabled=not sur,
                    ):
                        _appliquer(
                            comptes.supprimer, ident, avec, succes=f"Compte {ident} supprimé."
                        )
            if projets[ident]:
                with st.expander("Ses projets"):
                    for p in projets[ident]:
                        faites, total = avancement(p["memoire"])
                        a, b = st.columns([3, 2], vertical_alignment="center")
                        a.markdown(
                            f"**{p['nom']}**  \n<span class='aipm-muted'>mis à jour le {p['maj'] or '?'}"
                            "</span>",
                            unsafe_allow_html=True,
                        )
                        b.progress(faites / total, text=f"{faites}/{total} sous-tâches")

    st.subheader("Disposition de l'interface")
    st.markdown(
        '<div class="aipm-muted">Glisse un élément à la souris pour changer sa place. L\'ordre est '
        "enregistré dès que tu le lâches et s'applique à tous les comptes.</div>",
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        for zone in ZONES:
            editeur_zone(zone)
        st.button(
            "Rétablir l'ordre d'origine",
            icon=":material/restart_alt:",
            on_click=retablir_disposition,
        )

    st.subheader("Créer un compte")
    with st.form("nouveau_compte", clear_on_submit=True):
        a, b = st.columns(2)
        nom = a.text_input("Nom", placeholder="Ex. : Sarah")
        ident = b.text_input("Identifiant", placeholder="Ex. : sarah")
        mdp = a.text_input(
            "Mot de passe provisoire",
            type="password",
            help="Donne-le à la personne : elle pourra le changer dans « Mon compte ».",
        )
        role = b.radio(
            "Rôle", list(comptes.ROLES), format_func=comptes.ROLES.get, index=1, horizontal=True
        )
        if st.form_submit_button("Créer le compte", type="primary", icon=":material/person_add:"):
            _appliquer(
                comptes.creer,
                ident,
                nom,
                mdp,
                role,
                succes=f"Compte {comptes.normaliser(ident)} créé.",
            )


# ================================================================== modules de gestion (fusion)
# Gantt (PMA_Project + Marcus), Jira (aipm-rag), risques (PMA_Project), tableau de bord.
def _sans_projet(quoi: str) -> bool:
    mem = memoire.charger()
    if mem["projet"]:
        return False
    st.info(f"Décris d'abord ton projet : {quoi} se construit à partir de sa fiche.")
    st.button(
        "Décrire mon projet",
        icon=":material/arrow_forward:",
        on_click=aller_rubrique,
        args=("cahier", "Fiche projet"),
        key=f"decrire_{quoi}",
    )
    return True


def rubrique_gantt(mem: dict, nom: str) -> None:
    if not mem.get("gantt"):
        duree = mem["projet"].get("duree") or "3 mois par défaut"
        illustration(
            "view_timeline", "#e07a5f", f"6 étapes réparties sur {duree}, à partir d'aujourd'hui."
        )
        if st.button(
            "Créer le Gantt de mon projet", type="primary", icon=":material/view_timeline:"
        ):
            mem["gantt"] = gestion.gantt_initial(mem["projet"])
            equipe.remplir_gantt(mem["gantt"], equipe.membres_propres(mem.get("equipe", [])))
            memoire.noter(mem, "Gantt", "Gantt créé à partir de la durée du projet")
            memoire.sauver(mem)
            st.rerun()
        return

    av = gestion.avancement_gantt(mem["gantt"])
    cc = gestion.chemin_critique(mem["gantt"])
    m = st.columns(4)
    m[0].metric("Tâches", av["total"])
    m[1].metric("Terminées", av["terminees"])
    m[2].metric("En retard", len(av["retard"]))
    m[3].metric(
        "Chemin critique",
        f"{len(cc['critiques'])} · {cc['jours']} j",
        help="Tâches sans marge : si l'une glisse, tout le projet finit plus tard.",
    )
    if av["retard"]:
        st.warning(
            "En retard : " + ", ".join(f"{t['num']} {t['tache']}" for t in av["retard"]),
            icon=":material/schedule:",
        )

    valides = gestion.taches_valides(mem["gantt"])
    if valides:
        import altair as alt
        import pandas as pd

        df = pd.DataFrame(
            [
                {
                    "Tâche": f"{t['num']} {_(t['tache'])}",
                    "Début": pd.Timestamp(t["debut"]),
                    "Fin": pd.Timestamp(t["fin"]) + pd.Timedelta(days=1),
                    "Statut": _(t.get("statut", "À faire")),
                    "Responsable": _(t.get("responsable", "")),
                    "Critique": str(t["num"]) in cc["critiques"],
                    "Marge": f"{cc['marges'].get(str(t['num']), 0)} j",
                }
                for t in valides
            ]
        )
        ordre_taches = list(df["Tâche"])
        barres = (
            alt.Chart(df)
            .mark_bar(cornerRadius=5, height=22, strokeWidth=3)
            .encode(
                stroke=alt.condition(
                    "datum.Critique", alt.value("#e5534b"), alt.value("transparent")
                ),
                x=alt.X("Début:T", title=None, axis=alt.Axis(format="%d/%m")),
                x2="Fin:T",
                y=alt.Y("Tâche:N", sort=ordre_taches, title=None, axis=alt.Axis(labelLimit=320)),
                color=alt.Color(
                    "Statut:N",
                    scale=alt.Scale(
                        domain=[_(s) for s in gestion.STATUTS_TACHE],
                        range=["#9aa3b2", "#e8b75a", "#7cc6a2"],
                    ),
                    legend=alt.Legend(orient="top", title=None),
                ),
                tooltip=[
                    "Tâche",
                    alt.Tooltip("Début:T", format="%d/%m/%Y"),
                    "Statut",
                    "Responsable",
                    "Marge",
                ],
            )
        )
        etoiles = (
            alt.Chart(df[df["Critique"]])
            .mark_text(align="left", dx=6, color="#e5534b", fontWeight="bold", text="critique")
            .encode(x="Fin:T", y=alt.Y("Tâche:N", sort=ordre_taches))
        )
        auj = (
            alt.Chart(pd.DataFrame({"x": [pd.Timestamp(date.today())]}))
            .mark_rule(strokeDash=[4, 4], color="#e39ab9")
            .encode(x="x:T")
        )
        st.altair_chart(
            (barres + etoiles + auj).properties(height=46 * len(df) + 40), use_container_width=True
        )
        st.markdown(
            '<div class="aipm-legende"><span style="border:3px solid #e5534b"></span>'
            + _("Chemin critique (aucune marge)")
            + '<span class="pointille"></span>'
            + _("Aujourd'hui")
            + "</div>",
            unsafe_allow_html=True,
        )

    st.subheader("Modifier les tâches")
    lignes = [
        {
            "apres": "",
            **t,
            "debut": date.fromisoformat(t["debut"][:10]) if t.get("debut") else None,
            "fin": date.fromisoformat(t["fin"][:10]) if t.get("fin") else None,
        }
        for t in mem["gantt"]
    ]
    lignes, retour = tableau_traduit(
        lignes, ("tache", "statut", "responsable", "jalon"), gestion.STATUTS_TACHE
    )
    edite = st.data_editor(
        lignes,
        num_rows="dynamic",
        use_container_width=True,
        key="gantt_edit",
        column_order=[
            "num",
            "tache",
            "debut",
            "fin",
            "apres",
            "responsable",
            "statut",
            "jalon",
            "jira",
        ],
        column_config={
            "num": st.column_config.TextColumn("N°", width="small"),
            "tache": st.column_config.TextColumn("Tâche", required=True, width="large"),
            "debut": st.column_config.DateColumn("Début", format="DD/MM/YYYY", required=True),
            "fin": st.column_config.DateColumn("Fin", format="DD/MM/YYYY", required=True),
            "apres": st.column_config.TextColumn(
                "Après",
                width="small",
                help="N° des tâches à finir avant (ex. 01, 02). "
                "Vide : après la tâche précédente. « - » : aucune.",
            ),
            "responsable": st.column_config.TextColumn("Responsable"),
            "statut": st.column_config.SelectboxColumn(
                "Statut", options=[_(s) for s in gestion.STATUTS_TACHE], required=True
            ),
            "jalon": st.column_config.TextColumn("Jalon (fin d'étape)"),
            "jira": st.column_config.TextColumn("Ticket Jira", disabled=True, width="small"),
        },
    )
    b = st.columns([1, 1, 2])
    if b[0].button("Enregistrer", type="primary", icon=":material/save:", use_container_width=True):
        propres = []
        for i, t in enumerate(retour(edite), start=1):
            if not t.get("tache") or not t.get("debut") or not t.get("fin"):
                continue
            propres.append(
                {
                    "num": t.get("num") or f"{i:02d}",
                    "tache": t["tache"],
                    "debut": str(t["debut"])[:10],
                    "fin": str(t["fin"])[:10],
                    "responsable": t.get("responsable") or "À définir",
                    "statut": t.get("statut") or "À faire",
                    "jalon": t.get("jalon") or "",
                    "apres": t.get("apres") or "",
                    **({"jira": t["jira"]} if t.get("jira") else {}),
                }
            )
        avant = mem["gantt"]
        mem["gantt"] = propres
        if jira.configure() and any(x.get("jira") for x in propres):
            faits, refus = jira.pousser_statuts(jira.Jira(), avant, propres)
            if faits:
                memoire.noter(mem, "Jira", f"{faits} ticket(s) déplacé(s) dans Jira")
                st.session_state.jira_msg = ("success", f"{faits} ticket(s) mis à jour dans Jira.")
            if refus:
                st.session_state.jira_msg = ("warning", " ; ".join(refus[:3]))
        memoire.noter(mem, "Gantt", f"Gantt enregistré ({len(propres)} tâches)")
        memoire.sauver(mem)
        st.toast("Gantt enregistré.", icon=":material/check:")
        st.rerun()
    with b[1].popover("Recommencer", icon=":material/restart_alt:", use_container_width=True):
        st.caption("Remplace toutes les tâches par le Gantt de départ.")
        if st.button("Oui, recréer le Gantt", type="primary"):
            mem["gantt"] = gestion.gantt_initial(mem["projet"])
            equipe.remplir_gantt(mem["gantt"], equipe.membres_propres(mem.get("equipe", [])))
            memoire.sauver(mem)
            st.rerun()


def section_jira(mem: dict, nom: str) -> None:
    """Jira : fichier CSV, ou connecteur direct (porté d'aipm-rag) avec synchronisation des statuts."""
    st.subheader("Jira")
    if msg := st.session_state.pop("jira_msg", None):
        getattr(st, msg[0])(msg[1])
    j = st.columns([1, 2])
    j[0].download_button(
        "Fichier CSV pour Jira",
        gestion.jira_csv(mem["gantt"], nom),
        file_name=f"jira_{(nom or 'projet').replace(' ', '_')}.csv",
        mime="text/csv",
        icon=":material/download:",
        use_container_width=True,
    )
    if not jira.configure():
        with j[1]:
            st.caption(
                "Import manuel : Jira > Paramètres système > Importation externe > CSV. Pour relier "
                "directement le Gantt à Jira, ajoute dans `.env` : `AIPM_JIRA_URL` "
                "(https://ton-equipe.atlassian.net), `AIPM_JIRA_EMAIL`, `AIPM_JIRA_TOKEN` (jeton API "
                "Atlassian) et, si tu veux, `AIPM_JIRA_PROJET`, puis relance l'appli."
            )
            pb = jira.problemes()
            if any(jira.reglages()[k] for k in ("site", "email", "token")):
                for champ, quoi in pb.items():
                    st.caption(f":orange[`{champ}` {quoi}.]")
        return
    client = jira.Jira()
    connexion = st.session_state.get("jira_connexion")
    if connexion is None:
        try:
            connexion = {"nom": client.moi(), "projets": client.projets(), "erreur": ""}
        except jira.ErreurJira as e:
            connexion = {"nom": "", "projets": [], "erreur": str(e)}
        st.session_state.jira_connexion = connexion
    with j[1]:
        if connexion["erreur"]:
            st.error(connexion["erreur"])
            if st.button("Réessayer", icon=":material/refresh:"):
                st.session_state.pop("jira_connexion", None)
                st.rerun()
            return
        st.caption(f":green[●] Connecté à **{client.hote}** en tant que {connexion['nom']}.")
    projets = connexion["projets"]
    if not projets:
        st.info(
            "Ce compte Jira ne voit aucun projet : crée-en un dans Jira, puis clique sur Réessayer."
        )
        return
    cles = [p["cle"] for p in projets]
    defaut = mem.get("jira_projet") or jira.reglages()["projet"].upper()
    c = st.columns([2, 1, 1], vertical_alignment="bottom")
    cle = c[0].selectbox(
        "Projet Jira",
        cles,
        index=cles.index(defaut) if defaut in cles else 0,
        format_func=lambda k: f"{k} · {next(p['nom'] for p in projets if p['cle'] == k)}",
    )
    a_creer = jira.elements_gantt(mem["gantt"])
    if c[1].button(
        f"Créer {len(a_creer)} ticket(s)",
        type="primary",
        icon=":material/upload:",
        disabled=not a_creer,
        use_container_width=True,
        help="Un ticket par tâche du Gantt qui n'en a pas encore.",
    ):
        with st.spinner("Envoi vers Jira…"):
            n, erreur = jira.envoyer_gantt(client, mem["gantt"], cle)
        mem["jira_projet"] = cle
        if n:
            memoire.noter(mem, "Jira", f"{n} ticket(s) créé(s) dans {cle}")
        memoire.sauver(mem)
        st.session_state.jira_msg = (
            ("error", erreur) if erreur else ("success", f"{n} ticket(s) créé(s) dans {cle}.")
        )
        st.rerun()
    lies = [t for t in mem["gantt"] if t.get("jira")]
    if c[2].button(
        "Synchroniser",
        icon=":material/sync:",
        disabled=not lies,
        use_container_width=True,
        help="Reprend dans le Gantt les statuts et responsables des tickets Jira.",
    ):
        try:
            with st.spinner("Lecture des tickets…"):
                res = jira.synchroniser(client, mem["gantt"], cle)
            memoire.noter(
                mem, "Jira", f"Synchronisation : {len(res['changes'])} statut(s) mis à jour"
            )
            memoire.sauver(mem)
            st.session_state.jira_msg = (
                "success",
                f"{res['lus']} ticket(s) lus. "
                + (
                    "Changements : " + " ; ".join(res["changes"])
                    if res["changes"]
                    else "Le Gantt était déjà à jour."
                ),
            )
        except jira.ErreurJira as e:
            st.session_state.jira_msg = ("error", str(e))
        st.rerun()
    if lies:
        st.markdown(" · ".join(f"[{t['jira']}]({client.lien(t['jira'])})" for t in lies))
        st.caption(
            "Changer un statut dans le tableau puis Enregistrer déplace aussi le ticket dans Jira."
        )


def rubrique_risques(mem: dict) -> None:
    if _sans_projet("le registre des risques"):
        return
    illustration(
        "warning",
        "#e5534b",
        "Probabilité × impact = criticité. 6 et plus : critique.",
        ("trending_up", "shield"),
    )
    existants = {r.get("titre") for r in mem.get("risques", [])}
    nouveaux = [r for r in gestion.risques_suggeres(mem["projet"]) if r["titre"] not in existants]
    if nouveaux:
        if st.button(
            f"Ajouter les {len(nouveaux)} risque(s) proposés par Marcus",
            icon=":material/auto_awesome:",
            type="primary" if not mem.get("risques") else "secondary",
        ):
            mem["risques"] = mem.get("risques", []) + nouveaux
            memoire.noter(mem, "Risques", f"{len(nouveaux)} risques proposés ajoutés")
            memoire.sauver(mem)
            st.rerun()

    valides = gestion.risques_valides(mem.get("risques", []))
    if valides:
        critiques = [
            r
            for r in valides
            if r["niveau"] == "Critique" and r.get("statut") not in ("Résolu", "Accepté")
        ]
        m = st.columns(3)
        m[0].metric("Risques", len(valides))
        m[1].metric("Ouverts", sum(r.get("statut") in ("Ouvert", "En cours") for r in valides))
        m[2].metric("Critiques non traités", len(critiques))
        for r in critiques[:3]:
            st.error(
                f"**{_(r['titre'])}** ({_(r['categorie'])}, criticité {r['score']}) : {_(r.get('preventif', ''))}",
                icon=":material/warning:",
            )

    lignes = [
        {**r, "score": gestion.criticite(r.get("probabilite") or 1, r.get("impact") or 1)}
        for r in mem.get("risques", [])
    ]
    lignes, retour = tableau_traduit(
        lignes,
        ("titre", "categorie", "statut", "responsable", "preventif", "correctif"),
        gestion.CATEGORIES + gestion.STATUTS_RISQUE,
    )
    edite = st.data_editor(
        lignes,
        num_rows="dynamic",
        use_container_width=True,
        key="risques_edit",
        column_order=[
            "titre",
            "categorie",
            "probabilite",
            "impact",
            "score",
            "statut",
            "responsable",
            "preventif",
            "correctif",
        ],
        column_config={
            "titre": st.column_config.TextColumn("Risque", required=True, width="medium"),
            "categorie": st.column_config.SelectboxColumn(
                "Catégorie", options=[_(c) for c in gestion.CATEGORIES]
            ),
            "probabilite": st.column_config.SelectboxColumn(
                "Probabilité", options=[1, 2, 3], required=True, help="1 faible, 3 élevée"
            ),
            "impact": st.column_config.SelectboxColumn(
                "Impact", options=[1, 2, 3], required=True, help="1 faible, 3 élevé"
            ),
            "score": st.column_config.NumberColumn(
                "Criticité",
                disabled=True,
                help="Probabilité × impact, recalculée à l'enregistrement",
            ),
            "statut": st.column_config.SelectboxColumn(
                "Statut", options=[_(s) for s in gestion.STATUTS_RISQUE]
            ),
            "responsable": st.column_config.TextColumn("Responsable"),
            "preventif": st.column_config.TextColumn("Action préventive", width="large"),
            "correctif": st.column_config.TextColumn("Action corrective", width="large"),
        },
    )
    if st.button("Enregistrer", type="primary", icon=":material/save:"):
        propres = []
        for r in retour(edite):
            if not r.get("titre"):
                continue
            r = {k: v for k, v in r.items() if k != "score"}
            r.setdefault("categorie", "Autre")
            r["probabilite"], r["impact"] = (
                int(r.get("probabilite") or 2),
                int(r.get("impact") or 2),
            )
            r["statut"] = r.get("statut") or "Ouvert"
            r["source"] = r.get("source") or "Équipe"
            propres.append(r)
        mem["risques"] = propres
        memoire.noter(mem, "Risques", f"Registre enregistré ({len(propres)} risques)")
        memoire.sauver(mem)
        st.toast("Registre des risques enregistré.", icon=":material/check:")
        st.rerun()
    if valides and est_admin():
        st.page_link(PAGE_DONNEES, label="Voir la matrice des risques", icon=":material/insights:")


def page_donnees() -> None:
    import altair as alt
    import pandas as pd

    if not est_admin():
        st.error("Cette page est réservée aux administrateurs.")
        return
    mem = memoire.charger()
    nom = mem["projet"].get("nom", "")
    st.title("Tableau de bord" + (f" : {nom}" if nom else ""))
    if _sans_projet("le tableau de bord"):
        return
    from datetime import datetime

    from aipm.feedback import load_feedback

    faites, total = avancement(mem)
    risques = gestion.risques_valides(mem.get("risques", []))
    donnees = gestion.donnees_tableau(mem, faites, total, load_feedback())
    donnees["maj"] = datetime.now().strftime("%H:%M")
    if langue.anglais():
        for groupe in ("kpis", "anneaux", "qui", "categories"):
            for d in donnees[groupe]:
                d["label"], d["sub"] = _(d["label"]), _(d.get("sub"))
        for d in donnees["fil"]:
            d["qui"], d["quoi"] = _(d["qui"]), _(d["quoi"])
    donnees["langue"] = langue.actuelle()
    donnees["mots"] = {m: _(m) for m in MOTS_TABLEAU}
    res = _tableau_bord(
        data=donnees,
        key="tableau_bord",
        on_aller_change=lambda: None,
        on_actualiser_change=lambda: None,
    )
    if res.aller in ("plan", "gantt"):
        st.session_state.rubrique_projet_demandee = {"plan": "Plan", "gantt": "Gantt"}[res.aller]
        st.switch_page(PAGE_GESTION)
    if res.aller == "risques":
        st.session_state.rubrique_cahier_demandee = "Risques"
        st.switch_page(PAGE_CAHIER)
    bas = st.columns([3, 1], vertical_alignment="center")
    bas[0].caption(
        "Tableau de bord repris d'AIPM-ECE ; matrice des risques et rapport Word de PMA_Project. "
        "Clique sur une carte pour ouvrir le module."
    )
    with bas[1]:
        bouton_word(mem, nom, key="word_tableau")

    gauche, droite = st.columns(2)
    with gauche:
        st.subheader("Matrice des risques")
        if risques:
            cases = pd.DataFrame(
                [
                    {
                        "Probabilité": p,
                        "Impact": i,
                        "Criticité": p * i,
                        "Risques": sum(r["probabilite"] == p and r["impact"] == i for r in risques),
                        "Noms": ", ".join(
                            _(r["titre"])
                            for r in risques
                            if r["probabilite"] == p and r["impact"] == i
                        )
                        or "—",
                    }
                    for p in (1, 2, 3)
                    for i in (1, 2, 3)
                ]
            )
            base = alt.Chart(cases).encode(
                x=alt.X("Impact:O", title=_("Impact →"), axis=alt.Axis(labelAngle=0)),
                y=alt.Y("Probabilité:O", sort="descending", title=_("Probabilité →")),
            )
            fond = base.mark_rect(cornerRadius=6).encode(
                color=alt.Color(
                    "Criticité:Q",
                    scale=alt.Scale(domain=[1, 9], range=["#7cc6a2", "#e8b75a", "#e07a8b"]),
                    legend=None,
                ),
                tooltip=["Probabilité", "Impact", "Criticité", "Noms"],
            )
            texte = base.mark_text(fontSize=20, fontWeight="bold", color="#14171e").encode(
                text="Risques:Q"
            )
            st.altair_chart((fond + texte).properties(height=280), use_container_width=True)
            st.caption(
                "Le chiffre de chaque case est le nombre de risques ; survole une case pour leurs noms."
            )
        else:
            st.info("Aucun risque enregistré.")
            st.button(
                "Ouvrir la gestion des risques",
                icon=":material/arrow_forward:",
                on_click=aller_rubrique,
                args=("cahier", "Risques"),
            )
    with droite:
        st.subheader("Avancement de l'équipe par service")
        lignes = []
        actives = {c["cle"] for c in cases_actives(mem)}
        for service, agent in SERVICES:
            cles = [c["cle"] for c in CASES if c["agent"] == agent and c["cle"] in actives]
            if cles:
                fait = sum(1 for k in cles if k in mem.get("tableau", {}))
                lignes += [
                    {"Service": _(service), "État": _("Terminées"), "Sous-tâches": fait},
                    {"Service": _(service), "État": _("À faire"), "Sous-tâches": len(cles) - fait},
                ]
        if lignes:
            st.altair_chart(
                alt.Chart(pd.DataFrame(lignes))
                .mark_bar(cornerRadius=4)
                .encode(
                    x=alt.X("Service:N", title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y(
                        "Sous-tâches:Q",
                        stack=True,
                        title=_("Sous-tâches"),
                        axis=alt.Axis(tickMinStep=1, format="d"),
                    ),
                    color=alt.Color(
                        "État:N",
                        scale=alt.Scale(
                            domain=[_("Terminées"), _("À faire")], range=["#8fadeb", "#3a4050"]
                        ),
                        legend=alt.Legend(orient="top", title=None),
                    ),
                )
                .properties(height=240),
                use_container_width=True,
            )
    if not faites:
        st.page_link(
            PAGE_FAISA, label="Lancer l'étude de faisabilité", icon=":material/play_arrow:"
        )


def mon_compte() -> None:
    """Menu du compte connecté, en haut de la barre latérale."""
    u = utilisateur()
    ligne = st.container(horizontal=True, vertical_alignment="center", gap="small")
    ligne.markdown(
        f'<div class="aipm-compte"><b>{html.escape(u["nom"])}</b>'
        f"<span>{html.escape(u['identifiant'])} · {_(comptes.ROLES[u['role']])}</span></div>",
        unsafe_allow_html=True,
        width="stretch",
    )
    with ligne.popover("", icon=":material/more_vert:", width="content"):
        st.caption(f"Connecté en tant que `{u['identifiant']}`")
        with st.form("mon_mdp", clear_on_submit=True):
            actuel = st.text_input("Mot de passe actuel", type="password")
            nouveau = st.text_input("Nouveau mot de passe", type="password")
            if st.form_submit_button("Changer mon mot de passe"):
                if not comptes.connecter(u["identifiant"], actuel):
                    st.error("Mot de passe actuel incorrect.")
                else:
                    _appliquer(
                        comptes.changer_mdp,
                        u["identifiant"],
                        nouveau,
                        succes="Mot de passe changé.",
                    )
        st.button(
            "Se déconnecter",
            icon=":material/logout:",
            use_container_width=True,
            on_click=se_deconnecter,
        )


# Pas connecté : seule la page de connexion existe. Un compte supprimé ou modifié par un admin
# est pris en compte dès l'action suivante.
if utilisateur():
    st.session_state.utilisateur = comptes.trouver(utilisateur()["identifiant"])
if not utilisateur():
    st.navigation(
        [st.Page(page_connexion, title="Connexion", icon=":material/login:")], position="hidden"
    ).run()
    st.stop()


# ================================================================== navigation et barre latérale
PAGE_ACCUEIL = st.Page(page_accueil, title="Accueil", icon=":material/home:", default=True)
PAGE_CAHIER = st.Page(
    page_cahier, title="1. Démarrer un projet", icon=":material/edit_note:", url_path="demarrer"
)
PAGE_FAISA = st.Page(
    page_faisabilite,
    title="2. Étude de faisabilité",
    icon=":material/fact_check:",
    url_path="faisabilite",
)
PAGE_GESTION = st.Page(
    page_gestion, title="3. Gestion de projet", icon=":material/rocket_launch:", url_path="projet"
)
PAGE_DONNEES = st.Page(
    page_donnees, title="Tableau de bord", icon=":material/insights:", url_path="tableau-de-bord"
)
PAGE_ADMIN = st.Page(
    page_admin, title="Administration", icon=":material/admin_panel_settings:", url_path="admin"
)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "force" not in st.session_state:
    st.session_state.force = "Automatique"

# Le menu est dessiné dans la barre latérale (menu_lateral) : les étapes s'y ouvrent l'une après l'autre.
# Tableau de bord et Administration n'existent que pour les admins.
navigation = st.navigation(
    [PAGE_ACCUEIL, PAGE_CAHIER, PAGE_FAISA, PAGE_GESTION]
    + ([PAGE_DONNEES, PAGE_ADMIN] if est_admin() else []),
    position="hidden",
)
if cible := st.session_state.pop("aller_page", None):
    cible = {"cahier": PAGE_CAHIER, "faisabilite": PAGE_FAISA, "gestion": PAGE_GESTION}[cible]
    if navigation.url_path != cible.url_path:
        st.switch_page(cible)

if flash := st.session_state.pop("message_flash", None):
    st.toast(flash, icon=":material/check_circle:")


def menu_lateral(mem_barre: dict) -> None:
    """Barre de gauche façon PMI Infinity : actions en couleur, navigation, éléments récents, compte en bas."""
    ph = gestion.phase(mem_barre)
    etapes = [
        (
            PAGE_CAHIER,
            "1. Démarrer un projet",
            ":material/edit_note:",
            True,
            ph >= 1,
            "L'idée, l'équipe, les moyens, les documents et les risques.",
        ),
        (
            PAGE_FAISA,
            "2. Étude de faisabilité",
            ":material/fact_check:",
            ph >= 1,
            ph >= 3,
            "S'ouvre quand la fiche projet est enregistrée.",
        ),
        (
            PAGE_GESTION,
            "3. Gestion de projet",
            ":material/rocket_launch:",
            ph >= 3,
            False,
            "S'ouvre quand l'étude conclut que le projet est faisable.",
        ),
    ]
    with st.container(key="sb_actions"):
        st.button(
            "Nouvelle discussion",
            key="sb_discussion",
            icon=":material/edit_square:",
            type="tertiary",
            on_click=nouvelle_discussion,
            help="Ouvre l'assistant avec une conversation vide.",
        )
        st.button(
            "Nouveau projet",
            key="sb_nouveau",
            icon=":material/add_box:",
            type="tertiary",
            on_click=nouveau_projet,
            help="Les projets enregistrés restent.",
        )
        st.button(
            "Ajouter un document",
            key="sb_document",
            icon=":material/upload_file:",
            type="tertiary",
            on_click=aller_rubrique,
            args=("cahier", "Documents"),
            disabled=not mem_barre["projet"],
        )
    with st.container(key="sb_menu"):
        st.markdown('<div class="aipm-sb-titre">Mon projet</div>', unsafe_allow_html=True)
        st.page_link(PAGE_ACCUEIL, label="Accueil", icon=":material/home:")
        for page, libelle, icone, ouvert, fait, aide in etapes:
            st.page_link(
                page,
                label=libelle,
                disabled=not ouvert,
                help=aide,
                icon=":material/check_circle:"
                if fait
                else (icone if ouvert else ":material/lock:"),
            )
        st.button(
            "Équipe et rôles",
            key="sb_equipe",
            icon=":material/groups:",
            type="tertiary",
            on_click=aller_rubrique,
            args=("cahier", "Équipe"),
            disabled=not mem_barre["projet"],
        )
    with st.container(key="sb_outils"):
        st.markdown('<div class="aipm-sb-titre">Marcus</div>', unsafe_allow_html=True)
        st.button(
            "Agents",
            key="sb_agents",
            icon=":material/smart_toy:",
            type="tertiary",
            on_click=fenetre_agents,
        )
        st.button(
            "Tutoriel",
            key="sb_tuto",
            icon=":material/school:",
            type="tertiary",
            on_click=lancer_visite,
        )
        st.button(
            "Retour d'information",
            key="sb_retour",
            icon=":material/rate_review:",
            type="tertiary",
            on_click=fenetre_retour,
        )
    if est_admin():
        with st.container(key="sb_admin"):
            st.markdown('<div class="aipm-sb-titre">Admin</div>', unsafe_allow_html=True)
            st.page_link(PAGE_DONNEES, label="Tableau de bord", icon=":material/insights:")
            st.page_link(PAGE_ADMIN, label="Administration", icon=":material/admin_panel_settings:")


@st.dialog("Les agents de Marcus", width="large")
def fenetre_agents() -> None:
    st.caption(
        "Le Chef de projet répartit le travail entre 4 agents. Éteins ceux dont ton projet n'a pas besoin."
    )
    mem = memoire.charger()
    if mem["projet"]:
        interrupteurs_agents(mem)
    for nom, mission in ROLES.items():
        st.markdown(
            f'<span style="color:{STYLE.get(nom, ("", "#94a3b8"))[1]}">●</span> **{_(nom)}** · {_(mission)}',
            unsafe_allow_html=True,
        )


@st.dialog("Retour d'information")
def fenetre_retour() -> None:
    note = st.segmented_control(
        "Ton avis",
        ["utile", "pas_utile"],
        format_func=lambda x: {"utile": "👍 Ça m'aide", "pas_utile": "👎 À améliorer"}[x],
        default="utile",
    )
    texte = st.text_area("Ton message", placeholder="Ce qui marche, ce qui manque, un bug…")
    if st.button("Envoyer", type="primary", icon=":material/send:", disabled=not texte.strip()):
        save_feedback(
            "(retour général)",
            "",
            note or "utile",
            texte.strip(),
            "Porteur de projet",
            "Retour d'information",
            [],
            "barre",
        )
        st.success("Merci ! Ton retour est enregistré sur ce PC.")


def _barre_recents(mem_barre: dict) -> None:
    """Éléments récents : les projets, le plus récent d'abord ; ⋮ ouvre les actions du projet."""
    projets = memoire.lister()
    if not projets:
        return
    st.markdown('<div class="aipm-sb-titre">Éléments récents</div>', unsafe_allow_html=True)
    actif = memoire.actif()
    for d in projets[:8]:
        ligne = st.container(
            horizontal=True,
            gap=None,
            vertical_alignment="center",
            key=f"sb_recent_{'actif' if d['id'] == actif else d['id']}",
        )
        ligne.button(
            d["nom"],
            key=f"sb_projet_{d['id']}",
            icon=":material/folder:",
            type="tertiary",
            width="stretch",
            on_click=ouvrir_projet,
            args=(d["id"],),
            disabled=d["id"] == actif,
        )
        with ligne.popover("", icon=":material/more_vert:", width="content"):
            if d["id"] != actif:
                st.button(
                    "Ouvrir",
                    key=f"sb_ouvrir_{d['id']}",
                    icon=":material/folder_open:",
                    on_click=ouvrir_projet,
                    args=(d["id"],),
                )
            else:
                st.button(
                    "Modifier la fiche",
                    key="sb_modifier",
                    icon=":material/edit:",
                    on_click=aller_rubrique,
                    args=("cahier", "Fiche projet"),
                )
                faites, total = avancement(mem_barre)
                st.progress(faites / total, text=f"{faites}/{total} sous-tâches")
                _barre_retient(mem_barre)


# Petits pandas (comme Marcus) : un par agent, et un petit panda par sous-tâche (en couleur quand elle est
# faite). Les oreilles et le foulard prennent la couleur de l'agent. Images SVG en data URI : rien à
# télécharger, et Streamlit les affiche telles quelles.
_HIBOU = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
    '<circle cx="22" cy="24" r="13" fill="{corps}"/><circle cx="78" cy="24" r="13" fill="{corps}"/>'
    '<ellipse cx="50" cy="54" rx="38" ry="34" fill="{blanc}"/>'
    '<ellipse cx="35" cy="51" rx="10" ry="13" transform="rotate(25 35 51)" fill="#1f1f24"/>'
    '<ellipse cx="65" cy="51" rx="10" ry="13" transform="rotate(-25 65 51)" fill="#1f1f24"/>'
    '<circle cx="36" cy="50" r="4.6" fill="#fff"/><circle cx="64" cy="50" r="4.6" fill="#fff"/>'
    '<circle cx="37" cy="50.5" r="2.5" fill="#1f1f24"/><circle cx="63" cy="50.5" r="2.5" fill="#1f1f24"/>'
    '<ellipse cx="50" cy="64" rx="6" ry="4" fill="#1f1f24"/>'
    '<path d="M44 70 Q50 75 56 70" stroke="#1f1f24" stroke-width="2.4" fill="none" stroke-linecap="round"/>'
    '<circle cx="25" cy="66" r="5" fill="{bec}" opacity=".6"/><circle cx="75" cy="66" r="5" fill="{bec}" opacity=".6"/>'
    '<path d="M16 84 Q50 96 84 84 L86 96 Q50 104 14 96Z" fill="{corps}"/>'
    '<path d="M16 84 Q50 96 84 84" stroke="{iris}" stroke-width="1.6" fill="none" opacity=".7"/></svg>'
)


def hibou(
    couleur: str,
    taille: int,
    eteint: bool = False,
    titre: str = "",
    classe: str = "",
    opacite: float = 0.45,
) -> str:
    """Balise <img> d'un petit panda SVG. Éteint : gris clair, pour une sous-tâche pas encore faite."""
    if eteint:
        svg = _HIBOU.format(corps="#9ca3af", blanc="#e5e7eb", iris="#d1d5db", bec="#d1d5db")
    else:
        svg = _HIBOU.format(corps=couleur, blanc="#fbfbf8", iris="#d94a3d", bec="#f4a6b8")
    src = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    return (
        f'<img src="{src}" width="{taille}" height="{taille}" alt="" title="{html.escape(titre)}" '
        f'class="{classe}" style="{f"opacity:{opacite};" if eteint else ""}">'
    )


def basculer_tache(cle: str, cle_widget: str) -> None:
    mem = memoire.charger()
    memoire.activer_tache(mem, cle, st.session_state[cle_widget], PAR_CLE[cle]["titre"])


def _barre_retient(mem_barre: dict) -> None:
    # --- Ce que Marcus retient (mémoire de l'utilisateur)
    if mem_barre["projet"]:
        st.markdown(
            '<div class="aipm-sb-titre">Ce que Marcus retient</div>', unsafe_allow_html=True
        )
        with st.expander(
            f"{len(mem_barre['faits'])} décision(s) retenue(s)"
            if mem_barre["faits"]
            else "Rien pour l'instant"
        ):
            if not mem_barre["faits"]:
                st.caption(
                    "Dis-le dans une question (« on a choisi la SASU », « notre budget est de "
                    "500 € ») ou ajoute-le ici : tous les agents en tiendront compte."
                )
            for i, fait in enumerate(mem_barre["faits"]):
                c1, c2 = st.columns([5, 1], vertical_alignment="center")
                c1.markdown(f'<div style="font-size:.85rem">{fait}</div>', unsafe_allow_html=True)
                c2.button(
                    "",
                    key=f"oubli_{i}",
                    icon=":material/close:",
                    type="tertiary",
                    help="Oublier",
                    on_click=oublier_fait,
                    args=(fait,),
                )
            st.text_input(
                "Ajouter une décision",
                key="nouveau_fait",
                placeholder="Ex. : on vise les étudiants de Paris",
                on_change=ajouter_fait,
            )


with st.sidebar:
    mem_barre = memoire.charger()
    st.image(str(LOGOS / THEME["logo"]), width=170)
    menu_lateral(mem_barre)
    with st.container(key="sb_recents"):
        _barre_recents(mem_barre)
    modeles = modeles_installes()
    if (
        len(modeles) > 1 and config.LLM_API == "ollama" and est_admin()
    ):  # réglage réservé aux admins
        st.selectbox(
            "Modèle",
            modeles,
            index=modeles.index(config.HERMES_MODEL) if config.HERMES_MODEL in modeles else 0,
            key="modele",
            on_change=changer_modele,
            help="Modèles Ollama installés sur ce PC. Hermes 3 3B est le plus rapide sur un petit PC.",
        )
    if modele_pret():
        if est_admin():
            lieu = "local et gratuit" if config.LLM_API == "ollama" else "API distante"
            st.caption(f"Modèle `{config.HERMES_MODEL}` prêt · {lieu}")
    else:
        st.error("Ollama ne répond pas : lance l'application Ollama, puis clique sur Réessayer.")
        if st.button("Réessayer"):
            modele_pret.clear()
            st.rerun()
    with st.container(key="sb_compte"):
        mon_compte()

# ================================================================== pied de page
# Adresse et e-mail de contact : à régler dans .env (AIPM_ADRESSE, AIPM_CONTACT).
ADRESSE = os.getenv("AIPM_ADRESSE") or "ECE Paris · 10 rue Sextius Michel, 75015 Paris"
CONTACT = os.getenv("AIPM_CONTACT", "")

FAQ = [
    (
        "Marcus, c'est quoi ?",
        "Une plateforme de gestion de projet par IA : 5 agents étudient ton idée, rendent un "
        "verdict de faisabilité puis t'aident à piloter le projet.",
    ),
    (
        "Par où commencer ?",
        "Menu « 1. Démarrer un projet » : raconte ton idée, Marcus remplit la fiche projet.",
    ),
    (
        "Mon projet n'est pas faisable : je fais quoi ?",
        "L'étude dit pourquoi, service par service. Change les "
        "paramètres de départ (durée, budget, équipe…) sur la même page et relance.",
    ),
    (
        "Les réponses sont-elles fiables ?",
        "Chaque réponse cite ses sources ; sans source solide, Marcus préfère "
        "ne pas répondre. Les calculs (budget, planning) sont faits par le code.",
    ),
    (
        "Mes données partent-elles sur Internet ?",
        "Non : le modèle (Hermes 3) tourne sur ton ordinateur et les "
        "projets y restent. Seuls Jira, Slack ou Google Agenda envoient ce que tu choisis.",
    ),
    (
        "Ça marche en anglais ?",
        "Oui : bouton EN / FR en haut à droite. La dictée vocale marche dans Edge ou Chrome.",
    ),
]
PAGES_PIED = {
    "Confidentialité": [
        "Tes projets, tes comptes et tes avis restent sur cet ordinateur (dossier `data/`).",
        "Les mots de passe sont enregistrés chiffrés (empreinte salée), jamais en clair.",
        "Rien n'est envoyé à un service extérieur sans action de ta part (Jira, Slack, Google Agenda).",
    ],
    "Conditions d'utilisation": [
        "Marcus est un projet étudiant de l'ECE (groupe G2.5), fourni tel quel.",
        "Les réponses aident à décider mais ne remplacent ni un expert-comptable, ni un "
        "juriste, ni ton tuteur : vérifie les points marqués « À valider ».",
    ],
    "Accessibilité": [
        "Mode clair ou sombre (soleil / lune), contrastes de la charte AIPM.",
        "Interface en français et en anglais ; dictée vocale à la place du clavier.",
        "Visite guidée (« Voir le tuto ») et navigation au clavier.",
    ],
}


@st.dialog("Marcus", width="large")
def fenetre_pied(titre: str) -> None:
    st.markdown(f"### {_(titre)}")
    if titre == "FAQ":
        for question, reponse in FAQ:
            with st.expander(question):
                st.markdown(reponse)
    elif titre == "Contact":
        st.markdown(f":material/location_on: **{_('Adresse')}** : {ADRESSE}")
        if CONTACT:
            st.markdown(f":material/mail: **{_('E-mail')}** : [{CONTACT}](mailto:{CONTACT})")
        else:
            st.caption("E-mail de contact à renseigner dans .env (AIPM_CONTACT).")
        st.markdown(
            ":material/forum: "
            + _("Une question sur ton projet ? L'assistant répond tout de suite.")
        )
        if st.button("Ouvrir l'assistant", icon=":material/forum:", type="primary"):
            st.session_state.chat_ouvert = True
            st.rerun()
    else:
        for ligne in PAGES_PIED[titre]:
            st.markdown(f"- {_(ligne)}")


def pied_de_page() -> None:
    """Bas de page : liens utiles à gauche, adresse et droits à droite (toutes les pages)."""
    marcus = (
        "data:image/svg+xml;base64,"
        + base64.b64encode((LOGOS / "marcus.svg").read_bytes()).decode()
    )
    with st.container(key="pied", horizontal=True, vertical_alignment="center", gap="medium"):
        st.markdown(
            f'<div class="aipm-marcus"><img src="{marcus}" alt="Marcus" title="{_("Salut, moi c’est Marcus !")}">'
            f"<b>Marcus</b></div>",
            unsafe_allow_html=True,
            width="content",
        )
        with st.container(horizontal=True, gap=None, key="pied_liens", width="stretch"):
            for titre in [
                "FAQ",
                "Contact",
                "Confidentialité",
                "Conditions d'utilisation",
                "Accessibilité",
            ]:
                st.button(
                    titre,
                    key=f"pied_{titre}",
                    type="tertiary",
                    on_click=fenetre_pied,
                    args=(titre,),
                    width="content",
                )
        st.markdown(
            f'<div class="aipm-pied-droite">© {date.today().year} Marcus · {_("Projet ECE, groupe G2.5")} · '
            f"{_('Tous droits réservés.')}<br><span>{html.escape(ADRESSE)}</span></div>",
            unsafe_allow_html=True,
            width="content",
        )


selecteur_theme()
chatbot()
navigation.run()
pied_de_page()
