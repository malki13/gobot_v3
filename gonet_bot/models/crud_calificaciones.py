from models.calificaciones import CalificacionesRed
from functions import user_cache
import logging

logger = logging.getLogger(__name__)


async def insertar_calificacion_async(db, identificacion, calificacion, recipient, canal, internal_user):
    try:
        usuario = CalificacionesRed(
            identificacion=identificacion,
            calificacion=calificacion,
            recipient=recipient,
            canal=canal,
            internal_user=internal_user,
            bot="gonet",
        )
        db.add(usuario)
        await db.commit()
        return True
    except Exception as e:
        # BD no disponible → guardar pendiente en cache para sync posterior
        logger.warning("insertar_calificacion_async: BD no disponible, guardando pendiente. %s", e)
        user_cache.add_pending_rating(identificacion, calificacion, recipient, canal, internal_user)
        return False
