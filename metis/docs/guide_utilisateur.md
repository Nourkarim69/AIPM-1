# Guide utilisateur

## Lancer Marcus
Double-cliquer sur **`lancer_agents.bat`** dans le dossier du projet : il démarre Ollama si besoin, puis ouvre l'appli dans le navigateur (http://localhost:8501). Pour arrêter : fermer la fenêtre noire.

À la main : lancer Ollama (icône dans la barre des tâches ; `ollama list` doit afficher `hermes3:3b`), puis dans le dossier du projet `.venv\Scripts\streamlit run app_agents.py`.

## Se connecter
- Écran d'accueil : deux accès, **Utilisateur** et **Admin**. « Créer un compte » pour la première fois.
- Sur un nouveau PC, le premier compte créé dans l'accès Admin devient administrateur. Ensuite, seul un admin peut passer un compte en administrateur (page Administration).
- Chacun ne voit que ses projets. Le menu à ton nom, en haut de la barre de gauche, change le mot de passe ou déconnecte.

## Visite guidée (tuto)
- À la première connexion, des bulles expliquent chaque rubrique de l'écran : onglets, équipe, étapes, thèmes, compte, projets, sous-tâches, mémoire, raccourcis.
- **Suivant**, **Précédent**, **Passer** (ou les flèches du clavier, Échap pour fermer). Elle ne revient plus toute seule une fois vue.
- Bouton **Voir le tuto** de l'accueil : la relancer quand on veut.

## Thèmes
- L'icône palette, en haut à droite de chaque page : Sombre, Clair, Crème, Océan, Forêt, Violet, Contraste (le plus lisible au projecteur). Le logo suit le thème.

## La barre latérale (à gauche, flèche « >> » pour l'ouvrir)

- **Projets** : le projet ouvert et son avancement, « Nouveau » pour en commencer un autre, « Modifier », et « Mes autres projets » pour en rouvrir un en un clic.
- **L'équipe** : un panda par agent et un petit panda par sous-tâche (en couleur : faite ; en gris : à faire ; pâle : coupée). Un clic sur un agent montre ses sous-tâches avec un interrupteur chacune, l'interrupteur de l'agent entier, et « Lui poser une question ». Une sous-tâche coupée sort du bureau, du plan et du PDF.
- **Ce que Marcus retient** : les décisions que tu as données (« on a choisi la SASU », « notre budget est de 500 € »). Tous les agents en tiennent compte. La croix en efface une ; le champ « Ajouter une décision » en ajoute une.
- **Raccourcis** : lancer toute l'équipe, télécharger le plan, poser une question.

## 0. Accueil
- **L'équipe** : les 5 agents en petits pandas, chacun à sa couleur. Un clic sur un agent ouvre la page Questions avec cet agent déjà choisi.
- « Le détail de chaque agent » : rôle, sous-agents, fiches et travail fait sur ton projet.
- Les 3 étapes (cliquables), puis **Commencer** / **Voir le tuto** / **Mode démo (jury)**.

## 1. Décrire son projet (page « Mon projet »)

Deux façons, au choix : remplir le formulaire, ou **raconter son projet** dans la zone « Raconte ton projet » (ex. : « On est 3, on veut faire une appli pour aider les étudiants à trouver une coloc, on sait faire du Python, on a 3 mois et pas de budget »). Marcus remplit le formulaire, dit ce qu'il a compris et demande ce qui manque. On peut compléter en plusieurs messages, puis vérifier le formulaire avant d'enregistrer.
- Choisir dans les listes (type de projet, cible, équipe, compétences, durée, budget, avancement) ; « Autre… » ouvre une zone pour écrire. Seule l'idée est obligatoire. Puis « Enregistrer ».
- Marcus s'en souvient, même après avoir fermé l'appli.
- Plusieurs projets : liste « Mes projets » en haut à droite. « + Nouveau projet » en commence un autre sans effacer les précédents ; choisir un nom pour revenir à son plan. « Supprimer ce projet » n'efface que le projet ouvert.

## 2. Lancer l'équipe (page « Le bureau »)
- On voit le bureau : le Chef de projet en direction, 4 services avec leur sous-chef et leurs sous-agents, et la salle de réunion où arrivent les bilans. Le bureau qui travaille clignote, le texte s'écrit en direct en bas.
- « Agents actifs » : désactiver un agent dont le projet n'a pas besoin (ex. : pas de Juriste pour un projet d'école). Il ne travaille plus et ne répond plus pour ce projet ; le Chef de projet répond à sa place. Le choix est gardé pour chaque projet.
- Le résultat se lit ensuite dans « Plan du projet ».
- « Lancer l'équipe » : le Chef de projet confie chaque service à un sous-chef, qui répartit 16 sous-tâches entre ses sous-agents et remet un bilan ; le Chef écrit ensuite un verdict et les 5 prochaines actions (environ 3 minutes).
- Les missions sont rangées en 5 onglets (Organisation, Technique, Marché, Finances, Juridique). « Refaire » sur une carte : refaire seulement cette mission.
- Les agents se passent le travail : « S'appuie sur » indique ce qu'un agent a lu avant de répondre.
- Pour une démo : « Charger le projet exemple » (page Mon projet) donne un tableau déjà rempli, même sans Ollama.
- « Télécharger le plan » : ouvrir le fichier dans le navigateur, puis Imprimer → Enregistrer en PDF.
- « Journal des agents » montre qui a fait quoi et quand.

## 3. Poser une question (page « Questions »)
- Écrire la question en bas de la page, ou cliquer sur un exemple.
- Mode « Automatique » : le Chef de projet choisit 1 ou 2 agents. Pour forcer un agent (démo), le choisir dans « Qui répond ? » en haut de la page.
- Chaque réponse indique l'agent et le sous-agent, et se termine par « Sources : » avec les liens des pages officielles utilisées (cliquables). « Fiche Marcus » signale une fiche de bonnes pratiques sans page officielle.
- Un encadré jaune « À valider » signifie : vérifier avec un tuteur, un juriste ou un expert-comptable.
- On peut enchaîner : « et pour le budget ? » (l'agent connaît la question précédente).
- Un montant sans source est remplacé par « à estimer (devis) ».
- 👍 / 👎 enregistre ton avis dans `data/feedback/`.

## Calculs exacts

Donne tes chiffres dans la question et Marcus fait le calcul lui-même (exact, instantané, avec la source officielle) :
- « Charges fixes 18 000 €, CA prévu 40 000 €, charges variables 10 000 €, quel seuil de rentabilité ? »
- « Si je fais 2 000 € de prestations, combien de cotisations ? »
- « Fais-moi un rétroplanning pour le 20/03/2027 » (ou « planning sur 6 semaines »).
- « Je vais facturer 40 000 € de prestations, dois-je facturer la TVA ? » (seuils officiels 2026)
- « Mon boîtier coûte 30 € à fabriquer, à quel prix le vendre avec une marge de 40 % ? »
- « Arduino 25 €, capteur 15 €, boîtier 10 €, ça fait combien au total ? »

## Réponses validées

Mets 👍 à une bonne réponse : Marcus la garde pour ce projet et la redonne telle quelle si la même question revient (« Réponse validée par l'équipe »). Un 👎 la retire. Les calculs ne sont pas concernés (ils sont toujours refaits).

## Plan en PDF et mode démo

- Page « Le plan », bouton **Plan en PDF** : le plan complet avec les liens des sources officielles (le PDF est fait par Microsoft Edge, en 2 s environ).
- Accueil, bouton **Mode démo (jury)** : charge le projet exemple GreenBox et affiche 7 questions, chacune montrant une capacité de Marcus (accueil, calcul exact, mémoire, sources officielles…). Pendant les répétitions, chaque réponse est gardée : si Ollama plante le jour J, la démo continue avec elles.

## Sur Telegram

Une fois le bot configuré (voir README), écris-lui tes questions comme dans l'appli. Il répond pour le projet ouvert dans l'appli et retient les mêmes décisions. `/projet`, `/agents`, `/memoire`, `/plan` donnent le projet, l'équipe, ce qui est retenu et la synthèse. `/lancer` fait travailler toute l'équipe (environ 10 min) et envoie l'avancement service par service, puis la synthèse ; le plan apparaît aussi dans l'appli.

## Si ça ne marche pas
| Problème | Solution |
|---|---|
| Ollama plante pendant la démo | Les questions déjà posées pendant les répétitions ressortent avec la mention « réponse enregistrée » ; sinon, charger le projet exemple |
| « Hermes indisponible » | Lancer Ollama, puis `ollama run hermes3:3b "ok"` |
| « Je n'ai trouvé aucun document » | Reformuler, ou ajouter une fiche dans le dossier de l'agent puis `python -m aipm.ingest` |
| Réponse lente (> 20 s par agent) | Fermer les autres applications (le modèle doit tenir sur la carte graphique : `ollama ps` doit afficher 100% GPU) |
