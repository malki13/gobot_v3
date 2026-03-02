"""
routes/message.py
─────────────────
Endpoints /send y /close para enviar mensajes desde Odoo al usuario.
"""
import asyncio
import concurrent.futures
import logging

from quart import Blueprint, request

from config.db import AsyncSessionLocal
from functions.odoo_message import send_message_odoo
from functions.send_messenger import send_facebook_message, send_facebook_buttons
from functions.send_whatsapp import send_whatsapp_message, send_whatsapp_message_buttons, send_whatsapp_media
from models.crud_usuario import (
    actualizar_usuario_odoo_async,
    close_users_by_channel_odoo_async,
    insertar_usuario_async,
    validar_contacto_activo_async,
    actualizar_usuario_async,
)

logger = logging.getLogger(__name__)
sms = Blueprint("message", __name__)


# ─── Helpers de parseo de botones ────────────────────────────────────────────

async def process_message_buttons(data: dict, tipo: int):
    aux = str(data.get("message", "")).split("[")
    message = aux[0]
    buttons = []
    try:
        if len(aux) >= 2:
            raw = aux[1].split("]")[0]
            items = raw.split(",")
            for idx, item in enumerate(items, start=1):
                title = item.replace('"', "")
                payload_id = "OPCION_ASISTENCIA" if "Asistencia Humana" in title else str(idx)
                if tipo == 1:
                    buttons.append({"type": "reply", "reply": {"id": payload_id, "title": title}})
                elif tipo == 2:
                    buttons.append({"id": payload_id, "title": title.replace("\n", "")})
    except Exception as e:
        logger.error("process_message_buttons error: %s", e)
    return message, buttons


async def process_message_buttons_messenger(data: dict, tipo: int):
    aux = str(data.get("message", "")).split("[")
    message = aux[0]
    buttons = []
    try:
        if len(aux) >= 2:
            raw = aux[1].split("]")[0]
            items = raw.split(",")
            for idx, item in enumerate(items, start=1):
                title = item.replace('"', "")
                payload_id = "OPCION_ASISTENCIA" if "Asistencia Humana" in title else str(idx)
                if tipo == 2:
                    buttons.append({
                        "title": title.replace("\n", ""),
                        "buttons": [{"type": "postback", "title": "Seleccionar", "payload": payload_id}],
                    })
    except Exception as e:
        logger.error("process_message_buttons_messenger error: %s", e)
    return message, buttons


# ─── Lógica de envío ─────────────────────────────────────────────────────────

async def send_whatsapp(data: dict):
    origen = data.get("origen")
    if origen in ("ia", "iainfo"):
        message, buttons = await process_message_buttons(data, 2)
        if buttons:
            if origen == "ia":
                await send_whatsapp_message_buttons(data.get("recipient"), message, 0, [], "en_US")
            await send_whatsapp_message_buttons(data.get("recipient"), message, 5, buttons, "en_US")
        else:
            await send_whatsapp_message_buttons(data.get("recipient"), message, 0, [], "en_US")
        return

    # Actualizar Odoo en BD — no bloqueante: el mensaje se envía igual si falla
    if data.get("recipient") and data.get("internal_user"):
        try:
            async with AsyncSessionLocal() as db:
                await actualizar_usuario_odoo_async(
                    db, data["recipient"], "whatsapp",
                    data["internal_user"], data["channel_id"],
                )
        except Exception as e:
            logger.warning("send_whatsapp: BD no disponible al actualizar odoo, continuando envío. %s", e)

    await send_whatsapp_message(data.get("recipient"), data.get("message"), 0, "en_US")


async def send_facebook(data: dict):
    origen = data.get("origen")
    if origen in ("ia", "iainfo"):
        message, buttons = await process_message_buttons_messenger(data, 2)
        if buttons:
            if message:
                await send_facebook_message(data.get("recipient"), message, 0)
            await send_facebook_buttons(data.get("recipient"), buttons, 1)
        else:
            await send_facebook_message(data.get("recipient"), message, 0)
        return

    # Actualizar Odoo en BD — no bloqueante
    if data.get("recipient") and data.get("internal_user"):
        try:
            async with AsyncSessionLocal() as db:
                await actualizar_usuario_odoo_async(
                    db, data["recipient"], "messenger",
                    data["internal_user"], data["channel_id"],
                )
        except Exception as e:
            logger.warning("send_facebook: BD no disponible al actualizar odoo, continuando envío. %s", e)

    await send_facebook_message(data.get("recipient"), data.get("message"), 0)


async def send_odoo(data: dict, channel: str):
    recipient = data.get("recipient")
    message = data.get("message")
    group = data.get("group")

    # Obtener cedula — BD primero, cache como fallback
    cedula = None
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, recipient, channel)
            await actualizar_usuario_async(db, recipient, channel)
        cedula = result[0][1] if result else None
    except Exception as e:
        logger.warning("send_odoo: BD no disponible, usando cache. %s", e)
        from functions import user_cache
        entry = user_cache.get(recipient, channel)
        cedula = entry.get("identificacion") if entry else None

    # Siempre enviar a Odoo, con la cedula que tengamos (puede ser None)
    await send_message_odoo(recipient, message, cedula, channel, "", "", group, "texto")


async def nuevo_cliente_system(data: dict, channel: str):
    recipient = data.get("recipient")
    mensaje = "Nos puedes ayudar con tu cédula en formato 0123456789"

    # Guardar en BD si está disponible, sino en cache
    try:
        async with AsyncSessionLocal() as db:
            await insertar_usuario_async(db, "", recipient, channel, "22")
    except Exception as e:
        logger.warning("nuevo_cliente_system: BD no disponible, guardado en cache. %s", e)
        from functions import user_cache
        user_cache.upsert(recipient, channel, pending=True, menu_id="22")

    # Siempre enviar el mensaje
    if channel == "whatsapp":
        await send_whatsapp_message(recipient, mensaje, 0, "en_US")
    elif channel == "messenger":
        await send_facebook_message(recipient, mensaje, 0)


# ─── Handlers por canal ───────────────────────────────────────────────────────

async def handle_whatsapp_tasks(data: dict):
    if "tipo" in data and data.get("tipo") == "imagen":
        await send_whatsapp_media(data.get("recipient"), data.get("message"), 1, "en_US")
        return

    if "odoo" in data:
        odoo_action = data.get("odoo", "")
        if "ASISTENTE_ODOO" in odoo_action:
            await send_odoo(data, "whatsapp")
            return
        elif "NUEVO_CLIENTE" in odoo_action:
            await nuevo_cliente_system(data, "whatsapp")
            return

    if "origen" in data:
        await send_whatsapp(data)
        return

    await send_whatsapp_message(data.get("recipient"), data.get("message"), 0, "en_US")


async def handle_messenger_tasks(data: dict):
    if "odoo" in data:
        odoo_action = data.get("odoo", "")
        if "ASISTENTE_ODOO" in odoo_action:
            await send_odoo(data, "messenger")
            return
        elif "NUEVO_CLIENTE" in odoo_action:
            await nuevo_cliente_system(data, "messenger")
            return

    if "origen" in data:
        await send_facebook(data)
        return

    await send_facebook_message(data.get("recipient"), data.get("message"), 0)


# ─── Rutas ────────────────────────────────────────────────────────────────────

@sms.route("/send", methods=["POST"])
async def send_message_channel():
    data = await request.get_json()
    channel = data.get("chanel")
    try:
        if channel == "whatsapp":
            await handle_whatsapp_tasks(data)
        elif channel == "messenger":
            await handle_messenger_tasks(data)
    except Exception as e:
        logger.error("send_message_channel error: %s", e)
    return "Enviado", 200


@sms.route("/close", methods=["POST"])
async def close_message_channel():
    data = await request.get_json()
    channel_id = data.get("channel_id")
    try:
        async with AsyncSessionLocal() as db:
            await close_users_by_channel_odoo_async(db, channel_id)
    except Exception as e:
        # Si la sesión misma no se puede abrir, invocar con None para que
        # close_users_by_channel_odoo_async use el cache
        logger.warning("close_message_channel: BD no disponible, ejecutando con cache. %s", e)
        try:
            await close_users_by_channel_odoo_async(None, channel_id)
        except Exception as e2:
            logger.error("close_message_channel fallback error: %s", e2)
    return "Enviado", 200
