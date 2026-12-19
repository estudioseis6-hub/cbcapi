# ============================================================
# AUTH.PY — Usuarios, ingreso y permisos del CBC
#
# Roles:
#   ESTUDIO         ve y hace todo, en todas las empresas (incluye administrar usuarios)
#   ADMINISTRACION  ve el CBC de su empresa y puede reabrir turnos de caja
#   CAJERO          solo la pantalla de Ventas: cargar y cerrar turnos en borrador
#   SOCIO           solo lectura
#
# Multi-empresa: el estudio entra a todas. Los demás tienen "accesos": una fila
# por empresa con su rol ahí (tabla accesos). En cada consulta vale el rol de
# la empresa elegida (encabezado X-Empresa).
#
# El control se enciende/apaga con la clave 'control_activo' de auth_config
# ('1' = encendido). Mientras está apagado, todo responde como antes y el login
# ya funciona, para poder crear usuarios antes de exigirlos.
#
# Token: base64(json) + "." + firma HMAC-SHA256 con un secreto guardado en la base.
# ============================================================
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from typing import List, Optional

import psycopg2
import db
from psycopg2.extras import RealDictCursor
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware

router = APIRouter()

ROLES = ("ESTUDIO", "ADMINISTRACION", "CAJERO", "SOCIO")
ROLES_EMPRESA = ("ADMINISTRACION", "CAJERO", "SOCIO")   # los que se asignan por empresa
DURACION_TOKEN = 14 * 24 * 3600          # 14 días
ITERACIONES = 200_000


def _conn():
    import db
    return db.conectar()


def asegurar_esquema():
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS usuarios (
                    id serial PRIMARY KEY,
                    nombre text NOT NULL,
                    usuario text NOT NULL UNIQUE,
                    clave_hash text NOT NULL,
                    rol text NOT NULL,
                    cajero text,
                    activo boolean NOT NULL DEFAULT true,
                    debe_cambiar boolean NOT NULL DEFAULT true,
                    creado timestamptz NOT NULL DEFAULT now()
                );
                CREATE TABLE IF NOT EXISTS auth_config (clave text PRIMARY KEY, valor text);
            """)
            cur.execute("INSERT INTO auth_config (clave, valor) VALUES ('secreto', %s) ON CONFLICT (clave) DO NOTHING",
                        (secrets.token_hex(32),))
            cur.execute("INSERT INTO auth_config (clave, valor) VALUES ('control_activo', '0') ON CONFLICT (clave) DO NOTHING")
            # Multi-empresa: cada persona tiene accesos (empresa + rol en esa empresa).
            # El estudio no necesita accesos: ve todas.
            cur.execute("""
                CREATE TABLE IF NOT EXISTS accesos (
                    usuario_id int NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
                    empresa_id int NOT NULL REFERENCES empresas(id),
                    rol text NOT NULL,
                    cajero text,
                    PRIMARY KEY (usuario_id, empresa_id)
                )""")
            cur.execute("SELECT 1 FROM auth_config WHERE clave = 'accesos_migrados'")
            if not cur.fetchone():
                # Los usuarios que ya existían quedan con acceso a Tavlon (empresa 1) con su rol de hoy
                cur.execute("""INSERT INTO accesos (usuario_id, empresa_id, rol, cajero)
                               SELECT id, 1, rol, cajero FROM usuarios WHERE rol <> 'ESTUDIO'
                               ON CONFLICT DO NOTHING""")
                cur.execute("INSERT INTO auth_config (clave, valor) VALUES ('accesos_migrados', '1')")
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- config en memoria (se refresca cada 30 s)
_cache = {"t": 0, "secreto": None, "activo": False}


def _config():
    if time.time() - _cache["t"] > 30 or _cache["secreto"] is None:
        conn = _conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT clave, valor FROM auth_config")
                d = {r["clave"]: r["valor"] for r in cur.fetchall()}
        finally:
            conn.close()
        _cache.update(t=time.time(), secreto=d.get("secreto"), activo=d.get("control_activo") == "1")
    return _cache


# ---------------------------------------------------------------- claves y tokens
def _hash(clave: str) -> str:
    sal = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), ITERACIONES).hex()
    return f"{sal}${h}"


def _verificar(clave: str, guardado: str) -> bool:
    try:
        sal, h = guardado.split("$", 1)
    except ValueError:
        return False
    calc = hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), ITERACIONES).hex()
    return hmac.compare_digest(calc, h)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _firmar(datos: dict) -> str:
    cuerpo = _b64(json.dumps(datos, separators=(",", ":")).encode())
    firma = _b64(hmac.new(_config()["secreto"].encode(), cuerpo.encode(), hashlib.sha256).digest())
    return f"{cuerpo}.{firma}"


def leer_token(token: Optional[str]) -> Optional[dict]:
    if not token or "." not in token:
        return None
    cuerpo, firma = token.rsplit(".", 1)
    esperada = _b64(hmac.new(_config()["secreto"].encode(), cuerpo.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(firma, esperada):
        return None
    try:
        datos = json.loads(_unb64(cuerpo))
    except Exception:
        return None
    if datos.get("exp", 0) < time.time():
        return None
    return datos


def _usuario_publico(u: dict) -> dict:
    return {"id": u["id"], "nombre": u["nombre"], "usuario": u["usuario"], "rol": u["rol"],
            "cajero": u.get("cajero"), "activo": u["activo"], "debe_cambiar": u["debe_cambiar"]}


def usuario_de(request: Request) -> Optional[dict]:
    """El usuario de la sesión (lo deja el middleware); None si no hay sesión."""
    return getattr(request.state, "usuario", None)


# ---------------------------------------------------------------- permisos
# Lo único que puede usar un CAJERO (método, expresión de la ruta)
_CAJERO = [
    ("GET", r"/ventas/turnos"), ("GET", r"/ventas/turnos/\d+"), ("POST", r"/ventas/turnos"),
    ("POST", r"/ventas/turnos/previsualizar"), ("GET", r"/ventas/config"), ("GET", r"/ventas/nombres"),
    ("GET", r"/plan_cuentas"), ("GET", r"/titulares"),
]
# Rutas abiertas sin sesión (ingreso, y el ping que mantiene despierto el servidor)
_ABIERTAS = [r"/", r"/ping", r"/auth/login", r"/auth/control", r"/docs", r"/openapi\.json",
             r"/avisos/vapid", r"/avisos/suscribir", r"/avisos/baja", r"/avisos/enviar", r"/avisos/estado",
             r"/proyeccion/parametros"]


def _coincide(lista, metodo, ruta):
    return any((m is None or m == metodo) and re.fullmatch(p, ruta) for m, p in lista)


EMPRESA_INICIAL = 1   # Tavlon: la que se usa si la pantalla todavía no eligió empresa

# accesos por usuario, en memoria 30 s (se borra al modificar usuarios)
_cache_accesos = {}


def accesos_de(uid: int) -> dict:
    """{empresa_id: {"rol", "cajero", "nombre"}} de las empresas activas a las que entra el usuario."""
    c = _cache_accesos.get(uid)
    if c and time.time() - c[0] < 30:
        return c[1]
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT a.empresa_id, a.rol, a.cajero, e.nombre FROM accesos a
                           JOIN empresas e ON e.id = a.empresa_id
                           WHERE a.usuario_id = %s AND e.activa ORDER BY e.id""", (uid,))
            d = {r["empresa_id"]: {"rol": r["rol"], "cajero": r["cajero"], "nombre": r["nombre"]} for r in cur.fetchall()}
    finally:
        conn.close()
    _cache_accesos[uid] = (time.time(), d)
    return d


def _empresa_de(request: Request, datos: Optional[dict]):
    """(empresa, datos con el rol de esa empresa, error).
    La pantalla manda la empresa elegida en el encabezado X-Empresa."""
    pedido = request.headers.get("x-empresa")
    try:
        pedida = int(pedido) if pedido else None
    except ValueError:
        return None, datos, "Empresa inválida."
    if not datos or datos.get("rol") == "ESTUDIO":
        return (pedida or EMPRESA_INICIAL), datos, None
    acc = accesos_de(datos["uid"])
    if not acc:
        return None, datos, None                   # sin empresas: solo puede usar /auth
    if pedida is None:
        pedida = next(iter(acc))
    if pedida not in acc:
        return None, datos, "No tenés acceso a esa empresa."
    efectivo = {**datos, "rol": acc[pedida]["rol"], "cajero": acc[pedida]["cajero"]}
    return pedida, efectivo, None


class _SinEmpresa:
    """La misma consulta, como si no hubiera pedido empresa."""
    def __init__(self, request):
        self.headers = {}


class ControlAcceso(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        ruta = request.url.path.rstrip("/") or "/"
        metodo = request.method
        if metodo == "OPTIONS":
            return await call_next(request)
        auth = request.headers.get("authorization", "")
        try:
            datos = leer_token(auth[7:] if auth.lower().startswith("bearer ") else None)
            cfg = _config()
        except Exception as e:          # sin base no hay nada que proteger: que responda el endpoint
            print("control de acceso:", e)
            datos, cfg = None, {"activo": False}
        request.state.usuario = datos
        # Empresa con la que trabaja esta consulta (multi-empresa, ver db.py)
        empresa, datos, error = _empresa_de(request, datos)
        if error and ruta.startswith("/auth/"):
            # /auth (ingreso, yo, cambiar clave) no depende de la empresa: si la que
            # recordaba la pantalla ya no corresponde, que igual pueda volver a elegir
            empresa, datos, error = _empresa_de(_SinEmpresa(request), request.state.usuario)
        if error:
            return JSONResponse({"detail": error}, status_code=403)
        request.state.usuario = datos
        request.state.empresa = empresa
        marca = db.CONTEXTO.set({"empresa": empresa})
        try:
            return await self._seguir(request, call_next, ruta, metodo, datos, cfg)
        finally:
            db.CONTEXTO.reset(marca)

    async def _seguir(self, request, call_next, ruta, metodo, datos, cfg):
        if not cfg["activo"] or _coincide([(None, p) for p in _ABIERTAS], metodo, ruta):
            return await call_next(request)
        if not datos:
            return JSONResponse({"detail": "Tenés que ingresar con tu usuario."}, status_code=401)
        rol = datos.get("rol")
        if ruta.startswith("/auth/"):
            return await call_next(request)          # cada endpoint de /auth controla lo suyo
        if getattr(request.state, "empresa", None) is None:
            return JSONResponse({"detail": "Tu usuario no tiene ninguna empresa asignada."}, status_code=403)
        if rol == "SOCIO" and metodo != "GET":
            return JSONResponse({"detail": "Tu usuario es de solo lectura."}, status_code=403)
        if rol == "CAJERO" and not _coincide(_CAJERO, metodo, ruta):
            return JSONResponse({"detail": "Tu usuario solo tiene acceso a Ventas."}, status_code=403)
        if re.fullmatch(r"/ventas/turnos/\d+/reabrir", ruta) and rol not in ("ESTUDIO", "ADMINISTRACION"):
            return JSONResponse({"detail": "Solo administración o el estudio pueden reabrir un turno."}, status_code=403)
        return await call_next(request)


def _empresas_que_administra(request: Request) -> Optional[set]:
    """None = todas (estudio); un conjunto = las empresas donde es Administración; set() = ninguna."""
    u = usuario_de(request)
    if not u:
        return set()
    if u.get("rol") == "ESTUDIO":
        return None
    return {e for e, a in accesos_de(u["uid"]).items() if a["rol"] == "ADMINISTRACION"}


def _es_cajera_de(cur, uid: int, empresas: set) -> bool:
    """El usuario es solo cajero, y en alguna de esas empresas."""
    cur.execute("SELECT rol FROM usuarios WHERE id = %s", (uid,))
    r = cur.fetchone()
    if not r or r["rol"] == "ESTUDIO":
        return False
    cur.execute("SELECT empresa_id, rol FROM accesos WHERE usuario_id = %s", (uid,))
    acc = cur.fetchall()
    return bool(acc) and all(a["rol"] == "CAJERO" for a in acc) and any(a["empresa_id"] in empresas for a in acc)


def _exigir_estudio(request: Request):
    u = usuario_de(request)
    if not u or u.get("rol") != "ESTUDIO":
        raise HTTPException(403, "Solo el estudio puede administrar usuarios.")


# ---------------------------------------------------------------- endpoints
class LoginIn(BaseModel):
    usuario: str
    clave: str


@router.post("/auth/login")
def login(d: LoginIn):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM usuarios WHERE lower(usuario) = lower(%s)", (d.usuario.strip(),))
            u = cur.fetchone()
    finally:
        conn.close()
    if not u or not u["activo"] or not _verificar(d.clave, u["clave_hash"]):
        raise HTTPException(401, "Usuario o clave incorrectos.")
    token = _firmar({"uid": u["id"], "rol": u["rol"], "nombre": u["nombre"], "cajero": u["cajero"],
                     "exp": int(time.time()) + DURACION_TOKEN})
    return {"token": token, "usuario": _usuario_publico(u), "empresas": _empresas_de(u)}


def _empresas_de(u: dict) -> list:
    """Las empresas que puede elegir el usuario, con su rol en cada una."""
    if u["rol"] == "ESTUDIO":
        conn = _conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id, nombre FROM empresas WHERE activa ORDER BY id")
                return [{"id": r["id"], "nombre": r["nombre"], "rol": "ESTUDIO"} for r in cur.fetchall()]
        finally:
            conn.close()
    return [{"id": k, "nombre": v["nombre"], "rol": v["rol"]} for k, v in accesos_de(u["id"]).items()]


@router.get("/auth/yo")
def yo(request: Request):
    d = usuario_de(request)
    if not d:
        raise HTTPException(401, "Sin sesión.")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM usuarios WHERE id = %s", (d["uid"],))
            u = cur.fetchone()
    finally:
        conn.close()
    if not u or not u["activo"]:
        raise HTTPException(401, "Usuario dado de baja.")
    return {"usuario": _usuario_publico(u), "control_activo": _config()["activo"],
            "empresas": _empresas_de(u), "empresa": getattr(request.state, "empresa", None)}


class CambiarClaveIn(BaseModel):
    actual: str
    nueva: str


@router.post("/auth/cambiar_clave")
def cambiar_clave(d: CambiarClaveIn, request: Request):
    s = usuario_de(request)
    if not s:
        raise HTTPException(401, "Sin sesión.")
    if len(d.nueva) < 6:
        raise HTTPException(400, "La clave nueva tiene que tener al menos 6 caracteres.")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM usuarios WHERE id = %s", (s["uid"],))
            u = cur.fetchone()
            if not u or not _verificar(d.actual, u["clave_hash"]):
                raise HTTPException(400, "La clave actual no es correcta.")
            cur.execute("UPDATE usuarios SET clave_hash = %s, debe_cambiar = false WHERE id = %s", (_hash(d.nueva), u["id"]))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


class AccesoIn(BaseModel):
    empresa_id: int
    rol: str
    cajero: Optional[str] = None


class UsuarioIn(BaseModel):
    nombre: str
    usuario: str
    rol: str                          # ESTUDIO, o el rol "principal" (los de empresa van en accesos)
    cajero: Optional[str] = None
    clave: Optional[str] = None      # al crear; si falta, se genera una provisoria
    activo: Optional[bool] = True
    accesos: Optional[List[AccesoIn]] = None   # si falta: el rol de arriba en la empresa elegida


def _validar(d: UsuarioIn):
    if d.rol not in ROLES:
        raise HTTPException(400, "Rol inválido.")
    if not d.nombre.strip() or not re.fullmatch(r"[A-Za-z0-9._-]{3,40}", d.usuario.strip()):
        raise HTTPException(400, "Usuario inválido: de 3 a 40 letras, números, punto, guion o guion bajo.")
    for a in _accesos_pedidos(d, None):
        if a.rol not in ROLES_EMPRESA:
            raise HTTPException(400, "Rol inválido para una empresa.")
        # CAJERO sin nombre = usuario de la caja (compartido): la cajera elige su nombre al cerrar el turno


def _accesos_pedidos(d: UsuarioIn, empresa: Optional[int]) -> list:
    if d.rol == "ESTUDIO":
        return []
    if d.accesos is not None:
        return d.accesos
    return [AccesoIn(empresa_id=empresa or EMPRESA_INICIAL, rol=d.rol, cajero=d.cajero)]


def _guardar_accesos(cur, uid: int, d: UsuarioIn, empresa: Optional[int]):
    pedidos = _accesos_pedidos(d, empresa)
    if d.rol == "ESTUDIO":
        cur.execute("DELETE FROM accesos WHERE usuario_id = %s", (uid,))
    elif d.accesos is not None:
        cur.execute("DELETE FROM accesos WHERE usuario_id = %s", (uid,))
    for a in pedidos:
        cur.execute("""INSERT INTO accesos (usuario_id, empresa_id, rol, cajero) VALUES (%s,%s,%s,%s)
                       ON CONFLICT (usuario_id, empresa_id) DO UPDATE SET rol = EXCLUDED.rol, cajero = EXCLUDED.cajero""",
                    (uid, a.empresa_id, a.rol, (a.cajero or "").strip() or None))
    _cache_accesos.pop(uid, None)


def _con_accesos(cur, usuarios: list) -> list:
    cur.execute("""SELECT a.usuario_id, a.empresa_id, a.rol, a.cajero, e.nombre FROM accesos a
                   JOIN empresas e ON e.id = a.empresa_id ORDER BY e.id""")
    por = {}
    for r in cur.fetchall():
        por.setdefault(r["usuario_id"], []).append(
            {"empresa_id": r["empresa_id"], "empresa": r["nombre"], "rol": r["rol"], "cajero": r["cajero"]})
    return [{**_usuario_publico(u), "accesos": por.get(u["id"], [])} for u in usuarios]


@router.get("/auth/usuarios")
def listar_usuarios(request: Request):
    """El estudio ve a todos. Administración ve solo las cajeras de sus empresas."""
    mias = _empresas_que_administra(request)
    if mias is not None and not mias:
        raise HTTPException(403, "Solo el estudio o la administración ven los usuarios.")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM usuarios ORDER BY rol, nombre")
            todos = _con_accesos(cur, cur.fetchall())
            if mias is None:
                return todos
            return [{**u, "accesos": [a for a in u["accesos"] if a["empresa_id"] in mias]} for u in todos
                    if u["rol"] != "ESTUDIO" and u["accesos"] and all(a["rol"] == "CAJERO" for a in u["accesos"])
                    and any(a["empresa_id"] in mias for a in u["accesos"])]
    finally:
        conn.close()


@router.post("/auth/usuarios")
def crear_usuario(d: UsuarioIn, request: Request):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS n FROM usuarios")
            primero = cur.fetchone()["n"] == 0
            if primero:
                if d.rol != "ESTUDIO":
                    raise HTTPException(400, "El primer usuario tiene que ser del estudio.")
            else:
                _solo_cajeras_si_no_es_estudio(request, d)
            _validar(d)
            clave = d.clave or secrets.token_urlsafe(6)
            try:
                cur.execute("""INSERT INTO usuarios (nombre, usuario, clave_hash, rol, cajero, activo, debe_cambiar)
                               VALUES (%s, %s, %s, %s, %s, %s, true) RETURNING *""",
                            (d.nombre.strip(), d.usuario.strip(), _hash(clave), d.rol,
                             (d.cajero or "").strip() or None, d.activo is not False))
            except psycopg2.errors.UniqueViolation:
                raise HTTPException(400, "Ese usuario ya existe.")
            u = cur.fetchone()
            _guardar_accesos(cur, u["id"], d, getattr(request.state, "empresa", None))
        conn.commit()
        return {"usuario": _usuario_publico(u), "clave_provisoria": clave}
    finally:
        conn.close()


def _solo_cajeras_si_no_es_estudio(request: Request, d: UsuarioIn):
    """Administración puede dar de alta y editar cajeras, solo en sus empresas."""
    mias = _empresas_que_administra(request)
    if mias is None:
        return
    pedidos = _accesos_pedidos(d, getattr(request.state, "empresa", None))
    if d.rol != "CAJERO" or not pedidos or any(a.rol != "CAJERO" or a.empresa_id not in mias for a in pedidos):
        raise HTTPException(403, "Desde administración solo se pueden cargar cajeras de tus empresas. Lo demás, el estudio.")


@router.put("/auth/usuarios/{id_usuario}")
def modificar_usuario(id_usuario: int, d: UsuarioIn, request: Request):
    _solo_cajeras_si_no_es_estudio(request, d)
    _validar(d)
    conn = _conn()
    try:
        with conn.cursor() as cur:
            mias = _empresas_que_administra(request)
            if mias is not None:
                if not _es_cajera_de(cur, id_usuario, mias):
                    raise HTTPException(403, "Ese usuario lo administra el estudio.")
                # conserva los accesos que tenga en empresas que no administra
                cur.execute("SELECT empresa_id, rol, cajero FROM accesos WHERE usuario_id = %s", (id_usuario,))
                otros = [AccesoIn(**a) for a in cur.fetchall() if a["empresa_id"] not in mias]
                d.accesos = otros + list(_accesos_pedidos(d, getattr(request.state, "empresa", None)))
            cur.execute("""UPDATE usuarios SET nombre = %s, usuario = %s, rol = %s, cajero = %s, activo = %s
                           WHERE id = %s RETURNING *""",
                        (d.nombre.strip(), d.usuario.strip(), d.rol, (d.cajero or "").strip() or None,
                         d.activo is not False, id_usuario))
            u = cur.fetchone()
            if not u:
                raise HTTPException(404, "Usuario inexistente.")
            _guardar_accesos(cur, u["id"], d, getattr(request.state, "empresa", None))
        conn.commit()
        return {"usuario": _usuario_publico(u)}
    finally:
        conn.close()


@router.post("/auth/usuarios/{id_usuario}/blanquear")
def blanquear_clave(id_usuario: int, request: Request):
    clave = secrets.token_urlsafe(6)
    conn = _conn()
    try:
        with conn.cursor() as cur:
            mias = _empresas_que_administra(request)
            if mias is not None and not _es_cajera_de(cur, id_usuario, mias):
                raise HTTPException(403, "Ese usuario lo administra el estudio.")
            cur.execute("UPDATE usuarios SET clave_hash = %s, debe_cambiar = true WHERE id = %s RETURNING id",
                        (_hash(clave), id_usuario))
            if not cur.fetchone():
                raise HTTPException(404, "Usuario inexistente.")
        conn.commit()
        return {"clave_provisoria": clave}
    finally:
        conn.close()


class ControlIn(BaseModel):
    activo: bool


@router.get("/auth/control")
def ver_control():
    return {"activo": _config()["activo"]}


@router.put("/auth/control")
def cambiar_control(d: ControlIn, request: Request):
    u = usuario_de(request)
    if not u or u.get("rol") != "ESTUDIO":
        raise HTTPException(403, "Solo el estudio puede encender o apagar el control de acceso.")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE auth_config SET valor = %s WHERE clave = 'control_activo'", ("1" if d.activo else "0",))
        conn.commit()
    finally:
        conn.close()
    _cache["t"] = 0
    return {"activo": d.activo}
