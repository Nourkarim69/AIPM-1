# Travailler à plusieurs sur Marcus

1. Début de séance : `git checkout main` puis `git pull`.
2. Une branche par tâche : `git checkout -b agent-finance`.
3. Ne modifier que **ses** fichiers. Pour `aipm/llm.py`, `aipm/retriever.py`, `aipm/agents/base.py` ou `aipm/agents/chef_projet.py` : demander au Membre 1.
4. Ajouter ses fichiers un par un (jamais `git add .` au hasard), commit avec un message clair, `git push -u origin <branche>`.
5. Ouvrir une Pull Request sur GitHub ; le Membre 1 relit et fusionne.
6. `data/registre_sources.csv` est partagé : faire `git pull` juste avant de le modifier, et la Pull Request juste après.
7. Jamais sur Git : `.venv/`, `.env`, `data/feedback/`, `eval/results/`.
8. Bloqué plus de 30 minutes ? Écrire sur le groupe ce qu'on a tapé et le message d'erreur.

Tester son agent : `python -m aipm.essai <fichier-agent> "question"` – Tester le routage : `python -m eval.run_eval_agents`.
