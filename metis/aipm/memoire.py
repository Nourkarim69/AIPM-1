"""Mémoire de Marcus : le projet de l'utilisateur, le tableau de bord et le journal des agents.

Comme Hermes Agent, Marcus se souvient des projets d'une fois sur l'autre : chaque projet a son
fichier dans data/projets/comptes/<compte>/<id>.json (lisible, sur le PC, rien en ligne) avec son propre plan et
son journal ; data/projets/actif.txt dit sur quel projet on travaille (liste « Mes projets »).
Les agents lisent resume_projet() avant chaque réponse : ils répondent pour CE projet.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from . import config

RACINE = config.DATA_DIR / "projets"
# Avec les comptes, chaque utilisateur a son dossier : l'appli donne ici une fonction qui dit
# lequel utiliser (elle lit la session Streamlit, donc deux personnes ne se mélangent pas).
_quel_dossier = lambda: RACINE


def choisir_dossier(fonction) -> None:
    """Règle où sont rangés les projets (fonction sans argument qui renvoie un dossier)."""
    global _quel_dossier
    _quel_dossier = fonction


def dossier() -> Path:
    return _quel_dossier()


def _actif_txt() -> Path:
    return (
        dossier() / "actif.txt"
    )  # id du projet ouvert (vide : nouveau projet pas encore enregistré)


ID_EXEMPLE = "exemple-greenbox"
# Projet exemple déjà traité par toute l'équipe : la démo marche même si Ollama plante.
EXEMPLE = config.DATA_DIR / "exemples" / "greenbox.json"

# Champs du projet : (clé, libellé, exemple). L'ordre est celui du résumé lu par les agents.
CHAMPS = [
    ("nom", "Nom du projet", "GreenBox"),
    ("idee", "L'idée en une phrase", "Un boîtier connecté qui prévient quand arroser ses plantes"),
    ("type", "Type de projet", ""),
    ("cible", "Pour qui ?", ""),
    ("taille", "Taille de l'équipe", ""),
    ("competences", "Compétences de l'équipe", ""),
    ("equipe", "L'équipe", ""),  # ancien champ libre, gardé pour les projets déjà enregistrés
    ("duree", "Durée du projet", ""),
    ("budget", "Budget disponible", ""),
    ("etape", "Où en êtes-vous ?", ""),
]

# Choix proposés dans les listes déroulantes (les cas les plus courants pour un projet
# d'étudiants ingénieurs). « Autre » est ajouté par l'interface, avec une zone de texte.
CHOIX = {
    "type": [
        "Application mobile",
        "Site web ou plateforme",
        "Logiciel / SaaS",
        "Objet connecté (IoT)",
        "Intelligence artificielle",
        "Robotique / matériel",
        "Énergie / environnement",
        "Santé",
        "Mobilité / transport",
        "Éducation",
        "Service (sans produit technique)",
    ],
    "cible": [
        "Étudiants",
        "Jeunes actifs",
        "Grand public",
        "Familles",
        "Personnes âgées",
        "Entreprises (B2B)",
        "PME / artisans",
        "Associations",
        "Collectivités",
        "Écoles / universités",
        "Professionnels de santé",
    ],
    "taille": [
        "Seul(e)",
        "2 personnes",
        "3 personnes",
        "4 personnes",
        "5 personnes",
        "6 personnes ou plus",
    ],
    "competences": [
        "Gestion de projet",
        "Développement web",
        "Développement mobile",
        "Python / data",
        "IA / machine learning",
        "Électronique / Arduino",
        "Mécanique / CAO",
        "Design / UX",
        "Marketing / communication",
        "Gestion / finance",
        "Droit",
    ],
    "duree": ["Moins d'1 mois", "1 mois", "2 mois", "3 mois", "6 mois", "1 an", "Plus d'1 an"],
    "budget": [
        "Aucun budget",
        "Moins de 500 €",
        "500 à 2 000 €",
        "2 000 à 10 000 €",
        "Plus de 10 000 €",
    ],
    "etape": [
        "Idée seulement",
        "Étude de marché en cours",
        "Prototype (MVP) en cours",
        "Prototype terminé",
        "Premiers utilisateurs",
        "Premiers clients payants",
        "Entreprise créée",
    ],
}
# Champs où l'on peut cocher plusieurs choix
MULTIPLES = {"cible", "competences"}


def _vide() -> dict:
    return {
        "projet": {},
        "faits": [],
        "tableau": {},
        "bilans": {},
        "synthese": "",
        "journal": [],
        "maj": "",
        "gantt": [],
        "risques": [],
        "documents": [],
    }


# ------------------------------------------------------------------ plusieurs projets
def _fichier(ident: str) -> Path:
    return dossier() / f"{ident}.json"


def actif() -> str:
    """Id du projet ouvert, ou "" s'il n'y en a pas."""
    actif_txt = _actif_txt()
    ident = actif_txt.read_text(encoding="utf-8").strip() if actif_txt.exists() else ""
    if ident and _fichier(ident).exists():
        return ident
    # Ancienne version (un seul fichier projet.json) : il devient le projet ouvert
    if not actif_txt.exists() and _fichier("projet").exists():
        ouvrir("projet")
        return "projet"
    return ""


def ouvrir(ident: str) -> None:
    """Passe sur un autre projet (liste « Mes projets »)."""
    dossier().mkdir(parents=True, exist_ok=True)
    _actif_txt().write_text(ident, encoding="utf-8")


def nouveau() -> None:
    """Commence un nouveau projet : les autres restent enregistrés."""
    ouvrir("")


def _nouvel_id(nom: str) -> str:
    base = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:40] or "projet"
    ident, n = base, 2
    while _fichier(ident).exists() or ident == "actif":
        ident, n = f"{base}-{n}", n + 1
    return ident


def lister() -> list[dict]:
    """Les projets enregistrés, le plus récent d'abord : [{id, nom, maj}]."""
    projets = []
    for f in dossier().glob("*.json") if dossier().exists() else []:
        try:
            donnees = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if donnees.get("projet"):
            p = donnees["projet"]
            nom = p.get("nom") or p.get("idee", "Sans nom")[:30]
            projets.append(
                {
                    "id": f.stem,
                    "nom": nom + (" (exemple)" if f.stem == ID_EXEMPLE else ""),
                    "maj": donnees.get("maj", ""),
                }
            )
    cle = lambda d: datetime.strptime(d["maj"], "%d/%m/%Y %H:%M") if d["maj"] else datetime.min
    return sorted(projets, key=cle, reverse=True)


# ------------------------------------------------------------------ le projet ouvert
def charger() -> dict:
    """Toute la mémoire du projet ouvert (projet, plan, synthèse, journal). Vide si aucun."""
    ident = actif()
    if not ident:
        return _vide()
    try:
        donnees = json.loads(_fichier(ident).read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _vide()
    return {**_vide(), **donnees}


def sauver(memoire: dict) -> None:
    """Enregistre le projet ouvert. Rien n'est écrit tant que le projet n'est pas décrit."""
    ident = actif()
    if not ident:
        if not memoire["projet"]:
            return
        ident = _nouvel_id(memoire["projet"].get("nom") or memoire["projet"].get("idee", ""))
        ouvrir(ident)
    memoire["maj"] = datetime.now().strftime("%d/%m/%Y %H:%M")
    _fichier(ident).write_text(json.dumps(memoire, ensure_ascii=False, indent=2), encoding="utf-8")


def sauver_projet(projet: dict) -> None:
    memoire = charger()
    memoire["projet"] = {k: v.strip() for k, v in projet.items() if v and v.strip()}
    noter(memoire, "Mémoire", "Projet enregistré : " + memoire["projet"].get("nom", "sans nom"))
    sauver(memoire)


def resume_projet(memoire: dict | None = None) -> str:
    """Le projet en 1 à 3 lignes, ajouté à chaque question posée aux agents. Vide si aucun projet."""
    p = (memoire or charger())["projet"]
    if not p:
        return ""
    morceaux = [f"Projet « {p['nom']} »" if p.get("nom") else "Projet"]
    if p.get("idee"):
        morceaux[0] += f" : {p['idee']}"
    for cle, libelle in (
        ("type", "Type"),
        ("cible", "Cible"),
        ("taille", "Équipe"),
        ("competences", "Compétences"),
        ("equipe", "Équipe"),
        ("duree", "Durée"),
        ("budget", "Budget"),
        ("etape", "Avancement"),
    ):
        if p.get(cle):
            morceaux.append(f"{libelle} : {p[cle]}")
    if membres := (memoire or charger()).get("equipe"):
        morceaux.append(
            "Rôles : " + ", ".join(f"{x['nom']} ({x['role']})" for x in membres if x.get("nom"))
        )
    resume = ". ".join(morceaux) + "."
    if faits := (memoire or charger()).get("faits"):
        resume += (
            " Déjà dit par l'utilisateur : "
            + " ; ".join(f"« {f} »" for f in faits[-MAX_FAITS_LUS:])
            + "."
        )
    return resume


# ------------------------------------------------------------------ ce que Marcus retient
# Comme la mémoire de Hermes Agent : les décisions et contraintes que l'utilisateur donne dans
# ses questions (« on a choisi la SASU », « notre budget est de 500 € ») sont retenues pour ce
# projet et relues avant chaque réponse. Repérées par le code (règles simples, rien d'inventé),
# visibles et effaçables dans la barre latérale.
MAX_FAITS = 12  # gardés dans le fichier
MAX_FAITS_LUS = 6  # donnés aux agents (le contexte du modèle est petit)
_DECISION = re.compile(
    r"\b(?:j'ai|j ai|on a|nous avons|l'equipe a)\s+(?:deja\s+)?(?:choisi|decide|opte|pris|retenu|fait|cree|achete|depose)"
    r"|\b(?:on va|je vais|nous allons)\s+(?:utiliser|faire|creer|prendre|choisir|vendre|lancer|travailler|partir)"
    r"|\b(?:on utilise|j'utilise|nous utilisons|on travaille|je travaille|on developpe|je developpe|on vend|je vends)\b"
    r"|\bbudget\b.{0,25}\d"
    r"|\b(?:on est|nous sommes)\s+(?:\d+|deux|trois|quatre|cinq|six)\b|\bje suis seul"
    r"|\b(?:on a|j'ai|nous avons)\s+(?:un|une|deja)\s+(?:prototype|client|associe|investisseur|local|statut|entreprise|subvention|pret)"
    r"|\b(?:notre|ma|mon)\s+(?:cible|statut|client|date limite|soutenance|rendu)\b.{0,20}\b(?:est|sera|c'est)\b"
    r"|\bpour le \d{1,2}[/ ]"
)


def extraire_faits(question: str) -> list[str]:
    """Les morceaux de la question qui disent une décision ou une contrainte (pas les demandes)."""
    faits = []
    for morceau in re.split(r"[.,;!?\n]+|\s(?:mais|donc|alors)\s", question):
        morceau = morceau.strip(" -:«»\"'")
        brut = unicodedata.normalize("NFKD", morceau.lower())
        brut = "".join(c for c in brut if not unicodedata.combining(c)).replace("’", "'")
        if (
            8 <= len(morceau) <= 140
            and _DECISION.search(brut)
            and not re.match(
                r"(?:est-ce|comment|combien|quel|quelle|pourquoi|dois-je|faut-il|peut-on|puis-je)\b",
                brut,
            )
        ):
            faits.append(morceau[0].upper() + morceau[1:])
    return faits


def retenir(memoire: dict, fait: str) -> bool:
    """Ajoute un fait (sans doublon). Renvoie True s'il est nouveau."""
    fait = fait.strip()
    if not fait or fait.lower() in (f.lower() for f in memoire["faits"]):
        return False
    memoire["faits"] = (memoire["faits"] + [fait])[-MAX_FAITS:]
    noter(memoire, "Mémoire", f"retient : {fait}")
    return True


def oublier_fait(memoire: dict, fait: str) -> None:
    memoire["faits"] = [f for f in memoire["faits"] if f != fait]
    sauver(memoire)


def noter(memoire: dict, qui: str, quoi: str) -> None:
    """Ajoute une ligne au journal d'activité (ce que les agents ont fait, et quand)."""
    maintenant = datetime.now()
    memoire["journal"].append(
        {
            "heure": maintenant.strftime("%d/%m %H:%M"),
            "qui": qui,
            "quoi": quoi,
            "date": maintenant.isoformat(timespec="minutes"),
        }
    )
    memoire["journal"] = memoire["journal"][-400:]  # assez pour les 14 jours du tableau de bord


def remplir_case(memoire: dict, reponse: dict, question: str, cle: str) -> None:
    """Range la réponse d'un agent dans la case `cle` du tableau de bord (la plus récente gagne)."""
    if reponse.get("hors_ligne") or reponse["agent"] == "Équipe Marcus":
        return
    memoire["tableau"][cle] = {
        "agent": reponse["agent"],
        "question": question,
        "sous_agent": reponse["sous_agent"],
        "texte": reponse["texte"],
        "alerte": reponse["alerte"],
        "sources": [h.chunk["titre"] for h in reponse["sources"]],
        "date": datetime.now().strftime("%d/%m %H:%M"),
    }


# ------------------------------------------------------------------ agents désactivés
# Le Chef de projet dirige l'équipe : il reste toujours actif. Les 4 spécialistes peuvent
# être désactivés pour un projet (ex. : pas de Juriste pour un projet d'école).
TOUJOURS_ACTIF = "Chef de projet"


def inactifs(memoire: dict) -> set[str]:
    return set(memoire.get("inactifs", [])) - {TOUJOURS_ACTIF}


def activer(memoire: dict, agent: str, actif: bool) -> None:
    if agent == TOUJOURS_ACTIF:
        return
    eteints = inactifs(memoire) - {agent} | (set() if actif else {agent})
    memoire["inactifs"] = sorted(eteints)
    noter(memoire, "Chef de projet", f"{'réactive' if actif else 'désactive'} l'agent {agent}")
    sauver(memoire)


# ------------------------------------------------------------------ sous-tâches désactivées
# Une sous-tâche peut aussi être coupée pour un projet (ex. : pas de prototype pour une étude).
# Elle n'est alors plus faite par le bureau, ni comptée, ni exportée. Son travail déjà fait est gardé.
def taches_inactives(memoire: dict) -> set[str]:
    return set(memoire.get("taches_off", []))


def activer_tache(memoire: dict, cle: str, active: bool, titre: str = "") -> None:
    coupees = taches_inactives(memoire) - {cle} | (set() if active else {cle})
    memoire["taches_off"] = sorted(coupees)
    noter(
        memoire,
        "Chef de projet",
        f"{'réactive' if active else 'désactive'} la sous-tâche {titre or cle}",
    )
    sauver(memoire)


def oublier() -> None:
    """Supprime le projet ouvert (et son plan). Les autres projets restent."""
    if ident := actif():
        _fichier(ident).unlink(missing_ok=True)
    nouveau()


def exemple_disponible() -> bool:
    return EXEMPLE.exists()


def charger_exemple() -> None:
    """Ouvre le projet exemple, remis à neuf (plan déjà rempli) ; les autres projets restent."""
    memoire = {**_vide(), **json.loads(EXEMPLE.read_text(encoding="utf-8"))}
    noter(memoire, "Mémoire", "projet exemple chargé")
    ouvrir(ID_EXEMPLE)
    _fichier(ID_EXEMPLE).write_text("{}", encoding="utf-8")
    sauver(memoire)
