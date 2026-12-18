"""Connecteur Jira Cloud, porté du projet aipm-rag (eniolaomotee, src/aipm_rag/connectors/jira.py).

Même technologie (httpx, API REST Jira Cloud v3) et mêmes garanties :

- **Seul le site Jira de l'utilisateur est appelé** : une adresse `https://<nom>.atlassian.net`,
  vérifiée à la lecture des réglages et avant chaque appel. Les redirections ne sont pas suivies
  et les variables de proxy de la machine sont ignorées (`trust_env=False`).
- **Rien de ce que dit Jira n'est répété dans un message d'erreur** : l'erreur est choisie
  d'après le code HTTP seul, et ne contient ni l'adresse ni le jeton.
- **Les clés sont vérifiées avant d'entrer dans une adresse ou une requête JQL.**
- **Création par lot avec reprise** : si Jira s'arrête en route, on sait quels tickets existent
  déjà, pour ne pas les créer deux fois.

Ajouts pour Marcus : lien entre une tâche du Gantt et son ticket, synchronisation des statuts
dans les deux sens (Gantt → Jira par transition, Jira → Gantt par catégorie de statut).

Réglages dans `.env` : AIPM_JIRA_URL, AIPM_JIRA_EMAIL, AIPM_JIRA_TOKEN (jeton API Atlassian),
AIPM_JIRA_PROJET (clé par défaut). Testé avec un faux Jira (`httpx.MockTransport`, tests/test_jira.py).
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlsplit

import httpx

SUFFIXE = ".atlassian.net"
DELAI_S = 10.0
MAX_PROJETS = 50
MAX_TICKETS = 50
MAX_TITRE = 255

_HOTE = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?" + re.escape(SUFFIXE))
_PROJET = re.compile(r"[A-Z][A-Z0-9_]{1,19}")
_TICKET = re.compile(r"[A-Z][A-Z0-9_]{1,19}-[0-9]{1,9}")
_EMAIL = re.compile(r"[^\s:@]+@[^\s:@]+\.[^\s:@]+")

# Statuts du Gantt de Marcus ↔ catégories de statut de Jira (new / indeterminate / done)
VERS_GANTT = {"new": "À faire", "indeterminate": "En cours", "done": "Terminée"}
VERS_JIRA = {
    "À faire": ("to do", "à faire", "a faire", "open", "backlog"),
    "En cours": ("in progress", "en cours"),
    "Terminée": ("done", "terminé", "terminée", "fini", "closed", "resolved"),
}


class ErreurJira(Exception):
    """Toujours un message fixe, écrit ici : jamais le texte de la réponse de Jira."""

    def __init__(self, message: str, crees: list[dict] | None = None):
        super().__init__(message)
        self.crees = crees or []


# ------------------------------------------------------------------ vérifications
def hote_site(site: str) -> str | None:
    """L'hôte d'une adresse de site Jira Cloud, ou None si ce n'en est pas une.

    `https`, un seul nom sous `.atlassian.net`, rien d'autre : ni utilisateur, mot de passe, port,
    chemin, requête ou fragment. Un `/` final est accepté (c'est ce que montre le navigateur)."""
    try:
        parts = urlsplit(site.strip())
        port = parts.port
    except ValueError:
        return None
    hote = (parts.hostname or "").lower()
    if (
        parts.scheme != "https"
        or parts.username is not None
        or parts.password is not None
        or port is not None
        or parts.path not in ("", "/")
        or parts.query
        or parts.fragment
        or "?" in site
        or "#" in site
        or not _HOTE.fullmatch(hote)
    ):
        return None
    return hote


def cle_projet(cle: str) -> str:
    cle = (cle or "").strip().upper()
    if not _PROJET.fullmatch(cle):
        raise ErreurJira(
            "La clé du projet Jira doit ressembler à MET ou DEMO (lettres majuscules, chiffres)."
        )
    return cle


def cle_ticket(cle: str) -> str:
    cle = (cle or "").strip().upper()
    if not _TICKET.fullmatch(cle):
        raise ErreurJira("Un ticket Jira ressemble à MET-12.")
    return cle


def reglages() -> dict:
    return {
        "site": os.getenv("AIPM_JIRA_URL", ""),
        "email": os.getenv("AIPM_JIRA_EMAIL", ""),
        "token": os.getenv("AIPM_JIRA_TOKEN", ""),
        "projet": os.getenv("AIPM_JIRA_PROJET", ""),
    }


def problemes(r: dict | None = None) -> dict[str, str]:
    """Ce qui ne va pas dans les réglages, champ par champ (vide si tout est bon)."""
    r = r or reglages()
    trouves = {}
    if hote_site(r.get("site", "")) is None:
        trouves["AIPM_JIRA_URL"] = (
            "doit être l'adresse de ton Jira Cloud, comme https://mon-equipe.atlassian.net"
        )
    if not _EMAIL.fullmatch(r.get("email", "")):
        trouves["AIPM_JIRA_EMAIL"] = "doit être l'adresse e-mail de ton compte Atlassian"
    jeton = r.get("token", "")
    if not jeton or any(c.isspace() or not c.isprintable() for c in jeton):
        trouves["AIPM_JIRA_TOKEN"] = "doit être un jeton API, sans espace"
    return trouves


def configure(r: dict | None = None) -> bool:
    return not problemes(r)


# ------------------------------------------------------------------ le seul endroit où Jira est appelé
class Jira:
    def __init__(self, r: dict | None = None, transport: httpx.BaseTransport | None = None):
        self.r = r or reglages()
        self._transport = transport  # les tests passent un faux Jira ici

    @property
    def hote(self) -> str:
        hote = hote_site(self.r.get("site", ""))
        if hote is None:
            raise ErreurJira(
                "L'adresse Jira n'est pas un site Jira Cloud (https://…atlassian.net)."
            )
        return hote

    def lien(self, cle: str) -> str:
        return f"https://{self.hote}/browse/{cle}"

    def _appel(
        self,
        methode: str,
        chemin: str,
        *,
        params=None,
        json=None,
        refus="Ce compte Jira n'a pas le droit de faire ça.",
    ):
        try:
            with httpx.Client(
                base_url=f"https://{self.hote}",
                auth=(self.r.get("email", ""), self.r.get("token", "")),
                headers={"Accept": "application/json"},
                timeout=DELAI_S,
                follow_redirects=False,
                trust_env=False,
                transport=self._transport,
            ) as client:
                rep = client.request(methode, chemin, params=params, json=json)
        except httpx.HTTPError:
            raise ErreurJira(
                "Jira ne répond pas : vérifie la connexion internet et l'adresse du site."
            ) from None
        if rep.status_code == 401:
            raise ErreurJira(
                "Jira refuse la connexion : vérifie l'e-mail et le jeton API dans .env."
            )
        if rep.status_code == 403:
            raise ErreurJira(refus)
        if rep.status_code == 404:
            raise ErreurJira(
                "Jira ne trouve pas ce projet ou ce ticket (ou ce compte ne le voit pas)."
            )
        if rep.status_code == 429:
            raise ErreurJira("Jira demande d'attendre un peu (trop de requêtes).")
        if 300 <= rep.status_code < 400:
            raise ErreurJira("Jira a voulu rediriger la requête : elle n'a pas été suivie.")
        if rep.status_code >= 400:
            raise ErreurJira(f"Jira a refusé la demande (code {rep.status_code}).")
        if not rep.content:
            return None
        try:
            return rep.json()
        except ValueError:
            raise ErreurJira("Jira a répondu quelque chose d'illisible.") from None

    # --- lectures
    def moi(self) -> str:
        """Vérifie la connexion ; renvoie le nom du compte."""
        u = self._appel(
            "GET",
            "/rest/api/3/myself",
            refus="Jira refuse la connexion : vérifie l'e-mail et le jeton API.",
        )
        nom = u.get("displayName") if isinstance(u, dict) else None
        return nom.strip() if isinstance(nom, str) and nom.strip() else "compte Jira"

    def projets(self) -> list[dict]:
        page = self._appel(
            "GET",
            "/rest/api/3/project/search",
            params={"maxResults": MAX_PROJETS, "orderBy": "key"},
        )
        valeurs = page.get("values") if isinstance(page, dict) else None
        return [
            {"cle": p["key"], "nom": p.get("name") if isinstance(p.get("name"), str) else p["key"]}
            for p in (valeurs if isinstance(valeurs, list) else [])
            if isinstance(p, dict) and isinstance(p.get("key"), str) and _PROJET.fullmatch(p["key"])
        ]

    def tickets(self, projet: str, cles: list[str] | None = None) -> list[dict]:
        """Tickets d'un projet (ou seulement ceux de `cles`), les plus récents d'abord."""
        projet = cle_projet(projet)
        jql = f'project = "{projet}"'
        if cles:
            jql += " AND key in (" + ", ".join(cle_ticket(c) for c in cles) + ")"
        trouve = self._appel(
            "POST",
            "/rest/api/3/search/jql",
            json={
                "jql": jql + " ORDER BY updated DESC",
                "maxResults": MAX_TICKETS,
                "fields": ["summary", "status", "assignee", "duedate"],
            },
        )
        liste = trouve.get("issues") if isinstance(trouve, dict) else None
        sortie = []
        for t in liste if isinstance(liste, list) else []:
            if (
                not isinstance(t, dict)
                or not isinstance(t.get("key"), str)
                or not _TICKET.fullmatch(t["key"])
            ):
                continue
            f = t.get("fields") if isinstance(t.get("fields"), dict) else {}
            statut = f.get("status") if isinstance(f.get("status"), dict) else {}
            cat = (
                statut.get("statusCategory")
                if isinstance(statut.get("statusCategory"), dict)
                else {}
            )
            resp = f.get("assignee") if isinstance(f.get("assignee"), dict) else {}
            sortie.append(
                {
                    "cle": t["key"],
                    "titre": str(f.get("summary") or "")[:300],
                    "statut": str(statut.get("name") or "")[:60],
                    "categorie": cat.get("key"),
                    "responsable": str(resp.get("displayName") or "")[:100],
                }
            )
        return sortie

    # --- écritures (toujours après un clic de l'utilisateur)
    def creer(self, projet: str, elements: list[dict]) -> list[dict]:
        """Crée un ticket par élément {titre, description, echeance?}. Renvoie [{cle, lien}]."""
        projet = cle_projet(projet)
        crees: list[dict] = []
        for e in elements:
            champs = {
                "project": {"key": projet},
                "summary": e["titre"].strip()[:MAX_TITRE],
                "issuetype": {"name": "Task"},
            }
            if e.get("description", "").strip():
                champs["description"] = _document(e["description"])
            if e.get("echeance"):
                champs["duedate"] = str(e["echeance"])[:10]
            try:
                fait = self._appel("POST", "/rest/api/3/issue", json={"fields": champs})
            except ErreurJira as err:
                if not crees:
                    raise
                raise ErreurJira(
                    f"Jira s'est arrêté en route : {len(crees)} ticket(s) créé(s) avant l'erreur. "
                    + str(err),
                    crees,
                ) from None
            cle = fait.get("key") if isinstance(fait, dict) else None
            if not isinstance(cle, str) or not _TICKET.fullmatch(cle):
                raise ErreurJira("Jira n'a pas dit quel ticket il a créé.", crees)
            crees.append({"cle": cle, "lien": self.lien(cle)})
        return crees

    def deplacer(self, ticket: str, statut_gantt: str) -> bool:
        """Passe un ticket au statut du Gantt, par la transition qui y mène. False si aucune n'y mène."""
        ticket = cle_ticket(ticket)
        voulus = VERS_JIRA.get(statut_gantt, ())
        offertes = self._appel("GET", f"/rest/api/3/issue/{ticket}/transitions")
        trans = offertes.get("transitions") if isinstance(offertes, dict) else None
        choisie = None
        for t in trans if isinstance(trans, list) else []:
            if not isinstance(t, dict) or not isinstance(t.get("id"), str):
                continue
            vers = t.get("to") if isinstance(t.get("to"), dict) else {}
            cat = vers.get("statusCategory") if isinstance(vers.get("statusCategory"), dict) else {}
            noms = [
                str(vers.get("name") or "").strip().casefold(),
                str(t.get("name") or "").strip().casefold(),
            ]
            if any(n in voulus for n in noms) or VERS_GANTT.get(cat.get("key")) == statut_gantt:
                choisie = t["id"]
                break
        if choisie is None:
            return False
        self._appel(
            "POST", f"/rest/api/3/issue/{ticket}/transitions", json={"transition": {"id": choisie}}
        )
        return True


def _document(texte: str) -> dict:
    """Texte brut au format de document de l'API v3 : un paragraphe par ligne."""
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": ligne}]}
            for ligne in (p.strip() for p in texte.splitlines())
            if ligne
        ],
    }


# ------------------------------------------------------------------ Gantt de Marcus ↔ Jira
def elements_gantt(taches: list[dict]) -> list[dict]:
    """Les tâches valides du Gantt qui n'ont pas encore de ticket, prêtes à créer."""
    from aipm.gestion import taches_valides

    return [
        {
            "num": t["num"],
            "titre": f"{t['num']} {t['tache']}",
            "echeance": t["fin"].isoformat(),
            "description": f"Du {t['debut']:%d/%m/%Y} au {t['fin']:%d/%m/%Y}.\n"
            f"Responsable : {t.get('responsable') or 'À définir'}.\nJalon : {t.get('jalon') or '—'}",
        }
        for t in taches_valides(taches)
        if not t.get("jira")
    ]


def envoyer_gantt(client: Jira, taches: list[dict], projet: str) -> tuple[int, str]:
    """Crée les tickets manquants et range leur clé dans les tâches. Renvoie (créés, erreur éventuelle)."""
    a_creer = elements_gantt(taches)
    erreur, crees = "", []
    try:
        crees = client.creer(projet, a_creer)
    except ErreurJira as e:
        erreur, crees = str(e), e.crees
    par_num = {e["num"]: c["cle"] for e, c in zip(a_creer, crees)}
    for t in taches:
        if t.get("num") in par_num:
            t["jira"] = par_num[t["num"]]
    return len(crees), erreur


def synchroniser(client: Jira, taches: list[dict], projet: str) -> dict:
    """Lit le statut des tickets liés et met le Gantt à jour (Jira fait foi). Renvoie un résumé."""
    lies = [t["jira"] for t in taches if t.get("jira")]
    if not lies:
        return {"lus": 0, "changes": []}
    par_cle = {t["cle"]: t for t in client.tickets(projet, lies)}
    changes = []
    for t in taches:
        j = par_cle.get(t.get("jira"))
        if not j:
            continue
        nouveau = VERS_GANTT.get(j["categorie"])
        if nouveau and nouveau != t.get("statut"):
            changes.append(f"{t['num']} {t['tache']} : {t.get('statut')} → {nouveau}")
            t["statut"] = nouveau
        if j["responsable"] and t.get("responsable") in ("", "À définir", None):
            t["responsable"] = j["responsable"]
    return {"lus": len(par_cle), "changes": changes}


def pousser_statuts(client: Jira, avant: list[dict], apres: list[dict]) -> tuple[int, list[str]]:
    """Après un enregistrement du Gantt : déplace dans Jira les tickets dont le statut a changé."""
    anciens = {t.get("jira"): t.get("statut") for t in avant if t.get("jira")}
    faits, refus = 0, []
    for t in apres:
        cle = t.get("jira")
        if cle and cle in anciens and anciens[cle] != t.get("statut"):
            try:
                if client.deplacer(cle, t.get("statut", "")):
                    faits += 1
                else:
                    refus.append(
                        f"{cle} : pas de transition vers « {t.get('statut')} » dans ce flux Jira."
                    )
            except ErreurJira as e:
                refus.append(f"{cle} : {e}")
    return faits, refus
