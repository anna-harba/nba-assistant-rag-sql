from sqlalchemy import create_engine, Column, Integer, Float, String, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import declarative_base, relationship

DATABASE_URL = "sqlite:///basketball_stats.db"
Base = declarative_base()

class Player(Base):
    __tablename__ = "players"
    player_id = Column(Integer, primary_key=True, autoincrement=True)
    player_name = Column(String, nullable=False, unique=True)
    team = Column(String)
    position = Column(String)

    stats = relationship("Stat", back_populates="player")
    reports = relationship("Report", back_populates="player")

class Match(Base):
    __tablename__ = "matches"
    match_id = Column(Integer, primary_key=True, autoincrement=True)
    match_date = Column(String, nullable=False)
    opponent = Column(String, nullable=False)
    venue = Column(String)
    competition = Column(String)
    season = Column(String)

    stats = relationship("Stat", back_populates="match")

    __table_args__ = (
        UniqueConstraint("match_date", "opponent", "venue", "competition", "season"),
    )

class Stat(Base):
    __tablename__ = "stats"
    stat_id = Column(Integer, primary_key=True, autoincrement=True)

    player_id = Column(Integer, ForeignKey("players.player_id"), nullable=False)
    match_id = Column(Integer, ForeignKey("matches.match_id"), nullable=False)

    minutes = Column(Float, default=0)
    points = Column(Float, default=0)
    rebounds = Column(Float, default=0)
    assists = Column(Float, default=0)
    steals = Column(Float, default=0)
    blocks = Column(Float, default=0)
    turnovers = Column(Float, default=0)
    fouls = Column(Float, default=0)

    field_goals_made = Column(Float, default=0)
    field_goals_attempted = Column(Float, default=0)
    three_points_made = Column(Float, default=0)
    three_points_attempted = Column(Float, default=0)
    free_throws_made = Column(Float, default=0)
    free_throws_attempted = Column(Float, default=0)

    player = relationship("Player", back_populates="stats")
    match = relationship("Match", back_populates="stats")

class Report(Base):
    __tablename__ = "reports"
    report_id = Column(Integer, primary_key=True, autoincrement=True)
    player_id = Column(Integer, ForeignKey("players.player_id"))
    title = Column(String)
    content = Column(Text)
    source = Column(String)

    player = relationship("Player", back_populates="reports")

def create_database():
    engine = create_engine(DATABASE_URL)
    Base.metadata.create_all(engine)
    print("✅ Modélisation SQLAlchemy créée : tables players, matches, stats, reports")

if __name__ == "__main__":
    create_database()