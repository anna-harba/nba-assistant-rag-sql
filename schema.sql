DROP TABLE IF EXISTS reports;
DROP TABLE IF EXISTS stats;
DROP TABLE IF EXISTS matches;
DROP TABLE IF EXISTS players;

CREATE TABLE players (
    player_id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_name TEXT NOT NULL UNIQUE,
    team TEXT,
    position TEXT
);

CREATE TABLE matches (
    match_id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_date TEXT NOT NULL,
    opponent TEXT NOT NULL,
    venue TEXT,
    competition TEXT,
    season TEXT,
    UNIQUE(match_date, opponent, venue, competition, season)
);

CREATE TABLE stats (
    stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL,
    match_id INTEGER NOT NULL,

    games_played REAL DEFAULT 0,
    minutes REAL DEFAULT 0,
    points REAL DEFAULT 0,
    rebounds REAL DEFAULT 0,
    assists REAL DEFAULT 0,
    steals REAL DEFAULT 0,
    blocks REAL DEFAULT 0,
    turnovers REAL DEFAULT 0,
    fouls REAL DEFAULT 0,

    field_goals_made REAL DEFAULT 0,
    field_goals_attempted REAL DEFAULT 0,
    three_points_made REAL DEFAULT 0,
    three_points_attempted REAL DEFAULT 0,
    free_throws_made REAL DEFAULT 0,
    free_throws_attempted REAL DEFAULT 0,

    FOREIGN KEY (player_id) REFERENCES players(player_id),
    FOREIGN KEY (match_id) REFERENCES matches(match_id),
    UNIQUE(player_id, match_id)
);

CREATE TABLE reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER,
    title TEXT,
    content TEXT,
    source TEXT,
    FOREIGN KEY (player_id) REFERENCES players(player_id)
);