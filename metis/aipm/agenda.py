"""Google Agenda (et tout agenda) : les tâches et jalons du Gantt en fichier .ics, et un lien
« Ajouter à Google Agenda » par jalon. Aucun compte Google ni jeton : le fichier s'importe dans
Google Agenda (Paramètres > Importer et exporter), Outlook ou l'agenda du téléphone."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from .gestion import taches_valides


def _echapper(texte: str) -> str:
    return (
        str(texte)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def ics(mem: dict) -> str:
    """Calendrier iCalendar : une journée entière par tâche du Gantt, plus son jalon le dernier jour."""
    nom = mem.get("projet", {}).get("nom") or "Projet"
    maintenant = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lignes = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Marcus//Gantt//FR",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_echapper(nom)}",
    ]
    for t in taches_valides(mem.get("gantt", [])):
        evenements = [
            (
                f"{nom} · {t['tache']}",
                t["debut"],
                t["fin"] + timedelta(days=1),
                f"Responsable : {t.get('responsable', '')} · Statut : {t.get('statut', '')}",
                "tache",
            )
        ]
        if t.get("jalon"):
            evenements.append(
                (
                    f"Jalon {nom} : {t['jalon']}",
                    t["fin"],
                    t["fin"] + timedelta(days=1),
                    f"Fin de l'étape « {t['tache']} »",
                    "jalon",
                )
            )
        for titre, debut, fin, detail, sorte in evenements:
            lignes += [
                "BEGIN:VEVENT",
                f"UID:{t.get('num', '')}-{sorte}-{debut:%Y%m%d}@metis",
                f"DTSTAMP:{maintenant}",
                f"DTSTART;VALUE=DATE:{debut:%Y%m%d}",
                f"DTEND;VALUE=DATE:{fin:%Y%m%d}",
                f"SUMMARY:{_echapper(titre)}",
                f"DESCRIPTION:{_echapper(detail)}",
                "TRANSP:TRANSPARENT",
                "END:VEVENT",
            ]
    lignes.append("END:VCALENDAR")
    return "\r\n".join(lignes) + "\r\n"


def lien_google(titre: str, jour, details: str = "") -> str:
    """Lien qui ouvre Google Agenda avec l'événement prérempli (journée entière)."""
    return "https://calendar.google.com/calendar/render?" + urlencode(
        {
            "action": "TEMPLATE",
            "text": titre,
            "details": details,
            "dates": f"{jour:%Y%m%d}/{jour + timedelta(days=1):%Y%m%d}",
        }
    )


def jalons(mem: dict) -> list[dict]:
    nom = mem.get("projet", {}).get("nom") or "Projet"
    return [
        {
            "titre": f"Jalon {nom} : {t['jalon']}",
            "jour": t["fin"],
            "tache": t["tache"],
            "lien": lien_google(
                f"Jalon {nom} : {t['jalon']}", t["fin"], f"Fin de l'étape « {t['tache']} »"
            ),
        }
        for t in taches_valides(mem.get("gantt", []))
        if t.get("jalon")
    ]
