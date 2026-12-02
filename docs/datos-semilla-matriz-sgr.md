# Datos semilla TerriIA — sacados de la Matriz SGR (planillas de la Municipalidad)

Fuente: pantallazos de `PRESENTACIÓN MATRIZ REGIMIENTO RESULTADO.pptx` (planillas Google Sheets reales).
**Regla:** se copian la ESTRUCTURA, los catálogos, los ponderadores, las metas y las proporciones.
**Personas (funcionarios, vecinos, contactos), RUT y teléfonos son INVENTADOS.** Las planillas traen
datos personales reales: no se copian al repo (es público) ni a PythonAnywhere.

## 1. Período
- Trimestre: **01-07-2026 a 30-09-2026**, 91 días computables → **1,10 % esperado por día**.
- Fecha de foto de las planillas: 26-08-2026 (día 56 → esperado al día ≈ 61,5 %).

## 2. Semáforo (como lo usa la planilla "Semáforo")
- `esperado_al_dia = día_actual / 91 × 100` (tope 100).
- **Verde:** avance ≥ esperado al día.
- **Naranja/amarillo:** avance ≥ 60 % del esperado al día.
- **Rojo:** avance < 60 % del esperado.
- Cumplimiento mínimo exigido por funcionario: **80 %** al cierre. Tubo: se exige 80 % realizado.
- Tope por ítem: las planillas usan **150 %** ("% de cumplimiento máx 150 %"); el cliente pidió después **120 %**. Se usa lo que ya tiene el código; no cambiarlo aquí.
- Felicitaciones: máx. 3, **+10 %**. Reclamos: **−20 %** (en otra planilla −30 %).

## 3. Delegaciones
Centro, Rural, La Antena, La Pampa, Avenida del Mar, Compañías (en la demo: sufijo " (demo)").
Cada una tiene una carpeta "VERIFICADOR <delegación>" para las fotos (evidencias).

## 4. Cargos por delegación (pestañas personales)
Delegado · Apoyo Administrativo · Territorial OO.CC. 1–4 · Gestor Social 1–5 · Profesional Planificación y Control · Coordinador DISERCO (Servicio a la Comunidad) · Gestor Seguridad.
Para la demo basta: 1 delegado, 1 apoyo adm., 2 territoriales, 2 gestores sociales, 1 planif. y control, 1 coordinador DISERCO.

## 5. Ítems, ponderador y meta trimestral por cargo (planilla "Ponderación y comisiones", Compañías)

| Cargo | Ítem | Ponderador | Meta trimestre |
|---|---|---|---|
| Apoyo Adm. | Atención de usuario teléfono y presencial | 6 % | 240 |
| Apoyo Adm. | Llamadas preventivas a usuarios | 5 % | 90 |
| Apoyo Adm. | Informe de inventarios | 3 % | 1 |
| Apoyo Adm. | Informe a comunicaciones | 5 % | 12 |
| Territorial OO.CC. | Atención de usuario teléfono y presencial | 5 % | 240 |
| Territorial OO.CC. | Visitas, reuniones con organizaciones | 4 % | 96 |
| Territorial OO.CC. | Conformación de directivas definitiva | 5 % | 13 |
| Territorial OO.CC. | Gestión de talleres y actividades | 5 % | 24 |
| Coord. DISERCO | Informes | 3 % | 15 |
| Coord. DISERCO | Operativos | 4 % | 36 |
| Coord. DISERCO | Talleres | 5 % | 12 |
| Coord. DISERCO | Terreno | 4 % | 24 |
| Coord. DISERCO | Atención requerimiento usuario | 5 % | 24 |
| Social | Atención social a usuario presencial | 5 % | 360 |
| Social | Visita social en terreno | 5 % | 48 |
| Social | Entrega informe | 4 % | 120 |
| Social | Entrega beneficio | 4 % | 32 |
| Planif. y Control | Reunión semanal con el equipo | 4 % | 12 |
| Planif. y Control | Solución de problemas a usuarios particulares | 4 % | 8 |
| Planif. y Control | Soluciones de ingresos al Tubo | 5 % | 80 % |
| Planif. y Control | Pendientes en Tubo menor a 10 % | 5 % | 10 % |
| Todos | Emergencia | 5 % | (según demanda) |

Pestaña personal de un Territorial OO.CC. (ponderadores que suman 100 %, versión individual):

| Ítem | Ponderador | Meta trimestre |
|---|---|---|
| Atención de usuario teléfono y presencial | 10 % | 45 |
| Visitas, reuniones con organizaciones | 15 % | 24 |
| Conformación de directivas definitiva | 25 % | 2 |
| Gestión de talleres y actividades | 15 % | 24 |
| Emergencia | 5 % | 8 |
| Soluciones al ingreso al Tubo | 30 % | 80 % |

> Para la demo, cada cargo debe tener ponderadores que sumen 100 (el código lo valida). Usar la tabla individual como modelo y reescalar las otras.

## 6. Área Social — catálogo de atención (pestaña GES SOC)
- **Tipo de atención:** Informes sociales · Gestión de subsidios · Derivación · Otras gestiones sociales · Entrega emergencia · Otros.
- **Sub atención:** Informe aporte económico · Informe aporte material · Informe institución · Exención pago aseo domiciliario · Orientación social · IPS · PGU · SAP · SUF · Otros · Acta de entrega.
- **Gestiones (hasta 3 por usuario):** Atención social a usuario presencial · Entrega informe · Visita terreno · Entrega beneficio · Emergencia · Otras gestiones.
- Campos: fecha ingreso, tipo, sub atención, usuario (vecino), RUT, teléfono, requiere visita (SÍ/NO), ingreso al Tubo (SÍ/NO), fecha programada visita, fecha entrega informe/beneficio, código verificador, imagen verificadora (SÍ/NO), verificador válido, resultado.

## 7. Registro de actividad (pestaña personal)
Columnas: N° · fecha · actividad/solicitud/problema · acción · contacto · teléfono · ingreso a Tubo (SÍ/NO) · ítem · código foto (prefijo del área + correlativo, ej. `ORC711`, `COM1761`, `SOC763`) · imagen verificadora (SÍ/NO) · verificador válido (1/0) · resultado (1 = pondera).

Ejemplos de actividades (texto genérico, reutilizable):
- "Solicitud de reunión por vehículos mal estacionados" → Gestionar reunión → Atención de usuario.
- "Solicitud de poda en sector …" → Gestionar poda.
- "Consulta sobre proyectos del GORE" → Gestión con gestora del GORE.
- "Salida a terreno por solicitud de junta de vecinos por corte de calle" → Levantamiento de información → Visitas, reuniones con organizaciones.
- "Participación en jornadas recreativas" → Gestión de talleres y actividades.
- "Solicitud de orientación trámite actualización de directiva" → Orientación telefónica.

## 8. Tubo de trabajo (agenda colectiva)
- Columnas: N° · fecha solicitud · actividad/solicitud/problema · INT/EXT (origen interno o externo) · solicitante (Delegación, JJVV, vecino) · territorio · responsable · fecha de compromiso · mes · área/persona de apoyo · avance/observaciones · estatus.
- **Estatus:** INGRESADO → PENDIENTE → EN PROCESO → REALIZADO.
- Áreas de apoyo frecuentes: Tránsito, Sección Alumbrado Público, DISERCO/Sección Aseo, Área Mujeres, Adulto Mayor, DISERCO/Maquinaria.
- Ejemplos: iluminación al final de una calle, repintado de demarcación frente a JJVV, poda, retiro de escombros, maquinaria pesada para despeje de camino, taller de alfabetización digital.
- Resumen por colaborador: ingresados / pendientes / en proceso / realizados / % realizado. Foto real de una delegación: **45 ingresados → 5 pendientes (11 %), 20 en proceso (44 %), 20 realizados (44 %)**.
- Territorios de ejemplo (sectores): usar nombres genéricos ("Sector Norte", "Sector Costero", "Villa Las Palmas", etc.).

## 9. Distribución realista para la demo (de los resúmenes "Semáforo" y "Resumen delegación")
- Por delegación: ~1.600 ingresos al trimestre en la planilla real (~29 por día). **Demo: 40–80 actividades por delegación** basta para que se vean los gráficos.
- Avance por funcionario observado al día 56: desde **7 %** hasta **127 %**; promedio de delegación ~45–55 %.
- Repartir para que haya: ~30 % en verde, ~30 % en naranja, ~40 % en rojo a nivel funcionario, y delegaciones en las tres bandas.
- ~10–15 % de las actividades con ingreso a Tubo; de esas ≈ 11 % pendientes, 44 % en proceso, 44 % realizadas.
- ~70 % con imagen verificadora; las que no tienen nombre/teléfono del contacto no ponderan (regla existente).
