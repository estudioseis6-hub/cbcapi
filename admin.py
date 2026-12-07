# ============================================================
# ADMIN.PY — Herramientas de control del estudio (solo ESTUDIO)
#
#   /admin/esquema   qué tablas hay, sus columnas, restricciones y filas
#   /admin/foto      una "foto" de los datos: por tabla, cantidad de filas,
#                    suma de cada columna numérica y una huella (md5) del
#                    contenido. Sirve para comparar antes/después de un cambio
#                    de estructura: si una fila se pierde, se duplica o cambia
#                    un solo dato, la huella cambia.
#
# La foto ignora la columna empresa_id, para poder comparar la base de antes
# del multi-empresa con la de después.
# ============================================================
import os

import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from fastapi import APIRouter, HTTPException, Request

router = APIRouter()

NUMERICOS = {"integer", "bigint", "smallint", "numeric", "real", "double precision"}


def _conn():
    return psycopg2.connect(os.environ.get("DATABASE_URL"), cursor_factory=RealDictCursor)


def _exigir_estudio(request: Request):
    u = getattr(request.state, "usuario", None)
    if not u or u.get("rol") != "ESTUDIO":
        raise HTTPException(403, "Solo el estudio.")


def _tablas(cur):
    cur.execute("""SELECT table_name FROM information_schema.tables
                   WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name""")
    return [r["table_name"] for r in cur.fetchall()]


def _columnas(cur, tabla):
    cur.execute("""SELECT column_name, data_type, is_nullable, column_default
                   FROM information_schema.columns WHERE table_schema='public' AND table_name=%s
                   ORDER BY ordinal_position""", (tabla,))
    return cur.fetchall()


@router.get("/admin/esquema")
def esquema(request: Request):
    _exigir_estudio(request)
    conn = _conn()
    try:
        with conn.cursor() as cur:
            out = {}
            for t in _tablas(cur):
                cols = _columnas(cur, t)
                cur.execute("""SELECT conname, contype, pg_get_constraintdef(c.oid) AS def
                               FROM pg_constraint c JOIN pg_class r ON r.oid=c.conrelid
                               WHERE r.relname=%s AND r.relnamespace='public'::regnamespace""", (t,))
                cons = cur.fetchall()
                cur.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname=%s AND relnamespace='public'::regnamespace", (t,))
                rls = cur.fetchone()
                cur.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(t)))
                out[t] = {"filas": cur.fetchone()["n"],
                          "columnas": [f'{c["column_name"]} {c["data_type"]}{"" if c["is_nullable"]=="YES" else " NOT NULL"}'
                                       + (f' = {c["column_default"]}' if c["column_default"] else "") for c in cols],
                          "restricciones": [f'{c["contype"]} {c["conname"]}: {c["def"]}' for c in cons],
                          "rls": rls}
            cur.execute("SELECT schemaname, tablename, policyname, qual FROM pg_policies")
            out["_politicas"] = cur.fetchall()
            cur.execute("SELECT current_user AS u, (SELECT rolsuper FROM pg_roles WHERE rolname=current_user) AS su, (SELECT rolbypassrls FROM pg_roles WHERE rolname=current_user) AS bypass")
            out["_rol"] = cur.fetchone()
            return out
    finally:
        conn.close()


@router.get("/admin/foto")
def foto(request: Request):
    _exigir_estudio(request)
    conn = _conn()
    try:
        with conn.cursor() as cur:
            out = {}
            for t in _tablas(cur):
                cols = [c for c in _columnas(cur, t) if c["column_name"] != "empresa_id"]
                nombres = [sql.Identifier(c["column_name"]) for c in cols]
                fila = sql.SQL("ROW({})::text").format(sql.SQL(", ").join(nombres))
                sumas = [sql.SQL("COALESCE(sum({}),0)::text AS {}").format(sql.Identifier(c["column_name"]), sql.Identifier("s_" + c["column_name"]))
                         for c in cols if c["data_type"] in NUMERICOS]
                q = sql.SQL("SELECT count(*) AS filas, md5(COALESCE(string_agg(md5({f}), '' ORDER BY md5({f})), '')) AS huella{s} FROM {t}").format(
                    f=fila, t=sql.Identifier(t), s=sql.SQL("").join([sql.SQL(", ") + x for x in sumas]))
                cur.execute(q)
                out[t] = cur.fetchone()
            return out
    finally:
        conn.close()
