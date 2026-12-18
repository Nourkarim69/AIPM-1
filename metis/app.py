"""Interface web de Marcus (Streamlit).

Lancer : streamlit run app.py
"""

from __future__ import annotations

import streamlit as st
from aipm import config
from aipm.assistant import Assistant
from aipm.feedback import save_feedback
from aipm.prompts import ROLES, TASKS

st.set_page_config(page_title="Marcus – Assistant gestion de projet", page_icon="🎓", layout="wide")

EXAMPLES = {
    "Question libre": "Que doit contenir une charte de projet selon les modèles de l'école ?",
    "Planning": "Nous sommes 4 étudiants et devons livrer un chatbot RAG en 10 jours pour un hackathon. Propose un planning.",
    "Risques": "Quels sont les risques d'un projet de chatbot IA réalisé par 4 étudiants avec un budget de 100 € ?",
    "Préparer une réunion": "Prépare notre première réunion avec le superviseur technique pour présenter l'avancement du projet.",
    "Rapport d'avancement": "Cette semaine : corpus collecté, index de recherche fonctionnel, interface en cours. Retard sur le choix du LLM.",
}


@st.cache_resource(show_spinner="Chargement de l'index des documents…")
def get_assistant() -> Assistant:
    return Assistant()


# ------------------------------------------------------------------ barre latérale
with st.sidebar:
    st.title("🎓 Marcus")
    st.caption("Assistant de gestion de projet – prototype groupe G2.5")
    role = st.selectbox("Je suis…", list(ROLES))
    task = st.selectbox("Je veux…", list(TASKS))
    k = st.slider("Nombre d'extraits consultés", 3, 10, config.TOP_K)
    st.divider()
    if config.llm_enabled():
        st.success(f"IA connectée : `{config.MODEL}` (effort {config.EFFORT})")
    else:
        st.warning(
            "Mode hors ligne : affichage des extraits uniquement. "
            "Ajoute ANTHROPIC_API_KEY dans le fichier .env pour activer l'IA."
        )
    st.caption(
        f"{len(get_assistant().retriever.chunks)} extraits indexés depuis les sources approuvées."
    )
    if st.button("🗑️ Nouvelle conversation"):
        st.session_state.messages = []
        st.rerun()
    st.divider()
    st.caption(
        "Marcus aide mais ne décide pas. Vérifie toujours les points importants "
        "avec ton tuteur ou ton superviseur."
    )

if "messages" not in st.session_state:
    st.session_state.messages = []


# ------------------------------------------------------------------ affichage
def render_sources(msg: dict) -> None:
    hits = msg.get("hits", [])
    if not hits:
        return
    with st.expander(f"📚 Sources consultées ({len(hits)})"):
        for i, h in enumerate(hits, 1):
            badge = "🏫 École" if h["type"] == "ecole" else "📘 Général"
            st.markdown(
                f"**[S{i}] {badge} – {h['titre']}**  ·  score {h['score']}  ·  `{h['source']}`"
            )
            st.caption(h["texte"][:500] + ("…" if len(h["texte"]) > 500 else ""))


def render_feedback(idx: int, msg: dict) -> None:
    if msg.get("feedback"):
        st.caption(f"Merci pour ton avis ({msg['feedback']}).")
        return
    cols = st.columns([2, 2, 5])
    comment = cols[2].text_input(
        "Commentaire (facultatif)",
        key=f"c{idx}",
        label_visibility="collapsed",
        placeholder="Commentaire facultatif sur cette réponse",
    )
    for col, label, value in (
        (cols[0], "👍 Utile", "utile"),
        (cols[1], "👎 Pas utile", "pas_utile"),
    ):
        if col.button(label, key=f"{value}{idx}"):
            save_feedback(
                msg["question"],
                msg["content"],
                value,
                comment,
                msg["role_user"],
                msg["task"],
                [h["source"] for h in msg.get("hits", [])],
                msg.get("mode", ""),
            )
            msg["feedback"] = value
            st.rerun()


st.header("Pose ta question de gestion de projet")
if not st.session_state.messages:
    st.info(f"Exemple pour « {task} » : *{EXAMPLES[task]}*")

for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            meta = (
                f"{msg['task']} · {msg['role_user']} · {msg['latency']:.1f} s · mode {msg['mode']}"
            )
            if msg.get("low_support"):
                meta += " · ⚠️ sources peu pertinentes"
            st.caption(meta)
            if msg.get("error"):
                st.error(f"Erreur de l'API, réponse hors ligne affichée : {msg['error']}")
            render_sources(msg)
            render_feedback(idx, msg)

# ------------------------------------------------------------------ nouvelle question
question = st.chat_input("Écris ta question…")
if question:
    # Historique court : seulement les questions/réponses textuelles des 3 derniers échanges.
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages[-6:]]
    st.session_state.messages.append({"role": "user", "content": question})
    with st.spinner("Recherche dans les documents et rédaction de la réponse…"):
        answer = get_assistant().ask(question, role=role, task=task, history=history, k=k)
    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": answer.text,
            "question": question,
            "role_user": role,
            "task": task,
            "mode": answer.mode,
            "latency": answer.latency_s,
            "low_support": answer.low_support,
            "error": answer.error,
            "hits": [{**h.chunk, "score": h.score} for h in answer.hits],
        }
    )
    st.rerun()
