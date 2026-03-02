"""
app.py
──────
Punto de entrada principal. Usa Quart (async Flask).
Captura el event loop principal en startup para que
APScheduler pueda despachar corrutinas al loop correcto.
"""
import asyncio
import logging
from quart import Quart
from quart_cors import cors
from dotenv import load_dotenv

import config.db as db_config
from config.db import init_db
from routes.webhook import webhk
from routes.message import sms

load_dotenv()
logging.basicConfig(level=logging.INFO)


def create_app() -> Quart:
    app = Quart(__name__)
    app = cors(app, allow_origin="*")

    app.register_blueprint(webhk, url_prefix="/")
    app.register_blueprint(sms, url_prefix="/")

    @app.before_serving
    async def startup():
        # ── CRÍTICO: guardar el loop de Quart para que el scheduler
        #             pueda enviar corrutinas a él sin crear loops nuevos.
        db_config.main_loop = asyncio.get_event_loop()
        try:
            await init_db()
            logging.info("Base de datos inicializada correctamente.")
        except Exception as e:
            logging.error("Error al inicializar la base de datos: %s", e)
            # No relanzamos: el servidor arranca aunque la BD no esté lista.

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
