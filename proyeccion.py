# ============================================================
# PROYECCION.PY — Proyección de ventas del mes (un solo cálculo para todo el CBC)
# MANUAL, "Fórmulas del CBC" §3 y §4:
#  - Valor esperado de un día de la semana = lo vendido ese día de la semana en los últimos
#    N meses corridos (N = "ventana_proyeccion_meses" de Configuración de Ventas, hoy 3)
#    ÷ cuántos días de ese tipo tuvo el calendario en esa ventana (los cerrados cuentan cero).
#  - Proyección del mes = acumulado real del mes + Σ, por cada día que falta, el valor
#    esperado de su día de la semana.
# La ventana termina en el último día con datos cargados (no en hoy: un día sin cargar no es
# un día sin ventas). La usan el parte diario y el tablero de ventas.
# ============================================================
import calendar
from datetime import date, timedelta


def _d(s):
    return date.fromisoformat(s)


def _dow(d):  # 0 = domingo, como en JavaScript
    return (d.weekday() + 1) % 7


def menos_meses(d, n):
    m = d.month - n
    y = d.year
    while m < 1:
        m += 12
        y -= 1
    dia = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, dia)


# ---------------------------------------------------------------- parámetros generales (MANUAL, Patrones del sector, 18-12-2026)
# Viven en el sistema, no se configuran. Se ven en la pantalla "Proyección: parámetros y desvíos".
FACTOR_ESTACIONAL = {1: 97, 2: 98, 3: 101, 4: 99, 5: 95, 6: 100, 7: 104, 8: 99, 9: 98, 10: 98, 11: 100, 12: 111}  # por día normal
COEF_FECHA = {  # fecha especial general → coeficiente sobre el valor esperado de su día de la semana
    "padre": 1.15, "madre": 1.40, "amigo": 1.50, "san_valentin": 1.50,
    "31_12": 0.30, "1_1": 0.30, "semana_santa": 1.20, "24_12": 0.40, "25_12": 0.40,
}
_SIN_FERIADO = "sin presentación"  # Nochebuena y Fin de año figuran en la tabla de Payway pero no son feriados


def _pascua(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(y, mes, dia)


def _tercer_domingo(y, m):
    d = date(y, m, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(days=14)


def fecha_especial(d):
    """Devuelve (clave, coef) si d es una fecha especial general, si no None."""
    if (d.month, d.day) == (12, 31): return "31_12", COEF_FECHA["31_12"]
    if (d.month, d.day) == (1, 1): return "1_1", COEF_FECHA["1_1"]
    if (d.month, d.day) == (12, 24): return "24_12", COEF_FECHA["24_12"]
    if (d.month, d.day) == (12, 25): return "25_12", COEF_FECHA["25_12"]
    if (d.month, d.day) == (2, 14): return "san_valentin", COEF_FECHA["san_valentin"]
    if (d.month, d.day) == (7, 20): return "amigo", COEF_FECHA["amigo"]
    if d == _tercer_domingo(d.year, 6): return "padre", COEF_FECHA["padre"]
    if d == _tercer_domingo(d.year, 10): return "madre", COEF_FECHA["madre"]
    p = _pascua(d.year)
    if d in (p - timedelta(days=3), p - timedelta(days=2)): return "semana_santa", COEF_FECHA["semana_santa"]
    return None


_FER_CACHE = {}


def feriados_db():
    """Feriados nacionales de la tabla de Configuración → Tarjetas (sin Nochebuena ni Fin de año)."""
    import time
    if "f" in _FER_CACHE and time.time() - _FER_CACHE["t"] < 3600:
        return _FER_CACHE["f"]
    try:
        import db
        conn = db.conectar(sistema=True)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT fecha, nombre FROM tarjetas_feriados")
                fer = {x["fecha"].isoformat() for x in cur.fetchall() if _SIN_FERIADO not in (x["nombre"] or "").lower()}
        finally:
            conn.close()
    except Exception:
        return set()
    _FER_CACHE["f"], _FER_CACHE["t"] = fer, time.time()
    return fer


def tipo_dia(d, feriados):
    """Cómo se proyecta un día: (día de la semana que usa, coeficiente).
    Fecha especial: su propio día × su coef. (pisa la regla de feriado). Feriado: como un domingo.
    Víspera de feriado: como un sábado. Si no, su día y coef. 1."""
    fe = fecha_especial(d)
    if fe:
        return _dow(d), fe[1]
    if d.isoformat() in feriados:
        return 0, 1.0
    if (d + timedelta(days=1)).isoformat() in feriados and _dow(d) != 6:
        return 6, 1.0
    return _dow(d), 1.0


def valor_esperado(por_dia, hasta, meses, campos, feriados=None):
    """por_dia: {"AAAA-MM-DD": {campo: valor}}. Devuelve esperado[dow][campo] (un día "normal" de la base,
    sin fechas especiales ni estacionalidad), la ventana, el conteo y el factor estacional promedio de la base.
    Cada día de la base cuenta en el día de la semana con que se proyecta (feriado = domingo, víspera = sábado),
    dividido por su coeficiente de fecha especial y por el factor estacional de su mes."""
    feriados = feriados_db() if feriados is None else feriados
    h = _d(hasta)
    desde = menos_meses(h, meses) + timedelta(days=1)
    # Un día sin cargar no es un día sin ventas: si la empresa tiene menos historia, la base
    # arranca en el primer día cargado dentro de la ventana (18-12-2026).
    cargados = [f for f in por_dia if desde.isoformat() <= f <= hasta]
    if cargados:
        desde = max(desde, _d(min(cargados)))
    cal = [0] * 7
    tot = [{c: 0.0 for c in campos} for _ in range(7)]
    con = [0] * 7
    fe_base, n_base = 0.0, 0
    d = desde
    while d <= h:
        w, k = tipo_dia(d, feriados)
        cal[w] += 1
        fe_base += FACTOR_ESTACIONAL[d.month]
        n_base += 1
        v = por_dia.get(d.isoformat())
        if v:
            con[w] += 1
            div = k * FACTOR_ESTACIONAL[d.month] / 100.0
            for c in campos:
                tot[w][c] += float(v.get(c, 0) or 0) / div
        d += timedelta(days=1)
    esperado = [{c: (tot[w][c] / cal[w] if cal[w] else 0.0) for c in campos} for w in range(7)]
    return (esperado, desde.isoformat(), h.isoformat(),
            [{"con_ventas": con[w], "calendario": cal[w]} for w in range(7)], fe_base / n_base if n_base else 100.0)


def proyectar(por_dia, ult, meses, campos, feriados=None):
    """Proyección del mes de 'ult' (último día con datos): acumulado real + Σ por cada día que falta
    valor esperado de su tipo de día × factor estacional del mes × coef. de fecha especial (MANUAL §4)."""
    feriados = feriados_db() if feriados is None else feriados
    u = _d(ult)
    esperado, desde, hasta, conteo, fe_base = valor_esperado(por_dia, ult, meses, campos, feriados)
    acum = {c: 0.0 for c in campos}
    for f, v in por_dia.items():
        if f[:7] == ult[:7] and f <= ult:
            for c in campos:
                acum[c] += float(v.get(c, 0) or 0)
    fin = date(u.year, u.month, calendar.monthrange(u.year, u.month)[1])
    falta = []
    resto = {c: 0.0 for c in campos}
    d = u + timedelta(days=1)
    while d <= fin:
        w, k = tipo_dia(d, feriados)
        m = k * FACTOR_ESTACIONAL[d.month] / 100.0
        e = {c: esperado[w][c] * m for c in campos}
        falta.append({"f": d.isoformat(), "coef": round(m, 4), **e})
        for c in campos:
            resto[c] += e[c]
        d += timedelta(days=1)
    total = {c: acum[c] + resto[c] for c in campos}
    return {"total": total, "acumulado": acum, "resto": resto, "falta": falta,
            "esperado": esperado, "conteo": conteo,
            "ventana": {"desde": desde, "hasta": hasta, "meses": meses, "factor_base": round(fe_base, 2)}}


# ---------------------------------------------------------------- endpoint para el tablero
from fastapi import APIRouter  # noqa: E402

router = APIRouter()


@router.get("/ventas/proyeccion")
def proyeccion_ventas():
    """Operaciones brutas (formal + informal) del mes del último turno cerrado, proyectadas."""
    import db
    conn = db.conectar()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT valor FROM ventas_config WHERE clave = 'ventana_proyeccion_meses'")
            r = cur.fetchone()
            meses = int(float(r["valor"])) if r and r["valor"] else 3
            cur.execute("""SELECT fecha, SUM(COALESCE(fact_b,0)+COALESCE(fact_a,0)+COALESCE(nc,0)+COALESCE(anulaciones,0)) AS f,
                                  SUM(COALESCE(informal,0)) AS i
                           FROM turnos_caja WHERE estado = 'CONTABILIZADO' GROUP BY fecha ORDER BY fecha""")
            filas = cur.fetchall()
    finally:
        conn.close()
    if not filas:
        return {"sin_datos": True}
    por_dia = {x["fecha"].isoformat(): {"formal": float(x["f"]), "informal": float(x["i"]),
                                        "brutas": float(x["f"]) + float(x["i"])} for x in filas}
    ult = filas[-1]["fecha"].isoformat()
    out = proyectar(por_dia, ult, meses, ("formal", "informal", "brutas"))
    out["ult"] = ult
    return out


@router.get("/proyeccion/parametros")
def parametros_proyeccion():
    """Parámetros generales de la proyección (solo lectura): los usa el parte diario de Google."""
    return {"factor_estacional": FACTOR_ESTACIONAL, "coef_fecha": COEF_FECHA, "feriados": sorted(feriados_db())}
