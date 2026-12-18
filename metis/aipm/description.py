"""Raconter son projet avec ses mots : Marcus remplit le formulaire « Mon projet ».

« On est 3 étudiants, on veut faire une appli pour aider les étudiants à trouver une coloc,
on a 3 mois et pas de budget, on sait faire du Python » ->
taille 3 personnes, type Application mobile, cible Étudiants, durée 3 mois, budget Aucun, compétences
Python / data, idée « une appli pour aider les étudiants à trouver une coloc ».

Écrit en code, comme l'agent d'accueil : Hermes 3B remplit mal un formulaire de 10 champs (il invente
les champs manquants). Ici, un champ que le texte ne dit pas reste vide, et Marcus le demande.
"""

from __future__ import annotations

import re
import unicodedata

from .memoire import CHAMPS, CHOIX

NOMBRES = {
    "un": 1,
    "une": 1,
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "dix": 10,
    "douze": 12,
}
NB = r"(\d+|un|une|deux|trois|quatre|cinq|six|sept|huit|dix|douze)"


def _simple(texte: str) -> str:
    t = unicodedata.normalize("NFKD", texte.lower().replace("’", "'"))
    return "".join(c for c in t if not unicodedata.combining(c))


def _n(mot: str) -> int:
    return int(mot) if mot.isdigit() else NOMBRES[mot]


# Mots qui désignent chaque choix des listes (texte sans accents)
MOTS = {
    "type": {
        "Application mobile": r"\bappli|application mobile|app mobile|\bapp\b|smartphone|android|ios\b",
        "Site web ou plateforme": r"site( web| internet)?\b|plateforme|marketplace|place de marche",
        "Logiciel / SaaS": r"logiciel|saas|outil en ligne|extension",
        "Objet connecte (IoT)": r"objet connecte|\biot\b|capteur|boitier|arduino|esp32|raspberry",
        "Intelligence artificielle": r"\bia\b|intelligence artificielle|machine learning|chatbot|\bllm\b",
        "Robotique / materiel": r"robot|drone|imprim\w* 3d|materiel",
        "Energie / environnement": r"energie|solaire|ecolo|environnement|recycl|dechet|climat|carbone",
        "Sante": r"sante|medic|patient|hopital|bien-etre",
        "Mobilite / transport": r"mobilite|transport|velo|trottinette|covoiturage|voiture",
        "Education": r"education|apprendre|cours|soutien scolaire|reviser|eleves",
        "Service (sans produit technique)": r"service a la personne|conseil|evenementiel|association",
    },
    "cible": {
        "Etudiants": r"etudiant|eleves? ingenieur|campus|colocataires?|coloc",
        "Jeunes actifs": r"jeunes? actifs?|jeunes? diplomes?|jeunes pros",
        "Grand public": r"grand public|tout le monde|particuliers",
        "Familles": r"famille|parents",
        "Personnes agees": r"personnes? agees?|seniors?|retraites?",
        "Entreprises (B2B)": r"entreprises|\bb2b\b|startups?|grands comptes",
        "PME / artisans": r"\bpme\b|artisans?|commercants?|restaurants?|boulanger",
        "Associations": r"associations?",
        "Collectivites": r"collectivites?|mairies?|communes?|villes?\b",
        "Ecoles / universites": r"ecoles|universites|lycees|colleges",
        "Professionnels de sante": r"medecins?|infirmi|kine|pharmacie|professionnels? de sante",
    },
    "competences": {
        "Developpement web": r"\bweb\b|html|css|javascript|\bjs\b|react\b|vue\b|node|php|django|flask",
        "Developpement mobile": r"flutter|react native|kotlin|swift|dev(eloppement)? mobile",
        "Python / data": r"python|data|donnees|sql|pandas",
        "IA / machine learning": r"machine learning|\bml\b|deep learning|\bia\b|intelligence artificielle",
        "Electronique / Arduino": r"electronique|arduino|esp32|raspberry|soudure|\bc\+\+",
        "Mecanique / CAO": r"mecanique|\bcao\b|solidworks|catia|fusion 360|impression 3d",
        "Design / UX": r"design|\bux\b|\bui\b|figma|graphis",
        "Marketing / communication": r"marketing|communication|reseaux sociaux|community",
        "Gestion / finance": r"gestion|finance|compta|business",
        "Droit": r"\bdroit\b|juridique|juriste",
    },
    "etape": {
        "Entreprise creee": r"entreprise (est )?creee|on a cree (la|notre) (boite|entreprise|societe)|immatricul",
        "Premiers clients payants": r"premiers? clients|on vend deja|deja des ventes|clients payants",
        "Premiers utilisateurs": r"premiers? utilisateurs|beta[- ]testeurs|deja des utilisateurs",
        "Prototype termine": r"prototype (est )?(fini|termine|pret)|mvp (est )?(fini|termine|pret)",
        "Prototype (MVP) en cours": r"prototype|\bmvp\b|maquette|on code|on developpe|en cours de dev",
        "Etude de marche en cours": r"etude de marche|questionnaire|sondage|entretiens",
        "Idee seulement": r"(?:juste|que|seulement|qu'|encore qu'|toujours qu')\s*(?:l'|une )idee|on commence|on debute|rien commence|on se lance|stade de l'idee",
    },
}
# Les noms des choix ci-dessus sont sans accents : on retrouve le vrai libellé des listes
_VRAI = {cle: {_simple(v): v for v in valeurs} for cle, valeurs in CHOIX.items()}


def _choix(cle: str, t: str, plusieurs: bool = False) -> str:
    trouves = [_VRAI[cle][_simple(nom)] for nom, motif in MOTS[cle].items() if re.search(motif, t)]
    return ", ".join(dict.fromkeys(trouves)) if plusieurs else (trouves[0] if trouves else "")


def _taille(t: str) -> str:
    if re.search(
        r"\b(je suis |tout |toute )?seule?\b|en solo|je travaille seul|je me lance seul", t
    ) and not re.search(r"pas seule?\b", t):
        return "Seul(e)"
    for motif in (
        rf"\bon est {NB}\b",
        rf"\bnous sommes {NB}\b",
        rf"\b(?:equipe|groupe) de {NB}\b",
        rf"\b{NB} (?:etudiants|personnes|membres|amis|associes|eleves|ingenieurs|dans l'equipe)",
        rf"\bon (?:est|sera|travaille) a {NB}\b",
    ):
        if m := re.search(motif, t):
            n = _n(m.group(1))
            if n == 1:
                return "Seul(e)"
            if 2 <= n <= 5:
                return f"{n} personnes"
            if n >= 6:
                return "6 personnes ou plus"
    return ""


def _duree(t: str) -> str:
    if m := re.search(rf"\b{NB} (mois|semaines?|ans?|annees?)\b", t):
        n, unite = _n(m.group(1)), m.group(2)
        mois = n if unite == "mois" else n / 4.3 if unite.startswith("semaine") else n * 12
        if mois < 1:
            return "Moins d'1 mois"
        for limite, libelle in (
            (1, "1 mois"),
            (2, "2 mois"),
            (3, "3 mois"),
            (6, "6 mois"),
            (12, "1 an"),
        ):
            if mois <= limite:
                # Une durée qui ne tombe pas juste (5 mois, 10 semaines) est gardée telle quelle
                return libelle if mois == limite else f"{n} {unite}"
        return "Plus d'1 an"
    if re.search(r"\bun an\b|une annee", t):
        return "1 an"
    if re.search(r"(fin|jusqu'a la fin) (du semestre|de l'annee)|un semestre", t):
        return "6 mois"
    return ""


def _budget(t: str) -> str:
    if re.search(
        r"pas de (budget|sous|thunes|argent)|aucun budget|sans budget|budget (nul|zero|de 0)|(?<![\d  .])0 ?€",
        t,
    ):
        return "Aucun budget"
    if m := re.search(r"(\d[\d  .]*)\s*(k)?\s*(?:€|euros?)", t):
        montant = float(re.sub(r"[  .]", "", m.group(1))) * (1000 if m.group(2) else 1)
        autour = t[max(0, m.start() - 60) : m.end() + 25]
        if re.search(
            r"budget|financ|on a |nous avons|j'ai |dispose|subvention|bourse|prix|de cote", autour
        ):
            for limite, libelle in (
                (0, "Aucun budget"),
                (499, "Moins de 500 €"),
                (2000, "500 à 2 000 €"),
                (10000, "2 000 à 10 000 €"),
            ):
                if montant <= limite:
                    return libelle
            return "Plus de 10 000 €"
    return ""


def _nom(texte: str) -> str:
    if m := re.search(
        r"(?:s'appelle|s'appellera|appel[ée]e?|nomm[ée]e?|nom(?: du projet)? ?(?:est|:))\s*"
        r"[«\"“']?\s*([A-ZÀ-Ý0-9][\w\-À-ÿ]*(?: [A-ZÀ-Ý0-9][\w\-À-ÿ]*){0,2})",
        texte,
    ):
        return m.group(1).strip()
    if m := re.search(r"[«\"“]\s*([^»\"”]{2,30}?)\s*[»\"”]", texte):
        return m.group(1).strip()
    # Un mot inventé en CamelCase (GreenBox, CoLoc) est presque toujours le nom du projet
    if m := re.search(r"\b([A-Z][a-z]+[A-Z][A-Za-z]+)\b", texte):
        return m.group(1)
    return ""


DEBUT_IDEE = re.compile(
    r"(?:on veut|on voudrait|nous voulons|je veux|je voudrais|j'aimerais|on aimerait|notre projet|mon projet|"
    r"l'idee (?:c'est|est|serait|:)|le projet (?:c'est|est|serait|:))\s*(?:c'est|est|serait|:)?\s*(?:de\s+|d')?\s*((?:creer|faire|lancer|developper|"
    r"concevoir|construire|monter|fabriquer|proposer)\s+)?",
    re.IGNORECASE,
)


def _idee(texte: str) -> str:
    """La phrase qui décrit le produit : « une appli pour… », « créer un boîtier qui… »."""
    phrases = [p.strip() for p in re.split(r"(?<=[.!?\n])\s+|\s*;\s*", texte) if p.strip()]
    meilleures = [
        p for p in phrases if re.search(r"\b(un|une|des)\b .*\b(pour|qui|afin|permet)", _simple(p))
    ]
    phrase = (meilleures or [p for p in phrases if DEBUT_IDEE.search(_simple(p))] or [""])[0]
    # « Mon projet s'appelle GreenBox : un boîtier… » -> ce qui suit les deux-points
    if ":" in phrase and len(apres := phrase.rsplit(":", 1)[1].strip()) > 8:
        phrase = apres
    t = _simple(phrase)
    if (m := DEBUT_IDEE.search(t)) and m.group(0).strip():
        phrase = phrase[m.end() :] if m.start() < 25 else phrase
    # Couper ce qui concerne l'équipe ou les moyens, dit dans la même phrase
    phrase = re.split(
        r",?\s+(?:on (?:est|a|sait|dispose)|nous (?:sommes|avons)|j'ai |je suis |avec un budget|"
        r"en \d+ (?:mois|semaines)|(?:pour la |d'ici la )?fin du semestre)\b",
        phrase,
        maxsplit=1,
    )[0]
    phrase = re.sub(
        r"^(?:cr[ée]er|faire|lancer|d[ée]velopper|concevoir|construire|monter|fabriquer|proposer)\s+",
        "",
        phrase.strip(" ,.;:!-"),
        flags=re.IGNORECASE,
    )
    return (phrase[:1].upper() + phrase[1:])[:160] if len(phrase) > 8 else ""


def lire(texte: str) -> dict:
    """Champs du formulaire trouvés dans le texte libre (un champ absent n'est pas dans le résultat)."""
    t = _simple(texte)
    champs = {
        "nom": _nom(texte),
        "idee": _idee(texte),
        "type": _choix("type", t),
        "cible": _choix("cible", t, plusieurs=True),
        "taille": _taille(t),
        "competences": _choix("competences", t, plusieurs=True),
        "duree": _duree(t),
        "budget": _budget(t),
        "etape": _choix("etape", t),
    }
    return {cle: valeur for cle, valeur in champs.items() if valeur}


LIBELLES = {cle: libelle for cle, libelle, _ in CHAMPS}
QUESTIONS = {
    "idee": "Que fait ton projet, en une phrase ?",
    "type": "C'est plutôt une appli, un site, un objet connecté… ?",
    "cible": "Pour qui ? (étudiants, entreprises, familles…)",
    "taille": "Vous êtes combien dans l'équipe ?",
    "competences": "Que savez-vous faire ? (Python, électronique, design…)",
    "duree": "Combien de temps avez-vous ? (ex. 3 mois)",
    "budget": "Avez-vous un budget ? (même « aucun »)",
    "etape": "Où en êtes-vous ? (juste l'idée, un prototype…)",
}


def reponse(trouves: dict, projet: dict) -> str:
    """Ce que Marcus a compris et ce qui manque encore (au plus 2 questions, pour ne pas noyer l'étudiant)."""
    if not trouves:
        return (
            "Je n'ai rien reconnu dans ce message. Dis-moi par exemple : « On est 3, on veut faire une appli "
            "pour aider les étudiants à trouver une coloc, on a 3 mois et pas de budget »."
        )
    compris = "\n".join(f"- **{LIBELLES[c]}** : {v}" for c, v in trouves.items())
    manquent = [c for c in QUESTIONS if not projet.get(c)]
    suite = (
        ("\n\nIl me manque encore : " + " ".join(QUESTIONS[c] for c in manquent[:2]))
        if manquent
        else (
            "\n\nTout est rempli : vérifie le formulaire ci-dessous, puis « Enregistrer et préparer le plan »."
        )
    )
    return "J'ai rempli le formulaire avec :\n" + compris + suite
