"""Gestion du projet : diagramme de Gantt, registre des risques, export et envoi vers Jira.

Tout est calculé par le code (dates, scores, suggestions) : le modèle n'intervient pas ici.
Repris et adapté de :
- PMA_Project (ayoubbelmaati) : notation des risques probabilité × impact de 1 à 3, catégories,
  statuts, niveaux de criticité, diagramme de Gantt numéroté ;
- aipm-rag (eniolaomotee) : le connecteur Jira est dans aipm/jira.py ;
- Marcus : étapes et proportions du rétroplanning (aipm/outils.py).
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from datetime import date, datetime, timedelta

from aipm.outils import ETAPES

# ------------------------------------------------------------------ Gantt
STATUTS_TACHE = ["À faire", "En cours", "Terminée"]
DUREES_CHOIX = {  # les choix de la fiche projet, en jours
    "moins d'1 mois": 21,
    "1 mois": 30,
    "2 mois": 61,
    "3 mois": 91,
    "6 mois": 182,
    "1 an": 365,
    "plus d'1 an": 548,
}


def duree_jours(duree: str) -> int:
    """Durée du projet en jours, depuis la fiche (« 3 mois », « 10 semaines »…). 91 jours si inconnue."""
    texte = (duree or "").strip().lower()
    if texte in DUREES_CHOIX:
        return DUREES_CHOIX[texte]
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(jour|semaine|mois|an)", texte)
    if not m:
        return 91
    n = float(m.group(1).replace(",", "."))
    return max(7, round(n * {"jour": 1, "semaine": 7, "mois": 30.4, "an": 365}[m.group(2)]))


def gantt_initial(projet: dict, debut: date | None = None) -> list[dict]:
    """Un Gantt de départ : les 6 étapes de Marcus réparties sur la durée du projet, à partir d'aujourd'hui."""
    debut = debut or date.today()
    total = duree_jours(projet.get("duree", ""))
    poids = sum(e[1] for e in ETAPES)
    taches, cumul, depart = [], 0, debut
    for i, (nom, part, jalon) in enumerate(ETAPES, start=1):
        cumul += part
        fin = debut + timedelta(days=max(1, round(total * cumul / poids)) - 1)
        taches.append(
            {
                "num": f"{i:02d}",
                "tache": nom,
                "debut": depart.isoformat(),
                "fin": fin.isoformat(),
                "responsable": "À définir",
                "statut": "À faire",
                "jalon": jalon,
            }
        )
        depart = fin + timedelta(days=1)
    return taches


def taches_valides(taches: list[dict]) -> list[dict]:
    """Les tâches avec un nom et des dates lisibles (fin ≥ début), dates converties en objets date."""
    propres = []
    for t in taches:
        try:
            d, f = date.fromisoformat(str(t["debut"])[:10]), date.fromisoformat(str(t["fin"])[:10])
        except (KeyError, ValueError):
            continue
        if str(t.get("tache", "")).strip() and f >= d:
            propres.append({**t, "debut": d, "fin": f})
    return propres


def avancement_gantt(taches: list[dict], aujourdhui: date | None = None) -> dict:
    """Tâches finies, en cours, en retard (fin passée et pas terminée)."""
    aujourdhui = aujourdhui or date.today()
    valides = taches_valides(taches)
    retard = [t for t in valides if t["fin"] < aujourdhui and t.get("statut") != "Terminée"]
    return {
        "total": len(valides),
        "terminees": sum(t.get("statut") == "Terminée" for t in valides),
        "en_cours": sum(t.get("statut") == "En cours" for t in valides),
        "retard": retard,
    }


# ------------------------------------------------------------------ risques (barème de PMA_Project)
CATEGORIES = [
    "Technique",
    "Sécurité",
    "Budget",
    "Planning",
    "Ressources",
    "Qualité",
    "Conformité",
    "Dépendance",
    "Autre",
]
STATUTS_RISQUE = ["Ouvert", "En cours", "Atténué", "Résolu", "Accepté"]
NIVEAUX = {1: "Faible", 2: "Moyen", 3: "Élevé"}


def criticite(probabilite: int, impact: int) -> int:
    return int(probabilite) * int(impact)


def niveau_criticite(score: int) -> str:
    return "Critique" if score >= 6 else "Modéré" if score >= 3 else "Faible"


def _risque(titre, categorie, p, i, description, preventif, correctif) -> dict:
    return {
        "titre": titre,
        "categorie": categorie,
        "probabilite": p,
        "impact": i,
        "description": description,
        "preventif": preventif,
        "correctif": correctif,
        "responsable": "À définir",
        "statut": "Ouvert",
        "source": "Marcus",
    }


def risques_suggeres(projet: dict) -> list[dict]:
    """Risques courants déduits de la fiche projet, par des règles écrites (pas par le modèle)."""
    p = {k: str(v).lower() for k, v in projet.items()}
    jours = duree_jours(projet.get("duree", ""))
    r = [
        _risque(
            "Retard sur le planning",
            "Planning",
            2,
            2,
            "Une étape prend plus de temps que prévu et décale la suite.",
            "Garder 10 % du temps en marge ; point d'avancement chaque semaine.",
            "Réduire le périmètre du prototype aux fonctions indispensables.",
        ),
        _risque(
            "Indisponibilité d'un membre",
            "Ressources",
            2,
            2,
            "Un membre est absent ou quitte le projet (examens, stage, maladie).",
            "Documenter le travail ; deux personnes connaissent chaque partie.",
            "Redistribuer les tâches et prévenir le tuteur.",
        ),
    ]
    if jours <= 31:
        r.append(
            _risque(
                "Périmètre trop large pour la durée",
                "Planning",
                3,
                2,
                f"Moins de {jours} jours : tout ne pourra pas être fait.",
                "Lister les fonctions « indispensable / souhaitable » dès le cadrage.",
                "Couper les fonctions souhaitables et livrer le cœur.",
            )
        )
    if any(x in p.get("budget", "") for x in ("aucun", "moins de 500")):
        r.append(
            _risque(
                "Budget insuffisant",
                "Budget",
                3,
                2,
                "Le budget ne couvre pas le matériel, les licences ou l'hébergement.",
                "Chiffrer le budget dès l'étude ; privilégier les offres gratuites étudiantes.",
                "Chercher une aide (école, incubateur, concours) ou réduire le besoin.",
            )
        )
    if "objet connect" in p.get("type", "") or "iot" in p.get("type", ""):
        r.append(
            _risque(
                "Composants en retard ou indisponibles",
                "Dépendance",
                2,
                3,
                "Les délais de livraison du matériel bloquent le prototype.",
                "Commander tôt, prévoir un composant de remplacement.",
                "Simuler le capteur en logiciel pour avancer.",
            )
        )
    if any(
        x in p.get("type", "") for x in ("application", "site", "logiciel", "saas", "plateforme")
    ):
        r.append(
            _risque(
                "Données personnelles mal protégées",
                "Conformité",
                2,
                3,
                "Le projet collecte des données d'utilisateurs : obligations RGPD.",
                "Ne collecter que le nécessaire ; mentions RGPD dès le prototype.",
                "Supprimer les données inutiles ; informer les utilisateurs.",
            )
        )
        r.append(
            _risque(
                "Technologie mal maîtrisée",
                "Technique",
                2,
                2,
                "L'équipe découvre un outil ou un langage en cours de projet.",
                "Choisir des technologies connues ; prototype technique en semaine 1.",
                "Simplifier l'architecture ou demander l'aide d'un tuteur.",
            )
        )
    if any(
        x in p.get("cible", "") for x in ("grand public", "particulier", "étudiant", "etudiant")
    ):
        r.append(
            _risque(
                "Pas assez d'utilisateurs",
                "Qualité",
                2,
                3,
                "Le produit ne répond pas assez au besoin pour être adopté.",
                "Interroger 5 à 10 utilisateurs avant de développer.",
                "Tester une autre cible ou un autre argument.",
            )
        )
    return r


def risques_valides(risques: list[dict]) -> list[dict]:
    """Les risques avec un titre et des notes de 1 à 3, score de criticité ajouté."""
    propres = []
    for x in risques:
        try:
            p, i = int(x.get("probabilite")), int(x.get("impact"))
        except (TypeError, ValueError):
            continue
        if str(x.get("titre", "")).strip() and p in (1, 2, 3) and i in (1, 2, 3):
            s = criticite(p, i)
            propres.append(
                {**x, "probabilite": p, "impact": i, "score": s, "niveau": niveau_criticite(s)}
            )
    return propres


# ------------------------------------------------------------------ Jira
def jira_csv(taches: list[dict], nom_projet: str = "") -> bytes:
    """Fichier CSV à importer dans Jira (Paramètres système > Importation externe > CSV)."""
    sortie = io.StringIO()
    w = csv.writer(sortie)
    w.writerow(["Summary", "Issue Type", "Start date", "Due date", "Description", "Labels"])
    etiquette = re.sub(r"\W+", "-", nom_projet.strip()).strip("-") or "projet"
    for t in taches_valides(taches):
        description = f"Responsable : {t.get('responsable', 'À définir')}. Jalon : {t.get('jalon', '')}".strip()
        w.writerow(
            [
                f"{t['num']} {t['tache']}",
                "Task",
                t["debut"].isoformat(),
                t["fin"].isoformat(),
                description,
                etiquette,
            ]
        )
    return ("\ufeff" + sortie.getvalue()).encode("utf-8")


# ------------------------------------------------------------------ tableau de bord (repris d'AIPM-ECE)
TRAITES = ("Atténué", "Résolu", "Accepté")


def date_journal(ligne: dict, maintenant: datetime | None = None) -> datetime | None:
    """Date d'une ligne du journal. Les anciennes lignes n'ont que « jj/mm hh:mm » : l'année est
    celle d'aujourd'hui, ou la précédente si la date tomberait dans le futur."""
    maintenant = maintenant or datetime.now()
    if ligne.get("date"):
        try:
            return datetime.fromisoformat(ligne["date"])
        except ValueError:
            pass
    try:
        d = datetime.strptime(f"{maintenant.year}/{ligne.get('heure', '')}", "%Y/%d/%m %H:%M")
    except ValueError:
        return None
    return d.replace(year=d.year - 1) if d > maintenant + timedelta(days=1) else d


def _pourcent(n: int, total: int) -> float | None:
    return round(100 * n / total, 1) if total else None


def donnees_tableau(
    mem: dict,
    plan_faites: int,
    plan_total: int,
    avis: list[dict],
    maintenant: datetime | None = None,
) -> dict:
    """Tous les chiffres du tableau de bord, calculés ici (aucun par le modèle)."""
    maintenant = maintenant or datetime.now()
    jour = maintenant.date()
    lignes = [(d, l) for l in mem.get("journal", []) if (d := date_journal(l, maintenant))]
    jours = [jour - timedelta(days=i) for i in range(13, -1, -1)]
    par_jour = Counter(d.date() for d, _ in lignes)
    reponses = Counter(d.date() for d, l in lignes if l.get("quoi", "").startswith("a répondu"))
    serie = [
        {"jour": j.isoformat(), "actions": par_jour[j], "reponses": reponses[j]} for j in jours
    ]
    sept = [l for d, l in lignes if d.date() > jour - timedelta(days=7)]
    precedente = sum(
        1 for d, _ in lignes if jour - timedelta(days=14) < d.date() <= jour - timedelta(days=7)
    )
    par_heure = [0] * 24
    for d, _ in lignes:
        if d.date() == jour:
            par_heure[d.hour] += 1

    av = avancement_gantt(mem.get("gantt", []), jour)
    risques = risques_valides(mem.get("risques", []))
    maitrises = sum(1 for r in risques if r.get("statut") in TRAITES or r["niveau"] == "Faible")
    critiques = [r for r in risques if r["niveau"] == "Critique" and r.get("statut") not in TRAITES]
    utiles = sum(a.get("note") == "utile" for a in avis)
    questions = sum(1 for _, l in lignes if l.get("quoi", "").startswith("a répondu"))

    return {
        "kpis": [
            {
                "label": "Plan de l'équipe",
                "value": _pourcent(plan_faites, plan_total) or 0,
                "suffix": " %",
                "sub": f"{plan_faites}/{plan_total} sous-tâches terminées",
                "spark": [s["actions"] for s in serie],
                "tone": "hero",
                "aller": "plan",
            },
            {
                "label": "Tâches du Gantt",
                "value": av["terminees"],
                "suffix": f" / {av['total']}",
                "sub": (
                    f"{len(av['retard'])} en retard"
                    if av["retard"]
                    else f"{av['en_cours']} en cours"
                )
                if av["total"]
                else "Gantt pas encore créé",
                "tone": "warn" if av["retard"] else "",
                "aller": "gantt",
            },
            {
                "label": "Risques critiques",
                "value": len(critiques),
                "sub": f"{len(risques)} risque(s) au registre",
                "tone": "warn" if critiques else "",
                "aller": "risques",
            },
            {
                "label": "Activité sur 7 jours",
                "value": len(sept),
                "sub": "Pas de semaine précédente"
                if not precedente
                else f"{'▲' if len(sept) >= precedente else '▼'} {abs(round(100 * (len(sept) - precedente) / precedente))} % "
                "vs semaine d'avant",
                "tone": "" if not precedente else ("up" if len(sept) >= precedente else "down"),
            },
        ],
        "serie": serie,
        "anneaux": [
            {"label": "Plan", "value": _pourcent(plan_faites, plan_total)},
            {"label": "Gantt", "value": _pourcent(av["terminees"], av["total"]), "tone": "ok"},
            {
                "label": "Risques maîtrisés",
                "value": _pourcent(maitrises, len(risques)),
                "tone": "ok",
            },
            {"label": "Avis 👍", "value": _pourcent(utiles, len(avis)), "tone": "warn"},
        ],
        "par_heure": par_heure,
        "heure": maintenant.hour,
        "qui": [
            {"label": k, "value": v}
            for k, v in Counter(l.get("qui", "?") for l in sept).most_common(6)
        ],
        "categories": [
            {"label": k, "value": v}
            for k, v in Counter(r["categorie"] for r in risques).most_common(6)
        ],
        "fil": [
            {
                "qui": l.get("qui", ""),
                "quoi": l.get("quoi", ""),
                "quand": d.isoformat(timespec="minutes"),
                "alerte": "retard" in l.get("quoi", "") or "Réinitialis" in l.get("quoi", ""),
            }
            for d, l in sorted(lignes, key=lambda x: x[0], reverse=True)[:8]
        ],
        "questions": questions,
    }


# ------------------------------------------------------------------ WBS (découpage du travail)
# Les lots de chaque phase viennent de la base de connaissances de Marcus (fiche planning projet,
# fiche méthodes de travail, fiche MVP) ; `etude` relie un lot à la sous-tâche de l'étude de
# faisabilité qui l'a déjà préparé (son texte sert de point de départ).
LOTS = {
    "Cadrage": [
        ("Objectifs et périmètre", "Charte de projet", "cadrage"),
        ("Rôles de l'équipe (RACI)", "Matrice RACI", "methode"),
        ("Méthode de travail", "Rituels et outils choisis", "methode"),
    ],
    "Étude (besoins, existant, choix techniques)": [
        ("Étude de marché et persona", "Persona et besoin validé", "marche"),
        ("Analyse des concurrents", "Tableau des concurrents", "concurrence"),
        ("Choix des technologies", "Architecture et outils retenus", "technologies"),
        ("Budget et financements", "Budget prévisionnel", "budget"),
        ("Statut juridique, propriété et RGPD", "Checklist juridique", "statut"),
    ],
    "Conception (maquettes, architecture, tâches)": [
        ("Maquettes", "Maquettes des écrans ou plans", None),
        ("Architecture", "Schéma d'architecture", "technologies"),
        ("Découpage des tâches", "Backlog réparti", "planning"),
    ],
    "Réalisation du prototype (MVP)": [
        ("Prototype minimum (MVP)", "Prototype qui fonctionne", "mvp"),
        ("Suivi des sprints", "Tableau Jira à jour", "methode"),
        ("Suivi des risques", "Registre des risques à jour", "risques"),
    ],
    "Tests utilisateurs et corrections": [
        ("Tests avec de vrais utilisateurs", "Retours utilisateurs", "marche"),
        ("Corrections", "Version corrigée", None),
    ],
    "Préparation de la présentation": [
        ("Pitch", "Pitch de 2 minutes", "pitch"),
        ("Démo et soutenance", "Démo répétée, rapport final", None),
    ],
}


def wbs(mem: dict) -> list[dict]:
    """WBS du projet : 1 projet, ses phases (celles du Gantt) et les lots de travail de chaque phase."""
    nom = mem.get("projet", {}).get("nom") or "Projet"
    phases = taches_valides(mem.get("gantt", [])) or [
        {"tache": e[0], "jalon": e[2], "responsable": "", "statut": "À faire"} for e in ETAPES
    ]
    lignes = [
        {
            "code": "1",
            "niveau": 1,
            "intitule": nom,
            "livrable": "Projet livré",
            "responsable": "",
            "statut": "",
            "etude": None,
        }
    ]
    for i, p in enumerate(phases, start=1):
        lignes.append(
            {
                "code": f"1.{i}",
                "niveau": 2,
                "intitule": p["tache"],
                "livrable": p.get("jalon", ""),
                "responsable": p.get("responsable", ""),
                "statut": p.get("statut", ""),
                "etude": None,
            }
        )
        for j, (lot, livrable, cle) in enumerate(LOTS.get(p["tache"], []), start=1):
            lignes.append(
                {
                    "code": f"1.{i}.{j}",
                    "niveau": 3,
                    "intitule": lot,
                    "livrable": livrable,
                    "responsable": "",
                    "statut": "",
                    "etude": cle if cle in mem.get("tableau", {}) else None,
                }
            )
    return lignes


COULEURS_PHASES = ["#5b8def", "#22a6b3", "#8e6bd8", "#e07a5f", "#3fb37f", "#e0a83a"]


def _html(texte: str) -> str:
    return (
        texte.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _couper(texte: str, largeur: int = 24) -> str:
    """Retour à la ligne tous les ~24 caractères, pour des cases étroites."""
    lignes, ligne = [], ""
    for mot in texte.split():
        if ligne and len(ligne) + len(mot) > largeur:
            lignes.append(ligne)
            ligne = mot
        else:
            ligne = f"{ligne} {mot}".strip()
    return "<BR/>".join(_html(x) for x in lignes + [ligne])


def wbs_dot(
    lignes: list[dict], bord: str = "#5b7bd5", texte: str = "#1f2937", fond: str = "#ffffff"
) -> str:
    """WBS compact au format Graphviz : le projet en haut, une colonne colorée par phase,
    et les lots de la phase listés dans sa colonne (✓ : préparé par l'étude)."""
    racine = next((l for l in lignes if l["niveau"] == 1), {"code": "1", "intitule": "Projet"})
    phases = [l for l in lignes if l["niveau"] == 2]
    sortie = [
        "digraph wbs {",
        'rankdir=TB; bgcolor="transparent"; nodesep=.15; ranksep=.35; splines=ortho;',
        f'node [shape=plain, fontname="Helvetica", fontcolor="{texte}"]; edge [color="{bord}", arrowhead=none, penwidth=1.4];',
        f'"r" [label=<<TABLE BORDER="2" COLOR="{bord}" CELLPADDING="8" STYLE="ROUNDED" BGCOLOR="{fond}">'
        f'<TR><TD><B><FONT POINT-SIZE="13">{_html(racine["intitule"])}</FONT></B></TD></TR></TABLE>>];',
    ]
    for k, p in enumerate(phases):
        couleur = COULEURS_PHASES[k % len(COULEURS_PHASES)]
        titre = re.sub(r"\s*\(.*?\)", "", p["intitule"])
        lots = [l for l in lignes if l["niveau"] == 3 and l["code"].startswith(p["code"] + ".")]
        cases = "".join(
            f'<TR><TD ALIGN="LEFT" BALIGN="LEFT"><FONT POINT-SIZE="9">'
            f"{_couper(l['intitule'])}{' ✓' if l.get('etude') else ''}</FONT></TD></TR>"
            for l in lots
        )
        sortie.append(
            f'"{p["code"]}" [label=<<TABLE BORDER="1" COLOR="{couleur}" CELLBORDER="0" CELLSPACING="0" '
            f'CELLPADDING="4" STYLE="ROUNDED" BGCOLOR="{fond}"><TR><TD BGCOLOR="{couleur}">'
            f'<FONT COLOR="white" POINT-SIZE="10"><B>{p["code"]}  {_couper(titre, 18)}</B></FONT></TD></TR>'
            f"{cases}</TABLE>>];"
        )
        sortie.append(f'"r" -> "{p["code"]}";')
    return "\n".join(sortie + ["}"])


def wbs_csv(lignes: list[dict]) -> str:
    sortie = io.StringIO()
    w = csv.writer(sortie, delimiter=";")
    w.writerow(
        ["Code", "Niveau", "Intitulé", "Livrable", "Responsable", "Statut", "Préparé par l'étude"]
    )
    for l in lignes:
        w.writerow(
            [
                l["code"],
                l["niveau"],
                l["intitule"],
                l["livrable"],
                l["responsable"],
                l["statut"],
                "oui" if l.get("etude") else "",
            ]
        )
    return "\ufeff" + sortie.getvalue()


# ------------------------------------------------------------------ verdict de l'étude de faisabilité
VERDICTS = {
    "faisable": "Faisable",
    "reserves": "Faisable avec réserves",
    "non_faisable": "Non faisable en l'état",
    "inconnu": "Verdict à confirmer",
}


def verdict(synthese: str) -> str:
    """Code du verdict écrit par le Chef de projet en tête de la synthèse (« Verdict : … »)."""
    m = re.search(r"verdict\W*:?\W*(.{0,90})", synthese or "", re.IGNORECASE)
    ligne = (m.group(1) if m else (synthese or "")[:120]).lower().replace("’", "'")
    if re.search(r"non[\s-]faisable|pas faisable|infaisable|irr[ée]alisable|risqu", ligne):
        return "non_faisable"
    if re.search(r"r[ée]serve", ligne):
        return "reserves"
    if "faisable" in ligne:
        return "faisable"
    return "inconnu"


# ------------------------------------------------------------------ parcours : une étape après l'autre
# 0 : rien de décrit · 1 : fiche projet écrite, étude à lancer · 2 : étude faite, verdict à trancher
# · 3 : faisable, la gestion de projet est ouverte.
ETAPES_PARCOURS = ("Accueil", "Démarrer un projet", "Étude de faisabilité", "Gestion de projet")
FAISABLES = ("faisable", "reserves")


def decision_etude(synthese: str) -> dict:
    """Après l'étude : le verdict, et « go » s'il est faisable (avec ou sans réserves)."""
    code = verdict(synthese)
    return {"verdict": code, "decision": "go" if code in FAISABLES else ""}


def phase(mem: dict) -> int:
    if not mem.get("projet"):
        return 0
    if not mem.get("synthese"):
        return 1
    f = mem.get("faisabilite") or decision_etude(mem["synthese"])  # projets d'avant le parcours
    return 3 if f.get("decision") == "go" else 2


def demarrer_gestion(mem: dict) -> bool:
    """Ouvre la gestion de projet : Gantt et risques de départ tirés de la fiche et de la base de
    connaissances (règles écrites), sans écraser ce que l'équipe a déjà saisi. True si quelque chose change."""
    change = False
    if not mem.get("gantt"):
        mem["gantt"], change = gantt_initial(mem["projet"]), True
        from aipm import equipe  # les responsables viennent des rôles de l'équipe

        equipe.remplir_gantt(mem["gantt"], equipe.membres_propres(mem.get("equipe", [])))
    if not mem.get("risques"):
        mem["risques"], change = risques_suggeres(mem["projet"]), True
    return change


# ------------------------------------------------------------------ charte de projet
def charte(mem: dict, t=lambda s: s) -> str:
    """Charte de projet en Markdown, assemblée par le code : la fiche (cahier des charges), le verdict et
    le cadrage de l'étude, les jalons du Gantt, les risques principaux et les décisions retenues.
    `t` traduit les intitulés (les valeurs saisies par l'équipe restent telles quelles)."""
    p = mem.get("projet", {})

    def ligne(libelle: str, valeur) -> str:
        return f"- **{t(libelle)} :** {valeur}" if valeur else None

    parties = [
        f"### {t('Charte de projet')} · {p.get('nom') or t('Projet')}",
        ligne("Idée", p.get("idee")),
        ligne("Type de projet", p.get("type")),
        ligne("Pour qui", p.get("cible")),
        ligne("Équipe", p.get("taille")),
        ligne("Compétences", p.get("competences")),
        ligne("Durée", p.get("duree")),
        ligne("Budget", p.get("budget")),
        ligne("Où en est le projet", p.get("etape")),
    ]
    f = mem.get("faisabilite") or decision_etude(mem.get("synthese", ""))
    parties += [
        "",
        f"#### {t('Faisabilité')}",
        ligne("Verdict de l'étude", t(VERDICTS[f["verdict"]])),
    ]
    if cadrage := (mem.get("tableau", {}).get("cadrage") or {}).get("texte"):
        parties += ["", f"#### {t('Objectifs et périmètre')}", cadrage.strip()]
    jalons = [x for x in taches_valides(mem.get("gantt", [])) if x.get("jalon")]
    if jalons:
        parties += ["", f"#### {t('Jalons')}"]
        parties += [f"- {x['fin']:%d/%m/%Y} · {t(x['jalon'])} ({t(x['tache'])})" for x in jalons]
    risques = sorted(risques_valides(mem.get("risques", [])), key=lambda r: -r["score"])[:3]
    if risques:
        parties += ["", f"#### {t('Risques principaux')}"]
        parties += [
            f"- **{t(r['titre'])}** ({t('criticité')} {r['score']}) : {t(r.get('preventif', ''))}"
            for r in risques
        ]
    if mem.get("faits"):
        parties += ["", f"#### {t('Décisions prises')}"] + [f"- {x}" for x in mem["faits"]]
    parties += [
        "",
        f"#### {t('Parties prenantes')}",
        f"- {t('L’équipe projet')} ({p.get('taille') or t('à préciser')})",
        f"- {t('Le tuteur ou l’encadrant de l’école')}",
        f"- {t('Les utilisateurs visés')} : {p.get('cible') or t('à préciser')}",
    ]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(x for x in parties if x is not None))


# ------------------------------------------------------------------ pourquoi ce verdict
# Chaque sous-chef écrit « Décision : … / D'abord : … / Attention : … » (CONSIGNE_BILAN). On en tire,
# service par service, s'il bloque le projet, s'il émet une réserve, et ce qu'il faudrait changer.
BLOQUE = re.compile(
    r"non[\s-]faisable|pas faisable|infaisable|impossible|irr[ée]a(?:lisable|liste)|insuffisant|"
    r"pas assez|manque d|trop (?:court|cher|[ée]lev[ée]|ambitieux|juste|faible)|d[ée]passe|"
    r"incompatible|bloqu",
    re.IGNORECASE,
)
RESERVE = re.compile(
    r"r[ée]serve|sous condition|[àa] condition|risqu|limit[ée]|serr[ée]|difficile|incertain",
    re.IGNORECASE,
)
# Paramètres de départ que chaque service regarde (champs de la fiche projet)
LEVIERS = {
    "Ingénieur technique": ["competences", "taille", "duree"],
    "Marketing": ["cible", "type"],
    "Comptable": ["budget", "duree"],
    "Juriste": ["type"],
    "Chef de projet": ["duree", "taille"],
}
ETATS = {"bloque": "Bloque le projet", "reserve": "Réserve", "ok": "Faisable"}


def _ligne_bilan(bilan: str, mot: str) -> str:
    m = re.search(rf"{mot}\W*:\W*(.+)", bilan or "", re.IGNORECASE)
    return m.group(1).strip(" *-") if m else ""


def raisons(mem: dict) -> list[dict]:
    """Pour chaque service : son état (bloque / reserve / ok), sa décision, son point d'attention et les
    paramètres de la fiche qui le font bouger."""
    sortie = []
    for service, bilan in (mem.get("bilans") or {}).items():
        decision, attention = _ligne_bilan(bilan, "D[ée]cision"), _ligne_bilan(bilan, "Attention")
        debut = decision[
            :70
        ].lower()  # le sous-chef annonce d'abord faisable / réserves / non faisable
        dit = (
            "bloque"
            if re.search(r"non[\s-]faisable|pas faisable|infaisable", debut)
            else "reserve"
            if re.search(r"r[ée]serve", debut)
            else "ok"
            if "faisable" in debut
            else ""
        )
        etat = dit or (
            "bloque"
            if BLOQUE.search(decision) or BLOQUE.search(attention)
            else "reserve"
            if RESERVE.search(decision)
            else "ok"
        )
        sortie.append(
            {
                "service": service,
                "etat": etat,
                "decision": decision or bilan.strip()[:240],
                "attention": attention,
                "leviers": LEVIERS.get(service, []),
            }
        )
    ordre = {"bloque": 0, "reserve": 1, "ok": 2}
    return sorted(sortie, key=lambda r: ordre[r["etat"]])


def raison_verdict(synthese: str) -> str:
    """La raison principale donnée par le Chef sur la ligne « Verdict : … », sans le mot du verdict."""
    m = re.search(r"verdict\W*:?\W*(.+)", synthese or "", re.IGNORECASE)
    if not m:
        return ""
    texte = re.sub(
        r"^\W*(?:non[\s-]faisable|pas faisable|faisable avec r[ée]serves?|faisable)\W*",
        "",
        m.group(1).strip(" *"),
        flags=re.IGNORECASE,
    )
    return texte.strip(" *.:-–—,")


# ------------------------------------------------------------------ lecture rapide
def _phrase(texte: str, maxi: int = 120) -> str:
    """Première phrase, sans mise en forme Markdown, coupée proprement si elle est trop longue."""
    texte = re.sub(r"\*\*|__|`|\[S\d+\]", "", texte).strip(" -•*")
    phrase = re.split(r"(?<=[.!?])\s", texte, maxsplit=1)[0].strip()
    return phrase if len(phrase) <= maxi else phrase[:maxi].rsplit(" ", 1)[0] + "…"


def _tableau_court(lignes: list[str], rangs: int = 5, cellule: int = 60) -> str:
    """Un tableau Markdown réduit : 5 lignes au plus, cellules coupées."""

    def couper(c: str) -> str:
        c = re.sub(r"\*\*|<br\s*/?>", " ", c).strip(" -")
        c = re.split(r"(?<=[.!?])\s|\s-\s", c, maxsplit=1)[0]
        return c if len(c) <= cellule else c[:cellule].rsplit(" ", 1)[0] + "…"

    entete, sep, *corps = lignes
    garder = [entete, sep] + corps[:rangs]
    sortie = []
    for i, l in enumerate(garder):
        cellules = [x for x in l.strip().strip("|").split("|")]
        sortie.append(
            "| " + " | ".join(x.strip() if i == 1 else couper(x) for x in cellules) + " |"
        )
    if len(corps) > rangs:
        sortie.append(
            f"| … {len(corps) - rangs} de plus |"
            + " |" * (len(garder[0].strip().strip("|").split("|")) - 1)
        )
    return "\n".join(sortie)


def en_bref(texte: str) -> dict:
    """La réponse d'un sous-agent en lecture rapide : un tableau réduit s'il y en a un, sinon 3 points courts,
    et un exemple s'il en cite un. Le texte complet reste disponible à côté."""
    lignes = (texte or "").splitlines()
    table = [l for l in lignes if l.strip().startswith("|")]
    points = []
    for l in lignes:
        s = l.strip()
        if not s or s.startswith("|") or re.match(r"(?i)sources?\s*:", s.strip("* ")):
            continue
        titre = re.match(r"^[-•*\s]*\*\*(.+?)\*\*\s*:?\s*(.*)$", s)
        point = (
            f"{titre.group(1).rstrip(' :')} : {_phrase(titre.group(2), 110)}"
            if titre and titre.group(2)
            else _phrase(s)
            if titre is None
            else ""
        )
        if point and len(point) > 12 and not point.endswith(":") and point not in points:
            points.append(point)
    exemple = next(
        (
            m.group(1).strip()
            for l in lignes
            if (
                m := re.search(
                    r"(?:^|[\s*(])(?:[Pp]ar exemple|[Ee]xemple)\s*[:,]\s*([A-ZÀ-Ý«\"].{15,})", l
                )
            )
        ),
        "",
    )
    return {
        "table": _tableau_court(table) if len(table) >= 3 else "",
        "points": [] if len(table) >= 3 else points[:3],
        "exemple": _phrase(exemple, 150),
    }


# ------------------------------------------------------------------ chemin critique
def predecesseurs(taches: list[dict]) -> dict[str, list[str]]:
    """Tâches qui doivent finir avant chacune. Colonne « Après » (n° séparés par des virgules) ;
    vide : la tâche suit celle d'avant dans la liste (les 6 étapes s'enchaînent)."""
    nums = [str(t["num"]) for t in taches]
    sortie = {}
    for i, t in enumerate(taches):
        dit = [x.strip() for x in re.split(r"[,; ]+", str(t.get("apres") or "")) if x.strip()]
        dit = [
            n
            for n in (x.zfill(2) if x.isdigit() else x for x in dit)
            if n in nums and n != str(t["num"])
        ]
        sortie[str(t["num"])] = (
            dit if dit or str(t.get("apres") or "").strip() == "-" else nums[i - 1 : i]
        )
    return sortie


def chemin_critique(taches: list[dict]) -> dict:
    """Méthode du chemin critique sur les dates du Gantt : marge (en jours) de chaque tâche, c'est-à-dire de
    combien elle peut glisser sans retarder la fin du projet. Marge 0 = tâche critique."""
    valides = sorted(taches_valides(taches), key=lambda t: (t["debut"], str(t["num"])))
    if not valides:
        return {"marges": {}, "critiques": [], "jours": 0}
    preds = predecesseurs(valides)
    succ = {str(t["num"]): [] for t in valides}
    for n, ps in preds.items():
        for p in ps:
            succ[p].append(n)
    par_num = {str(t["num"]): t for t in valides}
    fin_projet = max(t["fin"] for t in valides)
    tard = {}  # fin au plus tard de chaque tâche
    for t in reversed(valides):
        n = str(t["num"])
        suivantes = [
            tard[s] - (par_num[s]["fin"] - par_num[s]["debut"]) - timedelta(days=1)
            for s in succ[n]
            if s in tard
        ]
        tard[n] = min(suivantes) if suivantes else fin_projet
    marges = {n: (tard[n] - par_num[n]["fin"]).days for n in par_num}
    critiques = [str(t["num"]) for t in valides if marges[str(t["num"])] <= 0]
    debut = min(t["debut"] for t in valides)
    return {"marges": marges, "critiques": critiques, "jours": (fin_projet - debut).days + 1}
