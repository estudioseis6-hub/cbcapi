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


def valor_esperado(por_dia, hasta, meses, campos):
    """por_dia: {"AAAA-MM-DD": {campo: valor}}. Devuelve esperado[dow][campo], la ventana y el conteo
    (días con ventas, días del calendario) de cada día de la semana."""
    h = _d(hasta)
    desde = menos_meses(h, meses) + timedelta(days=1)
    cal = [0] * 7
    d = desde
    while d <= h:
        cal[_dow(d)] += 1
        d += timedelta(days=1)
    tot = [{c: 0.0 for c in campos} for _ in range(7)]
    con = [0] * 7
    for f, v in por_dia.items():
        fd = _d(f)
        if desde <= fd <= h:
            w = _dow(fd)
            con[w] += 1
            for c in campos:
                tot[w][c] += float(v.get(c, 0) or 0)
    esperado = [{c: (tot[w][c] / cal[w] if cal[w] else 0.0) for c in campos} for w in range(7)]
    return esperado, desde.isoformat(), h.isoformat(), [{"con_ventas": con[w], "calendario": cal[w]} for w in range(7)]


def proyectar(por_dia, ult, meses, campos):
    """Proyección del mes de 'ult' (último día con datos). Devuelve totales por campo, el acumulado,
    lo que falta por día y la base usada."""
    u = _d(ult)
    esperado, desde, hasta, conteo = valor_esperado(por_dia, ult, meses, campos)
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
        e = esperado[_dow(d)]
        falta.append({"f": d.isoformat(), **{c: e[c] for c in campos}})
        for c in campos:
            resto[c] += e[c]
        d += timedelta(days=1)
    total = {c: acum[c] + resto[c] for c in campos}
    return {"total": total, "acumulado": acum, "resto": resto, "falta": falta,
            "esperado": esperado, "conteo": conteo, "ventana": {"desde": desde, "hasta": hasta, "meses": meses}}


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
