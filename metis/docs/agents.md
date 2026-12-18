# Les agents de Marcus

Chaque agent ne cherche que dans son dossier `data/raw/<dossier>/`, choisit un sous-agent selon des mots-clés, puis demande la réponse à Hermes 3 (3B) avec les extraits trouvés. L'alerte « À valider » est ajoutée par le code, pas par le modèle.

## Chef de projet (orchestrateur)
- Rôle : organiser le projet (objectifs, planning, risques) et aiguiller chaque question vers 1 ou 2 agents.
- Sous-agents : Cadrage, Planning et jalons, Risques.
- Documents : 7 modèles PBP de l'école (charte de projet, checklist risques, plan de capacité, gestion du changement, rapport d'avancement, retour d'expérience, ordre du jour) + 2 fiches en français (planning, risques).
- Exemples : « Comment découper mon projet en étapes sur 12 semaines ? », « Quels sont les principaux risques de mon projet ? »
- Limites : ne connaît pas les dates officielles de l'école (alerte « À valider » sur les questions de date, de note ou de soutenance).

## Ingénieur technique
- Rôle : dire si le projet est réalisable, aider à choisir les technologies et définir le MVP.
- Sous-agents : Faisabilité, Choix des technologies, Prototype (MVP).
- Documents : 6 sujets de projets P2026 de l'école, modèle d'analyse d'alternatives + 3 fiches (faisabilité, choix des technologies, MVP).
- Exemples : « Arduino ou Raspberry Pi pour mon objet connecté ? », « C'est quoi un MVP et qu'est-ce que je dois mettre dedans ? »
- Limites : conseils généraux ; ne remplace pas un test technique sur le point le plus risqué.

## Juriste
- Rôle : expliquer les statuts juridiques, la protection des créations et le RGPD.
- Sous-agents : Statut juridique, Propriété intellectuelle, Contrats et RGPD.
- Documents : modèle d'accord d'engagement de l'école + 4 fiches tirées de sources officielles (entreprendre.service-public.gouv.fr, inpi.fr, cnil.fr) : statuts, propriété intellectuelle, RGPD, accord entre associés.
- Exemples : « Micro-entreprise ou SAS, c'est quoi la différence ? », « Est-ce que je peux breveter mon invention ? »
- Limites : information générale, jamais un conseil juridique. Alerte systématique. Les montants (plafonds 2026, tarifs INPI) sont datés du 11/12/2026 et à revérifier.

## Marketing
- Rôle : vérifier qu'il existe des clients, analyser la concurrence, préparer le pitch.
- Sous-agents : Étude de marché, Concurrence, Pitch.
- Documents : 3 modèles de l'école (liste des bénéfices, résumé exécutif, plan de communication) + 4 fiches (étude de marché, persona, concurrence, pitch).
- Exemples : « Comment décrire ma cible avec un persona ? », « Fais-moi le pitch de mon appli de covoiturage pour les étudiants de mon école ».
- Limites : ne connaît pas les vrais concurrents d'un projet (pas d'accès à Internet) ; il faut les chercher soi-même.

## Comptable
- Rôle : lister les dépenses, présenter les financements possibles, expliquer la rentabilité.
- Sous-agents : Budget prévisionnel, Financements, Rentabilité.
- Documents : 3 modèles de l'école (analyse coûts-bénéfices, plan de gestion des coûts, calculateur VAN/TRI) + 3 fiches (budget, aides et financements dont le statut étudiant-entrepreneur, rentabilité).
- Exemples : « Quelles dépenses prévoir pour lancer mon appli ? », « Je suis étudiant, il y a des aides pour créer mon entreprise ? »
- Limites : n'écrit aucun montant inventé (« à estimer (devis) ») ; chiffres indicatifs à faire valider par un expert-comptable.
