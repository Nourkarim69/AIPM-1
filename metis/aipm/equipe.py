"""Équipe du projet : les membres, leurs compétences (saisies par l'utilisateur), un rôle proposé
pour chacun et un chef de projet choisi par défaut d'après les compétences. Tout se change ensuite.

Règles écrites (pas de modèle de langue) : le choix est expliqué et reproductible."""

from __future__ import annotations

import re
import unicodedata

CHEF = "Chef de projet"

# Rôle -> (mots qui le désignent dans les compétences, agent Marcus qui l'épaule, icône, couleur)
ROLES = {
    CHEF: (
        (
            "gestion de projet",
            "management",
            "organisation",
            "coordination",
            "chef",
            "pilotage",
            "planning",
            "agile",
            "scrum",
            "leadership",
        ),
        "Chef de projet",
        "flag",
        "#8e6bd8",
    ),
    "Responsable technique": (
        (
            "developpement",
            "dev",
            "python",
            "data",
            "ia",
            "machine learning",
            "web",
            "mobile",
            "electronique",
            "arduino",
            "mecanique",
            "cao",
            "informatique",
            "code",
            "reseau",
            "cyber",
            "cloud",
        ),
        "Ingénieur technique",
        "memory",
        "#5b8def",
    ),
    "Designer UX": (
        ("design", "ux", "ui", "graphisme", "maquette", "figma", "ergonomie"),
        "Ingénieur technique",
        "palette",
        "#e07a5f",
    ),
    "Responsable marketing": (
        (
            "marketing",
            "communication",
            "vente",
            "commercial",
            "reseaux sociaux",
            "etude de marche",
            "seo",
        ),
        "Marketing",
        "campaign",
        "#e0a83a",
    ),
    "Responsable finances": (
        ("finance", "gestion", "comptab", "budget", "economie"),
        "Comptable",
        "euro",
        "#3fb37f",
    ),
    "Responsable juridique": (
        ("droit", "juridique", "rgpd", "contrat"),
        "Juriste",
        "gavel",
        "#22a6b3",
    ),
    "Testeur·se qualité": (
        ("test", "qualite", "recette"),
        "Ingénieur technique",
        "bug_report",
        "#9aa3b2",
    ),
}
ROLE_LIBRE = "Membre polyvalent"

# Première semaine, par rôle : ce que chacun fait pour démarrer
DEMARRAGE = {
    CHEF: [
        "Organiser la réunion de lancement (1 h)",
        "Valider la fiche projet avec l'équipe",
        "Lancer l'étude de faisabilité",
    ],
    "Responsable technique": ["Lister les technologies possibles", "Estimer le temps du prototype"],
    "Designer UX": ["Dessiner 3 écrans clés", "Interroger 2 utilisateurs cibles"],
    "Responsable marketing": ["Repérer 3 concurrents", "Décrire le client type (persona)"],
    "Responsable finances": ["Faire un premier budget", "Chercher une aide ou un financement"],
    "Responsable juridique": ["Choisir le statut juridique", "Vérifier les règles RGPD"],
    "Testeur·se qualité": ["Écrire 5 scénarios de test", "Recruter 3 testeurs"],
    ROLE_LIBRE: ["Lire la fiche projet", "Choisir une tâche du Gantt"],
}

# Phase du Gantt -> rôles qui la portent, dans l'ordre de préférence
PHASES = (
    ("cadrage", (CHEF,)),
    ("etude", ("Responsable marketing", "Responsable finances", CHEF)),
    ("conception", ("Designer UX", "Responsable technique")),
    ("realisation", ("Responsable technique",)),
    ("tests", ("Testeur·se qualité", "Designer UX", "Responsable technique")),
    ("presentation", (CHEF, "Responsable marketing")),
)


def _simple(texte: str) -> str:
    """Minuscules sans accents, pour comparer les mots."""
    texte = unicodedata.normalize("NFKD", str(texte or "").lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


def _mots(competences: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", _simple(competences)) + " "


def score(competences: str, role: str) -> int:
    """Nombre de mots du rôle trouvés dans les compétences (mot entier ou début de mot)."""
    texte = _mots(competences)
    return sum(1 for m in ROLES[role][0] if f" {m}" in texte)


def membres_propres(membres: list[dict]) -> list[dict]:
    """Les membres qui ont un nom, avec des champs propres."""
    sortie = []
    for m in membres or []:
        nom = str(m.get("nom") or "").strip()
        if nom:
            sortie.append(
                {
                    "nom": nom,
                    "competences": str(m.get("competences") or "").strip(),
                    "role": str(m.get("role") or "").strip(),
                }
            )
    return sortie


def chef_par_defaut(membres: list[dict]) -> str:
    """Le membre dont les compétences ressemblent le plus à celles d'un chef de projet (gestion,
    organisation, communication…). À égalité : celui qui a le plus de compétences, puis le premier."""
    membres = membres_propres(membres)
    if not membres:
        return ""

    def note(m):
        return (
            score(m["competences"], CHEF),
            len([c for c in m["competences"].split(",") if c.strip()]),
        )

    meilleur = max(membres, key=note)  # max garde le premier à égalité
    return meilleur["nom"]


def pourquoi_chef(membres: list[dict], chef: str) -> str:
    m = next((x for x in membres_propres(membres) if x["nom"] == chef), None)
    if not m:
        return ""
    trouves = [mot for mot in ROLES[CHEF][0] if f" {mot}" in _mots(m["competences"])]
    if trouves:
        return f"compétences en {', '.join(trouves[:3])}"
    return "le plus de compétences variées" if m["competences"] else "premier de la liste"


def role_propose(competences: str, pris: set[str] = frozenset()) -> str:
    """Le rôle (hors chef) qui colle le mieux aux compétences ; un rôle libre est préféré à un rôle déjà pris."""
    notes = [
        (score(competences, r), r not in pris, -i, r) for i, r in enumerate(ROLES) if r != CHEF
    ]
    meilleur = max(notes)
    return meilleur[3] if meilleur[0] > 0 else ROLE_LIBRE


def attribuer(membres: list[dict], chef: str = "") -> list[dict]:
    """Rôle de chacun : le chef de projet (choisi ou par défaut), puis un rôle d'après les compétences.
    Un rôle déjà écrit à la main par l'utilisateur est gardé."""
    membres = membres_propres(membres)
    chef = chef if any(m["nom"] == chef for m in membres) else chef_par_defaut(membres)
    pris, sortie = {CHEF}, []
    for m in membres:
        if m["nom"] == chef:
            role = CHEF
        elif m["role"] and m["role"] != CHEF:
            role = m["role"]
        else:
            role = role_propose(m["competences"], pris)
        pris.add(role)
        sortie.append({**m, "role": role})
    return sortie


def roles_manquants(membres: list[dict]) -> list[str]:
    """Rôles utiles que personne ne tient : l'agent Marcus correspondant prend le relais."""
    tenus = {m["role"] for m in membres}
    return [
        r
        for r in (
            "Responsable technique",
            "Responsable marketing",
            "Responsable finances",
            "Responsable juridique",
        )
        if r not in tenus
    ]


def demarrage(membres: list[dict]) -> list[dict]:
    """Plan de la première semaine : 2 ou 3 actions par membre, selon son rôle."""
    return [
        {
            "nom": m["nom"],
            "role": m["role"],
            "actions": DEMARRAGE.get(m["role"], DEMARRAGE[ROLE_LIBRE]),
        }
        for m in membres
    ]


def responsable_phase(tache: str, membres: list[dict]) -> str:
    """Qui porte une phase du Gantt, d'après les rôles de l'équipe (le chef par défaut)."""
    nom = _simple(tache)
    par_role = {}
    for m in membres:
        par_role.setdefault(m["role"], m["nom"])
    for mot, roles in PHASES:
        if nom.startswith(mot) or f" {mot}" in f" {nom}":
            for r in roles:
                if r in par_role:
                    return par_role[r]
    return par_role.get(CHEF, "")


def remplir_gantt(gantt: list[dict], membres: list[dict]) -> int:
    """Met un responsable sur les tâches du Gantt qui n'en ont pas (« À définir »). Renvoie le nombre changé."""
    n = 0
    for t in gantt or []:
        if str(t.get("responsable") or "À définir") in ("", "À définir") and (
            qui := responsable_phase(t.get("tache", ""), membres)
        ):
            t["responsable"], n = qui, n + 1
    return n


def taille(membres: list[dict]) -> str:
    """Taille d'équipe au format de la fiche projet."""
    n = len(membres)
    return (
        ""
        if not n
        else "Seul(e)"
        if n == 1
        else "6 personnes ou plus"
        if n >= 6
        else f"{n} personnes"
    )


def competences_equipe(membres: list[dict]) -> str:
    """Toutes les compétences de l'équipe, sans doublon, pour la fiche projet."""
    vues, sortie = set(), []
    for m in membres:
        for c in m["competences"].split(","):
            if c.strip() and _simple(c.strip()) not in vues:
                vues.add(_simple(c.strip()))
                sortie.append(c.strip())
    return ", ".join(sortie)


def resume(membres: list[dict]) -> str:
    """Une ligne pour les agents : « Nour (Chef de projet), Lina (Designer UX) »."""
    return ", ".join(f"{m['nom']} ({m['role']})" for m in membres)
