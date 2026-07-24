from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_mistralai import ChatMistralAI


# ============================================================
# CONFIGURATION
# ============================================================

load_dotenv()

DB_PATH = Path(
    os.getenv("P10_DB_PATH", "basketball_stats.db")
)

SQL_MODEL = os.getenv(
    "P10_SQL_MODEL",
    "mistral-small-latest",
)


# ============================================================
# SÉCURITÉ ET NETTOYAGE SQL
# ============================================================

FORBIDDEN_SQL_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "CREATE",
    "REPLACE",
    "TRUNCATE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
}


def clean_sql(raw_sql: str) -> str:
    """
    Nettoie la réponse du LLM et conserve uniquement la requête SQL.
    """
    sql = raw_sql.strip()

    sql = re.sub(
        r"^```(?:sql)?\s*",
        "",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(r"\s*```$", "", sql)

    match = re.search(
        r"\b(SELECT|WITH)\b[\s\S]*",
        sql,
        flags=re.IGNORECASE,
    )
    if match:
        sql = match.group(0).strip()

    # Une seule instruction SQL est autorisée.
    if ";" in sql:
        sql = sql.split(";", 1)[0].strip()

    return sql + ";"


def validate_read_only_sql(sql: str) -> None:
    """
    Vérifie que la requête est uniquement une lecture SELECT/WITH.
    """
    normalized = re.sub(
        r"\s+",
        " ",
        sql.strip(),
    ).upper()

    if not normalized.startswith(("SELECT ", "WITH ")):
        raise ValueError(
            "Seules les requêtes SELECT ou WITH sont autorisées."
        )

    for keyword in FORBIDDEN_SQL_KEYWORDS:
        if re.search(rf"\b{keyword}\b", normalized):
            raise ValueError(
                f"Mot-clé SQL interdit détecté : {keyword}"
            )


# ============================================================
# CONNEXION ET SCHÉMA
# ============================================================

def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Base SQLite introuvable : {DB_PATH.resolve()}"
        )

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def get_schema() -> str:
    """
    Retourne le schéma réel de la base SQLite.
    """
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT name, sql
            FROM sqlite_master
            WHERE type IN ('table', 'view')
              AND name NOT LIKE 'sqlite_%'
            ORDER BY type, name;
            """
        ).fetchall()

    if not rows:
        return "Aucune table ou vue trouvée."

    schema_parts: list[str] = []

    for row in rows:
        schema_parts.append(
            f"-- {row['name']}\n{row['sql']}"
        )

    return "\n\n".join(schema_parts)


def execute_sql(sql: str) -> list[dict[str, Any]]:
    """
    Exécute une requête SQL en lecture seule.
    """
    sql = clean_sql(sql)
    validate_read_only_sql(sql)

    with get_connection() as connection:
        cursor = connection.execute(sql)
        rows = cursor.fetchall()

    return [dict(row) for row in rows]


def format_sql_result(
    rows: list[dict[str, Any]],
    max_rows: int = 50,
) -> str:
    """
    Formate le résultat SQL pour le rendre lisible par le LLM.
    """
    if not rows:
        return "Aucun résultat."

    displayed_rows = rows[:max_rows]

    lines = [
        " | ".join(
            f"{key}={value}"
            for key, value in row.items()
        )
        for row in displayed_rows
    ]

    if len(rows) > max_rows:
        lines.append(
            f"... {len(rows) - max_rows} ligne(s) supplémentaire(s)."
        )

    return "\n".join(lines)


# ============================================================
# FEW-SHOT
# ============================================================

FEW_SHOT = """
Exemple 1
Question : Quel joueur a marqué le plus de points ?
SQL :
SELECT
    p.player_name,
    p.team,
    s.points
FROM stats AS s
JOIN players AS p
    ON p.player_id = s.player_id
ORDER BY s.points DESC
LIMIT 1;

Exemple 2
Question : Qui a le meilleur pourcentage à trois points ?
SQL :
SELECT
    p.player_name,
    p.team,
    s.three_points_made,
    s.three_points_attempted,
    ROUND(
        100.0 * s.three_points_made /
        NULLIF(s.three_points_attempted, 0),
        2
    ) AS three_point_percentage
FROM stats AS s
JOIN players AS p
    ON p.player_id = s.player_id
WHERE s.three_points_attempted >= 100
ORDER BY three_point_percentage DESC
LIMIT 1;

Exemple 3
Question : Quels sont les 5 meilleurs rebondeurs ?
SQL :
SELECT
    p.player_name,
    p.team,
    s.rebounds
FROM stats AS s
JOIN players AS p
    ON p.player_id = s.player_id
ORDER BY s.rebounds DESC
LIMIT 5;

Exemple 4
Question : Combien de joueurs sont dans la base ?
SQL :
SELECT COUNT(*) AS player_count
FROM players;

Exemple 5
Question : Quelle équipe a marqué le plus de points au total ?
SQL :
SELECT
    p.team,
    SUM(s.points) AS total_points
FROM stats AS s
JOIN players AS p
    ON p.player_id = s.player_id
GROUP BY p.team
ORDER BY total_points DESC
LIMIT 1;
"""


# ============================================================
# TOOLS LANGCHAIN
# ============================================================

@tool("get_database_schema")
def get_database_schema(_: str = "") -> str:
    """
    Retourne le schéma de la base SQLite de basketball.
    """
    return get_schema()


@tool("generate_sql_query")
def generate_sql_query(question: str) -> str:
    """
    Génère une requête SQL SELECT à partir d'une question utilisateur.
    """
    if not question or not question.strip():
        raise ValueError("La question ne peut pas être vide.")

    schema = get_schema()

    prompt = f"""
Tu es un expert SQLite spécialisé dans les statistiques NBA.

Ta mission :
- générer UNE requête SQL répondant à la question ;
- utiliser uniquement les tables et colonnes du schéma réel ;
- utiliser uniquement SELECT ou WITH ;
- ne jamais modifier la base ;
- retourner uniquement la requête SQL ;
- ajouter LIMIT 20 pour une liste si aucun nombre n'est demandé ;
- calculer le pourcentage à trois points avec :
  100.0 * three_points_made / NULLIF(three_points_attempted, 0) ;
- pour le meilleur pourcentage à trois points, exiger au moins
  100 tentatives, sauf indication contraire.

Schéma réel :
{schema}

{FEW_SHOT}

Question utilisateur :
{question}

SQL :
"""

    llm = ChatMistralAI(
        model=SQL_MODEL,
        temperature=0,
    )

    response = llm.invoke(prompt)
    sql = clean_sql(str(response.content))
    validate_read_only_sql(sql)

    return sql


@tool("execute_sql_query")
def execute_sql_query(sql: str) -> str:
    """
    Exécute une requête SQL SELECT sur la base SQLite.
    """
    rows = execute_sql(sql)
    return format_sql_result(rows)


@tool("basketball_sql_tool")
def basketball_sql_tool(question: str) -> str:
    """
    Pipeline SQL complet : génère et exécute une requête SQL NBA.
    """
    sql = generate_sql_query.invoke(
        {"question": question}
    )

    result = execute_sql_query.invoke(
        {"sql": sql}
    )

    return (
        f"Requête SQL utilisée :\n{sql}\n\n"
        f"Résultat SQL :\n{result}"
    )


# Liste pratique pour un agent LangChain.
SQL_TOOLS = [
    get_database_schema,
    generate_sql_query,
    execute_sql_query,
    basketball_sql_tool,
]


# ============================================================
# TESTS
# ============================================================

def run_tests() -> None:
    questions = [
        "Quel joueur a marqué le plus de points ?",
        "Qui a le meilleur pourcentage à trois points ?",
        "Quels sont les 5 meilleurs rebondeurs ?",
        "Combien de joueurs sont dans la base ?",
        "Quelle équipe a marqué le plus de points au total ?",
    ]

    for question in questions:
        print("\n" + "=" * 70)
        print(f"QUESTION : {question}")
        print("=" * 70)

        try:
            answer = basketball_sql_tool.invoke(
                {"question": question}
            )
            print(answer)

        except Exception as error:
            print(
                f"❌ Erreur : {type(error).__name__}: {error}"
            )


if __name__ == "__main__":
    run_tests()