"""
fallback.py
───────────
Fallback a Odoo cuando la BD está caída.

Flujo completo sin BD:
  1. Usuario envía cualquier mensaje
     → Bot detecta BD caída
     → Guarda estado "esperando_cedula" en memoria (temp_state)
     → Pide cédula al usuario

  2. Usuario envía su cédula (10 o 13 dígitos)
     → Valida formato
     → Abre canal directo en Odoo con la cédula real
     → Limpia estado temporal

  3. Si IA cae pero BD está activa → abre canal humano con datos reales
     (esto no pasa por aquí, se maneja en whatsapp.py / messenger.py)
"""
import logging
from functions.odoo_message import send_message_odoo
from functions.send_whatsapp import send_whatsapp_message
from functions.send_messenger import send_facebook_message
from functions.data_validate import solo_numeros
from functions import temp_state

logger = logging.getLogger(__name__)

MSG_PEDIR_CEDULA = (
    "Estamos con dificultades técnicas en este momento. "
    "Para atenderte, por favor envíanos tu número de cédula o RUC "
    "(solo números, sin espacios)."
)

MSG_CEDULA_INVALIDA = (
    "El número ingresado no parece válido. "
    "Por favor envía tu cédula o RUC con solo números (10 o 13 dígitos)."
)

MSG_CONECTANDO = (
    "Gracias. Te estamos conectando con un asesor, por favor espera un momento."
)


async def _enviar(recipient: str, canal: str, texto: str):
    """Envía un mensaje de texto al canal correspondiente."""
    if canal == "whatsapp":
        await send_whatsapp_message(recipient, texto, 0, "en_US")
    elif canal == "messenger":
        await send_facebook_message(recipient, texto, 0)


async def _abrir_odoo(recipient: str, cedula: str, canal: str, mensaje_original: str):
    """Abre canal de soporte en Odoo con la cédula del usuario."""
    try:
        await send_message_odoo(
            recipient,
            "⚠️ Canal abierto por fallo de BD — Inicia la conversacion",
            cedula,
            canal,
            "",
            "",
            "support",
            "texto",
        )
        await send_message_odoo(
            recipient,
            f"Cédula/RUC: {cedula} | Último mensaje: {mensaje_original}",
            cedula,
            canal,
            "",
            "",
            "support",
            "texto",
        )
        logger.info("Fallback Odoo abierto | recipient=%s cedula=%s canal=%s", recipient, cedula, canal)
    except Exception as e:
        logger.error("_abrir_odoo error: %s", e)


# ── Punto de entrada principal ────────────────────────────────────────────────

async def manejar_fallback_bd(recipient: str, mensaje: str, canal: str):
    """
    Llamar cada vez que se detecta que la BD está caída y llega
    un mensaje del usuario.

    Maneja automáticamente los dos pasos:
      - Paso 1: pedir cédula (si no la tiene aún)
      - Paso 2: recibir cédula y abrir Odoo (si ya está en paso 1)
    """
    estado = temp_state.get_estado(recipient)

    # ── Paso 2: ya pedimos la cédula, el usuario responde ────────────────────
    if estado and estado["estado"] == "esperando_cedula":
        cedula = mensaje.strip()
        if solo_numeros(cedula) and len(cedula) in (10, 13):
            # Cédula válida → abrir Odoo y limpiar estado
            temp_state.clear_estado(recipient)
            await _enviar(recipient, canal, MSG_CONECTANDO)
            await _abrir_odoo(recipient, cedula, canal, cedula)
        else:
            # Formato inválido → pedir de nuevo (no limpiamos estado)
            await _enviar(recipient, canal, MSG_CEDULA_INVALIDA)
        return

    # ── Paso 1: primera vez que detectamos BD caída ──────────────────────────
    temp_state.set_estado(recipient, "esperando_cedula", canal)
    await _enviar(recipient, canal, MSG_PEDIR_CEDULA)


# ── Fallback cuando la IA cae pero BD está activa ────────────────────────────
# (no necesita temp_state porque tenemos los datos en la BD)

async def fallback_odoo_sin_bd(recipient: str, mensaje: str, canal: str):
    """Alias semántico — llama a manejar_fallback_bd."""
    await manejar_fallback_bd(recipient, mensaje, canal)

