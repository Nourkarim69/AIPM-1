"""Comptes de Marcus : qui peut se connecter, avec quel rôle (admin ou utilisateur).

Tout reste sur le PC, dans data/comptes.json (hors de Git). Les mots de passe ne sont jamais
enregistrés en clair : on garde seulement un sel aléatoire et l'empreinte PBKDF2-SHA256.
Chaque compte a son propre dossier de projets : data/projets/comptes/<identifiant>/.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path

from . import config

FICHIER = config.DATA_DIR / "comptes.json"
RACINE_PROJETS = config.DATA_DIR / "projets"
DOSSIERS = RACINE_PROJETS / "comptes"
ROLES = {"admin": "Administrateur", "utilisateur": "Utilisateur"}
TOURS = 200_000  # itérations PBKDF2 : lent à deviner, rapide à vérifier une fois
MDP_MIN = 6
IDENTIFIANT = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")


class ErreurCompte(ValueError):
    """Message lisible à afficher tel quel à l'utilisateur."""


# ------------------------------------------------------------------ fichier
def _lire() -> dict:
    try:
        return json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ecrire(comptes: dict) -> None:
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    FICHIER.write_text(json.dumps(comptes, ensure_ascii=False, indent=2), encoding="utf-8")


def _maintenant() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")


def _empreinte(mdp: str, sel: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", mdp.encode("utf-8"), bytes.fromhex(sel), TOURS).hex()


def _verifier_mdp(mdp: str) -> None:
    if len(mdp) < MDP_MIN:
        raise ErreurCompte(f"Le mot de passe doit faire au moins {MDP_MIN} caractères.")


def normaliser(identifiant: str) -> str:
    return identifiant.strip().lower()


# ------------------------------------------------------------------ lecture
def existe_un_compte() -> bool:
    return bool(_lire())


def lister() -> list[dict]:
    """Tous les comptes, les admins d'abord : [{identifiant, nom, role, cree, derniere_connexion}]."""
    comptes = [
        {"identifiant": k, **{c: v for c, v in d.items() if c not in ("sel", "empreinte")}}
        for k, d in _lire().items()
    ]
    return sorted(comptes, key=lambda c: (c["role"] != "admin", c["identifiant"]))


def trouver(identifiant: str) -> dict | None:
    """Le compte (sans le mot de passe), ou None s'il a été supprimé."""
    d = _lire().get(identifiant)
    return {"identifiant": identifiant, "nom": d["nom"], "role": d["role"]} if d else None


def visite_vue(identifiant: str) -> bool:
    """Le compte a-t-il déjà vu (ou passé) la visite guidée ?"""
    return bool(_lire().get(identifiant, {}).get("visite_vue"))


def marquer_visite(identifiant: str) -> None:
    comptes = _lire()
    if identifiant in comptes:
        comptes[identifiant]["visite_vue"] = True
        _ecrire(comptes)


def nb_admins() -> int:
    return sum(1 for d in _lire().values() if d["role"] == "admin")


def dossier(identifiant: str) -> Path:
    """Le dossier de projets d'un compte."""
    return DOSSIERS / identifiant


def dossier_proprietaire() -> Path:
    """Dossier du premier admin (utilisé par le bot Telegram), sinon l'ancien dossier commun."""
    admins = [c["identifiant"] for c in lister() if c["role"] == "admin"]
    return dossier(admins[0]) if admins else RACINE_PROJETS


# ------------------------------------------------------------------ connexion
def connecter(identifiant: str, mdp: str) -> dict | None:
    """Le compte si le mot de passe est bon, sinon None (sans dire lequel des deux est faux)."""
    identifiant = normaliser(identifiant)
    comptes = _lire()
    compte = comptes.get(identifiant)
    if not compte:
        _empreinte(mdp, secrets.token_hex(16))  # même durée qu'un vrai essai
        return None
    if not hmac.compare_digest(_empreinte(mdp, compte["sel"]), compte["empreinte"]):
        return None
    compte["derniere_connexion"] = _maintenant()
    _ecrire(comptes)
    return {"identifiant": identifiant, "nom": compte["nom"], "role": compte["role"]}


# ------------------------------------------------------------------ gestion
def creer(identifiant: str, nom: str, mdp: str, role: str = "utilisateur") -> None:
    identifiant = normaliser(identifiant)
    if not IDENTIFIANT.match(identifiant):
        raise ErreurCompte(
            "Identifiant : 3 à 30 caractères, lettres sans accent, chiffres, « . », « - » ou « _ »."
        )
    if role not in ROLES:
        raise ErreurCompte("Rôle inconnu.")
    _verifier_mdp(mdp)
    comptes = _lire()
    if identifiant in comptes:
        raise ErreurCompte(f"L'identifiant « {identifiant} » est déjà pris.")
    # Le premier admin reprend les projets faits avant les comptes
    premier = role == "admin" and not any(d["role"] == "admin" for d in comptes.values())
    sel = secrets.token_hex(16)
    comptes[identifiant] = {
        "nom": nom.strip() or identifiant,
        "role": role,
        "sel": sel,
        "empreinte": _empreinte(mdp, sel),
        "cree": _maintenant(),
        "derniere_connexion": "",
    }
    _ecrire(comptes)
    dossier(identifiant).mkdir(parents=True, exist_ok=True)
    if premier:
        _reprendre_anciens_projets(identifiant)


def _reprendre_anciens_projets(identifiant: str) -> None:
    """Les projets faits avant les comptes reviennent au premier admin."""
    cible = dossier(identifiant)
    for f in list(RACINE_PROJETS.glob("*.json")) + list(RACINE_PROJETS.glob("actif.txt")):
        if not (cible / f.name).exists():
            shutil.move(str(f), cible / f.name)


def changer_mdp(identifiant: str, mdp: str) -> None:
    _verifier_mdp(mdp)
    comptes = _lire()
    if identifiant not in comptes:
        raise ErreurCompte("Compte introuvable.")
    sel = secrets.token_hex(16)
    comptes[identifiant].update(sel=sel, empreinte=_empreinte(mdp, sel))
    _ecrire(comptes)


def changer_role(identifiant: str, role: str) -> None:
    comptes = _lire()
    if identifiant not in comptes or role not in ROLES:
        raise ErreurCompte("Compte ou rôle introuvable.")
    if comptes[identifiant]["role"] == "admin" and role != "admin" and nb_admins() == 1:
        raise ErreurCompte("Il faut garder au moins un administrateur.")
    comptes[identifiant]["role"] = role
    _ecrire(comptes)


def supprimer(identifiant: str, avec_projets: bool = True) -> None:
    comptes = _lire()
    if identifiant not in comptes:
        raise ErreurCompte("Compte introuvable.")
    if comptes[identifiant]["role"] == "admin" and nb_admins() == 1:
        raise ErreurCompte("Impossible de supprimer le dernier administrateur.")
    del comptes[identifiant]
    _ecrire(comptes)
    if avec_projets:
        shutil.rmtree(dossier(identifiant), ignore_errors=True)


def projets_de(identifiant: str) -> list[dict]:
    """Projets d'un compte, pour la page Administration : [{id, nom, maj, memoire}]."""
    resultat = []
    for f in sorted(dossier(identifiant).glob("*.json")):
        try:
            donnees = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if donnees.get("projet"):
            p = donnees["projet"]
            resultat.append(
                {
                    "id": f.stem,
                    "nom": p.get("nom") or p.get("idee", "Sans nom")[:30],
                    "maj": donnees.get("maj", ""),
                    "memoire": donnees,
                }
            )
    return resultat
