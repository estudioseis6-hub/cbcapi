# ============================================================
# AVISOS.PY — Notificaciones del Parte Diario en el teléfono del socio
#
# Definido con Emi (18-12-2026):
#   - Aviso de rutina: en cada cierre de turno ("Esmeralda · cerró el turno noche").
#   - ¡ALERTA!: cuando a la caja le falta plata (más que el margen aceptado) o la
#     facturación no alcanza ("Fisc.Insuf.").
# Cómo llega: el Parte Diario es una app instalable; al tocar "Activar avisos" el
# teléfono nos da una suscripción (push del navegador), que guardamos con la clave
# personal del socio (?k=). El cierre de turno de Google anota el aviso y, por un
# activador de Apps Script, lo manda acá con la lista de claves que pueden ver esa
# empresa (sale de la hoja Accesos). Acá se firma y se envía a cada teléfono.
#
# Las llaves del envío (VAPID) y la clave del cierre se generan una vez y quedan en
# la tabla avisos_config.
# ============================================================
import base64
import json
import secrets

from fastapi import APIRouter, HTTPException, Request

import db

router = APIRouter()

# Huella (sha256) de la clave que usa el script "Parte Diario Socios" para pedir envíos.
# La clave no está en el código: solo en ese script.
HUELLA_SCRIPT = "6e866b62162a57bb6b6d72e1179d6764c4e9449a2402d5ef75bdd8921c569813"


def _token_ok(t):
    import hashlib
    t = str(t or "")
    return bool(t) and (hashlib.sha256(t.encode()).hexdigest() == HUELLA_SCRIPT or t == _cfg("token_cierre"))


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def asegurar_esquema():
    conn = db.conectar(sistema=True)
    try:
        with conn.cursor() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS avisos_config (clave text PRIMARY KEY, valor text NOT NULL)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS avisos_suscripciones (
                endpoint text PRIMARY KEY, p256dh text NOT NULL, auth text NOT NULL,
                clave_socio text NOT NULL, creado timestamptz DEFAULT now(), ultimo_error text)""")
            cur.execute("SELECT valor FROM avisos_config WHERE clave='vapid_privada'")
            if not cur.fetchone():
                from cryptography.hazmat.primitives.asymmetric import ec
                from cryptography.hazmat.primitives import serialization
                k = ec.generate_private_key(ec.SECP256R1())
                priv = _b64(k.private_numbers().private_value.to_bytes(32, "big"))
                pub = _b64(k.public_key().public_bytes(serialization.Encoding.X962,
                                                       serialization.PublicFormat.UncompressedPoint))
                cur.execute("INSERT INTO avisos_config VALUES ('vapid_privada',%s),('vapid_publica',%s),('token_cierre',%s)",
                            (priv, pub, secrets.token_urlsafe(24)))
        conn.commit()
    finally:
        conn.close()


def _cfg(nombre):
    conn = db.conectar(sistema=True)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT valor FROM avisos_config WHERE clave=%s", (nombre,))
            r = cur.fetchone()
            return r["valor"] if r else None
    finally:
        conn.close()


@router.get("/avisos/vapid")
def vapid():
    return {"publica": _cfg("vapid_publica")}


@router.post("/avisos/suscribir")
async def suscribir(request: Request):
    d = await request.json()
    clave = str(d.get("clave") or "").strip()
    s = d.get("suscripcion") or {}
    keys = s.get("keys") or {}
    if not clave or not s.get("endpoint") or not keys.get("p256dh") or not keys.get("auth"):
        raise HTTPException(400, "Falta la clave o la suscripción.")
    conn = db.conectar(sistema=True)
    try:
        with conn.cursor() as cur:
            cur.execute("""INSERT INTO avisos_suscripciones (endpoint,p256dh,auth,clave_socio) VALUES (%s,%s,%s,%s)
                           ON CONFLICT (endpoint) DO UPDATE SET p256dh=EXCLUDED.p256dh, auth=EXCLUDED.auth,
                           clave_socio=EXCLUDED.clave_socio, ultimo_error=NULL""",
                        (s["endpoint"], keys["p256dh"], keys["auth"], clave))
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}


@router.post("/avisos/baja")
async def baja(request: Request):
    d = await request.json()
    conn = db.conectar(sistema=True)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM avisos_suscripciones WHERE endpoint=%s", (str(d.get("endpoint") or ""),))
        conn.commit()
    finally:
        conn.close()
    return {"ok": True}


@router.post("/avisos/enviar")
async def enviar(request: Request):
    """Lo llama el cierre de turno de Google. {token, claves:[...], avisos:[{tipo,titulo,cuerpo,url}]}"""
    d = await request.json()
    if not _token_ok(d.get("token")):
        raise HTTPException(403, "Token inválido.")
    claves = [str(c) for c in (d.get("claves") or []) if c]
    avisos = d.get("avisos") or []
    if not claves or not avisos:
        return {"enviados": 0}
    from pywebpush import webpush, WebPushException
    priv = _cfg("vapid_privada")
    conn = db.conectar(sistema=True)
    enviados, bajas = 0, []
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM avisos_suscripciones WHERE clave_socio = ANY(%s)", (claves,))
            subs = cur.fetchall()
        for s in subs:
            info = {"endpoint": s["endpoint"], "keys": {"p256dh": s["p256dh"], "auth": s["auth"]}}
            for a in avisos:
                try:
                    webpush(info, json.dumps(a, ensure_ascii=False), vapid_private_key=priv,
                            vapid_claims={"sub": "mailto:estudioseis.6@gmail.com"}, ttl=86400)
                    enviados += 1
                except WebPushException as e:
                    code = getattr(e.response, "status_code", None)
                    if code in (404, 410):
                        bajas.append(s["endpoint"])
                        break
                    with conn.cursor() as cur:
                        cur.execute("UPDATE avisos_suscripciones SET ultimo_error=%s WHERE endpoint=%s",
                                    (str(e)[:300], s["endpoint"]))
        with conn.cursor() as cur:
            for e in bajas:
                cur.execute("DELETE FROM avisos_suscripciones WHERE endpoint=%s", (e,))
        conn.commit()
    finally:
        conn.close()
    return {"enviados": enviados, "telefonos": len(subs), "bajas": len(bajas)}


@router.get("/avisos/estado")
def estado(token: str = ""):
    """Para el estudio: cuántos teléfonos hay por clave (pide el token del cierre)."""
    if not _token_ok(token):
        raise HTTPException(403, "Token inválido.")
    conn = db.conectar(sistema=True)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT clave_socio, count(*) n, max(creado) ultimo, max(ultimo_error) error FROM avisos_suscripciones GROUP BY 1")
            return cur.fetchall()
    finally:
        conn.close()


@router.get("/avisos/token")
def token_cierre(request: Request):
    """Solo el estudio: el token que va en el script del cierre de turno."""
    u = getattr(request.state, "usuario", None) or {}
    if u.get("rol") != "ESTUDIO":
        raise HTTPException(403, "Solo el estudio.")
    return {"token": _cfg("token_cierre")}
