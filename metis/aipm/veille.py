"""Veille des sources officielles : une page citée par Marcus a-t-elle changé ?

Les fiches recopient des chiffres officiels (taux de cotisations, seuils de TVA, tarifs INPI…)
qui changent chaque année. Ce script relit chaque page citée dans data/raw/ et compare son texte
à la dernière lecture : une page modifiée ou introuvable = la fiche est à relire.

    python -m aipm.veille            # liste les pages changées depuis la dernière veille
    python -m aipm.veille --rapide   # seulement les pages des outils de calcul (taux et seuils)

Rien n'est modifié dans les fiches : c'est l'équipe qui relit la page et met la fiche à jour.
Empreintes gardées dans data/cache/veille.json (non versionné).
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import requests

from . import config

FICHIER = config.DATA_DIR / "cache" / "veille.json"
LIEN = re.compile(r"\]\((https?://[^)\s]+)\)")
# Pages dont un outil de calcul (aipm/outils.py) recopie des chiffres : à surveiller en priorité
CHIFFRES = ("F23961", "F21746", "F37398", "seuil-rentabilite", "inpi.fr")


def pages_citees() -> dict[str, list[str]]:
    """{url: [fiches qui la citent]}, pour toutes les fiches de data/raw/ et pour aipm/outils.py."""
    pages: dict[str, list[str]] = {}
    fichiers = list((config.DATA_DIR / "raw").rglob("*.md")) + [Path(__file__).parent / "outils.py"]
    for f in fichiers:
        for url in LIEN.findall(f.read_text(encoding="utf-8", errors="ignore")):
            pages.setdefault(url, []).append(f.name)
    return pages


def texte_utile(page: str) -> str:
    """Texte visible de la page, sans les menus ni les scripts, pour ne pas alerter pour rien."""
    page = re.sub(r"(?is)<(script|style|nav|header|footer|noscript)\b.*?</\1>", " ", page)
    page = html.unescape(re.sub(r"(?s)<[^>]+>", " ", page))
    page = re.sub(r"\s+", " ", page)
    # Dates de consultation, jetons, compteurs : changent à chaque visite sans changer le contenu
    return re.sub(r"\b\d{1,2}[:/]\d{2}(?:[:/]\d{2,4})?\b", "", page).strip()


def empreinte(url: str) -> tuple[str, str]:
    """(empreinte, erreur). Une erreur réseau n'est pas un changement : elle est signalée à part."""
    try:
        r = requests.get(
            url, timeout=20, headers={"User-Agent": "Marcus-veille/1.0 (projet etudiant)"}
        )
    except requests.RequestException as e:
        return "", f"injoignable ({e.__class__.__name__})"
    if r.status_code >= 400:
        return "", f"erreur HTTP {r.status_code}"
    r.encoding = r.encoding or "utf-8"
    return hashlib.sha256(texte_utile(r.text).encode("utf-8")).hexdigest()[:16], ""


def veiller(rapide: bool = False) -> dict[str, list]:
    pages = pages_citees()
    if rapide:
        pages = {u: f for u, f in pages.items() if any(c in u for c in CHIFFRES)}
    try:
        avant = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        avant = {}
    bilan = {"changees": [], "erreurs": [], "nouvelles": [], "identiques": []}
    maintenant = datetime.now().strftime("%d/%m/%Y")
    for i, (url, fiches) in enumerate(sorted(pages.items()), 1):
        print(f"\r{i}/{len(pages)} pages relues", end="", flush=True)
        emp, erreur = empreinte(url)
        ligne = (url, sorted(set(fiches)))
        if erreur:
            bilan["erreurs"].append((*ligne, erreur))
            continue
        ancien = avant.get(url, {}).get("empreinte")
        if ancien is None:
            bilan["nouvelles"].append(ligne)
            avant[url] = {"empreinte": emp, "lue": maintenant}
        elif ancien != emp:
            # L'ancienne empreinte est gardée : la page reste signalée tant que la fiche n'est pas relue
            bilan["changees"].append((*ligne, avant[url].get("lue", "?")))
        else:
            bilan["identiques"].append(ligne)
            avant[url]["lue"] = maintenant
    print()
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    FICHIER.write_text(json.dumps(avant, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilan


def marquer_relue(url: str) -> None:
    """Après mise à jour de la fiche : la nouvelle version de la page devient la référence."""
    avant = json.loads(FICHIER.read_text(encoding="utf-8"))
    emp, erreur = empreinte(url)
    if erreur:
        sys.exit(f"{url} : {erreur}")
    avant[url] = {"empreinte": emp, "lue": datetime.now().strftime("%d/%m/%Y")}
    FICHIER.write_text(json.dumps(avant, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Page marquée comme relue :", url)


def main() -> None:
    if sys.argv[1:2] == ["--relue"] and len(sys.argv) > 2:
        return marquer_relue(sys.argv[2])
    b = veiller(rapide="--rapide" in sys.argv)
    print(
        f"{len(b['identiques'])} pages identiques, {len(b['nouvelles'])} enregistrées pour la première fois."
    )
    if b["changees"]:
        print(
            f"\n{len(b['changees'])} page(s) modifiée(s) : relire la page puis mettre la fiche à jour."
        )
        for url, fiches, depuis in b["changees"]:
            print(f"- {url}\n  fiches : {', '.join(fiches)} (identique jusqu'au {depuis})")
        print("\nUne fois la fiche à jour : python -m aipm.veille --relue <url>")
    if b["erreurs"]:
        print(
            f"\n{len(b['erreurs'])} page(s) non lue(s) (réseau, site qui bloque les robots, page déplacée) :"
        )
        for url, fiches, erreur in b["erreurs"]:
            print(f"- {url} : {erreur} (fiches : {', '.join(fiches)})")
    if not b["changees"] and not b["erreurs"]:
        print("Rien à relire.")


if __name__ == "__main__":
    main()
