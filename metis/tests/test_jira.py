"""Le connecteur Jira contre un faux Jira (httpx.MockTransport), comme dans aipm-rag."""

import json

import httpx
import pytest
from aipm import jira

R = {"site": "https://equipe.atlassian.net", "email": "a@b.fr", "token": "jeton", "projet": "MET"}


def faux_jira(etat):
    def repondre(req: httpx.Request) -> httpx.Response:
        etat.setdefault("appels", []).append((req.method, req.url.path))
        assert req.url.host == "equipe.atlassian.net"
        if req.url.path == "/rest/api/3/myself":
            return httpx.Response(200, json={"displayName": "Nour"})
        if req.url.path == "/rest/api/3/project/search":
            return httpx.Response(
                200, json={"values": [{"key": "MET", "name": "Marcus"}, {"key": "bad key"}]}
            )
        if req.url.path == "/rest/api/3/issue" and req.method == "POST":
            n = len(etat.setdefault("crees", [])) + 1
            if etat.get("panne_apres") and n > etat["panne_apres"]:
                return httpx.Response(500, text="secret interne")
            etat["crees"].append(json.loads(req.content)["fields"])
            return httpx.Response(201, json={"key": f"MET-{n}"})
        if req.url.path == "/rest/api/3/search/jql":
            return httpx.Response(
                200,
                json={
                    "issues": [
                        {
                            "key": "MET-1",
                            "fields": {
                                "summary": "01 Cadrage",
                                "assignee": {"displayName": "Lina"},
                                "status": {"name": "Terminé", "statusCategory": {"key": "done"}},
                            },
                        },
                        {
                            "key": "MET-2",
                            "fields": {
                                "summary": "02 Étude",
                                "status": {
                                    "name": "En cours",
                                    "statusCategory": {"key": "indeterminate"},
                                },
                            },
                        },
                    ]
                },
            )
        if req.url.path.endswith("/transitions") and req.method == "GET":
            return httpx.Response(
                200,
                json={
                    "transitions": [
                        {
                            "id": "11",
                            "name": "Démarrer",
                            "to": {"name": "En cours", "statusCategory": {"key": "indeterminate"}},
                        },
                        {
                            "id": "31",
                            "name": "Finir",
                            "to": {"name": "Done", "statusCategory": {"key": "done"}},
                        },
                    ]
                },
            )
        if req.url.path.endswith("/transitions") and req.method == "POST":
            etat["transition"] = json.loads(req.content)["transition"]["id"]
            return httpx.Response(204)
        return httpx.Response(404)

    return httpx.MockTransport(repondre)


def gantt():
    return [
        {
            "num": "01",
            "tache": "Cadrage",
            "debut": "2026-12-18",
            "fin": "2026-12-25",
            "statut": "À faire",
            "responsable": "À définir",
        },
        {
            "num": "02",
            "tache": "Étude",
            "debut": "2026-12-26",
            "fin": "2027-01-09",
            "statut": "À faire",
            "responsable": "À définir",
        },
    ]


@pytest.mark.parametrize(
    "site",
    [
        "http://equipe.atlassian.net",
        "https://evil.com",
        "https://a.atlassian.net.evil.com",
        "https://u:p@equipe.atlassian.net",
        "https://equipe.atlassian.net:8443",
        "https://equipe.atlassian.net/chemin",
        "https://equipe.atlassian.net?x=1",
        "",
    ],
)
def test_seul_un_site_jira_cloud_est_accepte(site):
    assert jira.hote_site(site) is None


def test_site_valide_et_reglages():
    assert jira.hote_site("https://Equipe.atlassian.net/") == "equipe.atlassian.net"
    assert jira.configure(R)
    assert set(jira.problemes({"site": "x", "email": "y", "token": "a b"})) == {
        "AIPM_JIRA_URL",
        "AIPM_JIRA_EMAIL",
        "AIPM_JIRA_TOKEN",
    }


def test_cles_verifiees_avant_la_requete():
    with pytest.raises(jira.ErreurJira):
        jira.cle_projet('MET" OR 1=1')
    with pytest.raises(jira.ErreurJira):
        jira.cle_ticket("MET-1) OR (1")


def test_connexion_projets_et_creation():
    etat = {}
    c = jira.Jira(R, faux_jira(etat))
    assert c.moi() == "Nour"
    assert c.projets() == [{"cle": "MET", "nom": "Marcus"}]
    t = gantt()
    n, err = jira.envoyer_gantt(c, t, "met")
    assert (n, err) == (2, "") and [x["jira"] for x in t] == ["MET-1", "MET-2"]
    assert (
        etat["crees"][0]["duedate"] == "2026-12-25"
        and etat["crees"][0]["description"]["type"] == "doc"
    )
    assert jira.envoyer_gantt(c, t, "MET") == (0, "")  # rien n'est créé deux fois


def test_panne_en_route_garde_les_tickets_deja_crees():
    etat = {"panne_apres": 1}
    t = gantt()
    n, err = jira.envoyer_gantt(jira.Jira(R, faux_jira(etat)), t, "MET")
    assert n == 1 and "1 ticket(s) créé(s)" in err and "secret" not in err
    assert t[0]["jira"] == "MET-1" and "jira" not in t[1]


def test_synchronisation_dans_les_deux_sens():
    etat = {}
    c = jira.Jira(R, faux_jira(etat))
    t = gantt()
    t[0]["jira"], t[1]["jira"] = "MET-1", "MET-2"
    res = jira.synchroniser(c, t, "MET")
    assert res["lus"] == 2 and [x["statut"] for x in t] == ["Terminée", "En cours"]
    assert t[0]["responsable"] == "Lina"
    avant = [dict(x) for x in t]
    t[1]["statut"] = "Terminée"
    assert jira.pousser_statuts(c, avant, t) == (1, []) and etat["transition"] == "31"


def test_erreurs_sans_texte_de_jira():
    def refus(req):
        return httpx.Response(401, text="jeton=abc détails internes")

    with pytest.raises(jira.ErreurJira) as e:
        jira.Jira(R, httpx.MockTransport(refus)).moi()
    assert "abc" not in str(e.value) and "jeton API" in str(e.value)
