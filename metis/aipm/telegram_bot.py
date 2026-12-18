"""Marcus sur Telegram : les mêmes agents, la même mémoire, depuis son téléphone.

Comme Hermes Agent, qu'on peut joindre par messagerie. Le bot tourne sur le PC (là où tournent
Ollama et Hermes) et lit le projet ouvert dans l'appli : une décision donnée sur Telegram
(« on a choisi la SASU ») est retenue aussi dans l'appli, et inversement.

Mise en route (une seule fois) :
1. Sur Telegram, écrire à @BotFather, commande /newbot : il donne un jeton (token).
2. Dans le fichier .env : AIPM_TELEGRAM_TOKEN=le_jeton
3. Lancer : python -m aipm.telegram_bot  (Ollama doit être lancé), puis écrire /start au bot.
4. Le bot répond avec ton identifiant : le mettre dans .env, AIPM_TELEGRAM_AUTORISES=123456789
   (plusieurs : séparés par des virgules), puis relancer le bot. Seules ces personnes peuvent
   l'utiliser : le bot tourne sur ton PC et écrit dans tes projets.

Sans dépendance en plus : l'API Telegram est appelée avec requests (méthode « long polling » :
le bot demande les nouveaux messages, rien n'est ouvert sur le PC).
"""

from __future__ import annotations

import html
import os
import re
import sys
import time

import requests

from . import comptes, memoire
from .agents.chef_projet import (
    agents_disponibles,
    aiguiller,
    bilan_service,
    missions,
    reponse_hors_sujet,
    synthese,
)
from .outils import calculer
from .tableau import (
    SERVICES,
    avancement,
    case_pour,
    tableau_actif,
    tache_active,
    travail_des_autres,
)

API = "https://api.telegram.org/bot{jeton}/{methode}"
LIMITE = 4000  # Telegram refuse les messages de plus de 4096 caractères

AIDE = (
    "<b>Marcus</b> : une équipe de 5 agents pour lancer ton projet "
    "(Chef de projet, Ingénieur technique, Marketing, Comptable, Juriste).\n\n"
    "Pose ta question, par exemple :\n"
    "• Quel statut choisir si je suis seul ?\n"
    "• Charges fixes 18 000 €, CA prévu 40 000 €, charges variables 10 000 €, quel seuil de rentabilité ?\n"
    "• Fais-moi un rétroplanning pour le 20/03/2027\n\n"
    "Dis aussi tes décisions (« on a choisi la SASU ») : Marcus les retient pour ce projet.\n\n"
    "/projet le projet ouvert · /agents l'équipe · /memoire ce que Marcus retient · /plan la synthèse · "
    "/lancer toute l'équipe prépare le plan (~10 min)"
)


# ------------------------------------------------------------------ Telegram
def appeler(jeton: str, methode: str, **donnees) -> dict:
    r = requests.post(
        API.format(jeton=jeton, methode=methode),
        json=donnees,
        timeout=donnees.get("timeout", 0) + 15,
    )
    r.raise_for_status()
    return r.json()


LIEN_MD = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def _ligne_tableau(ligne: str, entete: list[str] | None) -> str:
    """« | Matériel | Arduino | à chiffrer | » -> « • Matériel : Arduino · à chiffrer »."""
    cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
    cellules = [c for c in cellules if c and c not in ("-", "—")]
    if not cellules:
        return ""
    if len(cellules) == 1:
        return f"**{cellules[0]}**"
    return f"• {cellules[0]} : " + " · ".join(cellules[1:])


def en_html(texte: str) -> str:
    """Markdown des agents -> HTML accepté par Telegram, qui n'affiche ni tableaux ni titres :
    tableaux en listes, puces « * » en « • », gras, italique et liens gardés."""
    lignes, entete = [], None
    for ligne in texte.split("\n"):
        brute = ligne.strip()
        if re.fullmatch(r"\|?[\s:|-]*-{2,}[\s:|-]*\|?", brute) or brute == "---":
            continue  # séparateurs « |---|---| » et « --- »
        if brute.startswith("|"):
            if entete is None:  # 1re ligne d'un tableau : les titres de colonnes
                entete = [c.strip() for c in brute.strip("|").split("|")]
                continue
            lignes.append(_ligne_tableau(brute, entete))
            continue
        entete = None
        ligne = re.sub(r"^(\s*)[*-]\s+", r"\1• ", ligne)  # puces
        ligne = re.sub(r"^#{1,6}\s*(.+)$", r"**\1**", ligne)  # titres
        lignes.append(ligne)
    texte = html.escape("\n".join(lignes), quote=False)
    # « /mois » : Telegram le prend pour une commande (lien bleu). Barre oblique de division à la place,
    # sauf dans les adresses web.
    morceaux = re.split(r"(\(https?://[^)\s]+\))", texte)
    texte = "".join(
        m if m.startswith("(http") else re.sub(r"/(?=[A-Za-zÀ-ÿ])", "\u2215", m) for m in morceaux
    )
    texte = LIEN_MD.sub(r'<a href="\2">\1</a>', texte)
    texte = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texte)
    texte = re.sub(r"(?<![*\w])\*(?!\s)([^*\n]+?)\*(?!\w)", r"<i>\1</i>", texte)
    return re.sub(r"\n{3,}", "\n\n", texte).strip()


def morceaux(texte: str) -> list[str]:
    """Coupe un long message aux sauts de ligne."""
    parts, courant = [], ""
    for ligne in texte.split("\n"):
        if len(courant) + len(ligne) + 1 > LIMITE and courant:
            parts.append(courant)
            courant = ""
        courant += ligne + "\n"
    return parts + ([courant] if courant.strip() else [])


def envoyer(jeton: str, chat: int, texte: str) -> None:
    for part in morceaux(texte):
        try:
            appeler(
                jeton,
                "sendMessage",
                chat_id=chat,
                text=part,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
        except requests.HTTPError:
            # HTML refusé (balise mal fermée) : on renvoie en texte brut plutôt que rien
            appeler(
                jeton,
                "sendMessage",
                chat_id=chat,
                text=re.sub(r"<[^>]+>", "", part),
                disable_web_page_preview=True,
            )


# ------------------------------------------------------------------ Marcus
def commande(texte: str) -> str | None:
    mem = memoire.charger()
    nom = mem["projet"].get("nom", "")
    if texte.startswith(("/start", "/aide")):
        return AIDE
    if texte.startswith("/projet"):
        if not mem["projet"]:
            return "Aucun projet ouvert. Décris-le dans l'appli Marcus (page « Mon projet »)."
        faites, total = avancement(mem)
        return (
            f"<b>{html.escape(nom or 'Projet')}</b> ({faites}/{total} sous-tâches)\n\n"
            + html.escape(memoire.resume_projet(mem))
        )
    if texte.startswith("/agents"):
        eteints = memoire.inactifs(mem)
        return "<b>L'équipe</b>\n" + "\n".join(
            f"• {a.nom} : {'désactivé' if a.nom in eteints else 'actif'} "
            f"({', '.join(s.nom for s in a.sous_agents)})"
            for a in agents_disponibles()
        )
    if texte.startswith("/memoire"):
        if not mem["faits"]:
            return "Rien de retenu pour l'instant. Dis tes décisions : « on a choisi la SASU »."
        return "<b>Ce que Marcus retient</b>\n" + "\n".join(
            f"• {html.escape(f)}" for f in mem["faits"]
        )
    if texte.startswith("/plan"):
        return (
            en_html(mem["synthese"])
            if mem.get("synthese")
            else ("Pas encore de plan : lance l'équipe dans l'appli (page « Le bureau »).")
        )
    if texte.startswith("/"):
        return "Commande inconnue.\n\n" + AIDE
    return None


def repondre(question: str) -> list[str]:
    """Même parcours que la page Questions de l'appli, sans l'affichage en direct."""
    mem = memoire.charger()
    messages = []
    retenus = [f for f in memoire.extraire_faits(question) if memoire.retenir(mem, f)]
    if retenus and mem["projet"]:
        messages.append("Retenu pour ce projet : " + html.escape(" ; ".join(retenus)))
    contexte = "Projet de l'utilisateur : " + memoire.resume_projet(mem) if mem["projet"] else ""
    eteints = memoire.inactifs(mem)
    # Agent d'accueil : déchiffre le message, reconnaît l'intention, choisit l'agent
    g = aiguiller(question, eteints=eteints)
    claire = g.question or question
    if g.compris:
        messages.append(f"<i>Compris : {html.escape(g.compris, quote=False)}.</i>")
    choisis = [a for a in g.agents if a.nom not in eteints]
    if g.agents and not choisis:
        messages.append("<i>Cet agent est désactivé pour ce projet : le Chef de projet répond.</i>")
        choisis = [a for a in agents_disponibles() if a.nom == memoire.TOUJOURS_ACTIF]
    # Même calcul chez deux agents (cotisations : Comptable et Juriste) : un seul le fait
    if len(avec_outil := [a for a in choisis if calculer(a.outils, question, contexte)]) > 1:
        choisis = [a for a in choisis if a not in avec_outil[1:]]
    reponses = [
        a.repondre(
            claire,
            contexte=contexte,
            sous_agent=g.sous_agent if len(choisis) == 1 and a in g.agents else None,
        )
        for a in choisis
    ] or [reponse_hors_sujet(question)]
    for r in reponses:
        if cle := case_pour(r["agent"], r["sous_agent"]):
            memoire.remplir_case(mem, r, question, cle)
        memoire.noter(mem, r["agent"], f"a répondu sur Telegram ({r['sous_agent']})")
        alerte = f"\n\n⚠️ <i>{html.escape(r['alerte'])}</i>" if r["alerte"] else ""
        if r.get("valide"):
            alerte += f"\n<i>Réponse validée par l'équipe (👍 le {r['valide']}).</i>"
        messages.append(
            f"<b>{html.escape(r['agent'])}</b> · {html.escape(r['sous_agent'])}\n\n"
            + en_html(r["texte"])
            + alerte
        )
    memoire.sauver(mem)
    return messages


def lancer_equipe(dire) -> None:
    """/lancer : comme le bouton « Lancer toute l'équipe » de l'appli. dire(texte) envoie un message.

    Les sous-tâches sont faites service par service ; chaque sous-chef fait son bilan, puis le Chef
    écrit la synthèse. Le plan est enregistré dans le projet : il apparaît aussi dans l'appli.
    """
    mem = memoire.charger()
    if not mem["projet"]:
        dire("Aucun projet ouvert. Décris-le d'abord dans l'appli Marcus (page « Mon projet »).")
        return
    contexte = "Projet de l'utilisateur : " + memoire.resume_projet(mem)
    eteints = memoire.inactifs(mem)
    a_faire = [(a, c) for a, c in missions() if tache_active(mem, c["cle"])]
    debut = time.time()
    dire(
        f"Le Chef de projet lance l'équipe : {len(a_faire)} sous-tâches, environ "
        f"{max(1, round(len(a_faire) * 35 / 60))} min. Je t'envoie l'avancement service par service."
    )
    memoire.noter(mem, "Chef de projet", "lance l'équipe depuis Telegram")
    for nom_service, agent_service in SERVICES:
        taches = [(a, c) for a, c in a_faire if a.nom == agent_service]
        if not taches:
            continue
        for agent, c in taches:
            travail, _ = travail_des_autres(mem, c["cle"])
            r = agent.repondre(
                c["mission"],
                contexte=contexte + ("\n" + travail if travail else ""),
                sous_agent=c["sous_agent"],
                verifier=False,
            )
            memoire.remplir_case(mem, r, c["mission"], c["cle"])
            memoire.sauver(mem)
        if agent_service != "Chef de projet":
            mem.setdefault("bilans", {})[agent_service] = bilan_service(
                contexte, mem["tableau"], agent_service, nom_service
            )
            memoire.noter(
                mem, agent_service, f"remet le bilan du service {nom_service} au Chef de projet"
            )
            memoire.sauver(mem)
        dire(
            f"✅ {html.escape(nom_service)} ({html.escape(agent_service)}) : "
            + ", ".join(html.escape(c["titre"]) for _, c in taches)
        )
    mem["synthese"] = synthese(
        contexte,
        tableau_actif(mem),
        bilans={a: b for a, b in mem.get("bilans", {}).items() if a not in eteints},
    )
    memoire.noter(mem, "Chef de projet", "a écrit la synthèse")
    memoire.sauver(mem)
    dire(
        f"<b>Plan prêt en {(time.time() - debut) / 60:.0f} min.</b> Synthèse du Chef de projet :\n\n"
        + en_html(mem["synthese"])
        + "\n\n<i>Le plan complet (avec les sources) est dans l'appli : "
        "page « Le plan », bouton « Plan en PDF ».</i>"
    )


def autorises() -> set[int]:
    return {int(x) for x in re.findall(r"-?\d+", os.getenv("AIPM_TELEGRAM_AUTORISES", ""))}


def main() -> None:
    jeton = os.getenv("AIPM_TELEGRAM_TOKEN", "").strip()
    if not jeton:
        sys.exit(
            "Il manque AIPM_TELEGRAM_TOKEN dans .env (jeton donné par @BotFather sur Telegram)."
        )
    try:
        moi = appeler(jeton, "getMe")["result"]
    except requests.RequestException as e:
        sys.exit(f"Telegram refuse le jeton ou ne répond pas : {e}")
    print(f"Bot @{moi['username']} lancé. Ctrl+C pour l'arrêter.")
    # Le bot travaille sur les projets du premier administrateur de l'appli
    memoire.choisir_dossier(comptes.dossier_proprietaire)
    if not autorises():
        print("Aucun utilisateur autorisé : écris /start au bot pour connaître ton identifiant.")
    suivant = 0
    while True:
        try:
            maj = appeler(jeton, "getUpdates", offset=suivant, timeout=30)["result"]
        except requests.RequestException as e:
            print("Connexion à Telegram perdue, nouvel essai dans 5 s :", e)
            time.sleep(5)
            continue
        for u in maj:
            suivant = u["update_id"] + 1
            msg = u.get("message") or {}
            texte, chat = (msg.get("text") or "").strip(), msg.get("chat", {}).get("id")
            if not texte or chat is None:
                continue
            if chat not in autorises():
                envoyer(
                    jeton,
                    chat,
                    f"Ce bot Marcus est privé. Ton identifiant est <code>{chat}</code> : "
                    "son propriétaire peut l'ajouter dans .env (AIPM_TELEGRAM_AUTORISES).",
                )
                print(f"Message refusé de {chat} (pas dans AIPM_TELEGRAM_AUTORISES)")
                continue
            try:
                if texte.startswith("/lancer"):
                    print("Lancement de l'équipe depuis Telegram")
                    lancer_equipe(lambda m, c=chat: envoyer(jeton, c, m))
                    continue
                if (reponse := commande(texte)) is not None:
                    envoyer(jeton, chat, reponse)
                    continue
                appeler(jeton, "sendChatAction", chat_id=chat, action="typing")
                print(f"Question : {texte[:80]}")
                for m in repondre(texte):
                    envoyer(jeton, chat, m)
            except Exception as e:  # un message raté ne doit pas arrêter le bot
                print("Erreur :", e)
                envoyer(
                    jeton,
                    chat,
                    "Désolé, une erreur est survenue. Vérifie qu'Ollama est lancé, puis réessaie.",
                )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Bot arrêté.")
