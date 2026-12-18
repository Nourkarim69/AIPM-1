"""Agent Chef de projet + orchestrateur de l'équipe (responsable : Membre 1).

L'orchestrateur choisit quel(s) agent(s) répond(ent) : d'abord par mots-clés
(rapide et prévisible), et il ne demande à Hermes que si rien ne ressort.
"""

from __future__ import annotations

import importlib
import re

from .. import documents, fiabilite, memoire
from ..llm import HermesIndisponible, demander
from ..outils import calculer
from .accueil import ACCUEIL, Aiguillage, dechiffrer, est_salutation, intention
from .base import Agent, SousAgent, score_mots_cles

chef_projet = Agent(
    nom="Chef de projet",
    dossier="chef_projet",
    # Pas de mot trop général comme « projet » : il apparaît dans presque toutes les questions.
    mots_cles=[
        "organiser",
        "organisation",
        "planning",
        "planifier",
        "délai",
        "étape",
        "jalon",
        "calendrier",
        "objectif",
        "périmètre",
        "charte",
        "livrable",
        "risque",
        "réunion",
        "avancement",
        "retard",
        "priorité",
        "cadrer",
        "rétroplanning",
        "tâches",
        "date",
        "soutenance",
        "rendu",
        "deadline",
        "méthode",
        "agile",
        "scrum",
        "kanban",
        "sprint",
        "cycle en v",
        "lean",
        "design thinking",
    ],
    alerte="",
    controle=None,  # branché plus bas (controle_planning), une fois la fonction définie
    outils=["retroplanning"],
    sous_agents=[
        SousAgent(
            "Cadrage",
            "Tu es chef de projet. Tu aides à définir l'objectif du projet, son périmètre "
            "(ce qui est inclus et exclu) et ses livrables, en t'appuyant sur le modèle de "
            "charte de projet. Tu réponds par une liste.",
            ["objectif", "périmètre", "charte", "livrable", "cadrer", "but", "idée", "définir"],
        ),
        SousAgent(
            "Planning et jalons",
            "Tu es planificateur. Tu découpes le projet en 4 à 6 grandes étapes, dans un tableau "
            "avec une colonne Durée. La somme des durées doit être égale à la durée totale donnée "
            "par l'utilisateur. Tu ne donnes jamais de dates officielles de l'école.",
            [
                "planning",
                "soutenance",
                "note",
                "délai",
                "étape",
                "jalon",
                "calendrier",
                "date",
                "quand",
                "temps",
                "planifier",
                "semaine",
                "réunion",
                "ordre du jour",
                "avancement",
            ],
        ),
        SousAgent(
            "Méthode de travail",
            "Tu es coach agile. Tu recommandes UNE méthode de travail adaptée au projet décrit "
            "(Scrum, Kanban, cycle en V, Lean Startup ou une combinaison), en expliquant pourquoi en "
            "2 phrases, puis tu proposes l'organisation de l'équipe (rôles) et le rythme des réunions, "
            "sous forme de liste.",
            [
                "méthode",
                "agile",
                "scrum",
                "kanban",
                "sprint",
                "cycle en v",
                "lean",
                "design thinking",
                "organisation de l'équipe",
                "rôles",
                "s'organiser",
                "méthodologie",
            ],
        ),
        SousAgent(
            "Risques",
            "Tu es responsable des risques. Tu listes 3 à 5 risques concrets pour le projet "
            "décrit par l'utilisateur (pas des questions recopiées des extraits), avec pour chacun "
            "probabilité (faible, moyenne, forte), impact et une action courte, dans un tableau.",
            ["risque", "problème", "imprévu", "danger", "échec", "retard", "menace"],
        ),
    ],
)

# ------------------------------------------------------------------ contrôle du planning
# Hermes 3B additionne mal : « Durée totale : 12 semaines » pour des étapes qui en font 13.
# Le code refait l'addition et prévient si elle ne correspond pas à la durée du projet.
SEMAINES = {"semaine": 1.0, "jour": 0.2, "mois": 4.33, "an": 52.0}


def _en_semaines(texte: str, unite_par_defaut: str = "") -> float | None:
    m = re.search(
        r"(\d+(?:[.,]\d+)?)\s*(?:(?:à|-)\s*\d+(?:[.,]\d+)?\s*)?(semaine|jour|mois|an)?",
        texte.lower(),
    )
    if not m:
        return None
    unite = m.group(2) or unite_par_defaut
    if unite not in SEMAINES:
        return None
    return float(m.group(1).replace(",", ".")) * SEMAINES[unite]


def duree_projet(question: str, contexte: str) -> tuple[str, float] | None:
    """Durée du projet (texte, en semaines), lue dans le projet enregistré ou dans la question."""
    m = re.search(r"Durée : ([^.\n]+)", contexte) or re.search(
        r"(\d+\s*(?:semaines?|mois|ans?))", question, re.IGNORECASE
    )
    if not m or re.search(r"moins|plus", m.group(1), re.IGNORECASE):
        return None
    semaines = _en_semaines(m.group(1))
    return (m.group(1).strip(), semaines) if semaines else None


def somme_planning(texte: str) -> float | None:
    """Somme de la colonne « Durée » du premier tableau, en semaines (None si pas de tableau lisible)."""
    lignes = [l.strip() for l in texte.splitlines() if l.strip().startswith("|")]
    if len(lignes) < 3:
        return None
    entete = [c.strip().lower() for c in lignes[0].strip("|").split("|")]
    col = next((i for i, c in enumerate(entete) if "durée" in c), None)
    if col is None:
        return None
    unite = next((u for u in SEMAINES if u in entete[col]), "semaine")
    total = 0.0
    for ligne in lignes[1:]:
        cellules = [c.strip() for c in ligne.strip("|").split("|")]
        if col >= len(cellules) or re.fullmatch(r":?-{1,}:?", cellules[col] or "-"):
            continue
        if "total" in cellules[0].lower():
            continue
        valeur = _en_semaines(cellules[col], unite)
        if valeur is None:
            return None
        total += valeur
    return total or None


def controle_planning(texte: str, sous_agent: str, question: str, contexte: str) -> tuple[str, str]:
    if sous_agent != "Planning et jalons":
        return texte, ""
    somme = somme_planning(texte)
    if somme is None:
        return texte, ""
    s = round(somme)
    texte = re.sub(
        r"(?im)^(\**\s*durée totale\s*\**\s*:\s*\**).*$", rf"\g<1> {s} semaines (calculé)", texte
    )
    duree = duree_projet(question, contexte)
    if duree and abs(somme - duree[1]) > max(1.0, 0.1 * duree[1]):
        return texte, (
            f"Les étapes font {s} semaines pour un projet de {duree[0]} "
            f"(environ {round(duree[1])} semaines) : ajuste les durées."
        )
    return texte, ""


chef_projet.controle = controle_planning

# Les agents des autres membres sont chargés s'ils existent déjà : chacun peut
# ajouter son fichier sans modifier celui-ci. (nom du fichier = nom de la variable)
AUTRES = ["technique", "marketing", "finance", "juriste"]


def agents_disponibles() -> list[Agent]:
    agents = [chef_projet]
    for nom in AUTRES:
        try:
            agents.append(getattr(importlib.import_module(f"aipm.agents.{nom}"), nom))
        except ModuleNotFoundError:
            pass
    return agents


def router(question: str) -> list[Agent]:
    """Renvoie 1 agent, ou 2 si la question touche deux domaines presque à égalité."""
    agents = agents_disponibles()
    scores = {a.nom: score_mots_cles(question, a.mots_cles) for a in agents}
    classement = sorted(agents, key=lambda a: scores[a.nom], reverse=True)
    premier = scores[classement[0].nom]
    if premier > 0:
        if len(classement) > 1:
            # Un 2e agent ne compte que ses mots-clés précis : « appli » seul ne doit pas
            # appeler l'Ingénieur sur une question de coût (vu en test le 11/12).
            second = score_mots_cles(
                question, [m for m in classement[1].mots_cles if m not in GENERIQUES]
            )
            if second > 0 and second >= premier - 1:
                return classement[:2]
        return classement[:1]
    # Aucun mot-clé d'agent. Sans aucun mot du domaine non plus, la question est hors sujet
    # (règle fixe : Hermes 3B reconnaît mal le hors-sujet, testé le 11/12).
    if score_mots_cles(question, DOMAINE) == 0:
        return []
    noms = ", ".join(a.nom for a in agents)
    try:
        choix = demander(
            f"Tu aiguilles des questions. Réponds uniquement par un nom parmi : {noms}.",
            question,
            temperature=0,
        ).lower()
    except HermesIndisponible:
        return [chef_projet]
    return [a for a in agents if a.nom.lower() in choix][:1] or [chef_projet]


# Mots trop courants pour appeler un 2e agent à eux seuls
GENERIQUES = {"appli", "application", "site", "prototype", "projet"}

# Mots qui montrent qu'une question parle bien d'un projet, même sans mot-clé d'agent
DOMAINE = [
    "projet",
    "startup",
    "start-up",
    "entreprise",
    "équipe",
    "idée",
    "appli",
    "application",
    "produit",
    "client",
    "lancer",
    "créer",
    "création",
    "business",
    "groupe",
    "ingénieur",
    "école",
    "stage",
    "travail",
    "travailler",
    "motiver",
    "commencer",
    "démarrer",
    "conseil",
    "service",
    "innovation",
    "prototype",
    "solution",
]


HORS_SUJET = (
    "Cette question ne semble pas concerner la création de ton projet. L'équipe Marcus "
    "répond sur l'organisation, la technique, le marketing, le budget et le droit : "
    "reformule ta question dans l'un de ces domaines."
)


def _dans_documents(question: str) -> bool:
    try:
        return bool(documents.chercher(memoire.charger(), question, k=1))
    except Exception:  # aucun projet ouvert (bot, tests) : pas de documents
        return False


def choisir_agents(question: str, agent_force: str | None = None) -> list[Agent]:
    """Agents qui vont répondre (liste vide = hors sujet). `agent_force` : nom imposé (démo)."""
    if agent_force:
        return [a for a in agents_disponibles() if a.nom == agent_force] or [chef_projet]
    choisis = router(question)
    # Aucun mot-clé, mais un terme du glossaire ECE (« c'est quoi un RACI ? ») ou un passage des
    # documents importés pour ce projet (« quelle autonomie pour la batterie ? ») : le Chef de projet répond
    if not choisis and chef_projet in agents_disponibles():
        if fiabilite.termes_dans(question) or _dans_documents(question):
            return [chef_projet]
    return choisis


def aiguiller(
    question: str, agent_force: str | None = None, eteints: set[str] | None = None
) -> Aiguillage:
    """Choix complet, utilisé par l'appli et le bot (voir accueil.py) : le message est déchiffré,
    puis une intention courante (« gagner de l'argent »…) choisit l'agent et le sous-agent ;
    sinon, le choix par mots-clés. `eteints` : agents désactivés pour ce projet."""
    eteints = eteints or set()
    # « bonjour », « tu peux m'aider ? » : aucun agent, l'accueil présente l'équipe (reponse_hors_sujet)
    if not agent_force and est_salutation(question):
        return Aiguillage([])
    claire = dechiffrer(question)
    changee = claire if claire.lower() != question.replace("’", "'").lower() else None
    agents = choisir_agents(claire, agent_force)
    # Nom d'agent imposé ou calcul avec ses chiffres : on ne touche à rien
    if agent_force or any(calculer(a.outils, question) for a in agents_disponibles()):
        return Aiguillage(agents, question=changee)
    # Intention reconnue : elle l'emporte, sauf si les mots-clés ont trouvé deux AUTRES domaines.
    # (« gagner de l'argent avec mon appli » : Comptable seul, pas l'Ingénieur à cause d'« appli »)
    if (trouve := intention(claire)) and (len(agents) < 2 or trouve[0] in [a.nom for a in agents]):
        nom, sous_agent, compris = trouve
        agent = next((a for a in agents_disponibles() if a.nom == nom), None)
        if agent and nom not in eteints:
            return Aiguillage([agent], sous_agent, compris, changee)
    return Aiguillage(agents, question=changee)


def reponse_hors_sujet(question: str = "") -> dict:
    """Réponse quand aucun agent ne répond : présentation de l'équipe pour une salutation
    ou une demande d'aide générale, sinon le message « hors sujet »."""
    if est_salutation(question):
        return {
            "agent": "Équipe Marcus",
            "sous_agent": "Accueil",
            "sources": [],
            "alerte": "",
            "hors_ligne": False,
            "texte": ACCUEIL,
        }
    return {
        "agent": "Équipe Marcus",
        "sous_agent": "Hors sujet",
        "sources": [],
        "alerte": "Question hors du domaine de Marcus.",
        "hors_ligne": False,
        "texte": HORS_SUJET,
    }


def repondre(question: str, agent_force: str | None = None) -> list[dict]:
    """Point d'entrée de l'équipe (tests, ligne de commande). L'appli web utilise
    choisir_agents() puis agent.repondre(question, au_fil=...) pour afficher en direct."""
    g = aiguiller(question, agent_force)
    if not g.agents:
        return [reponse_hors_sujet(question)]
    return [
        a.repondre(g.question or question, sous_agent=g.sous_agent if len(g.agents) == 1 else None)
        for a in g.agents
    ]


# ------------------------------------------------------------------ délégation (mode « Plan complet »)
# Comme Hermes Agent qui confie des tâches à des sous-agents : le Chef de projet donne
# une mission à chaque agent, puis rassemble leur travail dans une synthèse.
CONSIGNE_SYNTHESE = (
    "Tu es le chef de projet d'une équipe d'agents qui aide un étudiant ingénieur à lancer son projet. "
    "Tu reçois le travail de chaque agent. Écris en français une synthèse de 8 lignes maximum : "
    "d'abord une ligne « Verdict : » suivie de « faisable », « faisable avec réserves » ou « non faisable » et de la "
    "raison principale en une phrase, puis EXACTEMENT 5 prochaines actions concrètes, numérotées "
    "de 1 à 5, sans répétition, "
    "dans l'ordre où les faire, chacune suivie de l'agent concerné entre parenthèses. "
    "N'ajoute aucun chiffre, prix ou nom d'organisme absent du travail des agents."
)


def missions() -> list[tuple[Agent, dict]]:
    """Chaque case du tableau de bord avec l'agent qui la remplit (s'il est disponible)."""
    from ..tableau import ORDRE, PAR_CLE

    agents = {a.nom: a for a in agents_disponibles()}
    return [
        (agents[PAR_CLE[cle]["agent"]], PAR_CLE[cle])
        for cle in ORDRE
        if PAR_CLE[cle]["agent"] in agents
    ]


# ------------------------------------------------------------------ les sous-chefs
# Chaque agent spécialiste dirige un service : il confie une sous-tâche à chacun de ses
# sous-agents, puis remonte au Chef de projet un bilan court de son service.
CONSIGNE_BILAN = (
    "Tu es {agent}, responsable du service {service} d'une équipe qui aide un étudiant ingénieur. "
    "Tes sous-agents viennent de finir leurs sous-tâches. Écris en français le bilan de ton service pour le "
    "chef de projet en EXACTEMENT 3 lignes d'une seule phrase courte chacune :\n"
    "Décision : faisable, faisable avec réserves ou non faisable pour ton service, puis pourquoi\n"
    "D'abord : …\nAttention : …\n"
    "N'ajoute aucun chiffre, prix ou nom d'organisme absent du travail de tes sous-agents."
)


def message_bilan(contexte: str, tableau: dict, agent: str) -> str:
    from ..tableau import CASES, resume_case

    travail = "\n".join(
        f"[{c['sous_agent']}] {resume_case(tableau[c['cle']], 380)}"
        for c in CASES
        if c["agent"] == agent and c["cle"] in tableau
    )
    return f"{contexte}\n\nTravail de tes sous-agents :\n{travail}"


def bilan_service(contexte: str, tableau: dict, agent: str, service: str, au_fil=None) -> str:
    """Bilan du sous-chef `agent` sur son service (3 puces), vérifié par le garde-fou des chiffres."""
    from ..llm import demander_flux
    from .base import garde_chiffres

    consigne = CONSIGNE_BILAN.format(agent=agent, service=service)
    message = message_bilan(contexte, tableau, agent)
    texte = ""
    for morceau in demander_flux(consigne, message, longueur=200):
        texte += morceau
        if au_fil:
            au_fil(texte)
    return nettoyer_bilan(garde_chiffres(texte.strip(), message)[0])


def nettoyer_bilan(texte: str) -> str:
    """Garde les 3 lignes demandées (Décision / D'abord / Attention), une phrase chacune."""
    import re

    lignes = {}
    for ligne in texte.splitlines():
        m = re.match(
            r"^[\s*\-•]*(Décision|D'abord|Attention)[\s*]*:[\s*]*(.+)",
            ligne.replace("’", "'"),
            re.IGNORECASE,
        )
        if m and m.group(1).capitalize() not in lignes:
            phrase = re.split(r"(?<=[.!?])\s", m.group(2).strip())[0]
            lignes[m.group(1).capitalize()] = (
                phrase if len(phrase) <= 240 else phrase[:240].rsplit(" ", 1)[0] + "…"
            )
    if len(lignes) < 2:
        return texte[:500]
    return "\n".join(f"- **{cle} :** {phrase}" for cle, phrase in lignes.items())


def message_synthese(contexte: str, tableau: dict, bilans: dict | None = None) -> str:
    from ..tableau import PAR_CLE, resume_case

    if bilans:
        # Le Chef lit les bilans de ses sous-chefs, et le travail de son propre service.
        propre = "\n".join(
            f"[{PAR_CLE[cle]['titre']}] {resume_case(case, 220)}"
            for cle, case in tableau.items()
            if cle in PAR_CLE and case["agent"] == "Chef de projet"
        )
        remontes = "\n\n".join(
            f"[Bilan de {agent}] {texte[:450]}" for agent, texte in bilans.items()
        )
        return f"{contexte}\n\nTon service (Organisation) :\n{propre}\n\nBilans des sous-chefs :\n{remontes}"
    # Sans bilans : extraits courts de chaque case (doivent tenir dans le contexte de 2048 tokens).
    travail = "\n\n".join(
        f"[{PAR_CLE[cle]['titre']} – {case['agent']}] {case['texte'][:200]}"
        for cle, case in tableau.items()
        if cle in PAR_CLE
    )
    return f"{contexte}\n\nTravail de l'équipe :\n{travail}"


def synthese(contexte: str, tableau: dict, au_fil=None, bilans: dict | None = None) -> str:
    """Synthèse du Chef de projet à partir des bilans des sous-chefs (ou des cases du tableau)."""
    from ..llm import demander_flux
    from .base import garde_chiffres

    message = message_synthese(contexte, tableau, bilans)
    if au_fil is None:
        texte = demander(CONSIGNE_SYNTHESE, message)
    else:
        texte = ""
        for morceau in demander_flux(CONSIGNE_SYNTHESE, message):
            texte += morceau
            au_fil(texte)
    return nettoyer_synthese(garde_chiffres(texte.strip(), message)[0])


def nettoyer_synthese(texte: str) -> str:
    """Remet la synthèse en forme : 1 verdict + 5 actions numérotées, sans doublon.

    Hermes 3B dépasse souvent la consigne (10 actions, doublons, « (Agent 1) ») quand il
    reçoit le travail de toute l'équipe : on garde ce qui est utile, par le code.
    """
    import re

    verdict, actions, vues = "", [], set()
    for ligne in texte.splitlines():
        ligne = re.sub(r"\(\s*Agent\s*\d+\s*\)", "", ligne).strip()
        if not ligne:
            continue
        numero = re.match(r"^(\d+)[.)]\s*(.+)", ligne)
        if numero:
            action = numero.group(2).strip()
            cle = re.sub(r"\W+", " ", action.lower())[:50]
            if cle not in vues and len(actions) < 5:
                vues.add(cle)
                actions.append(action)
        elif not verdict and not actions:
            verdict = re.split(r"verdict\s*\**\s*:\s*\**", ligne, flags=re.IGNORECASE)[-1].strip(
                " *"
            )
    if not actions:
        return texte
    return (f"**Verdict :** {verdict}\n\n" if verdict else "") + "\n".join(
        f"{i}. {a}" for i, a in enumerate(actions, 1)
    )
