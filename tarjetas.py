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
# Feriados (días sin presentación ni acreditación)
FERIADOS = {
    "2025-11-21", "2025-11-24", "2025-12-08", "2025-12-24", "2025-12-25", "2025-12-31",
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-03-23", "2026-03-24", "2026-04-02", "2026-04-03",
    "2026-05-01", "2026-05-25", "2026-06-15", "2026-06-20", "2026-07-09", "2026-07-10",
    "2026-08-17", "2026-10-12", "2026-11-23", "2026-12-07", "2026-12-08", "2026-12-24",
    "2026-12-25", "2026-12-31",
}
# Arancel crédito por tarjeta
TASA_CREDITO = {"Visa": 0.02, "Master": 0.02, "Amex": 0.025, "Otras": 0.02}
# Arancel débito por tarjeta, con vigencia (desde, tasa)
TASA_DEBITO = {
    "Visa": [("2025-01-01", 0.010), ("2026-04-01", 0.012), ("2026-10-01", 0.014)],
    "Master": [("2025-01-01", 0.012), ("2026-05-01", 0.014), ("2026-11-01", 0.016)],
    "Amex": [("2025-01-01", 0.010)], "Otras": [("2025-01-01", 0.010)],
}
# Cobro anticipado: tasa del mes sobre crédito + débito (tomada de las liquidaciones de Payway)
COBRO_ANTICIPADO = {"2025-12": 0.03072, "2026-01": 0.03056, "2026-02": 0.03087,
                    "2026-03": 0.03401, "2026-04": 0.02851}
COBRO_ANTICIPADO_DESDE = "2025-12-10"
# Plazos en días hábiles desde la presentación (que es el día hábil siguiente al turno)
PLAZO_DEBITO = 1
PLAZO_CREDITO = 8
PLAZO_CON_ANTICIPADO = 1
# Hasta esta fecha Payway pagó todo al día hábil siguiente (crédito incluido)
PLAZO_CORTO_HASTA = "2026-04-30"
IVA, PERCEPCION, IIBB = 0.21, 0.03, 0.025


def _habil(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in FERIADOS:
            n -= 1
    return d


def _tasa_debito(tj, f):
    t = TASA_DEBITO.get(tj, [("2025-01-01", 0.01)])
    v = t[0][1]
    for desde, tasa in t:
        if f >= desde:
            v = tasa
    return v


def _anticipado(f):
    if f < COBRO_ANTICIPADO_DESDE:
        return 0.0
    return COBRO_ANTICIPADO.get(f[:7], 0.0)


def _calcular(f, tj, C, D, P, fa):
    ar = C * TASA_CREDITO.get(tj, 0.02) + D * _tasa_debito(tj, f)
    cf = (C + D) * _anticipado(f)
    iva = IVA * (ar + cf)
    pe = PERCEPCION * (ar + cf)
    ib = IIBB * (C + D - ar - cf - iva - pe)
    nc = C + D + P - ar - cf - iva - pe - ib
    return {"fv": f, "tj": tj, "fa_calc": fa, "C": _r(C), "D": _r(D), "P": _r(P),
            "ar": _r(ar), "cf": _r(cf), "iva": _r(iva), "pe": _r(pe), "ib": _r(ib), "nc": _r(nc)}


def filas_desde_turnos(turnos):
    filas = []
    for t in turnos:
        f = t["fecha"].isoformat() if hasattr(t["fecha"], "isoformat") else str(t["fecha"])
        pres = _habil(date.fromisoformat(f), 1)
        con_ant = f <= PLAZO_CORTO_HASTA
        tarjetas = [("Visa", _r(t["visa_c"]), _r(t["visa_d"]), _r(t["propinas_tarjeta"])),
                    ("Master", _r(t["master"]), _r(t["maestro"]), 0.0),
                    ("Amex", _r(t["amex"]), 0.0, 0.0),
                    ("Otras", _r(t["otras_tarjetas"]), 0.0, 0.0)]
        for tj, C, D, P in tarjetas:
            if not (C or D or P):
                continue
            if con_ant:
                filas.append(_calcular(f, tj, C, D, P, _habil(pres, PLAZO_CON_ANTICIPADO).isoformat()))
            else:
                if D or P:
                    filas.append(_calcular(f, tj, 0.0, D, P, _habil(pres, PLAZO_DEBITO).isoformat()))
                if C:
                    filas.append(_calcular(f, tj, C, 0.0, 0.0, _habil(pres, PLAZO_CREDITO).isoformat()))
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
    finally:
        conn.close()
    filas = confirmar(filas_desde_turnos(turnos), acr)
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
