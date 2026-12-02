"""Datos y plan de la carga completa de `cargar_demo --completo` (sin acceso a la base de datos).

Fuente: docs/datos-semilla-matriz-sgr.md. La estructura (cargos, ítems, ponderadores, metas,
catálogo social, proporciones) sale de la Matriz SGR; las personas, RUT y teléfonos son INVENTADOS.
Todo se genera con un `random.Random` de semilla fija: dos ejecuciones dan exactamente lo mismo.
"""

import base64
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import product

from atenciones.models import Actividad
from organizacion.models import Area

SEMILLA = 20260930
VERSION_PERIODO = "demo-completo"
PERIODO_INICIO, PERIODO_TERMINO, DIAS_PERIODO = date(2026, 7, 1), date(2026, 9, 30), 91
MAX_POR_DIA = 7  # igual que atenciones.reglas.MAX_ACTIVIDADES_POR_DIA

# Rangos de cuerpo de RUT distintos de los del modo básico (15000001.. y 16000101..).
CUERPO_USUARIO = 17100001
CUERPO_VECINO = 18100001
VECINOS_POR_DELEGACION = 15

# PNG de 1x1 válido (firma real: pasa atenciones.evidencias.validar_archivo).
PNG_MINIMO = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)

A, P, R, N = (
    Actividad.VERIF_APROBADA,
    Actividad.VERIF_PENDIENTE,
    Actividad.VERIF_RECHAZADA,
    Actividad.VERIF_ANTECEDENTES,
)

# Cargos transversales (sin área, como en el modo básico) con sufijo "(demo)".
APOYO = "Apoyo Administrativo (demo)"
TERRITORIAL = "Territorial OO.CC. (demo)"
GESTOR = "Gestor Social (demo)"
PLANIFICACION = "Profesional Planificación y Control (demo)"
DISERCO = "Coordinador DISERCO (demo)"

# cargo -> [(ítem, ponderador del doc, meta trimestral del doc, meta individual de la demo)].
# Ítems con meta en % (80 %, 10 %) EXCLUIDOS: CalculoMetasService cuenta actividades aprobadas
# contra valor_objetivo para todo ítem (no entiende %), así que no serían coherentes.
# Territorial usa la tabla individual (sin "Soluciones al ingreso al Tubo", que es 30 % y en %).
# La meta individual de la demo es muy menor a la del doc porque la demo tiene 40-80 actividades
# por delegación y no ~1.600 al trimestre.
CARGOS = {
    APOYO: [
        ("Atención de usuario teléfono y presencial", 6, 240, 3),
        ("Llamadas preventivas a usuarios", 5, 90, 1),
        ("Informe de inventarios", 3, 1, 1),
        ("Informe a comunicaciones", 5, 12, 1),
        ("Emergencia", 5, 8, 1),
    ],
    TERRITORIAL: [
        ("Atención de usuario teléfono y presencial", 10, 45, 3),
        ("Visitas, reuniones con organizaciones", 15, 24, 2),
        ("Conformación de directivas definitiva", 25, 2, 1),
        ("Gestión de talleres y actividades", 15, 24, 1),
        ("Emergencia", 5, 8, 1),
    ],
    GESTOR: [
        ("Atención social a usuario presencial", 5, 360, 3),
        ("Visita social en terreno", 5, 48, 1),
        ("Entrega informe", 4, 120, 1),
        ("Entrega beneficio", 4, 32, 1),
        ("Emergencia", 5, 8, 1),
    ],
    PLANIFICACION: [
        ("Reunión semanal con el equipo", 4, 12, 2),
        ("Solución de problemas a usuarios particulares", 4, 8, 1),
        ("Emergencia", 5, 8, 1),
    ],
    DISERCO: [
        ("Informes", 3, 15, 1),
        ("Operativos", 4, 36, 2),
        ("Talleres", 5, 12, 1),
        ("Terreno", 4, 24, 1),
        ("Atención requerimiento usuario", 5, 24, 1),
        ("Emergencia", 5, 8, 1),
    ],
}

# Área de la delegación en la que trabaja cada cargo (las 4 áreas nacen con la delegación).
AREA_DEL_CARGO = {
    APOYO: Area.ORG_COMUNITARIA,
    TERRITORIAL: Area.ORG_COMUNITARIA,
    GESTOR: Area.SOCIAL,
    PLANIFICACION: Area.SEGURIDAD,
    DISERCO: Area.DISERCO,
}

# sufijo del identificador, parte local del correo, cargo (7 fichas por delegación)
FICHAS = [
    ("APO", "apoyo", APOYO),
    ("TE1", "territorial1", TERRITORIAL),
    ("TE2", "territorial2", TERRITORIAL),
    ("GS1", "gestor1", GESTOR),
    ("GS2", "gestor2", GESTOR),
    ("PYC", "planificacion", PLANIFICACION),
    ("DIS", "diserco", DISERCO),
]

# código (<= 10), nombre real + " (demo)", parte del correo, cumplimiento objetivo por ficha (en el
# orden de FICHAS, % antes del tope de 120) y banda de semáforo buscada (esperado 100 % al cierre:
# verde >= 100, ámbar >= 80, rojo < 80, según CalculoMetasService.FACTOR_SEMAFORO_AMBAR = 0,80).
DELEGACIONES = [
    ("DEMOCEN", "Centro (demo)", "centro", [127, 112, 104, 100, 118, 96, 108], "verde"),
    ("DEMOCOM", "Compañías (demo)", "companias", [118, 102, 125, 98, 106, 110, 100], "verde"),
    ("DEMOANT", "La Antena (demo)", "laantena", [98, 85, 70, 105, 88, 92, 74], "ambar"),
    ("DEMOAVM", "Avenida del Mar (demo)", "avdelmar", [92, 81, 100, 76, 96, 70, 84], "ambar"),
    ("DEMORUR", "Rural (demo)", "rural", [45, 60, 32, 70, 55, 82, 20], "rojo"),
    ("DEMOPAM", "La Pampa (demo)", "lapampa", [7, 38, 66, 52, 90, 28, 74], "rojo"),
]

# Catálogo del área Social (pestaña GES SOC): tipo de atención -> sub atenciones.
CATALOGO_SOCIAL = [
    (
        "Informes sociales",
        [
            "Informe aporte económico",
            "Informe aporte material",
            "Informe institución",
            "Exención pago aseo domiciliario",
        ],
    ),
    ("Gestión de subsidios", ["IPS", "PGU", "SAP", "SUF"]),
    ("Derivación", ["Orientación social", "Otros"]),
    ("Otras gestiones sociales", ["Orientación social", "Otros"]),
    ("Entrega emergencia", ["Acta de entrega"]),
    ("Otros", ["Otros"]),
]

NOMBRES = [
    "Camila", "Matías", "Valentina", "Benjamín", "Francisca", "Sebastián", "Javiera", "Nicolás",
    "Constanza", "Tomás", "Antonia", "Felipe", "Catalina", "Ignacio", "Fernanda", "Diego",
    "Daniela", "Cristóbal", "Paula", "Joaquín", "Marcela", "Rodrigo", "Ximena", "Hugo",
    "Pilar", "Bastián", "Lorena", "Gonzalo", "Isidora", "Mauricio",
]  # fmt: skip
APELLIDOS = [
    "Rojas", "Fuentes", "Soto", "Vergara", "Araya", "Pizarro", "Pérez", "Núñez", "Castillo",
    "Mora", "Tapia", "Leiva", "Muñoz", "Silva", "Vidal", "Ortiz", "Salinas", "Cortés",
    "Herrera", "Bravo", "Navarro", "Ríos", "Campos", "Paredes", "Godoy", "Sepúlveda",
    "Molina", "Contreras", "Zúñiga", "Carrasco", "Bustos", "Figueroa", "Olivares", "Cáceres",
]  # fmt: skip
SECTORES = [
    "Sector Norte", "Sector Costero", "Villa Las Palmas", "Sector Alto", "Villa El Sol",
    "Sector Poniente", "Barrio Los Jardines", "Sector Oriente", "Villa Las Dunas",
    "Sector Cordillera", "Población Las Rosas", "Sector Quebrada",
]  # fmt: skip
JUNTAS = [
    "Los Aromos", "El Mirador", "Las Gaviotas", "Santa Rosa Norte", "Parque Poniente",
    "Los Naranjos", "Vista Hermosa", "Las Dunas", "El Sauce", "Los Aguiluchos",
    "Villa Esperanza", "Brisas del Mar", "Los Jazmines", "Altos del Valle", "El Faro",
    "Nuevo Amanecer", "Las Acacias", "Costanera Sur",
]  # fmt: skip
CALLES = [
    "Av. Los Alerces", "Calle Las Camelias", "Pasaje El Roble", "Calle Los Copihues",
    "Av. del Parque", "Pasaje Las Gaviotas", "Calle Los Almendros", "Pasaje Los Lirios",
    "Av. Costanera", "Calle Los Quillayes",
]  # fmt: skip

# (descripción, acción) con {sector}, {calle} y {junta} (secciones 7 y 8 del doc).
G = [
    ("Solicitud de reunión por vehículos mal estacionados en {calle}", "Gestionar reunión"),
    ("Solicitud de poda en {sector}", "Gestionar poda"),
    ("Consulta sobre proyectos del GORE", "Gestión con gestora del GORE"),
    (
        "Salida a terreno por solicitud de la junta de vecinos {junta} por corte de calle {calle}",
        "Levantamiento de información",
    ),
    ("Participación en jornadas recreativas en {sector}", "Gestión de talleres y actividades"),
    (
        "Solicitud de orientación trámite actualización de directiva de {junta}",
        "Orientación telefónica",
    ),
]
TEXTOS_POR_ITEM = {
    "Atención de usuario teléfono y presencial": [G[0], G[1], G[2], G[5]],
    "Llamadas preventivas a usuarios": [
        ("Llamada preventiva a vecinos de {sector} por aviso de {calle}", "Llamada telefónica")
    ],
    "Visitas, reuniones con organizaciones": [
        G[3],
        (
            "Reunión con la directiva de {junta} por proyecto vecinal",
            "Levantamiento de información",
        ),
    ],
    "Conformación de directivas definitiva": [
        ("Elección de directiva definitiva de {junta}", "Orientación a la directiva"),
        G[5],
    ],
    "Gestión de talleres y actividades": [
        G[4],
        ("Taller de alfabetización digital para adultos mayores de {junta}", "Coordinar taller"),
    ],
    "Atención social a usuario presencial": [
        ("Atención social presencial por consulta de beneficios en {sector}", "Orientación social")
    ],
    "Visita social en terreno": [
        ("Visita social a vecino de {calle}, {sector}", "Visita domiciliaria")
    ],
    "Entrega informe": [("Entrega de informe social a vecino de {sector}", "Entrega de informe")],
    "Entrega beneficio": [("Entrega de beneficio a vecino de {sector}", "Acta de entrega")],
    "Reunión semanal con el equipo": [
        ("Reunión semanal de coordinación del equipo de la delegación", "Acta de reunión")
    ],
    "Operativos": [("Operativo de limpieza en {sector}", "Coordinar operativo")],
    "Terreno": [(G[3][0], G[3][1])],
}
TEXTOS_GENERALES = G
TEXTOS_TUBO = [
    ("Solicitud de iluminación al final de {calle}", "Derivado a Sección Alumbrado Público"),
    ("Repintado de demarcación frente a la junta de vecinos {junta}", "Derivado a Tránsito"),
    ("Solicitud de poda en {sector}", "Derivado a DISERCO/Sección Aseo"),
    ("Retiro de escombros en {calle}", "Derivado a DISERCO/Sección Aseo"),
    (
        "Maquinaria pesada para despeje de camino en {sector}",
        "Derivado a DISERCO/Maquinaria",
    ),
    (
        "Taller de alfabetización digital para adultos mayores de {junta}",
        "Coordinado con Adulto Mayor",
    ),
]
OBS_VERIFICACION = {
    A: "Evidencia revisada y conforme (dato demo).",
    R: "No se identifica la actividad en la imagen verificadora (dato demo).",
    N: "Se solicitan antecedentes del solicitante y una imagen legible (dato demo).",
}


def reescalar(pesos):
    """Ponderadores proporcionales que suman exactamente 100,00 (el último absorbe el redondeo)."""
    total = sum(pesos)
    cuota = Decimal("0.01")
    parciales = [(Decimal(p) * 100 / total).quantize(cuota, ROUND_HALF_UP) for p in pesos[:-1]]
    return parciales + [Decimal("100.00") - sum(parciales)]


def ponderadores(cargo):
    return reescalar([peso for _n, peso, _m, _i in CARGOS[cargo]])


def conteos_para(cargo, objetivo):
    """Aprobadas por ítem cuyo cumplimiento ponderado queda lo más cerca posible de `objetivo`."""
    pesos = [float(p) for p in ponderadores(cargo)]
    metas = [meta for _n, _p, _m, meta in CARGOS[cargo]]
    mejor = None
    for combo in product(*[range(0, int(m * 1.6) + 2) for m in metas]):
        cumplimiento = sum(p * n / m for p, n, m in zip(pesos, combo, metas))
        clave = (round(abs(cumplimiento - objetivo), 6), sum(combo), combo)
        if mejor is None or clave < mejor:
            mejor = clave
    return list(mejor[2])


def cumplimiento_de(cargo, conteos):
    """Cumplimiento computable (tope 120 %) como lo calcula CalculoMetasService."""
    metas = [meta for _n, _p, _m, meta in CARGOS[cargo]]
    bruto = sum(p * n / m for p, n, m in zip(ponderadores(cargo), conteos, metas))
    return min(bruto, Decimal("120"))


@dataclass
class Registro:
    ident: str
    tipo_registro: str
    item: int
    verif: str
    vecino: object  # índice del vecino de la delegación; None = sin contacto
    territorio: int
    descripcion: str = ""
    accion: str = ""
    fecha: datetime = None
    tubo: str = ""  # "" o estado final de la solicitud del Tubo
    evidencia: bool = False
    pasa_por_antecedentes: bool = False
    desde_delegado: bool = False
    verificador: str = "delegado"
    atencion: tuple = None  # (índice de tipo, índice de sub atención) del catálogo social
    numero: int = 0
    dias: tuple = ()  # desfases en días: inicial, proceso, cierre, compromiso, verificación
    via_pendiente: bool = False


@dataclass
class PlanDelegacion:
    codigo: str
    nombre: str
    slug: str
    banda: str
    territorios: list
    delegado: tuple  # (nombre, cuerpo RUT)
    encargado: tuple
    fichas: list  # (identificador, nombre, correo local, cuerpo RUT, cargo)
    vecinos: list  # (cuerpo RUT, nombres, apellidos, teléfono, dirección)
    juntas: list  # (número de registro, nombre, índice de territorio, presidente, teléfono)
    miembros: list  # (índice de junta, índice de vecino, cargo)
    objetivos: list = field(default_factory=list)
    registros: list = field(default_factory=list)


def _persona(rng):
    return f"{rng.choice(NOMBRES)} {rng.choice(APELLIDOS)} {rng.choice(APELLIDOS)}"


def _texto(rng, plantillas, contexto):
    descripcion, accion = rng.choice(plantillas)
    return descripcion.format(**contexto), accion


def armar_plan():
    """Plan completo y determinista de las 6 delegaciones."""
    rng = random.Random(SEMILLA)
    habiles = [
        PERIODO_INICIO + timedelta(days=i)
        for i in range(DIAS_PERIODO)
        if (PERIODO_INICIO + timedelta(days=i)).weekday() < 5
    ]
    cuerpo_usuario, cuerpo_vecino, n_telefono = CUERPO_USUARIO, CUERPO_VECINO, 1
    planes = []
    for i_del, (codigo, nombre, slug, objetivos, banda) in enumerate(DELEGACIONES):
        sigla = codigo[4:]
        territorios = [f"{s} (demo)" for s in rng.sample(SECTORES, 2)]
        delegado = (_persona(rng), cuerpo_usuario)
        encargado = (_persona(rng), cuerpo_usuario + 1)
        cuerpo_usuario += 2
        fichas = []
        for sufijo, correo, cargo in FICHAS:
            fichas.append((f"DEMO-{sigla}-{sufijo}", _persona(rng), correo, cuerpo_usuario, cargo))
            cuerpo_usuario += 1
        vecinos = []
        for i in range(VECINOS_POR_DELEGACION):
            # Los 3 últimos no tienen teléfono (los 9 primeros son los socios de las juntas).
            telefono = "" if i >= VECINOS_POR_DELEGACION - 3 else f"+56955{n_telefono:06d}"
            n_telefono += 1
            vecinos.append(
                (
                    cuerpo_vecino,
                    rng.choice(NOMBRES),
                    f"{rng.choice(APELLIDOS)} {rng.choice(APELLIDOS)}",
                    telefono,
                    f"{rng.choice(CALLES)} {rng.randint(100, 2900)}",
                )
            )
            cuerpo_vecino += 1
        n_juntas = 2 + i_del % 2
        nombres_juntas = rng.sample(JUNTAS, n_juntas)
        miembros = []
        for i in range(9):
            if i < n_juntas:
                cargo = "presidente"
            elif i < n_juntas + 2:
                cargo = "secretario"
            else:
                cargo = "socio"
            miembros.append((i % n_juntas, i, cargo))
        juntas = []
        for j, nombre_junta in enumerate(nombres_juntas):
            i_presidente = next(i for jj, i, c in miembros if jj == j and c == "presidente")
            presidente = f"{vecinos[i_presidente][1]} {vecinos[i_presidente][2]}"
            juntas.append(
                (
                    f"DEMO-{sigla}-{j + 1:02d}",
                    f"Junta de Vecinos {nombre_junta} (demo)",
                    j % 2,
                    presidente,
                    vecinos[i_presidente][3],
                )
            )
        plan = PlanDelegacion(
            codigo, nombre, slug, banda, territorios, delegado, encargado, fichas, vecinos,
            juntas, miembros, objetivos,
        )  # fmt: skip
        plan.registros = _registros(rng, plan, habiles)
        planes.append(plan)
    return planes


def _registros(rng, plan, habiles):
    con_telefono = [i for i, v in enumerate(plan.vecinos) if v[3]]
    sin_telefono = [i for i, v in enumerate(plan.vecinos) if not v[3]]
    registros = []
    idents = [f[0] for f in plan.fichas]
    cargo_de = {f[0]: f[4] for f in plan.fichas}

    def nuevo(ident, tipo, verif, **extra):
        cargo = cargo_de[ident]
        item = extra.pop("item", rng.randrange(len(CARGOS[cargo])))
        vecino = extra.pop("vecino", rng.choice(con_telefono))
        registro = Registro(ident, tipo, item, verif, vecino, rng.randrange(2), **extra)
        if AREA_DEL_CARGO[cargo] == Area.SOCIAL:
            tipo_atencion = rng.randrange(len(CATALOGO_SOCIAL))
            registro.atencion = (
                tipo_atencion,
                rng.randrange(len(CATALOGO_SOCIAL[tipo_atencion][1])),
            )
        registros.append(registro)
        return registro

    # 1. Aprobadas que cuentan, según el cumplimiento buscado de cada funcionario.
    for (ident, _nombre, _correo, _cuerpo, cargo), objetivo in zip(plan.fichas, plan.objetivos):
        for item, cantidad in enumerate(conteos_para(cargo, objetivo)):
            for _ in range(cantidad):
                nuevo(ident, Actividad.ACTIVIDAD, A, item=item)
    cuentan = len(registros)
    # 2. Aprobadas que NO ponderan (sin teléfono del vecino o sin contacto).
    for k in range(3):
        ident = rng.choice(idents[:5] + idents[6:])
        nuevo(ident, Actividad.ACTIVIDAD, A, vecino=rng.choice(sin_telefono) if k < 2 else None)
    # 3. Gestiones sociales (no cuentan en el avance) de los dos gestores.
    for ident in idents[3:5]:
        for verif in rng.sample([A, P, A, N], rng.randint(2, 3)):
            nuevo(ident, Actividad.GESTION_SOCIAL, verif)
    # 4. Pendientes, rechazadas y con antecedentes.
    base = len(registros)
    extras = max(10, rng.randint(54, 76) - base)
    extras = min(extras, 78 - base)
    verifs = [P] * round(extras * 0.5) + [R] * round(extras * 0.25)
    verifs += [N] * (extras - len(verifs))
    rng.shuffle(verifs)
    pendientes = []
    for k, verif in enumerate(verifs):
        pendientes.append(nuevo(idents[(k + rng.randrange(7)) % 7], Actividad.ACTIVIDAD, verif))
    # 5. Solicitudes del Tubo: ~11 % pendientes, 44 % en proceso, 44 % realizadas.
    total = len(registros)
    reales, en_proceso = (3, 3) if total < 62 else (4, 4)
    cuentan_ok = [r for r in registros[:cuentan] if r.ident not in (idents[0],)]
    for registro in rng.sample(cuentan_ok, reales):
        registro.tubo = Actividad.REALIZADO
    estados = [Actividad.PENDIENTE] + [Actividad.EN_PROCESO] * en_proceso
    for registro, estado in zip(rng.sample(pendientes, len(estados)), estados):
        registro.tubo = estado
    tubo = [r for r in registros if r.tubo]
    for registro in rng.sample(tubo, 2):
        registro.desde_delegado = True
    # 6. Evidencia (~70 %): primero las aprobadas que cuentan; sin ella, rechazadas/antecedentes.
    orden = sorted(
        range(total),
        key=lambda i: (
            0 if registros[i].verif == A else 1,
            1 if registros[i].verif in (R, N) else 0,
            rng.random(),
        ),
    )
    for i in orden[: round(total * 0.70)]:
        registros[i].evidencia = True
    for registro in rng.sample([r for r in registros if r.verif == A], 3):
        registro.pasa_por_antecedentes = True
    # 7. Textos, fechas, verificador y desfases.
    por_dia = {}
    for registro in registros:
        ficha = next(f for f in plan.fichas if f[0] == registro.ident)
        item = CARGOS[ficha[4]][registro.item][0]
        contexto = {
            "sector": plan.territorios[registro.territorio].replace(" (demo)", ""),
            "calle": rng.choice(CALLES),
            "junta": rng.choice(plan.juntas)[1]
            .replace("Junta de Vecinos ", "")
            .replace(" (demo)", ""),
        }
        plantillas = TEXTOS_TUBO if registro.tubo else TEXTOS_POR_ITEM.get(item, TEXTOS_GENERALES)
        registro.descripcion, registro.accion = _texto(rng, plantillas, contexto)
        while True:
            dia = rng.choice(habiles)
            if por_dia.get((registro.ident, dia), 0) < MAX_POR_DIA:
                break
        por_dia[(registro.ident, dia)] = por_dia.get((registro.ident, dia), 0) + 1
        registro.fecha = datetime(dia.year, dia.month, dia.day, rng.randint(8, 17), rng.choice((0, 15, 30, 45)))  # fmt: skip
        registro.verificador = rng.choice(("delegado", "encargado"))
        registro.via_pendiente = rng.random() < 0.5
        registro.dias = (
            rng.randint(1, 3),
            rng.randint(1, 4),
            rng.randint(3, 8),
            rng.randint(12, 35),
            rng.randint(1, 5),
        )
    registros.sort(key=lambda r: (r.fecha, r.ident))
    contador = {}
    for registro in registros:
        contador[registro.ident] = contador.get(registro.ident, 0) + 1
        registro.numero = contador[registro.ident]
    return registros
