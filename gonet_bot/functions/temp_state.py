"""
temp_state.py
─────────────
Almacén temporal en memoria para mantener el estado de usuarios
cuando la base de datos no está disponible.

Soporta 500+ clientes simultáneos sin problema ya que Quart
corre en un único proceso y el dict es compartido.

Estructura de cada entrada:
{
    "estado": "esperando_cedula",
    "canal":  "whatsapp" | "messenger",
    "ts":     timestamp de creación  (para TTL)
}

TTL por defecto: 10 minutos. Si el usuario no termina el flujo
en ese tiempo, su estado se descarta y empieza de nuevo.
"""
import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Almacén principal ────────────────────────────────────────────────────────
# Clave: recipient (str)
# Valor: dict con estado, canal y timestamp
_store: dict[str, dict] = {}

TTL_SEGUNDOS = 600  # 10 minutos


# ── Escritura / lectura ───────────────────────────────────────────────────────

def set_estado(recipient: str, estado: str, canal: str, extra: dict = None):
    """Guarda el estado temporal de un usuario."""
    _limpiar_expirados()
    entry = {
        "estado": estado,
        "canal": canal,
        "ts": time.time(),
    }
    if extra:
        entry.update(extra)
    _store[recipient] = entry
    logger.debug("temp_state SET %s → %s", recipient, estado)


def get_estado(recipient: str) -> Optional[dict]:
    """Retorna el estado del usuario o None si no existe / expiró."""
    entry = _store.get(recipient)
    if entry is None:
        return None
    if time.time() - entry["ts"] > TTL_SEGUNDOS:
        del _store[recipient]
        logger.debug("temp_state EXPIRED %s", recipient)
        return None
    return entry


def clear_estado(recipient: str):
    """Elimina el estado temporal de un usuario."""
    _store.pop(recipient, None)
    logger.debug("temp_state CLEAR %s", recipient)


def tiene_estado(recipient: str) -> bool:
    return get_estado(recipient) is not None


# ── Limpieza periódica ────────────────────────────────────────────────────────

def _limpiar_expirados():
    """
    Elimina entradas expiradas. Se llama automáticamente en cada SET
    para evitar que el dict crezca indefinidamente con clientes que
    nunca completaron el flujo.
    """
    ahora = time.time()
    expirados = [k for k, v in _store.items() if ahora - v["ts"] > TTL_SEGUNDOS]
    for k in expirados:
        del _store[k]
    if expirados:
        logger.debug("temp_state: %d entradas expiradas eliminadas", len(expirados))


def tamanio() -> int:
    """Retorna cuántos usuarios tienen estado activo (útil para monitoreo)."""
    return len(_store)
