# MANUAL — CBC Sistema Contable
**Cómo se administra este documento:** vive en GitHub, repo `cbcapi`, en la raíz (al lado de `main.py`). Se edita ahí mismo. Al empezar una sesión nueva con Claude, se sube este archivo antes de pedir cualquier cosa.

---

## ÍNDICE — qué leer según el tema (para no leer el manual entero; 19-12-2026)
**Regla de uso (Claude):** al empezar una conversación, leer solo esta sección, "Las tres preguntas", "Principios de diseño" y la LISTA ÚNICA DE PENDIENTES. De ahí, leer **solo** las secciones del tema que se trabaja (buscar el título con grep, no leer el archivo entero). Lo que se decide se anota en la sección del tema antes de cerrar la conversación; lo que no está acá, para la conversación siguiente no existe.

| Tema | Secciones a leer (buscar por título) |
|---|---|
| Siempre, al arrancar | Las tres preguntas · Principios de diseño · LISTA ÚNICA DE PENDIENTES (Parte 3) |
| Parte diario, comparativa, avisos | Pantallas de Ventas · Links activos · Avisos en el teléfono del socio · Textos estándar para socios por WhatsApp · Íconos (Guía de diseño) |
| Proyección de ventas | Proyección de ventas y patrones del sector · Fórmulas §4 (proyeccion.py) |
| Subdiarios previos / cierre de turno / clientes | VENTAS — cierre de turno · Fórmulas §2 Formalización · Fórmulas §3 Tablero · Pendientes de ventas · Empresas, usuarios y accesos |
| Tarjetas (Payway) | Fórmulas §1 Tarjetas · Circuito de tarjetas y proyección · Criterio de devengamiento de aranceles · Cuentas de tarjetas en el cuadro de resultados · Tarjetas: diciembre 2025 terminado |
| Balance, asientos, mayor | BALANCE — cómo funciona · El mecanismo de asientos · MAPA registros patrimoniales · Reglas obligatorias de asientos · Cómo se arma el balance y controles de cierre · Parte 2.5 |
| Tesorería y Cuenta Corriente | TESORERÍA · CUENTA CORRIENTE · Bugs corregidos (3-12-2026) |
| RRHH y liquidaciones | RRHH y LIQUIDACIONES · Detalles técnicos de Liquidaciones |
| Arquitectura, archivos, código | Parte 2 (Arquitectura · Mapa de archivos · Multi-empresa por dentro) |
| Diseño y estilo | Principios de diseño · Guía de diseño del CBC |
| IVA / ARCA / AFIP | Pendiente importante — IVA de ventas según ARCA · Planes de AFIP |

---

## Las tres preguntas (lo esencial, antes que todo)
Para Emi la contabilidad se traduce en responder **tres preguntas**, en este orden. Todo lo que el CBC
muestre a socios y a quien decide parte de acá; lo demás (costos, sueldos, días y turnos, caja,
fiscal, comparativo sectorial) es un segundo nivel.

1. **¿Cómo nos fue?** El cuadro de resultados.
2. **¿Dónde está lo que ganamos, o cómo financiamos lo que perdimos?** Los efectos patrimoniales del
   resultado (la ecuación contable). Ejemplo: los 100 que ganamos no están en el cajón; puede que se
   vean como una baja de los pasivos frente al patrimonio anterior.
3. **¿Cuánto podemos distribuir?** Sale de cómo quedó armado el patrimonio: activo corriente contra
   pasivo corriente, es decir, los fondos de libre disponibilidad.

## Quiénes usan el CBC y cómo entran (8-12-2026)
| Actor | Qué hace | Dónde |
|---|---|---|
| Estudio | ve y edita todo, de todas las empresas | pantalla grande |
| Registra ventas (cajero) | carga el turno | lo que tenga en la caja |
| Usuario (administración) | carga todas las registraciones | pantalla grande |
| Socio | mira la marcha del negocio | teléfono |
| Decisor ("CEO") | usa la información procesada para decidir | pantalla grande, con alertas al teléfono |

- **El dispositivo lo define el uso, no la persona.** Teléfono = la puerta rápida (parte diario,
  alertas, el resultado del mes en una línea). Pantalla grande = el análisis (comparativos de 12
  meses, abrir cada número hasta el comprobante). Del teléfono a la pantalla grande: un número o una
  alerta dice "esto merece mirarse" y se abre completo; en el teléfono lo grande se ve resumido, no
  achicado.
- **La vista de quien mira, en capas** (de lo general al detalle): 0. aviso (solo excepciones),
  1. parte del día, 2. el período, 3. las tres preguntas, 4. el detalle de cada número.
- **Decisor es una capacidad, no un puesto excluyente:** en un local chico el socio, el decisor y a
  veces el que carga son la misma persona. Más adelante, una persona va a poder tener varios roles en
  una misma empresa (hoy tiene uno).
- **Segundo nivel, las preguntas del decisor:** costo de lo vendido (% de ventas); peso de sueldos y
  cargas; qué días y turnos rinden; cómo viene la caja (disponible vs. pagos de 30 días); salud
  fiscal; comparativo sectorial.

## Principios de diseño (7-12-2026)
El CBC se diseña para que dure aunque cambien las personas, los puestos y las herramientas. Antes de
pensar pantallas o procesos, la pregunta de fondo no es quién hace cada tarea hoy, sino **qué hecho
ocurre, de dónde puede venir el dato y qué parte todavía necesita una mirada humana**.

1. **Los hechos van separados de quién los hace.** Un comprobante existe, una deuda se genera, un pago
   ocurre. Cada hecho admite varios orígenes intercambiables: ARCA, una foto, carga manual o Circuito F
   para un comprobante; caja, banco o cheque para un pago. Cambiar el origen no rompe nada.
2. **Capacidades, no puestos.** Lo que cada persona puede hacer se define **por persona y por empresa**
   (ver "Empresas, usuarios y accesos"). "Cajero", "Administración" o "Socio" son plantillas de esa
   lista; con el tiempo se podrán afinar (pagar desde un fondo hasta un tope, requerir aprobación) sin
   programar.
3. **El sistema relaciona.** Unir un pago con su comprobante, aplicar las reglas fiscales y detectar lo
   que no cierra es trabajo del CBC. Las personas intervienen en las excepciones, y cada vez en menos.
4. **No construir lo que envejece.** Antes de diseñar una pantalla de carga, preguntar si el dato ya
   existe en otro lado (ARCA, el banco, el sistema de facturación del local) y se puede traer. Lo
   primero es *registrar*; *cargar a mano* es el último recurso.

**Ejemplo: un comprobante que aparece en la caja.** La primera pregunta no es quién paga sino quién
puede *registrar* que el comprobante existe.
- **Registrar:** quien tenga la capacidad lo registra con una foto y el CBC la lee con IA; si ya está en ARCA, se trae de ahí.
- **Pagar:** solo si ese usuario tiene habilitado el medio (efectivo de la caja, banco) y, si hace falta, la aprobación de quien corresponda.
- **Relacionar:** el CBC une pago y comprobante en la cuenta corriente y aplica las reglas fiscales: lo Informal, solo en efectivo; lo Formal pagado en efectivo, al registro de Formales en Efectivo.
- **Revisar:** una persona interviene solo si el CUIT es desconocido, el importe no coincide o la foto no se lee.

---

# PARTE 1 — GUÍA FUNCIONAL (paso a paso, qué hace cada cosa)

## Recorrido general del sistema
El sistema arranca en la pantalla **Inicio**, que tiene los links a todo lo demás. Lo primero que
hay que hacer, siempre, es ir a **Configuración** y completar lo que el sistema pida ahí (datos de
la empresa, convenio laboral, fecha de corte patrimonial, etc.) — varias pantallas no dejan
avanzar hasta que esto esté completo.

Después de Configuración, el orden natural de uso es:
1. **RRHH** — cargar empleados y liquidar sueldos.
2. **Tesorería** — el día a día de ingresos y egresos de plata.
3. **Cuenta Corriente** — la deuda con Proveedores/Titulares, y el pago de facturas.
4. **Balance** — la foto contable completa: Resultados y Situación Patrimonial, más la carga inicial (Saldos Iniciales, Cheques de Apertura).
5. **Dashboard** (nuevo, 19-8-2026) — panorama visual rápido, arranca chico.

---

## TESORERÍA — cómo funciona, paso a paso
En Tesorería se cargan y se ven todos los ingresos y egresos de plata, organizados por **Fondo**
(cada caja, cada cuenta bancaria es un Fondo separado). Todo lo que cargás acá modifica el saldo
del Fondo que elegiste — nunca "la plata en general", siempre un fondo puntual.

Cada movimiento que ves en la lista tiene un **Estado**:
- **Histórico**: ya pasó, está confirmado.
- **Hoy**: pasa hoy.
- **Proyectado**: todavía no pasó, es una fecha futura.

Y dentro de "Proyectado", hay 3 **tipos distintos** de registro — esto es importante porque cada
uno se maneja diferente:

### 1. Movimiento Directo
Lo cargás vos a mano, sin que venga de ninguna factura. Puede ser algo que ya pasó (Histórico/Hoy)
o algo que planeás que pase en el futuro (Proyectado).
- **Qué le hace al Balance:** apenas queda **confirmado** (o si lo cargaste como ya ocurrido),
  suma o resta directo al saldo del Fondo elegido — y por lo tanto al Activo (Caja/Banco) del Balance.
- **Se puede eliminar directo** desde Tesorería. Si eliminás un movimiento directo, listo, desaparece.
- **Se puede reprogramar:** sí, cambiarle la fecha con "Reprogramar".
- **Ojo con esto:** si ese movimiento directo en realidad había sido un pago que cancelaba facturas
  en Cuenta Corriente, al eliminarlo esas facturas **vuelven a estado IMPAGO** — es decir, revive la deuda.

### 2. Obligación Proyectada
Esta NO la cargás en Tesorería — aparece sola porque viene de una **factura cargada en Cuenta
Corriente**. Es la proyección de "esto vamos a tener que pagar tal fecha".
- **Qué le hace al Balance:** mientras está proyectada, no movió nada todavía — es solo una
  advertencia de lo que se viene. El Pasivo real ya lo generó la factura en sí (en Cuenta Corriente),
  no esta proyección.
- **NO se puede eliminar desde Tesorería.** Si querés sacarla, tenés que ir a Cuenta Corriente y
  eliminar la factura de origen ahí.
- **Sí se puede reprogramar** la fecha desde Tesorería (por ejemplo, si sabés que vas a pagar más tarde).

### 3. Estimación Proyectada
Una proyección manual tuya de "esto va a pasar", pero sin que exista todavía una factura real
detrás — un cálculo o expectativa que cargaste a mano.
- **Qué le hace al Balance:** nada todavía, es solo informativa hasta que se confirme.
- **Se puede eliminar y reprogramar libremente** — es tuya, no depende de nada más.

### Confirmar un Proyectado
Cualquiera de los tres, cuando llega el momento, se puede **Confirmar** (botón "✓ Confirmar") —
eso lo pasa de "Proyectado" a real, y ahí sí impacta el saldo del Fondo.

### Transferencia entre Fondos
Mover plata de un Fondo a otro (ej. de Caja a Banco). Genera **dos movimientos ligados** (uno de
egreso en el fondo de origen, uno de ingreso en el de destino) — si eliminás uno, **se eliminan los
dos juntos**, para que nunca quede una transferencia con solo una mitad registrada.

---

## CUENTA CORRIENTE — cómo funciona, paso a paso
Acá vive la deuda con Proveedores y otros Titulares — y es donde se registra el pago. Hay una
distinción importante que separa todo el circuito en dos caminos, según el Titular:
- **Titular con "genera cuenta corriente" activado** (proveedores habituales, con seguimiento de
  deuda en el tiempo): la factura se carga **acá, en Cuenta Corriente**, con percepciones
  impositivas (IVA, IIBB, otras) si corresponde.
- **Titular SIN "genera cuenta corriente"** (algo puntual, un gasto suelto): la factura se carga
  desde **"Cargar Comprobante"** (pantalla aparte), más simple, sin percepciones. Si se intenta
  cargar ahí una factura de un titular que sí maneja cuenta corriente, el sistema frena y manda para acá.

### Tipos de registro en Cuenta Corriente

**1. Factura (Comprobante)** — se carga con Titular, Tipo de Comprobante, Número, Importe, y las
percepciones si corresponde.
- **Qué le hace al Balance:** genera una deuda — el Pasivo del Titular sube. Queda en estado **IMPAGO**.
- No mueve ninguna Caja/Banco todavía — es solo el reconocimiento de que se debe.

**1.b. Nota de Crédito / Ajuste — el mismo comprobante, la deuda va al revés (nuevo, 19-8-2026)**
Cualquier tipo de comprobante puede marcarse en Admin → Tipos de Comprobante con dos casilleros
independientes:
- **"Es Nota de Crédito"**: invierte el asiento entero — baja la deuda y baja el gasto, en vez de
  subirlos. Se usa para Notas de Crédito formales (proveedor te devuelve algo).
- **"Admite montos negativos"**: solo el tipo **"Ajuste"** (creado hoy, id 1001) lo tiene tildado.
  Con este tipo, cargás **cualquier importe** (subtotal, "Sin Factura", lo que sea) en **positivo
  para subir** la deuda del Titular, o en **negativo para bajarla** — sin necesitar un segundo tipo
  de comprobante separado. Para cualquier OTRO tipo (Factura A, S/F, etc.), un monto negativo se
  **rechaza con un error claro** ("Este tipo de comprobante no admite montos negativos... Usá el
  tipo 'Ajuste' para eso") — antes de esto, un negativo colado por error (tipeo, o un "-" pegado de
  Excel) podía romper el asiento en silencio.
- **"S/F" (Sin Factura, tipo 995) queda reservado** para compras/ventas informales reales — no se
  usa más para ajustes de saldo (eso es trabajo de "Ajuste" ahora).
- **Gastos exentos que no son compras** (ej. Cargas Sociales, algo sin IVA): usar un tipo de
  comprobante nuevo tipo "Exento" (id 1000, ya existía), sin "Exige IVA" tildado.

**2. Registrar Pago** — se eligen una o varias facturas IMPAGAS de un Titular y se marcan como
pagadas, junto con el medio de pago:
- **TD (Transferencia Directa):** el pago sale ya, de un Fondo elegido (Caja o Banco).
  - **Qué le hace al Balance:** dos cosas a la vez — **resta** de la Caja/Banco elegido (Activo) y
    **cancela** la deuda de esas facturas puntuales (baja el Pasivo). Las facturas pasan de IMPAGO a **PAGO**.
- **ECHEQ:** el pago se hace con un cheque electrónico, con fecha de vencimiento futura.
  - **Qué le hace al Balance:** la deuda con el Proveedor se cancela (pasa a PAGO) pero se
    **reemplaza** por una deuda de "Valores Emitidos — Cheques Pendientes" hasta la fecha de
    vencimiento del cheque, donde recién ahí sale la plata de verdad del Fondo.
- **Pago Parcial:** si seleccionás UNA sola factura, podés pagar menos del total — el saldo restante
  queda proyectado en Tesorería, listo para completarse con otro pago después. Funciona tanto para
  TD como para ECheq. Cada aplicación queda en la tabla `aplicaciones_pago` (factura + pago + cuánto cubrió).
- **Ojo:** las operaciones marcadas como "informales" (sin factura) solo se pueden pagar en
  efectivo, no con ECheq.

**3. Eliminar un Titular (nuevo, 19-8-2026)** — desde la pantalla propia de Titulares, botón
"Eliminar" en cada fila, con confirmación. El sistema **bloquea el borrado** si ese Titular tiene
comprobantes en Cuenta Corriente o movimientos en Tesorería asociados — para no romper el
historial. Solo se puede eliminar un Titular que nunca se usó.

### "Saldo a fecha" en Saldos Pendientes (nuevo, 19-8-2026)
Además del filtro por Estado, hay un campo **"Saldo a fecha"** (vacío = hoy) — si le ponés una
fecha, te muestra el saldo pendiente **tal como estaba ese día**: solo cuenta facturas que ya
existían y pagos que ya se habían aplicado hasta esa fecha, ignorando lo posterior. Sirve para
comparar ese número directo contra el Balance de un mes puntual.

### Si un pago se elimina desde Tesorería
Si en Tesorería se elimina un movimiento que había sido un pago TD, las facturas que ese pago
había cancelado **vuelven a estado IMPAGO** — la deuda revive. Por eso, para deshacer un pago, es
más prolijo hacerlo desde Cuenta Corriente si se puede, para no perder de vista qué facturas se
ven afectadas.

---

## RRHH y LIQUIDACIONES — cómo funciona, paso a paso
### Escala Convenio y Sueldos por Categoría
Acá se cargan los mínimos y estándares salariales, mes a mes, por Categoría (convenio) o Posición
(real). Si un mes no tiene carga propia, el sistema **arrastra automáticamente** el último mes
anterior que sí tenga algo cargado — no hace falta cargar todos los meses si no cambió nada.

### Alta de Empleado
El "Sueldo Formal" y "Sueldo Real" que se cargan acá son **solo de referencia** — no son lo que
Liquidaciones termina usando para calcular (ver abajo). Jornada se declara en horas mensuales
(192 = completa, 96 = media jornada).

### Liquidaciones — el corazón de RRHH
Por cada empleado, cada mes, hay dos "circuitos" (Formal y Real) que se calculan por separado.
- **De dónde sale el Sueldo Formal:** 1° si ya se liquidó ese empleado antes, se respeta lo que
  ya quedó guardado ese mes. 2° si es la primera vez, va directo a la Escala Convenio **del mes
  que se está liquidando** (no la de "hoy").
- **Jornada:** todo se prorratea según las horas declaradas (básico, adicionales) — **excepto la
  Obra Social** (uno de los Aportes), que por acuerdo paritario se paga completa sin importar la
  jornada.
- **Presentismo:** se anula automáticamente si el empleado tuvo alguna ausencia (justificada o no)
  ese mes.
- **Aportes:** se desglosan en 5 líneas separadas (Jubilación, Ley 19.032, Obra Social, Sindicato,
  Seguro de Vida y Sepelio), cada uno auditable por separado, no solo un total.
- **Guardar Cambios vs Liquidar:** "Guardar Cambios" guarda el trabajo en progreso, sin
  consecuencias — se puede seguir editando después. "Liquidar" (con confirmación) cierra el mes
  de verdad — a partir de ahí, ya no se puede tocar la Escala Convenio de ese mes.
- **Importante, todavía no resuelto:** apretar "Liquidar" hoy **no genera ningún efecto en
  Balance** — no devenga sueldos en Resultados, no crea "Sueldos a Pagar" en el Pasivo. Es un
  pendiente de diseño grande (ver Parte 3).

---

## BALANCE — cómo funciona, paso a paso
Balance tiene dos partes que se ven juntas pero son independientes: el **Cuadro de Resultados**
(Ventas, Gastos, Ganancia/Pérdida del período) y el **Estado de Situación Patrimonial** (Activo,
Pasivo, Patrimonio Neto). Además, acá vive la carga de **Saldos Iniciales** y **Cheques de
Apertura** — la foto de "cómo empezaba todo" el día del corte.

Balance ahora tiene varias pestañas (arriba, junto a "Balance"):

### Cheques de Apertura / Cheques Pendientes
Como ya estaba — cheques emitidos antes del corte (Apertura) o que salieron de Tesorería/Cuenta
Corriente y todavía no se debitaron (Pendientes).

### Mayor por Fondo (traído de un archivo aparte, 19-8-2026)
Planilla de Ingresos y Egresos agrupada por Cuenta contable, repartida en 4 columnas de Fondo
(EFVO $, Cuentas $, EFVO USD, Cuentas USD) — vivía en un archivo separado (`MayorPorFondo.js`,
también en el menú principal), ahora está también acá para tener todo junto.

### Mayor por Cuenta (nuevo, 19-8-2026) — "asiento sintetizado"
Buscás una cuenta puntual (con autocompletado), y te arma el **asiento sintetizado**: todas las
líneas de todos los asientos que tocaron esa cuenta, agrupadas por la cuenta del otro lado (Debe
o Haber según corresponda) — como si fuera un único asiento resumen de toda la historia de esa
cuenta. Arriba, un cartel confirma que Total Debe = Total Haber (si no coincide, hay algo mal
conectado en esa cuenta puntual).
- **Limitación importante, para no confundirse:** solo muestra movimientos donde una cuenta de
  **Resultados** (un gasto) participó directamente. Un **pago** (Patrimonial contra Patrimonial —
  ej. Efectivo cancelando una deuda vieja) **no aparece acá**, porque en ese asiento no participa
  ninguna cuenta de Resultados. No es un error, es el alcance de la herramienta. Debajo de cada
  columna hay un número chico "hoy: $X" — el saldo **actual real** de esa cuenta patrimonial
  (incluye pagos posteriores), aclarando que es el saldo de la cuenta en general, no exclusivo de
  esa fila (varios gastos distintos pueden compartir la misma cuenta patrimonial).
- Tiene un buscador de rango de fechas, con persistencia (se acuerda de lo último elegido).

### Saldos Iniciales
Cada cuenta del Balance (Activo o Pasivo) tiene una celda donde se carga su valor de apertura con
un click — un campo que dice "Cargue aquí" si está vacío.
- **Para qué sirve:** declarar cuánto había (o se debía) de esa cuenta el día del corte, antes de
  que el sistema empezara a registrar movimientos día a día.
- **Qué le hace al Balance:** ese valor se mantiene igual mes a mes (no tiene movimientos propios)
  hasta que alguien lo edite o lo anule — si se carga una deuda de apertura, va a seguir
  apareciendo en Junio, Julio, etc., no solo en el mes del corte.
- **Para anularlo:** click en la "✕" al lado del valor. No se borra el registro — queda anotado
  que existió y se anuló, con un ID propio (ver "Asientos" abajo), así que si fue un error se puede
  rastrear y revertir con confianza.
- **Cuentas de Fondos (Caja/Banco):** estas sí tienen su propio movimiento (lo que entra y sale
  por Tesorería) además del saldo de apertura — el saldo inicial es solo el punto de partida.

### Cheques de Apertura
Cheques que la empresa ya había emitido antes del corte, y que todavía no se debitaron del banco.
- **Estado Pendiente:** todavía no salió la plata — cuenta como deuda ("Valores Emitidos —
  Cheques Pendientes") en el Pasivo.
- **Estado Debitado:** ya salió la plata del banco — deja de contar como deuda pendiente.

### El mecanismo de "Asiento"
Cada vez que se carga algo que afecta el Balance, el sistema crea por adentro un **Asiento** — un
recibo con su propio número, que dice qué tipo de carga fue y cuándo se hizo. Si después hace
falta deshacer esa carga porque fue un error, el sistema anula el Asiento completo (no borra nada
a lo bruto) — queda constancia de que existió y se dio de baja, en vez de desaparecer sin dejar
rastro.

---

## DASHBOARD — nuevo, 19-8-2026, primer ensayo
Pantalla nueva, fondo oscuro (misma paleta que Balance: #0D1B2A / #132436 / #1B263B), pensada
para arrancar chica e ir creciendo. Por ahora tiene:
- 3 tarjetas: Ventas del mes, Gastos del mes, Resultado neto.
- Un gráfico de barras horizontal (hecho con `div`s simples, **sin ninguna librería externa de
  gráficos** — a propósito, para no arriesgar que el build falle si esa librería no está
  instalada en el proyecto real) — cada rubro del Cuadro de Resultados, verde apagado los
  ingresos, terracota apagado los gastos.
- Selector Mes/Rango, mismo patrón que Balance y Mayor por Fondo, con persistencia.
- Fuente de datos: mismo endpoint que usa Balance (`/balance_unificado`).

---

## EMPRESAS, USUARIOS Y ACCESOS — nuevo, 7-12-2026
El CBC trabaja con **varias empresas** (los clientes del estudio) en una misma base. Tavlon es la
empresa 1.

**Qué es común y qué es de cada empresa**
- **Común al estudio:** el plan de cuentas, los titulares (proveedores y clientes), los tipos de
  comprobante, los conceptos de movimiento y lo de convenios (categorías, escala, conceptos de
  liquidación). Así las empresas se pueden comparar línea por línea.
- **De cada empresa:** todo lo demás — asientos, tesorería, fondos, operaciones, turnos de venta,
  empleados y liquidaciones, configuración, y el **plazo de pago** con cada titular.

**Fondos y cuentas.** El fondo lleva el nombre real ("Santander $", "Galicia $"); la cuenta contable
es común y genérica: Efectivo en Pesos, Cta. Cte. Bancaria 1, 2 y 3, Saldo en Mercado Pago, Fondo de
Inversión 1, Valores a Depositar… Al dar de alta un fondo **se elige** una de esas cuentas (las que ya
usa otro fondo de la empresa aparecen en gris); ya no se crea una cuenta nueva. Así el banco de
Tavlon y el de otra empresa caen los dos en "Cta. Cte. Bancaria 1" y los balances se comparan.

**Pago proyectado de una factura.** Fecha: la de vencimiento; si no hay, fecha + plazo de pago de la
empresa con ese titular; si tampoco, 30 días (marcado "sin plazo"). Fondo: el elegido al cargar; si
no, Formal → el fondo por defecto para facturas de la Configuración de la empresa (banco o MP);
Informal → efectivo. (Ya no existe el "fondo por defecto" del titular ni el fondo asociado a una
cuenta del plan.)

**Personas y roles.** Cada persona tiene un usuario y **accesos**: una línea por empresa con su rol ahí.
- **Estudio:** entra a todas las empresas y hace todo; administra usuarios; enciende/apaga el control de acceso.
- **Administración:** opera su empresa; puede dar de alta y editar **cajeras** de sus empresas (a los
  administrativos y socios los da de alta el estudio).
- **Cajero:** solo Ventas, y carga a su nombre.
- **Socio:** solo lectura (por ahora ve todo; más adelante, parte diario y resultados).

**Elegir empresa.** Al ingresar, si la persona tiene más de una empresa, elige con cuál trabajar; si
tiene una sola, entra directo. Arriba a la derecha queda siempre el nombre de la empresa; con varias,
un clic permite cambiar (la página se recarga y vuelve a Inicio). En Inicio el nombre aparece arriba
de "Salir".

**Configuración.** Arriba, solo para el estudio, la franja "Empresas del estudio" (cambiar de empresa
y "+ Nueva empresa", que arranca vacía). La sección "1. Datos de la empresa" es la ficha: el nombre
de fantasía es el que se ve arriba. **El convenio y el corte patrimonial los define solo el estudio**
(p. ej. al tomar un cliente con un pasado que no tenemos). Los saludos usan el nombre de quien entró.

## VENTAS — cierre de turno (resumen)
- Cada turno (fecha + caja) se carga en borrador y se **cierra**: al cerrar genera su asiento.
- **Rendición:** lo rendido = medios electrónicos + efectivo en pesos + dólares en pesos + gastos
  pagados de la caja + propinas pagadas + deudores + señas netas. Se compara con las operaciones a
  rendir; la diferencia (sobrante o faltante) se avisa en rojo.
- **Propinas (criterio acordado el 8-12-2026).** Se cobran por un canal aparte del posnet: no están
  en la venta ni son parte de la rendición. En el cierre van en su propio recuadro, al pie del bloque
  del posnet:
  - *Propinas cobradas con tarjeta*: la línea de propinas del cierre de lote (dato declarado, auditable).
    Asiento: Debe Tarj. Pend. Acreditación / Haber Propinas Cobradas Pend. de Distribución (deuda con
    el personal). No toca ventas, IVA ni INA.
  - **Medios electrónicos por terminal (Emi, 16-12-2026):** un cuadro con los medios de pago en filas (Visa
    crédito, Visa débito, Mastercard, Maestro, Amex, Otras tarjetas, QR) y una columna por empresa de posnet,
    aunque el local tenga varios aparatos de la misma. Cada campo acepta sumas con "+" (un importe por aparato)
    y guarda los sumandos. "Total posnet" se compara con los cierres de lote; abajo va lo que no pasa por el
    posnet (MP QR impreso, Rappi/PedidosYa, otras apps, transferencias) con "Total sin posnet". Regla: cada
    número va según de dónde lo lee la cajera, no según cómo pagó el cliente.
  - Vocabulario: *medio de pago* (con qué paga el cliente), *terminal* (la empresa del posnet), *cuenta de
    acreditación* (el fondo donde entra), *arancel* y *plazo de acreditación*: estos tres dependen del cruce
    medio × terminal. Pendiente: hoy todo lo cobrado con posnet va a Tarj. Pend. Acreditación con las
    condiciones de Payway, también lo de otras terminales.
  - Datos: las columnas son las empresas de posnet del cliente y se titulan "Posnet Payway", "Posnet MP", etc. (antes
    "Terminal 1 / 2"). Se configuran en el CBC en Configuración → Ventas y cajas → Posnet (clave `terminales`) y en
    Google en la hoja Inicio, lista POSNET debajo de CAJAS (editable por administración), con desplegables. El lugar es
    fijo: columna 1 = Payway o Getnet (AN25), columna 2 = MP (AN27), aunque el cliente tenga una sola. Sin configurar,
    aparecen las dos: "Posnet" y "Posnet MP".
    El detalle queda en `terminales` del turno
    ({"1|visa_c": "120.000+80.000"}) y la suma en las columnas de siempre (visa_c… y `qr`). Los turnos
    anteriores se muestran enteros en la primera columna.
  - El QR en el Resumen mensual y en la hoja Caja de Google suma en "OTRAS T.", porque no tienen columna QR. La
    pantalla de Google se compila desde cbcfront/google/cierre-google.jsx (el comando está en el archivo).
  - *Propinas pagadas en efectivo*: es el egreso (Debe Propinas Cobradas Pend. / Haber efectivo) y sí
    cuenta en la rendición. Es opcional: lo no pagado queda como deuda hasta que un pago la cancele.
    La cuenta de propinas no se ofrece en "Salidas de la caja", para no cargar el pago dos veces.
  - En la migración, los gastos del Excel viejo con concepto "propina" pasaron a propinas pagadas, y
    se tomó lo pagado como cobrado en el mismo turno.
- **Operación, venta e INA.** La operación es lo cobrado después de descuentos e invitaciones; la venta
  es operación / 1,21 y la diferencia es IVA (lo formal) + INA (lo informal). Control: IVA + INA = 21%
  de las ventas. Ejemplo: vino de 121 sin comprobante con 21 de descuento → operación 100, venta
  82,64, INA 17,36. (El subdiario de Google calcula el INA sobre las operaciones I sin descontar
  invitaciones ni errores: pendiente corregir la fórmula en el MODELO y después en cada subdiario.)
- **Errores (8-12-2026).** Cada error dice qué estuvo mal:
  - *Mesa*: había que tocar una mesa en el sistema (mesa sin cerrar, mesa de otro turno, descuento mal
    hecho). Cambia la operación real: va a la venta con IVA/INA.
  - *Cobro*: la mesa estaba bien y falló el cobro (anulaciones de posnet, cobro dividido, cobro de más
    devuelto, cierre de lote mal declarado). No es venta: va a la cuenta "Errores de Cobro".
  - Los dos explican la rendición igual; el resumen mensual los suma en "Anula. / Error" como Google.
- **Diferencias de caja en el Cuadro de Resultados (9-12-2026).** "Errores de Cobro" y "Diferencias de
  Adición" están en el rubro Ventas (niv5 "Diferencias de Caja"), no en costos ni en extraordinarios:
  son habituales y nacen en la caja. En el bloque Ventas van después de las deducciones impositivas:
  operaciones netas − IVA − INA = ventas netas de impuestos; ± errores de cobro ± diferencia de
  adición = TOTAL VENTAS NETAS. Así IVA + INA siguen siendo el 21% de las ventas netas de impuestos.
- **Contador de billetes** (20.000 a 10) y "Monedas" como importe.
- Al cerrar con diferencias (de rendición o fiscal) el sistema pregunta "¿Querés cerrar el turno así
  de todos modos?"; sí → se cierra.
- **Reabrir** un turno: solo administración o el estudio; anula su asiento.
- La cajera solo ve Ventas y el turno queda a su nombre.
- Los fondos que usa Ventas (efectivo, dólares, MP, banco, cheques) se eligen en la Configuración de
  Ventas de cada empresa; una empresa nueva arranca sin ellos y el sistema avisa al cerrar.

# PARTE 2 — REFERENCIA TÉCNICA (arquitectura, para Claude y para ir aprendiendo)

## Arquitectura
| Capa | Tecnología | Dónde vive |
|---|---|---|
| Frontend | React | repo `cbcfront`, Vercel |
| Backend | FastAPI (Python) | repo `cbcapi`, Render |
| Base de datos | PostgreSQL | Neon |

- `main.py` se edita pegando directo en GitHub. Archivos `.js`/`.jsx` se reemplazan completos. SQL se corre a mano en Neon.
- Para bajar TODO un repo de una vez: botón verde "Code" → "Download ZIP".
- Render no siempre redeploya solo. Vercel sí, pero el navegador cachea fuerte (Ctrl+Shift+R antes de asumir un bug).
- Números: separador de miles + 1 decimal, siempre, en todo el sistema.
- **Regla nueva de hoy:** ninguna pantalla nueva debería sumar una librería npm que no se confirmó
  que ya esté instalada en el proyecto real — un `import` de algo no instalado rompe el build
  entero en Vercel, y el síntoma es confuso (la pantalla nueva no aparece, todo lo demás sigue
  andando con la versión vieja cacheada). Preferir siempre `div`s/CSS puro para gráficos simples,
  salvo que se confirme antes que la librería ya está en `package.json`.

## Mapa de archivos del frontend (`cbcfront/src`)
| Archivo | Qué es |
|---|---|
| `App.js` | Layout, navegación, bloqueo de pantallas si falta configuración |
| `Inicio.js` | Pantalla de bienvenida |
| `Dashboard.js` | **Nuevo (19-8-2026).** Panorama visual, fondo oscuro, arranca con Cuadro de Resultados |
| `Configuracion.jsx` | Datos de empresa, convenio, corte, checklist |
| `RRHH.jsx` | Empleados, Escala Convenio, Sueldos por Categoría, Liquidaciones, Conceptos de Liquidación |
| `Balance.js` | Cuadro de Resultados + Situación Patrimonial + Saldos Iniciales + Cheques de Apertura + Mayor por Fondo + Mayor por Cuenta |
| `Titulares.jsx` | Alta/edición/eliminación de Proveedores y clientes — pantalla completa, única fuente (ya no hay una copia reducida en ningún otro lado) |
| `PlanCuentas.js` | Asignar un Fondo a cada cuenta del Plan de Cuentas |
| `Fondos.js` | Alta/edición de Fondos (caja/banco) |
| `CargarMovimiento.js` | "Cargar Comprobante" — factura simple, para titulares sin cuenta corriente |
| `CuentaCorriente.js` | Deuda por Titular, carga de facturas con percepciones, Registrar Pago (TD/ECheq/Parcial), Saldo a fecha |
| `GestionSaldos.js` | Vista de consulta de operaciones (solo lectura) |
| `Tesoreria.js` | Movimientos de caja/banco, transferencias, confirmar vencimientos |
| `Admin.js` | Gestión del Plan de Cuentas (con filtros por los 6 niveles), Tipos de Comprobante (con Exige IVA / Es Nota de Crédito / Admite Negativos), Cheques Pendientes, Manual. Ya NO tiene pestaña de Titulares (era una copia redundante e inferior a la pantalla propia). |
| `CargaMasiva.js` | Carga masiva de facturas/movimientos pegados desde Excel — `normalizarImporte` corregida (ver Parte 2, bugs de hoy) |
| `MayorPorFondo.js` | Archivo original (ahora también incluido dentro de `Balance.js`) |
| `CircuitoF.js` | **De Tomy — no tocar sin que él lo pida.** |
| `CargaAutomatica.js` | **De Tomy — no tocar sin que él lo pida.** Lectura automática de facturas. |

## Niveles del Plan de Cuentas
- **Nivel 1**: 3 valores en todo el sistema — "Resultados", "Patrimonial", "Movimiento".
- **Nivel 2**: dentro de Resultados → Ventas, Deducciones Variables, Gastos. Dentro de Patrimonial → Activo, Pasivo, Patrimonio. Dentro de Movimiento → Mov. Fondos.
- **Nivel 3, 4, 5**: subdivisiones cada vez más finas.
- **Nivel 6**: la cuenta puntual, la hoja final del árbol — coincide siempre con el campo `nombre` (confirmado por SQL, 197 de 201 cuentas exactas, las otras 4 eran inconsistencias de tipeo ya corregidas). No cumple ninguna función propia distinta del nombre — se mantiene por si algún día se usa para diferenciar de verdad.

## Admin → Plan de Cuentas: filtros por los 6 niveles (19-8-2026)
Fila de 6 desplegables (Nivel 1 a 6), en cascada — cada uno solo muestra las opciones que existen
dentro de lo ya elegido arriba. Ancho fijo (150px cada uno) con scroll horizontal si hace falta,
para que nunca se rompa el ancho general de la pantalla (ver bug de `minWidth: 0` en Parte 2 más
abajo).

## Detalles técnicos de Liquidaciones
- Jornada completa = 192 horas mensuales. Todo prorratea linealmente salvo Obra Social (excepción explicada en Parte 1).
- `conceptos_liquidacion.calculo`: `MANUAL` / `AUTOMATICO` (% del básico) / `AUTOMATICO_BRUTO` (% del Bruto, segunda pasada — los 5 Aportes). Campo `activo` prende/apaga sin tocar código.
- `liquidaciones.es_borrador`: `true` = "Guardar Cambios" (sin bloqueos). `false` = "Liquidar" (cierra el mes). No puede volver a `true` por accidente una vez `false`.
- Suma No Remunerativa: de Escala Convenio, prorrateada, se suma al Neto después de Aportes (no infla Bruto ni la base de Aportes).

## Detalles técnicos de Balance
- **Una sola fuente de verdad: `asiento_lineas`.** El Balance lee un único endpoint,
  `/balance_unificado?mes=X&anio=Y` (o `fecha_desde`/`fecha_hasta` para rangos largos), que suma
  `debe - haber` de `asiento_lineas` (uniendo con `asientos` para descartar los anulados),
  agrupado por `id_cuenta` (no por nombre de texto).
- Devuelve, por cada cuenta: `periodo` (movimiento solo de ese mes — Resultados) y `acumulado`
  (saldo de siempre hasta el fin de ese mes — Patrimonial).
- **`EstadoUnificado`** es el componente genérico que arma la tabla jerárquica, ordenando por los
  números reales de Nivel 2/3/4/5 (no alfabético, no hardcodeado).
- **Signo de PN Origen:** se muestran invertidas (`-1 * acumulado`) porque son cuentas "espejo".
- **PN Efecto = Activo + Pasivo. PN Causa = PN Origen (invertido) + Resultado Acumulado (invertido).**
- **"Diagnosticar diferencia"** (visible solo si la ecuación no cierra) corre 4 chequeos
  automáticos (asientos no balanceados, cuentas puente sin cerrar, cuentas huérfanas) — evita
  tener que correr SQL a mano cada vez.

## El mecanismo de `asientos` y `asiento_lineas`
- **`asientos`**: cabecera (id, tipo_origen, descripción, `fecha` real, `anulado`).
- **`asiento_lineas`**: el detalle real de débito/crédito (`cuenta_patrimonial` texto, `id_cuenta`
  numérico, `debe`, `haber`) — desde la migración a ID (6-8-2026) cada línea nueva guarda ambos.
- Anular = `PUT /asientos/{id}/anular`. Revertir todo = `PUT /asientos/{id}/revertir_todo` (ejecuta
  `reversion_acciones`, ver regla obligatoria en Parte 3).

## Tipos de Comprobante — 3 columnas de configuración (nuevo, 19-8-2026)
Tabla `tipos_comprobante`, gestionable 100% desde Admin, sin tocar código:
- **`exige_iva`** (bool): obligación fiscal real de discriminar IVA (Factura/ND/NC A, Tique
  Factura A). Si está tildado y el IVA queda en $0, la carga se bloquea con aviso.
- **`es_nota_credito`** (bool): invierte Debe/Haber del asiento entero (baja deuda y gasto).
- **`admite_negativos`** (bool): permite montos negativos en cualquier campo — el signo decide la
  dirección (XOR con `es_nota_credito`). Solo el tipo "Ajuste" (id 1001) lo tiene tildado hoy.
  Cualquier otro tipo con un negativo se bloquea con error claro en el backend
  (`_crear_comprobante`, `main.py`).

## Cuentas especiales por "código interno" (`_cuenta(cur, codigo)`)
Mecanismo para resolver cuentas fijas del sistema (Valores Emitidos, IVA Crédito Fiscal,
Percepciones, Saldo de Apertura, Resultado por Tenencia ME, Tarjetas Pend. Acreditación) por un
código interno estable (`plan_de_cuentas.codigo_interno`), nunca por nombre de texto ni ID fijo en
código — así renombrar la cuenta en Admin no rompe nada.
- **Si el código interno no está sembrado**, la función devuelve un texto placeholder
  (`[FALTA CONFIGURAR: CODIGO]`) en vez de romper — pero ese texto queda **sin `id_cuenta`
  asociado**, invisible para Balance, rompiendo la ecuación en silencio hasta que alguien lo nota.
  **Encontrado hoy (19-8-2026):** `PERCEPCION_IVA` y `PERCEPCION_IIBB` nunca habían sido sembradas
  — 19 líneas de asiento históricas quedaron con este placeholder. Se crearon 2 cuentas nuevas
  (`Crédito Fiscal — Percepciones de IVA/IIBB Sufridas`, clasificadas correctamente como **Activo**,
  no Pasivo como estaban las cuentas de "percepciones bancarias" viejas) con su `codigo_interno`
  correspondiente, y se corrigieron las 19 líneas rotas por SQL. **Antes de dar por sembrado
  cualquier código interno nuevo, confirmarlo con SQL** (`SELECT ... WHERE codigo_interno = 'X'`),
  no asumir.

## Bugs reales encontrados y corregidos hoy (19-8-2026) — para no repetirlos

### 1. `normalizarImporte` (CargaMasiva.js) no manejaba números de miles sin coma decimal
Un valor como `"968.269"` (novecientos sesenta y ocho mil, sin centavos, sin coma) se interpretaba
como `968.269` (novecientos sesenta y ocho **coma** dos sesenta y nueve) — mil veces menos. La
función solo convertía bien cuando había una coma presente. **Arreglada:** ahora también detecta
el patrón `\d{1,3}(\.\d{3})+` (punto de miles sin coma) y lo trata como tal. Un número real casi
nunca tiene 3+ dígitos decimales exactos sin coma, así que el patrón es seguro.

### 2. Backend no serializaba tipos de PostgreSQL al guardar `reversion_acciones`
En `registrar_pago_parcial`, cuando un pago parcial terminaba de cancelar la factura completa, se
guardaba la fila de `cashflow` (la proyección vieja) directo en `reversion_acciones` para poder
recrearla si algún día se revierte el pago — pero esa fila viene de la base con tipos Python que
`json.dumps()` no puede convertir solo (`date`, `Decimal`), rompiendo el guardado con un error real
de servidor. El frontend, al no chequear `r.ok` antes de leer la respuesta, mostraba "Error de
conexión" genérico, tapando la causa real. **Arreglado:** se normalizan los valores (`.isoformat()`
para fechas, `float()` para Decimal) antes de guardarlos.

### 3. Barrida de manejo de errores frontend (37 casos, en Admin.js/Balance.js/CuentaCorriente.js/Titulares.jsx)
Patrón repetido: leer `r.json()` sin chequear `r.ok` primero, o descartar `data.detail`/`data.error`
del backend y mostrar un mensaje genérico ("Error al guardar.", "Error de conexión.") que tapaba
la causa real. Corregido en los 37 casos encontrados — de acá en más, cualquier error real del
servidor se va a ver en pantalla tal cual, no un mensaje inútil. **Al escribir código nuevo:
siempre `if (!r.ok) { leer detail } else { leer data }`, nunca asumir que la respuesta es JSON
válido sin chequear el status primero.**

### 4. Modal atajo de Titulares (CuentaCorriente.js) era una copia reducida e incompleta
`ModalEditarTitularRapido` (un modal aparte, solo con Plazo e IVA) se abría desde los links
"Configurar ahora →" en Nueva Factura — pero le faltaban todas las cuentas adicionales (`cod1`-
`cod10`) y otros campos que sí tiene el modal real. **Arreglado:** se sacó el modal reducido, y
ahora esos links abren el `ModalTitular` real (importado de `Titulares.jsx`, el mismo que usa la
pantalla de Titulares) — una sola fuente de verdad para editar un Titular, en cualquier pantalla.

### 5. Fondo default para facturas formales sin respaldo final
Si un Titular no tenía Fondo propio Y la configuración general (`fondo_default_facturas`) tampoco
estaba cargada, la factura se creaba pero sin ningún Fondo — bloqueando 19 de 22 facturas en una
carga masiva real. El camino **informal** ya tenía un tercer nivel de respaldo ("agarrá cualquier
Efectivo activo"), el camino **formal** no. **Arreglado:** se agregó el mismo respaldo final
("cualquier Banco activo") al camino formal.

### 6. `sugerirCuentaPatrimonial` (Titulares.jsx) comparaba por nombre de texto
La sugerencia automática de cuenta patrimonial al elegir la clasificación de un Titular comparaba
contra nombres de cuenta escritos fijos en el código — si esa cuenta se renombraba, la sugerencia
quedaba rota en silencio (2 de 7 casos ya estaban rotos). **Arreglado:** ahora resuelve por **ID**
contra la lista de cuentas vigente — si la cuenta sugerida ya no existe, no sugiere nada roto,
queda vacío para elegir a mano. Además, se detectó que "Estado - Nacional - Impuestos y Tasas"
mezclaba IVA y Ganancias bajo una sola sugerencia (ambigua, un impuesto no tiene una sola cuenta
patrimonial) — se partió en dos clasificaciones separadas ("Estado - Nacional - IVA" / "Estado -
Nacional - Ganancias"), cada una con su propia cuenta.

## Bugs corregidos (3-12-2026) — pagos que se eliminan o se anulan
1. **Borrar un pago desde Tesorería dejaba la factura como PAGO/PARCIAL.** Se anulaba el asiento
   (Balance volvía a mostrar la deuda) pero quedaban las filas de `aplicaciones_pago`, de donde
   Cuenta Corriente calcula el estado. Ahora `DELETE /cashflow/{id}` ejecuta las
   `reversion_acciones` del asiento (mismo mecanismo que "Revertir todo") y además borra siempre
   lo aplicado por ese pago. Lo mismo en `anular_echeq`.
2. **Deshacer un pago completo no recreaba la Obligación Proyectada.** `registrar_pago` y
   `registrar_pago_echeq` borraban la proyección sin guardarla. Ahora guardan la fila completa
   (helper `_acciones_recrear_filas`) y al deshacer el pago se recrea. Solo vale para pagos
   cargados desde el 3-12-2026 — los anteriores no tienen la proyección guardada.
3. **Se podía borrar una factura con pagos parciales** (el bloqueo miraba solo `id_pago`). Ahora
   `DELETE /operaciones/{id}` se bloquea si tiene algo en `aplicaciones_pago`.
Además, la API ahora repite los bloqueos que ya tenía la pantalla: no deja borrar desde Tesorería
una Obligación Proyectada ni un Cheque de Apertura.
Probado contra un Postgres local con las mismas tablas: el código viejo fallaba estas pruebas, el
nuevo las pasa.

## Bug de layout — tabla ancha rompía todo el ancho de la página (19-8-2026)
Una tabla con muchas columnas (Admin → Plan de Cuentas, filtros por Nivel 1-6) hacía que **toda la
pantalla** se estirara horizontalmente, en vez de quedar con scroll propio contenido. Causa: el
contenedor principal de `App.js` (`<div style={{flex:1, ...}}>`, dentro de un flex en columna) no
tenía `minWidth: 0` — por una regla de CSS poco conocida, un item de flex **no se achica** por
debajo del tamaño de su contenido aunque tenga `overflow: auto`, salvo que se le ponga
`minWidth: 0` explícito. **Arreglado en `App.js`** — cualquier tabla ancha futura, en cualquier
pantalla, ya no puede volver a romper el layout general por este motivo.

## `id_codigo` — chequeo de unicidad
Se encontró (19-8-2026) que dos cuentas ("IVA Crédito por Gastos Bancarios" e "Iva Debito Fiscal")
compartían el mismo `id_codigo` — un typo del Nivel 6 numérico al cargar una de las dos.
Corregido a mano. **No hay validación automática de unicidad todavía** — si se carga una cuenta
nueva con Nivel 6 repetido dentro del mismo grupo, no hay aviso. Pendiente considerar agregar esa
validación al backend.

---

## Multi-empresa por dentro (7-12-2026)
- **Una base, una columna `empresa_id`** en cada tabla de empresa (lista en `multiempresa.py`,
  `DE_EMPRESA`). Las tablas comunes no la tienen. `titulares_empresa` guarda lo que es de cada
  empresa con un titular común (hoy, el plazo de pago).
- **El candado (Row Level Security de Postgres).** Cada consulta que llega de una pantalla corre con
  el rol `cbc_app` (sin permiso para saltarse el candado) y con `app.empresa` = la empresa elegida
  (`db.py`). Postgres solo muestra y solo deja guardar filas de esa empresa; si no hay empresa, no
  se ve nada (falla cerrado). El valor por defecto de `empresa_id` es la empresa de la conexión, así
  que los INSERT no tienen que acordarse.
- **Conexión directa a Neon** (sin "-pooler"): el pooler comparte conexiones entre clientes y el
  "esta conexión es de la empresa X" podría quedarle a otro. `db.py` lo arma solo a partir de
  `DATABASE_URL`.
- Al arrancar (`multiempresa.preparar()`, con el rol dueño) se crean/ajustan: `empresas`, el rol, las
  columnas, el candado y los "no repetir" por empresa (configuración, turnos por fecha+caja,
  ventas_config, etc.). Se puede correr muchas veces.
- **Quién y en qué empresa:** el middleware de `auth.py` lee el token y el encabezado `X-Empresa`
  (lo pone la pantalla en cada llamada, `sesion.js`), valida el acceso (tabla `accesos`) y deja el rol
  de esa empresa. Estudio: cualquier empresa. Socio: solo GET.
- Todo lo que es "no repetir" con `ON CONFLICT` lleva `empresa_id` adelante.
- **Herramientas del estudio** (`admin.py`, solo rol Estudio): `/admin/esquema` (tablas, columnas,
  candado), `/admin/foto` (por tabla: filas, sumas y una huella del contenido, para comparar antes y
  después de un cambio de estructura), `/admin/buscar` y `/admin/renombrar` (cambiar un nombre de
  cuenta o fondo en todas las tablas donde está escrito, en una sola operación), `/admin/disparadores`.
- Un error inesperado del servidor ahora responde con su detalle (antes cortaba la conexión y la
  pantalla solo veía "Failed to fetch").

## Entorno de prueba (borrado el 8-12-2026)
- Se usó para el multi-empresa y se borró (rama de Neon y servicio de Render): mientras el CBC no
  tenga usuarios reales se trabaja directo sobre el real. Se rearma cuando haya gente cargando.
- Cómo se arma: Neon → rama nueva desde production; Render → servicio nuevo desde la rama `prueba`
  del repo con su `DATABASE_URL`; Vercel muestra la vista previa de esa rama (las pantallas detectan
  "git-prueba" en la dirección, usan el servidor de prueba y muestran una franja roja).
- Cada cambio llega al real con un pull request a `main` que confirma Emi en GitHub.
- Antes de un cambio de estructura en el real: rama de respaldo en Neon (hay una:
  **respaldo-antes-multiempresa**, 7-12-2026) y `/admin/foto` antes y después.
- Claves: cada rama de Neon tiene las suyas; nunca se pegan en el chat ni en capturas.

# PARTE 2.5 — CÓMO ARMA EMI EL BALANCE HOY (CBC viejo en Excel) — base para el CBC nuevo
Relevado el 3/4-12-2026 sobre los archivos reales de Entre Vías S.A. (Tavlon), CUIT 30-71799819-3:
`CBC_2S_2026_Tavlon1.xlsm` (CBC viejo, en uso) y `11_2026_Entrevias_Balance_.xlsm` (balance a oct-2026).
El ejercicio de Tavlon va de noviembre a octubre (abrió en nov-2025; antes hubo una etapa de Obra).

## Las 4 fuentes del balance
| Fuente | Qué aporta | Cómo entra hoy |
|---|---|---|
| CBC viejo — hoja Caja-Banco | movimientos de contado (no fueron a Cta Cte) | lotes por familia |
| CBC viejo — hoja CtasCtes | compras, pagos y saldos con proveedores | lotes por familia |
| Subdiario de ventas (Google Sheets, hoja Balances) | ventas F/I, IVA, INA, invitaciones, errores de adición, tarjetas/MP pendientes, deudores, señas | asiento de ventas |
| Archivo de liquidación de sueldos (aparte) | sueldos y cargas | asiento de sueldos |
El CBC viejo NO sirve para ventas: solo tiene el efectivo rendido. Único cruce CBC ↔ subdiario: el efectivo por ventas que
entró al CBC ("Ingre. x Vtas.") tiene que coincidir con el rendido en efectivo del subdiario.

## El método: "imputaciones directas" por lotes (partida doble a mano)
- Lote de contado: en Caja-Banco filtra el mes, deja solo lo que NO fue a Cta Cte, filtra la familia (col. W = sub-rubro,
  ej. Gastos Bancarios), toma el subtotal y lo carga en la hoja Ingresos-Egresos del balance (mueve el fondo en Patrimonio
  Detallado). La ecuación se descuadra ("bajó el banco, ¿por qué?") y la cierra cargando lo mismo en el Cuadro de Resultados.
- Lote de Cta Cte, por familia (ej. Alimentos): en CtasCtes filtra col. K (total del mes) y col. L (titulares de la familia).
  Asiento: Debe Costo de Alimentos (subtotal) + IVA Crédito Fiscal + Percepciones / Haber fondos por los pagos (efectivo,
  banco, valores emitidos) / Haber "Proveedores de Alimentos a Pagar" = compras − pagos. Si todo está bien, la ecuación da 0.
- La ecuación de control vive en `_Patrimonio Detallado`, fila 370 ("ECUACIÓN CONTABLE EN CERO") = PN según balance
  (aportes + resultados acumulados − distribuciones) − (Activos + Pasivos). Oct-2026 da −$11.400 ≈ 0.
- Sin diferencia de inventario por ahora.

## Conceptos del CBC viejo y cómo quedan en el nuevo
- Caja-Banco col. AM "¿es formal?" (1 sí / 2 no): si es formal obliga a ir a Cta Cte. Col. AN: informal pero con saldo
  (no contado, ej. Hielos Cubetto) también va a su Cta Cte. Col. AO: "¿lo cargaste en Cta Cte?" — control contra mentirle
  al sistema (cartel en Y16; hoja "Controles de Registro" compara pagos por caja vs por cta cte, mes por mes y por fondo).
  → En el CBC nuevo AM y AN ya están en la Regla de Oro (genera_cc / informal con saldo). AO desaparece: el pago se carga
  una sola vez desde Cuenta Corriente y genera solo el movimiento de Tesorería.
- Cuentas corrientes COLECTIVAS (Varios Alimentos / Varios Bebidas / Varios Varios) para facturas formales pagadas de contado
  a titulares eventuales: existían para tener todas las facturas para la DDJJ de IVA. Decisión (Emi, 4-12-2026): NO se
  traen al CBC nuevo — "otro mundo": Mis Comprobantes de ARCA, carga por imagen (FacturIA). Falta en el nuevo una
  "factura de contado" (factura + pago en un paso).
- Banco f / Banco i: solo nombres viejos de dos bancos posibles (muchos usan Banco i para Mercado Pago). Sin significado contable.
- INA = Ingresos No Asignados (resuelto, era pregunta abierta): el IVA cobrado en ventas sin tique que no se deposita.
  No es venta (la venta es la misma con o sin tique): se resta arriba junto al IVA (Deducciones Impositivas) y vuelve a
  sumar abajo como línea propia entre Resultado Bruto y Otros Ingresos. Ejemplo del vino de $121.
- Equivalente en el CBC nuevo del lote de Cta Cte: cada titular tiene cuenta de pasivo (su "familia", ej. Proveedores de
  Alimentos) y cuenta de gasto por defecto. Control a construir: suma de saldos de Cta Cte de los titulares de una familia
  = saldo de esa cuenta de pasivo en Balance.
- Los calendarios de tarjetas de la hoja Libros y los vínculos externos viejos del balance (Dominga, Moshi, etc.) son basura.

## Hallazgos sobre los archivos de Tavlon (para que Emi revise)
- Error en `_Sintesis del Ejercicio`, cuadro "4- Evolución del PN": aportes de dic-2025 tipeados (V165 = 21.300.000) cuando
  según Patrimonio Detallado fueron 26.775.xxx (falta el aporte de Pili/Santi de 5,476M). Por eso el Extracto Mensual
  muestra PN anterior −183,47M en vez de −177,995M. Arreglo: fórmula como O165 (variación de fila 316 de Patrimonio).
  AJ165 y AQ165 también están tipeados (hoy coinciden).
- La caja en pesos da muy negativa en el CBC (≈ −117M): según Tesorería faltan registrar aportes de capital.
- La razón social es Entre Vías S.A. (no SRL).

# PARTE 3 — PENDIENTES (lista viva, actualizar seguido)

## LISTA ÚNICA DE PENDIENTES (19-12-2026)
> Regla: **todo pendiente se anota acá**, en una línea, con la sección donde está el detalle. Cuando se resuelve, se borra de la lista (el detalle queda en su sección). Si un pendiente aparece en otra parte del manual y no está acá, se suma acá.

**Parte diario, proyección y subdiarios previos**
- Macarons: completar el año 2026 en el subdiario previo (falta enero a agosto; septiembre y octubre cargados el 19-12-2026 desde "Macarons Subdiario anual 2026_OK (2).xlsx", verificado caja por caja: brutas 764.855.300).
- Cargar los feriados de 2027 (Configuración → 5. Tarjetas) antes de enero: sin ellos la proyección no los ve.
- Pantalla "Proyección: parámetros y desvíos" (solo lectura), primero la maqueta. Incluye la foto diaria de la proyección para medir el error. (Proyección de ventas y patrones del sector)
- Configuración propia de cada empresa: fechas en que no abre y fechas propias. (Proyección de ventas y patrones del sector)
- Comparativa del parte diario: maqueta aprobada, falta subirla con la leyenda nueva de proyectadas.
- Esmeralda: falta el mail de administración de Fernando para compartir el previo; mensaje del cierre para la cajera; Emi revisa en su Excel el 9/12 Noche (brutas y diferencia no cierran).
- Avisos: que los socios toquen "Activar" (texto estándar 2); propuesta sin aprobar: que tocar un aviso abra ese día y turno. (Avisos en el teléfono del socio)
- Subdiarios de Google: corregir la fórmula del INA (sobre la operación después de invitaciones y errores de mesa) y separar errores en mesa y cobro; primero el MODELO. (Pendientes de ventas)

**Tarjetas y balance de Tavlon**
- Comparar las tres cosas en diciembre 2025: balance de Emi, balance del CBC nuevo y tabla de tarjetas (Emi cuenta el suyo). (Tarjetas: diciembre 2025 terminado)
- Enero a noviembre 2026: los asientos desde Payway están aplicados pero sin controlar contra la planilla; no tocar sin pedido. (Tarjetas: diciembre 2025 terminado)
- QR en los asientos de los turnos; fijar hasta qué fecha está revisada la tabla de tarjetas; confirmar el QR de 11.320 del 22/12. (Pendientes anotados el 18-12-2026)
- Separar en el cierre de turno tarjetas de QR; foto del cierre del posnet de Tavlon con QR; posibles duplicados sin concepto del 23, 27 y 28/12/2025. (Fórmulas §1, Cobros por QR)
- Lo cobrado con otras terminales (no Payway) hoy va con las condiciones de Payway. (Parte 1, cierre de turno)
- Propinas no pagadas en la noche: que la proyección muestre esa salida; la proyección de Tesorería todavía no toma la planilla de tarjetas. (Fórmulas §1)
- Comparación con el balance de Emi, lo que sigue en la lista: no habituales (dic-25, feb, mar, may, ago, sep-26), INA feb/mar-26, IVA/INA según ARCA (faltan archivos), Ingresos Brutos, comisiones de tarjetas, sueldos (imputación y aguinaldo jun-26), cursos de manipulación, gastos bancarios dic/ene, clasificación dentro de mercadería. (Comparación CBC nuevo vs balance de Emi)
- Regenerar los asientos de turnos con el cálculo nuevo en los meses que faltan (solo se aplicó a nov-25). (Asientos de turnos migrados)
- IVA según ARCA: pantalla para subir el Excel de Mis comprobantes; cargar pagos de IVA e IIBB; charlar el tratamiento de invitaciones y errores respecto de lo facturado e informal. (Pendiente importante — IVA de ventas según ARCA)
- Dólares: definir con Emi USD 40 "Definir Cuenta" (24/02/26), Shopify USD 20 (04/03/26), DJ USD 400 y redes USD 80 (el pago tiene que cancelar la factura). (Movimientos en dólares)

**Charlar con Emi** (antes "Pendiente de charlar")
- Emi revisa cómo quedó Configuración (5. Tarjetas y renumeración).
- Devengamiento de cuentas mensuales no pagadas ni facturadas.
- Columnas F / E / I (y una cuarta) de Patrimonio Detallado (DA:DD).
- Valuación de dólares al cierre y diferencia por tenencia.
- Tarjetas Payway / Getnet: cobrado en el mes vs acreditado.
- Cómo entra el archivo de sueldos al balance (módulo de sueldos: tema grande; "Liquidar" hoy no devenga nada). (Parte 1, Sueldos; Prioridad 2)
- Correspondencia entre las 282 cuentas del CBC viejo y las líneas del Cuadro de Resultados.
- Multi-empresa: decidir antes de cargar un segundo cliente real.
- Entrada del socio: pensado en voz alta, nada definido. (Pendiente de diseño — Entrada del socio)

**Sistema (CBC)**
- Multi-empresa: el socio no ve botones de cargar y los errores dicen el motivo; alta de fondos en la pantalla Fondos (hoy 10 slots fijos); balance comparativo entre empresas. (Pendientes multi-empresa)
- Planes de AFIP: alta de plan que arme el asiento; limpiar las proyecciones de Tesorería del 7-12-2026; revisar los resarcitorios. (Planes de AFIP)
- Cierre: provisiones marcadas como tales; aviso de proveedor con saldo a favor sin explicación; aviso de compras recurrentes que faltan en el mes. (Cómo se arma el balance)
- IVA a Pagar / Ganancias a Pagar: asiento de cierre periódico. (Pendiente de diseño — IVA a Pagar)
- Cargar el CUIT real de 8 titulares que quedaron sin CUIT. (Pendiente — Titulares con CUIT duplicado)
- Validación de Nivel 6 repetido en el plan de cuentas. (Parte 2, plan de cuentas)
- Cheques de Apertura / Vencimientos: revisar si falta algo. (Prioridad 1)
- Heredados: cod1–cod10 con doble uso; punto de venta y número separados; validación de rubro; filtros de Tesorería tipo checkbox; anexo Movimientos Agrupados; carga masiva por Excel para cliente nuevo; corrección de un mes liquidado; pago parcial con cheque; doble Enter; Circuito F y CircuitoF.js/CargaAutomatica.js con Tomy; mes de corte y Saldos Iniciales; dónde mostrar IVA Crédito Fiscal. (Otros pendientes conocidos)

## Pendientes multi-empresa (7-12-2026)
- Socio: que no le aparezcan los botones de cargar; que los errores muestren el motivo del servidor
  ("Tu usuario es de solo lectura") en vez de "Error al guardar" (cambio de pantalla → maqueta).
- Alta de fondos: pasarla de Admin a la pantalla Fondos del menú, y que esa pantalla muestre todos
  los fondos activos (hoy solo los de 10 códigos fijos).
- Comparar empresas entre sí (balance comparativo): consulta especial que mire varias empresas.

## Signo de las cuentas de ingreso en el Balance (14-12-2026)
- La pantalla de Balance muestra en positivo las cuentas de resultado con signo "HABER" en el plan de cuentas. Ventas Turno Día, Ventas Turno Noche, Diferencias de Adición, Errores de Cobro e Ina no lo tenían y las ventas se veían entre paréntesis. Se les puso "HABER" el 14-12-2026 (los asientos no cambian; el total de resultados se calcula igual). Toda cuenta de ingreso nueva tiene que crearse con signo "HABER".

## Movimientos en dólares que faltaban en la migración (15-12-2026)
- La migración del CBC viejo no trajo, desde el 01/11/2025, los movimientos del fondo "Dólar" ni los de la cuenta "Compra / Vta. De Dolares" (lado pesos). Hasta el 31/10/2025 sí estaban.
- Cargados el 15-12-2026 (40 movimientos, detalle "[CBC viejo, migración dólares]"): aportes de capital en USD de nov-25 a mar-26 (Aportes de Capital Recibidos, fondo Efectivo USD, al importe en pesos del CBC viejo, que coincide con la hoja "_Detalle Aportes x Socios"), compraventa de dólares de los dos lados (USD y pesos), Magma 07/11/2025 (Gastos Generales de Obra, USD 4.344 = 6.103.320) y "Definir Cuenta" 11/11/2025 (USD 1.700 = 2.431.000). Las ventas de USD del 24/02, 02/03 y 20/03/2026 venían sin pesos en el renglón en dólares: se valuaron a 1.400, la cotización de su contrapartida en pesos.
- 02/07/2026 (definido con Emi): compra de USD 800 con 1.212.000 pesos (Compraventa de Dólares, los dos lados) y pago con esos USD 800 de las 4 facturas devengadas de "Alquiler Oficina" (marzo a junio, 305.000 c/u): cancela 1.220.000 de deuda, el fondo sale a 1.212.000 y la diferencia (8.000) va a Resultado por Tenencia. Arreglado ese día un error del pago en USD (/registrar_pago restaba Decimal menos float).
- Pendientes de definir con Emi: 24/02/2026 "Definir Cuenta" USD 40 y 04/03/2026 Shopify USD 20 (sin cotización); 30/10/2026 DJ USD 400 (616.000) y 11/11/2026 redes USD 80 (123.200), que en el CBC nuevo ya están como facturas: el pago tiene que cancelar la deuda del titular.

## Comparación CBC nuevo vs balance de Emi — dónde quedamos (15-12-2026)
- Hecho: ventas nov-25 (iguales), propinas en asientos de nov/dic-25, dólares, liquidaciones finales, sueldos de oficina (provisorio en Sueldos), devengados del 6/12 revisados (musicalización pagada en USD, honorarios del estudio jul-26 aplicados, alquiler oficina pagado en USD, redes OK como en el balance, UTHGRA OK). Honorarios Chef y Asesores quedan en gastos operativos (Emi prefiere una sola cuenta).
- Cuenta "Prestamos" del CBC viejo (no migrada), definido con Emi 15-12-2026: no fueron préstamos (fondos de Mecha devueltos el mismo día). Cargados: 30/04/2026 Garcia Castellanos Ines 1.296.000 en Honorarios Gestores Extraord. (equivalente a "Honorarios jurídicos y Gestorías Extraordinarias" del balance); 30/04/2026 Joaco3D 987.500 en Repar. y Mant. Habituales; 31/12/2025 devolución Kitchenaid 71.812 en Equipamiento Gastronómico Extraordinario.
- Siguen en la lista: resto de no habituales (dic-25, feb, mar, may, ago, sep-26), INA feb/mar-26 del balance, IVA/INA según ARCA (faltan archivos), Ingresos Brutos, comisiones de tarjetas, sueldos (mes de imputación y aguinaldo jun-26), cursos de manipulación, gastos bancarios dic/ene, clasificación dentro de mercadería.

## Liquidaciones finales que faltaban en la migración (15-12-2026)
- La migración tampoco trajo, desde nov-2025, la cuenta del CBC viejo "Liquidaciones Finales / Preavisos e Indemnizaciones" (Emi les da tratamiento directo: no pasan por el archivo de sueldos) ni "Liquid Sueldo Perso. Adminis.".
- Cargadas el 15-12-2026 las 15 liquidaciones finales (14.276.344, cuenta "Liquidaciones Finales" en Operaciones Extraordinarias, con su fecha y fondo del CBC viejo; detalle "[CBC viejo f.N]").
- Sueldos de oficina (05/08/2026 1.076.100 julio; 01/10/2026 999.390 septiembre): cargados provisoriamente en Sueldos (Emi); no hay cuenta de sueldos administrativos. El módulo de sueldos queda pendiente (tema grande).

## Asientos de turnos migrados con el cálculo viejo (14-12-2026)
- Los turnos migrados el 6-12-2026 se contabilizaron antes del criterio de propinas del 8-12 (propinas por canal aparte, fuera de la venta): en esos asientos las propinas cobradas con tarjeta estaban restando de la venta y de Tarjetas Pendientes. POST /ventas/regenerar_asientos?desde&hasta[&aplicar=true] rehace las líneas de cada asiento con el cálculo actual (y el devengamiento de aranceles), en el mismo asiento, sin tocar fondos (si cambiaría un fondo, saltea el turno y lo informa). Sin aplicar=true solo muestra lo que cambiaría.
- Aplicado a noviembre 2025 (6 de 12 turnos): Ventas Turno Día +281.074,38, Ina +59.025,62, Tarjetas Pendientes +340.100 (las propinas). Ventas netas nov-25 = 13.860.413,23 (+ 3.397 de diferencias de caja = 13.863.810, igual al balance de Emi). Falta aplicarlo al resto de los meses.

## Pendiente importante — IVA de ventas según ARCA (Emi, 14-12-2026)
- Hoy el CBC calcula IVA e INA con lo que declara la cajera como facturado (Fact. B + A + NC + anulaciones). El balance de Emi toma lo facturado de ARCA ("Mis comprobantes emitidos", Facturas menos Notas de crédito), que es lo que va a la DDJJ de IVA.
- Caso noviembre 2025 (Tavlon): ARCA 11.160.601,49 (83 Facturas B, PV 3, nros. 4 a 86 sin saltos, sin NC) contra 11.962.100 declarados por las cajeras (801.498,51 de más). Coinciden 18, 19, 27 y 29; corrimientos de fecha que se compensan (25/26 por 207.000; 23, 24 y 28); el 20, 21 y 22 se declararon como facturados 496.500, 339.500 y 359.500 que no están en ARCA. El 15/11 hay una Factura B de 1.000 (era una venta real, no una prueba del posnet: la cajera no la cargó como venta y quedó como sobrante).
- **Propuesta acordada:** el asiento diario sigue saliendo de la cajera; **una vez por mes, al cierre**, el estudio sube el Excel de "Mis comprobantes emitidos" (el mismo que baja para la DDJJ). El sistema compara ARCA contra lo declarado día por día (control a la vista) y hace **un solo asiento de ajuste** que pasa la diferencia entre IVA e INA: el total de ventas no cambia, solo el reparto, y el IVA del balance queda igual al de la DDJJ. **Por ahora (decidido 14-12-2026): se sube el archivo.** Para más adelante: traerlo directo de ARCA por servicio web con un **certificado digital propio del estudio**; cada cliente, desde su clave fiscal, le delega al estudio el servicio de facturación electrónica en el "Administrador de relaciones" (una vez, revocable). Así el CBC consulta los comprobantes emitidos de cada empresa sin claves fiscales de nadie (no se guardan claves de clientes en el sistema).
- **Implementado (14-12-2026):** POST /ventas/ajuste_iva_arca {anio, mes, total_arca, iva_arca} → un asiento AJUSTE_IVA_ARCA el último día del mes (si se vuelve a correr, reemplaza el del mes). Falta la pantalla para subir el Excel. Aplicado a noviembre 2025: IVA en libros 2.076.066,93 → ARCA 1.936.963,87; ajuste 139.103,06 (Debe IVA Débito Fiscal / Haber Ina).
- Actualizado 15-12-2026: el ajuste mensual también lleva el INA a 21/121 de las operaciones netas del mes menos el IVA de ARCA (los turnos recortaban el INA a cero cuando lo declarado como facturado superaba lo operado); la diferencia, contra la venta. Aplicado a nov-25, feb-26 y mar-26 con los archivos de Mis comprobantes (feb: IVA 8.416.675,63 / INA 2.003.780; mar: IVA 7.320.722,61 / INA 1.573.985). Marzo: 172.000 de errores de cobro no son venta (criterio 12/12); Emi corrige su balance. Faltan los archivos de dic-25, ene-26 y abr a oct-26.
- **Ingresos Brutos (15-12-2026, implementado):** el ajuste mensual de ARCA devenga IIBB = neto gravado según ARCA × tasa de Configuración (Tavlon 3%): Debe "Impuesto a los Ingresos Brutos" (Otros Costos Variables) / Haber "Ingresos Brutos Devengados" (cuenta nueva, en el grupo Ingresos Brutos a Pagar). Aplicado: nov-25 276.709,13; feb-26 1.202.382,22; mar-26 1.045.817,52.
- **Bloques de IVA y de Ingresos Brutos en el Balance (Situación Patrimonial) — hecho (15-12-2026, armado directo a pedido de Emi).** Dentro de Deudas Impositivas y Previsionales, cada bloque se despliega: título ("IVA" / "Ingresos Brutos"), los componentes en orden (primero lo que aumenta el pasivo, después lo que lo disminuye) y el total con el nombre de lo que se debe ("IVA a Pagar" / "Ingresos Brutos a Pagar"); cerrado muestra directamente ese total.
  - IVA: Iva Débito Fiscal, IVA Crédito Fiscal, IVA Crédito por Gastos Bancarios, Iva Percepciones Bancarias RG 2408, Crédito Fiscal — Percepciones de IVA Sufridas, Pagos de IVA (cuenta nueva).
  - Ingresos Brutos: Ingresos Brutos Devengados, Retenciones IIBB, Percepción IIBB Caba (Bancaria), Percepcion IIBB Sircreb, Crédito Fiscal — Percepciones de IIBB Sufridas, Pagos de Ingresos Brutos (cuenta nueva).
  - Las dos cuentas "Crédito Fiscal — Percepciones … Sufridas" se pasaron de Otros Activos Corrientes a su bloque (restan lo que se debe). La cuenta suelta "IVA a Pagar" (sin movimientos) quedó inactiva, porque el total del bloque ya se llama así.
  - Falta: IIBB devengado solo existe en los meses con ajuste ARCA (nov-25, feb-26, mar-26); los pagos de IVA e IIBB todavía no están cargados en esas cuentas.
- (Antes) Pendiente también: el CBC nuevo no devenga Ingresos Brutos sobre las ventas (Emi lo devenga sobre lo facturado neto: noviembre 2025 276.709,13 = 3% × 9.223.637,60).
- Pendiente de charlar: tratamiento de las invitaciones/descuentos y errores respecto de lo facturado e informal (hoy el CBC le carga las invitaciones enteras a lo informal).

## Pendientes de ventas (8-12-2026)
- Subdiarios de Google: corregir la fórmula del INA (que se calcule sobre la operación después de
  invitaciones y errores de mesa, sin los errores de cobro). Primero en el MODELO, Emi lo revisa, y
  después igual en Tavlon, La Bicha, CHUI, Obrador, Macarons y Bien de Bien.
- Subdiarios de Google: separar los errores en "mesa" y "cobro", igual que el CBC.
- Conciliación de tarjetas: la propina cobrada tiene que cancelar "Propinas Cobradas Pend." cuando
  el banco la liquida (Payway / Getnet la muestran aparte de las operaciones).
- IIBB (17-12-2026, decidido con Emi): se devenga en el asiento de la venta, con la tasa de
  Configuración › Ventas (Tavlon 3%, CABA) sobre lo facturado neto de IVA. El ajuste mensual con ARCA pasa
  a registrar solo la diferencia. **Ojo:** el 99% de las ventas nacen en un cierre de turno, pero no todas.
  **HECHO (17-12-2026):** cada cierre de turno devenga IIBB = formal × 100/121 × tasa (Debe "Impuesto a los
  Ingresos Brutos" / Haber "Ingresos Brutos Devengados", par balanceado: no mueve la diferencia de adición).
  El ajuste mensual con ARCA devenga solo la diferencia (neto ARCA × tasa − lo ya devengado en los turnos).
  Los turnos ya contabilizados se rehacen con `/ventas/regenerar_asientos`; después hay que volver a correr
  el ajuste ARCA de los meses que ya lo tenían (nov-25, feb-26, mar-26) para que no cuente doble.
  **Aplicado (17-12-2026)** a todos los turnos desde nov-25 (solo cambió el par de IIBB, ninguna otra cuenta
  ni fondo) y rehecho el ajuste ARCA de nov-25, feb-26 y mar-26 con los mismos archivos: IVA e INA sin cambio;
  el ajuste ahora lleva solo la diferencia (nov −19.871,87; feb −19.132,83), así el IIBB del mes sigue siendo el
  de ARCA. En los meses sin archivo de ARCA queda el IIBB de los turnos (sobre lo declarado por las cajeras).
  Balance: "Ingresos Brutos Devengados" es el primer renglón de Ingresos Brutos a Pagar (luego Retenciones,
  Percepciones, Pagos → Total Ingresos Brutos a Pagar); igual en Iva a Pagar con "Iva Debito Fiscal".
  **Pendiente de ver:** ventas fuera del cierre de turno (p. ej. un cliente llama por teléfono, pide
  mercadería, se la llevan y la factura se emite después desde la web de ARCA). Esa venta también tiene que
  devengar su IIBB al registrarse; definir por dónde entra y cómo se evita contarla dos veces.
- HECHO (14-12-2026): el cierre de turno muestra arriba, a la izquierda del control de rendición, el
  contador en vivo **"Total rendido"** (posnet y apps + efectivo + salidas de caja + propinas pagadas +
  deudores ± señas; la seña cobrada o un ingreso lo bajan). Rendido − operaciones a rendir = Sobran/Faltan.
- CAMBIO DE PREMISA (14-12-2026, definido junto con Emi): antes "Total rendido" sumaba todo lo que
  justifica la cajera (cobros + salidas de caja + deudores ± señas) contra las operaciones netas, y el
  cartel decía Sobran/Faltan. Ahora cada cosa va de su lado, con tres contadores en vivo:
  **Total a rendir** = operaciones netas − deudores por ventas − egresos + ingresos − propinas pagadas ± señas;
  **Total rendido** = posnet y apps + efectivo en pesos + dólares;
  **Diferencia de adición** = rendido − a rendir, con un guiño: "✓ dentro del margen" (margen configurado)
  o "fuera del margen". Se quitó el cartel de rendición; queda solo el fiscal. Igual en Google y en el CBC.
- HECHO (14-12-2026): en el cierre de turno, sin el nombre de la cajera no se puede cargar nada (todo
  queda apagado con el aviso "Elegí tu nombre para empezar"); el nombre se elige de la lista de
  adicionistas (Configuración en el CBC / hoja Inicio en Google), no se escribe a mano. El cajero que
  entra con su usuario del CBC ya tiene el nombre puesto.
- CAMBIO DE PREMISA (14-12-2026, definido junto con Emi): antes cada cajera tenía su usuario y clave y
  el nombre quedaba fijo; ahora el CBC usa un usuario por caja (rol Cajera, sin nombre: "Caja
  compartida"), siempre abierto en la PC de la caja, y la cajera elige su nombre de la lista al cerrar,
  como en los POS (Fudo, Maxirest). No se le pide a ningún trabajador un mail personal. Un usuario de
  cajera con nombre asignado sigue funcionando (nombre fijo). Posible mejora futura: PIN de 4 números.
- HECHO (14-12-2026): el bloque "Salidas de la caja" pasó a "Egresos e ingresos de caja": cada renglón
  tiene un selector Egreso / Ingreso y el importe se carga siempre en positivo; el sistema pone el signo
  (egreso = sale de la caja, ingreso = entra plata que no es venta, p. ej. una devolución de un proveedor). En el
  subdiario de Google se escribe en Anexos G con su signo (negativo sale, positivo entra), como lo
  espera la Caja (I. VTA. EF = $RINDE − GASTOS). Los turnos migrados con ingresos se ven como "Ingreso".
- Cierre de turno en Google (paso previo al CBC, 14-12-2026): la pantalla del CBC corre dentro de cada
  "Subdiario Ventas [cliente] previo" (Apps Script vinculado: CierreTurno.gs + Index.html, que carga
  cbcfront/public/subdiario/cierre-turno.js) y escribe en Caja/Anexos + hoja oculta "Cierres".
  Piloto: La Bicha. Lo que se cambie en Ventas.jsx hay que recompilarlo en cierre-turno.js.
- Íconos (15-12-2026): cada acceso tiene su versión del logo del estudio, en cbcfront/public/iconos/:
  cierre de turno = 6 negro con círculo gris (cajeros); parte diario = 6 azul con relieve (socios,
  celular); CBC web = 6 original azul sobre blanco. Redondos y con fondo transparente, para que la
  pantalla de apertura del celular no muestre un cuadrado blanco; los "maskable" y "apple" van llenos
  porque el teléfono les pone su propia forma. El cierre lo toma con setFaviconUrl en doGet.
- Parte diario, instalar en el teléfono (15-12-2026): el socio solo toca el link del WhatsApp. Si no lo tiene
  instalado, arriba aparece una franja "Tené el Parte Diario en tu teléfono · Instalar" (Android: abre el cartel de
  Chrome con el logo; iPhone: dice que toque Compartir → Agregar a inicio). Instalado, no aparece más.
- Cierre de turno en Google: la app web se ejecuta como estudioseis.6 ("Ejecutar como: Yo"), por eso la
  hoja Caja de los previos está toda protegida y la pantalla igual escribe. Correcciones: con "Reabrir
  turno" (15-12-2026).
- Anular turno (15-12-2026): botón "Anular turno (estudio / administración)" en un turno en borrador (o reabierto).
  Pide motivo, borra la fila de la Caja, sus renglones de Anexos y el registro de Cierres, y deja constancia en la
  hoja oculta "Anulaciones" (motivo, usuario, fecha y los datos del turno). En el CBC: POST /ventas/turnos/{id}/anular,
  que anula el asiento si estaba cerrado y guarda el turno en turnos_caja_anulados antes de borrarlo.

## Criterio de diseño: guardado explícito, no automático
Ningún campo editable debería guardar solo al perder el foco (`onBlur`) — regla: **solo Enter
guarda**; perder el foco sin Enter **cancela** (no guarda nada).

## MAPA — Registros patrimoniales vs no patrimoniales (base para saber qué necesita asiento)
**Principio:** un asiento se registra cuando cambia un Activo o un Pasivo.

**No patrimoniales (nunca generan asiento):** Titulares, Plan de Cuentas (alta), Fondos (alta),
Configuración, Empleados (alta), catálogos.

**Patrimoniales (tienen que generar asiento):**
| Pantalla de origen | Registro / Acción | ¿Genera asiento hoy? | ¿Eliminar revierte? |
|---|---|---|---|
| Balance | Saldo Inicial | ✅ | ✅ |
| Balance | Cheque de Apertura — crear | ✅ | ✅ |
| Cuenta Corriente | Carga de factura (Factura/NC/Ajuste) | ✅ | ✅ |
| Cuenta Corriente | Registrar Pago (TD/ECheq/Parcial) | ✅ | ✅ |
| Tesorería | Movimiento Manual / Transferencia | ✅ | ✅ |
| Tesorería | Confirmar débito (Cheque Apertura / ECheq) | ✅ | ✅ |
| Tesorería | Anular ECheq | ✅ | ✅ |
| R.R.H.H. | Liquidar sueldos | ❌ No conectado | — |
| R.R.H.H. | Pagar a un empleado | ❌ Ni existe | — |
| Circuito F (de Tomy) | Facturación automática | ⚠️ Sin revisar | ⚠️ Sin revisar |

## REGLA OBLIGATORIA — Nunca identificar una línea de asiento por nombre de cuenta
Siempre por `id_asiento` conocido, nunca `WHERE cuenta_patrimonial = X`. Reconfirmado hoy — el
mismo tipo de error (usar `WHERE id_asiento = X` sin filtrar además por línea puntual) rompió por
un momento el asiento 1671 al corregirlo — se arregló, pero sirve de recordatorio: **al corregir
una sola línea de un asiento con 2+ líneas, filtrar también por algo que identifique esa línea
específica (su propio `id`), no solo por `id_asiento`.**

## REGLA OBLIGATORIA — Todo asiento nuevo tiene que declarar cómo se revierte
Cualquier función que cree un asiento tiene que llamar a `_set_reversion(cur, id_asiento, [...])`
antes de terminar. **Si esas acciones incluyen guardar una fila completa de la base (para poder
recrearla), hay que normalizar sus tipos (fechas, Decimal) antes de guardarlas** — ver bug #2 de
hoy en Parte 2.

## Prioridad 1 — Terminar de conectar `asientos`/`asiento_lineas`
- [x] Revisar TODOS los endpoints de eliminar por el mismo agujero que tenía `eliminar_operacion`
  — revisados (3-12-2026): todos anulan su asiento. Aparecieron 3 agujeros en los PAGOS, ya
  corregidos (ver "Bugs corregidos 3-12-2026" en Parte 2).
- [ ] Cheques de Apertura / Vencimientos-confirmar — revisar si falta algo.

## Prioridad 2 — Liquidaciones ↔ Balance (diseño ya cerrado, falta construir)
Sin cambios respecto a lo ya documentado — "Liquidar" tiene que devengar el gasto y generar
"Sueldos a Pagar", con saldo pendiente por empleado (mismo mecanismo que Titulares).

## Pendiente de diseño — IVA a Pagar / Ganancias a Pagar no se calculan solas (nuevo, 19-8-2026)
Se crearon las cuentas "IVA a Pagar" (id 230) y "Ganancias a Pagar" (id 232) como **contenedores
vacíos** — el sistema **no calcula sola** la suma neta (Débito Fiscal − Crédito Fiscal −
Retenciones − Percepciones, y su equivalente para Ganancias) ni la vuelca ahí automáticamente al
cargar comprobantes. Falta diseñar un **asiento de cierre periódico** (mensual, al momento de
liquidar el impuesto) que compense las cuentas de crédito/débito existentes y mueva el neto real a
estas dos cuentas nuevas. Hasta que ese asiento exista, van a quedar siempre en $0.

## Pendiente — Titulares con CUIT duplicado, sin CUIT real cargado (nuevo, 19-8-2026)
Se les borró el CUIT (para no bloquear futuras cargas) a 8 Titulares que compartían CUIT con
nombres distintos: Chirico / Nivel 7 Design / SBG SA, y MACARONS S.R.L. / EL HERALDO / Librum /
TURBOBLENDE / Macarons SRL. **Pendiente:** cargar el CUIT real de cada uno — hoy quedaron sin CUIT
(ninguno tiene uso todavía, así que no hay urgencia ni riesgo).

## Pendiente — Rubro "IVA a Pagar" en Nivel 5, revisar si necesita ajustes
Se confirmó que "IVA a Pagar" ya existe como agrupador de Nivel 5, con 4 cuentas puntuales
adentro (IVA Crédito Fiscal, Crédito por Gastos Bancarios, Débito Fiscal, Percepciones Bancarias
RG 2408) — el sistema de 5 niveles ya resuelve esta agrupación sin necesitar Nivel 6. No confundir
esta agrupación de Nivel 5 con las cuentas nuevas "IVA a Pagar"/"Ganancias a Pagar" (Nivel 6,
contenedores del neto — ver punto de arriba).

## Otros pendientes conocidos (heredados, sin cambios)
- [ ] `cod1`-`cod10` sirven para dos cosas distintas (Tesorería + Facturas) — revisar el día que
  aparezca un Titular que necesite las dos a la vez.
- [ ] N° Comprobante — separar Punto de Venta y Número en 2 campos con formato automático.
- [ ] Validación de rubro entre cuenta de gasto y cuenta patrimonial — no está modelado.
- [ ] Filtros de Tesorería — pasar a estilo checkbox (elegir/descartar), no solo "un valor por vez".
- [ ] Rehacer el anexo "Movimientos Agrupados" (Egresos/Ingresos por cuenta) — perdido en una
  sesión anterior.
- [ ] Carga masiva por Excel para arrancar un cliente nuevo — pendiente de diseño.
- [ ] Corrección de un mes ya liquidado (`es_borrador = false`) — sin diseñar.
- [ ] AFIP/ARCA — sin definir método.
- [ ] Autenticación / multi-tenant — no implementado (Admin sigue con clave simple hardcodeada).
- [ ] Pago parcial con cheque cuyo importe no coincide con la factura — sin tratamiento.
- [ ] Riesgo de doble carga si se aprieta Enter dos veces muy rápido.
- [ ] Circuito F (de Tomy) — sin revisar si genera asientos correctamente.
- [ ] Confirmar con Tomy el detalle de `CircuitoF.js`/`CargaAutomatica.js` antes de tocarlos.
- [ ] Reconsiderar si el mes de corte debería bloquear la carga de Saldos Iniciales en otro mes.
- [x] Definir qué es la cuenta "Ina" — resuelto: Ingresos No Asignados (ver Parte 2.5).
- [ ] Decidir cómo mostrar "IVA Crédito Fiscal" (vive en Activo, se quiere ver junto a Pasivo).

## Visión a futuro (no tocar todavía, solo para tener en mente)
- Hoy Balance, Admin y Libro Diario los usan únicamente Emi y Claude (y a veces Tomy) — no hay
  usuarios externos todavía.
- Idea para más adelante: alimentar informes de solo lectura para terceros a partir de Balance.
- Dashboard es el primer paso hacia algo más visual — pensar qué gráficos siguen (Cuenta
  Corriente por Titular, Fondos en el tiempo, comparativo mes a mes) antes de sumar de más.

## Preguntas abiertas
- [ ] Confirmar con Tomy el detalle de `CircuitoF.js` y `CargaAutomatica.js` antes de que Claude los toque alguna vez.
- [ ] ¿La pantalla "Fondos" (con Slots fijos "1EFVO$", "2EFVO$", etc.) debería dejar de depender de
  una lista de 10 slots hardcodeados y mostrar cualquier Fondo activo? Hoy, un Fondo con una
  abreviatura (`abrev`) que no coincide exacto con esos 10 valores queda invisible en esa pantalla,
  aunque exista bien en la base — pasó hoy con 4 Fondos de prueba (ya eliminados). Evaluar si vale
  la pena rediseñar esa pantalla o si el sistema de slots fijos es intencional y hay que
  documentarlo mejor para no crear Fondos con abreviaturas raras.

## Planes de AFIP (9-12-2026)

- Cada plan es un titular propio, con el nombre "Plan" + número de AFIP (ej. "Plan W833339").
- Alta del plan: el capital sale de la deuda original (IVA a Pagar y/o Cargas Sociales a Pagar) y pasa al plan a través de la cuenta puente **Pase a Planes AFIP**, que siempre queda en cero:
  - Ajuste en el titular de origen (AFIP Cargas Sociales / AFIP IVA): Debe Cargas Sociales a Pagar (o IVA) / Haber Pase a Planes AFIP.
  - Capital en el titular del plan: Debe Pase a Planes AFIP / Haber Planes AFIP a Largo Plazo.
  - Se hace así porque el CBC asigna el titular por asiento, no por línea.
- Intereses (resarcitorios y financieros): al suscribir el plan van al debe de **Intereses a Devengar Planes AFIP** (regularizadora del pasivo, 2.2.2.1.1.3). En el asiento del pago de cada cuota se agrega: Debe Intereses y Recargos Fiscales / Haber Intereses a Devengar Planes AFIP por 1/n del total de intereses (la última cuota absorbe el redondeo). Así el devengamiento queda a nombre del plan.
- Intereses y Recargos Fiscales está en Operaciones Extraordinarias (no habituales): deja a la vista los errores administrativos, olvidos de pago y deudas fiscales que hubo que regularizar. Las diferencias por pagar una cuota fuera de término van directo a esta cuenta.
- Pendiente: los resarcitorios ya están devengados al suscribir (son por el tiempo pasado); hoy se devengan igual que los financieros para simplificar. Revisar si se quieren llevar enteros a resultados en el mes del plan.
- Pendiente: proyecciones de Tesorería del 7-12-2026 de los comprobantes de los planes (capital e intereses) que quedaron como si fueran facturas a pagar; limpiarlas.
- Pendiente: alta de plan en el CBC (número, cuotas, capital por impuesto, intereses) que arme el asiento y devengue solo con cada pago.
- Pendiente (paso 3): en el balance, la próxima cuota de cada plan va a pasivo corriente (criterio mensual de Emi) y el resto a no corriente, sin asientos de reclasificación. Se agrega un dato informativo con las cuotas a vencer en los próximos 12 meses. Maqueta antes de tocar la pantalla.

## Cómo se arma el balance y controles de cierre (10-12-2026)

Lo que sigue sale de rearmar con Emi, asiento por asiento, el balance de octubre y noviembre de 2026 comparando el CBC viejo (Excel) con el CBC nuevo. Es la guía para las pantallas y controles que vienen.

### El método de Emi para cada cuenta de pasivo

1. Se trabaja por familia de titulares (Alimentos, Bebidas, Otros Proveedores de Mercadería, Acreedores Varios, Cargas Sociales, Planes AFIP, Aportes Sindicales…).
2. **Control global primero:** por titular, saldo inicial + compras − pagos = saldo final del mes. Si los saldos inicial y final coinciden titular por titular, el pasivo del asiento cierra.
3. **Después se abre el asiento:** las compras se separan en costo formal (subtotal), recuperables/otros impuestos de la factura, costo informal, IVA crédito fiscal, percepciones de IVA y de IIBB. Los pagos, por medio: banco, efectivo, valores emitidos pendientes de débito.
4. La otra mitad del asiento (a qué cuenta de resultados va cada costo) se controla después contra el cuadro de resultados.

**Pantalla a construir (papel de trabajo del cierre):** por cuenta y por mes, cada titular con saldo inicial / compras / pagos / saldo final, y al pie el asiento abierto en las mismas columnas que usa Emi (formal, recuperables, informal, IVA, percepciones; pagos por medio). Comparable directo con su balance.

### Errores encontrados y qué tiene que hacer el CBC nuevo

- **Saldo Final mal calculado en el CBC viejo** (UTHGRA y RESTRAINING, sep-oct 2026: la fórmula no sumaba algunas filas del mes). En el CBC nuevo el saldo sale siempre del libro diario; no hay fórmulas por fila.
- **Pagos cargados como gasto directo a un titular que tenía facturas pendientes** (RESTRAINING: un pago por banco y otro en efectivo que estaban como gasto, duplicando el costo). Aviso a construir: al cargar un egreso a un titular con deuda en cuenta corriente, preguntar si se aplica a la cuenta corriente.
- **Pago no aplicado a la factura:** cuando un pago se pasa a cuenta corriente después, aplicarlo a la factura (/compensar) para que la cuenta corriente la muestre cancelada y se borre la proyección de Tesorería.
- **Signo invertido** (Roma con Amor: el CBC viejo lo tenía a favor y contra una cuenta de Otros Ingresos). Aviso a construir: proveedor con saldo a favor sin nota de crédito ni pago que lo explique.
- **Provisiones a falta del comprobante real** (UTHGRA octubre: Emi estima cuando el estudio todavía no calculó las boletas). Hay que poder cargarlas marcadas como **provisión**, con aviso de "pendiente de reemplazar por el real", y reemplazarlas sin borrar a mano.
- **Compras del mes no cargadas** (Cargas Sociales, Edesur, Estudio Contable, UTHGRA de noviembre): el control global (paso 2) las detecta. A futuro: aviso de titulares con compra recurrente mensual que todavía no tienen la del mes.
- **Capital de los planes de AFIP en el titular equivocado:** resuelto con la cuenta puente; falta el alta de plan (ver Planes de AFIP).

### Criterios acordados en estas revisiones

- Ver las secciones de Ventas, Planes de AFIP y pasivos de este manual.
- Los centavos de diferencia los ajusta Emi en su cuenta "Ajuste" (operaciones no habituales); en el CBC nuevo no se fuerzan.

### Pendiente: acreditaciones de tarjetas (10-12-2026)

Criterio provisorio de Emi para el cierre: todas las acreditaciones de tarjetas del mes entran al banco y bajan directamente Tarj. Credit. Pend. Acreditación (Debe Banco / Haber Tarjetas pendientes). Esto supone que todo lo acreditado corresponde a ventas anteriores, y no es así: cada medio se acredita a su plazo según el acuerdo con la procesadora (Payway, etc.): débito ~48 hs, crédito nacional ~10-12 días, internacionales ~18 días (plazos a confirmar).

**A construir:** conciliación de tarjetas que vincule cada acreditación con los cierres de lote/ventas que la originan (por tarjeta, plazo y fecha de cierre de lote), incluyendo las propinas cobradas por posnet, comisiones, retenciones y percepciones que descuenta la procesadora. El saldo de Tarjetas pendientes tiene que poder explicarse lote por lote.

## Guía de diseño del CBC (10-12-2026)

### Íconos: cada servicio tiene el suyo (Emi, 19-12-2026)
- La idea es que **cada servicio tenga su propio ícono**, el mismo en el teléfono, en la pestaña y en el título de la pantalla, para que no compitan dos logos:
  - **CBC (web):** el 6 azul plano con el círculo celeste (`/iconos/cbc-*`).
  - **Parte diario (teléfono):** el 6 azul con relieve sobre disco azul oscuro (`/iconos/parte-*`; en el teléfono, la versión con fondo gris `-v2`). El título del parte sigue con el logo del CBC en círculo blanco: se probó el de la app y Emi lo descartó (19-12-2026, sin contraste sobre el fondo azul).
  - **Cierre de turno:** el 6 negro con el círculo gris (`/iconos/cierre-*`), el mismo para todas las empresas.
  - **Avisos ¡ALERTA!:** círculo rojo con "!" (`/iconos/alerta-*`); los avisos de rutina usan el del parte.

Referencia aprobada por Emi: la maqueta "Tarjetas y cobros electrónicos · Diciembre 2025" (tarjetas-mes.html). Esos colores y esa simpleza son el estilo buscado para todo el CBC.

- Fondo blanco; texto #1B263B; textos secundarios #5d6f82; grises de dato pendiente #94a3b8 en itálica.
- Encabezados de tabla #415A77 con letra blanca, 10,5–11 px; agrupadores de columnas en mayúsculas chicas, centrados.
- Bordes de recuadro #ADBFCE (1 px, radio 8 px); separadores de fila #DEE7F2.
- Bandas de sección #F6F8FB con título en mayúsculas chicas color #415A77.
- Totales: línea simple gris oscuro (#64748b) sobre el importe, negrita; totales de primer nivel en mayúsculas con fondo #DEE7F2 y margen blanco a los costados, sin líneas.
- Fuentes chicas (11–11,5 px en tablas), sin naranjas ni colores fuertes; importes sin "$", alineados a la derecha.
- Una tabla que se lee de corrido y cuyos totales ya son el asiento; cuadros chicos al pie para lo que sale de esos totales.

### Criterio acordado: devengamiento de aranceles de tarjetas (12-12-2026)

- **Arancel y cobro anticipado** se devengan en el **mes de la venta** (fecha de presentación del lote), en líneas separadas y por tarjeta (establecimiento), dentro del grupo "Aranceles Tarjetas de Crédito". Contrapartida: cuenta regularizadora del activo **"Aranceles a Deducir de Tarjetas"** (saldo acreedor, resta de Tarjetas Pendientes de Acreditación).
- **IVA de los cargos, percepción IVA RG 2408 y retención IIBB** se toman en el **mes de la liquidación** de Payway (cuando nacen como créditos fiscales y los toma el estudio).
- Al liquidar: Debe Banco (neto) + Aranceles a Deducir (se cancela) + IVA CF + Percepción IVA + Retención IIBB / Haber Tarjetas Pendientes (presentado). Si el arancel real difiere del devengado, la diferencia va a aranceles del mes de liquidación y la marca el control.
- Tarjetas Pendientes queda siempre igual a la suma de lotes presentados sin cobrar (verificable contra los resúmenes); el neto realizable es Tarjetas Pendientes − Aranceles a Deducir.
- Fórmulas Payway verificadas dic-2025 a nov-2026 (403 de 443 días al centavo): arancel = crédito × tasa + débito × tasa (propinas en general sin arancel); IVA = 21% × (arancel + cobro anticipado); percepción IVA = 3% × (arancel + cobro anticipado); retención IIBB = 2,5% × (ventas sin propinas − arancel − cobro anticipado − IVA − percepción). Tasas como variables (débito 1% → 1,2% → 1,4%/1,6% según establecimiento). Cobro anticipado activo dic-2025 a abr-2026 (5,18 M). Anomalía a reclamar: 06/10/2026, retención IIBB duplicada en est. 161 y 211 (24.446,55).

### Cuentas de tarjetas en el cuadro de resultados (Emi, 14-12-2026)
- Grupo **"Aranceles Tarjetas de Crédito"** (dentro de Otros Costos Variables, 1.2.2.3) con **dos cuentas**: **Aranceles Normales** y **Aranceles por Pagos Anticipados**. Lo importante para el socio es distinguir estas dos (el pago anticipado fue tema judicial con Payway: tiene que verse si está activo).
- **No se abren por tarjeta en el plan de cuentas:** el detalle por tarjeta vive en la descripción de cada línea y en la pantalla de tarjetas (el plan va por naturaleza del gasto; el detalle, en el auxiliar). Reemplaza lo anotado el 12-12 ("por tarjeta, en líneas separadas").
- Regularizadora **"Aranceles devengados a descontar"** (2.1.1.2.1.2, Créditos Corrientes, saldo acreedor).
- "Comisiones Tarjetas de Crédito" quedó dada de baja (inactiva, nunca tuvo movimientos).
- Pantalla: Inicio → Ventas → **Tarjetas: lotes y acreditaciones** (antes era una solapa escondida en el cierre de turno).

### Circuito de tarjetas y proyección (12-12-2026)

1. El cajero carga el cierre de lote del posnet: establecimiento/tarjeta, número de lote, crédito, débito y propinas (no necesita saber nada más).
2. El sistema registra la venta (Debe Tarjetas Pendientes / Haber Ventas y Propinas Pendientes de Distribución) y calcula por lote, con las fórmulas y tasas vigentes, arancel, cobro anticipado (si está activo), IVA, percepción IVA, retención IIBB y neto, y la fecha probable de acreditación según tarjeta y producto (plazos medidos del historial).
3. Tesorería proyecta por lote el **neto que entra al banco** (después de aranceles y deducciones impositivas).
4. ~~Al cierre del mes~~ (13-12-2026: se decidió hacerlo **con cada cierre de turno**): devengamiento automático de arancel y cobro anticipado (líneas separadas, por tarjeta) contra la regularizadora **"Aranceles devengados a descontar"** (nuevo nombre de "Aranceles a Deducir de Tarjetas").
5. **Banco = disparador de la cobranza** (13-12-2026, igual que con cheques): cuando entra la acreditación de Payway, el sistema la propone contra las cobranzas "a cobrar" de esa tarjeta y fecha; el usuario confirma. Asiento de liquidación: Debe Banco (real) + Aranceles devengados a descontar + IVA CF + Percepción + Ret. IIBB (calculados) / Haber Tarjetas Pendientes (bruto). Si el neto real difiere del calculado, la diferencia va a la transitoria **"Diferencias de liquidación a conciliar"** (no se reparte a ojo). La proyección se cancela. Estados: a cobrar → cobrado / cobrado con diferencia.
6. **Resumen de Payway = verificación** (a mes vencido, se sube al sistema): se cruza lote por lote, reemplaza lo calculado por lo real, vacía la transitoria imputando a cada concepto y clasifica diferencias (tasa que cambió → actualizar tasas; error de carga de la cajera; anomalía de Payway a reclamar). Estado: verificado. El balance no espera al resumen.
7. Fuente principal = **la cajera** (cierre de turno: Visa crédito, Visa débito, Master, Maestro, Amex, Otras, propinas). Establecimientos verificados: 161 Visa, 211 Master/Maestro, 203 Amex. Plazos: presentación al día hábil siguiente del turno; acreditación 1 día hábil después (débito, y todo mientras hubo cobro anticipado) o 8 días hábiles (crédito sin anticipado, desde may-2026).

Puente balance ↔ Tesorería (siempre visible en el cuadro de tarjetas): Tarjetas Pendientes (bruto) − Aranceles a Deducir = valor en el balance; − créditos fiscales a nacer al liquidar (IVA, percepción, retención IIBB) = proyección de Tesorería. Los créditos fiscales vuelven como menor impuesto a pagar (a futuro, proyectables en las DDJJ).

**Pendiente para la proyección de impuestos (13-12-2026):** cuando el flujo proyecte los pagos de IVA e IIBB, descontar las retenciones y percepciones que Payway va a deducir de los lotes pendientes (y las ya sufridas), para no proyectarlas dos veces. Ojo con el saldo a favor: si las retenciones/percepciones superan el impuesto a pagar, esa plata queda inmovilizada y deja de ser disponible.

## Pendiente de diseño — Entrada del socio (13-12-2026, pensado en voz alta, nada definido)
- Hoy el socio entra directo al parte diario. Emi lo pone en crisis: el socio es quien más información necesita, y las preguntas "¿Cómo nos fue?", "¿Cómo estamos?", "¿Cuánto podemos distribuir?" son para él.
- Idea: el socio es una persona muy ocupada; necesita un **disparador** que lo llame. Lo rutinario lo trae (notificación con sonido: "Se actualizaron las ventas de ayer"), entra al parte diario, y desde el parte un link lo lleva al universo del CBC (las tres preguntas, Balance).
- Técnicamente: notificaciones push de la app instalada (Android y computadora; iPhone si instaló la app).
- Menú propuesto para el socio (solo lectura): Parte diario, ¿Cómo nos fue?, ¿Cómo estamos?, ¿Cuánto podemos distribuir?, Balance. Sin lo operativo.
- **Premisa cambiada (13-12-2026, 17:40):** el teléfono **no es puente** hacia el CBC. Es un **medio propio, una fuente en sí misma** (igual que la pantalla de Inicio lo es para el administrador), que muestra solo lo que entra cómodo en un teléfono: el parte diario y las respuestas cortas a las tres preguntas, con un nivel de profundidad. Sin links ni carteles hacia la computadora. Es el modelo de la industria (Xero, QuickBooks, Toast, bancos): app = vistazo; web = análisis.
- Dos fuentes sobre los mismos datos: **teléfono** (socio, vistazo diario, notificaciones) e **Inicio en la computadora** (administrador rutinariamente; estudio; socio ocasionalmente, cuando se sienta a analizar).

## Pantalla de Inicio (13-12-2026)
- Fondo azul del logo (#2e5b92), gráfico "CBC 2026" en claro, links en blanco.
- Franja blanca superior: logo del 6, "CBC" en fuente fina y el lema **"Interactive Accounting"**; a la derecha, selector desplegable de la empresa (las empresas a las que el usuario tiene acceso) y la fecha.
- Ícono de la app instalable (favicon y manifest) = logo del estudio.

## Proyección de ventas y patrones del sector (13-12-2026, en construcción)
**Cálculo acordado (para empezar):**
- Proyección del mes = acumulado real + Σ (días que faltan) valor esperado de ese día de la semana.
- Valor esperado de un día de la semana = lo vendido ese día de la semana en los **últimos 3 meses corridos** ÷ **cantidad de esos días en el calendario** (no ÷ días con ventas). Así los días cerrados se corrigen solos.
- 3 meses y no 6: en Argentina la inflación y los cambios del negocio hacen que lo viejo pierda sustancia rápido. Variante a evaluar después con números (reconstruyendo hacia atrás el error de cada una): promedio ponderado (último mes ×3, anteúltimo ×2, el anterior ×1).
- El gráfico "Promedio por día de la semana" del tablero usa la misma ventana que la proyección.
- (Resuelto 13-12-2026: el parte diario ya usa este criterio; antes promediaba toda la historia ÷ días con ventas y sobreestimaba.)

**Presupuesto, proyección y error (para debatir):**
- Presupuesto: se fija antes del mes y no cambia; se mide real vs presupuesto.
- Proyección: se recalcula todos los días.
- Para medir cuánto le erramos: guardar la "foto" diaria de la proyección; la del día 1 mide el método. Los meses pasados se pueden reconstruir (la fórmula es fija).

**Patrones del sector (de Emi):**
- (Antes: "Meses fuertes: noviembre, diciembre, marzo. Flojos: mayo, junio, julio". Lo revisamos juntos con datos reales el 18-12-2026 y quedó la tabla de abajo.)
- **Criterio de proyección único para todo el universo (18-12-2026):** parte diario de Google, comparativa, tablero y CBC usan el mismo cálculo (Fórmulas §3 y §4: últimos 3 meses ÷ días del calendario), más el factor estacional, feriados y fechas especiales cuando estén configurados.
- **Índice estacional del sector (18-12-2026), uno solo para todas las empresas, por día normal** (100 = día promedio del año):

| Ene | Feb | Mar | Abr | May | Jun | Jul | Ago | Sep | Oct | Nov | Dic |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 97 | 98 | 101 | 99 | 95 | 100 | 104 | 99 | 98 | 98 | 100 | 111 |

  - Cambio de premisa acordado (18-12-2026): antes el índice era del mes completo (Ene 97, Feb 93, Mar 104, Abr 98, May 97, Jun 99, Jul 108, Ago 101, Sep 97, Oct 101, Nov 99, Dic 106); ahora es **por día normal**, porque la proyección lo aplica día por día. Del índice mensual se descuentan los días de cada mes (febrero era flojo sobre todo por tener 28) y las fechas especiales, que ya se proyectan con su coeficiente (si no, el 24, 25 y 31 de diciembre se castigaban dos veces). Julio: las vacaciones de invierno están adentro del 104; si la pantalla de desvíos muestra que se proyecta corto, se pasa a un período de vacaciones con fechas.

  - Cómo salió: ventas mensuales de 3 clientes con historia (uno 2022–2026, otro 2023–2025, un restaurante de pastas 2025–2026). Cada mes ÷ promedio móvil centrado de 12 meses (saca la inflación: comparar contra el promedio del año inflaría los últimos meses), promedio por mes ponderado por años de datos, normalizado a 1200.
  - Lectura: febrero el más flojo (fin del verano, mes corto); marzo fuerte (vuelve la rutina); julio el más fuerte (vacaciones de invierno, frío); diciembre fuerte (fiestas, despedidas, aguinaldo); enero levemente flojo y desparejo según el local; noviembre normal. Las pastas bajan con el calor (octubre–noviembre) y suben en julio–agosto.
  - Uso en la proyección: como la base son los 3 meses anteriores, cada día que falta se multiplica por coef. del mes proyectado ÷ promedio de los coef. de los meses de la base. (En la fórmula: cada día de la base se divide por el índice de su mes y cada día que falta se multiplica por el del suyo.)
  - Macarons no entra en la tabla: sus picos son acciones puntuales con otras marcas (p. ej. Disney), no estacionalidad; van como fechas especiales de la empresa.
  - Se recalcula con todos los clientes cuando el CBC tenga años de historia de cada uno.
  - Dónde se carga: Configuración de Ventas del CBC (a construir); el parte de Google lo pide al CBC.
- **Fechas especiales generales (18-12-2026, todas las empresas).** El coeficiente multiplica el valor esperado de ese día de la semana:

| Fecha | Efecto | Coef. |
|---|---|---|
| Día del Padre (3er domingo de junio) | sube un poco (menos que el de la Madre) | ×1,15 |
| Día de la Madre (3er domingo de octubre) | sube | ×1,40 |
| Día del Amigo (20/7) | fuerte, todo reservado | ×1,50 |
| San Valentín (14/2) | fuerte, todo reservado | ×1,50 |
| 31/12 | flojo o cerrado | ×0,30 |
| 1/1 | flojo o cerrado | ×0,30 |
| Semana Santa (jueves y viernes santo) | sube (reuniones familiares) | ×1,20 |
| Fin de semana largo | sube un poco (una noche y un almuerzo fuertes más, aunque mucha gente viaja) | el feriado se proyecta como un domingo y la víspera como un sábado |

  - Navidad: el 24 abren de mañana hasta las 16:30 y el 25 reabren desde las 16:30.
  - Lluvia o mucho calor bajan la venta ("cuando no hay sol no hay alegría"): no se proyecta, solo explica desvíos.
  - Fuera de la lista: fiestas de empresas y vacaciones de invierno (ya están en el factor estacional de nov–dic y julio); elecciones y paros de transporte (no afectan: el que sale a cenar tiene auto); partidos de fútbol (bajan, pero sin fecha fija); Black Friday / Hot Sale (no aplica a gastronomía).
  - Las fechas propias de cada empresa (aniversario, acciones con marcas como Macarons, cierre por vacaciones) no son parte de lo general; se verán aparte.
  - Los coeficientes son el punto de partida: con un año de datos se ajustan comparando lo real contra lo esperado.
- **Generales y propios (18-12-2026).** Cambio de premisa acordado: antes los generales iban en Configuración; ahora **los generales viven en el sistema y no se configuran** (ventana de 3 meses, factor estacional, fechas especiales, feriados y regla del fin de semana largo). Los ajustamos nosotros mirando los desvíos.
  - **Pantalla "Proyección: parámetros y desvíos"** (solo lectura): 1) parámetros vigentes, con fecha desde la que rigen; 2) proyectado contra real por mes y empresa (lo proyectado el día 1, el 10 y el 20 contra lo real, con su desvío): el sistema guarda una foto diaria de la proyección, y los meses pasados se reconstruyen porque la fórmula es fija; 3) el desvío en dos: **de cálculo** (coeficientes: el mismo mes desviado para el mismo lado en todas las empresas) y **contextual** (inflación del mes contra la de la base; cubiertos para separar actividad de precio; lo demás, con una nota escrita: cepo, elecciones, lluvias).
  - **Lo único que configura el cliente (su administración):** 1) **fechas en que no abre** (vacaciones, reforma, 24/25/31-12, 1-1 o un feriado puntual: valen cero); 2) **fechas propias** que venden más o menos (acción con una marca, aniversario, evento), eligiendo más / mucho más / menos, que el sistema traduce a ×1,2 / ×1,5 / ×0,7. Lo lee de las cajas y no se configura: días de la semana que cierra y turnos que abre.
- Días de apertura: se detectan solos por el patrón de las cajas. El 99% respeta el día de cierre para siempre (Tavlon es excepción: cambió varias veces).
- Feriados: facturan al mediodía como un domingo; la víspera de feriado a la noche se comporta como un viernes/sábado.
- Fechas especialísimas para todos: Día del Amigo y Día de los Enamorados. Navidad: la mayoría abre el 24 desde la mañana hasta las 16:30 y reabre el 25 desde las 16:30. Casos particulares (p. ej. Betular Patisserie): Día de la Madre muy fuerte.
- Eventos privados: no se contemplan en el cálculo si no son el giro habitual del negocio.
- Aumentos de precio: en general cada 3 o 4 meses según inflación; el promedio de 3 meses los absorbe en parte (tema a mejorar).
- **Cubiertos (pax) mensuales: el único indicador que mide de verdad el aumento de actividad** (los pesos mezclan precio y volumen). Dato clave y poco usado: hay que cargarlo siempre.
- En Configuración de cada empresa, una persona podrá agregar lo particular (día de cierre, fechas especiales propias, temporadas).

# FÓRMULAS DEL CBC
> Regla (13-12-2026): toda fórmula del sistema está escrita acá, en castellano y con un ejemplo. **Ninguna fórmula cambia en el código sin cambiar acá en el mismo momento.** Los números que una persona puede querer cambiar (tasas, plazos, márgenes) no viven en el código: están en Configuración, con fecha de vigencia.

## 1. Tarjetas (Payway) — desde el cierre de turno
Parámetros: Configuración → 5. Tarjetas (tabla `tarjetas_parametros`, cada valor con "vigente desde"; feriados en `tarjetas_feriados`). Se usa el valor vigente a la **fecha de venta**.
- **Presentación** = día hábil siguiente al turno (sin sábados, domingos ni feriados).
- **Fecha de acreditación** = presentación + plazo en días hábiles (crédito y débito tienen su plazo; si son iguales van en una sola fila; si no, una fila para débito y propinas y otra para crédito).
- **Arancel** = crédito × arancel crédito de la tarjeta + débito × arancel débito de la tarjeta. Las propinas no pagan arancel.
- **Cobro anticipado** = (crédito + débito) × tasa de cobro anticipado vigente.
- **IVA** = 21% × (arancel + cobro anticipado).
- **Percepción IVA** = 3% × (arancel + cobro anticipado).
- **Retención IIBB** = 2,5% × (crédito + débito − arancel − cobro anticipado − IVA − percepción).
- **Neto calculado** = crédito + débito + propinas − arancel − cobro anticipado − IVA − percepción − retención IIBB.
- Ejemplo: Visa crédito 1.000 sin cobro anticipado → arancel 20,00; IVA 4,20; percepción 0,60; IIBB 2,5% × (1.000 − 20 − 4,20 − 0,60) = 24,38; neto 950,82.
- Establecimientos: 161 Visa, 211 Master/Maestro, 203 Amex.
- **Confirmación con el banco**: cada acreditación de Payway se asigna a las ventas de esa tarjeta cuya fecha de acreditación calculada coincide (o la más cercana sin asignar, hasta 4 días); si hay varias ventas, el importe se reparte en proporción al neto calculado. **Diferencia** = banco − neto calculado.
- **Devengamiento (14-12-2026, implementado):** cada cierre de turno, dentro de su mismo asiento, por tarjeta: Debe **Aranceles Normales** (arancel) y Debe **Aranceles por Pagos Anticipados** (cobro anticipado) / Haber **Aranceles devengados a descontar** (regularizadora, debajo de Tarj. Credit. Pend. Acreditacion). La tarjeta va en la descripción de la línea. Si se reabre el turno, se anula junto con la venta. Aplicado a los 303 turnos de Tavlon cerrados antes (POST /tarjetas/devengar_turnos; con ?rehacer=true borra y vuelve a armar). Resultado: Aranceles Normales 7.595.385,05 (nov-2025 a dic-2026) y Aranceles por Pagos Anticipados 6.026.161,86 (dic-2025 a abr-2026). **A revisar en el paso de liquidación:** el resumen de Payway daba 5,18 M de cobro anticipado para ese período; la diferencia (≈0,85 M) hay que explicarla lote por lote.
- **Cobros por QR (hallazgo 14-12-2026, diciembre 2025):** lo que el CBC viejo registró como "Ingre. x Acredit. de Tarjetas" incluye, además de Payway (26.079.881,65, coincide día por día al centavo, con propinas), **pagos por QR con transferencia** ("Pago con transferencia qrpct", con nombre del cliente; 2.429.755,62) y renglones sin concepto que no son Payway (1.828.323,69; mismo patrón: fines de semana y feriados). Total 30.337.960,96. En los turnos de diciembre MP y Transferencias están en cero: la cajera declara los QR dentro de tarjetas, y el sistema les devenga un arancel de tarjeta que no corresponde. Decidido con Emi: separar en el cierre de turno tarjetas (Visa crédito / débito…) de **QR**. **Pendiente (Emi, 15-12-2026):** foto del cierre del posnet de Tavlon en un turno con cobros por QR, para ver si el QR aparece separado (si no, lo separa el sistema al conciliar con el banco por el concepto "qrpct"). Posible comisión de Payway sobre QR (importes con centavos). **A revisar en el CBC viejo/extracto:** posibles duplicados sin concepto que repiten al centavo un QR anterior: 23/12 78.190,92 (21/12 Carolina Natacha Noelia), 27/12 89.774,76 (21/12 Sabrina Natalia Álvarez), 28/12 61.780,48 (20/12 Melina Kanesky).
- En 12 meses (dic-2025 a nov-2026) el CBC viejo tiene 363,6 M de acreditaciones de tarjetas y Payway 294,5 M: la diferencia (69,1 M) serían cobros por QR (44,1 M en días sin liquidación de Payway).
- **Primer intento de liquidaciones (14-12-2026, deshecho):** /tarjetas/liquidar_migradas arma, sin tocar el banco, un asiento complementario por liquidación de Payway. Se probó y se borró: la tarjeta de los turnos migrados no es confiable (ene–mar 2026 casi todo en "Otras"; jun–oct sin Master ni Amex, mientras Payway liquida Master y Amex todos los meses), así que 228 liquidaciones (73,1 M) no encontraron su venta y las demás quedaron con 16 M de diferencia. **Propuesta:** para la historia, la fuente de los lotes es el resumen de Payway (bruto, arancel, cobro anticipado, IVA, percepción y retención reales por lote); la cajera es la fuente desde que se use el cierre de turno del CBC.
- La regularizadora crece hasta que se haga el **asiento de liquidación** (paso 3): las 354 acreditaciones migradas del CBC viejo (MOVIMIENTO_MANUAL) bajan Tarjetas Pendientes por el neto del banco, sin aranceles ni deducciones; hay que rehacerlas como liquidaciones que cancelen la regularizadora y lleven IVA CF, Percepción IVA RG 2408 y Retenciones IIBB a sus cuentas.
- **Propinas en la planilla de tarjetas (Emi, 15-12-2026):** la columna "Tarjetas pendientes" lleva solo ventas (crédito + débito) y las propinas van en su propia columna, **"Propinas pagadas a recuperar"**: la caja se las paga en efectivo al personal la noche del turno y Payway las devuelve al acreditar. El neto calculado (proyección) las incluye, porque entran al banco el mismo día. Saldos al 30/11/2025: 1.845.400 y 57.900. Si una noche no se le paga al personal, la proyección tiene que mostrar también esa salida (pendiente). Pendiente: la proyección de Tesorería todavía no toma esta planilla (solo acreditaciones futuras cargadas a mano).
- **La planilla de tarjetas toma las ventas de Payway (Emi, 16-12-2026):** la verdad son los resúmenes, no lo que cargó la cajera. Tabla `tarjetas_payway` (una fila por fecha de venta, tarjeta y fecha de pago; se carga con POST /tarjetas/payway, sin asientos). Los días entre la primera y la última venta cargadas salen de Payway; el resto, del turno. Los QR no están en esos resúmenes: se cargan desde lo acreditado en el banco, con tarjeta "QR" y columna propia (cargado: diciembre 2025, 4.406.250 brutos; fuente: movimientos bancarios del CBC viejo). Descuento de los QR: 0,8% + IVA + 2,5% desde el 13/12/2025; antes, 2,5%, 3% o nada según el día. Los del 4 y 5/12/2025: la cajera cargó 615.000; al banco entraron 489.000 y se devolvieron 101.000 (anulación de un cobro por error); 126.000 no aparecen. Crédito + Débito + QR se compara con la columna T del Resumen del subdiario. La fecha de venta se asigna por número de lote contra el turno (el resumen trae la de presentación). Cargado: ventas del 27/11/2025 al 31/10/2026 (38 resúmenes, dic-25 a nov-26); los totales por mes de pago coinciden con cada resumen. Noviembre 2026 sigue saliendo del turno hasta tener el resumen de diciembre, porque parte de esas ventas se paga en diciembre. El "Cargo por Servicio" que Payway cobró el 06/10/2026 (115.998) está sumado en la columna Arancel de ventas del 02 al 04/10. Los asientos de los turnos todavía usan lo de la cajera.
- **Propinas en el Balance (definido con Emi, 15-12-2026, implementado):** activo, debajo de Tarjetas pendientes y sus aranceles: **Propinas a Cobrar** (lo que debe Payway). Pasivo, Otros Pasivos Corrientes: bloque desplegable **Propinas a Pagar** = **Propinas del Personal** (nueva denominación de "Propinas Cobradas Pendientes de Distribución") − **Pagos de Propinas**. Son dos relaciones distintas (Payway nos debe; le debemos al personal), por eso no se compensan en un solo rubro. Asientos: cierre de turno, Debe Propinas a Cobrar / Haber Propinas del Personal; pago de la caja, Debe Pagos de Propinas / Haber Efectivo; acreditación, Debe Banco / Haber Tarj. Pendientes (ventas) y Haber Propinas a Cobrar (propinas). "Acreditación de Tarjetas" en Tesorería pide la parte de propinas (opcional).
  - Lo ya cargado se separó con POST /propinas/separar (no toca fondos ni resultados; no duplica): 225 turnos, 311 pagos y 153 acreditaciones. Fuente de las propinas acreditadas: resúmenes de Payway (dic-25 a nov-26) y CBC viejo (nov-25). El 17/12/2025 y el 22/04/2026 se tomó lo que entró al banco (Payway descontó 613 en total de las propinas).
  - Turno del 27/11/2025: Visa Débito corregido de 352.700 a 357.700 según Payway (los 5.000 van a Diferencias de Adición).
  - **A revisar:** Propinas a Cobrar queda negativa desde mar-26 (−132.605 a abr-26) porque Payway pagó propinas que la cajera no declaró: 62.100 del 01/04/2026 (pagadas al personal, sin declarar; por eso Propinas a Pagar queda en −62.100) y, en el pago del 14/04/2026, 174.500 contra 65.650 declarados.
  - /tarjetas/liquidar_migradas (sin uso) todavía suma las propinas en el bruto: corregirlo antes de volver a usarlo.
- **Planilla de tarjetas** (por mes de venta): Total ventas = crédito + débito + QR (va al balance; las propinas van en su columna, nunca sumadas con las ventas, Emi 16-12-2026); Ventas liquidadas y Propinas liquidadas = lo liquidado en el mes, por separado; Aranceles devengados = arancel y cobro anticipado de todo lo vendido en el mes (resultado); Aranceles descontados = los de lo cobrado en el mes (lo que baja el banco); Tarjetas pendientes = presentado de lo que al cierre del mes no se liquidó; Aranceles devengados a descontar = −(arancel + cobro anticipado) de lo pendiente. Los aranceles se devengan en el mes de venta; deducciones impositivas, neto y confirmación, en el mes en que se liquida.

## 2. Formalización (ratios del subdiario)
**Regla (Emi, 14-12-2026): los ratios de formalización se llaman igual en todas las pantallas y planillas**
(CBC, cierre de turno, parte diario, subdiarios de Google, bases y gráficos). Siglas definidas:
| | Sigla | Nombre |
|---|---|---|
| a | **%CME** | cobrado con medios electrónicos |
| b | **%FCE** | formalización configurada para cobros en efectivo: qué parte de lo cobrado en efectivo se factura (Configuración / Inicio J13; 5% en todas las empresas desde el 14-12-2026) |
| c | **%FMN** | formalización mínima necesaria = mín(100%, %CME + %FCE × (1 − %CME)) |
| d | **%FAL** | formalización alcanzada |
**Operaciones netas, no "ventas netas" (cambio de premisa, 18-12-2026, decidido con Emi para un lenguaje común):**
antes el parte llamaba "Ventas netas" a operaciones brutas − descuentos/invitaciones − errores; ahora ese número se
llama **Operaciones netas** (incluye IVA e INA, es lo que el socio compara con Fudo/Maxirest). "Ventas netas" queda
solo para el resultado sin impuestos, como en el balance. Aplicado en el Parte Diario Socios (versión 26: bloque
"OPERACIONES", "Operaciones netas del día / acumuladas / proyectadas") y en la Comparativa (maqueta).
Formato: tres letras, sin puntos, en mayúscula (%FAL y no %FA, para no confundirlo con Factura A).
Las letras a_ b_ c_ d_ se mantienen delante en el parte diario y el cierre de turno.
Aplicado el 14-12-2026 en: CBC (cierre de turno, Ventas gráficos y ratios, Ventas detalladas por día,
Configuración de Ventas), cierre de turno de Google, Parte Diario Socios (versión 23), subdiarios de Macarons,
La Bicha (previo), Bien de Bien, Obrador, CHUI, Coronado y Tavlon (Caja I3:K3, Resumen Mensual C4:F4,
Inicio C13) y BASE Parte Diario (Clientes F1). En la Caja quedan aparte "%ME" (G, sobre ventas netas) y
"%EFE" (H): no son de los cuatro ratios; pendiente que Emi decida su nombre.
Mismo criterio para todos los cálculos (Emi, 14-12-2026): todos los ratios se calculan sobre **operaciones
brutas**. Corregido ese día el parte diario (Google, versión 24, y el del CBC), que usaba ventas netas, y las
columnas G y H de la Caja de los 7 subdiarios (G quedó igual al %CME de K).
Parámetros: Configuración → 4. Ventas y cajas (margen a facturar, exceso aceptado).
- Operaciones formales = Factura B + Factura A + NC + anulaciones. Operaciones brutas = formales + Informal.
- **%CME** = (tarjetas + Mercado Pago + transferencias + otros medios) ÷ operaciones brutas.
- **%FMN** = mínimo entre 100% y (%CME + %FCE × (1 − %CME)). Cambio del 14-12-2026 (decidido con Emi): antes era %CME + %FCE, o sea el %FCE se sumaba sobre el total; ahora se aplica sobre lo cobrado en efectivo, como dice su nombre. En las planillas se escribe %CME × (1 − %FCE) + %FCE, que es lo mismo. Ejemplo: brutas 1.000.000, %CME 60%, %FCE 5% → %FMN 62% (se factura el 5% de los 400.000 en efectivo).
- **%FAL** = formales ÷ operaciones brutas.
- **Control**: si %FAL < %FMN → "Fisc. Insuf." (o "AVISAR a ADM" si la falta supera el exceso aceptado); si %FAL − %FMN > exceso aceptado → "Fisc. Exe."; si no → "Fiscal OK".

## 3. Tablero de ventas
- Todo responde al **mes elegido** (abre en el mes en curso).
- Comparaciones: mes cerrado → mes completo contra el mes anterior completo y contra el mismo mes del año anterior. **Mes en curso → del 1 al último día cargado contra del 1 al mismo día** de esos meses (un día sin cargar no es un día sin ventas).
- Promedio por día con ventas = operaciones brutas ÷ días con ventas del mes.
- Consumo per cápita = operaciones brutas ÷ pax.
- **Valor esperado por día de la semana** (no depende del mes elegido) = lo vendido ese día de la semana en los **últimos 3 meses corridos hasta el último día cargado** (Configuración de Ventas: ventana_proyeccion_meses) ÷ **cuántos días de ese tipo tuvo el calendario** (los cerrados cuentan como cero). Ejemplo: 3 lunes con ventas de 13 lunes → total de esos 3 ÷ 13.

## 4. Proyección del mes (proyeccion.py — la usan el parte diario y el tablero, 13-12-2026)
- Proyección = acumulado real del mes + Σ, por cada día que falta, el valor esperado de su día de la semana (sección 3).
- En el tablero: indicador "Proyección del mes" (acumulado + esperado) y barras punteadas con el valor esperado de cada día que falta.
- **Desde 18-12-2026 incluye los parámetros generales** (Patrones del sector), igual en el CBC y en el parte de Google:
  - Cada día se proyecta según su **tipo**: fecha especial → su propio día de la semana × su coeficiente (pisa la regla de feriado; Navidad 24 y 25 ×0,40); feriado → como un domingo; víspera de feriado → como un sábado; si no, su día.
  - **Base = últimos 3 meses, desde el primer día cargado dentro de ese período** (18-12-2026; antes: últimos 3 meses a secas, y lo no cargado contaba como cero). Un día sin cargar no es un día sin ventas; un día cerrado dentro de la base sí cuenta cero. Cuando se carga más historia para atrás, la base se ajusta sola.
  - **Base sin distorsiones**: cada día de los últimos 3 meses se divide por su coeficiente de fecha especial y por el factor estacional de su mes, y cuenta en el día de la semana con que se proyecta. Así la base queda en "días normales".
  - **Día que falta** = valor esperado de su tipo × factor estacional de su mes ÷ 100 × coeficiente de fecha especial.
  - Ejemplo: un sábado de diciembre = sábado normal de la base × 1,11; el 24/12 (jueves) = jueves normal × 1,11 × 0,40.
  - Feriados: tabla de Configuración → 5. Tarjetas, sin "Nochebuena" ni "Fin de año" (no son feriados). Hay que cargar los de 2027.
  - Los parámetros los da el CBC en GET /proyeccion/parametros (solo lectura); el parte de Google los lee de ahí.
- Pendiente: foto diaria de la proyección para medir el error (la del día 1 mide el método); fechas propias de cada empresa.

## Pantallas de Ventas (14-12-2026)
- **Ventas detalladas por día**: la guía de control del estudio, "nuestra plataforma donde está todo". Lo declarado en cada cierre de turno, un renglón por día, con las 44 columnas y el orden del Resumen mensual del subdiario (mismos cálculos). Se elige el mes (abre en el mes en curso). Se irá ampliando.
- **Ventas: gráficos y ratios**: lo general, para socios: indicadores, operaciones brutas por día con proyección, últimos 12 meses. Tipo diapositivas/resúmenes. Todos los bloques del mismo ancho, gráficos a tamaño real.
- Lección (14-12-2026): las tablas con datos se traen del diseño aprobado (subdiario), no se inventan columnas.

## Links activos (los únicos que se usan) — actualizado 15-12-2026

| Para quién | Qué | Link |
|---|---|---|
| Cajera La Bicha | Cierre de turno | https://cbcfront.vercel.app/cierre/labicha/ |
| Cajera Coronado | Cierre de turno | https://cbcfront.vercel.app/cierre/coronado/ |
| Cajeras Macarons | Cierre de turno | https://cbcfront.vercel.app/cierre/macarons/ |
| Cajeros CHUI | Cierre de turno | https://cbcfront.vercel.app/cierre/chui/ |
| Cajeros Tavlon | Cierre de turno | https://cbcfront.vercel.app/cierre/tavlon/ |
| Socios | Parte diario | https://cbcfront.vercel.app/parte/?k=CLAVE (cada socio tiene su clave) |
| Estudio y administración | CBC | https://cbcfront.vercel.app |

Los links que empiezan con script.google.com son el motor de cada pantalla: siguen andando, pero no se
reparten. Cuando se sume un cliente al cierre de turno, se agrega su fila acá.

## Pendientes anotados el 18-12-2026 (Emi)

- **QR en los asientos de los turnos (PENDIENTE, se hace el 18-12 a la tarde/noche):** la tabla de tarjetas ya tiene los QR y los aranceles correctos (resúmenes de Payway + QR acreditados en el banco), pero los asientos de los turnos siguen con lo declarado por la cajera: el QR va mezclado en tarjetas y devenga un arancel de tarjeta que no corresponde (el QR descuenta 0,8% + IVA + 2,5% desde el 13/12/2025; antes 2,5%, 3% o nada según el día). Consecuencia: **los balances del CBC nuevo (y posiblemente los de Emi, que vienen del CBC viejo, donde el QR entraba como "acreditación de tarjetas") tienen mal el QR**: arancel devengado y Tarjetas Pendientes. No es la venta total. Aparece en cada turno con QR, todo el año (la diferencia entre el CBC viejo y Payway, dic-25 a nov-26, sería de unos 69,1 M de QR). Visa, Master y Amex cuadran al centavo (ej.: lote 5 del 02/12/2025, aranceles 29.539,25 en el turno y en Payway).
- **Hasta qué fecha está revisada la tabla de tarjetas: sin definir.** Emi pidió suponer una fecha y anotarla; falta fijarla. Hasta entonces, la tabla de tarjetas es la referencia correcta y los asientos de turno no.
- **Cadenas (vínculos entre asientos):** tabla `asiento_vinculos`, `POST/GET /vinculos`; en el Diario-Mayor, campo "Cadena" y columnas "Cancela a" / "Cancelada por". La acreditación migrada 7023 (04/12/2025) mezcla Visa/Master/Amex del 02/12 con el QR del 04/12 (97.970), por eso la cadena de la venta 6160 no cierra en cero hasta dividirla. `POST /tarjetas/liquidar_migradas?fecha=AAAA-MM-DD` crea las liquidaciones Payway de una sola fecha de acreditación (creadas 04/12/2025: asientos 7668 a 7670).

### Tarjetas: diciembre 2025 terminado (18-12-2026)
- **Diciembre 2025 está cerrado**: el balance del CBC nuevo y la planilla de tarjetas dan lo mismo (Tarjetas pendientes al 31/12 = 2.200.000; Aranceles Normales 503.880 incluyendo QR; Aranceles por Pagos Anticipados 583.275). **No volver a revisarlo.**
- **Asientos desde Payway** (`POST /tarjetas/asientos_payway?desde&hasta[&aplicar=true]`): en los días que cubren los resúmenes de Payway, el devengamiento (por fecha de venta) y las liquidaciones (por fecha de pago, con IVA CF, percepción y retención IIBB) salen de `tarjetas_payway`, no de lo que declara la cajera. Reemplaza el devengamiento calculado de los turnos y las liquidaciones `LIQUIDACION_TARJETAS`. Se puede rehacer.
- **Ajuste de saldo** (`POST /tarjetas/ajustar_saldo?fecha&saldo_correcto[&cuenta=CODIGO][&aplicar=true]`): lo que no se puede probar con la fuente va a una **cuenta de resultado**, nunca a una transitoria "a conciliar" (Emi, 18-12-2026). Aplicado: 412.007,30 al 30/11/2025 a Aranceles Normales (noviembre se registró con las acreditaciones por el neto y los resúmenes de noviembre ya no existen en Payway; el saldo correcto es 1.850.400); 237.670,26 al 31/12/2025 a Errores de Cobro (226.350 de QR declarados de más por la cajera, 4 y 5/12, más 11.320 del QR del 22/12, que quedó **sin confirmar contra el extracto del Santander**: la tabla tiene ese QR en 92.671 y el CBC viejo acreditó 81.112).
- **Hecho de más, sin pedirlo (18-12-2026):** se corrió `asientos_payway` sobre enero a noviembre 2026. **No está controlado contra la planilla** y no se hicieron ajustes de saldo en esos meses. Emi pidió parar ahí.
- **Próximo paso:** comparar las tres cosas: el balance de Emi, el balance del CBC nuevo y la tabla de tarjetas, en diciembre 2025. Lo que difiera en el balance de Emi es lo que se corrige allá; decidir después qué hacer con enero a noviembre 2026.

## Avisos en el teléfono del socio (18-12-2026, definido con Emi)
- **Qué llega:** un aviso de rutina por cada cierre de turno ("Esmeralda · noche $3.542.510" / "Aviso de rutina · Johana · caja OK")
  y **¡ALERTA!** cuando faltó plata por encima del margen (Inicio J21 del cliente) ("¡ALERTA! Faltó $28.160") o cuando la
  facturación alcanzada no llega a la necesaria, igual que la Caja ("¡ALERTA! Fiscalización Insuf."). Las alertas llevan un
  círculo rojo con "!" y vibran tres veces; el texto y el color de la notificación los pone el teléfono.
- **Quién:** cada clave de la hoja Accesos (BASE Parte Diario) recibe los avisos de sus empresas. Columna E "Avisos": vacío =
  todo; ALERTAS = solo alertas (Alejandro). Emi recibe todo.
- **Cómo:** el socio toca "Activar" en la franja del Parte Diario (cbcfront /parte/); el teléfono queda anotado en el CBC
  (tabla avisos_suscripciones, POST /avisos/suscribir). El script "Parte Diario Socios" corre avisosRevisar() cada 5 minutos:
  mira la hoja Datos, toma los turnos nuevos de los últimos 3 días y llama a POST /avisos/enviar (avisos.py firma y envía el push).
  Prueba: avisosPrueba() en ese script, solo a la clave de Emi. Estado: GET /avisos/estado?token=… (token del script).
- **Límites:** Android los muestra siempre; iPhone solo si el parte está agregado a inicio. Para que aparezca el cartel en
  pantalla, en Android tiene que estar permitido "emergente" en las notificaciones de la app. No se puede usar un sonido propio
  (haría falta una app nativa).

## Textos estándar para socios por WhatsApp (18-12-2026)
Usar siempre estos dos textos; solo se cambian [NOMBRE], [EMPRESA/S] y el link personal (?k= de su fila en Accesos).
Para una sola empresa se saca "Arriba elegís la empresa;". Antes de mandarlo, probar el link.

**1. Acceso al Parte Diario (instalarlo como app)** — base: el que se mandó a Gustavo (Esmeralda), aprobado por Emi.
```
Hola [NOMBRE]! Te paso el acceso al Parte Diario de [EMPRESA/S]. Arriba elegís la empresa; con las flechas pasás de día y tocando la fecha se abre el almanaque para ir a cualquier día o ver el resumen del mes.
https://cbcfront.vercel.app/parte/?k=[CLAVE]
Para tenerlo como app: en Android, menú ⋮ → "Agregar a pantalla principal". En iPhone, desde Safari, botón compartir → "Agregar a inicio".
Es el primer paso del nuevo Sistema de informacion CBC, que vamos a instalar en breve: un sistema web  con la información en la nube y actualizada día a día. En el teléfono vas a tener, además de este  parte, los indicadores económicos y financieros mas relevantes. Y desde la computadora, entrando a la web, vas a ver los informes completos.
Es un link personal, no lo compartas.
```

**2. Activar los avisos** — se manda después de que ya lo tiene instalado.
```
Hola [NOMBRE]! Sumamos avisos al Parte Diario de [EMPRESA/S], para que no tengas que entrar a mirar: el teléfono te avisa solo.
• Aviso de rutina: cada vez que se cierra un turno te llega el total vendido, quién cerró y si la caja dio bien.
• ¡ALERTA! (con el círculo rojo): solo cuando pasa algo que hay que mirar: cuando en un turno faltó plata en la caja, o cuando se facturó menos de lo necesario (Fiscalización Insuf.).
Para activarlos: abrí el Parte Diario desde el ícono y tocá "Activar" en la franja de arriba, y después "Permitir". Se hace una sola vez.
Si querés que el aviso aparezca en pantalla: mantené apretado el ícono del Parte Diario → Información de la app → Notificaciones, y activá "Mostrar como emergente".
Tocando cualquier aviso se abre el parte.
```
