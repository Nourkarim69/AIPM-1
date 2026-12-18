"""Évaluation de Marcus sur le jeu de questions eval/questions.json.

Usage :
    python -m eval.run_eval              # recherche seulement (gratuit, sans IA)
    python -m eval.run_eval --llm        # recherche + réponses de l'IA (consomme des crédits API)

Mesures produites :
- Recherche : la bonne source est-elle dans les extraits trouvés (hit@k) ?
- Avec --llm : temps de réponse (médiane, p95), présence de citations [S1],
  étiquette école/général, et détection de l'incertitude pour les questions
  sans réponse fiable.
La justesse des réponses se note À LA MAIN : remplir la colonne
« note_humaine » (0, 1 ou 2) du fichier CSV produit dans eval/results/.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aipm import config
from aipm.assistant import UNCERTAIN_MARKER, Assistant

QUESTIONS = Path(__file__).with_name("questions.json")
RESULTS_DIR = Path(__file__).with_name("results")
UNCERTAIN_PATTERNS = re.compile(
    r"à valider|tuteur|superviseur|ne (?:sais|peux) pas|aucun document|pas d'information",
    re.IGNORECASE,
)


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f} % ({n}/{d})" if d else "n/a"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="génère aussi les réponses avec l'IA")
    parser.add_argument("-k", type=int, default=config.TOP_K)
    args = parser.parse_args()

    if args.llm and not config.llm_enabled():
        sys.exit(
            "--llm demandé mais l'IA n'est pas configurée (ANTHROPIC_API_KEY ou AIPM_MODE=claude)."
        )
    if not args.llm:
        config.MODE = "offline"

    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    assistant = Assistant()
    rows = []
    for q in questions:
        ans = assistant.ask(q["question"], k=args.k)
        found = [h.chunk["source"] for h in ans.hits]
        expected = q["sources_attendues"]
        hit = (
            any(any(e.lower() in s.lower() for s in found) for e in expected) if expected else None
        )
        flagged = (
            ans.low_support
            or UNCERTAIN_MARKER in ans.text
            or (args.llm and bool(UNCERTAIN_PATTERNS.search(ans.text)))
        )
        row = {
            "id": q["id"],
            "categorie": q["categorie"],
            "question": q["question"],
            "source_trouvee": "" if hit is None else ("oui" if hit else "non"),
            "incertitude_attendue": "oui" if q["incertitude_attendue"] else "non",
            "incertitude_signalee": "oui" if flagged else "non",
            "citations": "oui" if re.search(r"\[S\d+\]", ans.text) else "non",
            "etiquette_ecole_general": "oui" if ("🏫" in ans.text or "📘" in ans.text) else "non",
            "latence_s": f"{ans.latency_s:.2f}",
            "mode": ans.mode,
            "erreur": ans.error,
            "sources": " ; ".join(found),
            "reponse": ans.text,
            "note_humaine": "",
        }
        rows.append(row)
        print(
            f"{q['id']:4} source={row['source_trouvee'] or '-':3} incertitude={row['incertitude_signalee']:3} "
            f"{row['latence_s']}s  {q['question'][:60]}"
        )

    RESULTS_DIR.mkdir(exist_ok=True)
    out = (
        RESULTS_DIR / f"eval_{'llm' if args.llm else 'recherche'}_{datetime.now():%Y%m%d_%H%M}.csv"
    )
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)

    answerable = [r for r in rows if r["source_trouvee"]]
    uncertain = [r for r in rows if r["incertitude_attendue"] == "oui"]
    certain = [r for r in rows if r["incertitude_attendue"] == "non"]
    print("\n===== RÉSUMÉ =====")
    print(
        f"Bonne source trouvée (hit@{args.k})        : "
        f"{pct(sum(r['source_trouvee'] == 'oui' for r in answerable), len(answerable))}"
    )
    for cat in ("ecole", "general"):
        sub = [r for r in answerable if r["categorie"] == cat]
        print(
            f"   dont {cat:8}                        : {pct(sum(r['source_trouvee'] == 'oui' for r in sub), len(sub))}"
        )
    print(
        f"Incertitude signalée quand attendue      : "
        f"{pct(sum(r['incertitude_signalee'] == 'oui' for r in uncertain), len(uncertain))}"
    )
    print(
        f"Fausses alertes d'incertitude            : "
        f"{pct(sum(r['incertitude_signalee'] == 'oui' for r in certain), len(certain))}"
    )
    if args.llm:
        lat = sorted(float(r["latence_s"]) for r in rows)
        p95 = lat[min(len(lat) - 1, round(0.95 * (len(lat) - 1)))]
        print(
            f"Réponses avec citations [S1]             : {pct(sum(r['citations'] == 'oui' for r in certain), len(certain))}"
        )
        print(
            f"Réponses avec étiquette école/général    : {pct(sum(r['etiquette_ecole_general'] == 'oui' for r in certain), len(certain))}"
        )
        print(
            f"Latence médiane / p95                    : {statistics.median(lat):.1f} s / {p95:.1f} s"
        )
        print(f"Erreurs API                              : {sum(bool(r['erreur']) for r in rows)}")
    print(f"\nRésultats détaillés : {out}")
    print("Pense à remplir la colonne « note_humaine » (0 = faux, 1 = partiel, 2 = correct).")


if __name__ == "__main__":
    main()
