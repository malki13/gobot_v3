from quart import Blueprint, request
import os
from functions.whatsapp import handle_whatsapp
from functions.messenger import handle_facebook

webhk = Blueprint("webhook", __name__)


@webhk.route("/", methods=["GET"])
async def verify():
    """Verifica el webhook con el token de verificación."""
    args = request.args
    if (
        args.get("hub.mode") == "subscribe"
        and args.get("hub.verify_token") == os.getenv("VERIFY_TOKEN")
    ):
        return args.get("hub.challenge"), 200
    return "Error de verificación", 403


@webhk.route("/", methods=["POST"])
async def webhook():
    """Recibe los mensajes enviados a la página."""
    try:
        data = await request.get_json()
        if not data:
            return "EVENT_RECEIVED", 400

        object_type = data.get("object")
        entries = data.get("entry")

        if not object_type or not entries:
            return "EVENT_RECEIVED", 400

        if object_type == "page":
            return await handle_facebook(entries)
        elif object_type == "whatsapp_business_account":
            return handle_whatsapp(entries)

        return "EVENT_RECEIVED", 400
    except Exception as e:
        import logging
        logging.error("Error in webhook: %s", e)
        return "EVENT_RECEIVED", 400
