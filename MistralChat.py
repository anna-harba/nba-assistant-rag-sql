import streamlit as st
import logging
from dotenv import load_dotenv
from mistralai.client import MistralClient
from mistralai.models.chat_completion import ChatMessage

from utils.config import MISTRAL_API_KEY, MODEL_NAME, SEARCH_K, APP_TITLE
from utils.vector_store import VectorStoreManager
from sql_tool import basketball_sql_tool


load_dotenv()

logging.basicConfig(level=logging.INFO)

client = MistralClient(api_key=MISTRAL_API_KEY)


def is_numeric_question(question: str) -> bool:
    keywords = [
        "joueur", "joueurs", "player", "players",
        "team", "équipe", "equipe",
        "point", "points", "score", "scored", "marqué",
        "assist", "assists", "passes",
        "rebond", "rebonds", "rebounds", "rebound",
        "best", "top", "most", "meilleur", "plus",
        "average", "moyenne", "stat", "stats",
        "classement", "ranking", "pourcentage",
        "liste", "list", "combien", "count", "nombre"
    ]
    return any(word in question.lower() for word in keywords)


def ask_mistral(prompt: str) -> str:
    response = client.chat(
        model=MODEL_NAME,
        messages=[
            ChatMessage(role="user", content=prompt)
        ]
    )
    return response.choices[0].message.content


def answer_with_sql(question: str) -> str:
    sql_result = basketball_sql_tool.invoke(question)

    synthesis_prompt = f"""
Tu es un assistant expert NBA.

Voici la question utilisateur :
{question}

Voici le résultat SQL :
{sql_result}

Si la question demande une liste, affiche les éléments retournés par SQL sous forme de liste.
Si la question demande un classement, affiche tous les résultats retournés.
Si la question demande une seule valeur, réponds avec une phrase courte.
N'invente aucune information.
"""

    return ask_mistral(synthesis_prompt)


def retrieve_context(question: str) -> str:
    vector_store = VectorStoreManager()

    if hasattr(vector_store, "search"):
        docs = vector_store.search(question, k=SEARCH_K)
    elif hasattr(vector_store, "similarity_search"):
        docs = vector_store.similarity_search(question, k=SEARCH_K)
    elif hasattr(vector_store, "query"):
        docs = vector_store.query(question, k=SEARCH_K)
    else:
        return ""

    contexts = []

    for doc in docs:
        if isinstance(doc, str):
            contexts.append(doc)
        elif hasattr(doc, "page_content"):
            contexts.append(doc.page_content)
        else:
            contexts.append(str(doc))

    return "\n\n".join(contexts)


def answer_with_rag(question: str) -> str:
    context = retrieve_context(question)

    prompt = f"""
Tu es un assistant spécialisé dans l'analyse NBA.

Utilise uniquement le contexte suivant pour répondre.

Contexte :
{context}

Question :
{question}

Réponse :
"""

    return ask_mistral(prompt)


def answer_question(question: str) -> str:
    if is_numeric_question(question):
        return answer_with_sql(question)
    else:
        return answer_with_rag(question)


st.set_page_config(page_title=APP_TITLE, page_icon="🏀")
st.title(APP_TITLE)

st.write("Assistant RAG + SQL pour les données NBA.")

user_question = st.chat_input("Pose ta question...")

if user_question:
    with st.chat_message("user"):
        st.write(user_question)

    with st.chat_message("assistant"):
        with st.spinner("Recherche de la réponse..."):
            answer = answer_question(user_question)
            st.write(answer)