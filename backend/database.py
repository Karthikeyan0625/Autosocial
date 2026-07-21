# ═══════════════════════════════════════════════════════════════
# backend/database.py — Database connection
# ═══════════════════════════════════════════════════════════════

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from backend.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass

# FIX: get_db() is intentionally NOT defined here.
# The single, canonical get_db() with proper commit/rollback lives
# in backend/dependencies.py.  All routers must import from there.
# Having two separate get_db() definitions caused missed commits in
# auth routes that imported from this module.