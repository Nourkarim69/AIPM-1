"""Outils de calcul : pour une question de calcul, c'est le code qui répond, pas le modèle.

Hermes 3B se trompe dans les calculs et, testé le 14/12/2026, contredit même un résultat exact
qu'on lui donne (« 30 000 ÷ 10 000 = 3 », « pas de cotisations à payer »). Comme Hermes Agent qui
appelle des outils, Marcus repère une demande de calcul avec ses chiffres et répond par le code :
le calcul, ce qu'il faut en retenir et la prochaine étape, tirés des fiches officielles, avec le
lien de la source. Exact et instantané.

Les formules et les taux viennent des fiches officielles :
- seuil de rentabilité : Bpifrance Création (data/raw/finance/fiche_rentabilite.md) ;
- cotisations micro-entrepreneur 2026 : entreprendre.service-public.gouv.fr
  (data/raw/juriste/fiche_statuts_juridiques.md) ;
- rétroplanning : étapes et proportions de la fiche planning (data/raw/chef_projet/fiche_planning_projet.md).

Chaque outil renvoie None s'il manque un chiffre : l'agent répond alors normalement.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class Calcul:
    nom: str  # ex. « Seuil de rentabilité »
    texte: str  # résultat en markdown
    source: str  # d'où viennent la formule ou les taux
    conseil: str = ""  # à retenir et prochaine étape (repris des fiches)
    liens: str = ""  # lien(s) officiel(s), en markdown


def _simple(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower().replace("’", "'"))
    return "".join(c for c in texte if not unicodedata.combining(c))


def _nombre(brut: str) -> float:
    """« 12 000 », « 12k », « 1,5 » -> nombre."""
    brut = brut.lower().replace(" ", " ").replace(" ", " ").strip()
    mille = brut.endswith("k")
    brut = re.sub(r"[ k]", "", brut).replace(",", ".")
    return float(brut) * (1000 if mille else 1)


NB = r"(\d{1,3}(?:[   ]\d{3})+|\d+(?:[.,]\d+)?)\s*(k)?"


def _montant_apres(q: str, mots: str, unite: str = r"(?:k?€|euros?|k\b)") -> float | None:
    """Premier montant qui suit l'un des mots (à moins de 40 caractères), ex. « charges fixes de 12 000 € »."""
    m = re.search(rf"(?:{mots})[^0-9%]{{0,40}}?{NB}\s*{unite}", q)
    if not m:
        return None
    return _nombre(m.group(1) + (m.group(2) or ""))


def _euros(x: float) -> str:
    return f"{x:,.0f} €".replace(",", " ")


def _pourcent(x: float) -> str:
    return f"{x:.1f} %".replace(".", ",").replace(",0 %", " %")


# ------------------------------------------------------------------ seuil de rentabilité
def seuil_rentabilite(question: str) -> Calcul | None:
    q = _simple(question)
    if not re.search(r"seuil|rentab|point mort", q):
        return None
    fixes = _montant_apres(q, r"charges? fixes?|couts? fixes?|frais fixes?")
    if fixes is None:
        return None
    ca = _montant_apres(q, r"chiffre d'affaires|\bca\b|ventes?")
    variables = _montant_apres(q, r"charges? variables?|couts? variables?")
    taux = None
    if m := re.search(rf"(?:marge|taux)[^0-9]{{0,40}}?{NB}\s*%", q):
        taux = _nombre(m.group(1)) / 100
    elif ca and variables is not None and ca > variables:
        taux = (ca - variables) / ca
    if not taux or taux <= 0 or taux > 1:
        return None
    seuil = fixes / taux
    lignes = [
        f"- Taux de marge sur coûts variables : **{_pourcent(taux * 100)}**"
        + (
            f" = ({_euros(ca)} − {_euros(variables)}) ÷ {_euros(ca)}"
            if ca
            and variables is not None
            and not re.search(r"(?:marge|taux)[^0-9]{0,40}?\d+\s*%", q)
            else ""
        ),
        f"- Seuil de rentabilité = charges fixes ÷ taux de marge = {_euros(fixes)} ÷ "
        f"{_pourcent(taux * 100)} = **{_euros(seuil)} de chiffre d'affaires HT**",
    ]
    if ca:
        if ca >= seuil:
            jour = math.ceil(seuil / ca * 365)
            lignes.append(
                f"- Avec {_euros(ca)} de chiffre d'affaires prévu, le seuil est atteint vers le "
                f"**{jour}e jour** de l'année (point mort)."
            )
        else:
            lignes.append(
                f"- Avec {_euros(ca)} de chiffre d'affaires prévu, le seuil **n'est pas atteint** : "
                f"il manque {_euros(seuil - ca)}."
            )
    marge = ""
    if ca and ca >= seuil:
        marge = (
            f" Vos ventes prévues dépassent le seuil de {_pourcent((ca - seuil) / seuil * 100)} : "
            + ("marge confortable." if ca >= 1.3 * seuil else "c'est juste, le projet est fragile.")
        )
    conseil = (
        f"**À retenir :** en dessous de {_euros(seuil)} de chiffre d'affaires HT, le projet perd de "
        f"l'argent ; au-dessus, il en gagne.{marge}\n\n"
        "**Prochaine étape :** pour baisser le seuil, cinq leviers : augmenter le prix, réduire les "
        "charges fixes, réduire les coûts variables, vendre plus, mieux choisir ce qu'on vend. "
        "Recalculer dès qu'une hypothèse change."
    )
    return Calcul(
        "Seuil de rentabilité",
        "\n".join(lignes),
        "formule Bpifrance Création (seuil = charges fixes ÷ taux de marge sur coûts variables)",
        conseil,
        "[Le seuil de rentabilité – Bpifrance Création](https://bpifrance-creation.fr/encyclopedie/previsions-financieres-business-plan/previsions-financieres/seuil-rentabilite)",
    )


# ------------------------------------------------------------------ cotisations micro-entrepreneur
TAUX_MICRO = {  # 2026, entreprendre.service-public.gouv.fr
    "vente": (12.3, "vente de marchandises"),
    "service": (21.2, "prestations de services"),
    "liberal": (25.6, "profession libérale non réglementée"),
}


def cotisations_micro(question: str) -> Calcul | None:
    q = _simple(question)
    if not re.search(r"cotisation|charges sociales|urssaf|combien.{0,30}(?:payer|reste)", q):
        return None
    ca = _montant_apres(
        q, r"chiffre d'affaires|\bca\b|vends?|vendu|facture|gagne|encaisse|prestations?|ventes?"
    )
    if ca is None and (m := re.search(rf"{NB}\s*(?:k?€|euros?)", q)):
        ca = _nombre(m.group(1) + (m.group(2) or ""))  # « 1 000 € de prestations »
    if ca is None:
        return None
    if re.search(r"liberal|consultant|conseil|coach|formation", q):
        cle = "liberal"
    elif re.search(r"vente|vends|marchandise|produit|revend|boutique", q) and not re.search(
        r"prestation|service", q
    ):
        cle = "vente"
    else:
        cle = "service"
    taux, libelle = TAUX_MICRO[cle]
    montant = ca * taux / 100
    autres = " ; ".join(
        f"{l} : {_pourcent(t)} → {_euros(ca * t / 100)}"
        for k, (t, l) in TAUX_MICRO.items()
        if k != cle
    )
    texte = (
        f"- Activité retenue : **{libelle}**, taux 2026 de **{_pourcent(taux)}** du chiffre d'affaires\n"
        f"- Cotisations = {_euros(ca)} × {_pourcent(taux)} = **{_euros(montant)}**\n"
        f"- Reste après cotisations (avant impôt et frais) : **{_euros(ca - montant)}**\n"
        f"- Pour comparer : {autres}"
    )
    plafond = 203_100 if cle == "vente" else 83_600
    conseil = (
        "**À retenir :** en micro-entreprise, les cotisations se calculent sur le chiffre d'affaires, "
        "pas sur le bénéfice : les frais ne sont pas déduits. Si le chiffre d'affaires est nul, rien "
        f"n'est dû. Plafond 2026 pour cette activité : {_euros(plafond)} de chiffre d'affaires"
        + (" : **il est dépassé**, la micro-entreprise ne convient plus." if ca > plafond else ".")
        + "\n\n**Prochaine étape :** compter ce montant dans le budget prévisionnel, et comparer avec "
        "une SASU (ou une SAS à plusieurs associés) si le projet doit grandir."
    )
    return Calcul(
        "Cotisations micro-entrepreneur",
        texte,
        "taux 2026 publiés sur entreprendre.service-public.gouv.fr",
        conseil,
        "[Comment devenir micro-entrepreneur ? – entreprendre.service-public.gouv.fr]"
        "(https://entreprendre.service-public.gouv.fr/vosdroits/F23961) ; "
        "[Micro-entrepreneur : ce qu'il faut savoir – entreprendre.service-public.gouv.fr]"
        "(https://entreprendre.service-public.gouv.fr/vosdroits/F37398)",
    )


# ------------------------------------------------------------------ rétroplanning daté
# Étapes et parts du temps : fiche planning (rétroplanning type sur 12 semaines).
ETAPES = [
    ("Cadrage", 1, "Charte validée par l'équipe"),
    ("Étude (besoins, existant, choix techniques)", 2, "Choix techniques décidés"),
    ("Conception (maquettes, architecture, tâches)", 1, "Liste des tâches répartie"),
    ("Réalisation du prototype (MVP)", 5, "Prototype qui fonctionne"),
    ("Tests utilisateurs et corrections", 2, "Retours utilisateurs intégrés"),
    ("Préparation de la présentation", 1, "Démo répétée"),
]
MOIS = {
    "janvier": 1,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
}
JOURS_PAR = {"jour": 1, "semaine": 7, "mois": 30.4, "an": 365}


def _date_fin(q: str, aujourdhui: date) -> date | None:
    m = re.search(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?\b", q)
    if m:
        j, mo, a = int(m.group(1)), int(m.group(2)), m.group(3)
    elif m := re.search(r"\b(\d{1,2})(?:er)?\s+(" + "|".join(MOIS) + r")(?:\s+(\d{4}))?", q):
        j, mo, a = int(m.group(1)), MOIS[m.group(2)], m.group(3)
    else:
        return None
    annee = int(a) + (2000 if a and len(a) == 2 else 0) if a else aujourdhui.year
    try:
        fin = date(annee, mo, j)
    except ValueError:
        return None
    if not a and fin < aujourdhui:
        fin = date(annee + 1, mo, j)
    return fin


def _duree_jours(texte: str) -> float | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(jour|semaine|mois|an)", texte)
    if not m:
        return None
    return _nombre(m.group(1)) * JOURS_PAR[m.group(2)]


def retroplanning(
    question: str, contexte: str = "", aujourdhui: date | None = None
) -> Calcul | None:
    q = _simple(question)
    # Demande explicite de rétroplanning, ou de planning avec une durée ou une date dans la question.
    # Pas pour une question de cours (« qu'est-ce que le chemin critique ? ») ni un projet en retard
    # (le rétroplanning part d'aujourd'hui avec toute la durée : faux pour un projet déjà commencé).
    explicite = re.search(r"retro.?planning|planning date|echeancier", q)
    avec_duree = re.search(r"planning|calendrier|jalons?", q) and re.search(
        r"\d+\s*(?:jour|semaine|mois|an)|\d{1,2}[/.-]\d{1,2}|\d{1,2}(?:er)?\s+(?:"
        + "|".join(MOIS)
        + ")",
        q,
    )
    if not (explicite or avec_duree) or re.search(
        r"qu'est.ce|c'est quoi|definition|retard|chemin critique", q
    ):
        return None
    aujourdhui = aujourdhui or date.today()
    fin = _date_fin(q, aujourdhui)
    if fin is None:
        # Pas de date dans la question : la durée (question, sinon fiche projet) à partir d'aujourd'hui
        jours = _duree_jours(q) or _duree_jours(
            _simple(re.sub(r".*Durée : ", "", contexte, flags=re.DOTALL)[:30])
        )
        if not jours:
            return None
        fin = aujourdhui + timedelta(days=round(jours))
    total = (fin - aujourdhui).days
    if total < 7:
        return None
    lignes = ["| Étape | Du | Au | Jalon |", "|---|---|---|---|"]
    debut, cumul, poids = aujourdhui, 0, sum(e[1] for e in ETAPES)
    for nom, part, jalon in ETAPES:
        cumul += part
        etape_fin = aujourdhui + timedelta(days=round(total * cumul / poids))
        lignes.append(f"| {nom} | {debut:%d/%m/%Y} | {etape_fin:%d/%m/%Y} | {jalon} |")
        debut = etape_fin
    semaines = total / 7
    texte = (
        f"Du **{aujourdhui:%d/%m/%Y}** au **{fin:%d/%m/%Y}** : **{total} jours** "
        f"(environ {semaines:.0f} semaine{'s' if semaines >= 2 else ''}).\n\n" + "\n".join(lignes)
    )
    conseil = (
        "**À retenir :** la réalisation du prototype prend environ 40 % du temps ; chaque fin d'étape "
        f"est un jalon à vérifier en équipe. Garder environ 10 % du temps (≈ {round(total * 0.1)} jours) "
        "en marge pour les imprévus.\n\n**Prochaine étape :** nommer un responsable par étape et faire "
        "un point d'avancement chaque semaine : ce qui est fini, ce qui est en retard, ce qui bloque. "
        "Les dates officielles (soutenance, rendu) se demandent au tuteur."
    )
    return Calcul(
        "Rétroplanning daté", texte, "étapes et proportions de la fiche planning de Marcus", conseil
    )


# ------------------------------------------------------------------ total d'un budget
def budget_total(question: str) -> Calcul | None:
    """« Arduino 25 €, capteurs 15 €, boîtier 10 €, combien au total ? » -> somme exacte."""
    q = _simple(question)
    if not re.search(r"total|en tout|additionn|somme|ca fait combien|ca me fait", q):
        return None
    brut = question.lower().replace("’", "'").replace("\u00a0", " ")
    postes = re.findall(
        rf"([a-zà-ÿ][a-zà-ÿ' -]{{1,30}}?)\s*(?::|=|à|a|de|pour)?\s*{NB}\s*(?:k?€|euros?)", brut
    )
    if len(postes) < 2:
        return None
    lignes, total = [], 0.0
    for nom, nombre, k in postes:
        montant = _nombre(nombre + (k or ""))
        total += montant
        nom = re.sub(
            r"^(?:et|plus|puis|avec|le|la|les|un|une|des|du|mon|ma|mes)\s+", "", nom.strip(" ,;")
        )
        nom = nom[:1].upper() + nom[1:]
        lignes.append(f"- {nom.strip() or 'poste'} : {_euros(montant)}")
    marge = total * 0.1
    texte = "\n".join(lignes) + (
        f"\n- **Total : {_euros(total)}**\n- Avec une marge de 10 % pour les imprévus : "
        f"**{_euros(total + marge)}**"
    )
    conseil = (
        "**À retenir :** ce total ne vaut que ce que valent les prix saisis : les remplacer par de vrais "
        "devis.\n\n**Prochaine étape :** comparer ce total au budget disponible ; s'il le dépasse, "
        "chercher des versions gratuites (offres étudiantes, logiciels libres) ou un financement."
    )
    return Calcul(
        "Total du budget",
        texte,
        "somme des postes donnés dans la question, plus 10 % d'imprévus",
        conseil,
        "[Les prévisions financières – Bpifrance Création](https://bpifrance-creation.fr/encyclopedie/"
        "previsions-financieres-business-plan/previsions-financieres/previsions-financieres)",
    )


# ------------------------------------------------------------------ prix de vente
def prix_de_vente(question: str) -> Calcul | None:
    """Prix de vente à partir du coût de revient et de la marge voulue (les deux sens du mot « marge »)."""
    q = _simple(question)
    if not re.search(
        r"prix de vente|a quel prix|quel prix|vendre (?:a|combien)|fixer (?:mon|le|son) prix", q
    ):
        return None
    cout = _montant_apres(
        q, r"cout(?:e)?(?: de revient)?|revient|fabrication|produire|fabriquer|coute"
    )
    m = re.search(rf"marge[^0-9]{{0,30}}?{NB}\s*%", q)
    if cout is None or not m:
        return None
    taux = _nombre(m.group(1)) / 100
    if not 0 < taux < 1:
        return None
    sur_cout = cout * (1 + taux)
    sur_prix = cout / (1 - taux)
    texte = (
        f"- Coût de revient : **{_euros(cout)}**, marge voulue : **{_pourcent(taux * 100)}**\n"
        f"- Marge calculée sur le coût : prix = {_euros(cout)} × (1 + {_pourcent(taux * 100)}) = "
        f"**{_euros(sur_cout)} HT** (gain de {_euros(sur_cout - cout)} par vente)\n"
        f"- Marge calculée sur le prix de vente : prix = {_euros(cout)} ÷ (1 − {_pourcent(taux * 100)}) = "
        f"**{_euros(sur_prix)} HT** (gain de {_euros(sur_prix - cout)} par vente)"
    )
    conseil = (
        "**À retenir :** le coût fixe un prix plancher, pour ne jamais vendre à perte ; il faut aussi "
        "regarder la demande (prix psychologique), les prix des concurrents et le positionnement voulu. "
        "Trois stratégies : pénétration (prix bas), alignement (prix des concurrents), écrémage (prix élevé)."
        "\n\n**Prochaine étape :** relever les prix de 3 concurrents et demander à 10 clients potentiels "
        "à partir de quel prix le produit leur semblerait trop cher."
    )
    return Calcul(
        "Prix de vente",
        texte,
        "prix de revient et marge ; méthode de Bpifrance Création",
        conseil,
        "[Comment fixer ses prix dans un projet de création d'entreprise ? – Bpifrance Création]"
        "(https://bpifrance-creation.fr/encyclopedie/letude-marche/determiner-sa-strategie/"
        "comment-fixer-ses-prix-projet-creation)",
    )


# ------------------------------------------------------------------ franchise en base de TVA
SEUILS_TVA = {  # 2026, entreprendre.service-public.gouv.fr (F21746)
    "vente": (85_000, 93_500, "vente de marchandises ou hébergement"),
    "service": (37_500, 41_250, "prestations de services ou activité libérale"),
}


def franchise_tva(question: str) -> Calcul | None:
    q = _simple(question)
    if not re.search(r"\btva\b", q):
        return None
    ca = _montant_apres(q, r"chiffre d'affaires|\bca\b|vends?|factur|encaiss|gagne")
    if ca is None and (m := re.search(rf"{NB}\s*(?:k?€|euros?)", q)):
        ca = _nombre(m.group(1) + (m.group(2) or ""))
    if ca is None:
        return None
    cle = (
        "vente"
        if re.search(r"vente|vends|marchandise|produit|boutique|hebergement", q)
        and not re.search(r"prestation|service", q)
        else "service"
    )
    base, majore, libelle = SEUILS_TVA[cle]
    if ca <= base:
        verdict = "**en dessous du seuil** : franchise en base, pas de TVA à facturer"
    elif ca <= majore:
        verdict = (
            "**entre le seuil de base et le seuil majoré** : la franchise reste possible cette année, "
            "la TVA s'appliquera au 1er janvier de l'année suivante"
        )
    else:
        verdict = "**au-dessus du seuil majoré** : la TVA s'applique dès le jour du dépassement"
    texte = (
        f"- Activité retenue : **{libelle}**\n- Seuils 2026 : {_euros(base)} (base) et {_euros(majore)} (majoré)\n"
        f"- Chiffre d'affaires de {_euros(ca)} : {verdict}"
    )
    conseil = (
        "**À retenir :** en franchise, la facture porte la mention « TVA non applicable - article 293 B du "
        "CGI » et la TVA payée sur les achats n'est pas récupérable. La première année, le chiffre "
        "d'affaires est ramené à une année entière.\n\n**Prochaine étape :** vérifier sa situation avec "
        "un expert-comptable (la fiche service-public renvoie vers une fiche dédiée pour les micro-entrepreneurs)."
    )
    return Calcul(
        "Franchise de TVA",
        texte,
        "seuils 2026 publiés sur entreprendre.service-public.gouv.fr",
        conseil,
        "[Franchise en base de TVA – entreprendre.service-public.gouv.fr]"
        "(https://entreprendre.service-public.gouv.fr/vosdroits/F21746)",
    )


OUTILS = {
    "seuil": seuil_rentabilite,
    "cotisations": cotisations_micro,
    "retroplanning": retroplanning,
    "budget": budget_total,
    "prix": prix_de_vente,
    "tva": franchise_tva,
}


def calculer(noms: list[str], question: str, contexte: str = "") -> Calcul | None:
    """Premier outil de l'agent qui sait répondre à la question avec ses chiffres."""
    for nom in noms:
        outil = OUTILS[nom]
        resultat = outil(question, contexte) if nom == "retroplanning" else outil(question)
        if resultat:
            return resultat
    return None
