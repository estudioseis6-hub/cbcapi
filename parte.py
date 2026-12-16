# ============================================================
# PARTE.PY — Parte diario para los socios
#
# Es el mismo parte que funcionaba en Google (Apps Script "Parte Diario Socios"
# sobre la planilla BASE): misma página, mismos cálculos. Lo único que cambia
# es de dónde salen los datos: de los turnos de caja cerrados del CBC.
#
# Un parte por empresa (nunca suma dos empresas); quien tiene varias las ve
# todas, cada una en su solapa. GET /parte?sel={"Tavlon":"2026-11"} devuelve
# lo mismo que devolvía getParte() en Google.
# ============================================================
import calendar
import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request

import db

router = APIRouter()
TZ = ZoneInfo("America/Argentina/Buenos_Aires")
DIAS_TXT = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"]
DIAS_PLURAL = ["domingos", "lunes", "martes", "miércoles", "jueves", "viernes", "sábados"]
CAMPOS = ("operF", "operI", "desc", "err", "vn", "pax", "digital", "efectivo", "deudores", "senas", "rendido", "dif")


def _n(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _dow(k):  # 0 = domingo, como en JavaScript
    y, m, d = map(int, k.split("-"))
    return (date(y, m, d).weekday() + 1) % 7


def _fecha_txt(k):
    y, m, d = k.split("-")
    return f"{DIAS_TXT[_dow(k)]} {d}/{m}/{y[2:]}"


def _empresas_de(request: Request):
    """[(id, nombre)] que puede ver quien consulta."""
    import auth
    u = getattr(request.state, "usuario", None)
    conn = db.conectar(sistema=True)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nombre FROM empresas WHERE activa ORDER BY id")
            todas = [(r["id"], r["nombre"]) for r in cur.fetchall()]
    finally:
        conn.close()
    if u and u.get("rol") != "ESTUDIO" and u.get("uid"):
        mias = set(auth.accesos_de(u["uid"]).keys())
        todas = [e for e in todas if e[0] in mias]
    return todas


def _turnos(id_empresa):
    """Un renglón por turno cerrado, con los mismos campos que la hoja Datos de la BASE."""
    marca = db.CONTEXTO.set({"empresa": id_empresa})
    try:
        conn = db.conectar()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT clave, valor FROM ventas_config WHERE clave IN ('ifq', 'maf', 'ventana_proyeccion_meses')")
                cfg = {r["clave"]: _n(r["valor"]) for r in cur.fetchall()}
                cur.execute("SELECT * FROM turnos_caja WHERE estado = 'CONTABILIZADO' ORDER BY fecha, caja")
                turnos = cur.fetchall()
                cur.execute("SELECT * FROM turnos_caja_anexos")
                anexos = {}
                for a in cur.fetchall():
                    anexos.setdefault(a["id_turno"], []).append(a)
        finally:
            conn.close()
    finally:
        db.CONTEXTO.reset(marca)

    filas = []
    for t in turnos:
        ax = anexos.get(t["id"], [])
        invit = 0.0
        for a in ax:
            if a["tipo"] == "INVITACION":
                if a.get("importe_original") is not None and a.get("porcentaje") is not None:
                    invit -= _n(a["importe_original"]) * _n(a["porcentaje"])
                else:
                    invit -= abs(_n(a.get("importe")))
        errores = sum(_n(a.get("importe")) for a in ax if a["tipo"] in ("ERROR", "ERROR_COBRO"))
        operF = _n(t["fact_b"]) + _n(t["fact_a"])
        err = _n(t["nc"]) + _n(t["anulaciones"]) + errores
        operI = _n(t["informal"])
        vn = operF + operI + invit + err
        gastos = sum(_n(a.get("importe")) for a in ax if a["tipo"] in ("GASTO", "PROPINAS_PAGADAS"))  # negativo = salida
        digital = sum(_n(t[k]) for k in ("visa_c", "visa_d", "master", "maestro", "amex", "otras_tarjetas", "qr",
                                          "mp", "rappi", "glovo", "bigbox", "ecom", "transferencias", "cheques", "otros_medios"))
        efectivo = _n(t["efectivo_pesos"]) - gastos + _n(t["usd_cantidad"]) * _n(t["usd_cotizacion"])
        deudores = sum(_n(a.get("importe")) for a in ax if a["tipo"] == "DEUDOR")
        senas = sum(abs(_n(a.get("importe"))) for a in ax if a["tipo"] == "SENA_APLICADA") \
            - sum(abs(_n(a.get("importe"))) for a in ax if a["tipo"] == "SENA_COBRADA")
        rendido = digital + efectivo + deudores + senas
        filas.append({
            "f": t["fecha"].isoformat(), "caja": str(t["caja"]), "turno": t.get("turno") or "",
            "cajera": t.get("adicionista") or "",
            "operF": operF, "operI": operI, "desc": invit, "err": err, "vn": vn, "pax": _n(t.get("pax")),
            "digital": digital, "efectivo": efectivo, "deudores": deudores, "senas": senas,
            "rendido": rendido, "dif": rendido - vn,
        })
    return filas, cfg.get("ifq", 0), cfg.get("maf", 0), int(cfg.get("ventana_proyeccion_meses") or 3)


def _suma(arr):
    s = {k: 0.0 for k in CAMPOS}
    for x in arr:
        for k in s:
            s[k] += x[k]
    return s


def _parte_empresa(nombre, rows, ifi, margen, pedido, meses_proy=3):
    fechas = sorted({x["f"] for x in rows})
    ultimo = fechas[-1]
    ult, modo_mes, pedido_sin_datos = ultimo, False, ""
    if len(pedido) == 10:
        prev = [f for f in fechas if f <= pedido]
        ult = prev[-1] if prev else fechas[0]
        if ult != pedido:
            pedido_sin_datos = pedido
    elif len(pedido) == 7:
        del_mes = [f for f in fechas if f[:7] == pedido]
        if del_mes:
            ult, modo_mes = del_mes[-1], True
    meses = []
    for f in fechas:
        if f[:7] not in meses:
            meses.append(f[:7])
    mes_hoy = datetime.now(TZ).strftime("%Y-%m")
    cerrado = ult[:7] < ultimo[:7] or ult[:7] < mes_hoy
    dia = [x for x in rows if x["f"] == ult]
    mes = [x for x in rows if x["f"][:7] == ult[:7] and x["f"] <= ult]
    dias = {x["f"] for x in mes}
    por_dia = {}
    for x in rows:
        t = por_dia.setdefault(x["f"], {k: 0.0 for k in ("operF", "operI", "desc", "err", "vn", "pax", "dif")})
        for k in t:
            t[k] += x[k]
    dias_venta = [k for k in por_dia if k <= ult and por_dia[k]["vn"] > 0]

    def prom(campo, dow, solo_pos=False):
        a = [por_dia[k][campo] for k in dias_venta if dow is None or _dow(k) == dow]
        a = [v for v in a if not solo_pos or v > 0]
        return sum(a) / len(a) if a else 0

    dow_ult = _dow(ult)
    y, mo, dd = map(int, ult.split("-"))
    fin_mes = calendar.monthrange(y, mo)[1]
    mes_sum = _suma(mes)
    # Proyección: un solo cálculo para todo el CBC (proyeccion.py; MANUAL "Fórmulas del CBC" §4)
    import proyeccion
    pr = proyeccion.proyectar({k: v for k, v in por_dia.items() if k <= ult}, ult, meses_proy,
                              ("operF", "operI", "desc", "err", "vn"))
    proy = pr["total"]
    tur = {}
    for x in mes:
        t = (x["turno"] or "").strip() or "Sin turno"
        t = t[:1].upper() + t[1:].lower()
        tur[t] = tur.get(t, 0) + x["vn"]
    serie = [{"f": k, "vn": por_dia[k]["vn"], "pax": por_dia[k]["pax"], "dif": por_dia[k]["dif"]}
             for k in sorted(por_dia) if k[:7] == ult[:7]]
    return {
        "cliente": nombre, "fecha": ult, "fechaTxt": _fecha_txt(ult), "ifi": ifi, "margen": margen,
        "dia": _suma(dia),
        "cajas": [{"caja": x["caja"], "turno": x["turno"], "cajera": x["cajera"], "vn": x["vn"], "dif": x["dif"]} for x in dia],
        "mes": mes_sum, "diasMes": len(dias), "proy": proy,
        "ratios": {"promVn": prom("vn", dow_ult), "promPax": prom("pax", dow_ult, True), "diaSemana": DIAS_PLURAL[dow_ult]},
        "turnos": tur, "serie": serie, "meses": meses, "fechas": fechas, "ultimo": ultimo,
        "esUltimo": ult == ultimo, "cerrado": cerrado, "modoMes": modo_mes, "pedidoSinDatos": pedido_sin_datos,
        "vtaDia": {k: por_dia[k]["vn"] for k in por_dia},
    }


@router.get("/parte")
def parte(request: Request, sel: str = ""):
    if not getattr(request.state, "usuario", None):
        raise HTTPException(401, "Tenés que ingresar con tu usuario.")
    try:
        pedidos = json.loads(sel) if sel else {}
    except ValueError:
        pedidos = {}
    out = []
    for id_empresa, nombre in _empresas_de(request):
        rows, ifi, margen, meses_proy = _turnos(id_empresa)
        if rows:
            out.append(_parte_empresa(nombre, rows, ifi, margen, str(pedidos.get(nombre, "")), meses_proy))
    if not out:
        return {"error": "Todavía no hay turnos cerrados para mostrar."}
    return {"clientes": out}
