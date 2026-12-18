# Architecture de Marcus – version agents

Responsable : Membre 4 (avec le Membre 1). À compléter avant le mardi 16.

## Vue d'ensemble

```
Question de l'utilisateur
        |
        v
[ Chef de projet = orchestrateur ]   aipm/agents/chef_projet.py
  1. choisit 1 agent (2 au maximum) par mots-clés ; demande à Hermes seulement si c'est ambigu
        |
        v
[ Agent spécialiste ]                aipm/agents/<agent>.py  (forme commune : aipm/agents/base.py)
  2. choisit 1 sous-agent par mots-clés
  3. cherche 3 extraits dans SES documents (data/raw/<dossier>/, recherche BM25 : aipm/retriever.py)
  4. demande une réponse courte et sourcée à Hermes 3 (3B) via Ollama (aipm/llm.py)
        |
        v
Réponse : agent + sous-agent + texte + sources + alerte « À valider » si besoin
```

## Choix techniques et pourquoi

| Choix | Pourquoi | Alternative écartée |
|---|---|---|
| Hermes 3 (3B) en local avec Ollama | Gratuit, sans internet, tourne sur une carte graphique de 4 Go | Modèle en ligne : payant |
| Une tâche par sous-agent, consignes courtes | Un petit modèle suit mieux une consigne simple | Une seule grosse consigne |
| Choix de l'agent par mots-clés d'abord | Rapide, prévisible, gratuit | Tout confier à Hermes : se trompe souvent |
| Fiches rédigées en français | Les modèles de l'école sont des formulaires vides : Hermes les recopiait | Modèles de l'école seuls |
| Alerte ajoutée par le code | S'affiche même si le modèle l'oublie | Compter sur la consigne |

## À compléter

- Schéma (image) pour la présentation
- Temps de réponse mesurés
