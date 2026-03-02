import asyncio
import concurrent.futures
import logging

from config.db import AsyncSessionLocal
from functions.correo import send_codigo_otp, validate_client
from functions.data_validate import solo_numeros
from functions.fallback import manejar_fallback_bd
from functions.ia_message import chat_ia, chat_ia_informacion
from functions.odoo_message import send_message_odoo
from functions.send_messenger import send_facebook_message
from models.crud_calificaciones import insertar_calificacion_async
from models.crud_usuario import (
    actualizar_usuario_group_async,
    actualizar_usuario_ia_async,
    buscar_contacto_actualizado_async,
    insertar_usuario_async,
    update_internal_user_close_async,
    update_user_last_message_async,
    validar_contacto_activo_async,
)

logger = logging.getLogger(__name__)
executor = concurrent.futures.ThreadPoolExecutor(max_workers=100)


def _get_main_loop():
    import config.db as db_config
    return db_config.main_loop


def _dispatch(coro):
    loop = _get_main_loop()
    if loop and loop.is_running():
        asyncio.run_coroutine_threadsafe(coro, loop)
    else:
        executor.submit(asyncio.run, coro)


async def handle_facebook(entries: list):
    for entry in entries:
        for messaging_event in entry.get("messaging", []):
            sender_id = messaging_event.get("sender", {}).get("id")
            if not sender_id:
                continue
            if "message" in messaging_event:
                _dispatch(process_facebook_message(messaging_event, sender_id))
            elif "postback" in messaging_event:
                _dispatch(process_facebook_postback(messaging_event, sender_id))
    return "EVENT_RECEIVED", 200


async def process_facebook_message(messaging_event, sender_id):
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, sender_id, "messenger")
    except Exception as e:
        # ── BD caída ──────────────────────────────────────────────────────
        logger.warning("DB no disponible en process_facebook_message: %s", e)
        msg = ""
        if "text" in messaging_event.get("message", {}):
            msg = messaging_event["message"]["text"]
        await manejar_fallback_bd(sender_id, msg, "messenger")
        return

    cedula = result[0][1] if result else None
    canal_activo = result[0][2] if result else False
    instancia = result[0][3] if result else None
    cliente = result[0][4] if result else None
    grupo = result[0][7] if result else None

    if "text" in messaging_event["message"]:
        message_text = messaging_event["message"]["text"]
        if message_text:
            if not result or result[0][9] == "1":
                await handle_new_contact(sender_id)
                return
            if result[0][9] in ("2", "22", "5555"):
                await handle_id_input(sender_id, message_text, result[0][9])
                return
            await handle_existing_contact(sender_id, message_text)

    elif "attachments" in messaging_event["message"]:
        for data in messaging_event["message"]["attachments"]:
            tipo = data.get("type")
            url = data.get("payload", {}).get("url")
            if tipo in ("image", "audio") and url:
                try:
                    await send_message_odoo(sender_id, url, cedula, "messenger", instancia, cliente, grupo, tipo)
                except Exception as e:
                    logger.error("attachment odoo error: %s", e)


async def handle_new_contact(sender_id):
    await send_facebook_message(sender_id, "Gracias por comunicarte con el Bot de GONET. En que puedo ayudarte", 0)
    await send_facebook_message(sender_id, "", 1)
    async with AsyncSessionLocal() as db:
        await insertar_usuario_async(db, "", sender_id, "messenger", "1")


async def handle_id_input(sender_id, message_text, estado):
    if not solo_numeros(message_text) or len(message_text) not in (10, 13):
        await send_facebook_message(sender_id, "Ingrese una cédula con solo números de acuerdo a lo seleccionado", 0)
        return
    result = True
    if estado in ("2", "5555"):
        result = await validate_client(message_text)
    codigo = "3" if estado == "2" else "33"
    if result:
        await send_facebook_message(sender_id, "", 3)
        async with AsyncSessionLocal() as db:
            await insertar_usuario_async(db, message_text, sender_id, "messenger", codigo)
        async with AsyncSessionLocal() as db:
            await update_user_last_message_async(db, sender_id, "messenger")
    else:
        async with AsyncSessionLocal() as db:
            await insertar_usuario_async(db, message_text, sender_id, "messenger", "5555")
        await send_facebook_message(sender_id, f"No encontramos un contrato asociado a su numero de cedula {message_text}, revise los datos y vuelva a intentarlo.", 0)
        await send_facebook_message(sender_id, "En caso de necesitar soporte puedes llamar al siguiente numero 0962925555", 0)
        await send_facebook_message(sender_id, "", 5555)


async def handle_existing_contact(sender_id, message_text):
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, sender_id, "messenger")
        async with AsyncSessionLocal() as db:
            await update_user_last_message_async(db, sender_id, "messenger")
    except Exception as e:
        # ── BD caída ──────────────────────────────────────────────────────
        logger.warning("DB no disponible en handle_existing_contact: %s", e)
        await manejar_fallback_bd(sender_id, message_text, "messenger")
        return

    if result[0][2]:
        try:
            await send_message_odoo(sender_id, message_text, result[0][1], "messenger", result[0][3], result[0][4], result[0][7], "texto")
        except Exception as e:
            logger.error("handle_existing_contact odoo error: %s", e)

    if result[0][6]:
        cedula = result[0][1]
        session_id = result[0][8]
        if cedula:
            ok = await chat_ia(message_text, "messenger", sender_id, cedula, session_id)
        else:
            ok = await chat_ia_informacion(message_text, "messenger", sender_id, session_id)

        if not ok:
            # ── IA caída pero BD activa → canal humano
            await send_facebook_message(sender_id, "El asistente virtual no está disponible. Te conectamos con un asesor.", 0)
            try:
                await handle_opcion_asistencia(sender_id)
            except Exception as e2:
                logger.warning("handle_opcion_asistencia falló tras caída de IA: %s", e2)


async def process_facebook_postback(messaging_event, sender_id):
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, sender_id, "messenger")
        async with AsyncSessionLocal() as db:
            await update_user_last_message_async(db, sender_id, "messenger")
    except Exception as e:
        logger.warning("DB no disponible en process_facebook_postback: %s", e)
        payload = messaging_event.get("postback", {}).get("payload", "postback")
        await manejar_fallback_bd(sender_id, payload, "messenger")
        return

    cedula = result[0][1]
    canal_ia = result[0][6]
    session_id = result[0][8]

    payload = messaging_event["postback"]["payload"]
    title = messaging_event["postback"]["title"]

    if "Seleccionar" in title:
        if canal_ia:
            if cedula:
                await chat_ia(payload, "messenger", sender_id, cedula, session_id)
            else:
                await chat_ia_informacion(payload, "messenger", sender_id, session_id)
        return

    if "Calificar" in title:
        async with AsyncSessionLocal() as db:
            await insertar_calificacion_async(db, cedula, payload, sender_id, "messenger", result[0][3])
        async with AsyncSessionLocal() as db:
            await update_internal_user_close_async(db, sender_id)
        return

    handlers = {
        "OPCION_CLI": handle_opcion_cli,
        "REGRESAR_INICIO": handle_regresar_inicio,
        "OPCION_INFORMACION": handle_opcion_informacion,
        "ASISTENCIA_ACEPTO": handle_asistencia_acepto,
        "OPCION_NUEVO_SERVICIO": handle_nuevo_servicio,
        "OPCION_TECNICO": handle_opcion_tecnico,
        "OPCION_ASISTENCIA": handle_opcion_asistencia,
    }
    if payload in handlers:
        await handlers[payload](sender_id)


async def handle_opcion_cli(sender_id):
    async with AsyncSessionLocal() as db:
        await insertar_usuario_async(db, "", sender_id, "messenger", "2")
    await send_facebook_message(sender_id, "Nos puedes ayudar con tu cédula en formato 0123456789", 0)
    await send_facebook_message(sender_id, "", 5)


async def handle_regresar_inicio(sender_id):
    await send_facebook_message(sender_id, "Gracias por comunicarte con el Bot de GONET. En que puedo ayudarte", 0)
    await send_facebook_message(sender_id, "", 1)
    async with AsyncSessionLocal() as db:
        await insertar_usuario_async(db, "", sender_id, "messenger", "1")


async def handle_opcion_informacion(sender_id):
    try:
        async with AsyncSessionLocal() as db:
            await insertar_usuario_async(db, "", sender_id, "messenger", "4")
        async with AsyncSessionLocal() as db:
            await actualizar_usuario_ia_async(db, sender_id, "messenger")
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, sender_id, "messenger")
        ok = await chat_ia_informacion("Necesito informacion", "messenger", sender_id, result[0][8])
        if ok:
            await send_facebook_message(sender_id, "Abriendo canal con GonetIA", 0)
        else:
            logger.warning("chat_ia_informacion no disponible, abriendo canal humano para %s", sender_id)
            await send_facebook_message(sender_id, "El asistente virtual no está disponible. Te conectamos con un asesor.", 0)
            try:
                await handle_opcion_asistencia(sender_id)
            except Exception as e2:
                logger.warning("handle_opcion_asistencia también falló: %s", e2)
    except Exception as e:
        logger.warning("handle_opcion_informacion BD no disponible, activando fallback: %s", e)
        await manejar_fallback_bd(sender_id, "Solicitud de informacion", "messenger")


async def handle_asistencia_acepto(sender_id):
    async with AsyncSessionLocal() as db:
        result = await validar_contacto_activo_async(db, sender_id, "messenger")
    if result[0][9] == "3":
        await send_facebook_message(sender_id, "", 2)
    elif result[0][9] == "33":
        await manejar_servicio("comercial", sender_id, "Contratar nuevo servicio")


async def handle_nuevo_servicio(sender_id):
    await manejar_servicio("comercial", sender_id, "Contratar nuevo servicio")


async def handle_opcion_tecnico(sender_id):
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, sender_id, "messenger")
        async with AsyncSessionLocal() as db:
            await actualizar_usuario_ia_async(db, sender_id, "messenger")
        ok = await chat_ia("Servicio Tecnico", "messenger", sender_id, result[0][1], result[0][8])
        if ok:
            await send_facebook_message(sender_id, "Abriendo canal con GonetIA", 0)
        else:
            logger.warning("chat_ia no disponible, abriendo canal humano para %s", sender_id)
            await send_facebook_message(sender_id, "El asistente virtual no está disponible. Te conectamos con un asesor.", 0)
            try:
                await handle_opcion_asistencia(sender_id)
            except Exception as e2:
                logger.warning("handle_opcion_asistencia también falló: %s", e2)
    except Exception as e:
        logger.warning("handle_opcion_tecnico BD no disponible, activando fallback: %s", e)
        await manejar_fallback_bd(sender_id, "Servicio Tecnico", "messenger")


async def handle_opcion_asistencia(sender_id):
    await manejar_servicio("support", sender_id, "Asistencia desde messenger")


async def manejar_servicio(grupo, sender_id, mensaje):
    # Obtener cédula — BD primero, cache como fallback
    cedula = None
    try:
        async with AsyncSessionLocal() as db:
            result = await buscar_contacto_actualizado_async(db, "", sender_id, "messenger", 1)
        cedula = result[0][1] if result else None
    except Exception as e:
        logger.warning("manejar_servicio: BD no disponible al buscar contacto, usando cache: %s", e)
        from functions import user_cache
        entry = user_cache.get(sender_id, "messenger")
        cedula = entry.get("identificacion") if entry else None

    # Actualizar grupo — no bloqueante
    try:
        async with AsyncSessionLocal() as db:
            await actualizar_usuario_group_async(db, sender_id, "messenger", grupo)
    except Exception as e:
        logger.warning("manejar_servicio: BD no disponible al actualizar grupo: %s", e)
        from functions import user_cache
        user_cache.upsert(sender_id, "messenger", pending=True, activo=True, activo_ia=False, menu_id="5", grupo=grupo)

    await send_facebook_message(sender_id, "Abriendo canal de asistencia", 0)
    try:
        await send_message_odoo(sender_id, "Inicia la conversacion", cedula, "messenger", "", "", grupo, "texto")
        await send_message_odoo(sender_id, mensaje, cedula, "messenger", "", "", grupo, "texto")
    except Exception as e:
        logger.error("manejar_servicio odoo error: %s", e)
