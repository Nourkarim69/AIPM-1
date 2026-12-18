# Protocole de test avec de vrais utilisateurs

But : vérifier, avant la soutenance du 18/12/2026, que Marcus aide vraiment un étudiant ingénieur qui lance un projet.
Durée : 20 minutes par personne. Objectif : **5 étudiants** extérieurs au groupe (d'autres groupes PBP, d'autres promos).

## Avant

- Lancer Marcus (`lancer_agents.bat`), cliquer **Nouveau** pour un projet vide : le testeur décrit **son propre** projet.
- Un membre anime, un autre note (ne pas aider le testeur, sauf s'il est bloqué plus de 2 minutes).

## Pendant (3 tâches)

1. **Décrire son projet** dans « Mon projet » (5 min).
2. **Lancer toute l'équipe** puis lire le plan : « Qu'est-ce qui t'est utile ? Qu'est-ce qui est faux ou inutile ? » (8 min).
3. **Poser 3 questions** que le testeur se pose vraiment sur son projet, avec ses mots, et mettre 👍 ou 👎 à chaque réponse (7 min).

Noter : où le testeur hésite, ce qu'il dit à voix haute, les questions mal comprises.

## Après : 4 questions (de 1 à 5)

| Question | Testeur 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Les réponses concernent bien **mon** projet |  |  |  |  |  |
| Je fais confiance aux réponses (sources, chiffres) |  |  |  |  |  |
| Je sais quoi faire ensuite |  |  |  |  |  |
| J'utiliserais Marcus pour mon prochain projet |  |  |  |  |  |

Plus une question ouverte : « Qu'est-ce qui manque le plus ? »

## Exploiter les résultats

```powershell
.venv\Scripts\python.exe -m eval.notes retours
```

Ce bilan liste les 👍/👎 par agent et les dernières réponses jugées pas utiles. Pour chacune : ajouter une fiche, corriger une consigne ou un mot-clé de routage, puis relancer les tests (`docs/tests.md`).
Les réponses notées 👍 sont gardées et réutilisées pour les mêmes questions (réponses validées, `aipm/skills.py`).
