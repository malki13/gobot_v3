"""
ia_message.py
─────────────
Retorna True si la IA respondió correctamente, False en cualquier fallo.
El caller usa este valor para activar el fallback a Odoo.
"""
import aiohttp
import os
import logging
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


async def chat_ia(mensaje, canal, recipient, cedula, session_id) -> bool:
    try:
        url = os.getenv("URL_IA_SOPORTE")
        if not url:
            logger.warning("URL_IA_SOPORTE no configurada")
            return False
        payload = {
            "mensaje": mensaje,
            "channel": canal,
            "recipient": recipient,
            "cedula": cedula,
            "session_id": session_id,
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as response:
                if response.status == 200:
                    return True
                else:
                    logger.warning("chat_ia HTTP %s", response.status)
                    return False
    except aiohttp.ClientConnectorError as e:
        logger.warning("chat_ia sin conexión: %s", e)
        return False
    except Exception as e:
        logger.error("chat_ia error: %s", e)
        return False


async def chat_ia_informacion(mensaje, canal, recipient, session_id) -> bool:
    try:
        url = os.getenv("URL_IA_INFORMACION")
        if not url:
            logger.warning("URL_IA_INFORMACION no configurada")
            return False
        payload = {
            "mensaje": mensaje,
            "channel": canal,
            "recipient": recipient,
            "session_id": session_id,
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as response:
                if response.status == 200:
                    return True
                else:
                    logger.warning("chat_ia_informacion HTTP %s", response.status)
                    return False
    except aiohttp.ClientConnectorError as e:
        logger.warning("chat_ia_informacion sin conexión: %s", e)
        return False
    except Exception as e:
        logger.error("chat_ia_informacion error: %s", e)
        return False
