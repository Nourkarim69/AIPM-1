"""Forme commune de tous les agents : un nom, un dossier de documents, des sous-agents.

Pour créer un agent, on ne touche pas à ce fichier : on crée aipm/agents/<nom>.py
et on y remplit un objet Agent (voir chef_projet.py comme exemple).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field

from .. import cache, config, documents, fiabilite, langue, memoire, skills
from ..assistant import SENSITIVE, UNCERTAIN_MARKER
from ..llm import HermesIndisponible, demander, demander_flux
from ..outils import calculer
from ..retriever import Hit, Retriever

REGLES = (
    "Tu réponds en français, en 10 lignes maximum. "
    "Tu t'appuies UNIQUEMENT sur les extraits fournis et tu cites tes sources entre crochets, par exemple [S1]. "
    "N'ajoute aucun chiffre, prix, nom d'organisme ou sigle absent des extraits. "
    "Si les extraits ne suffisent pas, dis-le clairement au lieu d'inventer. "
    "Quand un extrait donne un exemple ou un chiffre officiel utile, reprends-le en l'adaptant au projet, "
    "avec sa source [S1]. Recopie les formules, définitions, tarifs et seuils EXACTEMENT comme dans les extraits. "
    "N'écris pas de liste de sources à la fin : elle est ajoutée automatiquement. "
    "Tu conseilles, tu ne décides jamais à la place de l'utilisateur."
)
CONTEXTE = (
    " Le projet de l'utilisateur est décrit avant la question : adapte ta réponse à CE projet "
    "(son équipe, sa durée, son budget), sans inventer ce qui n'y est pas écrit."
)
FIN = " Sois bref : 10 lignes maximum. Réponds uniquement en français."
_recherche: Retriever | None = None


def recherche() -> Retriever:
    """Index chargé une seule fois, au premier besoin."""
    global _recherche
    if _recherche is None:
        _recherche = Retriever()
    return _recherche


def sans_accents(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


def score_mots_cles(question: str, mots_cles: list[str]) -> int:
    """Nombre de mots-clés présents dans la question (accents et majuscules ignorés)."""
    q = sans_accents(question)
    return sum(sans_accents(m) in q for m in mots_cles)


# Montant en euros ou pourcentage dans une réponse : « 2 000 € », « 1500 euros », « 30 % ».
MONTANT = re.compile(r"\d+(?:[ \u00a0\u202f.]\d{3})*(?:,\d+)?\s?(?:k€|€|euros?\b|%)", re.IGNORECASE)
LIEN = re.compile(r"https?://[^\s)\]|]+")
NOMBRE = re.compile(r"\d+(?:[ \u00a0\u202f.]\d{3})*(?:,\d+)?")


def _valeur(texte: str) -> str:
    """« 2 000 € » -> « 2000 » : on compare les nombres sans espaces ni unité."""
    return re.sub(r"[ \u00a0\u202f.]", "", NOMBRE.match(texte).group())


def _unite(texte: str) -> str:
    return "%" if "%" in texte else "€"


def garde_chiffres(texte: str, autorises: str) -> tuple[str, list[str]]:
    """Signale les montants (€, %) d'une réponse qui n'apparaissent ni dans les extraits ni
    dans la question. Hermes 3B en invente malgré la consigne (ex. « SNEE 2 000 € par an »).

    Les montants douteux sont remplacés par « à estimer (devis) ».
    Renvoie le texte corrigé et la liste des montants retirés.
    """
    # Un montant n'est accepté que s'il figure avec la même unité (€ ou %) dans les sources :
    # « 10 € » n'est pas justifié par « 10 à 20 étudiants ».
    connus = {(_valeur(m), _unite(m)) for m in MONTANT.findall(autorises)}
    douteux: list[str] = []

    def annoter(m: re.Match) -> str:
        if (_valeur(m.group()), _unite(m.group())) in connus:
            return m.group()
        douteux.append(m.group().strip())
        # Un prix inventé ne doit pas rester affiché : l'étudiant le recopierait dans son budget.
        return "à estimer (devis)" if "%" not in m.group() else "? %"

    texte = MONTANT.sub(annoter, texte)
    # Fourchettes « 20 à 30 € » ou « 20 € à 30 € » : une seule mention suffit.
    texte = re.sub(
        r"(?:\d+(?:[ \u00a0\u202f.,]\d+)*\s*|à estimer \(devis\)\s*)(?:à|-|–)\s*à estimer \(devis\)",
        "à estimer (devis)",
        texte,
    )
    # Liens internet : Hermes en invente (ex. « freeboard.nmj.com »). On ne garde que ceux des extraits.
    for lien in set(LIEN.findall(texte)):
        if lien.rstrip(".,;)") not in autorises:
            texte = texte.replace(f"({lien})", "").replace(lien, "")
            douteux.append(lien)
    return texte, douteux


RETIRE = re.compile(r"à estimer \(devis\)|\? %")


def sans_calculs_vides(
    texte: str, sans_montants: bool = False, autorises: str = ""
) -> tuple[str, int]:
    """Supprime les lignes devenues illisibles après garde_chiffres : celles qui contiennent
    au moins 2 montants retirés (« à estimer (devis) / 3 mois = à estimer (devis) »).
    `sans_montants` (sous-agent qui ne doit écrire aucun chiffre) : toute phrase qui contient un
    montant retiré, ou un nombre absent des sources et du projet (« vendre 700 boîtiers »), est
    supprimée. Renvoie le texte et le nombre de lignes ou phrases supprimées."""
    connus = {_valeur(n) for n in NOMBRE.findall(autorises)}

    def douteuse(phrase: str) -> bool:
        return bool(RETIRE.search(phrase)) or any(
            _valeur(n) not in connus for n in NOMBRE.findall(phrase)
        )

    gardees, retirees = [], 0
    for ligne in texte.split("\n"):
        if len(RETIRE.findall(ligne)) >= 2:
            retirees += 1
            continue
        puce = re.match(r"^\s*(?:[-*•]|\d+[.)])\s+", ligne)
        prefixe, corps = (puce.group(), ligne[puce.end() :]) if puce else ("", ligne)
        if sans_montants and douteuse(corps):
            phrases = re.split(r"(?<=[.!?])\s+", corps)
            restantes = [p for p in phrases if not douteuse(p)]
            retirees += len(phrases) - len(restantes)
            if not " ".join(restantes).strip():
                continue
            ligne = prefixe + " ".join(restantes)
        gardees.append(ligne)
    if retirees:
        # Listes numérotées trouées après suppression (« 3. » puis « 5. ») : on renumérote
        numero = 0
        for i, ligne in enumerate(gardees):
            if m := re.match(r"^(\s*)\d+([.)])\s", ligne):
                numero += 1
                gardees[i] = f"{m.group(1)}{numero}{m.group(2)} " + ligne[m.end() :]
            elif ligne.strip() and not ligne.startswith(" "):
                numero = 0
    return re.sub(r"\n{3,}", "\n\n", "\n".join(gardees)).strip(), retirees


def entete_source(hit: Hit) -> str:
    """« fiche rgpd (page officielle : Les bases légales – CNIL) » : le modèle sait d'où vient l'extrait."""
    liens = hit.chunk.get("liens") or []
    if not liens:
        return hit.chunk["titre"]
    return f"{hit.chunk['titre']} (page officielle : {'; '.join(l['titre'] for l in liens[:2])})"


def ligne_sources(texte: str, extraits: list[Hit]) -> str:
    """Ajoutée par le code à la fin de la réponse : les sources citées, avec leur vrai lien.

    Le modèle ne recopie jamais une adresse : c'est le code qui la met, donc elle est exacte.
    On garde les sources citées [S1]… ; si le modèle n'en cite aucune, on liste toutes celles utilisées.
    """
    cites = {int(n) for n in re.findall(r"\[S(\d+)\]", texte)}
    morceaux, vus = [], set()
    for i, h in enumerate(extraits, 1):
        if cites and i not in cites:
            continue
        liens = h.chunk.get("liens") or []
        cle = tuple(l["url"] for l in liens[:2]) or (h.chunk["titre"],)
        if cle in vus:
            continue
        vus.add(cle)
        if liens:
            morceaux.append(
                f"[S{i}] " + " ; ".join(f"[{l['titre']}]({l['url']})" for l in liens[:2])
            )
        else:
            origine = langue.traduire(
                "importé par ton équipe" if h.chunk.get("type") == "projet" else "fiche Marcus"
            )
            morceaux.append(f"[S{i}] {h.chunk['titre']} ({origine})")
    return f"\n\n**{langue.traduire('Sources :')}** " + " · ".join(morceaux) if morceaux else ""


@dataclass
class SousAgent:
    nom: str
    consigne: str  # 3 à 5 phrases, une seule tâche
    mots_cles: list[str]  # pour choisir ce sous-agent
    suite: str = ""  # phrase ajoutée par le code à la fin de chaque réponse (ex. proposer un outil)
    sans_montants: bool = (
        False  # ne doit écrire aucun montant : phrases avec un montant inventé supprimées
    )


@dataclass
class Agent:
    nom: str  # nom affiché, ex. "Comptable"
    dossier: str  # ex. "finance" -> documents dans data/raw/finance/
    mots_cles: list[str]  # pour que l'orchestrateur choisisse cet agent
    sous_agents: list[SousAgent] = field(default_factory=list)
    alerte: str = ""  # ex. "Faire valider par un expert-comptable."
    # Vérification faite par le code après la réponse : (texte, sous_agent, question, contexte)
    # -> (texte corrigé, remarque à ajouter à l'alerte). Ex. : somme des durées du planning.
    controle: Callable[[str, str, str, str], tuple[str, str]] | None = None
    # Outils de calcul que l'agent peut utiliser (aipm/outils.py) : "seuil", "cotisations", "retroplanning"
    outils: list[str] = field(default_factory=list)

    def choisir_sous_agent(self, question: str) -> SousAgent:
        scores = [score_mots_cles(question, sa.mots_cles) for sa in self.sous_agents]
        return self.sous_agents[scores.index(max(scores))]

    def chercher(self, question: str) -> list[Hit]:
        return recherche().search(question, k=config.AGENT_TOP_K, dossier=self.dossier)

    def repondre(
        self,
        question: str,
        au_fil: Callable[[str], None] | None = None,
        contexte: str = "",
        sous_agent: str | None = None,
        verifier: bool = True,
        originale: str | None = None,
    ) -> dict:
        """Réponse de l'agent.

        `au_fil(texte_partiel)` : appelé pendant l'écriture (affichage en direct).
        `contexte` : ce que Marcus sait déjà (projet de l'utilisateur, question précédente) ;
        l'agent adapte sa réponse à ce projet au lieu de répondre en général.
        `sous_agent` : nom du sous-agent à utiliser (mission du tableau de bord) ; sinon choisi par mots-clés.
        `verifier` : applique le seuil de confiance (pas pour les missions du bureau, toujours traitées).
        `originale` : la question telle que l'utilisateur l'a écrite (en anglais), quand `question` en est
        la version française qui sert à chercher ; le modèle reçoit l'originale.
        """
        sa = next(
            (s for s in self.sous_agents if s.nom == sous_agent), None
        ) or self.choisir_sous_agent(question)
        # Le thème du sous-agent est ajouté à la recherche : « se faire voler l'idée » trouve la fiche
        # propriété intellectuelle plutôt que celle des statuts (testé le 14/12 sur les questions floues).
        extraits = self.chercher(f"{question} {sa.nom}")
        # Documents importés par l'équipe pour CE projet (aipm/documents.py) : passés en premier
        try:
            extraits = documents.chercher(memoire.charger(), question) + extraits
        except Exception:  # fichier projet absent ou illisible : on garde les fiches de Marcus
            pass
        termes = fiabilite.termes_dans(question)
        confiance = fiabilite.confiance(question, extraits, recherche().idf, termes)
        # Alerte « À valider » : sujet officiel (notes, dates, argent de l'école…) ou sources faibles.
        # Elle est ajoutée par le code, donc elle s'affiche même si Hermes l'oublie.
        # (un passage d'un document importé par l'équipe compte comme une source solide pour CE projet)
        faible = not extraits or (
            extraits[0].chunk.get("type") != "projet"
            and extraits[0].score < config.LOW_SUPPORT_SCORE
        )
        alertes = [UNCERTAIN_MARKER] if (faible or SENSITIVE.search(question)) else []
        if self.alerte:
            alertes.append(self.alerte)
        resultat = {
            "agent": self.nom,
            "sous_agent": sa.nom,
            "sources": extraits,
            "alerte": " ".join(alertes),
            "hors_ligne": False,
            "confiance": confiance,
            "glossaire": [{k: g[k] for k in ("terme", "definition", "modele_ece")} for g in termes],
        }
        if not extraits and termes:
            # Rien dans les fiches, mais le terme est au glossaire ECE : sa définition fait foi
            resultat["texte"] = "\n\n".join(
                f"**{g['terme']}** : {g['definition']}"
                + (f" Modèle de l'école : *{g['modele_ece']}*." if g["modele_ece"] else "")
                for g in termes
            )
            resultat["texte"] += "\n\n*Source : glossaire ECE de Marcus.*"
            resultat["confiance"], resultat["alerte"] = 1.0, ""
            if au_fil:
                au_fil(resultat["texte"])
            return resultat
        if not extraits:
            resultat["texte"] = (
                "Je n'ai trouvé aucun document sur ce sujet dans ma base. "
                "Reformule ta question ou demande à ton tuteur."
            )
            return resultat
        # Outil de calcul : pour une question de calcul (avec ses chiffres), c'est le code qui
        # répond, pas Hermes 3B qui se trompe dans les calculs (voir aipm/outils.py).
        if calcul := calculer(self.outils, question, contexte):
            resultat["calcul"] = calcul.nom
            resultat["texte"] = (
                f"**{calcul.nom}** · calcul exact fait par Marcus\n\n{calcul.texte}\n\n"
                f"{calcul.conseil}\n\n*Formule : {calcul.source}.*"
                + (
                    f"\n\n**Sources :** {calcul.liens}"
                    if calcul.liens
                    else "\n\n**Sources :** fiche planning projet (fiche Marcus)"
                )
            )
            if au_fil:
                au_fil(resultat["texte"])
            return resultat
        # Réponse validée par un 👍 pour une question presque identique : on la redonne (aipm/skills.py)
        if valide := skills.retrouver(question, self.nom, sa.nom, contexte):
            resultat["texte"], resultat["valide"] = valide["texte"], valide["date"]
            if au_fil:
                au_fil(resultat["texte"])
            return resultat
        # Seuil de confiance (AIPM-ECE) : les extraits ne couvrent pas la question, on n'invente pas
        if verifier and confiance < fiabilite.SEUIL:
            resultat.update(texte=fiabilite.MESSAGE_REFUS, refus=True, alerte="")
            if au_fil:
                au_fil(resultat["texte"])
            return resultat
        sources = "\n\n".join(
            f"[S{i + 1}] {entete_source(h)} :\n{h.chunk['texte']}" for i, h in enumerate(extraits)
        )
        if definitions := fiabilite.definitions_pour_modele(termes):
            sources += "\n\n" + definitions
        consigne = REGLES + " " + sa.consigne + (CONTEXTE if contexte else "") + FIN
        message = (
            f"{contexte}\n\n" if contexte else ""
        ) + f"Question : {originale or question}\n\nExtraits :\n{sources}"
        try:
            if au_fil is None:
                texte = demander(consigne, message)
            else:
                texte = ""
                for morceau in demander_flux(consigne, message):
                    texte += morceau
                    au_fil(texte)
                texte = texte.strip()
        except HermesIndisponible as e:
            # Démo de secours 1 : la dernière réponse obtenue pour la même question.
            garde = cache.retrouver(question, self.nom, sa.nom)
            if garde:
                resultat["texte"] = garde["texte"]
                resultat["alerte"] = (
                    resultat["alerte"] + f" Hermes ne répond pas : réponse enregistrée "
                    f"le {garde['date']}."
                ).strip()
                return resultat
            # Démo de secours 2 : on montre les extraits trouvés.
            resultat["hors_ligne"] = True
            resultat["texte"] = (
                f"(Hermes indisponible : {e})\n\nExtraits trouvés :\n\n"
                + "\n\n".join(
                    f"[S{i + 1}] {h.chunk['titre']} : {h.chunk['texte'][:300]}…"
                    for i, h in enumerate(extraits)
                )
            )
            return resultat
        texte, douteux = garde_chiffres(texte, sources + " " + question + " " + contexte)
        # Sans chiffres : seuls les nombres du projet et de la question sont admis (ceux des fiches
        # sont repris hors de propos par Hermes 3B, ex. « rentable après 1 an »).
        texte, lignes_retirees = sans_calculs_vides(
            texte, sa.sans_montants, question + " " + contexte
        )
        if sa.suite:
            texte = texte.rstrip() + "\n\n" + sa.suite
        if self.controle:
            texte, remarque = self.controle(texte, sa.nom, question, contexte)
            if remarque:
                resultat["alerte"] = (resultat["alerte"] + " " + remarque).strip()
        # Le modèle écrit parfois sa propre liste « Sources : … » : on la remplace par la vraie.
        texte = re.sub(
            r"\n+\**Sources?\s*\**\s*:.*$", "", texte.rstrip(), flags=re.IGNORECASE | re.DOTALL
        )
        texte = texte.rstrip() + ligne_sources(texte, extraits)
        resultat["texte"] = texte
        cache.garder(question, self.nom, sa.nom, texte)
        if douteux:
            liens = [d for d in douteux if d.startswith("http")]
            montants = len(douteux) - len(liens)
            if montants and sa.sans_montants:
                resultat["alerte"] += (
                    " Chiffres inventés par le modèle retirés : utilise le calcul exact proposé."
                )
            elif montants:
                resultat["alerte"] += (
                    f" {montants} montant{'s' if montants > 1 else ''} sans source "
                    f"retiré{'s' if montants > 1 else ''}"
                    + (
                        f" ({lignes_retirees} passage{'s' if lignes_retirees > 1 else ''} "
                        "de calcul supprimé" + ("s" if lignes_retirees > 1 else "") + ")"
                        if lignes_retirees
                        else ""
                    )
                    + " : demande des devis pour les chiffrer."
                )
            if liens:
                resultat["alerte"] += f" {len(liens)} lien(s) sans source retiré(s)."
            resultat["alerte"] = resultat["alerte"].strip()
        return resultat
