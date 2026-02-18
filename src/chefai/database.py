# src/chefai/database.py
from sqlalchemy import create_engine, Column, Integer, String, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker, Session

# URL del DB utenti (file locale nella root del progetto)
USERS_DB_URL = "sqlite:///./users.db"

# Engine con check_same_thread=False per compatibilità con FastAPI async
engine = create_engine(USERS_DB_URL, connect_args={"check_same_thread": False})

# Session factory per generare sessioni DB
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base per i modelli
Base = declarative_base()

# Modello User (tabella users)
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    tier = Column(String, default="free")  # "free" o "pro"
    request_count = Column(Integer, default=0)  # conteggio totale richieste
    is_active = Column(Boolean, default=True)

# Crea automaticamente il file users.db + tabella users alla PRIMA esecuzione
Base.metadata.create_all(bind=engine)

# Funzione per ottenere una sessione DB (da usare con Depends)
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()