from __future__ import annotations

import argparse
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from pydantic import BaseModel, Field, ValidationError, field_validator


DB_PATH = Path("basketball_stats.db")
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


# ============================================================
# CORRESPONDANCE ENTRE LES COLONNES EXCEL ET SQLITE
# ============================================================

ALIASES = {
    "player_name": [
        "player",
        "player_name",
        "player name",
        "name",
    ],
    "team": [
        "team",
        "tm",
    ],
    "position": [
        "position",
        "pos",
    ],
    "games_played": [
        "gp",
        "games_played",
        "games played",
    ],
    "points": [
        "pts",
        "points",
    ],
    "rebounds": [
        "reb",
        "trb",
        "rebounds",
        "total_rebounds",
    ],
    "assists": [
        "ast",
        "assists",
    ],
    "minutes": [
        "min",
        "minutes",
        "mp",
    ],
    "field_goals_made": [
        "fg",
        "fgm",
        "field_goals_made",
        "field goals made",
    ],
    "field_goals_attempted": [
        "fga",
        "field_goals_attempted",
        "field goals attempted",
    ],

    # Correction importante :
    # La colonne NBA est souvent appelée 3P et non 3PM.
    "three_points_made": [
        "3p",
        "3pm",
        "fg3m",
        "3pt_made",
        "three_points_made",
        "three pointers made",
        "three point field goals made",
    ],
    "three_points_attempted": [
        "3pa",
        "fg3a",
        "3pt_attempted",
        "three_points_attempted",
        "three pointers attempted",
        "three point field goals attempted",
    ],
    "free_throws_made": [
        "ft",
        "ftm",
        "free_throws_made",
        "free throws made",
    ],
    "free_throws_attempted": [
        "fta",
        "free_throws_attempted",
        "free throws attempted",
    ],
    "steals": [
        "stl",
        "steals",
    ],
    "blocks": [
        "blk",
        "blocks",
    ],
    "turnovers": [
        "tov",
        "turnovers",
    ],
    "fouls": [
        "pf",
        "fouls",
        "personal_fouls",
    ],
}


# ============================================================
# NETTOYAGE DES NOMS DE COLONNES
# ============================================================

def normalize_column_name(column: Any) -> str:
    """
    Transforme par exemple :
    - 'Player Name' en 'player_name'
    - '3P' en '3p'
    - 'Field-Goals Made' en 'field_goals_made'
    """

    text = str(column).strip().lower()

    text = unicodedata.normalize("NFD", text)

    text = "".join(
        character
        for character in text
        if unicodedata.category(character) != "Mn"
    )

    text = text.replace("%", "percentage")

    text = re.sub(
        r"[\s\-/]+",
        "_",
        text,
    )

    text = re.sub(
        r"[^a-z0-9_]",
        "",
        text,
    )

    text = re.sub(
        r"_+",
        "_",
        text,
    )

    return text.strip("_")


def make_unique_columns(columns: list[str]) -> list[str]:
    """Rend les noms de colonnes uniques sans perdre leur position."""
    counts: dict[str, int] = {}
    unique_columns: list[str] = []

    for index, column in enumerate(columns):
        base_name = column or f"unnamed_{index}"
        count = counts.get(base_name, 0)
        counts[base_name] = count + 1

        unique_columns.append(
            base_name if count == 0 else f"{base_name}_{count}"
        )

    return unique_columns


def clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Nettoie les colonnes Excel et les associe aux noms SQLite.

    Le fichier NBA fourni contient une anomalie : l'en-tête de la
    colonne 3P peut être lu comme une valeur numérique (ex. 150000).
    Dans ce cas, on récupère cette colonne grâce à sa position :
    elle se trouve immédiatement avant 3PA.
    """

    raw_columns = list(df.columns)
    normalized_columns = make_unique_columns(
        [normalize_column_name(column) for column in raw_columns]
    )
    df.columns = normalized_columns

    print("\n===== EN-TÊTES EXCEL BRUTS =====")
    for index, (raw, normalized) in enumerate(
        zip(raw_columns, normalized_columns)
    ):
        print(f"{index:02d} | {raw!r} -> {normalized!r}")

    rename_mapping: dict[str, str] = {}

    for canonical_name, possible_names in ALIASES.items():
        normalized_aliases = {
            normalize_column_name(alias)
            for alias in possible_names
        }

        for existing_column in df.columns:
            if existing_column in normalized_aliases:
                rename_mapping[existing_column] = canonical_name
                break

    df = df.rename(columns=rename_mapping)

    # Correction robuste du fichier regular NBA.xlsx :
    # l'ordre observé est FG%, 3P, 3PA, 3P%.
    if (
        "three_points_made" not in df.columns
        and "three_points_attempted" in df.columns
    ):
        attempted_position = list(df.columns).index(
            "three_points_attempted"
        )

        if attempted_position > 0:
            candidate = df.columns[attempted_position - 1]

            protected_columns = set(ALIASES.keys())

            if candidate not in protected_columns:
                print(
                    "\n⚠️ En-tête 3P anormal détecté : "
                    f"{candidate!r}. Cette colonne est récupérée "
                    "comme three_points_made car elle précède 3PA."
                )
                df = df.rename(
                    columns={candidate: "three_points_made"}
                )

    print("\n===== COLONNES APRÈS NETTOYAGE =====")
    for column in df.columns:
        print(f"- {column}")

    print("\n===== COLONNES RECONNUES =====")
    for canonical_name in ALIASES:
        if canonical_name in df.columns:
            print(f"✅ {canonical_name}")
        else:
            print(f"⚠️ {canonical_name} non trouvée")

    return df


# ============================================================
# NETTOYAGE DES VALEURS
# ============================================================

def none_if_nan(value: Any) -> Any:
    if pd.isna(value):
        return None

    return value


def clean_text(value: Any) -> Optional[str]:
    if value is None or pd.isna(value):
        return None

    text = str(value).strip()

    if not text:
        return None

    return text


def clean_numeric(
    value: Any,
    default: float = 0.0,
) -> float:
    """
    Convertit une valeur Excel en nombre.

    Gère notamment :
    - les nombres normaux ;
    - les virgules décimales ;
    - les chaînes vides ;
    - les valeurs NaN ;
    - les pourcentages.
    """

    if value is None or pd.isna(value):
        return default

    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()

    if not text:
        return default

    text = text.replace("\u00a0", "")
    text = text.replace(" ", "")
    text = text.replace(",", ".")

    is_percentage = text.endswith("%")

    if is_percentage:
        text = text.rstrip("%")

    try:
        numeric_value = float(text)

        if is_percentage:
            numeric_value = numeric_value / 100.0

        return numeric_value

    except (TypeError, ValueError):
        print(
            f"⚠️ Valeur numérique non reconnue : {value!r}. "
            f"Valeur remplacée par {default}."
        )

        return default


# ============================================================
# VALIDATION PYDANTIC
# ============================================================

class PlayerRow(BaseModel):
    player_name: str = Field(min_length=1)
    team: Optional[str] = None
    position: Optional[str] = None

    @field_validator("player_name", mode="before")
    @classmethod
    def strip_name(cls, value: Any) -> str:
        if value is None or pd.isna(value):
            raise ValueError(
                "Le nom du joueur est obligatoire."
            )

        name = str(value).strip()

        if not name:
            raise ValueError(
                "Le nom du joueur est vide."
            )

        return name

    @field_validator(
        "team",
        "position",
        mode="before",
    )
    @classmethod
    def strip_optional_text(
        cls,
        value: Any,
    ) -> Optional[str]:
        return clean_text(value)


class StatRow(BaseModel):
    games_played: float = Field(
        default=0,
        ge=0,
    )
    minutes: float = Field(
        default=0,
        ge=0,
    )
    points: float = Field(
        default=0,
        ge=0,
    )
    rebounds: float = Field(
        default=0,
        ge=0,
    )
    assists: float = Field(
        default=0,
        ge=0,
    )
    steals: float = Field(
        default=0,
        ge=0,
    )
    blocks: float = Field(
        default=0,
        ge=0,
    )
    turnovers: float = Field(
        default=0,
        ge=0,
    )
    fouls: float = Field(
        default=0,
        ge=0,
    )
    field_goals_made: float = Field(
        default=0,
        ge=0,
    )
    field_goals_attempted: float = Field(
        default=0,
        ge=0,
    )
    three_points_made: float = Field(
        default=0,
        ge=0,
    )
    three_points_attempted: float = Field(
        default=0,
        ge=0,
    )
    free_throws_made: float = Field(
        default=0,
        ge=0,
    )
    free_throws_attempted: float = Field(
        default=0,
        ge=0,
    )

    @field_validator("*", mode="before")
    @classmethod
    def convert_numeric_value(
        cls,
        value: Any,
    ) -> float:
        return clean_numeric(value)


# ============================================================
# INITIALISATION SQLITE
# ============================================================

def init_db(
    conn: sqlite3.Connection,
) -> None:
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(
            f"Fichier schema.sql introuvable : "
            f"{SCHEMA_PATH}"
        )

    schema = SCHEMA_PATH.read_text(
        encoding="utf-8"
    )

    conn.executescript(schema)
    conn.commit()


# ============================================================
# INSERTION DU JOUEUR
# ============================================================

def get_or_create_player(
    conn: sqlite3.Connection,
    row: PlayerRow,
) -> int:
    conn.execute(
        """
        INSERT OR IGNORE INTO players(
            player_name,
            team,
            position
        )
        VALUES (?, ?, ?)
        """,
        (
            row.player_name,
            row.team,
            row.position,
        ),
    )

    conn.execute(
        """
        UPDATE players
        SET team = COALESCE(?, team),
            position = COALESCE(?, position)
        WHERE player_name = ?
        """,
        (
            row.team,
            row.position,
            row.player_name,
        ),
    )

    result = conn.execute(
        """
        SELECT player_id
        FROM players
        WHERE player_name = ?
        """,
        (row.player_name,),
    ).fetchone()

    if result is None:
        raise RuntimeError(
            f"Impossible de récupérer le joueur : "
            f"{row.player_name}"
        )

    return int(result[0])


# ============================================================
# CRÉATION DE LA LIGNE SAISON
# ============================================================

def get_or_create_season_match(
    conn: sqlite3.Connection,
) -> int:
    season_values = (
        "2024-2025",
        "ALL",
        "neutral",
        "NBA Regular Season",
        "2024-2025",
    )

    conn.execute(
        """
        INSERT OR IGNORE INTO matches(
            match_date,
            opponent,
            venue,
            competition,
            season
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        season_values,
    )

    result = conn.execute(
        """
        SELECT match_id
        FROM matches
        WHERE match_date = ?
          AND opponent = ?
          AND venue = ?
          AND competition = ?
          AND season = ?
        """,
        season_values,
    ).fetchone()

    if result is None:
        raise RuntimeError(
            "Impossible de récupérer la saison."
        )

    return int(result[0])


# ============================================================
# VÉRIFICATION DES COLONNES IMPORTANTES
# ============================================================

def validate_required_columns(
    df: pd.DataFrame,
) -> None:
    required_columns = [
        "player_name",
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            "Colonnes obligatoires absentes : "
            f"{missing_columns}"
        )

    shooting_columns = [
        "three_points_made",
        "three_points_attempted",
    ]

    missing_shooting_columns = [
        column
        for column in shooting_columns
        if column not in df.columns
    ]

    if missing_shooting_columns:
        raise ValueError(
            "Colonnes de tirs à trois points absentes après nettoyage : "
            f"{missing_shooting_columns}. L'import est arrêté pour éviter "
            "d'insérer silencieusement des zéros incorrects."
        )


# ============================================================
# INGESTION DU FICHIER EXCEL
# ============================================================

def ingest_excel(
    path: Path,
    conn: sqlite3.Connection,
) -> int:
    inserted = 0
    rejected = 0

    print("\n" + "=" * 70)
    print(f"Lecture du fichier Excel : {path}")
    print("=" * 70)

    try:
        df = pd.read_excel(
            path,
            engine="openpyxl",
            sheet_name="Données NBA",
            header=None,
        )

    except ValueError:
        print(
            "⚠️ La feuille 'Données NBA' "
            "n'a pas été trouvée."
        )

        print(
            "Lecture de la première feuille Excel."
        )

        df = pd.read_excel(
            path,
            engine="openpyxl",
            sheet_name=0,
            header=None,
        )

    if len(df) < 3:
        raise ValueError(
            f"Le fichier Excel {path} "
            "ne contient pas assez de lignes."
        )

    # La deuxième ligne du fichier contient les en-têtes.
    df.columns = df.iloc[1]
    df = df.iloc[2:].copy()

    df = clean_columns(df)
    df = df.dropna(how="all")

    validate_required_columns(df)

    df = df.dropna(
        subset=["player_name"]
    )

    match_id = get_or_create_season_match(
        conn
    )

    stat_fields = list(
        StatRow.model_fields.keys()
    )

    print(
        f"\nNombre de lignes à traiter : {len(df)}"
    )

    for row_index, raw_row in df.iterrows():
        data = {
            key: none_if_nan(value)
            for key, value
            in raw_row.to_dict().items()
        }

        try:
            player = PlayerRow(
                player_name=data.get(
                    "player_name"
                ),
                team=data.get("team"),
                position=data.get("position"),
            )

            stat_values = {
                field_name: clean_numeric(
                    data.get(field_name)
                )
                for field_name in stat_fields
            }

            stat = StatRow(
                **stat_values
            )

            player_id = get_or_create_player(
                conn,
                player,
            )

            placeholders = ",".join(
                ["?"] * len(stat_fields)
            )

            stat_columns = ",".join(
                stat_fields
            )

            conn.execute(
                f"""
                INSERT OR REPLACE INTO stats(
                    player_id,
                    match_id,
                    {stat_columns}
                )
                VALUES (
                    ?,
                    ?,
                    {placeholders}
                )
                """,
                (
                    player_id,
                    match_id,
                    *[
                        getattr(stat, field_name)
                        for field_name in stat_fields
                    ],
                ),
            )

            inserted += 1

        except ValidationError as error:
            rejected += 1

            print(
                f"\n❌ Ligne Excel rejetée "
                f"{row_index + 1}:"
            )

            print(error)

        except Exception as error:
            rejected += 1

            print(
                f"\n❌ Erreur ligne "
                f"{row_index + 1}: {error}"
            )

    conn.commit()

    print(
        f"\n✅ Lignes insérées : {inserted}"
    )

    print(
        f"❌ Lignes rejetées : {rejected}"
    )

    return inserted


# ============================================================
# CONTRÔLE DES DONNÉES INSÉRÉES
# ============================================================

def verify_ingestion(
    conn: sqlite3.Connection,
) -> None:
    print("\n" + "=" * 70)
    print("VÉRIFICATION DE LA BASE")
    print("=" * 70)

    summary = conn.execute(
        """
        SELECT
            COUNT(*) AS total_rows,
            SUM(
                CASE
                    WHEN three_points_made > 0
                    THEN 1
                    ELSE 0
                END
            ) AS players_with_three_points,
            MIN(three_points_made),
            MAX(three_points_made),
            MIN(three_points_attempted),
            MAX(three_points_attempted)
        FROM stats
        """
    ).fetchone()

    print(
        "Statistiques générales :",
        summary,
    )

    print(
        "\nTop 10 des pourcentages à trois points :"
    )

    rows = conn.execute(
        """
        SELECT
            p.player_name,
            p.team,
            s.three_points_made,
            s.three_points_attempted,
            ROUND(
                100.0 * s.three_points_made /
                NULLIF(
                    s.three_points_attempted,
                    0
                ),
                2
            ) AS percentage
        FROM stats AS s
        JOIN players AS p
            ON p.player_id = s.player_id
        WHERE s.three_points_attempted >= 100
        ORDER BY percentage DESC
        LIMIT 10
        """
    ).fetchall()

    for row in rows:
        print(row)

    if summary is not None:
        positive_players = summary[1] or 0

        if positive_players == 0:
            print(
                "\n❌ ATTENTION : toutes les valeurs "
                "three_points_made sont encore égales à 0."
            )

            print(
                "Vérifie le nom exact de la colonne "
                "dans le fichier Excel."
            )

        else:
            print(
                "\n✅ La colonne three_points_made "
                "contient maintenant des valeurs."
            )


# ============================================================
# PROGRAMME PRINCIPAL
# ============================================================

def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Importation des statistiques NBA "
            "depuis Excel vers SQLite."
        )
    )

    parser.add_argument(
        "--excel-dir",
        default="inputs",
        help=(
            "Dossier contenant les fichiers Excel."
        ),
    )

    parser.add_argument(
        "--db",
        default=str(DB_PATH),
        help=(
            "Chemin de la base SQLite."
        ),
    )

    parser.add_argument(
        "--reset",
        action="store_true",
        help=(
            "Supprime l'ancienne base avant "
            "de relancer l'importation."
        ),
    )

    args = parser.parse_args()

    db_path = Path(args.db)

    if args.reset and db_path.exists():
        db_path.unlink()

        print(
            f"🗑️ Ancienne base supprimée : "
            f"{db_path}"
        )

    excel_directory = Path(
        args.excel_dir
    )

    if not excel_directory.exists():
        raise FileNotFoundError(
            f"Dossier Excel introuvable : "
            f"{excel_directory}"
        )

    excel_paths = sorted(
        list(
            excel_directory.glob("*.xlsx")
        )
        + list(
            excel_directory.glob("*.xls")
        )
    )

    excel_paths = [
        path
        for path in excel_paths
        if not path.name.startswith("~$")
    ]

    if not excel_paths:
        raise FileNotFoundError(
            "Aucun fichier Excel trouvé dans "
            f"le dossier {excel_directory}."
        )

    conn = sqlite3.connect(
        db_path
    )

    try:
        init_db(conn)

        total = 0

        for path in excel_paths:
            total += ingest_excel(
                path,
                conn,
            )

        verify_ingestion(conn)

    finally:
        conn.close()

    print(
        f"\n✅ Ingestion terminée : "
        f"{total} lignes insérées "
        f"dans {db_path}"
    )


if __name__ == "__main__":
    main()