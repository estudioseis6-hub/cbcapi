# ============================================================
# MULTIEMPRESA.PY — Varias empresas en una misma base
#
#   empresas            la ficha de cada empresa (Tavlon es la 1)
#   empresa_id          etiqueta en cada fila de las tablas "de una empresa"
#   candado             Row Level Security: el rol cbc_app solo ve y guarda
#                       filas de la empresa de su conexión (ver db.py)
#
# Tablas COMUNES al estudio (sin etiqueta): plan de cuentas y sus grupos,
# titulares, tipos de comprobante, conceptos de movimiento, convenios
# (categorías, escala salarial, conceptos de liquidación), escala del
# circuito F, manual, y lo del sistema (usuarios, empresas, auth_config).
#
# preparar() se corre al arrancar, con el rol dueño. Se puede correr muchas
# veces: lo que ya está hecho no se repite.
# ============================================================
import db

DE_EMPRESA = [
    "aplicaciones_pago", "asiento_lineas", "asientos", "cashflow",
    "cat_puestos_reales", "cat_puestos_reales_formal",
    "cheques_apertura", "cheques_emitidos",
    "circuito_f_compras", "circuito_f_config", "circuito_f_sueldos", "circuito_f_ventas",
    "compensaciones", "configuracion",
    "empleados", "empleados_familiares", "escala_salarial_real",
    "fondos", "imputacion_producto",
    "liquidacion_detalle", "liquidaciones",
    "operaciones", "operaciones_items", "reimputaciones", "saldos_iniciales",
    "turnos_caja", "turnos_caja_anexos", "ventas_config", "titulares_empresa", "tarjetas_acreditaciones",
    "tarjetas_payway",
]

# Restricciones de "no repetir" que pasan a valer dentro de cada empresa
UNICOS = [
    # (tabla, restricción vieja (o índice), es_indice, sentencia nueva)
    ("configuracion", "configuracion_clave_key", False,
     "ALTER TABLE configuracion ADD CONSTRAINT configuracion_empresa_clave UNIQUE (empresa_id, clave)"),
    ("turnos_caja", "turnos_caja_fecha_caja_key", False,
     "ALTER TABLE turnos_caja ADD CONSTRAINT turnos_caja_empresa_fecha_caja UNIQUE (empresa_id, fecha, caja)"),
    ("cat_puestos_reales", "uq_cat_puestos_reales", False,
     "ALTER TABLE cat_puestos_reales ADD CONSTRAINT uq_cat_puestos_reales_empresa UNIQUE (empresa_id, convenio, nivel, sector, posicion_real)"),
    ("ventas_config", "ventas_config_pkey", False,
     "ALTER TABLE ventas_config ADD CONSTRAINT ventas_config_pkey_empresa PRIMARY KEY (empresa_id, clave)"),
    ("circuito_f_ventas", "ux_cf_ventas", True,
     "CREATE UNIQUE INDEX ux_cf_ventas_empresa ON circuito_f_ventas (empresa_id, anio_ejercicio, mes)"),
    ("circuito_f_sueldos", "ux_cf_sueldos", True,
     "CREATE UNIQUE INDEX ux_cf_sueldos_empresa ON circuito_f_sueldos (empresa_id, anio_ejercicio, mes)"),
]


# Clases de fondos: comunes a todas las empresas, para que el patrimonial se compare
# ("total efectivo", "total bancos"...). La clase vive en la CUENTA; el fondo la hereda,
# y también su tipo, su moneda y si es corriente o no.
#   clave: (nombre, tipo del fondo, moneda, grupo)
CLASES = {
    "EFECTIVO_PESOS": ("Efectivo en pesos", "Efectivo", "ARS", "CORRIENTE"),
    "EFECTIVO_USD":   ("Efectivo en dólares", "Efectivo", "USD", "CORRIENTE"),
    "BANCOS":         ("Bancos", "Banco", "ARS", "CORRIENTE"),
    "BILLETERAS":     ("Billeteras virtuales", "Billetera Digital", "ARS", "CORRIENTE"),
    "INVERSIONES":    ("Inversiones", "Inversión", "ARS", "CORRIENTE"),
    "VALORES":        ("Valores a depositar", "Cheques", "ARS", "CORRIENTE"),
    "RESERVAS_PESOS": ("Reservas en pesos (no corriente)", "Efectivo", "ARS", "NO_CORRIENTE"),
    "RESERVAS_USD":   ("Reservas en dólares (no corriente)", "Efectivo", "USD", "NO_CORRIENTE"),
}
CUENTAS_POR_CLASE = {
    "EFECTIVO_PESOS": ("Efectivo en Pesos", "Efectivo Reservado p/Cambio", "Efectivo Fondo Local"),
    "EFECTIVO_USD":   ("Efectivo en Dolares",),
    "BANCOS":         ("Cta. Cte. Bancaria 1", "Cta. Cte. Bancaria 2", "Cta. Cte. Bancaria 3"),
    "BILLETERAS":     ("Saldo en Mercado Pago",),
    "INVERSIONES":    ("Fondo de Inversión 1",),
    "VALORES":        ("Valores a Depositar",),
    "RESERVAS_PESOS": ("Reservas en Pesos — Fondo Reservado",),
    "RESERVAS_USD":   ("Reservas en Dólares — Fondo Reservado",),
}


def preparar():
    conn = db.conectar()          # al arrancar: rol dueño, sin candado
    try:
        with conn.cursor() as cur:
            # ---- la ficha de empresa
            cur.execute("""
                CREATE TABLE IF NOT EXISTS empresas (
                    id serial PRIMARY KEY,
                    nombre text NOT NULL,
                    razon_social text,
                    cuit text,
                    condicion_iva text,
                    activa boolean NOT NULL DEFAULT true,
                    creada timestamptz NOT NULL DEFAULT now()
                )""")
            cur.execute("SELECT count(*) AS n FROM empresas")
            if cur.fetchone()["n"] == 0:
                cur.execute("""INSERT INTO empresas (id, nombre, razon_social, condicion_iva)
                               VALUES (1, 'Tavlon', 'Entrevías S.A.', 'Responsable Inscripto')""")
                cur.execute("SELECT setval(pg_get_serial_sequence('empresas','id'), (SELECT max(id) FROM empresas))")

            # ---- el rol de la aplicación (sin permiso para saltarse el candado)
            cur.execute("""
                DO $$ BEGIN
                  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cbc_app') THEN
                    CREATE ROLE cbc_app NOLOGIN NOBYPASSRLS;
                  END IF;
                END $$""")
            cur.execute("GRANT cbc_app TO CURRENT_USER")
            cur.execute("GRANT USAGE, CREATE ON SCHEMA public TO cbc_app")
            cur.execute("GRANT ALL ON ALL TABLES IN SCHEMA public TO cbc_app")
            cur.execute("GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO cbc_app")
            cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO cbc_app")
            cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO cbc_app")

            # ---- cuentas bancarias genéricas (plan común): 1, 2 y 3
            for nombre in ("Cta. Cte. Bancaria 2", "Cta. Cte. Bancaria 3"):
                cur.execute("SELECT 1 FROM plan_de_cuentas WHERE nombre = %s", (nombre,))
                if cur.fetchone():
                    continue
                cur.execute("SELECT 1 FROM plan_de_cuentas WHERE nombre = 'Cta. Cte. Bancaria 1'")
                if not cur.fetchone():
                    continue          # todavía no se renombró la del banco: se agregan después
                cur.execute("""SELECT COALESCE(MAX(niv6), 0) + 1 AS n FROM plan_de_cuentas
                               WHERE niv1 = 2 AND niv2 = 1 AND niv3 = 1 AND niv4 = 1 AND niv5 = 2""")
                n = cur.fetchone()["n"]
                cur.execute("""INSERT INTO plan_de_cuentas
                    (niv1, niv1_desc, niv2, niv2_desc, niv3, niv3_desc, niv4, niv4_desc, niv5, niv5_desc, niv6, niv6_desc, nombre, id_codigo, activo)
                    VALUES (2, 'Patrimonial', 1, 'Activo', 1, 'Activos Corrientes', 1, 'Disponibilidades', 2,
                            'Cuentas Bancarias y Otras', %s, %s, %s, %s, true)""", (n, nombre, nombre, f"2.1.1.1.2.{n}."))

            # ---- clase de cada cuenta de fondos (común): la base para comparar empresas
            cur.execute("ALTER TABLE plan_de_cuentas ADD COLUMN IF NOT EXISTS clase_fondo text")
            for clase, nombres in CUENTAS_POR_CLASE.items():
                cur.execute("UPDATE plan_de_cuentas SET clase_fondo = %s WHERE clase_fondo IS NULL AND nombre = ANY(%s)",
                            (clase, list(nombres)))

            # ---- datos de cada empresa con un titular (común): por ahora, el plazo de pago
            cur.execute("SELECT to_regclass('public.titulares_empresa') AS r")
            nueva = not cur.fetchone()["r"]
            cur.execute("""
                CREATE TABLE IF NOT EXISTS titulares_empresa (
                    empresa_id int NOT NULL DEFAULT current_setting('app.empresa')::int REFERENCES empresas(id),
                    id_titular text NOT NULL,
                    plazo_pago int NOT NULL DEFAULT 0,
                    PRIMARY KEY (empresa_id, id_titular)
                )""")
            if nueva:
                # Los plazos que hoy tiene cada titular pasan a ser los de Tavlon
                cur.execute("""INSERT INTO titulares_empresa (empresa_id, id_titular, plazo_pago)
                               SELECT 1, id::text, plazo_pago FROM titulares WHERE COALESCE(plazo_pago, 0) > 0""")
                cur.execute("GRANT ALL ON titulares_empresa TO cbc_app")

            # ---- etiqueta + candado en cada tabla de empresa
            for t in DE_EMPRESA:
                cur.execute("SELECT to_regclass(%s) AS r", ("public." + t,))
                if not cur.fetchone()["r"]:
                    continue
                cur.execute(f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS empresa_id int")
                cur.execute(f"UPDATE {t} SET empresa_id = 1 WHERE empresa_id IS NULL")
                cur.execute(f"ALTER TABLE {t} ALTER COLUMN empresa_id SET DEFAULT current_setting('app.empresa')::int")
                cur.execute(f"ALTER TABLE {t} ALTER COLUMN empresa_id SET NOT NULL")
                cur.execute(f"CREATE INDEX IF NOT EXISTS {t}_empresa ON {t} (empresa_id)")
                cur.execute("""SELECT 1 FROM pg_constraint WHERE conname = %s""", (f"{t}_empresa_fk",))
                if not cur.fetchone():
                    cur.execute(f"ALTER TABLE {t} ADD CONSTRAINT {t}_empresa_fk FOREIGN KEY (empresa_id) REFERENCES empresas(id)")
                cur.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
                cur.execute(f"DROP POLICY IF EXISTS por_empresa ON {t}")
                cur.execute(f"""CREATE POLICY por_empresa ON {t}
                                USING (empresa_id = current_setting('app.empresa', true)::int)
                                WITH CHECK (empresa_id = current_setting('app.empresa', true)::int)""")

            # ---- "no repetir" dentro de cada empresa
            for tabla, viejo, es_indice, nuevo in UNICOS:
                cur.execute("SELECT to_regclass(%s) AS r", ("public." + tabla,))
                if not cur.fetchone()["r"]:
                    continue
                nombre_nuevo = nuevo.split()[5] if not es_indice else nuevo.split()[3]
                cur.execute("SELECT 1 FROM pg_constraint WHERE conname = %s UNION SELECT 1 FROM pg_class WHERE relname = %s",
                            (nombre_nuevo, nombre_nuevo))
                if cur.fetchone():
                    continue
                if es_indice:
                    cur.execute(f"DROP INDEX IF EXISTS {viejo}")
                else:
                    cur.execute(f"ALTER TABLE {tabla} DROP CONSTRAINT IF EXISTS {viejo}")
                cur.execute(nuevo)

            # imputación por producto: su índice único es por expresión
            cur.execute("""SELECT indexname FROM pg_indexes WHERE tablename = 'imputacion_producto'
                           AND indexdef ILIKE '%%UNIQUE%%' AND indexdef ILIKE '%%lower(%%' AND indexdef NOT ILIKE '%%empresa_id%%'""")
            for r in cur.fetchall():
                cur.execute(f'DROP INDEX IF EXISTS "{r["indexname"]}"')
            cur.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_imputacion_producto_empresa
                           ON imputacion_producto (empresa_id, lower(patron_producto), COALESCE(id_titular, ''))""")
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- ficha de empresas (pantalla)
from typing import Optional
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter()


class EmpresaIn(BaseModel):
    nombre: str
    razon_social: Optional[str] = None
    cuit: Optional[str] = None
    condicion_iva: Optional[str] = None
    activa: bool = True


def _es_estudio(request: Request) -> bool:
    u = getattr(request.state, "usuario", None)
    return bool(u and u.get("rol") == "ESTUDIO")


@router.get("/empresas")
def listar_empresas(request: Request):
    """Las empresas que puede elegir quien consulta: el estudio, todas; los demás, las de sus accesos."""
    conn = db.conectar()
    try:
        with conn.cursor() as cur:
            if _es_estudio(request):
                cur.execute("SELECT id, nombre, razon_social, cuit, condicion_iva, activa FROM empresas ORDER BY id")
            else:
                import auth
                u = getattr(request.state, "usuario", None) or {}
                ids = list(auth.accesos_de(u["uid"]).keys()) if u.get("uid") else []
                cur.execute("SELECT id, nombre, razon_social, cuit, condicion_iva, activa FROM empresas WHERE id = ANY(%s) ORDER BY id", (ids,))
            return cur.fetchall()
    finally:
        conn.close()


@router.post("/empresas")
def crear_empresa(d: EmpresaIn, request: Request):
    if not _es_estudio(request):
        raise HTTPException(403, "Solo el estudio puede dar de alta empresas.")
    if not d.nombre.strip():
        raise HTTPException(400, "Falta el nombre.")
    conn = db.conectar(sistema=True)     # escribe la Configuración de otra empresa (la nueva)
    try:
        with conn.cursor() as cur:
            cur.execute("""INSERT INTO empresas (nombre, razon_social, cuit, condicion_iva, activa)
                           VALUES (%s,%s,%s,%s,%s) RETURNING id""",
                        (d.nombre.strip(), d.razon_social, d.cuit, d.condicion_iva, d.activa))
            nueva = cur.fetchone()["id"]
            for clave, valor in (("nombre_fantasia", d.nombre.strip()), ("razon_social", d.razon_social),
                                 ("cuit_empresa", d.cuit), ("condicion_iva", d.condicion_iva)):
                if valor:
                    cur.execute("INSERT INTO configuracion (empresa_id, clave, valor) VALUES (%s, %s, %s)", (nueva, clave, valor))
        conn.commit()
        return {"ok": True, "id": nueva}
    finally:
        conn.close()


@router.put("/empresas/{id_empresa}")
def modificar_empresa(id_empresa: int, d: EmpresaIn, request: Request):
    if not _es_estudio(request):
        raise HTTPException(403, "Solo el estudio puede modificar empresas.")
    conn = db.conectar()
    try:
        with conn.cursor() as cur:
            cur.execute("""UPDATE empresas SET nombre=%s, razon_social=%s, cuit=%s, condicion_iva=%s, activa=%s
                           WHERE id=%s""", (d.nombre.strip(), d.razon_social, d.cuit, d.condicion_iva, d.activa, id_empresa))
            if cur.rowcount == 0:
                raise HTTPException(404, "Empresa inexistente.")
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()
