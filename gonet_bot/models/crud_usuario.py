"""
crud_usuario.py
───────────────
Todas las funciones de BD ahora:
  - Leen de BD primero; si falla, leen del cache en memoria.
  - Escriben en BD y en cache; si BD falla, escriben solo en cache
    y marcan la entrada como _pending=True para sync posterior.
"""
import os
import random
from datetime import datetime, timedelta

import pytz
from sqlalchemy import select, update, or_, and_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from config.db import AsyncSessionLocal
from functions import user_cache
from models.usuario import UsuarioRed

zona_ecuador = pytz.timezone("America/Guayaquil")


# ── validar_contacto_activo_async ────────────────────────────────────────────

async def validar_contacto_activo_async(session: AsyncSession, recipient: str, red: str):
    try:
        stmt = select(
            UsuarioRed.id,
            UsuarioRed.identificacion,
            UsuarioRed.activo,
            UsuarioRed.internal_user,
            UsuarioRed.channel_id,
            UsuarioRed.session_id,
            UsuarioRed.activo_ia,
            UsuarioRed.grupo,
            UsuarioRed.session_id,
            UsuarioRed.menu_id,
            UsuarioRed.valido,
            UsuarioRed.otp,
        ).where(
            UsuarioRed.recipient == recipient,
            UsuarioRed.red == red,
        )
        result = await session.execute(stmt)
        rows = result.fetchall()

        # Actualizar cache con datos frescos de BD
        if rows:
            r = rows[0]
            user_cache.upsert(
                recipient, red, pending=False,
                identificacion=r[1], activo=r[2], internal_user=r[3],
                channel_id=r[4], session_id=r[5], activo_ia=r[6],
                grupo=r[7], menu_id=r[9], valido=r[10], otp=r[11],
            )
        return rows

    except Exception as e:
        # BD caída → usar cache
        import logging
        logging.getLogger(__name__).warning(
            "validar_contacto_activo_async: BD no disponible, usando cache. %s", e
        )
        return user_cache.to_result(recipient, red)


# ── insertar_usuario_async ────────────────────────────────────────────────────

async def insertar_usuario_async(db, identificacion, recipient, red, menu_id):
    new_session_id = str(random.randint(0, 100000))

    # Siempre actualizar cache
    user_cache.upsert(
        recipient, red,
        identificacion=identificacion,
        activo=False,
        activo_ia=False,
        session_id=new_session_id,
        menu_id=menu_id,
        valido=False,
    )

    try:
        result = await db.execute(
            select(UsuarioRed).where(
                UsuarioRed.recipient == recipient,
                UsuarioRed.red == red,
            )
        )
        usuario = result.scalar_one_or_none()
        if usuario:
            usuario.identificacion = identificacion
            usuario.activo = False
            usuario.session_id = new_session_id
            usuario.active_date = datetime.now()
            usuario.activo_ia = False
            usuario.menu_id = menu_id
            usuario.bot = "gonet"
            usuario.valido = False
        else:
            usuario = UsuarioRed(
                identificacion=identificacion,
                recipient=recipient,
                red=red,
                activo=False,
                active_date=datetime.now(),
                activo_ia=False,
                menu_id=menu_id,
                bot="gonet",
                valido=False,
            )
            db.add(usuario)
        await db.commit()
        user_cache.mark_synced(recipient, red)
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "insertar_usuario_async: BD no disponible, guardado en cache. %s", e
        )
        user_cache.upsert(recipient, red, pending=True)


# ── buscar_contacto_actualizado_async ─────────────────────────────────────────

async def buscar_contacto_actualizado_async(session: AsyncSession, cedula: str, recipient: str, red: str, tipo: int):
    try:
        if tipo == 0:
            stmt = select(UsuarioRed.id, UsuarioRed.identificacion).where(
                and_(
                    UsuarioRed.identificacion == cedula,
                    UsuarioRed.recipient == recipient,
                    UsuarioRed.red == red,
                )
            )
        elif tipo == 1:
            stmt = select(
                UsuarioRed.id,
                UsuarioRed.identificacion,
                UsuarioRed.internal_user,
                UsuarioRed.channel_id,
                UsuarioRed.menu_id,
            ).where(
                and_(UsuarioRed.recipient == recipient, UsuarioRed.red == red)
            )
        result = await session.execute(stmt)
        return result.all()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "buscar_contacto_actualizado_async: BD no disponible, usando cache. %s", e
        )
        entry = user_cache.get(recipient, red)
        if entry is None:
            return []
        if tipo == 0:
            return [(0, entry.get("identificacion"))]
        elif tipo == 1:
            return [(
                0,
                entry.get("identificacion"),
                entry.get("internal_user"),
                entry.get("channel_id"),
                entry.get("menu_id", "1"),
            )]
        return []


# ── actualizar_usuario_async ──────────────────────────────────────────────────

async def actualizar_usuario_async(session: AsyncSession, recipient: str, red: str):
    hora_actual = datetime.now(zona_ecuador)
    user_cache.upsert(recipient, red, activo=True, activo_ia=False)
    try:
        result = await session.execute(
            select(UsuarioRed).where(
                UsuarioRed.recipient == recipient,
                UsuarioRed.red == red,
            )
        )
        usuario = result.scalar_one_or_none()
        if usuario:
            await session.execute(
                update(UsuarioRed)
                .where(UsuarioRed.id == usuario.id)
                .values(activo=True, activo_ia=False, active_date=hora_actual)
            )
            await session.commit()
            user_cache.mark_synced(recipient, red)
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "actualizar_usuario_async: BD no disponible, guardado en cache. %s", e
        )
        user_cache.upsert(recipient, red, pending=True, activo=True, activo_ia=False)


# ── actualizar_usuario_odoo_async ─────────────────────────────────────────────

async def actualizar_usuario_odoo_async(session: AsyncSession, recipient: str, red: str, internal_user: int, channel_id: int):
    hora_actual = datetime.now(zona_ecuador)
    user_cache.upsert(
        recipient, red,
        internal_user=internal_user,
        channel_id=channel_id,
        valido=True,
    )
    try:
        stmt = select(UsuarioRed.id).where(
            UsuarioRed.recipient == recipient,
            UsuarioRed.red == red,
        )
        result = await session.execute(stmt)
        row = result.fetchone()
        if row:
            await session.execute(
                update(UsuarioRed)
                .where(UsuarioRed.id == row.id)
                .values(
                    internal_user=internal_user,
                    channel_id=channel_id,
                    active_date=hora_actual,
                    valido=True,
                )
            )
            await session.commit()
            user_cache.mark_synced(recipient, red)
        else:
            import logging
            logging.getLogger(__name__).warning("actualizar_usuario_odoo_async: usuario no encontrado en BD.")
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "actualizar_usuario_odoo_async: BD no disponible, guardado en cache. %s", e
        )
        user_cache.upsert(recipient, red, pending=True)


# ── close_users_by_channel_odoo_async ────────────────────────────────────────

async def close_users_by_channel_odoo_async(session: AsyncSession, channel: int):
    from functions.send_whatsapp import send_whatsapp_message
    from functions.send_messenger import send_facebook_message, senf_list_calificaciones

    recipient = None
    red = None

    # ── 1. Buscar usuario por channel_id (BD primero, cache como fallback) ──
    try:
        stmt = select(
            UsuarioRed.id,
            UsuarioRed.red,
            UsuarioRed.recipient,
        ).where(UsuarioRed.channel_id == channel)
        result = await session.execute(stmt)
        row = result.fetchone()
        if row:
            recipient = row.recipient
            red = row.red
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "close_users_by_channel_odoo_async: BD no disponible, buscando en cache. %s", e
        )
        entry = user_cache.get_by_channel_id(channel)
        if entry:
            recipient = entry.get("recipient")
            red = entry.get("red")

    # ── 2. Enviar mensaje de cierre y solicitar calificación ─────────────────
    if recipient and red:
        message = "Gracias por comunicarte con nosotros, cualquier duda no olvides en contactarnos."
        try:
            if red == "whatsapp":
                await send_whatsapp_message(recipient, message, 0, "en_US")
                await send_whatsapp_message(recipient, "", 222, "en_US")
            elif red == "messenger":
                await send_facebook_message(recipient, message, 0)
                await senf_list_calificaciones(recipient)
        except Exception as e:
            import logging
            logging.getLogger(__name__).error("close: error enviando mensaje al usuario: %s", e)

        # Actualizar cache — canal cerrado, esperando calificación
        user_cache.upsert(
            recipient, red,
            activo=False, activo_ia=False,
            channel_id=None, menu_id="1", otp=None, valido=False,
        )

    # ── 3. Actualizar BD si está disponible ───────────────────────────────────
    if session is None:
        # Modo sin BD: solo marcar pendiente en cache
        if recipient and red:
            user_cache.upsert(recipient, red, pending=True)
        return

    try:
        new_session_id = str(random.randint(0, 100000))
        await session.execute(
            update(UsuarioRed)
            .where(UsuarioRed.channel_id == channel)
            .values(
                activo=False,
                activo_ia=False,
                session_id=new_session_id,
                channel_id=None,
                menu_id="1",
                otp=None,
                valido=False,
            )
        )
        await session.commit()
    except SQLAlchemyError as e:
        import logging
        logging.getLogger(__name__).warning(
            "close_users_by_channel_odoo_async: BD no disponible para actualizar, estado guardado en cache. %s", e
        )
        if recipient and red:
            user_cache.upsert(recipient, red, pending=True)
        await session.rollback()


# ── update_internal_user_close_async ─────────────────────────────────────────

async def update_internal_user_close_async(session: AsyncSession, recipient: str):
    new_session_id = str(random.randint(0, 100000))
    # Limpiar en todas las redes posibles
    for red in ("whatsapp", "messenger"):
        if user_cache.exists(recipient, red):
            user_cache.upsert(
                recipient, red,
                activo=False, activo_ia=False,
                session_id=new_session_id,
                internal_user=None, channel_id=None,
                menu_id="1", otp=None,
            )
    try:
        await session.execute(
            update(UsuarioRed)
            .where(UsuarioRed.recipient == recipient)
            .values(
                activo=False,
                activo_ia=False,
                session_id=new_session_id,
                internal_user=None,
                channel_id=None,
                menu_id="1",
                otp=None,
            )
        )
        await session.commit()
    except SQLAlchemyError as e:
        import logging
        logging.getLogger(__name__).warning(
            "update_internal_user_close_async: BD no disponible. %s", e
        )
        user_cache.upsert(recipient, "whatsapp", pending=True)


# ── update_user_last_message_async ────────────────────────────────────────────

async def update_user_last_message_async(session: AsyncSession, recipient: str, red: str):
    hora_actual = datetime.now(zona_ecuador)
    user_cache.upsert(recipient, red, valido=False)
    try:
        stmt = select(UsuarioRed.id).where(
            UsuarioRed.recipient == recipient,
            UsuarioRed.red == red,
        )
        result = await session.execute(stmt)
        user = result.fetchone()
        if user:
            await session.execute(
                update(UsuarioRed)
                .where(UsuarioRed.id == user.id)
                .values(active_date=hora_actual, valido=False)
            )
            await session.commit()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "update_user_last_message_async: BD no disponible. %s", e
        )


# ── actualizar_usuario_ia_async ───────────────────────────────────────────────

async def actualizar_usuario_ia_async(session: AsyncSession, recipient: str, red: str):
    hora_actual = datetime.now(zona_ecuador)
    user_cache.upsert(recipient, red, activo_ia=True, activo=False)
    try:
        stmt = select(UsuarioRed.id).where(
            UsuarioRed.recipient == recipient,
            UsuarioRed.red == red,
        )
        result = await session.execute(stmt)
        user = result.fetchone()
        if user:
            await session.execute(
                update(UsuarioRed)
                .where(UsuarioRed.id == user.id)
                .values(activo_ia=True, activo=False, active_date=hora_actual)
            )
            await session.commit()
            user_cache.mark_synced(recipient, red)
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(
            "actualizar_usuario_ia_async: BD no disponible, guardado en cache. %s", e
        )
        user_cache.upsert(recipient, red, pending=True)


# ── actualizar_usuario_group_async ────────────────────────────────────────────

async def actualizar_usuario_group_async(session: AsyncSession, recipient: str, red: str, group: str):
    hora_actual = datetime.now(zona_ecuador)
    user_cache.upsert(
        recipient, red,
        activo=True, activo_ia=False,
        menu_id="5", grupo=group,
    )
    stmt = select(UsuarioRed.id).where(
        UsuarioRed.recipient == recipient,
        UsuarioRed.red == red,
    )
    try:
        result = await session.execute(stmt)
        user = result.fetchone()
        if user:
            usuario = await session.get(UsuarioRed, int(user.id))
            if usuario:
                usuario.activo = True
                usuario.activo_ia = False
                usuario.menu_id = "5"
                usuario.grupo = str(group)
                usuario.active_date = hora_actual
                await session.commit()
                user_cache.mark_synced(recipient, red)
    except SQLAlchemyError as e:
        import logging
        logging.getLogger(__name__).warning(
            "actualizar_usuario_group_async: BD no disponible. %s", e
        )
        user_cache.upsert(recipient, red, pending=True)
        await session.rollback()


# ── actualizar_usuario_calificacion_async ─────────────────────────────────────

async def actualizar_usuario_calificacion_async(session: AsyncSession, recipient: str, red: str, calificacion: str):
    try:
        result = await session.execute(
            select(UsuarioRed).where(
                UsuarioRed.recipient == recipient,
                UsuarioRed.red == red,
            )
        )
        usuario = result.scalar_one_or_none()
        if usuario:
            await session.execute(
                update(UsuarioRed)
                .where(UsuarioRed.id == usuario.id)
                .values(calificacion=calificacion)
            )
            await session.commit()
    except SQLAlchemyError as e:
        import logging
        logging.getLogger(__name__).warning(
            "actualizar_usuario_calificacion_async: BD no disponible. %s", e
        )
        await session.rollback()


# ── actualizar_usuario_otp_async ─────────────────────────────────────────────

async def actualizar_usuario_otp_async(session: AsyncSession, recipient: str, red: str, codigo: str):
    user_cache.upsert(recipient, red, otp=codigo)
    try:
        result = await session.execute(
            select(UsuarioRed).where(
                UsuarioRed.recipient == recipient,
                UsuarioRed.red == red,
            )
        )
        usuario = result.scalar_one_or_none()
        if usuario:
            await session.execute(
                update(UsuarioRed)
                .where(UsuarioRed.id == usuario.id)
                .values(otp=codigo)
            )
            await session.commit()
    except SQLAlchemyError as e:
        import logging
        logging.getLogger(__name__).warning(
            "actualizar_usuario_otp_async: BD no disponible. %s", e
        )
        await session.rollback()


# ── sync_pending_to_db ────────────────────────────────────────────────────────

async def sync_pending_to_db():
    """
    Sincroniza entradas pendientes del cache a la BD.
    Llamar desde cron cuando la BD esté disponible.
    """
    import logging
    logger = logging.getLogger(__name__)

    pendientes = user_cache.get_pending()
    if not pendientes:
        return

    logger.info("sync_pending_to_db: sincronizando %d entradas...", len(pendientes))
    synced = 0

    for entry in pendientes:
        recipient = entry["recipient"]
        red = entry["red"]
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(UsuarioRed).where(
                        UsuarioRed.recipient == recipient,
                        UsuarioRed.red == red,
                    )
                )
                usuario = result.scalar_one_or_none()
                if usuario:
                    usuario.identificacion = entry.get("identificacion")
                    usuario.activo = entry.get("activo", False)
                    usuario.activo_ia = entry.get("activo_ia", False)
                    usuario.internal_user = entry.get("internal_user")
                    usuario.channel_id = entry.get("channel_id")
                    usuario.session_id = entry.get("session_id")
                    usuario.grupo = entry.get("grupo")
                    usuario.menu_id = entry.get("menu_id", "1")
                    usuario.valido = entry.get("valido", False)
                    usuario.otp = entry.get("otp")
                    usuario.active_date = datetime.now()
                    usuario.bot = "gonet"
                else:
                    nuevo = UsuarioRed(
                        identificacion=entry.get("identificacion"),
                        recipient=recipient,
                        red=red,
                        activo=entry.get("activo", False),
                        activo_ia=entry.get("activo_ia", False),
                        internal_user=entry.get("internal_user"),
                        channel_id=entry.get("channel_id"),
                        session_id=entry.get("session_id"),
                        grupo=entry.get("grupo"),
                        menu_id=entry.get("menu_id", "1"),
                        valido=entry.get("valido", False),
                        otp=entry.get("otp"),
                        active_date=datetime.now(),
                        bot="gonet",
                    )
                    db.add(nuevo)
                await db.commit()
                user_cache.mark_synced(recipient, red)
                synced += 1
        except Exception as e:
            logger.warning("sync_pending_to_db: no se pudo sincronizar %s/%s: %s", recipient, red, e)

    if synced:
        logger.info("sync_pending_to_db: %d/%d entradas sincronizadas.", synced, len(pendientes))
    user_cache.limpiar_expirados()

    # ── Sincronizar calificaciones pendientes ─────────────────────────────────
    ratings = user_cache.get_pending_ratings()
    if ratings:
        logger.info("sync_pending_to_db: sincronizando %d calificaciones pendientes...", len(ratings))
        synced_ratings = []
        for idx, r in enumerate(ratings):
            try:
                async with AsyncSessionLocal() as db:
                    from models.calificaciones import CalificacionesRed
                    usuario = CalificacionesRed(
                        identificacion=r["identificacion"],
                        calificacion=r["calificacion"],
                        recipient=r["recipient"],
                        canal=r["canal"],
                        internal_user=r["internal_user"],
                        bot=r["bot"],
                    )
                    db.add(usuario)
                    await db.commit()
                synced_ratings.append(idx)
                logger.info("Calificación sincronizada para %s", r["recipient"])
            except Exception as e:
                logger.warning("sync_pending_to_db: no se pudo sincronizar calificación de %s: %s", r["recipient"], e)
        # Eliminar en orden inverso para no alterar índices
        for idx in reversed(synced_ratings):
            user_cache.clear_pending_rating(idx)

