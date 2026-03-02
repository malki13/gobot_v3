import aiohttp
import os


async def send_message_odoo(cliente_id, message, cedula, canal, internal_user, channel_id, group, tipo):
    try:
        url = os.getenv("URL_ODOO_CHAT")
        payload = {
            "token": "mi_public_token",
            "client_email": "prueba3@gonet.ec",
            "vat": cedula,
            "message": message,
            "internal_user": int(internal_user) if internal_user else "",
            "channel_id": int(channel_id) if channel_id else "",
            "chanel": canal,
            "recipient": cliente_id,
            "group": group,
            "origen": "gonet",
            "tipo": tipo,
        }
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(url, json=payload) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        print(response.status)
            except aiohttp.ClientConnectorError as e:
                print("Connection Error", str(e))
    except Exception as e:
        print("Error", e)
