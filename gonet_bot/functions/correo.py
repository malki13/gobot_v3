import os
import random
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests
from dotenv import load_dotenv

from config.db import AsyncSessionLocal
from models.crud_usuario import actualizar_usuario_otp_async

load_dotenv()


async def get_correo(texto):
    url = "http://172.30.3.29:5000/sql2"
    try:
        respuesta = requests.get(url, params={"texto": texto})
        respuesta.raise_for_status()
        return respuesta.json()
    except requests.RequestException as e:
        print("Error en la solicitud:", e)
        return None


async def validate_client(cedula):
    try:
        resultado = await get_correo(cedula)
        print(resultado)
        return len(resultado["results"]) > 0
    except Exception as e:
        print(e)
        return False


async def generar_codigo_otp(longitud=6):
    if longitud <= 0:
        raise ValueError("La longitud debe ser mayor a cero")
    return "".join([str(random.randint(0, 9)) for _ in range(longitud)])


async def send_codigo_otp(cedula, numero_to, red):
    resultado = await get_correo(cedula)
    if len(resultado["results"]) > 0:
        codigo = await generar_codigo_otp()

        async with AsyncSessionLocal() as db:
            await actualizar_usuario_otp_async(db, numero_to, red, codigo)

        smtp_user = os.getenv("smtp_user")
        msg = MIMEMultipart()
        msg["From"] = smtp_user
        msg["To"] = str(resultado["results"][0]["cliente_email"])
        msg["Subject"] = "CODIGO BOT GONET"

        body = (
            f"Estimado/a,\n\nEste correo se generó con su código de verificación "
            f"para el acceso al bot de Gonet.\n\n {codigo} \n\nSaludos."
        )
        msg.attach(MIMEText(body, "plain"))

        try:
            with smtplib.SMTP_SSL(os.getenv("smtp_server"), os.getenv("smtp_port")) as server:
                server.login(smtp_user, os.getenv("smtp_password"))
                server.sendmail(msg["From"], msg["To"], msg.as_string())
                return f"Se envio un codigo de verificacion al correo registrado en su contrato con la cedula: {cedula}"
        except Exception as e:
            print(f"Error al enviar el correo: {e}")
            return "Se ha producido un error al enviar el correo electrónico, comuníquese con el soporte de Gonet"
    else:
        return f"No se encuentra un usuario registrado con la cedula: {cedula}"
