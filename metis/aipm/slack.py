"""Slack : un message de suivi du projet (verdict, prochaines actions, Gantt, risques critiques)
envoyé dans un canal par un « webhook entrant ». Réglage dans .env : AIPM_SLACK_WEBHOOK
(https://hooks.slack.com/services/…). Sans réglage, le message s'affiche pour être copié."""

from __future__ import annotations

import os
import re

import httpx

from . import gestion


def webhook() -> str:
    return os.getenv("AIPM_SLACK_WEBHOOK", "").strip()


def configure() -> bool:
    return webhook().startswith("https://hooks.slack.com/")


def message(mem: dict) -> str:
    """Résumé du projet au format Slack (mrkdwn), fait par le code à partir de la mémoire."""
    p = mem.get("projet", {})
    lignes = [f"*Marcus · {p.get('nom') or 'Projet'}* : {p.get('idee', '')}".strip()]
    if verdict := gestion.VERDICTS.get((mem.get("faisabilite") or {}).get("verdict")):
        lignes.append(f"*Faisabilité :* {verdict}")
    actions = re.findall(r"^\s*\d+\.\s*(.+)$", mem.get("synthese", ""), re.MULTILINE)
    if actions:
        lignes.append("*Prochaines actions :*")
        lignes += [f"{i}. {re.sub(r'[*_]', '', a).strip()}" for i, a in enumerate(actions[:5], 1)]
    if mem.get("gantt"):
        av = gestion.avancement_gantt(mem["gantt"])
        lignes.append(
            f"*Gantt :* {av['terminees']}/{av['total']} tâches terminées, {av['en_cours']} en cours, "
            f"{len(av['retard'])} en retard"
        )
        lignes += [f"• En retard : {t['num']} {t['tache']}" for t in av["retard"][:3]]
    critiques = [
        r
        for r in gestion.risques_valides(mem.get("risques", []))
        if r["niveau"] == "Critique" and r.get("statut") not in gestion.TRAITES
    ]
    if critiques:
        lignes.append("*Risques critiques :*")
        lignes += [f"• {r['titre']} : {r.get('preventif', '')}" for r in critiques[:3]]
    return "\n".join(lignes)


class SlackErreur(Exception):
    pass


def envoyer(texte: str, url: str | None = None) -> None:
    url = url or webhook()
    try:
        r = httpx.post(url, json={"text": texte}, timeout=10)
    except httpx.HTTPError as e:
        raise SlackErreur(f"Slack injoignable ({e.__class__.__name__}).") from e
    if r.status_code != 200:
        raise SlackErreur(f"Slack a refusé le message ({r.status_code} : {r.text[:80]}).")
