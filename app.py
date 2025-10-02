import os
import aiomysql
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()  # Carga variables del .env

app = FastAPI(title="Tuanis RP Access API")

# --- Pool global (una sola vez) ---
pool: aiomysql.Pool | None = None

async def create_pool():
    return await aiomysql.create_pool(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        db=os.getenv("DB_NAME"),
        autocommit=True,
        minsize=1,
        maxsize=30,
        pool_recycle=280,
        connect_timeout=15,
    )

@app.on_event("startup")
async def on_startup():
    global pool
    pool = await create_pool()

@app.on_event("shutdown")
async def on_shutdown():
    global pool
    if pool:
        pool.close()
        await pool.wait_closed()

# --- Modelos de respuesta ---
class CheckResponse(BaseModel):
    exists: bool
    cedula: str | None = None
    by: str  # "userid" o "username"

# --- Endpoints básicos para probar ---
@app.get("/health")
async def health():
    return {"ok": True, "service": "tuanis-access-api"}

@app.get("/db/ping")
async def db_ping():
    global pool
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                await cur.fetchone()
        return {"db_ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

# --- Verificar por UserId (recomendado) ---
@app.get("/check_user/{user_id}", response_model=CheckResponse)
async def check_user_by_id(user_id: int):
    """
    Busca en la tabla 'cedulas' por 'usuario_roblox' == user_id (guardado como texto).
    Recomendado: almacenar SIEMPRE el UserId, no el username.
    """
    global pool
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                # usuario_roblox es VARCHAR(100), comparamos con str(user_id)
                await cur.execute(
                    "SELECT cedula FROM cedulas WHERE usuario_roblox=%s LIMIT 1",
                    (str(user_id),),
                )
                row = await cur.fetchone()
        return CheckResponse(exists=row is not None, cedula=row[0] if row else None, by="userid")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

# --- (Opcional) Verificar por Username (si tu tabla tiene usernames) ---
@app.get("/check_username/{username}", response_model=CheckResponse)
async def check_user_by_username(username: str):
    """
    Úsalo solo si en 'usuario_roblox' guardaste el NOMBRE de usuario.
    (Lo ideal es migrar a UserId para evitar cambios de nombre).
    """
    global pool
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT cedula FROM cedulas WHERE usuario_roblox=%s LIMIT 1",
                    (username,),
                )
                row = await cur.fetchone()
        return CheckResponse(exists=row is not None, cedula=row[0] if row else None, by="username")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

