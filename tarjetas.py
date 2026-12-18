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


def _calcular_qr(P, f, Q):
    """QR (transferencia al banco): entra en el día, con su propio arancel, IVA y ret. IIBB (sin percepción)."""
    ar = Q * P.v("arancel_qr", f, defecto=0.008)
    iva = P.v("iva", f) * ar
    ib = Q * P.v("retencion_iibb", f)
    return {"fv": f, "tj": "QR", "fa_calc": f, "C": 0.0, "D": 0.0, "Q": Q, "P": 0.0, "ar": _r(ar), "cf": 0.0,
            "iva": _r(iva), "pe": 0.0, "ib": _r(ib), "nc": _r(Q - ar - iva - ib)}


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
        if _r(t.get("qr")):
            filas.append(_calcular_qr(P, f, _r(t["qr"])))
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
            r["acr"] = a.get("id")
    return filas + huerfanas


# ---------------------------------------------------------------- devengamiento (MANUAL, Fórmulas 1)
# Con cada cierre de turno, el arancel y el pago anticipado se devengan en el mes de la venta
# contra la regularizadora "Aranceles devengados a descontar" (se cancela al liquidar Payway).
# Cuadro de resultados (Emi, 14-12-2026): grupo "Aranceles Tarjetas de Crédito" con dos cuentas,
# Aranceles Normales y Aranceles por Pagos Anticipados; el detalle por tarjeta va en la descripción
# de cada línea y en la planilla de tarjetas, no en el plan de cuentas.
CTA_NORMALES = "Aranceles Normales"
CTA_ANTICIPADOS = "Aranceles por Pagos Anticipados"
CTA_A_DESCONTAR = "Aranceles devengados a descontar"
CTA_DIF_LIQ = "Diferencias de liquidación a conciliar"
CTA_TARJ_PEND = "Tarj. Credit. Pend. Acreditacion"
CTA_IVA_CF = "IVA Crédito Fiscal"
CTA_PERCEP = "Iva Percepciones Bancarias RG 2408"
CTA_RET_IIBB = "Retenciones IIBB"


def _crear_cuentas(cur):
    """Crea (una sola vez) las cuentas del devengamiento en el plan común y da de baja
    'Comisiones Tarjetas de Crédito' si no tiene movimientos."""
    cur.execute("ALTER TABLE plan_de_cuentas ADD COLUMN IF NOT EXISTS codigo_interno text")
    cur.execute("SELECT * FROM plan_de_cuentas WHERE nombre = 'Comisiones Tarjetas de Crédito' ORDER BY id LIMIT 1")
    com = cur.fetchone()
    cur.execute("SELECT * FROM plan_de_cuentas WHERE nombre = 'Tarj. Credit. Pend. Acreditacion' ORDER BY id LIMIT 1")
    tp = cur.fetchone()
    if not com or not tp:
        return

    def crear(m, n4, d4, n5, d5, n6, nombre, codigo):
        cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (nombre,))
        if cur.fetchone():
            return
        cur.execute("""INSERT INTO plan_de_cuentas (niv1, niv1_desc, niv2, niv2_desc, niv3, niv3_desc, niv4, niv4_desc,
                           niv5, niv5_desc, niv6, niv6_desc, nombre, id_codigo, activo, signo, dd, fondo, moneda, codigo_interno)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s,%s,%s,%s,%s)""",
                    (m["niv1"], m["niv1_desc"], m["niv2"], m["niv2_desc"], m["niv3"], m["niv3_desc"], n4, d4, n5, d5,
                     n6, nombre, nombre, f'{m["niv1"]}.{m["niv2"]}.{m["niv3"]}.{n4}.{n5}.{n6}.',
                     m.get("signo"), m.get("dd"), m.get("fondo"), m.get("moneda"), codigo))

    # Grupo nuevo dentro de Otros Costos Variables (siguiente niv4 libre)
    cur.execute("SELECT niv4 FROM plan_de_cuentas WHERE niv4_desc = 'Aranceles Tarjetas de Crédito' LIMIT 1")
    f = cur.fetchone()
    if f:
        n4 = f["niv4"]
    else:
        cur.execute("SELECT COALESCE(MAX(niv4), 0) + 1 AS n FROM plan_de_cuentas WHERE niv1=%s AND niv2=%s AND niv3=%s",
                    (com["niv1"], com["niv2"], com["niv3"]))
        n4 = cur.fetchone()["n"]
    g = "Aranceles Tarjetas de Crédito"
    crear(com, n4, g, 1, g, 1, CTA_NORMALES, "ARANCELES_NORMALES")
    crear(com, n4, g, 1, g, 2, CTA_ANTICIPADOS, "ARANCELES_ANTICIPADOS")
    # Regularizadora debajo de Tarjetas pendientes (siguiente niv6 libre en Créditos Corrientes)
    cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (CTA_A_DESCONTAR,))
    if not cur.fetchone():
        cur.execute("""SELECT niv6 FROM plan_de_cuentas WHERE niv1=%s AND niv2=%s AND niv3=%s AND niv4=%s AND niv5=%s""",
                    (tp["niv1"], tp["niv2"], tp["niv3"], tp["niv4"], tp["niv5"]))
        usados = {r["niv6"] for r in cur.fetchall()}
        n6 = next(i for i in range(tp["niv6"] + 1, 100) if i not in usados)
        crear(tp, tp["niv4"], tp["niv4_desc"], tp["niv5"], tp["niv5_desc"], n6, CTA_A_DESCONTAR, "ARANCELES_A_DESCONTAR")
    # Transitoria de diferencias de liquidación (Créditos Corrientes, siguiente niv6 libre)
    cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (CTA_DIF_LIQ,))
    if not cur.fetchone():
        cur.execute("""SELECT niv6 FROM plan_de_cuentas WHERE niv1=%s AND niv2=%s AND niv3=%s AND niv4=%s AND niv5=%s""",
                    (tp["niv1"], tp["niv2"], tp["niv3"], tp["niv4"], tp["niv5"]))
        usados = {r["niv6"] for r in cur.fetchall()}
        n6 = next(i for i in range(tp["niv6"] + 1, 100) if i not in usados)
        crear(tp, tp["niv4"], tp["niv4_desc"], tp["niv5"], tp["niv5_desc"], n6, CTA_DIF_LIQ, "DIF_LIQUIDACION_TARJETAS")
    # Baja de la cuenta vieja si nunca se usó
    cur.execute("SELECT 1 FROM asiento_lineas WHERE id_cuenta = %s LIMIT 1", (com["id"],))
    if not cur.fetchone():
        cur.execute("UPDATE plan_de_cuentas SET activo = false WHERE id = %s", (com["id"],))


def cobertura_payway(cur):
    """Días cuyas ventas con tarjeta salen de los resúmenes de Payway (rango de fechas de venta) y
    días cuyo QR sale del banco. Mismo criterio que la planilla de tarjetas (lotes)."""
    cur.execute("SELECT min(fecha_venta) AS a, max(fecha_venta) AS b FROM tarjetas_payway WHERE tarjeta <> 'QR'")
    rango = cur.fetchone() or {}
    cur.execute("SELECT DISTINCT fecha_venta FROM tarjetas_payway WHERE tarjeta = 'QR'")
    qr = {r["fecha_venta"] for r in cur.fetchall()}
    return rango.get("a"), rango.get("b"), qr


def _en_payway(fecha, cob):
    a, b, _ = cob
    return bool(a and a <= fecha <= b)


def lineas_devengamiento(cur, t, etiqueta, P=None, cob=None):
    """Líneas del devengamiento de un turno: por tarjeta, Debe Aranceles Normales (arancel) y
    Debe Aranceles por Pagos Anticipados (cobro anticipado) / Haber Aranceles devengados a descontar.
    Los días que cubren los resúmenes de Payway (y los QR cargados del banco) no se devengan acá:
    los devenga el asiento diario de Payway (/tarjetas/asientos_payway), igual que la planilla."""
    P = P or leer_parametros(cur)
    cob = cob or cobertura_payway(cur)
    f = t["fecha"] if hasattr(t["fecha"], "isoformat") else date.fromisoformat(str(t["fecha"]))
    if _en_payway(f, cob):
        t = {**t, **{k: 0 for k in ("visa_c", "visa_d", "master", "maestro", "amex", "otras_tarjetas", "propinas_tarjeta")}}
    if f in cob[2]:
        t = {**t, "qr": 0}
    por_tj = {}
    for r in filas_desde_turnos([t], P):
        a = por_tj.setdefault(r["tj"], [0.0, 0.0])
        a[0] += r["ar"]
        a[1] += r["cf"]
    lineas = []
    for tj in (*TARJETAS, "QR"):
        if tj not in por_tj:
            continue
        ar, cf = _r(por_tj[tj][0]), _r(por_tj[tj][1])
        if ar >= 0.01:
            lineas.append((CTA_NORMALES, ar, 0, f"{etiqueta} - arancel {tj}"))
        if cf >= 0.01:
            lineas.append((CTA_ANTICIPADOS, cf, 0, f"{etiqueta} - pago anticipado {tj}"))
        if ar + cf >= 0.01:
            lineas.append((CTA_A_DESCONTAR, 0, _r(ar + cf), f"{etiqueta} - aranceles {tj} a descontar"))
    return lineas


def _insertar_lineas(cur, id_asiento, lineas, ids=None):
    for cuenta, d, h, desc in lineas:
        if ids and cuenta in ids:
            idc = ids[cuenta]
        else:
            cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (cuenta,))
            f = cur.fetchone()
            idc = f["id"] if f else None
        cur.execute("""INSERT INTO asiento_lineas (id_asiento, cuenta_patrimonial, id_cuenta, debe, haber, descripcion)
                       VALUES (%s,%s,%s,%s,%s,%s)""", (id_asiento, cuenta, idc, d, h, desc))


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
                -- Lo que dice Payway (resumen mensual), por venta, tarjeta y fecha de pago. Es la verdad:
                -- donde existe, la planilla usa esto y no lo que cargó la cajera (Emi, 16-12-2026).
                CREATE TABLE IF NOT EXISTS tarjetas_payway (
                    id serial PRIMARY KEY,
                    empresa_id int NOT NULL DEFAULT current_setting('app.empresa')::int,
                    fecha_venta date NOT NULL,
                    fecha_pago date NOT NULL,
                    tarjeta text NOT NULL,
                    lote text,
                    credito numeric NOT NULL DEFAULT 0,
                    debito numeric NOT NULL DEFAULT 0,
                    propinas numeric NOT NULL DEFAULT 0,
                    arancel numeric NOT NULL DEFAULT 0,
                    cobro_anticipado numeric NOT NULL DEFAULT 0,
                    iva numeric NOT NULL DEFAULT 0,
                    percepcion_iva numeric NOT NULL DEFAULT 0,
                    retencion_iibb numeric NOT NULL DEFAULT 0,
                    creado timestamp DEFAULT now(),
                    UNIQUE (empresa_id, fecha_venta, fecha_pago, tarjeta)
                );
                -- Cobros por QR (transferencias): no vienen en los resúmenes, salen del banco. tarjeta = 'QR'.
                ALTER TABLE tarjetas_payway ADD COLUMN IF NOT EXISTS qr numeric NOT NULL DEFAULT 0;
                ALTER TABLE tarjetas_payway ENABLE ROW LEVEL SECURITY;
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
            for tabla in ("tarjetas_parametros", "tarjetas_feriados", "tarjetas_payway"):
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
            # Vínculos entre asientos (17-12-2026): "este asiento cancela (en parte) a aquel". De ahí sale la cadena.
            cur.execute("""
                CREATE TABLE IF NOT EXISTS asiento_vinculos (
                    id serial PRIMARY KEY,
                    empresa_id int NOT NULL DEFAULT current_setting('app.empresa')::int,
                    id_origen int NOT NULL,        -- el hecho original (la venta, la compra)
                    id_cancelador int NOT NULL,    -- el que lo cancela, total o parcialmente (cobro, pago)
                    importe numeric,               -- cuánto cancela
                    nota text,
                    creado timestamp DEFAULT now()
                );
                CREATE INDEX IF NOT EXISTS asiento_vinculos_empresa ON asiento_vinculos (empresa_id);
                ALTER TABLE asiento_vinculos ENABLE ROW LEVEL SECURITY;
            """)
            cur.execute("DROP POLICY IF EXISTS por_empresa ON asiento_vinculos")
            cur.execute("""CREATE POLICY por_empresa ON asiento_vinculos
                           USING (empresa_id = current_setting('app.empresa', true)::int)
                           WITH CHECK (empresa_id = current_setting('app.empresa', true)::int)""")
            try:
                cur.execute("GRANT ALL ON asiento_vinculos TO cbc_app")
                cur.execute("GRANT ALL ON SEQUENCE asiento_vinculos_id_seq TO cbc_app")
            except Exception:
                pass
            _crear_cuentas(cur)
        conn.commit()
    finally:
        conn.close()


class VinculoIn(BaseModel):
    id_origen: int
    id_cancelador: int
    importe: Optional[float] = None
    nota: Optional[str] = None


@router.post("/vinculos")
def crear_vinculo(v: VinculoIn):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM asientos WHERE id = ANY(%s)", ([v.id_origen, v.id_cancelador],))
            if len(cur.fetchall()) != len({v.id_origen, v.id_cancelador}):
                raise HTTPException(404, "Alguno de los dos asientos no existe")
            cur.execute("""SELECT id FROM asiento_vinculos WHERE id_origen = %s AND id_cancelador = %s""",
                        (v.id_origen, v.id_cancelador))
            if cur.fetchone():
                raise HTTPException(409, "Ese vínculo ya existe")
            cur.execute("""INSERT INTO asiento_vinculos (id_origen, id_cancelador, importe, nota)
                           VALUES (%s,%s,%s,%s) RETURNING id""", (v.id_origen, v.id_cancelador, v.importe, v.nota))
            nuevo = cur.fetchone()["id"]
        conn.commit()
        return {"id": nuevo}
    finally:
        conn.close()


@router.get("/vinculos")
def listar_vinculos():
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, id_origen, id_cancelador, importe, nota FROM asiento_vinculos ORDER BY id")
            return cur.fetchall()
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
            cur.execute("""SELECT fecha, visa_c, visa_d, master, maestro, amex, otras_tarjetas, qr, propinas_tarjeta
                           FROM turnos_caja WHERE fecha BETWEEN %s AND %s AND estado <> 'BORRADOR'
                           ORDER BY fecha, caja""", (d0, hasta))
            turnos = cur.fetchall()
            cur.execute("SELECT fecha, tarjeta, importe FROM tarjetas_acreditaciones WHERE fecha BETWEEN %s AND %s",
                        (d0, h1))
            acr = cur.fetchall()
            cur.execute("SELECT min(fecha_venta) AS a, max(fecha_venta) AS b FROM tarjetas_payway WHERE tarjeta <> 'QR'")
            rango = cur.fetchone()
            cur.execute("SELECT * FROM tarjetas_payway WHERE fecha_venta BETWEEN %s AND %s ORDER BY fecha_venta", (d0, hasta))
            payway = cur.fetchall()
            P = leer_parametros(cur)
        conn.commit()
    finally:
        conn.close()
    if rango and rango["a"]:
        # Los días que cubren los resúmenes de Payway salen de Payway; el resto, del turno. Lo que
        # Payway ya explicó de cada depósito se descuenta, para no asignarlo otra vez.
        # El QR no viene en Payway: en esos días, si el banco todavía no está cargado, queda el del turno.
        SIN = {k: 0 for k in ("visa_c", "visa_d", "master", "maestro", "amex", "otras_tarjetas", "propinas_tarjeta")}
        qr_banco = {p["fecha_venta"] for p in payway if p["tarjeta"] == "QR"}
        turnos = [{**t, **(SIN if rango["a"] <= t["fecha"] <= rango["b"] else {}),
                   "qr": 0 if t["fecha"] in qr_banco else t["qr"]} for t in turnos]
        de_payway = [_fila_payway(p) for p in payway]
        explicado = {}
        for f in de_payway:
            explicado[(f["fa"], f["tj"])] = explicado.get((f["fa"], f["tj"]), 0) + f["nc"]
        pendientes = []
        for x in acr:
            resto = _r(float(x["importe"]) - explicado.pop((x["fecha"].isoformat(), x["tarjeta"]), 0))
            # Dentro del período cubierto manda el resumen; el resto solo interesa para las ventas posteriores.
            if x["fecha"] <= rango["a"]:
                pendientes.append(x)
            elif resto > 1 and x["fecha"] > rango["b"]:
                pendientes.append({**x, "importe": resto})
        filas = confirmar(filas_desde_turnos(turnos, P), pendientes) + de_payway
    else:
        filas = confirmar(filas_desde_turnos(turnos, P), acr)
    filas.sort(key=lambda r: (r["fv"], ["Visa", "Master", "Amex", "Otras", "QR"].index(r["tj"])
                              if r["tj"] in ("Visa", "Master", "Amex", "Otras", "QR") else 9, r["fa"] or ""))
    return {"filas": filas}


def _fila_payway(p):
    C, D, Pr, Q = _r(p["credito"]), _r(p["debito"]), _r(p["propinas"]), _r(p["qr"])
    ar, cf, iva, pe, ib = (_r(p[k]) for k in ("arancel", "cobro_anticipado", "iva", "percepcion_iva", "retencion_iibb"))
    neto = _r(C + D + Q + Pr - ar - cf - iva - pe - ib)
    fa = p["fecha_pago"].isoformat()
    return {"fv": p["fecha_venta"].isoformat(), "tj": p["tarjeta"], "fa_calc": fa, "fa": fa, "C": C, "D": D, "Q": Q, "P": Pr,
            "ar": ar, "cf": cf, "iva": iva, "pe": pe, "ib": ib, "nc": neto, "banco": neto, "conf": True,
            "lote": p["lote"], "fuente": "BANCO" if p["tarjeta"] == "QR" else "PAYWAY"}


class PaywayIn(BaseModel):
    fecha_venta: str
    fecha_pago: str
    tarjeta: str
    lote: Optional[str] = None
    credito: float = 0
    debito: float = 0
    qr: float = 0
    propinas: float = 0
    arancel: float = 0
    cobro_anticipado: float = 0
    iva: float = 0
    percepcion_iva: float = 0
    retencion_iibb: float = 0


@router.post("/tarjetas/payway")
def cargar_payway(items: List[PaywayIn]):
    """Carga lo que dicen los resúmenes de Payway. Reemplaza todo lo que hubiera entre la primera y
    la última fecha de venta recibidas. No genera asientos: solo alimenta la planilla.
    Los QR (tarjeta 'QR', del banco) se cargan aparte y no pisan lo de Payway, ni al revés."""
    if not items:
        raise HTTPException(400, "Sin datos")
    es_qr = {i.tarjeta == "QR" for i in items}
    if len(es_qr) > 1:
        raise HTTPException(400, "Los QR se cargan separados de las tarjetas")
    fechas = [date.fromisoformat(i.fecha_venta) for i in items]
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tarjetas_payway WHERE fecha_venta BETWEEN %s AND %s AND (tarjeta = 'QR') = %s",
                        (min(fechas), max(fechas), es_qr.pop()))
            for i in items:
                cur.execute("""INSERT INTO tarjetas_payway (fecha_venta, fecha_pago, tarjeta, lote, credito, debito, qr, propinas,
                                   arancel, cobro_anticipado, iva, percepcion_iva, retencion_iibb)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (i.fecha_venta, i.fecha_pago, i.tarjeta, i.lote, i.credito, i.debito, i.qr, i.propinas, i.arancel,
                             i.cobro_anticipado, i.iva, i.percepcion_iva, i.retencion_iibb))
        conn.commit()
        return {"ok": True, "filas": len(items)}
    finally:
        conn.close()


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


# ---------------------------------------------------------------- devengamiento de turnos ya cerrados
@router.post("/tarjetas/devengar_turnos")
def devengar_turnos(rehacer: bool = False):
    """Agrega el devengamiento de aranceles al asiento de cada turno contabilizado que todavía
    no lo tiene (los cerrados antes del 14-12-2026). No duplica: si el asiento ya lo tiene, lo saltea.
    rehacer=true: borra el devengamiento de todos los turnos y lo vuelve a armar.
    Un candado impide que corran dos a la vez."""
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(7340021) AS ok")
            if not cur.fetchone()["ok"]:
                raise HTTPException(409, "Ya se está devengando; esperá a que termine.")
            cur.execute("SELECT id, nombre FROM plan_de_cuentas WHERE nombre IN (%s, %s, %s)",
                        (CTA_NORMALES, CTA_ANTICIPADOS, CTA_A_DESCONTAR))
            ids = {r["nombre"]: r["id"] for r in cur.fetchall()}
            if len(ids) < 3:
                raise HTTPException(500, "Faltan las cuentas de aranceles en el plan")
            borradas = 0
            if rehacer:
                cur.execute("""DELETE FROM asiento_lineas al USING turnos_caja t
                               WHERE al.id_asiento = t.id_asiento AND al.id_cuenta = ANY(%s)""",
                            (list(ids.values()),))
                borradas = cur.rowcount
            cur.execute("""SELECT t.* FROM turnos_caja t
                           WHERE t.estado = 'CONTABILIZADO' AND t.id_asiento IS NOT NULL
                             AND NOT EXISTS (SELECT 1 FROM asiento_lineas al
                                             WHERE al.id_asiento = t.id_asiento AND al.id_cuenta = %s)
                           ORDER BY t.fecha, t.caja""", (ids[CTA_A_DESCONTAR],))
            turnos = cur.fetchall()
            P = leer_parametros(cur)
            hechos, normales, anticipados = 0, 0.0, 0.0
            for t in turnos:
                etiqueta = f"Turno {t['fecha']} caja {t['caja']} ({t.get('turno') or ''})"
                lineas = lineas_devengamiento(cur, t, etiqueta, P)
                if not lineas:
                    continue
                _insertar_lineas(cur, t["id_asiento"], lineas, ids)
                hechos += 1
                normales += sum(l[1] for l in lineas if l[0] == CTA_NORMALES)
                anticipados += sum(l[1] for l in lineas if l[0] == CTA_ANTICIPADOS)
        conn.commit()
        return {"lineas_borradas": borradas, "turnos": hechos, "aranceles_normales": _r(normales),
                "aranceles_pagos_anticipados": _r(anticipados)}
    finally:
        conn.close()


# ---------------------------------------------------------------- liquidaciones de Payway (paso 3)
# Las acreditaciones migradas del CBC viejo quedaron como Debe Banco / Haber Tarjetas Pendientes por
# el neto. No se tocan (el banco y Tesorería quedan igual): a cada liquidación de Payway se le suma un
# asiento complementario que la completa:
#   Debe Aranceles devengados a descontar + IVA CF + Percepción IVA + Retención IIBB (calculados)
#   Haber Tarjetas Pendientes (bruto − lo que entró al banco)
#   Diferencia (banco − neto calculado) → Diferencias de liquidación a conciliar
# Resultado igual al asiento de liquidación completo del MANUAL.
@router.post("/tarjetas/liquidar_migradas")
def liquidar_migradas(rehacer: bool = False, solo_borrar: bool = False, fecha: Optional[str] = None):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(7340022) AS ok")
            if not cur.fetchone()["ok"]:
                raise HTTPException(409, "Ya se están armando las liquidaciones; esperá a que termine.")
            nombres = (CTA_A_DESCONTAR, CTA_DIF_LIQ, CTA_TARJ_PEND, CTA_IVA_CF, CTA_PERCEP, CTA_RET_IIBB)
            cur.execute("SELECT id, nombre FROM plan_de_cuentas WHERE nombre = ANY(%s)", (list(nombres),))
            ids = {r["nombre"]: r["id"] for r in cur.fetchall()}
            falta = [n for n in nombres if n not in ids]
            if falta:
                raise HTTPException(500, f"Faltan cuentas: {', '.join(falta)}")
            borrados = 0
            if rehacer or solo_borrar:
                cur.execute("SELECT id FROM asientos WHERE tipo_origen = 'LIQUIDACION_TARJETAS'")
                viejos = [r["id"] for r in cur.fetchall()]
                if viejos:
                    cur.execute("DELETE FROM asiento_lineas WHERE id_asiento = ANY(%s)", (viejos,))
                    cur.execute("DELETE FROM asientos WHERE id = ANY(%s)", (viejos,))
                borrados = len(viejos)
            if solo_borrar:
                conn.commit()
                return {"asientos_borrados": borrados}
            cur.execute("SELECT descripcion FROM asientos WHERE tipo_origen = 'LIQUIDACION_TARJETAS' AND anulado = false")
            hechas = {d["descripcion"].split("[acr ")[-1].rstrip("]") for d in cur.fetchall() if "[acr " in (d["descripcion"] or "")}
            cur.execute("""SELECT fecha, visa_c, visa_d, master, maestro, amex, otras_tarjetas, qr, propinas_tarjeta
                           FROM turnos_caja WHERE estado = 'CONTABILIZADO' ORDER BY fecha, caja""")
            turnos = cur.fetchall()
            cur.execute("SELECT id, fecha, tarjeta, importe FROM tarjetas_acreditaciones ORDER BY fecha, tarjeta")
            acr = cur.fetchall()
            P = leer_parametros(cur)
            filas = confirmar(filas_desde_turnos(turnos, P), acr)
            por_acr = {}
            for r in filas:
                if r.get("acr") is not None:
                    por_acr.setdefault(r["acr"], []).append(r)
            hechos, sin_venta, tot = 0, [], {"bruto": 0.0, "banco": 0.0, "aranceles": 0.0, "iva": 0.0,
                                             "percepcion": 0.0, "iibb": 0.0, "diferencia": 0.0}
            for a in acr:
                if str(a["id"]) in hechas:
                    continue
                if fecha and str(a["fecha"]) != fecha:     # prueba acotada a una fecha de acreditación
                    continue
                g = por_acr.get(a["id"])
                if not g:
                    sin_venta.append({"fecha": str(a["fecha"]), "tarjeta": a["tarjeta"], "importe": _r(a["importe"])})
                    continue
                banco = _r(a["importe"])
                bruto = _r(sum(r["C"] + r["D"] + r["P"] for r in g))
                arcf = _r(sum(r["ar"] + r["cf"] for r in g))
                iva, pe, ib = _r(sum(r["iva"] for r in g)), _r(sum(r["pe"] for r in g)), _r(sum(r["ib"] for r in g))
                # diferencia = banco − neto calculado; se toma como cifra de cierre para que el asiento balancee al centavo
                dif = _r(arcf + iva + pe + ib - (bruto - banco))
                ventas = ", ".join(sorted({r["fv"] for r in g}))
                desc = f"Liquidación Payway {a['tarjeta']} {a['fecha']} (ventas {ventas}) [acr {a['id']}]"
                cur.execute("INSERT INTO asientos (tipo_origen, descripcion, fecha) VALUES ('LIQUIDACION_TARJETAS', %s, %s) RETURNING id",
                            (desc, a["fecha"]))
                ida = cur.fetchone()["id"]
                lineas = [(CTA_A_DESCONTAR, arcf, 0), (CTA_IVA_CF, iva, 0), (CTA_PERCEP, pe, 0), (CTA_RET_IIBB, ib, 0),
                          (CTA_TARJ_PEND, 0, _r(bruto - banco))]
                if dif > 0:
                    lineas.append((CTA_DIF_LIQ, 0, dif))
                elif dif < 0:
                    lineas.append((CTA_DIF_LIQ, -dif, 0))
                for cta, d, h in lineas:
                    if abs(d) < 0.005 and abs(h) < 0.005:
                        continue
                    if d < 0 or h < 0:      # signo invertido: se pasa al otro lado
                        d, h = (-h if h < 0 else 0) + max(d, 0), (-d if d < 0 else 0) + max(h, 0)
                    cur.execute("""INSERT INTO asiento_lineas (id_asiento, cuenta_patrimonial, id_cuenta, debe, haber, descripcion)
                                   VALUES (%s,%s,%s,%s,%s,%s)""", (ida, cta, ids[cta], d, h, desc))
                hechos += 1
                for k, v in (("bruto", bruto), ("banco", banco), ("aranceles", arcf), ("iva", iva), ("percepcion", pe),
                             ("iibb", ib), ("diferencia", dif)):
                    tot[k] += v
        conn.commit()
        return {"asientos_borrados": borrados, "liquidaciones": hechos, "totales": {k: _r(v) for k, v in tot.items()},
                "sin_venta": len(sin_venta), "sin_venta_importe": _r(sum(x["importe"] for x in sin_venta)),
                "sin_venta_detalle": sin_venta[:400]}
    finally:
        conn.close()


# ---------------------------------------------------------------- asientos desde Payway (18-12-2026)
# Emi (18-12-2026): el balance del CBC tiene que decir lo mismo que la planilla de tarjetas, cuya
# fuente son los resúmenes de Payway (y el banco para los QR). Por eso, en los días que cubren:
#  - Devengamiento: un asiento por fecha de venta (DEVENGAMIENTO_PAYWAY), por tarjeta:
#      Debe Aranceles Normales (arancel) / Debe Aranceles por Pagos Anticipados (cobro anticipado)
#      Haber Aranceles devengados a descontar.
#    Se borra el devengamiento calculado que tenían los asientos de esos turnos.
#  - Liquidación: un asiento por fecha de pago (LIQUIDACION_PAYWAY), complementario de la
#    acreditación migrada (Debe Banco / Haber Tarjetas Pendientes por el neto, que no se toca):
#      Debe Aranceles devengados a descontar + IVA CF + Percepción IVA + Retención IIBB
#      Haber Tarj. Credit. Pend. Acreditacion (la suma: así baja por el presentado).
#    Reemplaza los asientos LIQUIDACION_TARJETAS de esas fechas (calculados con lo de la cajera).
# Se puede rehacer: borra y vuelve a armar lo del período. Sin aplicar=true solo informa.
@router.post("/tarjetas/asientos_payway")
def asientos_payway(desde: str, hasta: str, aplicar: bool = False):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(7340024) AS ok")
            if not cur.fetchone()["ok"]:
                raise HTTPException(409, "Ya se están armando; esperá a que termine.")
            nombres = (CTA_NORMALES, CTA_ANTICIPADOS, CTA_A_DESCONTAR, CTA_TARJ_PEND, CTA_IVA_CF, CTA_PERCEP, CTA_RET_IIBB)
            cur.execute("SELECT id, nombre FROM plan_de_cuentas WHERE nombre = ANY(%s)", (list(nombres),))
            ids = {r["nombre"]: r["id"] for r in cur.fetchall()}
            falta = [n for n in nombres if n not in ids]
            if falta:
                raise HTTPException(500, f"Faltan cuentas: {', '.join(falta)}")
            cob = cobertura_payway(cur)
            d0, d1 = date.fromisoformat(desde), date.fromisoformat(hasta)

            # 1. Borrar lo anterior del período
            cur.execute("""SELECT id FROM asientos WHERE tipo_origen IN ('DEVENGAMIENTO_PAYWAY', 'LIQUIDACION_PAYWAY',
                           'LIQUIDACION_TARJETAS') AND fecha BETWEEN %s AND %s""", (d0, d1))
            viejos = [r["id"] for r in cur.fetchall()]
            if viejos:
                if _existe_tabla(cur, "asiento_vinculos"):
                    cur.execute("DELETE FROM asiento_vinculos WHERE id_origen = ANY(%s) OR id_cancelador = ANY(%s)",
                                (viejos, viejos))
                cur.execute("DELETE FROM asiento_lineas WHERE id_asiento = ANY(%s)", (viejos,))
                cur.execute("DELETE FROM asientos WHERE id = ANY(%s)", (viejos,))
            # devengamiento calculado de los turnos cubiertos por Payway
            cur.execute("""SELECT t.* FROM turnos_caja t WHERE t.estado = 'CONTABILIZADO' AND t.id_asiento IS NOT NULL
                           AND t.fecha BETWEEN %s AND %s ORDER BY t.fecha, t.caja""", (d0, d1))
            turnos = cur.fetchall()
            P = leer_parametros(cur)
            quitado = {"normales": 0.0, "anticipados": 0.0}
            turnos_tocados = 0
            for t in turnos:
                cur.execute("""SELECT id, id_cuenta, debe, haber FROM asiento_lineas
                               WHERE id_asiento = %s AND id_cuenta = ANY(%s)""",
                            (t["id_asiento"], [ids[CTA_NORMALES], ids[CTA_ANTICIPADOS], ids[CTA_A_DESCONTAR]]))
                ls = cur.fetchall()
                if not ls:
                    continue
                # se rehace con el criterio nuevo (si el día no está cubierto queda igual que antes)
                for l in ls:
                    if l["id_cuenta"] == ids[CTA_NORMALES]:
                        quitado["normales"] += float(l["debe"] or 0) - float(l["haber"] or 0)
                    elif l["id_cuenta"] == ids[CTA_ANTICIPADOS]:
                        quitado["anticipados"] += float(l["debe"] or 0) - float(l["haber"] or 0)
                cur.execute("DELETE FROM asiento_lineas WHERE id = ANY(%s)", ([l["id"] for l in ls],))
                etiqueta = f"Turno {t['fecha']} caja {t['caja']} ({t.get('turno') or ''})"
                nuevas = lineas_devengamiento(cur, t, etiqueta, P, cob)
                _insertar_lineas(cur, t["id_asiento"], nuevas, ids)
                for c, d, h, _ in nuevas:
                    if c == CTA_NORMALES:
                        quitado["normales"] -= d
                    elif c == CTA_ANTICIPADOS:
                        quitado["anticipados"] -= d
                turnos_tocados += 1

            # 2. Devengamiento por fecha de venta
            cur.execute("SELECT * FROM tarjetas_payway WHERE fecha_venta BETWEEN %s AND %s ORDER BY fecha_venta, tarjeta",
                        (d0, d1))
            pv = cur.fetchall()
            por_dia = {}
            for p in pv:
                if p["tarjeta"] != "QR" and not _en_payway(p["fecha_venta"], cob):
                    continue
                g = por_dia.setdefault(p["fecha_venta"], {})
                a = g.setdefault(p["tarjeta"], [0.0, 0.0])
                a[0] += float(p["arancel"] or 0)
                a[1] += float(p["cobro_anticipado"] or 0)
            dev = {"normales": 0.0, "anticipados": 0.0, "asientos": 0}
            orden = ["Visa", "Master", "Amex", "Otras", "QR"]
            for dia in sorted(por_dia):
                lineas = []
                for tj in sorted(por_dia[dia], key=lambda x: orden.index(x) if x in orden else 9):
                    ar, cf = _r(por_dia[dia][tj][0]), _r(por_dia[dia][tj][1])
                    if ar >= 0.01:
                        lineas.append((CTA_NORMALES, ar, 0, f"Ventas {dia} - arancel {tj} (Payway)"))
                    if cf >= 0.01:
                        lineas.append((CTA_ANTICIPADOS, cf, 0, f"Ventas {dia} - pago anticipado {tj} (Payway)"))
                    if ar + cf >= 0.01:
                        lineas.append((CTA_A_DESCONTAR, 0, _r(ar + cf), f"Ventas {dia} - aranceles {tj} a descontar (Payway)"))
                    dev["normales"] += ar
                    dev["anticipados"] += cf
                if not lineas:
                    continue
                cur.execute("""INSERT INTO asientos (tipo_origen, descripcion, fecha) VALUES ('DEVENGAMIENTO_PAYWAY', %s, %s)
                               RETURNING id""", (f"Aranceles de tarjetas de las ventas del {dia} (resumen Payway)", dia))
                _insertar_lineas(cur, cur.fetchone()["id"], lineas, ids)
                dev["asientos"] += 1

            # 3. Liquidación por fecha de pago
            cur.execute("SELECT * FROM tarjetas_payway WHERE fecha_pago BETWEEN %s AND %s ORDER BY fecha_pago, tarjeta",
                        (d0, d1))
            pp = cur.fetchall()
            por_pago = {}
            for p in pp:
                g = por_pago.setdefault(p["fecha_pago"], {})
                a = g.setdefault(p["tarjeta"], [0.0] * 4)
                a[0] += float(p["arancel"] or 0) + float(p["cobro_anticipado"] or 0)
                a[1] += float(p["iva"] or 0)
                a[2] += float(p["percepcion_iva"] or 0)
                a[3] += float(p["retencion_iibb"] or 0)
            liq = {"aranceles": 0.0, "iva": 0.0, "percepcion": 0.0, "iibb": 0.0, "asientos": 0}
            for dia in sorted(por_pago):
                lineas = []
                for tj in sorted(por_pago[dia], key=lambda x: orden.index(x) if x in orden else 9):
                    arcf, iva, pe, ib = (_r(x) for x in por_pago[dia][tj])
                    desc = f"Liquidación {tj} {dia} (Payway)" if tj != "QR" else f"Cobros QR {dia} (banco)"
                    for cta, v in ((CTA_A_DESCONTAR, arcf), (CTA_IVA_CF, iva), (CTA_PERCEP, pe), (CTA_RET_IIBB, ib)):
                        if abs(v) >= 0.01:
                            lineas.append((cta, v, 0, desc) if v > 0 else (cta, 0, -v, desc))
                    tot = _r(arcf + iva + pe + ib)
                    if abs(tot) >= 0.01:
                        lineas.append((CTA_TARJ_PEND, 0, tot, desc) if tot > 0 else (CTA_TARJ_PEND, -tot, 0, desc))
                    for k, v in (("aranceles", arcf), ("iva", iva), ("percepcion", pe), ("iibb", ib)):
                        liq[k] += v
                if not lineas:
                    continue
                cur.execute("""INSERT INTO asientos (tipo_origen, descripcion, fecha) VALUES ('LIQUIDACION_PAYWAY', %s, %s)
                               RETURNING id""", (f"Deducciones de las liquidaciones del {dia} (resumen Payway)", dia))
                _insertar_lineas(cur, cur.fetchone()["id"], lineas, ids)
                liq["asientos"] += 1
        if aplicar:
            conn.commit()
        else:
            conn.rollback()
        return {"aplicado": aplicar, "asientos_borrados": len(viejos), "turnos_rehechos": turnos_tocados,
                "devengamiento_turnos_quitado": {k: _r(v) for k, v in quitado.items()},
                "devengamiento_payway": {k: (_r(v) if k != "asientos" else v) for k, v in dev.items()},
                "liquidaciones_payway": {k: (_r(v) if k != "asientos" else v) for k, v in liq.items()}}
    finally:
        conn.close()


def _existe_tabla(cur, nombre):
    cur.execute("SELECT to_regclass(%s) AS t", (nombre,))
    return bool(cur.fetchone()["t"])


# ---------------------------------------------------------------- ajuste del saldo de Tarjetas pendientes (18-12-2026)
# Emi (18-12-2026): noviembre 2025 se registró con las acreditaciones por el neto (sin liquidar aranceles,
# IVA, percepción ni retenciones) y los resúmenes de Payway de esos meses ya no se pueden bajar. La
# diferencia entre el saldo del CBC y el que prueba Payway va a resultados, a Aranceles Normales,
# sin dejar cuentas transitorias "para hacer".
@router.post("/tarjetas/ajustar_saldo")
def ajustar_saldo(fecha: str, saldo_correcto: float, aplicar: bool = False, cuenta: str = ""):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(7340025) AS ok")
            if not cur.fetchone()["ok"]:
                raise HTTPException(409, "Ya se está ajustando; esperá a que termine.")
            cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (CTA_TARJ_PEND,))
            tp = cur.fetchone()
            destino = CTA_NORMALES
            if cuenta:      # p. ej. cuenta=ERRORES_COBRO (código interno) para los QR que no entraron al banco
                cur.execute("SELECT nombre FROM plan_de_cuentas WHERE codigo_interno = %s LIMIT 1", (cuenta,))
                f = cur.fetchone()
                if not f:
                    raise HTTPException(400, f"No existe la cuenta con código {cuenta}")
                destino = f["nombre"]
            cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (destino,))
            an = cur.fetchone()
            if not tp or not an:
                raise HTTPException(500, "Faltan las cuentas de tarjetas o de aranceles")
            cur.execute("""SELECT COALESCE(SUM(al.debe - al.haber), 0) AS s FROM asiento_lineas al
                           JOIN asientos a ON a.id = al.id_asiento AND a.anulado = false
                           WHERE al.id_cuenta = %s AND a.fecha <= %s""", (tp["id"], fecha))
            saldo = _r(cur.fetchone()["s"])
            cur.execute("""SELECT id FROM asientos WHERE tipo_origen = 'AJUSTE_SALDO_TARJETAS' AND fecha = %s
                           AND anulado = false AND descripcion LIKE %s""", (fecha, f"%[{destino}]%"))
            ya = cur.fetchone()
            dif = _r(saldo - saldo_correcto)
            if ya:
                return {"aplicado": False, "ya_hecho": ya["id"], "saldo_actual": saldo, "diferencia": dif}
            if abs(dif) < 0.01:
                return {"aplicado": False, "saldo_actual": saldo, "diferencia": 0}
            if aplicar:
                desc = (f"Ajuste del saldo de Tarjetas pendientes al {fecha} [{destino}]: diferencia contra el saldo que prueba "
                        f"Payway y el banco ({saldo_correcto})")
                cur.execute("INSERT INTO asientos (tipo_origen, descripcion, fecha) VALUES ('AJUSTE_SALDO_TARJETAS', %s, %s) RETURNING id",
                            (desc, fecha))
                ida = cur.fetchone()["id"]
                lineas = ([(destino, dif, 0, desc), (CTA_TARJ_PEND, 0, dif, desc)] if dif > 0
                          else [(destino, 0, -dif, desc), (CTA_TARJ_PEND, -dif, 0, desc)])
                _insertar_lineas(cur, ida, lineas)
        if aplicar:
            conn.commit()
        else:
            conn.rollback()
        return {"aplicado": aplicar, "saldo_actual": saldo, "saldo_correcto": saldo_correcto, "diferencia": dif}
    finally:
        conn.close()
