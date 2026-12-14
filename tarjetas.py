# ==========================================
# MODULO TARJETAS (router en archivo propio)
# Planilla eterna de tarjetas (ver MANUAL, "Circuito de tarjetas y proyección").
#  - Fuente: el cierre de turno de la cajera (Visa crédito/débito, Master, Maestro,
#    Amex, Otras, propinas).
#  - El sistema calcula por tarjeta y producto: fecha de acreditación, arancel, cobro
#    anticipado, IVA 21%, percepción IVA 3%, retención IIBB 2,5% y neto (fórmulas de
#    Payway verificadas dic-2025 a nov-2026).
#  - Confirmación: las acreditaciones del banco (tabla tarjetas_acreditaciones). Cada
#    acreditación se asigna a las ventas de esa tarjeta cuya fecha calculada coincide
#    (o la más cercana, hasta 4 días); la diferencia banco − neto calculado queda a la vista.
# ==========================================
from datetime import date, timedelta
from typing import Optional, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


def _conn():
    import db
    return db.conectar()


def _r(x):
    return round(float(x or 0), 2)


# ---------------------------------------------------------------- parámetros Payway
# Los números NO viven acá: están en la tabla tarjetas_parametros (Configuración → Tarjetas),
# cada uno con su fecha de vigencia. Estos son solo los valores iniciales con que se crea la
# tabla para una empresa nueva (verificados con las liquidaciones de Payway dic-2025 a nov-2026).
TARJETAS = ("Visa", "Master", "Amex", "Otras")
PARAMETROS_INICIALES = [
    # (concepto, tarjeta, desde, valor, nota)
    ("arancel_credito", "Visa", "2025-01-01", 0.02, ""),
    ("arancel_credito", "Master", "2025-01-01", 0.02, ""),
    ("arancel_credito", "Amex", "2025-01-01", 0.025, ""),
    ("arancel_credito", "Otras", "2025-01-01", 0.02, ""),
    ("arancel_debito", "Visa", "2025-01-01", 0.010, ""),
    ("arancel_debito", "Visa", "2026-04-01", 0.012, ""),
    ("arancel_debito", "Visa", "2026-10-01", 0.014, ""),
    ("arancel_debito", "Master", "2025-01-01", 0.012, "Maestro"),
    ("arancel_debito", "Master", "2026-05-01", 0.014, "Maestro"),
    ("arancel_debito", "Master", "2026-11-01", 0.016, "Maestro"),
    ("arancel_debito", "Amex", "2025-01-01", 0.010, ""),
    ("arancel_debito", "Otras", "2025-01-01", 0.010, ""),
    ("cobro_anticipado", None, "2025-01-01", 0.0, "sin cobro anticipado"),
    ("cobro_anticipado", None, "2025-12-10", 0.03072, "tasa del mes sobre crédito + débito"),
    ("cobro_anticipado", None, "2026-01-01", 0.03056, ""),
    ("cobro_anticipado", None, "2026-02-01", 0.03087, ""),
    ("cobro_anticipado", None, "2026-03-01", 0.03401, ""),
    ("cobro_anticipado", None, "2026-04-01", 0.02851, ""),
    ("cobro_anticipado", None, "2026-05-01", 0.0, "se dejó de cobrar"),
    ("plazo_credito", None, "2025-01-01", 1, "días hábiles desde la presentación (pago anticipado)"),
    ("plazo_credito", None, "2026-05-01", 8, "días hábiles desde la presentación"),
    ("plazo_debito", None, "2025-01-01", 1, "días hábiles desde la presentación"),
    ("iva", None, "2025-01-01", 0.21, "sobre arancel + cobro anticipado"),
    ("percepcion_iva", None, "2025-01-01", 0.03, "RG 2408, sobre arancel + cobro anticipado"),
    ("retencion_iibb", None, "2025-01-01", 0.025, "sobre ventas sin propinas − arancel − cobro antic. − IVA − percepción"),
]
FERIADOS_INICIALES = [
    ("2025-11-21", "Puente"), ("2025-11-24", "Soberanía Nacional"), ("2025-12-08", "Inmaculada Concepción"),
    ("2025-12-24", "Nochebuena (sin presentación)"), ("2025-12-25", "Navidad"), ("2025-12-31", "Fin de año (sin presentación)"),
    ("2026-01-01", "Año Nuevo"), ("2026-02-16", "Carnaval"), ("2026-02-17", "Carnaval"), ("2026-03-23", "Puente"),
    ("2026-03-24", "Memoria"), ("2026-04-02", "Malvinas"), ("2026-04-03", "Viernes Santo"), ("2026-05-01", "Día del Trabajador"),
    ("2026-05-25", "Revolución de Mayo"), ("2026-06-15", "Güemes"), ("2026-06-20", "Belgrano"), ("2026-07-09", "Independencia"),
    ("2026-07-10", "Puente"), ("2026-08-17", "San Martín"), ("2026-10-12", "Diversidad Cultural"), ("2026-11-23", "Soberanía Nacional"),
    ("2026-12-07", "Puente"), ("2026-12-08", "Inmaculada Concepción"), ("2026-12-24", "Nochebuena (sin presentación)"),
    ("2026-12-25", "Navidad"), ("2026-12-31", "Fin de año (sin presentación)"),
]


class Parametros:
    """Parámetros vigentes de Payway leídos de la base, con su fecha de vigencia."""
    def __init__(self, filas, feriados):
        self.p = {}
        for f in filas:
            d = f["desde"].isoformat() if hasattr(f["desde"], "isoformat") else str(f["desde"])
            self.p.setdefault((f["concepto"], f["tarjeta"]), []).append((d, float(f["valor"])))
        for k in self.p:
            self.p[k].sort()
        self.feriados = {(x["fecha"].isoformat() if hasattr(x["fecha"], "isoformat") else str(x["fecha"])) for x in feriados}

    def v(self, concepto, fecha, tarjeta=None, defecto=0.0):
        lista = self.p.get((concepto, tarjeta)) or self.p.get((concepto, None)) or []
        val = defecto
        for desde, valor in lista:
            if fecha >= desde:
                val = valor
        return val

    def habil(self, d: date, n: int) -> date:
        n = int(n)
        while n > 0:
            d += timedelta(days=1)
            if d.weekday() < 5 and d.isoformat() not in self.feriados:
                n -= 1
        return d


def leer_parametros(cur):
    """Lee los parámetros de la empresa; si todavía no tiene, crea los iniciales."""
    cur.execute("SELECT concepto, tarjeta, desde, valor FROM tarjetas_parametros")
    filas = cur.fetchall()
    if not filas:
        for c, tj, d, v, nota in PARAMETROS_INICIALES:
            cur.execute("INSERT INTO tarjetas_parametros (concepto, tarjeta, desde, valor, nota) VALUES (%s,%s,%s,%s,%s)",
                        (c, tj, d, v, nota))
        cur.execute("SELECT concepto, tarjeta, desde, valor FROM tarjetas_parametros")
        filas = cur.fetchall()
    cur.execute("SELECT fecha FROM tarjetas_feriados")
    fer = cur.fetchall()
    if not fer:
        for d, nom in FERIADOS_INICIALES:
            cur.execute("INSERT INTO tarjetas_feriados (fecha, nombre) VALUES (%s,%s)", (d, nom))
        cur.execute("SELECT fecha FROM tarjetas_feriados")
        fer = cur.fetchall()
    return Parametros(filas, fer)


def _calcular(P, f, tj, C, D, Pr, fa):
    ar = C * P.v("arancel_credito", f, tj) + D * P.v("arancel_debito", f, tj)
    cf = (C + D) * P.v("cobro_anticipado", f)
    iva = P.v("iva", f) * (ar + cf)
    pe = P.v("percepcion_iva", f) * (ar + cf)
    ib = P.v("retencion_iibb", f) * (C + D - ar - cf - iva - pe)
    nc = C + D + Pr - ar - cf - iva - pe - ib
    return {"fv": f, "tj": tj, "fa_calc": fa, "C": _r(C), "D": _r(D), "P": _r(Pr),
            "ar": _r(ar), "cf": _r(cf), "iva": _r(iva), "pe": _r(pe), "ib": _r(ib), "nc": _r(nc)}


def filas_desde_turnos(turnos, P):
    filas = []
    for t in turnos:
        f = t["fecha"].isoformat() if hasattr(t["fecha"], "isoformat") else str(t["fecha"])
        pres = P.habil(date.fromisoformat(f), 1)          # presentación: día hábil siguiente al turno
        pc, pd = P.v("plazo_credito", f, defecto=8), P.v("plazo_debito", f, defecto=1)
        tarjetas = [("Visa", _r(t["visa_c"]), _r(t["visa_d"]), _r(t["propinas_tarjeta"])),
                    ("Master", _r(t["master"]), _r(t["maestro"]), 0.0),
                    ("Amex", _r(t["amex"]), 0.0, 0.0),
                    ("Otras", _r(t["otras_tarjetas"]), 0.0, 0.0)]
        for tj, C, D, Pr in tarjetas:
            if not (C or D or Pr):
                continue
            if pc == pd:   # crédito y débito se pagan juntos
                filas.append(_calcular(P, f, tj, C, D, Pr, P.habil(pres, pd).isoformat()))
            else:
                if D or Pr:
                    filas.append(_calcular(P, f, tj, 0.0, D, Pr, P.habil(pres, pd).isoformat()))
                if C:
                    filas.append(_calcular(P, f, tj, C, 0.0, 0.0, P.habil(pres, pc).isoformat()))
    return filas


def confirmar(filas, acreditaciones):
    """Asigna cada acreditación del banco a las ventas de su tarjeta con esa fecha calculada
    (o la más cercana sin asignar, hasta 4 días). Reparte el importe en proporción al neto."""
    grupos = {}
    for r in filas:
        r["banco"] = None
        r["fa"] = r["fa_calc"]
        r["conf"] = False
        grupos.setdefault((r["tj"], r["fa_calc"]), []).append(r)
    usados = set()
    huerfanas = []
    for a in sorted(acreditaciones, key=lambda x: (x["fecha"], x["tarjeta"])):
        fa = a["fecha"].isoformat() if hasattr(a["fecha"], "isoformat") else str(a["fecha"])
        tj = a["tarjeta"]
        clave = (tj, fa)
        if clave not in grupos or clave in usados:
            cand = [k for k in grupos if k[0] == tj and k not in usados
                    and abs((date.fromisoformat(k[1]) - date.fromisoformat(fa)).days) <= 4]
            cand.sort(key=lambda k: abs((date.fromisoformat(k[1]) - date.fromisoformat(fa)).days))
            clave = cand[0] if cand else None
        if not clave:
            huerfanas.append({"fv": fa, "tj": tj, "fa_calc": None, "fa": fa, "C": 0, "D": 0, "P": 0,
                              "ar": 0, "cf": 0, "iva": 0, "pe": 0, "ib": 0, "nc": 0,
                              "banco": _r(a["importe"]), "conf": True, "sin_venta": True})
            continue
        usados.add(clave)
        g = grupos[clave]
        base = sum(r["nc"] for r in g) or 1
        resto = _r(a["importe"])
        for i, r in enumerate(g):
            parte = resto if i == len(g) - 1 else _r(float(a["importe"]) * r["nc"] / base)
            resto = _r(resto - parte)
            r["banco"] = _r((r["banco"] or 0) + parte)
            r["fa"] = fa
            r["conf"] = True
    return filas + huerfanas


# ---------------------------------------------------------------- esquema
def asegurar_esquema():
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS tarjetas_acreditaciones (
                    id serial PRIMARY KEY,
                    empresa_id int NOT NULL DEFAULT current_setting('app.empresa')::int,
                    fecha date NOT NULL,
                    tarjeta text NOT NULL,          -- Visa | Master | Amex | Otras
                    importe numeric NOT NULL,       -- neto que entró al banco
                    origen text,                    -- de dónde salió el dato
                    creado timestamp DEFAULT now()
                );
                CREATE INDEX IF NOT EXISTS tarjetas_acreditaciones_empresa ON tarjetas_acreditaciones (empresa_id);
                ALTER TABLE tarjetas_acreditaciones ENABLE ROW LEVEL SECURITY;
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS tarjetas_parametros (
                    id serial PRIMARY KEY,
                    empresa_id int NOT NULL DEFAULT current_setting('app.empresa')::int,
                    concepto text NOT NULL,      -- arancel_credito, arancel_debito, cobro_anticipado, plazo_credito, ...
                    tarjeta text,                -- Visa | Master | Amex | Otras (vacío = todas)
                    desde date NOT NULL,         -- vigencia
                    valor numeric NOT NULL,
                    nota text
                );
                CREATE TABLE IF NOT EXISTS tarjetas_feriados (
                    id serial PRIMARY KEY,
                    empresa_id int NOT NULL DEFAULT current_setting('app.empresa')::int,
                    fecha date NOT NULL,
                    nombre text
                );
                ALTER TABLE tarjetas_parametros ENABLE ROW LEVEL SECURITY;
                ALTER TABLE tarjetas_feriados ENABLE ROW LEVEL SECURITY;
            """)
            for tabla in ("tarjetas_parametros", "tarjetas_feriados"):
                cur.execute(f"DROP POLICY IF EXISTS por_empresa ON {tabla}")
                cur.execute(f"""CREATE POLICY por_empresa ON {tabla}
                               USING (empresa_id = current_setting('app.empresa', true)::int)
                               WITH CHECK (empresa_id = current_setting('app.empresa', true)::int)""")
                try:
                    cur.execute(f"GRANT ALL ON {tabla} TO cbc_app")
                    cur.execute(f"GRANT ALL ON SEQUENCE {tabla}_id_seq TO cbc_app")
                except Exception:
                    pass
            cur.execute("DROP POLICY IF EXISTS por_empresa ON tarjetas_acreditaciones")
            cur.execute("""CREATE POLICY por_empresa ON tarjetas_acreditaciones
                           USING (empresa_id = current_setting('app.empresa', true)::int)
                           WITH CHECK (empresa_id = current_setting('app.empresa', true)::int)""")
            try:
                cur.execute("GRANT ALL ON tarjetas_acreditaciones TO cbc_app")
                cur.execute("GRANT ALL ON SEQUENCE tarjetas_acreditaciones_id_seq TO cbc_app")
            except Exception:
                pass
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- endpoints
@router.get("/tarjetas/lotes")
def lotes(desde: str, hasta: str):
    """Filas de la planilla de tarjetas: ventas calculadas desde los turnos y su confirmación
    del banco. Trae 60 días antes de 'desde' para los saldos iniciales."""
    d0 = (date.fromisoformat(desde) - timedelta(days=60)).isoformat()
    h1 = (date.fromisoformat(hasta) + timedelta(days=20)).isoformat()
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT fecha, visa_c, visa_d, master, maestro, amex, otras_tarjetas, propinas_tarjeta
                           FROM turnos_caja WHERE fecha BETWEEN %s AND %s AND estado <> 'BORRADOR'
                           ORDER BY fecha, caja""", (d0, hasta))
            turnos = cur.fetchall()
            cur.execute("SELECT fecha, tarjeta, importe FROM tarjetas_acreditaciones WHERE fecha BETWEEN %s AND %s",
                        (d0, h1))
            acr = cur.fetchall()
            P = leer_parametros(cur)
        conn.commit()
    finally:
        conn.close()
    filas = confirmar(filas_desde_turnos(turnos, P), acr)
    filas.sort(key=lambda r: (r["fv"], ["Visa", "Master", "Amex", "Otras"].index(r["tj"])
                              if r["tj"] in ("Visa", "Master", "Amex", "Otras") else 9, r["fa"] or ""))
    return {"filas": filas}


class AcreditacionIn(BaseModel):
    fecha: str
    tarjeta: str
    importe: float
    origen: Optional[str] = None


@router.post("/tarjetas/acreditaciones")
def cargar_acreditaciones(items: List[AcreditacionIn]):
    if not items:
        raise HTTPException(400, "Sin acreditaciones")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            for a in items:
                cur.execute("""INSERT INTO tarjetas_acreditaciones (fecha, tarjeta, importe, origen)
                               VALUES (%s, %s, %s, %s)""", (a.fecha, a.tarjeta, a.importe, a.origen))
        conn.commit()
        return {"cargadas": len(items)}
    finally:
        conn.close()


@router.get("/tarjetas/acreditaciones")
def listar_acreditaciones(desde: Optional[str] = None, hasta: Optional[str] = None):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT id, fecha, tarjeta, importe, origen FROM tarjetas_acreditaciones
                           WHERE (%s::date IS NULL OR fecha >= %s::date) AND (%s::date IS NULL OR fecha <= %s::date)
                           ORDER BY fecha, tarjeta""", (desde, desde, hasta, hasta))
            return cur.fetchall()
    finally:
        conn.close()


# ---------------------------------------------------------------- parámetros (Configuración → Tarjetas)
@router.get("/tarjetas/parametros")
def ver_parametros():
    conn = _conn()
    try:
        with conn.cursor() as cur:
            leer_parametros(cur)
            cur.execute("SELECT id, concepto, tarjeta, desde, valor, nota FROM tarjetas_parametros ORDER BY concepto, tarjeta NULLS FIRST, desde")
            par = cur.fetchall()
            cur.execute("SELECT id, fecha, nombre FROM tarjetas_feriados ORDER BY fecha")
            fer = cur.fetchall()
        conn.commit()
        return {"parametros": par, "feriados": fer}
    finally:
        conn.close()


class ParametroIn(BaseModel):
    concepto: str
    tarjeta: Optional[str] = None
    desde: str
    valor: float
    nota: Optional[str] = None


CONCEPTOS = ("arancel_credito", "arancel_debito", "cobro_anticipado", "plazo_credito", "plazo_debito",
             "iva", "percepcion_iva", "retencion_iibb")


@router.post("/tarjetas/parametros")
def nueva_vigencia(p: ParametroIn):
    """Un valor nuevo desde una fecha (los anteriores quedan para el pasado)."""
    if p.concepto not in CONCEPTOS:
        raise HTTPException(400, "Concepto desconocido")
    if p.tarjeta and p.tarjeta not in TARJETAS:
        raise HTTPException(400, "Tarjeta desconocida")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO tarjetas_parametros (concepto, tarjeta, desde, valor, nota) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                        (p.concepto, p.tarjeta or None, p.desde, p.valor, p.nota))
            nid = cur.fetchone()["id"]
        conn.commit()
        return {"id": nid}
    finally:
        conn.close()


class FeriadoIn(BaseModel):
    fecha: str
    nombre: Optional[str] = None


@router.post("/tarjetas/feriados")
def nuevo_feriado(f: FeriadoIn):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO tarjetas_feriados (fecha, nombre) VALUES (%s,%s) RETURNING id", (f.fecha, f.nombre))
            nid = cur.fetchone()["id"]
        conn.commit()
        return {"id": nid}
    finally:
        conn.close()
