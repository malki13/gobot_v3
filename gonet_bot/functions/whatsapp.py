import asyncio
import concurrent.futures
import json
import logging

from config.db import AsyncSessionLocal
from functions.correo import send_codigo_otp, validate_client
from functions.data_validate import solo_numeros
from functions.fallback import manejar_fallback_bd
from functions.ia_message import chat_ia, chat_ia_informacion
from functions.odoo_message import send_message_odoo
from functions.send_whatsapp import send_whatsapp_message, get_url_download
from models.crud_calificaciones import insertar_calificacion_async
from models.crud_usuario import (
    actualizar_usuario_async,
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


def handle_whatsapp(entries: list):
    for entry in entries:
        for change in entry.get("changes", []):
            _dispatch_change(change)
    return "EVENT_RECEIVED", 200


def _dispatch_change(change: dict):
    try:
        if change.get("value", {}).get("messages"):
            loop = _get_main_loop()
            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(_process_change(change), loop)
            else:
                executor.submit(asyncio.run, _process_change(change))
    except Exception as e:
        logger.error("_dispatch_change error: %s", e)


async def _process_change(change: dict):
    try:
        sms_data = change["value"]
        messages = sms_data["messages"]
        numero_to = messages[0]["from"]
        tipo = messages[0]["type"]

        if tipo == "text":
            await handle_text_message(messages[0], numero_to)
        elif tipo == "interactive":
            await handle_interactive_message(messages[0], numero_to)
        elif tipo == "location":
            await handle_location_message(messages[0], numero_to)
        elif tipo == "image":
            await handle_imagen_message(messages[0], numero_to)
        elif tipo == "audio":
            await handle_audio_message(messages[0], numero_to)
        elif tipo == "document":
            await handle_document_message(messages[0], numero_to)
    except Exception as e:
        logger.error("_process_change error: %s", e)


async def _get_user(numero_to):
    async with AsyncSessionLocal() as db:
        return await validar_contacto_activo_async(db, numero_to, "whatsapp")


async def handle_location_message(message, numero_to):
    try:
        result = await _get_user(numero_to)
        if result[0][2]:
            await handle_registered_contact_media(message["location"], numero_to, "ubicacion")
    except Exception as e:
        logger.error("handle_location_message error: %s", e)


async def handle_imagen_message(message, numero_to):
    try:
        result = await _get_user(numero_to)
        if result[0][2]:
            result_url = await get_url_download(message["image"]["id"])
            if "caption" in message["image"]:
                await handle_registered_contact(message["image"]["caption"], numero_to)
            result_url = json.loads(result_url)
            await handle_registered_contact_media(result_url["url"], numero_to, "imagen")
    except Exception as e:
        logger.error("handle_imagen_message error: %s", e)


async def handle_audio_message(message, numero_to):
    try:
        result = await _get_user(numero_to)
        if result[0][2]:
            result_url = await get_url_download(message["audio"]["id"])
            result_url = json.loads(result_url)
            await handle_registered_contact_media(result_url["url"], numero_to, "audio")
    except Exception as e:
        logger.error("handle_audio_message error: %s", e)


async def handle_document_message(message, numero_to):
    try:
        result = await _get_user(numero_to)
        if result[0][2]:
            result_url = await get_url_download(message["document"]["id"])
            result_url = json.loads(result_url)
            await handle_registered_contact_media(result_url["url"], numero_to, "documento")
    except Exception as e:
        logger.error("handle_document_message error: %s", e)


async def handle_text_message(message, numero_to):
    body = message["text"]["body"]
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, numero_to, "whatsapp")
    except Exception as e:
        # ── BD caída: flujo de recolección de cédula ──────────────────────
        logger.warning("DB no disponible en handle_text_message: %s", e)
        await manejar_fallback_bd(numero_to, body, "whatsapp")
        return

    if not result or result[0][9] == "1":
        await handle_new_contact(numero_to)
    elif result[0][9] in ("2", "22", "5555"):
        await handle_cedula_input(body, numero_to, result[0][9])
    elif result[0][9] == "3" and not result[0][2] and not result[0][6]:
        await send_whatsapp_message(numero_to, "", 3, "en_US")
    else:
        await handle_registered_contact(body, numero_to)


async def handle_new_contact(numero_to):
    try:
        async with AsyncSessionLocal() as db:
            await insertar_usuario_async(db, "", numero_to, "whatsapp", "1")
    except Exception as e:
        logger.error("handle_new_contact error: %s", e)
    await send_whatsapp_message(numero_to, "Gracias por comunicarte con el Bot de GONET. En que puedo ayudarte", 0, "en_US")
    await send_whatsapp_message(numero_to, "", 4, "en_US")


async def handle_cedula_input(message_text, numero_to, estado):
    if solo_numeros(message_text) and len(message_text) in [10, 13]:
        result = True
        if estado in ("2", "5555"):
            result = await validate_client(message_text)
        if result:
            codigo = "3" if estado == "2" else "33"
            await send_whatsapp_message(numero_to, "", 2, "en_US")
            async with AsyncSessionLocal() as db:
                await insertar_usuario_async(db, message_text, numero_to, "whatsapp", codigo)
            async with AsyncSessionLocal() as db:
                await update_user_last_message_async(db, numero_to, "whatsapp")
        else:
            async with AsyncSessionLocal() as db:
                await insertar_usuario_async(db, message_text, numero_to, "whatsapp", "5555")
            await send_whatsapp_message(numero_to, f"No encontramos un contrato asociado a su numero de cedula {message_text}, revise los datos y vuelva a intentarlo.", 0, "en_US")
            await send_whatsapp_message(numero_to, "En caso de necesitar soporte puedes llamar al siguiente numero 0962925555", 0, "en_US")
            await send_whatsapp_message(numero_to, "", 5, "en_US")
            await send_whatsapp_message(numero_to, "", 5555, "en_US")
    else:
        await send_whatsapp_message(numero_to, "Ingrese una cédula con solo números de acuerdo a lo seleccionado", 0, "en_US")


async def handle_registered_contact(message_text, numero_to):
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, numero_to, "whatsapp")
        async with AsyncSessionLocal() as db:
            await update_user_last_message_async(db, numero_to, "whatsapp")
    except Exception as e:
        logger.warning("DB no disponible en handle_registered_contact: %s", e)
        await manejar_fallback_bd(numero_to, message_text, "whatsapp")
        return

    if result[0][2]:
        try:
            await send_message_odoo(numero_to, message_text, result[0][1], "whatsapp", result[0][3], result[0][4], result[0][7], "texto")
        except Exception as e:
            logger.error("send_message_odoo error: %s", e)

    if result[0][6]:
        cedula = result[0][1]
        session_id = result[0][8]
        if cedula:
            ok = await chat_ia(message_text, "whatsapp", numero_to, cedula, session_id)
        else:
            ok = await chat_ia_informacion(message_text, "whatsapp", numero_to, session_id)

        if not ok:
            # ── IA caída pero BD activa → canal humano
            await send_whatsapp_message(numero_to, "El asistente virtual no está disponible. Te conectamos con un asesor.", 0, "en_US")
            try:
                await handle_opcion_asistencia(numero_to)
            except Exception as e2:
                logger.warning("handle_opcion_asistencia falló tras caída de IA: %s", e2)


async def handle_interactive_message(message, numero_to):
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, numero_to, "whatsapp")
    except Exception as e:
        # ── BD caída: redirigir a Odoo ────────────────────────────────────
        logger.warning("DB no disponible en handle_interactive_message: %s", e)
        raw = message.get("interactive", {})
        body = (
            raw.get("button_reply", {}).get("title")
            or raw.get("list_reply", {}).get("title")
            or "interaccion"
        )
        await manejar_fallback_bd(numero_to, body, "whatsapp")
        return

    if "button_reply" in message["interactive"]:
        try:
            opcion_id = message["interactive"]["button_reply"]["id"]
            handlers = {
                "OPCION_CLI": handle_opcion_cli,
                "ASISTENCIA_ACEPTO": handle_asistencia_acepto,
                "OPCION_ASISTENCIA": handle_opcion_asistencia,
                "OPCION_NUEVO_SERVICIO": handle_opcion_nuevo_servicio,
                "OPCION_INFORMACION": handle_opcion_informacion,
                "OPCION_TECNICO": handle_opcion_tecnico,
                "REGRESAR_INICIO": handle_regresar_inicio,
            }
            handler = handlers.get(opcion_id)
            if handler:
                await handler(numero_to)
                return
            else:
                opcion_title = message["interactive"]["button_reply"]["title"]
                if result[0][9] == "3" and result[0][1]:
                    await chat_ia(opcion_title, "whatsapp", numero_to, result[0][1], result[0][8])
                    return
        except Exception as e:
            logger.error("button_reply error: %s", e)

    if "list_reply" in message["interactive"]:
        try:
            opcion_id = message["interactive"]["list_reply"]["id"]
            if result[0][9] == "4":
                await chat_ia_informacion(message["interactive"]["list_reply"]["title"], "whatsapp", numero_to, result[0][8])
                return
            if result[0][9] == "3" and result[0][1]:
                if "OPCION_ASISTENCIA" in opcion_id:
                    async with AsyncSessionLocal() as db:
                        await actualizar_usuario_async(db, numero_to, "whatsapp")
                    await handle_opcion_asistencia(numero_to)
                else:
                    await chat_ia(opcion_id, "whatsapp", numero_to, result[0][1], result[0][5])
                return
            if result[0][9] == "1" and not result[0][2] and not result[0][6]:
                async with AsyncSessionLocal() as db:
                    await insertar_calificacion_async(db, result[0][1], opcion_id, numero_to, "whatsapp", result[0][3])
                async with AsyncSessionLocal() as db:
                    await update_internal_user_close_async(db, numero_to)
                return
            if result[0][9] == "1":
                await handle_new_contact(numero_to)
        except Exception as e:
            logger.error("list_reply error: %s", e)


async def handle_opcion_cli(numero_to):
    async with AsyncSessionLocal() as db:
        await insertar_usuario_async(db, "", numero_to, "whatsapp", "2")
    await send_whatsapp_message(numero_to, "Nos puedes ayudar con tu cédula en formato 0123456789", 0, "en_US")
    await send_whatsapp_message(numero_to, "", 5, "en_US")


async def handle_asistencia_acepto(numero_to):
    async with AsyncSessionLocal() as db:
        result = await validar_contacto_activo_async(db, numero_to, "whatsapp")
    if result[0][9] == "3":
        await send_whatsapp_message(numero_to, "", 3, "en_US")
    elif result[0][9] == "33":
        await manejar_servicio("comercial", numero_to, "Contratar nuevo servicio")


async def handle_opcion_asistencia(numero_to):
    # Actualizar grupo en BD — si falla, actualizar cache
    try:
        async with AsyncSessionLocal() as db:
            await actualizar_usuario_group_async(db, numero_to, "whatsapp", "support")
    except Exception as e:
        logger.warning("handle_opcion_asistencia: BD no disponible al actualizar grupo: %s", e)
        from functions import user_cache
        user_cache.upsert(numero_to, "whatsapp", pending=True, activo=True, activo_ia=False, menu_id="5", grupo="support")

    # Obtener cédula — BD primero, cache como fallback
    cedula = None
    try:
        async with AsyncSessionLocal() as db:
            result = await buscar_contacto_actualizado_async(db, "", numero_to, "whatsapp", 1)
        cedula = result[0][1] if result else None
    except Exception as e:
        logger.warning("handle_opcion_asistencia: BD no disponible al buscar contacto, usando cache: %s", e)
        from functions import user_cache
        entry = user_cache.get(numero_to, "whatsapp")
        cedula = entry.get("identificacion") if entry else None

    await send_whatsapp_message(numero_to, "Abriendo canal de asistencia", 0, "en_US")
    try:
        await send_message_odoo(numero_to, "Inicia la conversacion", cedula, "whatsapp", "", "", "support", "texto")
        await send_message_odoo(numero_to, "Asistencia desde whatsapp", cedula, "whatsapp", "", "", "support", "texto")
    except Exception as e:
        logger.error("handle_opcion_asistencia odoo error: %s", e)


async def handle_opcion_nuevo_servicio(numero_to):
    async with AsyncSessionLocal() as db:
        await actualizar_usuario_group_async(db, numero_to, "whatsapp", "support")
    async with AsyncSessionLocal() as db:
        result = await buscar_contacto_actualizado_async(db, "", numero_to, "whatsapp", 1)
    await send_whatsapp_message(numero_to, "Abriendo canal de asistencia", 0, "en_US")
    await send_message_odoo(numero_to, "Inicia la conversacion", result[0][1], "whatsapp", "", "", "comercial", "texto")
    await send_message_odoo(numero_to, "Contratar nuevo servicio", result[0][1], "whatsapp", "", "", "comercial", "texto")


async def handle_opcion_informacion(numero_to):
    try:
        async with AsyncSessionLocal() as db:
            await insertar_usuario_async(db, "", numero_to, "whatsapp", "4")
        async with AsyncSessionLocal() as db:
            await actualizar_usuario_ia_async(db, numero_to, "whatsapp")
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, numero_to, "whatsapp")
        ok = await chat_ia_informacion("Necesito informacion", "whatsapp", numero_to, result[0][8])
        if ok:
            await send_whatsapp_message(numero_to, "Abriendo canal con GonetIA", 0, "en_US")
        else:
            # IA caída pero BD activa (o cache) → canal humano
            logger.warning("chat_ia_informacion no disponible, abriendo canal humano para %s", numero_to)
            await send_whatsapp_message(numero_to, "El asistente virtual no está disponible. Te conectamos con un asesor.", 0, "en_US")
            try:
                await handle_opcion_asistencia(numero_to)
            except Exception as e2:
                logger.warning("handle_opcion_asistencia también falló: %s", e2)
    except Exception as e:
        # BD caída desde el principio → flujo de cédula
        logger.warning("handle_opcion_informacion BD no disponible, activando fallback: %s", e)
        await manejar_fallback_bd(numero_to, "Solicitud de informacion", "whatsapp")


async def handle_opcion_tecnico(numero_to):
    try:
        async with AsyncSessionLocal() as db:
            result = await validar_contacto_activo_async(db, numero_to, "whatsapp")
        async with AsyncSessionLocal() as db:
            await actualizar_usuario_ia_async(db, numero_to, "whatsapp")
        ok = await chat_ia("Servicio Tecnico", "whatsapp", numero_to, result[0][1], result[0][8])
        if ok:
            await send_whatsapp_message(numero_to, "Abriendo canal con GonetIA", 0, "en_US")
        else:
            # IA caída pero BD activa (o cache) → abrir canal humano con datos reales
            logger.warning("chat_ia no disponible, abriendo canal humano para %s", numero_to)
            await send_whatsapp_message(numero_to, "El asistente virtual no está disponible. Te conectamos con un asesor.", 0, "en_US")
            try:
                await handle_opcion_asistencia(numero_to)
            except Exception as e2:
                logger.warning("handle_opcion_asistencia también falló: %s", e2)
    except Exception as e:
        # BD caída desde el principio → flujo de cédula
        logger.warning("handle_opcion_tecnico BD no disponible, activando fallback: %s", e)
        await manejar_fallback_bd(numero_to, "Servicio Tecnico", "whatsapp")


async def handle_regresar_inicio(numero_to):
    async with AsyncSessionLocal() as db:
        await insertar_usuario_async(db, "", numero_to, "whatsapp", "1")
    await send_whatsapp_message(numero_to, "Gracias por comunicarte con el Bot de GONET. En que puedo ayudarte", 0, "en_US")
    await send_whatsapp_message(numero_to, "", 4, "en_US")


async def manejar_servicio(grupo, numero_to, mensaje):
    # Obtener cédula — BD primero, cache como fallback
    cedula = None
    try:
        async with AsyncSessionLocal() as db:
            result = await buscar_contacto_actualizado_async(db, "", numero_to, "whatsapp", 1)
        cedula = result[0][1] if result else None
    except Exception as e:
        logger.warning("manejar_servicio: BD no disponible al buscar contacto, usando cache: %s", e)
        from functions import user_cache
        entry = user_cache.get(numero_to, "whatsapp")
        cedula = entry.get("identificacion") if entry else None

    # Actualizar grupo — no bloqueante
    try:
        async with AsyncSessionLocal() as db:
            await actualizar_usuario_group_async(db, numero_to, "whatsapp", grupo)
    except Exception as e:
        logger.warning("manejar_servicio: BD no disponible al actualizar grupo: %s", e)
        from functions import user_cache
        user_cache.upsert(numero_to, "whatsapp", pending=True, activo=True, activo_ia=False, menu_id="5", grupo=grupo)

    await send_whatsapp_message(numero_to, "Abriendo canal de asistencia", 0, "en_US")
    try:
        await send_message_odoo(numero_to, "Inicia la conversacion", cedula, "whatsapp", "", "", grupo, "texto")
        await send_message_odoo(numero_to, mensaje, cedula, "whatsapp", "", "", grupo, "texto")
    except Exception as e:
        logger.error("manejar_servicio odoo error: %s", e)


async def handle_registered_contact_media(message_text, numero_to, tipo):
    async with AsyncSessionLocal() as db:
        result = await validar_contacto_activo_async(db, numero_to, "whatsapp")
    async with AsyncSessionLocal() as db:
        await update_user_last_message_async(db, numero_to, "whatsapp")

    if result[0][2]:
        try:
            await send_message_odoo(numero_to, message_text, result[0][1], "whatsapp", result[0][3], result[0][4], result[0][7], tipo)
        except Exception as e:
            logger.error("handle_registered_contact_media odoo error: %s", e)
