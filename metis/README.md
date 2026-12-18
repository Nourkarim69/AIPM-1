# Fusion AIPM – Marcus, l'assistant de gestion de projet de l'ECE

Groupe M1 PBP – ECE – Sponsor : Mark Gray

**Fusion AIPM** assemble en une seule application les travaux de plusieurs équipes du projet AIPM. **Marcus** (une équipe de 5 agents IA) étudie la faisabilité du projet ; ensuite, l'étudiant pilote son projet avec un Gantt relié à Jira, les étapes à suivre, des questions-réponses sourcées, un registre des risques et un tableau de bord.

Tout tourne **sur le PC**, gratuitement : Python, Streamlit et le modèle Hermes 3 (3B) via Ollama. Le code fait tout ce qui doit être exact (dates, scores, calculs, choix de l'agent) ; le modèle ne fait que rédiger.

## Le parcours (schéma de l'équipe)

```
                 Projet
                   │
            ┌──────┴──────┐
            │    Marcus    │  faisabilité : 5 agents, 16 sous-tâches
            └──────┬──────┘
       [ Lancer ]  │  [ Réinitialiser projet ]
                   │
                  OK  (plan prêt)
   ┌───────────┬───┴──────┬──────────────┬─────────────────────┐
   ▼           ▼          ▼              ▼                     ▼
 Gantt +    Étapes pour  Q&R          Gestion des        Visualisation
 Jira       mener le     (Questions)  risques            risques / données
            projet (Plan)                                (Tableau de bord)
```

| Case du schéma | Dans l'appli | Repris de |
|---|---|---|
| Faisabilité, Lancer, Réinitialiser projet | Page **2. Étude de faisabilité** : « Lancer l'étude », verdict du Chef de projet ; s'il n'est pas faisable, « Réinitialiser » renvoie à la fiche projet ; s'il l'est, **3. Gestion de projet** s'ouvre | Marcus |
| Diagramme de Gantt + JIRA | **3. Gestion de projet**, rubriques **Gantt** et **Outils** : Gantt modifiable, retards, fichier CSV pour Jira ; connecteur Jira Cloud : création des tickets, lien tâche ↔ ticket, synchronisation des statuts dans les deux sens | Gantt de [PMA_Project](https://github.com/ayoubbelmaati/PMA_Project) ; connecteur Jira d'[aipm-rag](https://github.com/eniolaomotee/aipm-rag) ; étapes du rétroplanning de Marcus |
| Étapes pour mener le projet | **3. Gestion de projet**, rubriques **Plan** (synthèse, 5 actions, 16 sous-tâches), **Charte** (assemblée par le code) et **WBS** (phases et lots tirés de la base de connaissances) | Marcus |
| Outils de l'équipe | **3. Gestion de projet**, rubrique **Outils** : Jira, Slack (webhook `AIPM_SLACK_WEBHOOK`, point d'avancement), Google Agenda (fichier .ics et liens par jalon, sans compte Google) | Marcus |
| Q&R | **Assistant** flottant (bouton « Une question ? » en bas à droite, sur toutes les pages) : le bon agent répond avec ses sources | Marcus (RAG BM25, sources officielles) |
| Gestion des risques | **1. Démarrer un projet**, rubrique **Risques** : risques proposés d'après la fiche projet, probabilité × impact de 1 à 3, actions préventives et correctives, statuts | Barème et catégories de [PMA_Project](https://github.com/ayoubbelmaati/PMA_Project) |
| Visualisation risques / données | **Tableau de bord** (admins seulement) : cartes chiffrées animées, activité sur 14 jours, anneaux de santé du projet, activité heure par heure, fil des dernières actions ; matrice des risques ; rapport Word | Tableau de bord d'[AIPM-ECE/AIPM](https://github.com/AIPM-ECE/AIPM) ; matrice et export Word de [PMA_Project](https://github.com/ayoubbelmaati/PMA_Project) | Graphiques de [PMA_Project](https://github.com/ayoubbelmaati/PMA_Project) |

## Français / English et dictée vocale

- **Changer de langue** : bouton **EN** / **FR** en haut à droite, à côté du bouton soleil / lune
  (aussi sur la page de connexion). Le choix est gardé pour les prochaines ouvertures.
- **Interface** : tout le code écrit ses textes en français ; `aipm/langue.py` traduit ce que
  Streamlit affiche grâce au dictionnaire `locales/en.json` (textes exacts + modèles avec `{}`).
  Un texte sans traduction reste en français, rien ne casse. Pour lister ceux qui manquent :
  lancer l'appli avec `AIPM_LANGUE_MANQUES=1`, ils s'ajoutent à `data/langue_manques.txt`.
- **Agents en anglais** : une question posée en anglais est ramenée en mots français
  (`data/lexique_en_fr.csv`) pour choisir l'agent, chercher dans les fiches et calculer la
  confiance ; Hermes reçoit la question d'origine et répond en anglais. Les fiches restent en
  français. Le plan déjà rédigé par l'étude garde la langue dans laquelle il a été écrit.
- **Dictée** : bouton **Dicter** (micro) dans l'assistant et dans le chat de « Démarrer un projet ».
  Un clic pour parler, un 2e clic pour envoyer ; la question part automatiquement. La langue
  reconnue suit le bouton FR/EN. Fonctionne dans **Edge ou Chrome** (Web Speech API du
  navigateur) et demande l'autorisation du micro. La reconnaissance passe par le service vocal du
  navigateur : il faut Internet, contrairement au reste de Marcus.

## Une technologie reprise de chaque projet

| Projet | Technologie intégrée | Où dans le code |
|---|---|---|
| [AIPM-ECE/AIPM](https://github.com/AIPM-ECE/AIPM) | **Tableau de bord en SVG pur** (`Dashboard.jsx`, `Charts.jsx` : CountUp, Spark, AreaChart, Ring, Bars, HBars, indicateur « en direct ») porté en composant Streamlit v2, sans React | `assets/tableau_bord.js`, `assets/tableau_bord.css`, `gestion.donnees_tableau` |
| [eniolaomotee/aipm-rag](https://github.com/eniolaomotee/aipm-rag) | **Connecteur Jira Cloud** (`connectors/jira.py`) : **httpx**, API REST Jira v3, site vérifié (`*.atlassian.net` seulement), clés vérifiées avant la JQL, erreurs sans texte de Jira, reprise si Jira s'arrête en route, transitions de statut ; testé contre un faux Jira (`httpx.MockTransport`) | `aipm/jira.py`, `tests/test_jira.py` |
| [ayoubbelmaati/PMA_Project](https://github.com/ayoubbelmaati/PMA_Project) | **python-docx** (`plan.py`, `export_docx`) : rapport Word modifiable (fiche, synthèse, services, Gantt numéroté, registre des risques coloré) ; barème des risques et matrice | `aipm/rapport.py`, `aipm/gestion.py` |

| [AIPM-ECE/AIPM](https://github.com/AIPM-ECE/AIPM) | **Seuil de confiance et refus** (`reponse.py` : sous le seuil, pas d'appel au modèle, renvoi vers le tuteur) et **glossaire ECE** (fonction F4) : 37 termes, sigles et noms des modèles de l'école, définis pour le modèle et montrés sous la réponse | `aipm/fiabilite.py`, `data/glossaire_ece.csv` |
| [ayoubbelmaati/PMA_Project](https://github.com/ayoubbelmaati/PMA_Project) | **Import de documents** (`ingest.py`) : PDF, Word (ordre paragraphes/tableaux), PowerPoint (diapos, tableaux, notes), texte ; découpage avec chevauchement ; recherche BM25 dans les documents du projet | `aipm/documents.py` |

### Fiabilité des réponses

- **Confiance** : sous chaque réponse, un badge (vert, orange, rouge) donne la part de la question couverte par les documents trouvés (mots pondérés par leur rareté). Sous **35 %** (`AIPM_SEUIL_CONFIANCE` dans `.env`), Marcus ne fait pas appel au modèle : il dit qu'il n'a pas de réponse fiable et renvoie vers le tuteur. Les missions du bureau ne sont pas concernées.
- **Glossaire ECE** : « c'est quoi un RACI ? » est reconnu, même sans autre mot-clé ; la définition et le modèle de l'école à utiliser (ex. `RAM_Template`) sont donnés au modèle et affichés dans « Glossaire ECE ». Pour ajouter un terme : une ligne dans `data/glossaire_ece.csv`.
- **Documents du projet** (page *Démarrer un projet*, rubrique Documents) : déposer un cahier des charges, un compte rendu ou une présentation (8 documents, 10 Mo chacun). Les agents les lisent en premier et les citent « importé par ton équipe ». Tout reste sur le PC.

Lancer les tests : `.venv\Scripts\python -m pytest -q tests`

## Les projets d'origine

| Dépôt | Ce qu'il apporte | Technologies |
|---|---|---|
| Marcus (Nourkarim69/aipm, groupe G2.5) | La base : agents, bureau, plan, questions, comptes, thèmes | Python, Streamlit, Ollama (Hermes 3), BM25 |
| [ayoubbelmaati/PMA_Project](https://github.com/ayoubbelmaati/PMA_Project) | Gantt, registre des risques, graphiques, export Word (python-docx) | Streamlit, ChromaDB, Gemini, Supabase |
| [eniolaomotee/aipm-rag](https://github.com/eniolaomotee/aipm-rag) | Connecteur Jira (httpx) | FastAPI, React, PostgreSQL + pgvector |
| [AIPM-ECE/AIPM](https://github.com/AIPM-ECE/AIPM) | Tableau de bord ; pistes pour la suite : seuil de confiance, glossaire ECE, rôle tuteur, 60 questions de test | Next.js, FastAPI, PostgreSQL + pgvector |

Pour rester gratuit et hors ligne, la fusion garde un seul modèle (Hermes 3 en local) et une seule interface (Streamlit) : Gemini, Supabase, DeepSeek et les bases PostgreSQL des autres projets ne sont pas nécessaires.

### Jira (facultatif)

Sans réglage, le bouton « Fichier CSV pour Jira » suffit : dans Jira, *Paramètres système > Importation externe > CSV*. Pour relier directement le Gantt à Jira Cloud, ajouter dans `.env` puis relancer l'appli :

```
AIPM_JIRA_URL=https://ton-equipe.atlassian.net
AIPM_JIRA_EMAIL=ton.adresse@ece.fr
AIPM_JIRA_TOKEN=jeton-api-atlassian
AIPM_JIRA_PROJET=CLE
```

Le jeton se crée sur id.atlassian.com (Sécurité > Jetons d'API). Ne jamais le commiter. L'onglet Gantt affiche alors le compte connecté et la liste des projets Jira :
- **Créer les tickets** : un ticket par tâche (titre, échéance, description) ; la clé du ticket s'affiche dans le Gantt ;
- **Synchroniser** : les statuts et responsables des tickets reviennent dans le Gantt ;
- changer un statut dans le Gantt puis **Enregistrer** déplace aussi le ticket dans Jira.

---

## Ouvrir Marcus sur son PC (pour l'équipe)

Marcus tourne en local : chacun l'installe sur son propre PC (Windows). Compter 15 minutes la première fois.

> Le dépôt est privé : il faut avoir accepté l'invitation de collaborateur reçue par e-mail.

### 1. Première installation

1. Installer **Python 3.11 ou plus récent** ([python.org](https://www.python.org), cocher « Add Python to PATH »), **[Git](https://git-scm.com)** et **[Ollama](https://ollama.com)**.
2. Télécharger le modèle (environ 2 Go) :

```powershell
ollama pull hermes3:3b
```

3. Récupérer le projet :

```powershell
git clone https://github.com/Nourkarim69/fusion-aipm.git
cd fusion-aipm
```

4. Installer les dépendances :

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

5. **Double-cliquer sur `lancer_agents.bat`**. Il démarre Ollama, construit l'index des fiches la première fois, puis ouvre l'appli sur http://localhost:8501. Fermer sa fenêtre noire arrête l'appli.

Les fois suivantes, le double-clic sur `lancer_agents.bat` suffit.

### 2. Passer à la dernière version (projet déjà installé)

Dans PowerShell, dans le dossier `fusion-aipm` :

```powershell
git pull
.venv\Scripts\pip install -r requirements.txt
```

Puis double-cliquer sur `lancer_agents.bat`.

### 3. Premier lancement

- Aucun compte n'existe encore sur un nouveau PC : le premier compte créé dans l'onglet **Admin** devient administrateur. Les autres créent leur compte dans l'onglet **Utilisateur**.
- Les comptes et les projets restent sur le PC de chacun : ils ne sont ni partagés ni envoyés sur GitHub.
- Une **visite guidée** s'ouvre à la première connexion : une bulle explique chaque rubrique de l'écran (Suivant, Précédent, Passer). On la relance avec le bouton **Voir le tuto** de l'accueil.

### 4. Tuto : prendre Marcus en main

Le menu de gauche suit le projet étape par étape : une étape s'ouvre quand la précédente est faite (🔒 sinon).

1. **Démarrer un projet** : raconter son idée dans le chat (« une appli pour… avec 4 amis, sur 3 mois, 500 € »). Marcus remplit la fiche et demande ce qui manque. Vérifier, puis **Enregistrer et passer à l'étude**. Les rubriques **Documents** et **Risques** complètent la fiche.
2. **Étude de faisabilité** : **Lancer l'étude**. Le Chef de projet confie le travail à 4 sous-chefs et 16 sous-tâches (environ 3 minutes), puis rend un verdict. *Non faisable* : **Réinitialiser** efface l'étude et renvoie à la fiche projet. *Faisable* : Marcus prépare le Gantt et les risques de départ et ouvre l'étape 3.
3. **Gestion de projet** : rubriques **Plan** (synthèse, 5 actions, un onglet par service, **Refaire**, **Plan en PDF**), **Charte**, **Gantt** (modifier dates, responsables, statuts), **WBS** et **Outils** (Jira, Slack, Google Agenda).
4. **Une question ?** (en bas à droite) : l'assistant s'ouvre sur toutes les pages ; le bon agent répond pour ce projet, avec ses sources. Les décisions dites (« on a choisi la SASU ») sont retenues.
5. **Tableau de bord** (admins) : matrice des risques, risques par catégorie, avancement de l'équipe et du Gantt.

Astuces :
- **Marcus le panda** : la mascotte (logo, pied de page) ; les agents sont de petits pandas à leur couleur.
- **Mode clair / sombre** : le bouton soleil / lune, en haut à droite ; le choix est gardé. Couleurs et polices : charte « Lumière » du frontend AIPM-ECE.
- **Barre de gauche** : compte (mot de passe, déconnexion), projets, équipe. Un clic sur un agent permet de couper une sous-tâche ou tout l'agent ; les petits pandas en couleur sont les sous-tâches faites.
- **Mode démo (jury)**, à l'accueil : charge le projet exemple GreenBox, plan déjà rempli.
- **Admin** : page Administration (comptes, rôles, ordre de l'interface par glisser-déposer).

Le détail de chaque page est dans le [guide utilisateur](docs/guide_utilisateur.md).

### Si ça ne marche pas

| Problème | Solution |
|---|---|
| `python` ou `git` introuvable | Réinstaller en cochant « Add to PATH », puis rouvrir PowerShell |
| « Installation manquante » au double-clic | Refaire l'étape 4 dans le dossier `fusion-aipm` |
| « Ollama ne répond pas » | Lancer l'application Ollama, puis cliquer sur Réessayer |
| Le modèle manque | `ollama pull hermes3:3b` |
| Réponses lentes | Fermer les autres applications ; `ollama ps` doit afficher 100% GPU |

---

## Version agents (hackathon du 18 décembre)

Marcus devient une **équipe de 5 agents** pour aider un jeune ingénieur à créer son projet. Le modèle **Hermes 3 (3B)** tourne en local avec **Ollama** : c'est gratuit, sans clé API.

| Agent | Fichier | Dossier de documents | Responsable |
|---|---|---|---|
| Chef de projet (+ orchestrateur) | `aipm/agents/chef_projet.py` | `data/raw/chef_projet/` | Membre 1 |
| Ingénieur technique | `aipm/agents/technique.py` | `data/raw/technique/` | Membre 2 |
| Juriste | `aipm/agents/juriste.py` | `data/raw/juriste/` | Membre 2 |
| Marketing | `aipm/agents/marketing.py` | `data/raw/marketing/` | Membre 3 |
| Comptable | `aipm/agents/finance.py` | `data/raw/finance/` | Membre 3 |

**Démarrer en 5 commandes** (Windows, PowerShell, Ollama installé) :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m aipm.ingest
streamlit run app_agents.py
```

**Ensuite, à chaque fois : double-cliquer sur `lancer_agents.bat`.** Il démarre Ollama s'il ne tourne pas, construit l'index la première fois, puis ouvre l'appli dans le navigateur (http://localhost:8501). Fermer sa fenêtre arrête l'appli.

**Comme un vrai agent (inspiré de Hermes Agent) :**
- 🧠 **Mémoire** : l'étudiant décrit son projet une fois (page « Mon projet ») ; Marcus s'en souvient même après fermeture (`data/projets/<projet>.json`, `aipm/memoire.py`) et chaque agent adapte sa réponse à ce projet. Les questions de suivi (« et pour le budget ? ») tiennent compte de la question précédente.
- 🗂️ **Mes projets** : plusieurs projets en mémoire, chacun avec son plan et son journal ; on passe de l'un à l'autre avec la liste en haut à droite (`lister`, `ouvrir`, `nouveau` dans `memoire.py`).
- 🏢 **Le bureau (délégation en 3 niveaux)** : le Chef de projet (direction) confie chaque service à un sous-chef (Ingénieur technique, Marketing, Comptable, Juriste) ; chaque sous-chef répartit les sous-tâches entre ses 3 sous-agents, puis remet au Chef un bilan de son service (Décision / D'abord / Attention) ; le Chef écrit le verdict et les 5 prochaines actions à partir de ces bilans. 16 sous-tâches, une par sous-agent, environ 3 minutes ; le bureau qui travaille clignote en direct (`SERVICES`, `CASES` dans `aipm/tableau.py`, `bilan_service()` et `synthese()` dans `chef_projet.py`, page « Le bureau »).
- 🎚️ **Agents actifs** : dans « Le bureau », un interrupteur par spécialiste (Ingénieur, Marketing, Comptable, Juriste) ; un agent désactivé ne travaille plus et ne répond plus pour ce projet (le Chef de projet répond à sa place), et son service disparaît du plan, de la synthèse et de l'export. Le Chef de projet reste toujours actif (`inactifs`, `activer` dans `memoire.py`).
- 📋 **Plan du projet** : les sous-tâches et le bilan de chaque sous-chef, rangés en 5 onglets (Organisation, Technique, Marché, Finances, Juridique), remplies aussi par la page Questions, avec journal d'activité et export à imprimer en PDF (`aipm/tableau.py`).
- 🤝 **Collaboration** : un agent lit le travail de ses collègues avant le sien (le Comptable lit les technologies et le prototype avant le budget, le Juriste lit le budget avant le statut…) ; c'est affiché pendant le travail et sur chaque carte (« S'appuie sur »). Les dépendances sont dans `CASES` (`lit`) et l'ordre dans `ORDRE` (`aipm/tableau.py`).
- ✅ **Contrôle du planning** : le code refait l'addition des durées et prévient si elle ne correspond pas à la durée du projet (`controle_planning` dans `chef_projet.py`).
- 🛟 **Démo sans risque** : bouton « Charger le projet exemple » (GreenBox, tableau déjà rempli : `data/exemples/greenbox.json`) ; si Ollama plante, l'agent redonne la dernière réponse obtenue pour la même question (`aipm/cache.py`).
- 👥 **Accueil** : le parcours en 3 étapes et les 5 agents, leurs sous-agents et leur travail sur le projet. Thème sombre (`.streamlit/config.toml`).
- 🛎️ **Agent d'accueil** (`aipm/agents/accueil.py`) : il lit le message avant les spécialistes. Il déchiffre le langage SMS (« c koi », « pr », « thunes »), reconnaît les intentions courantes (« gagner de l'argent » → Comptable · Rentabilité, « se faire voler l'idée » → Juriste · Propriété intellectuelle, « la paperasse » → Statut juridique…), puis confie la question au bon agent et affiche « Compris : … ». Écrit en code et non confié à Hermes 3B : testé le 14/12, le modèle choisissait mal parmi 16 sujets et réécrivait mal les questions. Pour l'enrichir, on ajoute une ligne dans `SMS` ou `INTENTIONS`.
- 🧠 **Mémoire de l'utilisateur** (comme Hermes Agent) : les décisions dites dans une question (« on a choisi la SASU », « notre budget est de 500 € ») sont repérées par le code (`extraire_faits` dans `memoire.py`), retenues pour le projet et relues par tous les agents avant chaque réponse. On les voit, on les ajoute et on les efface dans la barre latérale (« Ce que Marcus retient »).
- 🧮 **Outils de calcul exacts** (`aipm/outils.py`) : seuil de rentabilité (formule Bpifrance Création), cotisations micro-entrepreneur (taux 2026 de service-public) et rétroplanning daté (étapes de la fiche planning). Quand la question donne ses chiffres, c'est le code qui répond, pas le modèle : Hermes 3B se trompe dans les calculs et contredit même un résultat exact qu'on lui donne (testé le 14/12). Réponse exacte, avec la prochaine étape et le lien officiel, en 0 s.
- 🔁 **Modèle au choix** : un autre modèle Ollama (`AIPM_HERMES_MODEL`, ou la liste « Modèle » de la barre latérale si plusieurs sont installés), ou toute API compatible OpenAI (`AIPM_LLM_API=openai`, `AIPM_LLM_URL`, `AIPM_LLM_KEY` : LM Studio, OpenRouter…). Voir `.env.example`. Par défaut : Hermes 3 3B en local, gratuit.
- 💬 **Bot Telegram** (`python -m aipm.telegram_bot`) : les mêmes agents et la même mémoire depuis son téléphone (le bot tourne sur le PC). Créer le bot avec @BotFather, mettre `AIPM_TELEGRAM_TOKEN` dans `.env`, lancer, écrire `/start` au bot, puis mettre l'identifiant qu'il donne dans `AIPM_TELEGRAM_AUTORISES` : seules ces personnes peuvent l'utiliser. Commandes : `/projet`, `/agents`, `/memoire`, `/plan`, `/lancer` (toute l'équipe prépare le plan depuis le téléphone).
- 💬 **Raconter son projet** (`aipm/description.py`) : sur « Mon projet », l'étudiant décrit son projet avec ses mots ; le code remplit le formulaire (idée, type, cible, équipe, compétences, durée, budget, étape) et demande ce qui manque.
- 🧮 **Six outils de calcul** (`aipm/outils.py`) : seuil de rentabilité, cotisations micro-entrepreneur, rétroplanning, total d'un budget (+10 % d'imprévus), prix de vente (marge sur le coût et sur le prix), franchise de TVA (seuils 2026 de service-public). Le code calcule et rédige la réponse, avec le lien officiel : Hermes 3B n'y touche pas.
- ✅ **Réponses validées** (`aipm/skills.py`, comme les skills de Hermes Agent) : une réponse notée 👍 est gardée pour le projet et redonnée pour une question presque identique (60 % de mots importants en commun) ; 👎 la retire.
- 📄 **Plan en PDF** (`export_pdf` dans `tableau.py`, via Microsoft Edge sans fenêtre) et **mode démo** pour le jury (accueil : 7 questions qui montrent chacune une capacité).
- 🔎 **Veille des sources** (`python -m aipm.veille`) : relit les 48 pages officielles citées et signale celles qui ont changé depuis la dernière lecture (fiche à relire). `--rapide` : seulement les pages dont un calcul recopie des chiffres.
- 📝 **Notes humaines et tests utilisateurs** : `python -m eval.notes preparer|bilan|retours`, `docs/grille_notation.md`, `docs/protocole_test_utilisateurs.md`.
- 🔗 **Sources officielles citées** : les fiches des agents sont rédigées à partir de pages officielles lues le 13/12/2026 (entreprendre.service-public.gouv.fr, service-public.gouv.fr, INPI, CNIL, Bpifrance Création, INSEE, Initiative France, Réseau Entreprendre, Pépite France, Scrum Guide, Kanban Guide, Manifeste agile, Arduino, Espressif, Raspberry Pi, MQTT, Flutter, React Native, Firebase, Streamlit, ANSSI ; Wikipédia pour les notions générales de gestion de projet, signalé comme à recouper), avec le lien exact dans chaque partie. À l'indexation, le lien est gardé à part (`liens` de chaque extrait, `extraire_liens` dans `ingest.py`) ; à la fin de chaque réponse, le code ajoute « Sources : » avec le vrai lien des sources citées [S1]… (`ligne_sources` dans `base.py`) : le modèle ne recopie jamais une adresse, elle est donc toujours exacte. Les fiches encore sans page officielle sont marquées « fiche Marcus ».
- 🛡️ **Garde-fous** : tout montant (€, %) qui ne figure pas avec la même unité dans les sources est remplacé par « à estimer (devis) », et tout lien internet absent des sources est retiré.
- ⚡ **Rapide** : réponse affichée au fil de l'écriture ; environ 8 s par mission, 1 min 45 pour les 10 missions et la synthèse (RTX 2050).

Résultats des tests : voir `docs/tests.md`. Chaque agent a des fiches en français tirées de sources officielles (service-public, INPI, CNIL, Bpifrance) ou de bonnes pratiques ; détail dans `docs/agents.md`.

**Installer Hermes** (une fois) : installer Ollama depuis ollama.com, puis `ollama pull hermes3:3b`.

**Tester un agent sans l'interface :**

```powershell
python -m aipm.essai chef_projet "Quels risques peuvent faire échouer mon projet ?"
python -m aipm.essai equipe "Quel statut juridique choisir ?"   # passe par l'orchestrateur
```

Si Ollama n'est pas lancé, l'agent affiche les extraits trouvés au lieu d'une réponse rédigée (mode hors ligne).

**Ajouter un agent :** créer `aipm/agents/<nom>.py` qui définit une variable `<nom> = Agent(...)` (même nom que le fichier), sur le modèle de `chef_projet.py`. L'orchestrateur le charge automatiquement s'il s'appelle `technique`, `marketing`, `finance` ou `juriste`. Les documents d'un agent vont dans `data/raw/<dossier>/` (dans une fiche, écrire la source de chaque partie sous la forme `Source : [Titre de la page](https://…)` pour qu'elle soit citée avec son lien), puis : `python -m aipm.ingest --scan`, passer ses lignes à `approuve=oui` dans `data/registre_sources.csv`, et `python -m aipm.ingest`.

Questions de test de la version agents : `eval/questions_agents.json` (les noms d'agents doivent être exactement ceux du tableau).

---

## Installation détaillée (Windows, PowerShell)

Version courte pour l'équipe : voir [Ouvrir Marcus sur son PC](#ouvrir-mêtis-sur-son-pc-pour-léquipe). Prérequis : Python 3.11 ou plus récent, et [Ollama](https://ollama.com) avec le modèle Hermes 3 (`ollama pull hermes3:3b`).

```powershell
cd aipm-prototype
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # facultatif : autre modèle, bot Telegram
python -m aipm.ingest       # construit l'index des documents
```

Puis double-cliquer sur **`lancer_agents.bat`** (ou `streamlit run app_agents.py`, avec Ollama lancé) : l'appli s'ouvre sur http://localhost:8501. Le bot Telegram se lance à part : `python -m aipm.telegram_bot`.

`streamlit run app.py` lance l'ancienne version (assistant à un seul agent, avec clé API ou en mode hors ligne).

## Architecture

```
Étudiant ─► Interface Streamlit (app.py)
              │  question + rôle + tâche
              ▼
         Orchestration (aipm/assistant.py)
              │
              ├─► Recherche BM25 (aipm/retriever.py)
              │      └─ index des extraits (data/index/chunks.json)
              │            ▲
              │      Ingestion (aipm/ingest.py) ◄─ registre des sources approuvées
              │                                       (data/registre_sources.csv)
              ├─► Consignes : règles + rôle + tâche (aipm/prompts.py)
              │
              └─► LLM Claude (API Anthropic) ──► réponse sourcée + alerte si besoin
                                                    │
                                     Avis 👍/👎 (aipm/feedback.py → data/feedback/)
```

| Composant | Choix | Pourquoi | Alternative écartée |
|---|---|---|---|
| Interface | Streamlit | Interface web en quelques lignes de Python | React : trop long pour le délai |
| Recherche | BM25 + glossaire FR→EN | Gratuit, instantané, sans carte graphique, explicable | Embeddings + FAISS : prévu en v0.2 |
| Génération | Claude (`claude-opus-5-5`) | Respecte bien les consignes de citation et de prudence | Fine-tuning : cher et à refaire à chaque document |
| Données | Registre CSV des sources | Seules les sources approuvées sont indexées (traçabilité) | Indexer tout le dossier : risque de documents non autorisés |
| Avis | Fichier JSONL | Simple à analyser, aucune base de données à installer | Base SQL : inutile pour un prototype |

L'orchestration se fait directement en Python dans Streamlit. Une API FastAPI séparée, prévue dans le Technical Outline, pourra être ajoutée après le hackathon si plusieurs interfaces doivent utiliser Marcus.

## Ajouter un document

1. Copier le fichier dans `data/raw/ecole/` (document de l'école) ou `data/raw/general/` (bonne pratique générale). Formats acceptés : `.pdf`, `.docx`, `.xls`, `.md`, `.txt`, `.htm`. Les anciens `.doc` se convertissent avec `scripts/convert_doc.ps1` (Word doit être installé).
2. Lancer `python -m aipm.ingest --scan` : le fichier apparaît dans `data/registre_sources.csv` avec `approuve=a_verifier`.
3. Après validation, passer la colonne à `oui`, puis relancer `python -m aipm.ingest`.

Pour améliorer la recherche sur les questions en français, ajouter des termes dans `data/glossaire.csv` (terme français → termes anglais des modèles).

## Évaluation

```powershell
python -m eval.run_eval          # teste la recherche (gratuit)
python -m eval.run_eval --llm    # teste aussi les réponses de l'IA (consomme des crédits API)
```

Le jeu de test est dans `eval/questions.json`. Il contient 24 questions : 14 sur l'école, 6 générales et 4 qui doivent déclencher l'alerte. Les résultats sont enregistrés dans `eval/results/` (CSV). La justesse des réponses se note à la main dans la colonne `note_humaine`.

Résultats de la recherche (v0.1, 08/12/2026) : bonne source trouvée pour 20 questions sur 20, alerte déclenchée pour 4 questions sur 4, aucune fausse alerte. **Attention** : ces questions ont été écrites par l'équipe qui connaît les documents. Il faut les compléter jusqu'à 40, avec des questions posées par de vrais étudiants.

## Structure

```
aipm-prototype/
├── app.py                  interface Streamlit
├── aipm/
│   ├── config.py           paramètres (modèle, effort, nombre d'extraits…)
│   ├── ingest.py           registre, lecture des fichiers, découpage
│   ├── retriever.py        recherche BM25 + glossaire
│   ├── prompts.py          consignes : règles, rôles, tâches
│   ├── assistant.py        orchestration RAG, mode hors ligne, alertes
│   └── feedback.py         enregistrement des avis
├── data/
│   ├── raw/ecole/          modèles et sujets de l'école
│   ├── raw/general/        bonnes pratiques générales
│   ├── registre_sources.csv
│   └── glossaire.csv
├── eval/                   questions de test et script d'évaluation
└── scripts/convert_doc.ps1 conversion .doc → .docx
```

## Limites connues (v0.1)

- La recherche par mots-clés rate parfois des reformulations ; c'est pourquoi les embeddings multilingues sont prévus en v0.2.
- La justesse des réponses générées n'a pas encore été mesurée avec l'IA (il faut une clé API).
- Les documents de l'école sont surtout des modèles en anglais ; il manque les supports de cours et le règlement PBP.
- Pas d'authentification : l'application est prévue pour un usage local.

## Pistes pour la suite (hackathon et v0.2)

- Embeddings multilingues + index vectoriel (Chroma/FAISS), combinés avec BM25.
- Réponses affichées au fil de l'eau (streaming) pour réduire l'attente.
- Tableau de bord des avis utilisateurs.
- Ajout des supports de cours PBP après accord.
