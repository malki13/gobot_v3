# """
# cron_update.py
# ──────────────
# Tareas programadas:
#  - Cada N minutos : detecta usuarios con canal humano inactivo,
#    les envía aviso y cierra su sesión.
#  - Cada 1.5 min   : mismo proceso para usuarios con canal IA activo.

# FIX CRÍTICO:
#   Los jobs de APScheduler corren en hilos separados.
#   NO se puede usar asyncio.run() porque el engine de SQLAlchemy
#   ya está ligado al loop de Quart.  Se usa run_coroutine_threadsafe()
#   para despachar la corrutina al loop correcto.
# """
# import asyncio
# import logging
# import os
# import random
# from datetime import datetime, timedelta

# import pytz
# from apscheduler.schedulers.background import BackgroundScheduler
# from dotenv import load_dotenv
# from sqlalchemy import select, update, or_

# import config.db as db_config
# from config.db import AsyncSessionLocal
# from functions.odoo_message import send_message_odoo
# from functions.send_messenger import send_facebook_message
# from functions.send_whatsapp import send_whatsapp_message
# from models.usuario import UsuarioRed
# from models.crud_usuario import sync_pending_to_db

# load_dotenv()
# logger = logging.getLogger(__name__)
# zona_ecuador = pytz.timezone("America/Guayaquil")

# AVISO_CIERRE = (
#     "Si no tiene más requerimientos el canal de comunicación se va a proceder a cerrar, "
#     "gracias por comunicarte con nuestro canal de asistencia, "
#     "cualquier duda no dudes en comunicarte con nosotros."
# )


# # ─── Helpers ─────────────────────────────────────────────────────────────────

# async def _get_inactive_users(minutes: int, solo_ia: bool = False):
#     """Retorna usuarios inactivos desde hace `minutes` minutos. BD primero, cache como fallback."""
#     limite = datetime.now(zona_ecuador) - timedelta(minutes=minutes)
#     try:
#         async with AsyncSessionLocal() as db:
#             if solo_ia:
#                 stmt = select(
#                     UsuarioRed.recipient,
#                     UsuarioRed.red,
#                     UsuarioRed.identificacion,
#                     UsuarioRed.internal_user,
#                     UsuarioRed.channel_id,
#                     UsuarioRed.grupo,
#                 ).where(
#                     UsuarioRed.active_date <= limite,
#                     UsuarioRed.activo_ia == True,
#                     UsuarioRed.bot == "gonet",
#                 )
#             else:
#                 stmt = select(
#                     UsuarioRed.recipient,
#                     UsuarioRed.red,
#                     UsuarioRed.identificacion,
#                     UsuarioRed.internal_user,
#                     UsuarioRed.channel_id,
#                     UsuarioRed.grupo,
#                 ).where(
#                     UsuarioRed.active_date <= limite,
#                     or_(UsuarioRed.activo == True, UsuarioRed.activo_ia == True),
#                     UsuarioRed.bot == "gonet",
#                     UsuarioRed.valido == True,
#                 )
#             result = await db.execute(stmt)
#             return result.all()
#     except Exception as e:
#         logger.warning("_get_inactive_users: BD no disponible, usando cache. %s", e)
#         # Fallback: escanear cache en memoria
#         from functions import user_cache
#         ahora = datetime.now(zona_ecuador)
#         inactivos = []
#         for entry in user_cache._cache.values():
#             ts = entry.get("_ts", 0)
#             last_active = datetime.fromtimestamp(ts, tz=zona_ecuador)
#             inactivo = (ahora - last_active) >= timedelta(minutes=minutes)
#             if not inactivo:
#                 continue
#             if solo_ia and not entry.get("activo_ia"):
#                 continue
#             if not solo_ia and not (entry.get("activo") or entry.get("activo_ia")):
#                 continue
#             inactivos.append((
#                 entry.get("recipient"),
#                 entry.get("red"),
#                 entry.get("identificacion"),
#                 entry.get("internal_user"),
#                 entry.get("channel_id"),
#                 entry.get("grupo"),
#             ))
#         return inactivos


# async def _close_inactive_users(minutes: int, solo_ia: bool = False):
#     """Cierra sesiones de usuarios inactivos. BD primero, cache como fallback."""
#     limite = datetime.now(zona_ecuador) - timedelta(minutes=minutes)
#     try:
#         async with AsyncSessionLocal() as db:
#             where_clause = (
#                 [
#                     UsuarioRed.active_date <= limite,
#                     UsuarioRed.bot == "gonet",
#                     UsuarioRed.activo_ia == True,
#                 ]
#                 if solo_ia
#                 else [
#                     UsuarioRed.active_date <= limite,
#                     UsuarioRed.bot == "gonet",
#                     UsuarioRed.valido == True,
#                 ]
#             )
#             await db.execute(
#                 update(UsuarioRed)
#                 .where(*where_clause)
#                 .values(
#                     activo=False,
#                     activo_ia=False,
#                     session_id=str(random.randint(0, 100000)),
#                     internal_user=None,
#                     channel_id=None,
#                     menu_id="1",
#                 )
#             )
#             await db.commit()
#     except Exception as e:
#         logger.warning("_close_inactive_users: BD no disponible, cerrando en cache. %s", e)
#         # Fallback: limpiar en cache los mismos usuarios que detectamos inactivos
#         from functions import user_cache
#         ahora = datetime.now(zona_ecuador)
#         for entry in list(user_cache._cache.values()):
#             ts = entry.get("_ts", 0)
#             last_active = datetime.fromtimestamp(ts, tz=zona_ecuador)
#             if (ahora - last_active) < timedelta(minutes=minutes):
#                 continue
#             if solo_ia and not entry.get("activo_ia"):
#                 continue
#             if not solo_ia and not (entry.get("activo") or entry.get("activo_ia")):
#                 continue
#             user_cache.upsert(
#                 entry["recipient"], entry["red"],
#                 pending=True,
#                 activo=False, activo_ia=False,
#                 internal_user=None, channel_id=None, menu_id="1",
#                 session_id=str(random.randint(0, 100000)),
#             )


# # ─── Tarea: canal humano inactivo ─────────────────────────────────────────────

# async def _send_inactivity_warnings():
#     minutes = int(os.getenv("TIME_INACTIVE_CHAT", "30"))
#     users = await _get_inactive_users(minutes, solo_ia=False)
#     await _close_inactive_users(minutes, solo_ia=False)

#     for user in users:
#         recipient, red, cedula, internal_user, channel_id, grupo = user
#         try:
#             if red == "whatsapp":
#                 await send_whatsapp_message(recipient, AVISO_CIERRE, 0, "en_US")
#             elif red == "messenger":
#                 await send_facebook_message(recipient, AVISO_CIERRE, 0)
#         except Exception as e:
#             logger.error("Aviso cierre canal error recipient=%s: %s", recipient, e)

#         try:
#             await send_message_odoo(
#                 recipient,
#                 "El canal del usuario se ha cerrado",
#                 cedula, red, internal_user, channel_id, grupo, "texto",
#             )
#         except Exception as e:
#             logger.error("Odoo cierre canal error recipient=%s: %s", recipient, e)


# def _run_inactivity_warnings():
#     """
#     Wrapper síncrono para APScheduler.
#     Despacha la corrutina al loop de Quart en lugar de crear uno nuevo.
#     """
#     loop = db_config.main_loop
#     if loop and loop.is_running():
#         future = asyncio.run_coroutine_threadsafe(_send_inactivity_warnings(), loop)
#         try:
#             future.result(timeout=60)
#         except Exception as e:
#             logger.error("_run_inactivity_warnings error: %s", e)
#     else:
#         # Fallback: si el loop aún no se asignó (p.ej. primeros segundos)
#         logger.warning("main_loop no disponible aún, saltando inactivity_warnings")


# # ─── Tarea: canal IA inactivo ────────────────────────────────────────────────

# async def _send_ia_inactivity_warnings():
#     minutes = int(os.getenv("TIME_INACTIVE_CHAT_IA", "30"))
#     users = await _get_inactive_users(minutes, solo_ia=True)
#     await _close_inactive_users(minutes, solo_ia=True)

#     for user in users:
#         recipient, red = user[0], user[1]
#         try:
#             if red == "whatsapp":
#                 await send_whatsapp_message(recipient, AVISO_CIERRE, 0, "en_US")
#             elif red == "messenger":
#                 await send_facebook_message(recipient, AVISO_CIERRE, 0)
#         except Exception as e:
#             logger.error("Aviso cierre IA error recipient=%s: %s", recipient, e)


# def _run_ia_inactivity_warnings():
#     """
#     Wrapper síncrono para APScheduler.
#     Despacha la corrutina al loop de Quart en lugar de crear uno nuevo.
#     """
#     loop = db_config.main_loop
#     if loop and loop.is_running():
#         future = asyncio.run_coroutine_threadsafe(_send_ia_inactivity_warnings(), loop)
#         try:
#             future.result(timeout=60)
#         except Exception as e:
#             logger.error("_run_ia_inactivity_warnings error: %s", e)
#     else:
#         logger.warning("main_loop no disponible aún, saltando ia_inactivity_warnings")


# # ─── Tarea: sincronizar cache → BD ───────────────────────────────────────────

# async def _sync_cache():
#     """Intenta volcar el cache pendiente a la BD cuando vuelve la conexión."""
#     try:
#         await sync_pending_to_db()
#     except Exception as e:
#         logger.warning("_sync_cache error: %s", e)


# def _run_sync_cache():
#     loop = db_config.main_loop
#     if loop and loop.is_running():
#         future = asyncio.run_coroutine_threadsafe(_sync_cache(), loop)
#         try:
#             future.result(timeout=30)
#         except Exception as e:
#             logger.error("_run_sync_cache error: %s", e)
#     else:
#         logger.warning("main_loop no disponible aún, saltando sync_cache")


# # ─── Scheduler ───────────────────────────────────────────────────────────────

# scheduler = BackgroundScheduler(timezone=zona_ecuador)

# send_minutes = int(os.getenv("SEND_INACTIVE_CHAT", "1"))

# scheduler.add_job(
#     func=_run_inactivity_warnings,
#     trigger="interval",
#     minutes=send_minutes,
#     id="inactivity_human",
#     max_instances=1,
#     misfire_grace_time=30,
# )

# scheduler.add_job(
#     func=_run_ia_inactivity_warnings,
#     trigger="interval",
#     minutes=1,
#     id="inactivity_ia",
#     max_instances=1,
#     misfire_grace_time=30,
# )

# # Sincroniza cache → BD cada 30 segundos cuando la BD vuelve a estar disponible
# scheduler.add_job(
#     func=_run_sync_cache,
#     trigger="interval",
#     seconds=30,
#     id="sync_cache",
#     max_instances=1,
#     misfire_grace_time=10,
# )

# scheduler.start()
# logger.info("Cron scheduler iniciado.")


"""
cron_update.py
──────────────
Tareas programadas con fallback a cache cuando la BD está caída.
"""
import asyncio
import logging
import os
import random
from datetime import datetime, timedelta

import pytz
from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from sqlalchemy import select, update, or_

import config.db as db_config
from config.db import AsyncSessionLocal
from functions.odoo_message import send_message_odoo
from functions.send_messenger import send_facebook_message
from functions.send_whatsapp import send_whatsapp_message
from models.usuario import UsuarioRed
from models.crud_usuario import sync_pending_to_db

load_dotenv()
logger = logging.getLogger(__name__)
zona_ecuador = pytz.timezone("America/Guayaquil")

AVISO_CIERRE = (
    "Si no tiene más requerimientos el canal de comunicación se va a proceder a cerrar, "
    "gracias por comunicarte con nuestro canal de asistencia, "
    "cualquier duda no dudes en comunicarte con nosotros."
)


# ─── Obtener usuarios inactivos ───────────────────────────────────────────────

async def _get_inactive_users_from_db(minutes: int, solo_ia: bool) -> list:
    """Consulta BD. Lanza excepción si falla — el caller decide qué hacer."""
    limite = datetime.now(zona_ecuador) - timedelta(minutes=minutes)
    async with AsyncSessionLocal() as db:
        if solo_ia:
            stmt = select(
                UsuarioRed.recipient, UsuarioRed.red, UsuarioRed.identificacion,
                UsuarioRed.internal_user, UsuarioRed.channel_id, UsuarioRed.grupo,
            ).where(
                UsuarioRed.active_date <= limite,
                UsuarioRed.activo_ia == True,
                UsuarioRed.bot == "gonet",
            )
        else:
            stmt = select(
                UsuarioRed.recipient, UsuarioRed.red, UsuarioRed.identificacion,
                UsuarioRed.internal_user, UsuarioRed.channel_id, UsuarioRed.grupo,
            ).where(
                UsuarioRed.active_date <= limite,
                or_(UsuarioRed.activo == True, UsuarioRed.activo_ia == True),
                UsuarioRed.bot == "gonet",
                UsuarioRed.valido == True,
            )
        result = await db.execute(stmt)
        return result.all()


def _get_inactive_users_from_cache(minutes: int, solo_ia: bool) -> list:
    """Escanea el cache en memoria. No lanza excepciones."""
    from functions import user_cache
    ahora = datetime.now(zona_ecuador)
    inactivos = []
    for entry in list(user_cache._cache.values()):
        ts = entry.get("_ts", 0)
        last_active = datetime.fromtimestamp(ts, tz=zona_ecuador)
        if (ahora - last_active) < timedelta(minutes=minutes):
            continue
        if solo_ia and not entry.get("activo_ia"):
            continue
        if not solo_ia and not (entry.get("activo") or entry.get("activo_ia")):
            continue
        inactivos.append((
            entry.get("recipient"),
            entry.get("red"),
            entry.get("identificacion"),
            entry.get("internal_user"),
            entry.get("channel_id"),
            entry.get("grupo"),
        ))
    return inactivos


async def _close_inactive_in_db(minutes: int, solo_ia: bool):
    """Cierra en BD. Lanza excepción si falla."""
    limite = datetime.now(zona_ecuador) - timedelta(minutes=minutes)
    async with AsyncSessionLocal() as db:
        where_clause = (
            [UsuarioRed.active_date <= limite, UsuarioRed.bot == "gonet", UsuarioRed.activo_ia == True]
            if solo_ia
            else [UsuarioRed.active_date <= limite, UsuarioRed.bot == "gonet", UsuarioRed.valido == True]
        )
        await db.execute(
            update(UsuarioRed).where(*where_clause).values(
                activo=False, activo_ia=False,
                session_id=str(random.randint(0, 100000)),
                internal_user=None, channel_id=None, menu_id="1",
            )
        )
        await db.commit()


def _close_inactive_in_cache(minutes: int, solo_ia: bool):
    """Cierra en cache. Marca pending=True para sync posterior."""
    from functions import user_cache
    ahora = datetime.now(zona_ecuador)
    for entry in list(user_cache._cache.values()):
        ts = entry.get("_ts", 0)
        last_active = datetime.fromtimestamp(ts, tz=zona_ecuador)
        if (ahora - last_active) < timedelta(minutes=minutes):
            continue
        if solo_ia and not entry.get("activo_ia"):
            continue
        if not solo_ia and not (entry.get("activo") or entry.get("activo_ia")):
            continue
        user_cache.upsert(
            entry["recipient"], entry["red"],
            pending=True,
            activo=False, activo_ia=False,
            internal_user=None, channel_id=None, menu_id="1",
            session_id=str(random.randint(0, 100000)),
        )


# ─── Tarea: canal humano inactivo ─────────────────────────────────────────────

async def _send_inactivity_warnings():
    minutes = int(os.getenv("TIME_INACTIVE_CHAT", "30"))

    # Obtener usuarios: BD primero, cache como fallback
    bd_ok = True
    try:
        users = await _get_inactive_users_from_db(minutes, solo_ia=False)
    except Exception as e:
        logger.warning("cron inactivity: BD no disponible, usando cache. %s", e)
        bd_ok = False
        users = _get_inactive_users_from_cache(minutes, solo_ia=False)

    # Cerrar sesiones
    if bd_ok:
        try:
            await _close_inactive_in_db(minutes, solo_ia=False)
        except Exception as e:
            logger.warning("cron inactivity: BD no disponible para cerrar, usando cache. %s", e)
            _close_inactive_in_cache(minutes, solo_ia=False)
    else:
        _close_inactive_in_cache(minutes, solo_ia=False)

    # Enviar mensajes
    for user in users:
        recipient, red, cedula, internal_user, channel_id, grupo = user
        try:
            if red == "whatsapp":
                await send_whatsapp_message(recipient, AVISO_CIERRE, 0, "en_US")
            elif red == "messenger":
                await send_facebook_message(recipient, AVISO_CIERRE, 0)
        except Exception as e:
            logger.error("Aviso cierre canal error recipient=%s: %s", recipient, e)
        try:
            await send_message_odoo(
                recipient, "El canal del usuario se ha cerrado",
                cedula, red, internal_user, channel_id, grupo, "texto",
            )
        except Exception as e:
            logger.error("Odoo cierre canal error recipient=%s: %s", recipient, e)


def _run_inactivity_warnings():
    loop = db_config.main_loop
    if loop and loop.is_running():
        future = asyncio.run_coroutine_threadsafe(_send_inactivity_warnings(), loop)
        try:
            future.result(timeout=60)
        except Exception as e:
            logger.error("_run_inactivity_warnings error: %s", e)
    else:
        logger.warning("main_loop no disponible aún, saltando inactivity_warnings")


# ─── Tarea: canal IA inactivo ────────────────────────────────────────────────

async def _send_ia_inactivity_warnings():
    minutes = int(os.getenv("TIME_INACTIVE_CHAT_IA", "30"))

    bd_ok = True
    try:
        users = await _get_inactive_users_from_db(minutes, solo_ia=True)
    except Exception as e:
        logger.warning("cron ia_inactivity: BD no disponible, usando cache. %s", e)
        bd_ok = False
        users = _get_inactive_users_from_cache(minutes, solo_ia=True)

    if bd_ok:
        try:
            await _close_inactive_in_db(minutes, solo_ia=True)
        except Exception as e:
            logger.warning("cron ia_inactivity: BD no disponible para cerrar, usando cache. %s", e)
            _close_inactive_in_cache(minutes, solo_ia=True)
    else:
        _close_inactive_in_cache(minutes, solo_ia=True)

    for user in users:
        recipient, red = user[0], user[1]
        try:
            if red == "whatsapp":
                await send_whatsapp_message(recipient, AVISO_CIERRE, 0, "en_US")
            elif red == "messenger":
                await send_facebook_message(recipient, AVISO_CIERRE, 0)
        except Exception as e:
            logger.error("Aviso cierre IA error recipient=%s: %s", recipient, e)


def _run_ia_inactivity_warnings():
    loop = db_config.main_loop
    if loop and loop.is_running():
        future = asyncio.run_coroutine_threadsafe(_send_ia_inactivity_warnings(), loop)
        try:
            future.result(timeout=60)
        except Exception as e:
            logger.error("_run_ia_inactivity_warnings error: %s", e)
    else:
        logger.warning("main_loop no disponible aún, saltando ia_inactivity_warnings")


# ─── Tarea: sincronizar cache → BD ───────────────────────────────────────────

async def _sync_cache():
    try:
        await sync_pending_to_db()
    except Exception as e:
        logger.warning("_sync_cache error: %s", e)


def _run_sync_cache():
    loop = db_config.main_loop
    if loop and loop.is_running():
        future = asyncio.run_coroutine_threadsafe(_sync_cache(), loop)
        try:
            future.result(timeout=30)
        except Exception as e:
            logger.error("_run_sync_cache error: %s", e)
    else:
        logger.warning("main_loop no disponible aún, saltando sync_cache")


# ─── Scheduler ───────────────────────────────────────────────────────────────

scheduler = BackgroundScheduler(timezone=zona_ecuador)

send_minutes = int(os.getenv("SEND_INACTIVE_CHAT", "1"))

scheduler.add_job(
    func=_run_inactivity_warnings,
    trigger="interval",
    minutes=send_minutes,
    id="inactivity_human",
    max_instances=1,
    misfire_grace_time=30,
)

scheduler.add_job(
    func=_run_ia_inactivity_warnings,
    trigger="interval",
    minutes=1,
    id="inactivity_ia",
    max_instances=1,
    misfire_grace_time=30,
)

scheduler.add_job(
    func=_run_sync_cache,
    trigger="interval",
    seconds=30,
    id="sync_cache",
    max_instances=1,
    misfire_grace_time=10,
)

scheduler.start()
logger.info("Cron scheduler iniciado.")