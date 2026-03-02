"""
config/db.py
────────────
Motor SQLAlchemy async + variable main_loop para sincronizar
el scheduler con el event loop de Quart.
"""
import asyncio
import os

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
# Ejemplo: postgresql+asyncpg://user:password@localhost:5432/gonet_db

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,   # detecta conexiones muertas automáticamente
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,
)

Base = declarative_base()

# ── Este valor se asigna en app.py → startup() ──────────────────────────────
# APScheduler corre en hilos separados; debe despachar corrutinas
# al loop principal de Quart, no crear loops nuevos con asyncio.run().
main_loop: asyncio.AbstractEventLoop = None


async def init_db():
    """Crea las tablas si no existen."""
    # Importamos aquí para evitar imports circulares al arrancar
    from models.usuario import UsuarioRed          # noqa: F401
    from models.calificaciones import CalificacionesRed  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
