import aiohttp
import os


async def send_whatsapp_message(numero, message, opcion, language_code="en_US"):
    url = os.getenv("URL_WPP")
    headers = {
        "Authorization": f"Bearer {os.getenv('TOKEN_WHATSAPP')}",
        "Content-Type": "application/json",
    }
    payload = None

    if opcion == 0:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "text",
            "text": {"preview_url": False, "body": message},
        }
    elif opcion == 1:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "Nos puedes ayudar con tu documento de identidad"},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": "OPCION_CEDULA", "title": "CEDULA"}},
                        {"type": "reply", "reply": {"id": "OPCION_RUC", "title": "RUC"}},
                    ]
                },
            },
        }
    elif opcion == 2:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "Aceptas el uso de informacion de la empresa GONET para la asistencia virtual"},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": "ASISTENCIA_ACEPTO", "title": "ACEPTO"}}
                    ]
                },
            },
        }
    elif opcion == 3:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "Selecciona una de las opciones"},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": "OPCION_NUEVO_SERVICIO", "title": "CONTRATAR SERVICIO"}},
                        {"type": "reply", "reply": {"id": "OPCION_TECNICO", "title": "SERVICIO TECNICO"}},
                    ]
                },
            },
        }
    elif opcion == 4:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "Selecciona una de las opciones"},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": "OPCION_CLI", "title": "SOY CLIENTE"}},
                        {"type": "reply", "reply": {"id": "OPCION_INFORMACION", "title": "INFORMACION"}},
                    ]
                },
            },
        }
    elif opcion == 5:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "¿Deseas regresar?"},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": "REGRESAR_INICIO", "title": "REGRESAR A MENU"}}
                    ]
                },
            },
        }
    elif opcion == 222:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": "Para GONET es importante conocer tu opinión acerca del trato recibido. Por favor selecciona el nivel de satisfaccion."},
                "action": {
                    "button": "Calificaciones",
                    "sections": [
                        {
                            "title": "Servicios",
                            "rows": [
                                {"id": "5", "title": "Excelente"},
                                {"id": "4", "title": "Muy Buena"},
                                {"id": "3", "title": "Buena"},
                                {"id": "2", "title": "Regular"},
                                {"id": "1", "title": "Mala"},
                            ],
                        }
                    ],
                },
            },
        }
    elif opcion == 3434:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "Si no tiene acceso al codigo puede comunicarse con un asesor directamente"},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": "OPCION_ASISTENCIA", "title": "ASESOR HUMANO"}}
                    ]
                },
            },
        }
    elif opcion == 5555:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "Si quieres asistencia directa, da click en el siguiente botón."},
                "action": {
                    "buttons": [
                        {"type": "reply", "reply": {"id": "OPCION_ASISTENCIA", "title": "ASISTENCIA"}}
                    ]
                },
            },
        }

    if payload is None:
        return

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(response.status)
        except aiohttp.ClientConnectorError as e:
            print("Connection Error", str(e))


async def send_whatsapp_message_buttons(numero, message, opcion, buttons, language_code="en_US"):
    url = os.getenv("URL_WPP")
    headers = {
        "Authorization": f"Bearer {os.getenv('TOKEN_WHATSAPP')}",
        "Content-Type": "application/json",
    }
    payload = None

    if opcion == 0:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "text",
            "text": {"preview_url": False, "body": message},
        }
    elif opcion == 1:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": "opciones"},
                "action": {"buttons": buttons},
            },
        }
    elif opcion == 5:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "interactive",
            "interactive": {
                "type": "list",
                "body": {"text": message},
                "action": {
                    "button": "Ver opciones",
                    "sections": [{"title": "Servicios", "rows": buttons}],
                },
            },
        }

    if payload is None:
        return

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(response.status)
        except aiohttp.ClientConnectorError as e:
            print("Connection Error", str(e))


async def send_whatsapp_media(numero, message, opcion, language_code="en_US"):
    url = os.getenv("URL_WPP")
    headers = {
        "Authorization": f"Bearer {os.getenv('TOKEN_WHATSAPP')}",
        "Content-Type": "application/json",
    }
    if opcion == 0:
        payload = {"messaging_product": "whatsapp", "to": numero, "type": "image", "image": {"link": message}}
    elif opcion == 1:
        payload = {"messaging_product": "whatsapp", "to": numero, "type": "image", "image": {"id": message}}
    else:
        return

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(response.status)
        except aiohttp.ClientConnectorError as e:
            print("Connection Error", str(e))


async def get_url_download(media_id):
    url_info = f"https://graph.facebook.com/v22.0/{media_id}"
    headers = {"Authorization": f"Bearer {os.getenv('TOKEN_WHATSAPP')}"}
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url_info, headers=headers) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(response.status)
        except aiohttp.ClientConnectorError as e:
            print("Connection Error", str(e))
