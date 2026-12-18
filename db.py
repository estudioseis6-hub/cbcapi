# ============================================================
# DB.PY — Una sola forma de conectarse a la base
#
# Multi-empresa: cada consulta que llega desde la pantalla trabaja "dentro" de
# una empresa. El middleware de acceso (auth.py) decide cuál y la deja en
# EMPRESA; al conectar, la base recibe dos avisos:
#   SET ROLE cbc_app          un rol sin permiso para saltarse el candado
#   app.empresa = <id>        la empresa de esta conexión
# y Postgres (Row Level Security) solo muestra y solo deja guardar filas de esa
# empresa. Si por algún motivo no hay empresa, no se ve nada: falla cerrado.
#
# Fuera de una consulta (al arrancar el servidor: crear tablas, migrar) la
# conexión queda con el rol dueño, que no tiene candado.
#
# Se usa la conexión DIRECTA (sin "-pooler"): el pooler de Neon reparte una
# misma conexión entre clientes distintos, y los avisos de arriba podrían
# quedarle puestos a otro. Directa, cada conexión es nuestra y se cierra al final.
# ============================================================
import contextvars
import os
import re

import psycopg2
from psycopg2.extras import RealDictCursor

URL = os.environ.get("DATABASE_URL") or ""
URL_DIRECTA = re.sub(r"-pooler(\.)", r"\1", URL)

# None = fuera de una consulta (arranque). Dentro de una consulta el middleware
# deja {"empresa": id o None}.
CONTEXTO = contextvars.ContextVar("cbc_contexto", default=None)


def conectar(sistema=False):
    """sistema=True: sin candado (rol dueño). Solo para herramientas del estudio que
    deben tocar todas las empresas a la vez (p. ej. renombrar una cuenta común)."""
    ctx = CONTEXTO.get()
    if ctx is None:
        # Al arrancar (crear tablas, políticas): si otra conexión tiene tomada una tabla, no esperar
        # para siempre. Esperar trabó el arranque el 18-12-2026 (Render cortó a los 15 min sin puerto);
        # con tope, ese paso falla, queda en el log y el servidor arranca igual.
        conn = psycopg2.connect(URL_DIRECTA, cursor_factory=RealDictCursor, options="-c lock_timeout=20000")
    else:
        conn = psycopg2.connect(URL_DIRECTA, cursor_factory=RealDictCursor)
    if ctx is None or sistema:
        return conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET ROLE cbc_app")
            if ctx.get("empresa") is not None:
                cur.execute("SELECT set_config('app.empresa', %s, false)", (str(int(ctx["empresa"])),))
        conn.commit()
    except Exception:
        conn.close()
        raise
    return conn
