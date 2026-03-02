import aiohttp
import os


async def send_facebook_message(recipient_id, message_text, option):
    url = os.getenv("URL_MSG")
    headers = {
        "Authorization": f"Bearer {os.getenv('PAGE_ACCESS_TOKEN')}",
        "Content-Type": "application/json",
    }

    if option == 0:
        message = {"text": message_text}
    elif option == 1:
        message = {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Selecciona una de las opciones",
                    "buttons": [
                        {"type": "postback", "title": "SOY CLIENTE", "payload": "OPCION_CLI"},
                        {"type": "postback", "title": "INFORMACION", "payload": "OPCION_INFORMACION"},
                    ],
                },
            }
        }
    elif option == 2:
        message = {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Selecciona una de las opciones",
                    "buttons": [
                        {"type": "postback", "title": "CONTRATAR SERVICIO", "payload": "OPCION_NUEVO_SERVICIO"},
                        {"type": "postback", "title": "SERVICIO TECNICO", "payload": "OPCION_TECNICO"},
                    ],
                },
            }
        }
    elif option == 3:
        message = {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Aceptas el uso de informacion de la empresa GONET para la asistencia virtual",
                    "buttons": [{"type": "postback", "title": "ACEPTO", "payload": "ASISTENCIA_ACEPTO"}],
                },
            }
        }
    elif option == 4:
        message = {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Puedes elegir estas opciones",
                    "buttons": [
                        {"type": "postback", "title": "CLIENTE", "payload": "OPCION_CLIENTE"},
                        {"type": "postback", "title": "NO_CLIENTE", "payload": "OPCION_NO_CLIENTE"},
                    ],
                },
            }
        }
    elif option == 5:
        message = {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Desea regresar al menu ?",
                    "buttons": [{"type": "postback", "title": "REGRESAR A MENU", "payload": "REGRESAR_INICIO"}],
                },
            }
        }
    elif option == 3434:
        message = {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Si no tiene acceso al codigo puede comunicarse con un asesor directamente",
                    "buttons": [{"type": "postback", "title": "ASESOR HUMANO", "payload": "OPCION_ASISTENCIA"}],
                },
            }
        }
    elif option == 5555:
        message = {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "button",
                    "text": "Si quieres asistencia directa, da click en el siguiente botón.",
                    "buttons": [{"type": "postback", "title": "ASISTENCIA DIRECTA", "payload": "OPCION_ASISTENCIA"}],
                },
            }
        }
    else:
        message = {"text": "Vuelve a enviar Tu mensaje"}

    async with aiohttp.ClientSession() as session:
        payload = {"recipient": {"id": recipient_id}, "message": message}
        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(response.status)
        except aiohttp.ClientConnectorError as e:
            print("Connection Error", str(e))


async def send_facebook_buttons(recipient_id, buttons, option):
    url = os.getenv("URL_MSG")
    headers = {
        "Authorization": f"Bearer {os.getenv('PAGE_ACCESS_TOKEN')}",
        "Content-Type": "application/json",
    }
    if option == 1:
        message = {
            "recipient": {"id": recipient_id},
            "message": {
                "attachment": {
                    "type": "template",
                    "payload": {"template_type": "generic", "elements": buttons},
                }
            },
        }
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(url, json=message, headers=headers) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        print(response.status)
            except aiohttp.ClientConnectorError as e:
                print("Connection Error", str(e))


async def senf_list_calificaciones(recipient_id):
    payload = {
        "recipient": {"id": recipient_id},
        "message": {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "generic",
                    "elements": [
                        {"title": "Excelente", "buttons": [{"type": "postback", "title": "Calificar", "payload": "5"}]},
                        {"title": "Muy Buena", "buttons": [{"type": "postback", "title": "Calificar", "payload": "4"}]},
                        {"title": "Buena", "buttons": [{"type": "postback", "title": "Calificar", "payload": "3"}]},
                        {"title": "Regular", "buttons": [{"type": "postback", "title": "Calificar", "payload": "2"}]},
                        {"title": "Mala", "buttons": [{"type": "postback", "title": "Calificar", "payload": "1"}]},
                    ],
                },
            }
        },
    }
    url = os.getenv("URL_MSG")
    headers = {
        "Authorization": f"Bearer {os.getenv('PAGE_ACCESS_TOKEN')}",
        "Content-Type": "application/json",
    }
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 200:
                    return await response.text()
                else:
                    print(response.status)
        except aiohttp.ClientConnectorError as e:
            print("Connection Error", str(e))
