"""Agent d'accueil : il lit le message, le déchiffre, comprend ce que la personne veut,
puis le confie au bon spécialiste. Tout est fait par le code : instantané et prévisible.

Pourquoi pas Hermes ? Testé le 14/12 avec Hermes 3B sur des questions floues : il ne respecte
pas un format de réponse, réécrit mal (« We ne devons pas coder… ») et, invité à choisir un
sujet parmi 16, envoie « je faire de l'argent » vers « Méthode de travail ». Les mots-clés,
eux, envoyaient « argent » vers le Budget alors que la personne veut GAGNER de l'argent.

Trois étapes :
1. déchiffrer : le langage SMS et les fautes courantes (« c koi » -> « c'est quoi ») ;
2. reconnaître une intention courante (« gagner de l'argent » -> Rentabilité, « se faire voler
   l'idée » -> Propriété intellectuelle…) : la liste INTENTIONS, facile à compléter ;
3. sinon, le choix habituel par mots-clés, sur la question déchiffrée.
Ce qui a été compris est affiché à l'utilisateur (« Compris : … »).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .base import Agent, sans_accents

# Langage SMS et fautes courantes -> français
SMS = {
    "c": "c'est",
    "cé": "c'est",
    "koi": "quoi",
    "kwa": "quoi",
    "pk": "pourquoi",
    "pq": "pourquoi",
    "pr": "pour",
    "pa": "pas",
    "bcp": "beaucoup",
    "tt": "tout",
    "tjr": "toujours",
    "jsp": "je ne sais pas",
    "chai pas": "je ne sais pas",
    "jsuis": "je suis",
    "chui": "je suis",
    "jveux": "je veux",
    "jveu": "je veux",
    "jfais": "je fais",
    "jpeux": "je peux",
    "jcrois": "je crois",
    "ya": "il y a",
    "y'a": "il y a",
    "commen": "comment",
    "cmt": "comment",
    "cb": "combien",
    "thunes": "argent",
    "thune": "argent",
    "tunes": "argent",
    "fric": "argent",
    "lappli": "l'appli",
    "lapp": "l'appli",
    "lidée": "l'idée",
    "lidee": "l'idée",
    "mn": "mon",
    "ns": "nous",
    "qd": "quand",
    "dc": "donc",
    "stp": "s'il te plaît",
    "boite": "entreprise",
    "boîte": "entreprise",
    "taf": "travail",
    "truc": "projet",
}

# Intentions courantes : (motif sur la question déchiffrée, sans accents) -> agent, sous-agent, compris
INTENTIONS = [
    (
        r"(?:gagner|gagne|faire|rapporter|generer)\s+(?:de\s+l'|des?\s+)?(?:argent|revenus?|benefices?|sous)\b"
        r"|combien (?:on|je|nous) (?:peut|peux|pouvons|va|vais) gagne|monetis|modele economique|business model"
        r"|vivre de (?:mon|notre|ce) projet|(?:se payer|se verser) un salaire",
        "Comptable",
        "Rentabilité",
        "tu veux savoir comment ton projet peut gagner de l'argent",
    ),
    (
        r"combien (?:d'argent|de budget)|(?:combien|quel budget).{0,20}(?:pour|pr) (?:commencer|lancer|demarrer)",
        "Comptable",
        "Budget prévisionnel",
        "tu veux savoir combien d'argent il faut pour démarrer",
    ),
    (
        r"trouver de l'argent|(?:ou|comment) (?:trouver|avoir|obtenir) (?:de l')?(?:argent|financement)"
        r"|pas d'argent|sans argent",
        "Comptable",
        "Financements",
        "tu cherches de l'argent pour financer le projet",
    ),
    (
        r"vol(?:er|e) (?:l'|mon |notre )?idee|(?:copie|copier|piquer|reprendre) (?:mon |notre |l')?(?:idee|projet|appli)",
        "Juriste",
        "Propriété intellectuelle",
        "tu veux protéger ton idée, ton nom ou ton logo",
    ),
    (
        r"paperasse|demarches? (?:administratives?|pour (?:creer|lancer|monter))|declarer mon activite",
        "Juriste",
        "Statut juridique",
        "tu veux savoir comment créer ton entreprise et quel statut choisir",
    ),
    (
        r"(?:sait|sais|savons|savent|connait|connais|connaissons) (?:pas|rien|peu)\b.{0,15}(?:coder|programm|develop)"
        r"|(?:pas|peu|rien) (?:coder|programmer)|coder (?:pas|peu) beaucoup|pas coder|sans (?:savoir )?coder",
        "Ingénieur technique",
        "Faisabilité",
        "tu te demandes si l'équipe peut réaliser le projet avec ses compétences",
    ),
    (
        r"(?:ca|cela|mon projet|notre projet|l'appli|l'idee|mon idee)\s+(?:va|peut|pourrait)\s+(?:marcher|fonctionner|plaire)"
        r"|(?:marcher|plaire) ou pas|interess(?:e|er) des (?:gens|clients)",
        "Marketing",
        "Étude de marché",
        "tu veux savoir si ton projet intéressera des clients",
    ),
    (
        r"(?:trouver|avoir|attirer) (?:des |mes |nos |les |de )?(?:premiers )?(?:clients|utilisateurs)",
        "Marketing",
        "Étude de marché",
        "tu veux trouver tes premiers clients",
    ),
    (
        r"(?:par ou|comment) (?:commencer|demarrer|debuter)|je ne sais pas (?:quoi faire|par ou)"
        r"|\b(?:je suis|on est|nous sommes|suis|je me sens) (?:un peu |trop |completement |totalement )?perdus?\b"
        r"|\bperdus?\b.{0,25}\bprojet|je (?:debute|commence) (?:tout juste|a peine|de zero)|aide[- ]moi a (?:demarrer|commencer)",
        "Chef de projet",
        "Cadrage",
        "tu veux savoir par où commencer ton projet",
    ),
]

# Messages sans question de projet : salutations, remerciements, demande d'aide générale,
# « qui es-tu ? ». Le message ENTIER doit être de ce type : « bonjour, quel statut choisir ? »
# va au Juriste comme d'habitude. Sans cette règle, « tu peux m'aider ? » partait au Comptable
# (mot-clé « aide » des aides financières) et « bonjour » recevait la réponse « hors sujet ».
_POLITESSE = (
    r"bonjour|bonsoir|salut|coucou|hello|hey|yo|hi|wesh|slt|bjr|cc|re"
    r"|merci(?: beaucoup| bien)?|ok|d'accord|super|top|cool|genial"
    r"|(?:comment )?(?:ca|tu) vas?|ca va|la forme|s'il te plait|s'il vous plait|svp"
)
_AIDE = (
    r"(?:est-ce que |est ce que )?(?:tu |vous )?(?:peux|pourrais|pouvez|pourriez|peut) (?:m'|nous |me )?aider"
    r"|aide[- ](?:moi|nous)|(?:j'ai|on a|nous avons) besoin d'(?:aide|un coup de main)|help|a l'aide"
    r"|qui es[- ]tu|qui etes[- ]vous|t'es qui|tu es qui|tu sers a quoi|a quoi tu sers|tu fais quoi"
    r"|(?:qu'est-ce que|que) (?:tu )?(?:sais|peux|sait) faire|c'est quoi (?:aipm|ce site|cette appli|l'appli)"
    r"|comment (?:ca|tu) (?:marche|fonctionne)s?|(?:je ne sais pas|j'ai) (?:quoi )?(?:demander|une question)"
)
SALUTATION = re.compile(rf"^(?:(?:{_POLITESSE}|{_AIDE}|aipm)[\s,;:.!?-]*)+$")

ACCUEIL = (
    "Salut ! Je suis l'agent d'accueil de Marcus. Notre équipe t'aide à lancer ton projet :\n\n"
    "- **Chef de projet** : par où commencer, planning, risques ;\n"
    "- **Ingénieur technique** : est-ce faisable, quelles technologies, le prototype ;\n"
    "- **Marketing** : trouver tes clients, les concurrents, ton pitch ;\n"
    "- **Comptable** : budget, aides pour financer, prix de vente, rentabilité ;\n"
    "- **Juriste** : statut juridique, protéger ton idée, RGPD.\n\n"
    "Écris ta question avec tes mots, par exemple : « Par où je commence ? », "
    "« Quel statut choisir si je suis seul ? » ou « Comment trouver mes premiers clients ? ». "
    "Tu peux aussi raconter ton projet dans « Mon projet » : chaque réponse sera adaptée."
)


def est_salutation(question: str) -> bool:
    """Vrai pour « bonjour », « merci ! », « tu peux m'aider ? », « qui es-tu »…"""
    q = sans_accents(dechiffrer(question)).lower().replace("’", "'").strip()
    return bool(q) and bool(SALUTATION.match(q))


@dataclass
class Aiguillage:
    agents: list[Agent]  # agents qui répondent (vide : hors sujet)
    sous_agent: str | None = None  # imposé par l'accueil (sinon choisi par mots-clés)
    compris: str | None = None  # ce que l'accueil a compris, affiché (« Compris : … »)
    question: str | None = None  # question déchiffrée, si elle diffère du message


def dechiffrer(question: str) -> str:
    """« jveu lancer mon truc c koi la paperasse » -> « je veux lancer mon projet c'est quoi la paperasse »."""
    texte = question.replace("’", "'")
    for abrege in sorted(SMS, key=len, reverse=True):
        texte = re.sub(
            rf"(?<![\w']){re.escape(abrege)}(?![\w'])", SMS[abrege], texte, flags=re.IGNORECASE
        )
    texte = re.sub(
        r"\b(de|que|le) (argent|appli|idée|entreprise)\b",
        lambda m: {"de": "d'", "que": "qu'", "le": "l'"}[m.group(1).lower()] + m.group(2),
        texte,
    )
    return re.sub(r"\s+", " ", texte).strip()


def intention(question: str) -> tuple[str, str, str] | None:
    q = sans_accents(question).replace("’", "'")
    for motif, agent, sous_agent, compris in INTENTIONS:
        if re.search(motif, q):
            return agent, sous_agent, compris
    return None
