# ==========================================
# MODULO VENTAS (router en archivo propio)
# Carga de turnos de caja (lo que hoy es una fila de la hoja Caja del subdiario + sus
# anexos) y generacion del asiento de ventas de cada turno.
#
# Self-contained (no depende de main.py) para que las ediciones de main.py no lo pisen.
# Se engancha con:
#     from ventas import router as ventas_router
#     app.include_router(ventas_router)
#
# CRITERIOS CONTABLES (acordados con Emi):
#  - Base del turno (Z) = operaciones brutas + invitaciones/descuentos + errores
#    (lo mismo que la columna TOTAL de la Caja del subdiario).
#  - Propinas (criterio de Emi, 8-12-2026): se cobran por un canal aparte del posnet y NO
#    estan dentro de la venta ni de la rendicion. Las cobradas (linea "propinas" del cierre
#    de lote) van Debe "Propinas a Cobrar" (activo: las debe Payway) / Haber "Propinas del
#    Personal" (pasivo), y lo que se le paga de la caja va a "Pagos de Propinas" (Emi, 15-12-2026).
#    Antes iban a Tarj. Pend. Acreditacion / "Propinas Cobradas Pendientes de
#    Distribucion" (deuda con el personal). Lo que la cajera paga en efectivo (anexo
#    PROPINAS_PAGADAS) va Debe esa cuenta / Haber efectivo y si cuenta en la rendicion.
#    El pago es opcional: lo no pagado queda como deuda hasta que otro pago la cancele.
#  - IVA Debito Fiscal = 21/121 de lo formal (Fact. B + Fact. A + NC + anulaciones).
#  - INA = 21/121 de lo informal (base - formal).
#  - Ventas Turno Dia / Noche = base - IVA DF - INA.
#  - Cobros: efectivo (fondo efectivo), USD (fondo USD), tarjetas (Tarj. Pend. Acreditacion),
#    MP (fondo MP), transferencias (fondo banco), cheques (fondo valores), apps y otros
#    medios (Otros Creditos Corrientes), deudores (Deudores por Ventas).
#  - Señas: cobrada = Haber Señas Cobradas por Adelantado; aplicada = Debe.
#  - Lo que no cierra es la DIFERENCIA DE ADICION, responsabilidad del adicionista del turno
#    (cuenta propia, distinta de Diferencias de Arqueo, que es de tesoreria).
#  - Gastos pagados con la caja del turno: Debe cuenta elegida / Haber fondo efectivo.
# ==========================================
import os
import calendar
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import date
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter()


def _conn():
    import db
    return db.conectar()


def _r(x):
    return round(float(x or 0), 2)


# ---------------------------------------------------------------- esquema
# Cuentas que usa el modulo: codigo_interno -> (nombre actual a buscar, cuenta modelo para
# copiar los niveles si hay que crearla). Si la cuenta no existe con ese codigo_interno, se
# busca por nombre; si tampoco existe, se crea copiando los niveles de la cuenta modelo.
_CUENTAS = {
    "VENTAS_DIA": ("Ventas Turno Dia", None),
    "VENTAS_NOCHE": ("Ventas Turno Noche", None),
    "IVA_DEBITO_FISCAL": ("Iva Debito Fiscal", None),
    "INA": ("Ina", None),
    "TARJETAS_PEND_ACREDITACION": ("Tarj. Credit. Pend. Acreditacion", None),
    "PROPINAS_PEND": ("Propinas del Personal", None),
    "OTROS_CREDITOS": ("Otros Creditos Corrientes", None),
    "CUENTA_SIN_DEFINIR": ("Cuenta sin Definir", None),
    "DEUDORES_VENTAS": ("Deudores por Ventas", "Otros Creditos Corrientes"),
    "SENAS_ADELANTO": ("Señas Cobradas por Adelantado", None),
    "DIF_ADICION": ("Diferencias de Adición", "Comisiones Tarjetas de Crédito"),
    "ERRORES_COBRO": ("Errores de Cobro", "Diferencias de Adición"),
}

_CONFIG_DEFAULT = {
    # Lo que en el subdiario estaba en la hoja Inicio. Las listas van como JSON.
    "cajas": '[{"caja": 1, "turno": "Dia"}, {"caja": 2, "turno": "Noche"}]',
    "terminales": '["Posnet"]',   # una columna del cierre por empresa de posnet
    "adicionistas": "[]",          # cajeros habilitados
    "autorizados_cc": "[]",        # autorizados a consumir en cuenta corriente (deudores)
    "ifq": "0.7",                  # IFQ (Inicio J17)
    "tasa_iibb": "0.03",           # tasa de Ingresos Brutos (Inicio J31)
    "margen_rendicion": "100",   # $ de diferencia de adicion aceptada (Inicio J21 del subdiario)
    "maf": "0.05",               # margen a facturar sobre medios electronicos (Inicio J13)
    "margen_fiscal": "0.05",     # exceso de facturacion aceptado (Inicio J15)
    "ventana_proyeccion_meses": "3",  # meses corridos para el valor esperado por día de la semana (proyección)
    "fondo_efectivo": None,   # cada empresa elige sus fondos (Configuración de Ventas)
    "fondo_usd": None,   # cada empresa elige sus fondos (Configuración de Ventas)
    "fondo_mp": None,   # cada empresa elige sus fondos (Configuración de Ventas)
    "fondo_banco": None,   # cada empresa elige sus fondos (Configuración de Ventas)
    "fondo_valores": None,   # cada empresa elige sus fondos (Configuración de Ventas)
}


def asegurar_esquema():
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS turnos_caja (
                    id serial PRIMARY KEY,
                    fecha date NOT NULL,
                    caja int NOT NULL,
                    turno text,
                    adicionista text,
                    fact_b numeric DEFAULT 0, fact_a numeric DEFAULT 0,
                    nc numeric DEFAULT 0, anulaciones numeric DEFAULT 0,
                    informal numeric DEFAULT 0,
                    propinas_tarjeta numeric DEFAULT 0,
                    visa_c numeric DEFAULT 0, visa_d numeric DEFAULT 0, master numeric DEFAULT 0,
                    maestro numeric DEFAULT 0, amex numeric DEFAULT 0, otras_tarjetas numeric DEFAULT 0,
                    mp numeric DEFAULT 0, rappi numeric DEFAULT 0, glovo numeric DEFAULT 0,
                    bigbox numeric DEFAULT 0, ecom numeric DEFAULT 0, transferencias numeric DEFAULT 0,
                    cheques numeric DEFAULT 0, otros_medios numeric DEFAULT 0,
                    efectivo_pesos numeric DEFAULT 0,
                    usd_cantidad numeric DEFAULT 0, usd_cotizacion numeric DEFAULT 0,
                    pax int,
                    observaciones text,
                    estado text DEFAULT 'BORRADOR',
                    id_asiento int,
                    origen text DEFAULT 'PANTALLA',
                    creado timestamp DEFAULT now(),
                    actualizado timestamp DEFAULT now(),
                    UNIQUE (fecha, caja)
                );
                CREATE TABLE IF NOT EXISTS turnos_caja_anexos (
                    id serial PRIMARY KEY,
                    id_turno int REFERENCES turnos_caja(id) ON DELETE CASCADE,
                    tipo text NOT NULL,          -- GASTO | PROPINAS_PAGADAS | DEUDOR | INVITACION | ERROR (en una mesa) | ERROR_COBRO | SENA_COBRADA | SENA_APLICADA
                    concepto text,
                    id_cuenta int,               -- GASTO: cuenta del plan
                    id_titular text,             -- DEUDOR (opcional)
                    nombre text,                 -- DEUDOR / INVITACION / SENA
                    importe numeric DEFAULT 0,   -- GASTO negativo = salida de caja; ERROR con su signo
                    importe_original numeric,    -- INVITACION
                    porcentaje numeric,          -- INVITACION (1 = 100%)
                    fecha_evento date,           -- SENA
                    id_cashflow_existente int    -- GASTO ya registrado en tesoreria (no se vuelve a asentar)
                );
                CREATE INDEX IF NOT EXISTS turnos_caja_anexos_turno ON turnos_caja_anexos(id_turno);
                ALTER TABLE turnos_caja_anexos ADD COLUMN IF NOT EXISTS id_cashflow_existente int;
                ALTER TABLE turnos_caja ADD COLUMN IF NOT EXISTS arqueo jsonb;
                ALTER TABLE turnos_caja ADD COLUMN IF NOT EXISTS terminales jsonb;
                ALTER TABLE turnos_caja ADD COLUMN IF NOT EXISTS qr numeric DEFAULT 0;
                CREATE TABLE IF NOT EXISTS ventas_config (clave text PRIMARY KEY, valor text);
                CREATE TABLE IF NOT EXISTS turnos_caja_anulados (
                    id serial PRIMARY KEY, fecha date, caja int, motivo text,
                    datos jsonb, anulado timestamp DEFAULT now()
                );
                ALTER TABLE plan_de_cuentas ADD COLUMN IF NOT EXISTS codigo_interno text;
            """)
            cur.execute("""UPDATE ventas_config SET valor = %s WHERE clave = 'terminales' AND valor = %s""",
                        (_CONFIG_DEFAULT["terminales"], '["Terminal 1", "Terminal 2"]'))
            for k, v in _CONFIG_DEFAULT.items():
                if v is None:
                    continue
                cur.execute("INSERT INTO ventas_config (empresa_id, clave, valor) SELECT id, %s, %s FROM empresas ON CONFLICT DO NOTHING", (k, str(v)))
            for codigo, (nombre, modelo) in _CUENTAS.items():
                cur.execute("SELECT id FROM plan_de_cuentas WHERE codigo_interno = %s", (codigo,))
                if cur.fetchone():
                    continue
                cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s AND codigo_interno IS NULL ORDER BY id LIMIT 1", (nombre,))
                fila = cur.fetchone()
                if fila:
                    cur.execute("UPDATE plan_de_cuentas SET codigo_interno = %s WHERE id = %s", (codigo, fila["id"]))
                    continue
                if not modelo:
                    continue
                cur.execute("SELECT * FROM plan_de_cuentas WHERE nombre = %s ORDER BY id LIMIT 1", (modelo,))
                m = cur.fetchone()
                if not m:
                    continue
                cur.execute("""SELECT COALESCE(MAX(niv6), 0) + 1 AS n FROM plan_de_cuentas
                               WHERE niv1=%s AND niv2=%s AND niv3=%s AND niv4=%s AND niv5=%s""",
                            (m["niv1"], m["niv2"], m["niv3"], m["niv4"], m["niv5"]))
                niv6 = cur.fetchone()["n"]
                id_codigo = f'{m["niv1"]}.{m["niv2"]}.{m["niv3"]}.{m["niv4"]}.{m["niv5"]}.{niv6}.'
                cur.execute("""
                    INSERT INTO plan_de_cuentas (niv1, niv1_desc, niv2, niv2_desc, niv3, niv3_desc, niv4, niv4_desc,
                        niv5, niv5_desc, niv6, niv6_desc, nombre, id_codigo, activo, codigo_interno)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s)
                """, (m["niv1"], m["niv1_desc"], m["niv2"], m["niv2_desc"], m["niv3"], m["niv3_desc"],
                      m["niv4"], m["niv4_desc"], m["niv5"], m["niv5_desc"], niv6, nombre, nombre, id_codigo, codigo))
            _cuentas_propinas(cur)
        conn.commit()
    finally:
        conn.close()


def _cuentas_propinas(cur):
    """Propinas con tarjeta en el Balance (Emi, 15-12-2026): en el activo "Propinas a Cobrar" (lo que
    debe Payway) y en el pasivo el bloque "Propinas a Pagar" = Propinas del Personal - Pagos de
    Propinas. Corre una sola vez: reubica y renombra la cuenta que ya existía y crea las otras dos."""
    cur.execute("SELECT 1 FROM plan_de_cuentas WHERE codigo_interno = 'PROPINAS_COBRAR'")
    if cur.fetchone():
        return
    cur.execute("""SELECT * FROM plan_de_cuentas WHERE codigo_interno = 'PROPINAS_PEND'
                   OR nombre = 'Propinas Cobradas Pendientes de Distribución' ORDER BY id LIMIT 1""")
    p = cur.fetchone()
    cur.execute("SELECT * FROM plan_de_cuentas WHERE codigo_interno = 'TARJETAS_PEND_ACREDITACION'")
    tp = cur.fetchone()
    if not p or not tp:
        return

    def crear(m, n5, d5, n6, nombre, codigo):
        cur.execute("""INSERT INTO plan_de_cuentas (niv1, niv1_desc, niv2, niv2_desc, niv3, niv3_desc, niv4, niv4_desc,
                           niv5, niv5_desc, niv6, niv6_desc, nombre, id_codigo, activo, moneda, codigo_interno)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,'ARS',%s)""",
                    (m["niv1"], m["niv1_desc"], m["niv2"], m["niv2_desc"], m["niv3"], m["niv3_desc"], m["niv4"], m["niv4_desc"],
                     n5, d5, n6, nombre, nombre, f'{m["niv1"]}.{m["niv2"]}.{m["niv3"]}.{m["niv4"]}.{n5}.{n6}.', codigo))

    # Pasivo: bloque propio dentro de Otros Pasivos Corrientes
    cur.execute("SELECT MAX(niv5) + 1 AS n FROM plan_de_cuentas WHERE niv1=%s AND niv2=%s AND niv3=%s AND niv4=%s",
                (p["niv1"], p["niv2"], p["niv3"], p["niv4"]))
    n5 = cur.fetchone()["n"]
    nuevo = "Propinas del Personal"
    cur.execute("""UPDATE plan_de_cuentas SET niv5=%s, niv5_desc='Propinas a Pagar', niv6=1, niv6_desc=%s, nombre=%s,
                       id_codigo=%s, codigo_interno='PROPINAS_PEND' WHERE id=%s""",
                (n5, nuevo, nuevo, f'{p["niv1"]}.{p["niv2"]}.{p["niv3"]}.{p["niv4"]}.{n5}.1.', p["id"]))
    cur.execute("UPDATE asiento_lineas SET cuenta_patrimonial = %s WHERE id_cuenta = %s", (nuevo, p["id"]))
    cur.execute("UPDATE cashflow SET cod_cuenta = %s WHERE cod_cuenta = %s", (nuevo, p["nombre"]))
    crear(p, n5, "Propinas a Pagar", 2, "Pagos de Propinas", "PROPINAS_PAGOS")

    # Activo: debajo de Tarjetas pendientes y su regularizadora (las que siguen corren un lugar)
    cur.execute("""SELECT id, niv6, codigo_interno FROM plan_de_cuentas
                   WHERE niv1=%s AND niv2=%s AND niv3=%s AND niv4=%s AND niv5=%s ORDER BY niv6 DESC""",
                (tp["niv1"], tp["niv2"], tp["niv3"], tp["niv4"], tp["niv5"]))
    hermanas = cur.fetchall()
    lugar = max([tp["niv6"]] + [h["niv6"] for h in hermanas if h["codigo_interno"] == "ARANCELES_A_DESCONTAR"]) + 1
    base = f'{tp["niv1"]}.{tp["niv2"]}.{tp["niv3"]}.{tp["niv4"]}.{tp["niv5"]}.'
    for h in hermanas:
        if h["niv6"] >= lugar:
            cur.execute("UPDATE plan_de_cuentas SET niv6=%s, id_codigo=%s WHERE id=%s", (h["niv6"] + 1, f'{base}{h["niv6"] + 1}.', h["id"]))
    crear(tp, tp["niv5"], tp["niv5_desc"], lugar, "Propinas a Cobrar", "PROPINAS_COBRAR")


# ---------------------------------------------------------------- helpers
def _cuenta(cur, codigo):
    cur.execute("SELECT id, nombre FROM plan_de_cuentas WHERE codigo_interno = %s", (codigo,))
    f = cur.fetchone()
    if not f:
        raise HTTPException(500, f"Falta configurar la cuenta {codigo} en el Plan de Cuentas")
    return f


def _config(cur):
    cur.execute("SELECT clave, valor FROM ventas_config")
    c = {k: int(v) if str(v).lstrip('-').isdigit() else v for k, v in ((f["clave"], f["valor"]) for f in cur.fetchall())}
    for k, v in _CONFIG_DEFAULT.items():
        c.setdefault(k, v)
    return c


def _cuenta_fondo(cur, id_fondo):
    if not id_fondo:
        raise HTTPException(400, "Falta elegir los fondos de Ventas (efectivo, dólares, MP, banco, cheques) en Configuración.")
    cur.execute("SELECT nombre, cuenta_patrimonial FROM fondos WHERE id = %s", (id_fondo,))
    f = cur.fetchone()
    if not f:
        raise HTTPException(500, f"No existe el fondo {id_fondo} (configuracion de ventas)")
    return f["cuenta_patrimonial"] or f["nombre"]


def _titular_ingresos(cur):
    cur.execute("SELECT id FROM titulares WHERE nombre = 'Ingresos Generales' LIMIT 1")
    f = cur.fetchone()
    return f["id"] if f else None


def calcular_turno(cur, t, anexos):
    """Devuelve el asiento del turno (lineas y movimientos de fondos) sin grabar nada.
    t: dict con los campos de turnos_caja. anexos: lista de dicts de turnos_caja_anexos."""
    cfg = _config(cur)
    nombre = lambda codigo: _cuenta(cur, codigo)["nombre"]

    formal = _r(t.get("fact_b")) + _r(t.get("fact_a")) + _r(t.get("nc")) + _r(t.get("anulaciones"))
    brutas = formal + _r(t.get("informal"))
    invit = 0.0
    for a in anexos:
        if a["tipo"] == "INVITACION":
            if a.get("importe_original") is not None and a.get("porcentaje") is not None:
                invit -= _r(a["importe_original"]) * float(a["porcentaje"])
            else:
                invit -= abs(_r(a.get("importe")))
    # Errores (criterio de Emi, 8-12-2026): si lo que estuvo mal fue una MESA del sistema (ERROR)
    # cambia la operacion real y va con IVA/INA; si la mesa estaba bien y lo que fallo fue el
    # COBRO (ERROR_COBRO: posnet, anulaciones, cobro de mas) no es venta: va a "Errores de Cobro".
    errores = sum(_r(a.get("importe")) for a in anexos if a["tipo"] == "ERROR")
    errores_cobro = _r(sum(_r(a.get("importe")) for a in anexos if a["tipo"] == "ERROR_COBRO"))
    z = _r(brutas + invit + errores)
    propinas = _r(t.get("propinas_tarjeta"))   # canal aparte: no se toca la venta
    base = z
    iva_df = _r(formal * 21 / 121)
    ina = _r((base - formal) * 21 / 121)
    ventas = _r(base - iva_df - ina)

    turno_txt = (t.get("turno") or "").strip().lower()
    cta_ventas = nombre("VENTAS_NOCHE") if turno_txt.startswith("n") else nombre("VENTAS_DIA")
    etiqueta = f"Turno {t.get('fecha')} caja {t.get('caja')} ({t.get('turno') or ''})"

    lineas = []        # (cuenta, debe, haber, descripcion)
    fondos = []        # (id_fondo, importe, cod_cuenta, detalle, cantidad_moneda)

    # Las propinas pagadas en efectivo al personal son una salida de caja más, con cuenta fija
    gastos_todos = [a for a in anexos if a["tipo"] in ("GASTO", "PROPINAS_PAGADAS")]
    # Los gastos que tesoreria ya registro (migracion del CBC viejo) cuentan para la rendicion
    # del turno, pero no se vuelven a asentar: el movimiento existente ya saca la plata del fondo.
    gastos = [a for a in gastos_todos if not a.get("id_cashflow_existente")]
    total_gastos = _r(sum(_r(a.get("importe")) for a in gastos_todos))   # negativo = salida
    efectivo_ventas = _r(_r(t.get("efectivo_pesos")) - total_gastos)
    usd_pesos = _r(_r(t.get("usd_cantidad")) * _r(t.get("usd_cotizacion")))
    tarjetas = _r(sum(_r(t.get(k)) for k in ("visa_c", "visa_d", "master", "maestro", "amex", "otras_tarjetas", "qr")))
    otros_cred = _r(sum(_r(t.get(k)) for k in ("rappi", "glovo", "bigbox", "ecom", "otros_medios")))
    deudores = [a for a in anexos if a["tipo"] == "DEUDOR"]

    def debe(cuenta, imp, desc, fondo=None, cantidad=None):
        imp = _r(imp)
        if abs(imp) < 0.005:
            return
        if imp > 0:
            lineas.append((cuenta, imp, 0, desc))
        else:
            lineas.append((cuenta, 0, -imp, desc))
        if fondo:
            fondos.append((fondo, imp, cta_ventas, desc, cantidad, None))

    debe(_cuenta_fondo(cur, cfg["fondo_efectivo"]), efectivo_ventas, f"{etiqueta} - efectivo", cfg["fondo_efectivo"])
    if usd_pesos:
        debe(_cuenta_fondo(cur, cfg["fondo_usd"]), usd_pesos, f"{etiqueta} - USD {t.get('usd_cantidad')} x {t.get('usd_cotizacion')}",
             cfg["fondo_usd"], _r(t.get("usd_cantidad")))
    debe(nombre("TARJETAS_PEND_ACREDITACION"), tarjetas, f"{etiqueta} - tarjetas")
    debe(_cuenta_fondo(cur, cfg["fondo_mp"]), t.get("mp"), f"{etiqueta} - Mercado Pago", cfg["fondo_mp"])
    debe(_cuenta_fondo(cur, cfg["fondo_banco"]), t.get("transferencias"), f"{etiqueta} - transferencias", cfg["fondo_banco"])
    debe(_cuenta_fondo(cur, cfg["fondo_valores"]), t.get("cheques"), f"{etiqueta} - cheques", cfg["fondo_valores"])
    debe(nombre("OTROS_CREDITOS"), otros_cred, f"{etiqueta} - apps / otros medios")
    for a in deudores:
        debe(nombre("DEUDORES_VENTAS"), a.get("importe"), f"{etiqueta} - deudor {a.get('nombre') or ''}".strip())
    for a in anexos:
        if a["tipo"] == "SENA_APLICADA":
            debe(nombre("SENAS_ADELANTO"), abs(_r(a.get("importe"))), f"{etiqueta} - seña aplicada {a.get('nombre') or ''}".strip())
        elif a["tipo"] == "SENA_COBRADA":
            debe(nombre("SENAS_ADELANTO"), -abs(_r(a.get("importe"))), f"{etiqueta} - seña cobrada {a.get('nombre') or ''}".strip())

    # Haber: ventas, impuestos y propinas
    lineas.append((cta_ventas, 0, ventas, etiqueta))
    if iva_df:
        lineas.append((nombre("IVA_DEBITO_FISCAL"), 0, iva_df, etiqueta)) if iva_df > 0 else lineas.append((nombre("IVA_DEBITO_FISCAL"), -iva_df, 0, etiqueta))
    if ina:
        lineas.append((nombre("INA"), 0, ina, etiqueta)) if ina > 0 else lineas.append((nombre("INA"), -ina, 0, etiqueta))
    if propinas:
        lineas.append((nombre("PROPINAS_COBRAR"), propinas, 0, f"{etiqueta} - propinas cobradas con tarjeta"))
        lineas.append((nombre("PROPINAS_PEND"), 0, propinas, f"{etiqueta} - propinas cobradas con tarjeta"))

    # Gastos pagados con la caja del turno
    sin_definir = nombre("CUENTA_SIN_DEFINIR")
    for a in gastos:
        imp = _r(a.get("importe"))
        if not imp:
            continue
        cuenta = sin_definir
        if a["tipo"] == "PROPINAS_PAGADAS":
            cuenta = nombre("PROPINAS_PAGOS")
        elif a.get("id_cuenta"):
            cur.execute("SELECT nombre FROM plan_de_cuentas WHERE id = %s", (a["id_cuenta"],))
            f = cur.fetchone()
            cuenta = f["nombre"] if f else sin_definir
            if cuenta == nombre("PROPINAS_PEND"):   # turnos migrados: la propina pagada vino como gasto
                cuenta = nombre("PROPINAS_PAGOS")
        quien = (a.get("nombre") or "").strip()
        desc = f"{etiqueta} - {quien + ' - ' if quien else ''}{a.get('concepto') or ('propinas pagadas al personal' if a['tipo'] == 'PROPINAS_PAGADAS' else 'gasto de caja')}"
        cta_ef = _cuenta_fondo(cur, cfg["fondo_efectivo"])
        if imp < 0:
            lineas += [(cuenta, -imp, 0, desc), (cta_ef, 0, -imp, desc)]
        else:
            lineas += [(cta_ef, imp, 0, desc), (cuenta, 0, imp, desc)]
        fondos.append((cfg["fondo_efectivo"], imp, cuenta, desc, None, a.get("id_titular")))

    # Errores de cobro: fuera de la venta, con su signo (+ = se cobro mas que la operacion)
    if abs(errores_cobro) >= 0.01:
        desc = f"{etiqueta} - errores de cobro"
        if errores_cobro > 0:
            lineas.append((nombre("ERRORES_COBRO"), 0, errores_cobro, desc))
        else:
            lineas.append((nombre("ERRORES_COBRO"), -errores_cobro, 0, desc))

    # Ingresos Brutos devengados con la venta (Emi, 17-12-2026): tasa de Configuración sobre lo facturado
    # neto de IVA. Es un par balanceado (Debe impuesto / Haber Ingresos Brutos Devengados): no mueve la
    # diferencia de adición. El ajuste mensual con ARCA solo registra lo que falte o sobre.
    tasa_iibb = float(cfg.get("tasa_iibb") or 0)
    iibb = _r(formal * 100 / 121 * tasa_iibb)
    if abs(iibb) >= 0.01:
        c_res, c_dev = _cuentas_iibb(cur)
        if c_res and c_dev:
            desc = f"{etiqueta} - Ingresos Brutos {tasa_iibb * 100:g}% sobre lo facturado neto de IVA"
            if iibb > 0:
                lineas += [(c_res["nombre"], iibb, 0, desc), (c_dev["nombre"], 0, iibb, desc)]
            else:
                lineas += [(c_res["nombre"], 0, -iibb, desc), (c_dev["nombre"], -iibb, 0, desc)]

    # Diferencia de adicion: lo que no cierra, a cargo del adicionista
    td = _r(sum(l[1] for l in lineas))
    th = _r(sum(l[2] for l in lineas))
    dif = _r(td - th)     # > 0: sobra plata ; < 0: falta
    if abs(dif) >= 0.01:
        desc = f"{etiqueta} - diferencia de adición ({'sobrante' if dif > 0 else 'faltante'}) adicionista: {t.get('adicionista') or 's/d'}"
        if dif > 0:
            lineas.append((nombre("DIF_ADICION"), 0, dif, desc))
        else:
            lineas.append((nombre("DIF_ADICION"), -dif, 0, desc))

    return {
        "resumen": {"formal": _r(formal), "informal": _r(t.get("informal")), "brutas": _r(brutas),
                    "invitaciones": _r(invit), "errores": _r(errores), "errores_cobro": errores_cobro, "total_turno": z,
                    "propinas_tarjeta": propinas, "ventas_netas": ventas, "iva_debito": iva_df, "ina": ina, "iibb": iibb,
                    "efectivo_ventas": efectivo_ventas, "gastos_caja": total_gastos, "tarjetas": tarjetas,
                    "diferencia_adicion": dif},
        "lineas": [{"cuenta": l[0], "debe": l[1], "haber": l[2], "descripcion": l[3]} for l in lineas],
        "fondos": [{"id_fondo": f[0], "importe": f[1], "cod_cuenta": f[2], "detalle": f[3], "cantidad_moneda": f[4],
                    "id_titular": f[5]} for f in fondos],
        "etiqueta": etiqueta,
    }


def _contabilizar(cur, id_turno):
    cur.execute("SELECT * FROM turnos_caja WHERE id = %s FOR UPDATE", (id_turno,))
    t = cur.fetchone()
    if not t:
        raise HTTPException(404, "Turno inexistente")
    if t["estado"] == "CONTABILIZADO":
        raise HTTPException(400, "El turno ya está contabilizado (reabrilo para modificarlo)")
    cur.execute("SELECT * FROM turnos_caja_anexos WHERE id_turno = %s ORDER BY id", (id_turno,))
    anexos = cur.fetchall()
    calc = calcular_turno(cur, t, anexos)
    # Devengamiento de aranceles de tarjetas en el mes de la venta (MANUAL, Fórmulas 1)
    import tarjetas
    for c, d, h, desc in tarjetas.lineas_devengamiento(cur, t, calc["etiqueta"]):
        calc["lineas"].append({"cuenta": c, "debe": d, "haber": h, "descripcion": desc})
    fecha = t["fecha"]
    cur.execute("INSERT INTO asientos (tipo_origen, descripcion, fecha) VALUES (%s, %s, %s) RETURNING id",
                ("VENTAS_TURNO", calc["etiqueta"], fecha))
    id_asiento = cur.fetchone()["id"]
    for l in calc["lineas"]:
        cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (l["cuenta"],))
        f = cur.fetchone()
        cur.execute("""INSERT INTO asiento_lineas (id_asiento, cuenta_patrimonial, id_cuenta, debe, haber, descripcion)
                       VALUES (%s,%s,%s,%s,%s,%s)""",
                    (id_asiento, l["cuenta"], f["id"] if f else None, l["debe"], l["haber"], l["descripcion"]))
    id_tit = _titular_ingresos(cur)
    confirmado = fecha <= date.today()
    for m in calc["fondos"]:
        cur.execute("""INSERT INTO cashflow (mes, fecha, id_titular, cod_cuenta, detalle, importe, id_fondo, confirmado, id_asiento, cantidad_moneda)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (fecha.month, fecha, m.get("id_titular") or id_tit, m["cod_cuenta"], m["detalle"], m["importe"], m["id_fondo"],
                     confirmado, id_asiento, m["cantidad_moneda"]))
    acciones = [
        {"tabla": "cashflow", "where_columna": "id_asiento", "where_valor": id_asiento, "tipo": "DELETE"},
        {"tabla": "turnos_caja", "where_columna": "id", "where_valor": id_turno, "tipo": "UPDATE",
         "campos": {"estado": "BORRADOR", "id_asiento": None}},
    ]
    cur.execute("UPDATE asientos SET reversion_acciones = %s WHERE id = %s", (json.dumps(acciones), id_asiento))
    cur.execute("UPDATE turnos_caja SET estado = 'CONTABILIZADO', id_asiento = %s, actualizado = now() WHERE id = %s",
                (id_asiento, id_turno))
    return id_asiento, calc


def _reabrir(cur, id_turno, motivo):
    cur.execute("SELECT * FROM turnos_caja WHERE id = %s FOR UPDATE", (id_turno,))
    t = cur.fetchone()
    if not t:
        raise HTTPException(404, "Turno inexistente")
    if t["estado"] != "CONTABILIZADO" or not t["id_asiento"]:
        return
    cur.execute("DELETE FROM cashflow WHERE id_asiento = %s", (t["id_asiento"],))
    cur.execute("""UPDATE asientos SET anulado = true, fecha_anulacion = now(), motivo_anulacion = %s WHERE id = %s""",
                (motivo or "Turno reabierto", t["id_asiento"]))
    cur.execute("UPDATE turnos_caja SET estado = 'BORRADOR', id_asiento = NULL, actualizado = now() WHERE id = %s", (id_turno,))


# ---------------------------------------------------------------- modelos
class AnexoIn(BaseModel):
    tipo: str
    concepto: Optional[str] = None
    id_cuenta: Optional[int] = None
    id_titular: Optional[str] = None
    nombre: Optional[str] = None
    importe: Optional[float] = 0
    importe_original: Optional[float] = None
    porcentaje: Optional[float] = None
    fecha_evento: Optional[str] = None
    id_cashflow_existente: Optional[int] = None


class TurnoIn(BaseModel):
    fecha: str
    caja: int
    turno: Optional[str] = None
    adicionista: Optional[str] = None
    fact_b: float = 0
    fact_a: float = 0
    nc: float = 0
    anulaciones: float = 0
    informal: float = 0
    propinas_tarjeta: float = 0
    visa_c: float = 0
    visa_d: float = 0
    master: float = 0
    maestro: float = 0
    amex: float = 0
    otras_tarjetas: float = 0
    qr: float = 0
    mp: float = 0
    rappi: float = 0
    glovo: float = 0
    bigbox: float = 0
    ecom: float = 0
    transferencias: float = 0
    cheques: float = 0
    otros_medios: float = 0
    efectivo_pesos: float = 0
    usd_cantidad: float = 0
    usd_cotizacion: float = 0
    pax: Optional[int] = None
    observaciones: Optional[str] = None
    terminales: Optional[dict] = None   # {"1|visa_c": "120.000+80.000"}: lo que suma cada medio, por terminal
    arqueo: Optional[dict] = None       # {"20000": 3, "10000": 5, ...} cantidad de billetes
    origen: Optional[str] = "PANTALLA"
    anexos: List[AnexoIn] = []
    contabilizar: bool = False


_CAMPOS = ["turno", "adicionista", "fact_b", "fact_a", "nc", "anulaciones", "informal", "propinas_tarjeta",
           "visa_c", "visa_d", "master", "maestro", "amex", "otras_tarjetas", "qr", "mp", "rappi", "glovo", "bigbox",
           "ecom", "transferencias", "cheques", "otros_medios", "efectivo_pesos", "usd_cantidad", "usd_cotizacion",
           "pax", "observaciones", "origen"]
_TIPOS = {"GASTO", "PROPINAS_PAGADAS", "DEUDOR", "INVITACION", "ERROR", "ERROR_COBRO", "SENA_COBRADA", "SENA_APLICADA"}


def _guardar(cur, t: TurnoIn):
    for a in t.anexos:
        if a.tipo not in _TIPOS:
            raise HTTPException(400, f"Tipo de anexo inválido: {a.tipo}")
    fecha = date.fromisoformat(t.fecha)
    cur.execute("SELECT id, estado FROM turnos_caja WHERE fecha = %s AND caja = %s FOR UPDATE", (fecha, t.caja))
    ex = cur.fetchone()
    if ex and ex["estado"] == "CONTABILIZADO":
        raise HTTPException(400, f"El turno {t.fecha} caja {t.caja} ya está contabilizado (reabrilo para modificarlo)")
    vals = [getattr(t, c) for c in _CAMPOS]
    if ex:
        cur.execute(f"UPDATE turnos_caja SET {', '.join(c + ' = %s' for c in _CAMPOS)}, actualizado = now() WHERE id = %s",
                    vals + [ex["id"]])
        id_turno = ex["id"]
        cur.execute("DELETE FROM turnos_caja_anexos WHERE id_turno = %s", (id_turno,))
    else:
        cur.execute(f"INSERT INTO turnos_caja (fecha, caja, {', '.join(_CAMPOS)}) VALUES (%s, %s, {', '.join(['%s'] * len(_CAMPOS))}) RETURNING id",
                    [fecha, t.caja] + vals)
        id_turno = cur.fetchone()["id"]
    cur.execute("UPDATE turnos_caja SET arqueo = %s, terminales = %s WHERE id = %s",
                (json.dumps(t.arqueo) if t.arqueo else None, json.dumps(t.terminales) if t.terminales else None, id_turno))
    for a in t.anexos:
        cur.execute("""INSERT INTO turnos_caja_anexos (id_turno, tipo, concepto, id_cuenta, id_titular, nombre, importe,
                       importe_original, porcentaje, fecha_evento, id_cashflow_existente) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (id_turno, a.tipo, a.concepto, a.id_cuenta, a.id_titular, a.nombre, a.importe or 0,
                     a.importe_original, a.porcentaje, a.fecha_evento, a.id_cashflow_existente))
    return id_turno


# ---------------------------------------------------------------- endpoints
@router.get("/ventas/turnos")
def listar_turnos(desde: Optional[str] = None, hasta: Optional[str] = None):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            where, p = [], []
            if desde:
                where.append("fecha >= %s"); p.append(desde)
            if hasta:
                where.append("fecha <= %s"); p.append(hasta)
            cur.execute(f"SELECT * FROM turnos_caja {'WHERE ' + ' AND '.join(where) if where else ''} ORDER BY fecha, caja", p)
            return cur.fetchall()
    finally:
        conn.close()


@router.get("/ventas/turnos/{id_turno}")
def ver_turno(id_turno: int):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM turnos_caja WHERE id = %s", (id_turno,))
            t = cur.fetchone()
            if not t:
                raise HTTPException(404, "Turno inexistente")
            cur.execute("SELECT * FROM turnos_caja_anexos WHERE id_turno = %s ORDER BY id", (id_turno,))
            anexos = cur.fetchall()
            t["anexos"] = anexos
            t["calculo"] = calcular_turno(cur, t, anexos)
            return t
    finally:
        conn.close()


@router.post("/ventas/turnos/previsualizar")
def previsualizar(t: TurnoIn, request: Request):
    """Calcula el asiento de un turno sin grabar nada (para la pantalla de la cajera)."""
    _cajero_es_el_adicionista(t, request)
    conn = _conn()
    try:
        with conn.cursor() as cur:
            return calcular_turno(cur, t.dict(), [a.dict() for a in t.anexos])
    finally:
        conn.close()


def _cajero_es_el_adicionista(t: "TurnoIn", request: Request):
    """Si quien guarda es un cajero, el turno queda a su nombre (no puede cargar por otro)."""
    u = getattr(request.state, "usuario", None)
    if u and u.get("rol") == "CAJERO" and u.get("cajero"):
        t.adicionista = u["cajero"]


@router.post("/ventas/turnos")
def guardar_turno(t: TurnoIn, request: Request):
    _cajero_es_el_adicionista(t, request)
    conn = _conn()
    try:
        with conn.cursor() as cur:
            id_turno = _guardar(cur, t)
            res = {"ok": True, "id": id_turno}
            if t.contabilizar:
                id_asiento, calc = _contabilizar(cur, id_turno)
                res.update(id_asiento=id_asiento, resumen=calc["resumen"])
        conn.commit()
        return res
    finally:
        conn.close()


@router.post("/ventas/turnos/{id_turno}/contabilizar")
def contabilizar_turno(id_turno: int):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            id_asiento, calc = _contabilizar(cur, id_turno)
        conn.commit()
        return {"ok": True, "id_asiento": id_asiento, "resumen": calc["resumen"]}
    finally:
        conn.close()


class ReabrirIn(BaseModel):
    motivo: Optional[str] = None


@router.post("/ventas/turnos/{id_turno}/reabrir")
def reabrir_turno(id_turno: int, r: ReabrirIn):
    conn = _conn()
    try:
        with conn.cursor() as cur:
            _reabrir(cur, id_turno, r.motivo)
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@router.post("/ventas/turnos/{id_turno}/anular")
def anular_turno(id_turno: int, r: ReabrirIn):
    """Anula un turno (p. ej. una prueba o un día equivocado): si estaba cerrado anula su asiento,
    guarda el turno y el motivo en turnos_caja_anulados y lo borra, dejando el día como turno nuevo."""
    if not (r.motivo or "").strip():
        raise HTTPException(400, "Indicá el motivo de la anulación")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            _reabrir(cur, id_turno, "Turno anulado: " + r.motivo)
            cur.execute("SELECT * FROM turnos_caja WHERE id = %s", (id_turno,))
            t = cur.fetchone()
            if not t:
                raise HTTPException(404, "Turno inexistente")
            cur.execute("SELECT * FROM turnos_caja_anexos WHERE id_turno = %s", (id_turno,))
            anexos = cur.fetchall()
            datos = json.dumps({"turno": t, "anexos": anexos}, default=str)
            cur.execute("INSERT INTO turnos_caja_anulados (fecha, caja, motivo, datos) VALUES (%s,%s,%s,%s)",
                        (t["fecha"], t["caja"], r.motivo, datos))
            cur.execute("DELETE FROM turnos_caja WHERE id = %s", (id_turno,))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


class ImportarIn(BaseModel):
    turnos: List[TurnoIn]
    reemplazar: bool = False   # si el turno ya estaba contabilizado, lo reabre y lo vuelve a generar


@router.post("/ventas/importar")
def importar_turnos(imp: ImportarIn):
    """Migracion masiva (historia de los subdiarios). Cada turno va en su propia transaccion:
    si uno falla, los demas siguen y se informa cual fallo."""
    resultados = []
    conn = _conn()
    try:
        for t in imp.turnos:
            try:
                with conn.cursor() as cur:
                    if imp.reemplazar:
                        cur.execute("SELECT id FROM turnos_caja WHERE fecha = %s AND caja = %s", (date.fromisoformat(t.fecha), t.caja))
                        ex = cur.fetchone()
                        if ex:
                            _reabrir(cur, ex["id"], "Reimportación")
                    id_turno = _guardar(cur, t)
                    out = {"fecha": t.fecha, "caja": t.caja, "ok": True, "id": id_turno}
                    if t.contabilizar:
                        id_asiento, calc = _contabilizar(cur, id_turno)
                        out.update(id_asiento=id_asiento, dif=calc["resumen"]["diferencia_adicion"])
                conn.commit()
                resultados.append(out)
            except HTTPException as e:
                conn.rollback()
                resultados.append({"fecha": t.fecha, "caja": t.caja, "ok": False, "error": e.detail})
            except Exception as e:
                conn.rollback()
                resultados.append({"fecha": t.fecha, "caja": t.caja, "ok": False, "error": str(e)[:200]})
        return {"ok": all(r["ok"] for r in resultados), "n": len(resultados), "resultados": resultados}
    finally:
        conn.close()


@router.get("/ventas/config")
def ver_config():
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cfg = dict(_config(cur))
            try:   # nombre de la empresa, para mostrarlo en el cierre de turno
                cur.execute("SELECT nombre FROM empresas WHERE id = current_setting('app.empresa', true)::int")
                r = cur.fetchone()
                if r:
                    cfg["empresa"] = r["nombre"] if isinstance(r, dict) else r[0]
            except Exception:
                conn.rollback()
            return cfg
    finally:
        conn.close()


class ConfigIn(BaseModel):
    clave: str
    valor: str


@router.put("/ventas/config")
def cambiar_config(c: ConfigIn):
    if c.clave not in _CONFIG_DEFAULT:
        raise HTTPException(400, "Clave desconocida")
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO ventas_config (clave, valor) VALUES (%s,%s) ON CONFLICT (empresa_id, clave) DO UPDATE SET valor = EXCLUDED.valor",
                        (c.clave, c.valor))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@router.get("/ventas/resumen_mensual")
def resumen_mensual(anio: int):
    """Totales por mes de lo contabilizado (para controlar contra el subdiario)."""
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT EXTRACT(MONTH FROM fecha)::int AS mes, COUNT(*) AS turnos,
                       SUM(fact_b + fact_a + nc + anulaciones) AS formal, SUM(informal) AS informal,
                       SUM(fact_b + fact_a + nc + anulaciones + informal) AS brutas,
                       SUM(propinas_tarjeta) AS propinas,
                       SUM(visa_c + visa_d + master + maestro + amex + otras_tarjetas + COALESCE(qr, 0)) AS tarjetas,
                       SUM(mp) AS mp, SUM(efectivo_pesos) AS efectivo
                FROM turnos_caja WHERE EXTRACT(YEAR FROM fecha) = %s GROUP BY 1 ORDER BY 1
            """, (anio,))
            return cur.fetchall()
    finally:
        conn.close()


# Columnas del "Resumen Mensual" del subdiario de Google, en el mismo orden
MEDIOS = ("visa_c", "visa_d", "master", "maestro", "amex", "otras_tarjetas", "mp", "rappi", "glovo",
          "bigbox", "ecom", "transferencias", "cheques", "otros_medios")


@router.get("/ventas/resumen_anual")
def resumen_anual(anio: int, mes: Optional[int] = None):
    """Un renglón por mes (y el total del año) con todo lo que cargaron las cajas, como la hoja
    "Resumen Mensual" del subdiario. Solo turnos cerrados (contabilizados)."""
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cfg = _config(cur)
            # con "mes": el mismo resumen, un renglón por día de ese mes (tablero de ventas)
            filtro_mes = " AND EXTRACT(MONTH FROM fecha) = %s" if mes else ""
            cur.execute(f"""SELECT * FROM turnos_caja WHERE estado = 'CONTABILIZADO'
                           AND EXTRACT(YEAR FROM fecha) = %s{filtro_mes} ORDER BY fecha, caja""", (anio, mes) if mes else (anio,))
            turnos = cur.fetchall()
            cur.execute(f"""SELECT a.* FROM turnos_caja_anexos a JOIN turnos_caja t ON t.id = a.id_turno
                           WHERE t.estado = 'CONTABILIZADO' AND EXTRACT(YEAR FROM t.fecha) = %s{filtro_mes.replace('fecha', 't.fecha')}""",
                        (anio, mes) if mes else (anio,))
            anexos = {}
            for a in cur.fetchall():
                anexos.setdefault(a["id_turno"], []).append(a)
    finally:
        conn.close()

    fe = float(cfg.get("maf") or 0.05)
    margen = float(cfg.get("margen_fiscal") or 0.05)
    vacio = lambda: {k: 0.0 for k in ("fact_b", "fact_a", "nc", "anulaciones", "informal", "invit", "errores", "pax",
                                       *MEDIOS, "rinde", "gastos", "usd_cant", "usd_pesos", "deudores", "senas", "turnos")}
    if mes:
        dias_mes = calendar.monthrange(anio, mes)[1]
        meses = {d: vacio() for d in range(1, dias_mes + 1)}
    else:
        meses = {m: vacio() for m in range(1, 13)}
    for t in turnos:
        m = meses[t["fecha"].day if mes else t["fecha"].month]
        ax = anexos.get(t["id"], [])
        for k in ("fact_b", "fact_a", "nc", "anulaciones", "informal", *MEDIOS):
            m[k] += float(t.get(k) or 0)
        m["otras_tarjetas"] += float(t.get("qr") or 0)   # la hoja no tiene columna QR: va con Otras tarjetas
        m["pax"] += float(t.get("pax") or 0)
        m["rinde"] += float(t.get("efectivo_pesos") or 0)
        m["usd_cant"] += float(t.get("usd_cantidad") or 0)
        m["usd_pesos"] += float(t.get("usd_cantidad") or 0) * float(t.get("usd_cotizacion") or 0)
        m["turnos"] += 1
        for a in ax:
            imp = float(a.get("importe") or 0)
            if a["tipo"] == "INVITACION":
                if a.get("importe_original") is not None and a.get("porcentaje") is not None:
                    m["invit"] -= float(a["importe_original"]) * float(a["porcentaje"])
                else:
                    m["invit"] -= abs(imp)
            elif a["tipo"] in ("ERROR", "ERROR_COBRO"):   # el resumen sigue la hoja de Google: todos
                m["errores"] += imp
            elif a["tipo"] in ("GASTO", "PROPINAS_PAGADAS"):
                m["gastos"] += imp                     # negativo = salida de caja
            elif a["tipo"] == "DEUDOR":
                m["deudores"] += imp
            elif a["tipo"] == "SENA_APLICADA":
                m["senas"] += abs(imp)
            elif a["tipo"] == "SENA_COBRADA":
                m["senas"] -= abs(imp)

    def fila(nombre, m):
        operF = m["fact_b"] + m["fact_a"] + m["nc"] + m["anulaciones"]
        brut = operF + m["informal"]
        a_rendir = brut + m["invit"] + m["errores"]
        total_me = sum(m[k] for k in MEDIOS)
        ing_ef = m["rinde"] - m["gastos"]
        total_ef = ing_ef + m["usd_pesos"]
        rendido = total_me + total_ef + m["deudores"] + m["senas"]
        me = total_me / brut if brut else 0
        fmn = min(1, me + fe * (1 - me))   # %FCE sobre lo cobrado en efectivo
        fa = operF / brut if brut else 0
        if not brut:
            control = ""
        elif fa < fmn:
            control = "AVISAR a ADM" if fmn - fa > margen else "Fisc. Insuf."
        elif fa - fmn > margen:
            control = "Fisc. Exe."
        else:
            control = "Fiscal OK"
        return {"mes": nombre, "me": me, "fe": fe, "fmn": fmn, "fa": fa, "control": control,
                "fact_b": m["fact_b"], "fact_a": m["fact_a"], "nc": m["nc"], "anulaciones": m["anulaciones"],
                "oper_f": operF, "oper_i": m["informal"], "op_brut": brut, "invit": m["invit"], "errores": m["errores"],
                "pax": m["pax"], "per_pax": a_rendir / m["pax"] if m["pax"] else 0, "a_rendir": a_rendir,
                **{k: m[k] for k in MEDIOS}, "total_me": total_me, "rinde": m["rinde"], "gastos": m["gastos"],
                "ing_ef": ing_ef, "cot_prom": m["usd_pesos"] / m["usd_cant"] if m["usd_cant"] else 0,
                "usd_cant": m["usd_cant"], "usd_pesos": m["usd_pesos"], "total_ef": total_ef,
                "deudores": m["deudores"], "senas": m["senas"], "rendido": rendido, "dif": rendido - a_rendir,
                "turnos": m["turnos"]}

    nombres = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
               "septiembre", "octubre", "noviembre", "diciembre"]
    total = vacio()
    for m in meses.values():
        for k in total:
            total[k] += m[k]
    if mes:
        DSEM = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
        filas = [{**fila(f"{DSEM[date(anio, mes, d).weekday()]} {d:02d}/{mes:02d}/{anio % 100:02d}", meses[d]),
                  "fecha": date(anio, mes, d).isoformat()} for d in meses if meses[d]["turnos"]]
        return {"anio": anio, "mes": mes, "dias": filas, "total": fila("TOTAL MES", total)}
    filas = [fila(nombres[i - 1], meses[i]) for i in range(1, 13)]
    return {"anio": anio, "meses": filas, "total": fila("TOTAL AÑO", total)}


@router.get("/ventas/nombres")
def nombres_frecuentes():
    """Listas para autocompletar en la pantalla: adicionistas, deudores e invitados usados antes."""
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT adicionista AS n FROM turnos_caja WHERE adicionista IS NOT NULL ORDER BY 1")
            adic = [f["n"] for f in cur.fetchall()]
            cur.execute("""SELECT tipo, nombre AS n, COUNT(*) AS c FROM turnos_caja_anexos
                           WHERE nombre IS NOT NULL AND tipo IN ('DEUDOR','INVITACION') GROUP BY 1,2 ORDER BY 3 DESC""")
            filas = cur.fetchall()
            return {"adicionistas": adic,
                    "deudores": [f["n"] for f in filas if f["tipo"] == "DEUDOR"],
                    "invitados": [f["n"] for f in filas if f["tipo"] == "INVITACION"][:40]}
    finally:
        conn.close()


def _cuentas_turno(t, anexos):
    """Los mismos numeros que calcular_turno (venta, IVA, INA, gastos de caja), sin armar el asiento
    ni consultar la base: para informes que recorren muchos turnos."""
    formal = _r(t.get("fact_b")) + _r(t.get("fact_a")) + _r(t.get("nc")) + _r(t.get("anulaciones"))
    brutas = formal + _r(t.get("informal"))
    invit = 0.0
    for a in anexos:
        if a["tipo"] == "INVITACION":
            if a.get("importe_original") is not None and a.get("porcentaje") is not None:
                invit -= _r(a["importe_original"]) * float(a["porcentaje"])
            else:
                invit -= abs(_r(a.get("importe")))
    errores = sum(_r(a.get("importe")) for a in anexos if a["tipo"] == "ERROR")
    z = _r(brutas + invit + errores)
    iva_df = _r(formal * 21 / 121)
    ina = _r((z - formal) * 21 / 121)
    gastos = _r(sum(_r(a.get("importe")) for a in anexos if a["tipo"] in ("GASTO", "PROPINAS_PAGADAS")))
    return {"formal": _r(formal), "brutas": _r(brutas), "invitaciones": _r(invit), "errores": _r(errores),
            "total_turno": z, "iva_debito": iva_df, "ina": ina, "ventas_netas": _r(z - iva_df - ina), "gastos_caja": gastos}


@router.get("/ventas/cuadro")
def cuadro_ventas(anio: int):
    """El bloque Ventas del Cuadro de Resultados, por mes, con los mismos calculos del asiento de
    cada turno (calcular_turno): operaciones brutas, invitaciones, errores de mesa, operaciones
    netas, IVA, INA y ventas netas; y las dos clasificaciones que no suman ni restan: por
    comprobante (F / I) y por medio de cobro (electronicos / efectivo y deudores). Solo turnos
    cerrados (contabilizados)."""
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT * FROM turnos_caja WHERE estado = 'CONTABILIZADO'
                           AND EXTRACT(YEAR FROM fecha) = %s ORDER BY fecha, caja""", (anio,))
            turnos = cur.fetchall()
            cur.execute("""SELECT a.* FROM turnos_caja_anexos a JOIN turnos_caja t ON t.id = a.id_turno
                           WHERE t.estado = 'CONTABILIZADO' AND EXTRACT(YEAR FROM t.fecha) = %s""", (anio,))
            anexos = {}
            for a in cur.fetchall():
                anexos.setdefault(a["id_turno"], []).append(a)
            claves = ("brutas", "invit", "err_mesa", "op_netas", "oper_f", "oper_i", "medios_elec",
                      "efectivo_deudores", "iva", "ina", "ventas_netas", "turnos")
            meses = {m: {k: 0.0 for k in claves} for m in range(1, 13)}
            for t in turnos:
                ax = anexos.get(t["id"], [])
                r = _cuentas_turno(t, ax)
                m = meses[t["fecha"].month]
                me = sum(float(t.get(k) or 0) for k in MEDIOS)
                rendido = me + float(t.get("efectivo_pesos") or 0) - float(r["gastos_caja"] or 0) \
                    + float(t.get("usd_cantidad") or 0) * float(t.get("usd_cotizacion") or 0)
                for a in ax:
                    if a["tipo"] == "DEUDOR":
                        rendido += float(a.get("importe") or 0)
                    elif a["tipo"] == "SENA_APLICADA":
                        rendido += abs(float(a.get("importe") or 0))
                    elif a["tipo"] == "SENA_COBRADA":
                        rendido -= abs(float(a.get("importe") or 0))
                m["brutas"] += r["brutas"]
                m["invit"] += r["invitaciones"]
                m["err_mesa"] += r["errores"]
                m["op_netas"] += r["total_turno"]
                m["oper_f"] += r["formal"]
                m["oper_i"] += r["total_turno"] - r["formal"]
                m["medios_elec"] += me
                m["efectivo_deudores"] += rendido - me
                m["iva"] += r["iva_debito"]
                m["ina"] += r["ina"]
                m["ventas_netas"] += r["ventas_netas"]
                m["turnos"] += 1
    finally:
        conn.close()
    return [{"mes": k, **{c: round(v, 2) for c, v in m.items()}} for k, m in meses.items()]


# ---------------------------------------------------------------- ajuste mensual de IVA según ARCA
# MANUAL, "Pendiente importante — IVA de ventas según ARCA": el asiento diario sale de la cajera;
# al cierre del mes, el IVA se lleva a lo facturado según ARCA ("Mis comprobantes emitidos",
# facturas menos notas de crédito). La diferencia se pasa entre IVA Débito Fiscal e INA en un solo
# asiento del último día del mes: el total de ventas no cambia, solo el reparto.
class AjusteIvaIn(BaseModel):
    anio: int
    mes: int
    total_arca: float               # importe total facturado según ARCA (facturas − NC)
    iva_arca: Optional[float] = None  # IVA según ARCA; si no viene, 21/121 del total
    neto_arca: Optional[float] = None  # neto gravado según ARCA (base de Ingresos Brutos); si no viene, total − IVA
    origen: Optional[str] = None


def _cuentas_iibb(cur):
    """Cuenta de resultado del impuesto y pasivo 'Ingresos Brutos Devengados' (Emi, 15-12-2026: dentro
    del bloque Ingresos Brutos a Pagar, junto a retenciones, percepciones y pagos). La crea si falta."""
    cur.execute("SELECT id, nombre FROM plan_de_cuentas WHERE nombre = 'Impuesto a los Ingresos Brutos' ORDER BY id LIMIT 1")
    res = cur.fetchone()
    cur.execute("SELECT id, nombre FROM plan_de_cuentas WHERE nombre = 'Ingresos Brutos Devengados'")
    dev = cur.fetchone()
    if not dev:
        cur.execute("SELECT * FROM plan_de_cuentas WHERE nombre = 'Retenciones IIBB' ORDER BY id LIMIT 1")
        m = cur.fetchone()
        cur.execute("""SELECT niv6 FROM plan_de_cuentas WHERE niv1=%s AND niv2=%s AND niv3=%s AND niv4=%s AND niv5=%s""",
                    (m["niv1"], m["niv2"], m["niv3"], m["niv4"], m["niv5"]))
        usados = {r["niv6"] for r in cur.fetchall()}
        n6 = next(i for i in range(1, 100) if i not in usados)
        cur.execute("""INSERT INTO plan_de_cuentas (niv1, niv1_desc, niv2, niv2_desc, niv3, niv3_desc, niv4, niv4_desc,
                           niv5, niv5_desc, niv6, niv6_desc, nombre, id_codigo, activo, signo, dd, fondo, moneda, codigo_interno)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s,%s,%s,%s,'IIBB_DEVENGADO') RETURNING id, nombre""",
                    (m["niv1"], m["niv1_desc"], m["niv2"], m["niv2_desc"], m["niv3"], m["niv3_desc"], m["niv4"], m["niv4_desc"],
                     m["niv5"], m["niv5_desc"], n6, "Ingresos Brutos Devengados", "Ingresos Brutos Devengados",
                     f'{m["niv1"]}.{m["niv2"]}.{m["niv3"]}.{m["niv4"]}.{m["niv5"]}.{n6}.', m.get("signo"), m.get("dd"),
                     m.get("fondo"), m.get("moneda")))
        dev = cur.fetchone()
    return res, dev


@router.post("/ventas/ajuste_iva_arca")
def ajuste_iva_arca(a: AjusteIvaIn):
    """Lleva el mes a ARCA: IVA = el de ARCA; INA = 21/121 de las operaciones netas del mes menos
    el IVA de ARCA (así IVA + INA = 21/121 de lo operado, sin recortes por turno); la diferencia que
    quede contra la venta. Un solo asiento el último día del mes; si se vuelve a correr, lo reemplaza."""
    import calendar as _cal
    fin = date(a.anio, a.mes, _cal.monthrange(a.anio, a.mes)[1])
    ini = date(a.anio, a.mes, 1)
    iva_arca = _r(a.iva_arca if a.iva_arca is not None else a.total_arca * 21 / 121)
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cta_iva, cta_ina = _cuenta(cur, "IVA_DEBITO_FISCAL"), _cuenta(cur, "INA")
            cta_iibb_res, cta_iibb_dev = _cuentas_iibb(cur)
            tasa_iibb = float(_config(cur).get("tasa_iibb") or 0)
            neto_arca = _r(a.neto_arca if a.neto_arca is not None else a.total_arca - iva_arca)
            iibb_total = _r(neto_arca * tasa_iibb)
            cur.execute("""SELECT id FROM asientos WHERE tipo_origen = 'AJUSTE_IVA_ARCA' AND fecha = %s AND anulado = false""", (fin,))
            for f in cur.fetchall():
                cur.execute("DELETE FROM asiento_lineas WHERE id_asiento = %s", (f["id"],))
                cur.execute("DELETE FROM asientos WHERE id = %s", (f["id"],))

            def libro(id_cta):
                cur.execute("""SELECT COALESCE(SUM(al.haber - al.debe), 0) AS v FROM asiento_lineas al
                               JOIN asientos x ON x.id = al.id_asiento
                               WHERE x.anulado = false AND x.tipo_origen = 'VENTAS_TURNO' AND al.id_cuenta = %s
                                 AND x.fecha BETWEEN %s AND %s""", (id_cta, ini, fin))
                return _r(cur.fetchone()["v"])
            iva_libros, ina_libros = libro(cta_iva["id"]), libro(cta_ina["id"])
            # IIBB ya devengado en los cierres de turno del mes (Debe "Impuesto a los Ingresos Brutos")
            iibb_turnos = _r(-libro(cta_iibb_res["id"])) if cta_iibb_res else 0.0
            iibb = _r(iibb_total - iibb_turnos)     # solo la diferencia contra ARCA
            cur.execute("""SELECT * FROM turnos_caja WHERE estado = 'CONTABILIZADO' AND fecha BETWEEN %s AND %s""", (ini, fin))
            turnos = cur.fetchall()
            op_netas, declarado = 0.0, 0.0
            ventas_cta = {}
            for t in turnos:
                cur.execute("SELECT * FROM turnos_caja_anexos WHERE id_turno = %s", (t["id"],))
                c = calcular_turno(cur, t, cur.fetchall())
                op_netas += c["resumen"]["total_turno"]
                declarado += float(t["fact_b"] or 0) + float(t["fact_a"] or 0) + float(t["nc"] or 0) + float(t["anulaciones"] or 0)
                for l in c["lineas"]:
                    if l["cuenta"].startswith("Ventas Turno"):
                        ventas_cta[l["cuenta"]] = ventas_cta.get(l["cuenta"], 0) + l["haber"]
            ina_obj = _r(op_netas * 21 / 121 - iva_arca)
            aj_iva = _r(iva_libros - iva_arca)      # > 0: el libro tiene IVA de más → Debe IVA
            aj_ina = _r(ina_libros - ina_obj)       # > 0: el libro tiene INA de más → Debe INA
            aj_ventas = _r(-(aj_iva + aj_ina))      # lo que falte, contra la venta
            res = {"mes": f"{a.mes:02d}/{a.anio}", "facturado_declarado": _r(declarado), "facturado_arca": _r(a.total_arca),
                   "operaciones_netas": _r(op_netas), "iva_libros": iva_libros, "iva_arca": iva_arca,
                   "ina_libros": ina_libros, "ina_final": ina_obj, "ajuste_iva": aj_iva, "ajuste_ina": aj_ina,
                   "ajuste_ventas": aj_ventas, "neto_arca": neto_arca, "tasa_iibb": tasa_iibb,
                   "iibb_total_arca": iibb_total, "iibb_en_turnos": iibb_turnos, "iibb_devengado": iibb, "id_asiento": None}
            if abs(aj_iva) >= 0.01 or abs(aj_ina) >= 0.01 or abs(iibb) >= 0.01:
                desc = (f"Ajuste IVA/INA según ARCA {a.mes:02d}/{a.anio}: facturado ARCA {a.total_arca:,.2f} "
                        f"vs declarado por las cajeras {declarado:,.2f}" + (f" ({a.origen})" if a.origen else ""))
                cur.execute("INSERT INTO asientos (tipo_origen, descripcion, fecha) VALUES ('AJUSTE_IVA_ARCA', %s, %s) RETURNING id",
                            (desc, fin))
                ida = cur.fetchone()["id"]
                nombre_v = max(ventas_cta, key=ventas_cta.get) if ventas_cta else "Ventas Turno Noche"
                cur.execute("SELECT id, nombre FROM plan_de_cuentas WHERE nombre = %s", (nombre_v,))
                cta_v = cur.fetchone()
                for c, v in ((cta_iva, aj_iva), (cta_ina, aj_ina), (cta_v, aj_ventas),
                             (cta_iibb_res, iibb), (cta_iibb_dev, -iibb)):
                    if abs(v) < 0.01:
                        continue
                    d, h = (v, 0) if v > 0 else (0, -v)
                    cur.execute("""INSERT INTO asiento_lineas (id_asiento, cuenta_patrimonial, id_cuenta, debe, haber, descripcion)
                                   VALUES (%s,%s,%s,%s,%s,%s)""", (ida, c["nombre"], c["id"], d, h, desc))
                res["id_asiento"] = ida
        conn.commit()
        return res
    finally:
        conn.close()


# ---------------------------------------------------------------- regenerar asientos de turnos
# Los turnos migrados el 6-12-2026 se contabilizaron con una versión anterior de calcular_turno.
# Esto rehace las líneas del asiento de cada turno con el cálculo actual (más el devengamiento de
# aranceles), en el mismo asiento. No toca Tesorería: si el cambio movería un fondo (efectivo, MP,
# banco...), el turno se saltea y se informa.
@router.post("/ventas/regenerar_asientos")
def regenerar_asientos(desde: str, hasta: str, aplicar: bool = False):
    import tarjetas
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cfg = _config(cur)
            fondos_ctas = set()
            for k in ("fondo_efectivo", "fondo_usd", "fondo_mp", "fondo_banco", "fondo_valores"):
                if cfg.get(k):
                    try:
                        fondos_ctas.add(_cuenta_fondo(cur, cfg[k]))
                    except HTTPException:
                        pass
            cur.execute("""SELECT * FROM turnos_caja WHERE estado = 'CONTABILIZADO' AND id_asiento IS NOT NULL
                           AND fecha BETWEEN %s AND %s ORDER BY fecha, caja""", (desde, hasta))
            turnos = cur.fetchall()
            cambiados, salteados, iguales = [], [], 0
            for t in turnos:
                cur.execute("SELECT * FROM turnos_caja_anexos WHERE id_turno = %s ORDER BY id", (t["id"],))
                calc = calcular_turno(cur, t, cur.fetchall())
                nuevas = [(l["cuenta"], l["debe"], l["haber"], l["descripcion"]) for l in calc["lineas"]]
                nuevas += tarjetas.lineas_devengamiento(cur, t, calc["etiqueta"])
                cur.execute("SELECT cuenta_patrimonial AS c, debe, haber FROM asiento_lineas WHERE id_asiento = %s", (t["id_asiento"],))
                viejas = cur.fetchall()
                def neto(lst):
                    d = {}
                    for c, de, ha in lst:
                        d[c] = _r(d.get(c, 0) + float(de or 0) - float(ha or 0))
                    return {k: v for k, v in d.items() if abs(v) >= 0.01}
                nv = neto([(c, d, h) for c, d, h, _ in nuevas])
                vj = neto([(x["c"], x["debe"], x["haber"]) for x in viejas])
                dif = {c: _r(nv.get(c, 0) - vj.get(c, 0)) for c in set(nv) | set(vj) if abs(nv.get(c, 0) - vj.get(c, 0)) >= 0.01}
                if not dif:
                    iguales += 1
                    continue
                item = {"fecha": str(t["fecha"]), "caja": t["caja"], "id_asiento": t["id_asiento"], "diferencias": dif}
                if any(c in fondos_ctas for c in dif):
                    salteados.append(item)
                    continue
                cambiados.append(item)
                if aplicar:
                    cur.execute("DELETE FROM asiento_lineas WHERE id_asiento = %s", (t["id_asiento"],))
                    for c, d, h, desc in nuevas:
                        cur.execute("SELECT id FROM plan_de_cuentas WHERE nombre = %s", (c,))
                        f = cur.fetchone()
                        cur.execute("""INSERT INTO asiento_lineas (id_asiento, cuenta_patrimonial, id_cuenta, debe, haber, descripcion)
                                       VALUES (%s,%s,%s,%s,%s,%s)""", (t["id_asiento"], c, f["id"] if f else None, d, h, desc))
            total = {}
            for it in cambiados:
                for c, v in it["diferencias"].items():
                    total[c] = _r(total.get(c, 0) + v)
        if aplicar:
            conn.commit()
        else:
            conn.rollback()
        return {"aplicado": aplicar, "turnos": len(turnos), "iguales": iguales, "cambiados": len(cambiados),
                "salteados_por_fondos": salteados, "total_por_cuenta": total, "detalle": cambiados}
    finally:
        conn.close()


# ---------------------------------------------------------------- separar las propinas de lo ya cargado
class PropinaAcreditadaIn(BaseModel):
    fecha: str
    importe: float


class SepararPropinasIn(BaseModel):
    acreditaciones: List[PropinaAcreditadaIn] = []   # propinas que Payway depositó, por fecha de pago
    aplicar: bool = False


@router.post("/propinas/separar")
def separar_propinas(e: SepararPropinasIn):
    """Lleva los asientos ya cargados al esquema del 15-12-2026, sin tocar fondos ni resultados:
      1. Turnos: la propina cobrada pasa de Tarj. Pendientes a Propinas a Cobrar.
      2. Turnos: la propina pagada de la caja pasa a Pagos de Propinas.
      3. Acreditaciones del banco: la parte de propinas baja Propinas a Cobrar y no Tarj. Pendientes.
    No duplica (lo ya separado se saltea). Sin aplicar=true solo informa."""
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(7340023) AS ok")
            if not cur.fetchone()["ok"]:
                raise HTTPException(409, "Ya se están separando; esperá a que termine.")
            tp, cob = _cuenta(cur, "TARJETAS_PEND_ACREDITACION"), _cuenta(cur, "PROPINAS_COBRAR")
            per, pag = _cuenta(cur, "PROPINAS_PEND"), _cuenta(cur, "PROPINAS_PAGOS")
            ids = [tp["id"], cob["id"], per["id"], pag["id"]]

            def saldos():
                cur.execute("""SELECT p.nombre, COALESCE(SUM(al.debe - al.haber), 0) AS s
                               FROM asiento_lineas al JOIN asientos a ON a.id = al.id_asiento AND a.anulado = false
                               JOIN plan_de_cuentas p ON p.id = al.id_cuenta
                               WHERE al.id_cuenta = ANY(%s) GROUP BY p.nombre""", (ids,))
                return {x["nombre"]: _r(x["s"]) for x in cur.fetchall()}
            antes = saldos()

            cur.execute("""SELECT t.fecha, t.caja, t.propinas_tarjeta, al.id, al.id_asiento, al.id_cuenta, al.debe, al.haber, al.descripcion
                           FROM turnos_caja t JOIN asiento_lineas al ON al.id_asiento = t.id_asiento
                           WHERE t.estado = 'CONTABILIZADO' AND al.id_cuenta = ANY(%s) ORDER BY al.id""", (ids,))
            por = {}
            for x in cur.fetchall():
                por.setdefault(x["id_asiento"], []).append(x)
            cobradas, pagadas, sin_linea, con_pago = [], [], [], []
            for ida, ls in por.items():
                prop = _r(ls[0]["propinas_tarjeta"])
                if prop and not any(l["id_cuenta"] == cob["id"] for l in ls):
                    cand = [l for l in ls if l["id_cuenta"] == tp["id"] and _r(l["debe"]) == prop]
                    cand.sort(key=lambda l: ("propina" not in (l["descripcion"] or "").lower(), -l["id"]))
                    if cand:
                        cobradas.append(cand[0])
                    else:
                        sin_linea.append({"fecha": str(ls[0]["fecha"]), "caja": ls[0]["caja"], "propinas": prop})
                mias = [l for l in ls if l["id_cuenta"] == per["id"] and _r(l["debe"]) > 0]
                pagadas += mias
                if mias:
                    con_pago.append(ida)
            if cobradas:
                cur.execute("UPDATE asiento_lineas SET id_cuenta=%s, cuenta_patrimonial=%s WHERE id = ANY(%s)",
                            (cob["id"], cob["nombre"], [l["id"] for l in cobradas]))
            if pagadas:
                cur.execute("UPDATE asiento_lineas SET id_cuenta=%s, cuenta_patrimonial=%s WHERE id = ANY(%s)",
                            (pag["id"], pag["nombre"], [l["id"] for l in pagadas]))
                cur.execute("UPDATE cashflow SET cod_cuenta=%s WHERE cod_cuenta=%s AND id_asiento = ANY(%s) AND importe < 0",
                            (pag["nombre"], per["nombre"], con_pago))

            cur.execute("""SELECT a.id AS ida, a.fecha, al.id, al.haber, al.descripcion,
                                  EXISTS (SELECT 1 FROM asiento_lineas x WHERE x.id_asiento = a.id AND x.id_cuenta = %s) AS hecha
                           FROM asientos a JOIN asiento_lineas al ON al.id_asiento = a.id AND al.id_cuenta = %s AND al.haber > 0
                           WHERE a.tipo_origen = 'MOVIMIENTO_MANUAL' AND a.anulado = false
                           ORDER BY a.fecha, al.haber DESC""", (cob["id"], tp["id"]))
            dias = {}
            for x in cur.fetchall():
                dias.setdefault(str(x["fecha"]), []).append(x)
            hechas, sin_acr, ya = 0, [], 0
            total_acr = 0.0
            for a in e.acreditaciones:
                imp, ls = _r(a.importe), dias.get(a.fecha, [])
                if any(l["hecha"] for l in ls):
                    ya += 1
                    continue
                if not ls or _r(ls[0]["haber"]) < imp or imp <= 0:
                    sin_acr.append({"fecha": a.fecha, "propinas": imp, "acreditado": _r(ls[0]["haber"]) if ls else None})
                    continue
                l = ls[0]
                resto = _r(_r(l["haber"]) - imp)
                if resto:
                    cur.execute("UPDATE asiento_lineas SET haber = %s WHERE id = %s", (resto, l["id"]))
                    cur.execute("""INSERT INTO asiento_lineas (id_asiento, cuenta_patrimonial, id_cuenta, debe, haber, descripcion)
                                   VALUES (%s,%s,%s,0,%s,%s)""", (l["ida"], cob["nombre"], cob["id"], imp, f"{l['descripcion']} - propinas"))
                else:
                    cur.execute("UPDATE asiento_lineas SET id_cuenta=%s, cuenta_patrimonial=%s WHERE id=%s", (cob["id"], cob["nombre"], l["id"]))
                hechas += 1
                total_acr = _r(total_acr + imp)
            despues = saldos()
            if abs(sum(antes.values()) - sum(despues.values())) >= 0.01:
                raise HTTPException(500, "La suma de las cuentas cambió: no se aplicó nada")
        if e.aplicar:
            conn.commit()
        else:
            conn.rollback()
        return {"aplicado": e.aplicar, "turnos_cobradas": len(cobradas), "cobradas": _r(sum(float(l["debe"]) for l in cobradas)),
                "lineas_pagadas": len(pagadas), "pagadas": _r(sum(float(l["debe"]) for l in pagadas)),
                "acreditaciones": hechas, "acreditado": total_acr, "ya_separadas": ya,
                "turnos_sin_linea": sin_linea, "sin_acreditacion": sin_acr, "antes": antes, "despues": despues}
    finally:
        conn.close()
