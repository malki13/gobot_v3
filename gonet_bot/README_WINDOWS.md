# Gonet Bot — Instalación en Windows (sin Docker)

## Errores que se corrigieron

### 1. "Future attached to a different loop" (ERROR PRINCIPAL)
**Causa:** APScheduler llama los jobs en hilos separados. El código usaba
`asyncio.run()` que crea un **loop nuevo** cada vez, pero el engine de
SQLAlchemy (asyncpg) ya está vinculado al loop de Quart. Al mezclar loops,
asyncpg explota.

**Solución:** Capturar el loop de Quart en `startup()` y guardarlo en
`config.db.main_loop`. Los wrappers del scheduler usan
`asyncio.run_coroutine_threadsafe(coro, main_loop)` en lugar de
`asyncio.run()`.

### 2. "ConnectionRefusedError" al arrancar
**Causa:** `init_db()` se ejecutaba en startup y si la BD no estaba lista,
tumbaba el servidor.

**Solución:** Envolver en try/except — el servidor arranca aunque la BD no
responda en ese instante.

### 3. `request.get_json()` sin await (Quart)
**Causa:** En Quart (a diferencia de Flask), `request.get_json()` es una
corrutina y debe ser awaited.

**Solución:** Cambiado a `data = await request.get_json()` en todas las rutas.

### 4. Flask → Quart
El proyecto ya usaba Quart en producción (visible en los trazos de error),
pero `requirements.txt` tenía Flask. Se unificó todo a Quart.

---

## Requisitos previos

- Python 3.11 (recomendado) — https://www.python.org/downloads/
- PostgreSQL 14+ corriendo localmente — https://www.postgresql.org/download/windows/

---

## Pasos de instalación en Windows

### 1. Crear entorno virtual
```cmd
cd C:\ruta\a\gonet_bot
python -m venv venv
venv\Scripts\activate
```

### 2. Instalar dependencias
```cmd
pip install -r requirements.txt
```

### 3. Configurar variables de entorno
Copia `.env.example` a `.env` y rellena los valores:
```cmd
copy .env.example .env
notepad .env
```

Variables mínimas para que arranque:
```
DATABASE_URL=postgresql+asyncpg://postgres:TU_PASSWORD@localhost:5432/gonet_db
VERIFY_TOKEN=cualquier_texto_secreto
TIME_INACTIVE_CHAT=30
TIME_INACTIVE_CHAT_IA=20
SEND_INACTIVE_CHAT=1
UPDATE_INACTIVE_CHAT=1.5
```

### 4. Crear la base de datos en PostgreSQL
Abre psql o pgAdmin y ejecuta:
```sql
CREATE DATABASE gonet_db;
```
Las tablas se crean automáticamente al arrancar el servidor.

### 5. Correr el servidor

**Opción A — Desarrollo (recarga automática):**
```cmd
hypercorn app:app --bind 0.0.0.0:5000 --reload
```

**Opción B — Producción (múltiples workers):**
```cmd
hypercorn app:app --bind 0.0.0.0:5000 --workers 2
```

**Opción C — Debug rápido:**
```cmd
python app.py
```

---

## Verificar que funciona

```cmd
curl http://localhost:5000/?hub.mode=subscribe^
  ^&hub.verify_token=TU_VERIFY_TOKEN^
  ^&hub.challenge=12345
```
Debe devolver `12345`.

---

## Estructura del proyecto

```
gonet_bot/
├── app.py                  ← Entrada principal (Quart)
├── requirements.txt
├── .env                    ← Tu configuración (NO subir a git)
├── .env.example            ← Plantilla
├── config/
│   ├── __init__.py
│   └── db.py               ← Engine SQLAlchemy + main_loop
├── models/
│   ├── usuario.py
│   ├── calificaciones.py
│   ├── crud_usuario.py
│   └── crud_calificaciones.py
├── functions/
│   ├── cron_update.py      ← Scheduler CORREGIDO
│   ├── whatsapp.py
│   ├── messenger.py
│   ├── ia_message.py
│   ├── odoo_message.py
│   ├── send_whatsapp.py
│   ├── send_messenger.py
│   ├── correo.py
│   └── data_validate.py
└── routes/
    ├── webhook.py
    └── message.py
```

---

## Problemas comunes en Windows

### "Event loop is closed" al salir
Normal en Windows con asyncio. No afecta el funcionamiento.

### Puerto 5000 ocupado
```cmd
netstat -ano | findstr :5000
taskkill /PID <el_pid> /F
```

### SSL error con PostgreSQL
Añade `?ssl=disable` al final de DATABASE_URL:
```
DATABASE_URL=postgresql+asyncpg://postgres:pass@localhost:5432/gonet_db?ssl=disable
```
