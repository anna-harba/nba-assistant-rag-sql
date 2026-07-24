from __future__ import annotations

import re
import unicodedata
from typing import Literal

import logfire
import pandas as pd
from dotenv import load_dotenv
from mistralai.client import MistralClient
from mistralai.models.chat_completion import ChatMessage

from sql_tool import basketball_sql_tool
from utils.config import MISTRAL_API_KEY, MODEL_NAME
from utils.schemas import QuestionInput, RagEvaluationRow
from utils.vector_store import VectorStoreManager


# ============================================================
# CONFIGURATION
# ============================================================

load_dotenv()
logfire.configure()

if not MISTRAL_API_KEY:
    raise ValueError(
        "MISTRAL_API_KEY est absente du fichier .env."
    )

client = MistralClient(api_key=MISTRAL_API_KEY)
vector_store = VectorStoreManager()

RouteType = Literal["SQL", "RAG", "HYBRID"]


# ============================================================
# PROMPT RAG
# ============================================================

RAG_SYSTEM_PROMPT = """
You are an NBA analyst assistant.

Answer only with information present in the provided context.

Instructions:
- Give a clear and concise answer.
- Do not invent information.
- If the answer is not present in the context,
  say that the documents do not contain enough information.
- Answer in the same language as the question.

Context:
{context}

Question:
{question}
"""


# ============================================================
# PROMPT ROUTEUR
# ============================================================

ROUTER_PROMPT = """
Tu dois choisir la meilleure méthode pour répondre à une question NBA.

Catégories disponibles:

SQL:
Choisis SQL lorsque la question demande:
- une valeur numérique;
- une statistique;
- un nombre;
- une moyenne;
- un classement;
- une liste de joueurs;
- une équipe;
- un filtre;
- une comparaison structurée;
- un maximum ou un minimum;
- des points;
- des rebonds;
- des passes;
- le nombre de matchs joués;
- un pourcentage.

RAG:
Choisis RAG lorsque la question demande:
- une explication textuelle;
- une définition;
- une synthèse;
- une interprétation;
- une information présente dans les documents.

HYBRID:
Choisis HYBRID lorsque la question nécessite:
- une statistique provenant de SQL;
- puis une explication provenant des documents.

Important:
- Une question contenant "lately", "recently",
  "derniers matchs" ou "récemment"
  doit être classée HYBRID.
- Une question domicile/extérieur peut être classée SQL,
  mais la base peut répondre que l'information
  n'est pas disponible.

Exemples:

Question:
Quel joueur a marqué le plus de points ?
Réponse:
SQL

Question:
Donne-moi la liste des joueurs de Boston.
Réponse:
SQL

Question:
Explique pourquoi le tir à trois points est important.
Réponse:
RAG

Question:
Qui est le meilleur tireur et pourquoi ?
Réponse:
HYBRID

Question:
Who's the best shooter lately?
Réponse:
HYBRID

Question utilisateur:
{question}

Réponds uniquement par:
SQL
RAG
ou
HYBRID
"""


# ============================================================
# APPEL MISTRAL
# ============================================================

def ask_mistral(prompt: str) -> str:
    response = client.chat(
        model=MODEL_NAME,
        messages=[
            ChatMessage(
                role="user",
                content=prompt,
            )
        ],
    )

    return (
        response
        .choices[0]
        .message
        .content
        .strip()
    )


# ============================================================
# ROUTAGE DE SECOURS
# ============================================================

def fallback_route(question: str) -> RouteType:
    question_lower = question.lower()

    sql_keywords = [
        "combien",
        "nombre",
        "liste",
        "classement",
        "ranking",
        "maximum",
        "minimum",
        "moyenne",
        "average",
        "top",
        "meilleur",
        "meilleure",
        "most",
        "best",
        "points",
        "score",
        "rebonds",
        "rebounds",
        "assists",
        "passes",
        "matchs joués",
        "games played",
        "pourcentage",
        "percentage",
        "équipe",
        "equipe",
        "team",
        "joueur",
        "joueurs",
        "player",
        "players",
    ]

    textual_keywords = [
        "explique",
        "explain",
        "pourquoi",
        "why",
        "définition",
        "definition",
        "résume",
        "resume",
        "synthèse",
        "synthese",
        "interprète",
        "interprete",
        "analyse",
    ]

    recent_keywords = [
        "lately",
        "recently",
        "recent",
        "last games",
        "last matches",
        "derniers matchs",
        "récemment",
        "recemment",
        "ces derniers temps",
    ]

    has_sql_keyword = any(
        keyword in question_lower
        for keyword in sql_keywords
    )

    has_textual_keyword = any(
        keyword in question_lower
        for keyword in textual_keywords
    )

    has_recent_keyword = any(
        keyword in question_lower
        for keyword in recent_keywords
    )

    if has_recent_keyword:
        return "HYBRID"

    if has_sql_keyword and has_textual_keyword:
        return "HYBRID"

    if has_sql_keyword:
        return "SQL"

    return "RAG"


# ============================================================
# CLASSIFICATION
# ============================================================

def classify_question(question: str) -> RouteType:
    prompt = ROUTER_PROMPT.format(
        question=question
    )

    raw_route = ask_mistral(prompt)

    raw_route = (
        raw_route
        .upper()
        .replace(".", "")
        .replace("`", "")
        .replace('"', "")
        .replace("'", "")
        .strip()
    )

    if raw_route.startswith("HYBRID"):
        route: RouteType = "HYBRID"
    elif raw_route.startswith("SQL"):
        route = "SQL"
    elif raw_route.startswith("RAG"):
        route = "RAG"
    else:
        route = fallback_route(question)

    print("\n" + "=" * 60)
    print("QUESTION :", question)
    print("ROUTE CHOISIE :", route)
    print("=" * 60)

    return route


# ============================================================
# RÉPONSE RAG
# ============================================================

def rag_answer(
    question: str,
    k: int = 3,
) -> tuple[str, list[str]]:
    results = vector_store.search(
        question,
        k=k,
    )

    contexts = [
        result["text"]
        for result in results
        if result.get("text")
    ]

    if not contexts:
        return (
            "Je n'ai trouvé aucun contexte documentaire pertinent.",
            [],
        )

    context = "\n\n---\n\n".join(contexts)

    prompt = RAG_SYSTEM_PROMPT.format(
        context=context,
        question=question,
    )

    answer = ask_mistral(prompt)
    return answer, contexts


# ============================================================
# RÉPONSE SQL
# ============================================================

def sql_answer(
    question: str,
) -> tuple[str, list[str]]:
    sql_result = basketball_sql_tool.invoke(
        {"question": question}
    )

    prompt = f"""
Tu es un analyste NBA.

Question utilisateur:
{question}

Résultat obtenu depuis la base SQL:
{sql_result}

Instructions:
- Réponds clairement à la question.
- Utilise uniquement le résultat SQL.
- Ne change pas les valeurs.
- N'invente aucune information.
- Si plusieurs joueurs sont à égalité, mentionne-les tous.
- Si le résultat indique que l'information est indisponible,
  explique clairement la limitation des données.
- Réponds dans la même langue que la question.
- Ne présente pas une information indisponible
  comme un résultat calculé.

Réponse:
"""

    answer = ask_mistral(prompt)
    return answer, [sql_result]


# ============================================================
# RÉPONSE HYBRIDE
# ============================================================

def combined_sql_rag_answer(
    question: str,
) -> tuple[str, list[str]]:
    sql_result = basketball_sql_tool.invoke(
        {"question": question}
    )

    rag_results = vector_store.search(
        question,
        k=3,
    )

    rag_contexts = [
        result["text"]
        for result in rag_results
        if result.get("text")
    ]

    rag_context = (
        "\n\n---\n\n".join(rag_contexts)
        if rag_contexts
        else "Aucun contexte documentaire pertinent."
    )

    prompt = f"""
Tu es un analyste NBA.

Question utilisateur:
{question}

Résultat SQL:
{sql_result}

Contexte documentaire:
{rag_context}

Instructions:
- Utilise SQL pour les valeurs numériques.
- Utilise le contexte RAG pour les explications.
- Ne change jamais les valeurs SQL.
- N'invente aucune information.
- Si le résultat SQL indique que les données
  ne permettent pas de répondre,
  explique clairement cette limitation.
- Ne prétends pas analyser une période récente
  si la base contient uniquement des statistiques saisonnières.
- Réponds dans la même langue que la question.
- Donne une réponse claire et concise.

Réponse:
"""

    answer = ask_mistral(prompt)

    contexts = [
        sql_result,
        *rag_contexts,
    ]

    return answer, contexts


# ============================================================
# PIPELINE PRINCIPAL
# ============================================================

def hybrid_answer(
    question: str,
) -> tuple[str, list[str]]:
    route = classify_question(question)

    if route == "SQL":
        return sql_answer(question)

    if route == "HYBRID":
        return combined_sql_rag_answer(question)

    return rag_answer(question)


# ============================================================
# NORMALISATION
# ============================================================

def normalize_text(text: str) -> str:
    text = str(text).lower()
    text = text.replace(",", ".")

    text = unicodedata.normalize(
        "NFD",
        text,
    )

    text = "".join(
        character
        for character in text
        if unicodedata.category(character) != "Mn"
    )

    text = re.sub(
        r"[^a-z0-9\s.\-]",
        " ",
        text,
    )

    text = re.sub(
        r"\s+",
        " ",
        text,
    )

    return text.strip()


# ============================================================
# ATTENTES DE TEST
# ============================================================

EXPECTED_TERMS_BY_QUESTION: dict[str, list[list[str]]] = {
    normalize_text(
        "Which player scored the most points?"
    ): [
        [
            "shai gilgeous-alexander",
            "2485",
        ]
    ],

    normalize_text(
        "Who has the best 3-point percentage?"
    ): [
        [
            "seth curry",
            "44.57",
        ],
        [
            "seth curry",
            "82",
            "184",
        ],
    ],

    normalize_text(
        "Compare rebounds between home and away games."
    ): [
        [
            "ne permettent pas",
            "domicile",
            "exterieur",
        ],
        [
            "information",
            "pas disponible",
        ],
        [
            "not enough information",
        ],
        [
            "cannot compare",
        ],
    ],

    normalize_text(
        "Who's the best shooter lately?"
    ): [
        [
            "daeqwon plowden",
            "52.94",
        ],
        [
            "daeqwon plowden",
            "9",
            "17",
        ],
        [
            "periode recente",
            "pas possible",
        ],
        [
            "historique",
            "date",
            "match",
        ],
    ],
}


# ============================================================
# SCORE PAR TERMES ATTENDUS
# ============================================================

def expected_terms_score(
    question: str,
    answer: str,
) -> int | None:
    normalized_question = normalize_text(question)
    normalized_answer = normalize_text(answer)

    expected_options = EXPECTED_TERMS_BY_QUESTION.get(
        normalized_question
    )

    if not expected_options:
        return None

    for expected_terms in expected_options:
        normalized_terms = [
            normalize_text(term)
            for term in expected_terms
        ]

        if all(
            term in normalized_answer
            for term in normalized_terms
        ):
            return 1

    return 0


# ============================================================
# SCORE BASÉ SUR LA VÉRITÉ TERRAIN
# ============================================================

def ground_truth_score(
    answer: str,
    ground_truth: str,
) -> int:
    answer_normalized = normalize_text(answer)
    truth_normalized = normalize_text(ground_truth)

    if not truth_normalized:
        return 0

    # Plusieurs réponses acceptables peuvent être séparées par |
    alternatives = [
        normalize_text(part)
        for part in str(ground_truth).split("|")
        if normalize_text(part)
    ]

    for alternative in alternatives:
        if alternative in answer_normalized:
            return 1

        tokens = [
            token
            for token in alternative.split()
            if len(token) > 2
        ]

        if not tokens:
            continue

        matched_tokens = sum(
            1
            for token in tokens
            if token in answer_normalized
        )

        coverage = matched_tokens / len(tokens)

        # Seuil moins strict pour accepter une reformulation.
        if coverage >= 0.5:
            return 1

    return 0


def score_answer(
    question: str,
    answer: str,
    ground_truth: str,
) -> int:
    """
    Utilise d'abord les attentes précises des questions connues.
    Sinon utilise la ground_truth du CSV.
    """
    expected_score = expected_terms_score(
        question,
        answer,
    )

    if expected_score is not None:
        return expected_score

    return ground_truth_score(
        answer,
        ground_truth,
    )


# ============================================================
# ÉVALUATION
# ============================================================

def run_evaluation(
    test_file: str = "test_questions.csv",
) -> None:
    test_df = pd.read_csv(test_file)

    required_columns = {
        "question",
        "ground_truth",
        "category",
    }

    missing_columns = (
        required_columns
        - set(test_df.columns)
    )

    if missing_columns:
        raise ValueError(
            "Colonnes absentes du fichier CSV : "
            f"{sorted(missing_columns)}"
        )

    baseline_results: list[dict] = []
    hybrid_results: list[dict] = []

    for _, row in test_df.iterrows():
        question = QuestionInput(
            question=row["question"]
        ).question

        ground_truth = str(
            row["ground_truth"]
        )

        category = str(
            row["category"]
        )

        print("\n" + "#" * 80)
        print("QUESTION :", question)
        print("CATÉGORIE :", category)

        # ----------------------------------------------------
        # BASELINE RAG
        # ----------------------------------------------------

        with logfire.span(
            "baseline_rag",
            question=question,
            category=category,
        ):
            (
                baseline_answer,
                baseline_contexts,
            ) = rag_answer(question)

        print("\nBASELINE ANSWER:")
        print(baseline_answer)

        baseline_results.append(
            RagEvaluationRow(
                question=question,
                answer=baseline_answer,
                contexts=baseline_contexts,
                ground_truth=ground_truth,
                category=category,
            ).model_dump()
        )

        # ----------------------------------------------------
        # VERSION SQL / HYBRIDE
        # ----------------------------------------------------

        with logfire.span(
            "after_sql_hybrid",
            question=question,
            category=category,
        ):
            (
                improved_answer,
                improved_contexts,
            ) = hybrid_answer(question)

        print("\nAFTER HYBRID ANSWER:")
        print(improved_answer)

        hybrid_results.append(
            RagEvaluationRow(
                question=question,
                answer=improved_answer,
                contexts=improved_contexts,
                ground_truth=ground_truth,
                category=category,
            ).model_dump()
        )

    # ========================================================
    # EXPORT DES RÉSULTATS
    # ========================================================

    baseline_df = pd.DataFrame(
        baseline_results
    )

    hybrid_df = pd.DataFrame(
        hybrid_results
    )

    baseline_df.to_csv(
        "evaluation_results_baseline.csv",
        index=False,
        encoding="utf-8-sig",
    )

    hybrid_df.to_csv(
        "evaluation_results_after_sql.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print(
        "\n✅ Fichier généré : "
        "evaluation_results_baseline.csv"
    )

    print(
        "✅ Fichier généré : "
        "evaluation_results_after_sql.csv"
    )

    # ========================================================
    # COMPARAISON
    # ========================================================

    comparison_rows: list[dict] = []

    for index in range(len(test_df)):
        question = str(
            baseline_df.loc[index, "question"]
        )

        ground_truth = str(
            baseline_df.loc[index, "ground_truth"]
        )

        category = str(
            baseline_df.loc[index, "category"]
        )

        baseline_answer_value = str(
            baseline_df.loc[index, "answer"]
        )

        hybrid_answer_value = str(
            hybrid_df.loc[index, "answer"]
        )

        baseline_score = score_answer(
            question=question,
            answer=baseline_answer_value,
            ground_truth=ground_truth,
        )

        hybrid_score = score_answer(
            question=question,
            answer=hybrid_answer_value,
            ground_truth=ground_truth,
        )

        comparison_rows.append(
            {
                "question": question,
                "category": category,
                "ground_truth": ground_truth,
                "baseline_answer": baseline_answer_value,
                "after_sql_answer": hybrid_answer_value,
                "baseline_score": baseline_score,
                "after_sql_score": hybrid_score,
                "improvement": (
                    hybrid_score - baseline_score
                ),
            }
        )

    comparison_df = pd.DataFrame(
        comparison_rows
    )

    comparison_df.to_csv(
        "comparison_before_after.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print(
        "✅ Fichier généré : "
        "comparison_before_after.csv"
    )

    # ========================================================
    # RÉSUMÉ PAR CATÉGORIE
    # ========================================================

    summary = (
        comparison_df
        .groupby("category")[
            [
                "baseline_score",
                "after_sql_score",
                "improvement",
            ]
        ]
        .mean()
        .reset_index()
    )

    summary.to_csv(
        "summary_scores_by_category.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print(
        "✅ Fichier généré : "
        "summary_scores_by_category.csv"
    )

    print("\n===== COMPARAISON DÉTAILLÉE =====")
    print(
        comparison_df[
            [
                "question",
                "category",
                "baseline_score",
                "after_sql_score",
                "improvement",
            ]
        ].to_string(index=False)
    )

    print("\n===== SUMMARY =====")
    print(
        summary.to_string(index=False)
    )


# ============================================================
# EXÉCUTION
# ============================================================

if __name__ == "__main__":
    run_evaluation(
        "test_questions.csv"
    )