from aipm import equipe

MEMBRES = [
    {"nom": "Lina", "competences": "Design / UX"},
    {"nom": "Nour", "competences": "Gestion de projet, Marketing / communication"},
    {"nom": "Sam", "competences": "Développement web, Python / data"},
    {"nom": "", "competences": "ignoré"},
]


def test_chef_par_defaut_selon_competences():
    assert equipe.chef_par_defaut(MEMBRES) == "Nour"
    assert "gestion de projet" in equipe.pourquoi_chef(MEMBRES, "Nour")
    # personne n'a de compétence de gestion : le plus de compétences, puis le premier
    assert (
        equipe.chef_par_defaut(
            [
                {"nom": "A", "competences": "Droit"},
                {"nom": "B", "competences": "Droit, Design / UX"},
            ]
        )
        == "B"
    )
    assert equipe.chef_par_defaut([]) == ""


def test_roles_et_chef_modifiable():
    roles = {m["nom"]: m["role"] for m in equipe.attribuer(MEMBRES)}
    assert roles == {"Lina": "Designer UX", "Nour": equipe.CHEF, "Sam": "Responsable technique"}
    roles = {m["nom"]: m["role"] for m in equipe.attribuer(MEMBRES, chef="Sam")}
    assert roles["Sam"] == equipe.CHEF and roles["Nour"] == "Responsable marketing"
    # un rôle écrit à la main est gardé
    a_la_main = [dict(MEMBRES[0], role="Responsable finances"), *MEMBRES[1:]]
    assert equipe.attribuer(a_la_main)[0]["role"] == "Responsable finances"


def test_demarrage_gantt_et_fiche():
    membres = equipe.attribuer(MEMBRES)
    assert all(len(x["actions"]) >= 2 for x in equipe.demarrage(membres))
    gantt = [
        {"tache": "Cadrage", "responsable": "À définir"},
        {"tache": "Réalisation du prototype (MVP)", "responsable": "À définir"},
        {"tache": "Conception (maquettes)", "responsable": "Moi"},
    ]
    assert equipe.remplir_gantt(gantt, membres) == 2
    assert [t["responsable"] for t in gantt] == ["Nour", "Sam", "Moi"]
    assert equipe.taille(membres) == "3 personnes"
    assert equipe.competences_equipe(membres).startswith("Design / UX, Gestion de projet")
    assert "Responsable juridique" in equipe.roles_manquants(membres)
