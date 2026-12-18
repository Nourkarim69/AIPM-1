"""WBS, Google Agenda (.ics) et Slack de la page Projet."""

from datetime import date

import httpx
import pytest
from aipm import agenda, gestion, slack

PROJET = {"nom": "GreenBox", "idee": "un boîtier qui prévient quand arroser", "duree": "3 mois"}


def memoire_test():
    return {
        "projet": PROJET,
        "gantt": gestion.gantt_initial(PROJET, date(2027, 1, 4)),
        "tableau": {"marche": {}, "mvp": {}},
        "risques": gestion.risques_suggeres(PROJET),
        "synthese": "Verdict : faisable avec réserves\n1. Interroger 5 utilisateurs (Marketing)\n2. Faire le MVP",
        "faisabilite": {"verdict": "reserves", "decision": "go"},
    }


def test_wbs_phases_et_lots():
    lignes = gestion.wbs(memoire_test())
    assert lignes[0] == {**lignes[0], "code": "1", "intitule": "GreenBox"}
    phases = [l for l in lignes if l["niveau"] == 2]
    assert [p["code"] for p in phases] == [f"1.{i}" for i in range(1, 7)]
    lots = [l for l in lignes if l["niveau"] == 3]
    assert all(l["code"].count(".") == 2 for l in lots)
    # un lot est marqué « préparé » seulement si la sous-tâche de l'étude existe
    assert {l["etude"] for l in lots} == {None, "marche", "mvp"}
    dot = gestion.wbs_dot(lignes)
    assert (
        dot.startswith("digraph")
        and '"r" -> "1.2"' in dot
        and dot.count("<TR><TD ALIGN") == len(lots)
    )
    assert gestion.wbs_csv(lignes).count("\n") == len(lignes) + 1


def test_wbs_sans_gantt_utilise_les_etapes():
    assert len([l for l in gestion.wbs({"projet": PROJET}) if l["niveau"] == 2]) == 6


def test_ics_et_lien_google():
    texte = agenda.ics(memoire_test())
    assert texte.startswith("BEGIN:VCALENDAR") and texte.rstrip().endswith("END:VCALENDAR")
    assert texte.count("BEGIN:VEVENT") == 12  # 6 tâches + 6 jalons
    assert "DTSTART;VALUE=DATE:20270104" in texte
    j = agenda.jalons(memoire_test())
    assert len(j) == 6 and j[0]["lien"].startswith(
        "https://calendar.google.com/calendar/render?action=TEMPLATE"
    )


def test_message_slack():
    m = slack.message(memoire_test())
    assert "*Marcus · GreenBox*" in m and "*Faisabilité :* Faisable avec réserves" in m
    assert "1. Interroger 5 utilisateurs (Marketing)" in m and "*Gantt :* 0/6" in m


def test_envoi_slack(monkeypatch):
    recus = []

    def poster(url, json, timeout):
        recus.append((url, json))
        return httpx.Response(200, text="ok")

    monkeypatch.setattr(slack.httpx, "post", poster)
    slack.envoyer("bonjour", "https://hooks.slack.com/services/T/B/X")
    assert recus == [("https://hooks.slack.com/services/T/B/X", {"text": "bonjour"})]
    monkeypatch.setattr(slack.httpx, "post", lambda *a, **k: httpx.Response(404, text="no_service"))
    with pytest.raises(slack.SlackErreur):
        slack.envoyer("x", "https://hooks.slack.com/services/T/B/X")


@pytest.mark.parametrize(
    "texte, code",
    [
        ("**Verdict :** Faisable avec réserves\n1. …", "reserves"),
        ("Verdict : faisable, l'équipe a les compétences", "faisable"),
        ("Verdict : non faisable en 1 mois sans budget", "non_faisable"),
        ("Verdict : risqué, le budget ne suffit pas", "non_faisable"),
        ("Verdict : pas faisable", "non_faisable"),
        ("(Hermes indisponible)", "inconnu"),
        ("", "inconnu"),
    ],
)
def test_verdict(texte, code):
    assert gestion.verdict(texte) == code


def test_parcours():
    assert gestion.phase({"projet": {}}) == 0
    assert gestion.phase({"projet": PROJET, "synthese": ""}) == 1
    # projet d'avant le parcours : le verdict de la synthèse décide
    assert gestion.phase({"projet": PROJET, "synthese": "Verdict : faisable avec réserves"}) == 3
    assert gestion.phase({"projet": PROJET, "synthese": "Verdict : non faisable"}) == 2
    mem = {
        "projet": PROJET,
        "synthese": "Verdict : non faisable",
        "faisabilite": {"verdict": "non_faisable", "decision": "go"},
    }  # l'équipe a choisi de continuer
    assert gestion.phase(mem) == 3
    assert gestion.decision_etude("Verdict : faisable") == {"verdict": "faisable", "decision": "go"}
    assert gestion.decision_etude("rien") == {"verdict": "inconnu", "decision": ""}
    vide = {"projet": PROJET, "gantt": [], "risques": []}
    assert gestion.demarrer_gestion(vide) and len(vide["gantt"]) == 6 and vide["risques"]
    assert not gestion.demarrer_gestion(vide)  # rien n'est écrasé


def test_charte():
    mem = memoire_test()
    mem["tableau"] = {"cadrage": {"texte": "Objectif : un prototype en 3 mois."}}
    mem["faits"] = ["on a choisi la SASU"]
    texte = gestion.charte(mem)
    assert texte.startswith("### Charte de projet · GreenBox")
    for attendu in (
        "- **Idée :** un boîtier",
        "- **Verdict de l'étude :** Faisable avec réserves",
        "Objectif : un prototype en 3 mois.",
        "#### Jalons",
        "#### Risques principaux",
        "- on a choisi la SASU",
        "#### Parties prenantes",
    ):
        assert attendu in texte
    assert "Budget" not in texte  # champ vide : pas de ligne
    assert gestion.charte(mem, t=str.upper).startswith("### CHARTE DE PROJET · GreenBox")


def test_raisons_du_verdict():
    mem = {
        "bilans": {
            "Comptable": "- **Décision :** Non faisable : le budget ne couvre pas le prototype.\n- **D'abord :** chiffrer.\n"
            "- **Attention :** les composants coûtent plus que prévu.",
            "Marketing": "- **Décision :** Faisable, la cible est claire.\n- **Attention :** concurrence forte.",
            "Ingénieur technique": "- **Décision :** Faisable avec réserves : l'équipe manque d'électronique.",
        }
    }
    r = gestion.raisons(mem)
    assert [x["service"] for x in r] == [
        "Comptable",
        "Ingénieur technique",
        "Marketing",
    ]  # bloquant d'abord
    assert [x["etat"] for x in r] == ["bloque", "reserve", "ok"]
    assert "budget" in r[0]["leviers"] and r[0]["attention"].startswith("les composants")
    assert (
        gestion.raison_verdict("**Verdict :** Non faisable : 3 mois ne suffisent pas.\n1. x")
        == "3 mois ne suffisent pas"
    )
    assert gestion.raison_verdict("Verdict : faisable") == ""


def test_en_bref():
    texte = (
        "Pour GreenBox, je recommande Scrum. Les sprints durent 2 semaines.\n\n**Équipe :** 4 rôles clairs. Le reste.\n"
        "- Un point de suivi chaque lundi.\nExemple : Une réunion de 15 minutes le matin.\n"
    )
    b = gestion.en_bref(texte)
    assert (
        b["points"][0] == "Pour GreenBox, je recommande Scrum."
        and b["points"][1] == "Équipe : 4 rôles clairs."
    )
    assert len(b["points"]) == 3 and b["exemple"] == "Une réunion de 15 minutes le matin."
    table = "Intro :\n| A | B |\n| - | - |\n" + "".join(f"| ligne {i} | x |\n" for i in range(8))
    court = gestion.en_bref(table)
    assert (
        court["points"] == []
        and "… 3 de plus" in court["table"]
        and court["table"].count("ligne") == 5
    )


def test_chemin_critique():
    g = gestion.gantt_initial({"duree": "1 mois"}, date(2026, 12, 18))
    cc = gestion.chemin_critique(g)
    assert cc["critiques"] == ["01", "02", "03", "04", "05", "06"] and cc["jours"] == 30
    g[2]["apres"], g[3]["apres"] = "01", "02"  # la conception ne bloque plus le prototype
    cc = gestion.chemin_critique(g)
    assert "03" not in cc["critiques"] and cc["marges"]["03"] > 0 and cc["critiques"][-1] == "06"
