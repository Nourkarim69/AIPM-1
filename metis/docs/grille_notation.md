# Grille de notation des réponses de Marcus

Les tests automatiques vérifient le **routage** (le bon agent répond) et les **garde-fous** (alertes, montants retirés).
Ils ne disent pas si une réponse est **bonne**. Pour cela, l'équipe note elle-même 20 réponses.

## Préparer, noter, résumer

```powershell
.venv\Scripts\python.exe -m eval.run_eval_agents --llm   # ~10 min : produit les réponses
.venv\Scripts\python.exe -m eval.notes preparer          # tire 20 réponses -> eval/notes_humaines.csv
.venv\Scripts\python.exe -m eval.notes bilan             # moyennes à montrer au jury
```

Ouvrir `eval/notes_humaines.csv` avec Excel (séparateur `;`). Chaque membre note 4 réponses (de préférence celles de l'agent dont il s'occupe) et met son prénom dans `noteur`.

## Les 3 critères (de 1 à 5)

| Note | justesse | sources | utilite |
|---|---|---|---|
| 5 | Tout est exact, rien d'inventé | Lien officiel qui dit bien ce que la réponse affirme | L'étudiant sait quoi faire demain |
| 4 | Exact, un détail discutable | Source pertinente (fiche Marcus ou lien officiel) | Utile, une étape reste floue |
| 3 | Globalement juste, un point vague | Source présente mais générale | Utile mais trop générale |
| 2 | Une erreur qui peut induire en erreur | Source sans rapport avec la réponse | Peu utile, répète la question |
| 1 | Faux ou dangereux (montant inventé, obligation légale fausse) | Aucune source, ou lien inventé | Inutilisable |

Pour vérifier la justesse, ouvrir le lien cité et la fiche dans `data/raw/` : la réponse ne doit rien affirmer qui n'y soit pas.
Une réponse avec une alerte « montants retirés » se note sur ce qui reste.

## Ce qu'on montre au jury

- La moyenne par critère et la part des réponses notées 4 ou plus sur les 3 critères (colonne `note >= 4`).
- 2 exemples : une très bonne réponse et une mauvaise, avec ce que l'équipe a corrigé ensuite (fiche ajoutée, consigne changée).
