# """
# user_cache.py
# ─────────────
# Espejo en memoria del estado de usuario.

# Propósito:
#   1. Cuando la BD está activa  → cache se actualiza en cada escritura (espejo)
#   2. Cuando la BD cae          → se lee/escribe solo en cache
#   3. Cuando la BD vuelve       → sync_pending() escribe en BD todo lo pendiente

# Estructura de cada entrada en _cache:
#   {
#     "identificacion": str | None,
#     "activo":         bool,
#     "activo_ia":      bool,
#     "internal_user":  int | None,
#     "channel_id":     int | None,
#     "session_id":     str | None,
#     "grupo":          str | None,
#     "menu_id":        str,
#     "valido":         bool,
#     "otp":            str | None,
#     "red":            str,
#     "recipient":      str,
#     "_pending":       bool,   # True = no se ha podido escribir en BD
#     "_ts":            float,  # timestamp última actualización
#   }

# La clave del cache es (recipient, red).

# _pending_ratings guarda calificaciones que no pudieron insertarse en BD:
#   [{ "identificacion", "calificacion", "recipient", "canal", "internal_user", "bot", "_ts" }]
# """
# import time
# import random
# import logging
# from typing import Optional

# logger = logging.getLogger(__name__)

# # ── Almacén principal ────────────────────────────────────────────────────────
# _cache: dict[tuple, dict] = {}
# TTL = 3600  # 1 hora

# # ── Calificaciones pendientes ─────────────────────────────────────────────────
# _pending_ratings: list[dict] = []


# # ── Lectura ───────────────────────────────────────────────────────────────────

# def get(recipient: str, red: str) -> Optional[dict]:
#     key = (recipient, red)
#     entry = _cache.get(key)
#     if entry is None:
#         return None
#     if time.time() - entry["_ts"] > TTL:
#         del _cache[key]
#         return None
#     return entry


# def get_by_channel_id(channel_id: int) -> Optional[dict]:
#     """Busca una entrada en cache por channel_id. Retorna la primera coincidencia."""
#     if channel_id is None:
#         return None
#     for entry in _cache.values():
#         if entry.get("channel_id") == channel_id:
#             return entry
#     return None


# def exists(recipient: str, red: str) -> bool:
#     return get(recipient, red) is not None


# # ── Escritura ─────────────────────────────────────────────────────────────────

# def upsert(recipient: str, red: str, pending: bool = False, **fields):
#     """Crea o actualiza una entrada en cache."""
#     _limpiar_expirados()
#     key = (recipient, red)
#     existing = _cache.get(key, {})
#     existing.update(fields)
#     existing.update({
#         "recipient": recipient,
#         "red": red,
#         "_ts": time.time(),
#         "_pending": pending or existing.get("_pending", False),
#     })
#     existing.setdefault("identificacion", None)
#     existing.setdefault("activo", False)
#     existing.setdefault("activo_ia", False)
#     existing.setdefault("internal_user", None)
#     existing.setdefault("channel_id", None)
#     existing.setdefault("session_id", str(random.randint(0, 100000)))
#     existing.setdefault("grupo", None)
#     existing.setdefault("menu_id", "1")
#     existing.setdefault("valido", False)
#     existing.setdefault("otp", None)
#     _cache[key] = existing


# def mark_synced(recipient: str, red: str):
#     key = (recipient, red)
#     if key in _cache:
#         _cache[key]["_pending"] = False


# def get_pending() -> list[dict]:
#     ahora = time.time()
#     return [
#         v for v in _cache.values()
#         if v.get("_pending") and (ahora - v["_ts"]) <= TTL
#     ]


# # ── Calificaciones pendientes ─────────────────────────────────────────────────

# def add_pending_rating(identificacion, calificacion, recipient, canal, internal_user):
#     """Guarda una calificación que no se pudo insertar en BD."""
#     _pending_ratings.append({
#         "identificacion": identificacion,
#         "calificacion": calificacion,
#         "recipient": recipient,
#         "canal": canal,
#         "internal_user": internal_user,
#         "bot": "gonet",
#         "_ts": time.time(),
#     })
#     logger.info("Calificación pendiente guardada para %s", recipient)


# def get_pending_ratings() -> list[dict]:
#     """Retorna calificaciones pendientes (máx 24h)."""
#     ahora = time.time()
#     return [r for r in _pending_ratings if ahora - r["_ts"] <= 86400]


# def clear_pending_rating(idx: int):
#     """Elimina una calificación pendiente por índice tras sincronizar."""
#     if 0 <= idx < len(_pending_ratings):
#         _pending_ratings.pop(idx)


# # ── Conversión al formato de validar_contacto_activo_async ───────────────────

# def to_row(entry: dict) -> tuple:
#     return (
#         0,
#         entry.get("identificacion"),
#         entry.get("activo", False),
#         entry.get("internal_user"),
#         entry.get("channel_id"),
#         entry.get("session_id"),
#         entry.get("activo_ia", False),
#         entry.get("grupo"),
#         entry.get("session_id"),
#         entry.get("menu_id", "1"),
#         entry.get("valido", False),
#         entry.get("otp"),
#     )


# def to_result(recipient: str, red: str) -> list:
#     entry = get(recipient, red)
#     if entry is None:
#         return []
#     return [to_row(entry)]


# # ── Limpieza ──────────────────────────────────────────────────────────────────

# def limpiar_expirados():
#     ahora = time.time()
#     expirados = [k for k, v in _cache.items() if ahora - v["_ts"] > TTL]
#     for k in expirados:
#         del _cache[k]
#     if expirados:
#         logger.debug("user_cache: %d entradas expiradas eliminadas", len(expirados))


# def tamanio() -> int:
#     return len(_cache)

# """
# Propósito:
#   1. Cuando la BD está activa  → cache se actualiza en cada escritura (espejo)
#   2. Cuando la BD cae          → se lee/escribe solo en cache
#   3. Cuando la BD vuelve       → sync_pending() escribe en BD todo lo pendiente

# Estructura de cada entrada en _cache:
#   {
#     "identificacion": str | None,
#     "activo":         bool,
#     "activo_ia":      bool,
#     "internal_user":  int | None,
#     "channel_id":     int | None,
#     "session_id":     str | None,
#     "grupo":          str | None,
#     "menu_id":        str,
#     "valido":         bool,
#     "otp":            str | None,
#     "red":            str,
#     "recipient":      str,
#     "_pending":       bool,   # True = no se ha podido escribir en BD
#     "_ts":            float,  # timestamp última actualización
#   }

# La clave del cache es (recipient, red).
# """
# import time
# import random
# import logging
# from typing import Optional

# logger = logging.getLogger(__name__)

# # ── Almacén principal ────────────────────────────────────────────────────────
# _cache: dict[tuple, dict] = {}

# TTL = 3600  # 1 hora — entradas no usadas se descartan


# # ── Lectura ───────────────────────────────────────────────────────────────────

# def get(recipient: str, red: str) -> Optional[dict]:
#     key = (recipient, red)
#     entry = _cache.get(key)
#     if entry is None:
#         return None
#     if time.time() - entry["_ts"] > TTL:
#         del _cache[key]
#         return None
#     return entry


# def exists(recipient: str, red: str) -> bool:
#     return get(recipient, red) is not None


# # ── Escritura ─────────────────────────────────────────────────────────────────

# def upsert(recipient: str, red: str, pending: bool = False, **fields):
#     """Crea o actualiza una entrada en cache."""
#     key = (recipient, red)
#     existing = _cache.get(key, {})
#     existing.update(fields)
#     existing.update({
#         "recipient": recipient,
#         "red": red,
#         "_ts": time.time(),
#         "_pending": pending or existing.get("_pending", False),
#     })
#     # Asegurar campos mínimos con defaults
#     existing.setdefault("identificacion", None)
#     existing.setdefault("activo", False)
#     existing.setdefault("activo_ia", False)
#     existing.setdefault("internal_user", None)
#     existing.setdefault("channel_id", None)
#     existing.setdefault("session_id", str(random.randint(0, 100000)))
#     existing.setdefault("grupo", None)
#     existing.setdefault("menu_id", "1")
#     existing.setdefault("valido", False)
#     existing.setdefault("otp", None)
#     _cache[key] = existing


# def mark_synced(recipient: str, red: str):
#     """Marca una entrada como sincronizada con la BD."""
#     key = (recipient, red)
#     if key in _cache:
#         _cache[key]["_pending"] = False


# def get_pending() -> list[dict]:
#     """Retorna todas las entradas que no se han podido escribir en BD."""
#     ahora = time.time()
#     return [
#         v for v in _cache.values()
#         if v.get("_pending") and (ahora - v["_ts"]) <= TTL
#     ]


# # ── Conversión al formato de validar_contacto_activo_async ───────────────────
# # validar_contacto_activo_async retorna filas con índices:
# # 0=id, 1=identificacion, 2=activo, 3=internal_user, 4=channel_id,
# # 5=session_id, 6=activo_ia, 7=grupo, 8=session_id, 9=menu_id, 10=valido, 11=otp

# def to_row(entry: dict) -> tuple:
#     """Convierte entrada de cache al mismo formato que retorna la BD."""
#     return (
#         0,                              # 0: id (desconocido)
#         entry.get("identificacion"),    # 1
#         entry.get("activo", False),     # 2
#         entry.get("internal_user"),     # 3
#         entry.get("channel_id"),        # 4
#         entry.get("session_id"),        # 5
#         entry.get("activo_ia", False),  # 6
#         entry.get("grupo"),             # 7
#         entry.get("session_id"),        # 8 (repetido igual que en BD)
#         entry.get("menu_id", "1"),      # 9
#         entry.get("valido", False),     # 10
#         entry.get("otp"),               # 11
#     )


# def to_result(recipient: str, red: str) -> list:
#     """
#     Retorna [row] compatible con el resultado de validar_contacto_activo_async,
#     o [] si no hay entrada en cache.
#     """
#     entry = get(recipient, red)
#     if entry is None:
#         return []
#     return [to_row(entry)]


# # ── Limpieza ──────────────────────────────────────────────────────────────────

# def limpiar_expirados():
#     ahora = time.time()
#     expirados = [k for k, v in _cache.items() if ahora - v["_ts"] > TTL]
#     for k in expirados:
#         del _cache[k]
#     if expirados:
#         logger.debug("user_cache: %d entradas expiradas eliminadas", len(expirados))


# def tamanio() -> int:
#     return len(_cache)


"""
user_cache.py
─────────────
Espejo en memoria del estado de usuario.
"""
import time
import random
import logging
from typing import Optional

logger = logging.getLogger(__name__)

_cache: dict[tuple, dict] = {}
TTL = 3600  # 1 hora

_pending_ratings: list[dict] = []


# ── Limpieza (declarada primero para que upsert pueda llamarla) ───────────────

def limpiar_expirados():
    ahora = time.time()
    expirados = [k for k, v in _cache.items() if ahora - v["_ts"] > TTL]
    for k in expirados:
        del _cache[k]
    if expirados:
        logger.debug("user_cache: %d entradas expiradas eliminadas", len(expirados))


# ── Lectura ───────────────────────────────────────────────────────────────────

def get(recipient: str, red: str) -> Optional[dict]:
    key = (recipient, red)
    entry = _cache.get(key)
    if entry is None:
        return None
    if time.time() - entry["_ts"] > TTL:
        del _cache[key]
        return None
    return entry


def get_by_channel_id(channel_id: int) -> Optional[dict]:
    if channel_id is None:
        return None
    for entry in _cache.values():
        if entry.get("channel_id") == channel_id:
            return entry
    return None


def exists(recipient: str, red: str) -> bool:
    return get(recipient, red) is not None


# ── Escritura ─────────────────────────────────────────────────────────────────

def upsert(recipient: str, red: str, pending: bool = False, **fields):
    limpiar_expirados()  # ← ahora está declarada arriba, sin problema
    key = (recipient, red)
    existing = _cache.get(key, {})
    existing.update(fields)
    existing.update({
        "recipient": recipient,
        "red": red,
        "_ts": time.time(),
        "_pending": pending or existing.get("_pending", False),
    })
    existing.setdefault("identificacion", None)
    existing.setdefault("activo", False)
    existing.setdefault("activo_ia", False)
    existing.setdefault("internal_user", None)
    existing.setdefault("channel_id", None)
    existing.setdefault("session_id", str(random.randint(0, 100000)))
    existing.setdefault("grupo", None)
    existing.setdefault("menu_id", "1")
    existing.setdefault("valido", False)
    existing.setdefault("otp", None)
    _cache[key] = existing


def mark_synced(recipient: str, red: str):
    key = (recipient, red)
    if key in _cache:
        _cache[key]["_pending"] = False


def get_pending() -> list[dict]:
    ahora = time.time()
    return [v for v in _cache.values() if v.get("_pending") and (ahora - v["_ts"]) <= TTL]


# ── Calificaciones pendientes ─────────────────────────────────────────────────

def add_pending_rating(identificacion, calificacion, recipient, canal, internal_user):
    _pending_ratings.append({
        "identificacion": identificacion,
        "calificacion": calificacion,
        "recipient": recipient,
        "canal": canal,
        "internal_user": internal_user,
        "bot": "gonet",
        "_ts": time.time(),
    })
    logger.info("Calificación pendiente guardada para %s", recipient)


def get_pending_ratings() -> list[dict]:
    ahora = time.time()
    return [r for r in _pending_ratings if ahora - r["_ts"] <= 86400]


def clear_pending_rating(idx: int):
    if 0 <= idx < len(_pending_ratings):
        _pending_ratings.pop(idx)


# ── Conversión al formato de validar_contacto_activo_async ───────────────────

def to_row(entry: dict) -> tuple:
    return (
        0,
        entry.get("identificacion"),
        entry.get("activo", False),
        entry.get("internal_user"),
        entry.get("channel_id"),
        entry.get("session_id"),
        entry.get("activo_ia", False),
        entry.get("grupo"),
        entry.get("session_id"),
        entry.get("menu_id", "1"),
        entry.get("valido", False),
        entry.get("otp"),
    )


def to_result(recipient: str, red: str) -> list:
    entry = get(recipient, red)
    if entry is None:
        return []
    return [to_row(entry)]


def tamanio() -> int:
    return len(_cache)