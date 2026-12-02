"""Carga datos ficticios de demostración (solo para demo o evaluación).

Uso: definir DEMO_CLAVE en el entorno (.env) y ejecutar `python manage.py cargar_demo`.
Es idempotente (get_or_create sobre claves naturales), nunca cambia la clave de un usuario
existente y solo toca datos demo: correos @terriia.test, funcionarios DEMO-* y delegaciones DEMO*.

Con `--completo` carga además 6 delegaciones con el trimestre 01-07-2026 a 30-09-2026 (cargos,
ítems, metas, juntas, vecinos y actividades de la Matriz SGR; ver core/management/commands/
_demo_completo.py y docs/datos-semilla-matriz-sgr.md). `--borrar` (alias `--reset`) borra todo
lo demo, básico y completo, y vuelve a cargar. Solo para SQLite local o ambientes de demo.
"""

import os
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError
from django.utils import timezone

from atenciones import evidencias, reglas
from atenciones.models import (
    Actividad,
    ActividadHistorial,
    Comentario,
    ContadorCodigoActividad,
    Evidencia,
    HistorialVerificacion,
    SubAtencion,
    TipoAtencion,
    VisitaTerreno,
)
from core.management.commands import _demo_completo as completo
from core.models import Auditoria, Rol
from core.validators import calcular_dv
from metas.models import (
    FelicitacionReclamo,
    Item,
    MetaDelegacion,
    MetaIndividual,
    Periodo,
    RecalibracionMeta,
)
from organizacion.models import Area, Cargo, Delegacion
from personas.models import Funcionario, Usuario
from territorio.models import JuntaVecinos, MiembroJunta, Territorio, Vecino

DOMINIO = "@terriia.test"
PREFIJO_FUNCIONARIO = "DEMO-"
PREFIJO_DELEGACION = "DEMO"
VERSION_PERIODO = "demo"
DIAS_PERIODO = 30

# codigo, nombre, territorio
DELEGACIONES = [
    ("DEMON", "Delegación Norte Demo", "Villa Los Aromos"),
    ("DEMOS", "Delegación Sur Demo", "Población El Sauce"),
    ("DEMOC", "Delegación Centro Demo", "Barrio Pedro de Valdivia"),
]

# cargo -> [(item, ponderador, meta individual)]; los ponderadores de cada cargo suman 100.
CARGOS = {
    "Promotor social (demo)": [
        ("Visita domiciliaria (demo)", "60.00", "10.00"),
        ("Taller comunitario (demo)", "40.00", "5.00"),
    ],
    "Gestor territorial (demo)": [
        ("Reunión con junta de vecinos (demo)", "50.00", "8.00"),
        ("Operativo en terreno (demo)", "50.00", "4.00"),
    ],
}

# (rol, parte local del correo, cuerpo del RUT, índice de delegación o None, ficha o None)
USUARIOS = [
    (Rol.ADMINISTRADOR, "admin.demo", 15000001, None, None),
    (Rol.JEFE_DELEGACIONES, "jefe.demo", 15000002, None, None),
    (Rol.ALCALDESA, "alcaldesa.demo", 15000003, None, None),
    (Rol.DELEGADO_TERRITORIAL, "delegado.demo", 15000004, 0, None),
    (Rol.ENCARGADO_AREA, "encargado.demo", 15000005, 0, None),
    (Rol.FUNCIONARIO, "funcionario.demo", 15000006, 0, "DEMO-FUN1"),
    (Rol.FUNCIONARIO, "funcionario2.demo", 15000007, 1, "DEMO-FUN2"),
    (Rol.FUNCIONARIO, "funcionario3.demo", 15000008, 2, "DEMO-FUN3"),
]

# identificador, nombre, índice de delegación, cargo
FUNCIONARIOS = [
    ("DEMO-FUN1", "Camila Rojas Fuentes", 0, "Promotor social (demo)"),
    ("DEMO-FUN2", "Matías Soto Vergara", 1, "Promotor social (demo)"),
    ("DEMO-FUN3", "Valentina Araya Pizarro", 2, "Gestor territorial (demo)"),
]

# Vecinos por delegación (cada delegación atiende solo a los suyos). El 3.º no tiene teléfono.
VECINOS = [
    [
        ("Ana", "Pérez Núñez", "+56911110001"),
        ("Luis", "Castillo Mora", "+56911110002"),
        ("Rosa", "Tapia Leiva", ""),
    ],
    [
        ("Jorge", "Muñoz Silva", "+56911110003"),
        ("Carmen", "Vidal Ortiz", "+56911110004"),
        ("Pedro", "Salinas Cortés", ""),
    ],
    [
        ("María", "Herrera Bravo", "+56911110005"),
        ("Felipe", "Navarro Ríos", "+56911110006"),
        ("Gloria", "Campos Paredes", ""),
    ],
]
CUERPO_VECINO = 16000101

A, P, R, N = (
    Actividad.VERIF_APROBADA,
    Actividad.VERIF_PENDIENTE,
    Actividad.VERIF_RECHAZADA,
    Actividad.VERIF_ANTECEDENTES,
)
ACT, GS = Actividad.ACTIVIDAD, Actividad.GESTION_SOCIAL
# Plan por funcionario: (verificación, índice de ítem, tipo de registro, índice de vecino).
# Con las metas de arriba, F1 queda en verde, F2 en ámbar y F3 en rojo frente al 50% esperado
# de un período recién creado por este comando.
PLAN = {
    "DEMO-FUN1": [(A, 0, ACT, i % 2) for i in range(8)]
    + [(A, 1, ACT, i % 2) for i in range(4)]
    + [(P, 0, ACT, 0), (P, 0, ACT, 2), (R, 0, ACT, 1), (N, 1, ACT, 1), (P, 0, GS, 0)],
    "DEMO-FUN2": [(A, 0, ACT, i % 2) for i in range(5)]
    + [(A, 1, ACT, i % 2) for i in range(2)]
    + [(P, 0, ACT, 0), (P, 1, ACT, 2), (R, 0, ACT, 1), (A, 1, GS, 1)],
    "DEMO-FUN3": [(A, 0, ACT, i % 2) for i in range(2)]
    + [(A, 1, ACT, 0)]
    + [(P, 0, ACT, 0), (P, 1, ACT, 2), (P, 0, ACT, 1), (N, 0, ACT, 1)],
}


def rut(cuerpo):
    return f"{cuerpo}-{calcular_dv(cuerpo)}"


class Resumen:
    """Cuenta filas creadas y ya existentes por tipo."""

    def __init__(self):
        self.creados, self.existentes = {}, {}

    def anotar(self, nombre, creado):
        destino = self.creados if creado else self.existentes
        destino[nombre] = destino.get(nombre, 0) + 1

    def nombres(self):
        return list(dict.fromkeys(list(self.creados) + list(self.existentes)))


class Command(BaseCommand):
    help = (
        "Carga datos ficticios de demostración (solo demo/evaluación). Requiere DEMO_CLAVE en el "
        "entorno. Es idempotente y no toca datos que no sean demo."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--borrar",
            "--reset",
            dest="borrar",
            action="store_true",
            help="Borra los datos demo (@terriia.test, DEMO-*, DEMO*) antes de cargarlos.",
        )
        parser.add_argument(
            "--completo",
            action="store_true",
            help="Además de los datos básicos, carga 6 delegaciones con un trimestre completo "
            "(cargos, metas, juntas, vecinos y ~60 actividades por delegación).",
        )

    def handle(self, *args, **opciones):
        clave = self._leer_clave()
        self.resumen = Resumen()
        self.hoy = timezone.localdate()
        self.completo = opciones["completo"]
        try:
            with transaction.atomic():
                if opciones["borrar"]:
                    self._borrar()
                    self.stdout.write("Datos demo anteriores borrados.")
                self._cargar(clave)
                if self.completo:
                    self._cargar_completo(clave)
        except ProtectedError as error:
            raise CommandError(
                "No se pudo borrar: hay datos no demo que dependen de los datos demo "
                f"({error.args[0]})."
            )
        self._informar()

    # --- clave -----------------------------------------------------------------------------
    def _leer_clave(self):
        clave = os.getenv("DEMO_CLAVE", "")
        if len(clave) < 8:
            raise CommandError(
                "Define la variable de entorno DEMO_CLAVE (mínimo 8 caracteres) en el .env "
                "antes de ejecutar cargar_demo."
            )
        try:
            validate_password(clave)
        except ValidationError as error:
            raise CommandError(
                "DEMO_CLAVE no cumple las reglas de contraseña: " + " ".join(error.messages)
            )
        return clave

    # --- carga -----------------------------------------------------------------------------
    def _cargar(self, clave):
        delegaciones = self._delegaciones()
        items = self._cargos_e_items()
        funcionarios = self._funcionarios(delegaciones)
        usuarios = self._usuarios(clave, delegaciones, funcionarios)
        periodo = self._periodo()
        self._metas(periodo, delegaciones, funcionarios, items)
        vecinos = self._vecinos(delegaciones)
        self._actividades(periodo, delegaciones, funcionarios, items, vecinos, usuarios)
        self._felicitacion(funcionarios["DEMO-FUN1"], usuarios["jefe.demo"])

    def _obtener(self, nombre, modelo, buscar, defaults=None):
        objeto, creado = modelo.objects.get_or_create(**buscar, defaults=defaults or {})
        self.resumen.anotar(nombre, creado)
        return objeto

    def _delegaciones(self):
        resultado = []
        for codigo, nombre, territorio in DELEGACIONES:
            delegacion = self._obtener(
                "Delegaciones", Delegacion, {"codigo": codigo}, {"nombre": nombre}
            )
            self._obtener(
                "Territorios", Territorio, {"delegacion": delegacion, "nombre": territorio}
            )
            resultado.append(delegacion)
        return resultado

    def _cargos_e_items(self):
        self.cargos, items = {}, {}
        for nombre_cargo, filas in CARGOS.items():
            cargo = self._obtener("Cargos", Cargo, {"nombre": nombre_cargo, "area": None})
            self.cargos[nombre_cargo] = cargo
            items[nombre_cargo] = [
                self._obtener(
                    "Ítems", Item, {"cargo": cargo, "nombre": nombre}, {"ponderador": ponderador}
                )
                for nombre, ponderador, _meta in filas
            ]
        return items

    def _funcionarios(self, delegaciones):
        resultado = {}
        for ident, nombre, idx, cargo in FUNCIONARIOS:
            funcionario = self._obtener(
                "Funcionarios",
                Funcionario,
                {"identificador_inst": ident},
                {"nombre": nombre, "cargo": self.cargos[cargo], "delegacion": delegaciones[idx]},
            )
            if (
                funcionario.cargo_id != self.cargos[cargo].pk
                or funcionario.delegacion_id != delegaciones[idx].pk
            ):
                raise CommandError(
                    f"El funcionario {ident} ya existe con otro cargo o delegación. "
                    "Ejecuta cargar_demo --borrar para recrear los datos demo."
                )
            resultado[ident] = funcionario
        return resultado

    def _usuarios(self, clave, delegaciones, funcionarios):
        usuarios = {}
        for nombre_rol, local, cuerpo, idx, ficha in USUARIOS:
            usuarios[local] = self._usuario(
                clave,
                nombre_rol,
                local,
                cuerpo,
                funcionarios[ficha] if ficha else None,
                delegaciones[idx] if idx is not None else None,
            )
        return usuarios

    def _usuario(self, clave, nombre_rol, local, cuerpo, funcionario, delegacion):
        email = f"{local}{DOMINIO}"
        usuario = Usuario.objects.filter(email=email).first()
        if usuario:
            self.resumen.anotar("Usuarios", False)
        else:
            while Usuario.objects.filter(rut=rut(cuerpo)).exists():
                cuerpo += 100  # RUT ocupado por otro usuario: se usa el siguiente libre
            usuario = Usuario.objects.create_user(
                email=email,
                rut=rut(cuerpo),
                password=clave,
                rol=Rol.objects.get(nombre=nombre_rol),
                funcionario=funcionario,
                delegacion=delegacion,
            )
            self.resumen.anotar("Usuarios", True)
        return usuario

    def _periodo(self):
        periodo = Periodo.objects.filter(estado=Periodo.VIGENTE).order_by("-fecha_inicio").first()
        self.resumen.anotar("Períodos", periodo is None)
        if periodo is None:
            periodo = Periodo.objects.create(
                fecha_inicio=self.hoy - timedelta(days=DIAS_PERIODO // 2 - 1),
                fecha_termino=self.hoy + timedelta(days=DIAS_PERIODO // 2),
                dias_computables=DIAS_PERIODO,
                estado=Periodo.VIGENTE,
                version_parametros=VERSION_PERIODO,
            )
        return periodo

    def _metas(self, periodo, delegaciones, funcionarios, items):
        for ident, _nombre, idx, cargo in FUNCIONARIOS:
            for item, (_n, _pond, objetivo) in zip(items[cargo], CARGOS[cargo]):
                meta_delegacion = self._obtener(
                    "Metas de delegación",
                    MetaDelegacion,
                    {"item": item, "delegacion": delegaciones[idx], "periodo": periodo},
                    {"valor_objetivo_total": objetivo},
                )
                self._obtener(
                    "Metas individuales",
                    MetaIndividual,
                    {"meta_delegacion": meta_delegacion, "funcionario": funcionarios[ident]},
                    {"valor_objetivo": objetivo, "unidad": "actividades"},
                )

    def _vecinos(self, delegaciones):
        vecinos, cuerpo = [], CUERPO_VECINO
        for grupo, delegacion in zip(VECINOS, delegaciones):
            fila = []
            for nombres, apellidos, telefono in grupo:
                vecino = self._obtener(
                    "Vecinos",
                    Vecino,
                    {"rut": rut(cuerpo)},
                    {
                        "nombres": nombres,
                        "apellidos": apellidos,
                        "telefono": telefono,
                        "delegacion": delegacion,
                    },
                )
                fila.append(self._fijar_delegacion(vecino, delegacion))
                cuerpo += 1
            vecinos.append(fila)
        return vecinos

    @staticmethod
    def _fijar_delegacion(vecino, delegacion):
        """El vecino queda en la delegación que lo atiende (HU27). Un vecino demo cargado antes
        de existir el campo se completa; nunca se cambia una delegación ya asignada."""
        if vecino.delegacion_id is None:
            vecino.delegacion = delegacion
            vecino.save(update_fields=["delegacion"])
        return vecino

    def _fecha(self, periodo, numero):
        """Fecha pasada dentro del período (no valida cierre de semana: es dato histórico)."""
        ultimo = min(self.hoy - timedelta(days=1), periodo.fecha_termino)
        dia = max(ultimo - timedelta(days=numero % 13), periodo.fecha_inicio)
        hora = time(8 + (numero // 13) % 9, 0)
        return timezone.make_aware(datetime.combine(dia, hora))

    def _actividades(self, periodo, delegaciones, funcionarios, items, vecinos, usuarios):
        revisor = usuarios["delegado.demo"]
        for ident, _nombre, idx, cargo in FUNCIONARIOS:
            funcionario = funcionarios[ident]
            area = Area.objects.filter(delegacion=delegaciones[idx], nombre=Area.SOCIAL).first()
            territorio = Territorio.objects.get(
                delegacion=delegaciones[idx], nombre=DELEGACIONES[idx][2]
            )
            for numero, (verif, i_item, tipo, i_vecino) in enumerate(PLAN[ident], start=1):
                descripcion = f"Registro demo {ident} n.° {numero}"
                if Actividad.objects.filter(funcionario=funcionario, descripcion=descripcion):
                    self.resumen.anotar("Actividades", False)
                    continue
                vecino = vecinos[idx][i_vecino]
                item = items[cargo][i_item]
                try:
                    reglas.validar_consistencia(
                        funcionario, item, area=area, territorio=territorio, vecino=vecino
                    )
                except ValidationError as error:
                    raise CommandError(
                        f"Los datos existentes chocan con los demo ({error.message_dict}). "
                        "Ejecuta cargar_demo --borrar para recrearlos."
                    )
                primera = numero == 1 and ident == "DEMO-FUN1"
                datos = {}
                if primera:
                    # Seguimiento: solicitada por el delegado, en proceso y con compromiso.
                    datos = {
                        "origen": Actividad.ORIGEN_DELEGADO,
                        "delegado_solicitante": revisor,
                        "prioridad": "alta",
                        "responsable": funcionario,
                        "estado": Actividad.EN_PROCESO,
                        "fecha_estado": timezone.now(),
                        "usuario_cambio": revisor,
                        "fecha_compromiso": self.hoy + timedelta(days=5),
                    }
                actividad = Actividad(
                    tipo_registro=tipo,
                    funcionario=funcionario,
                    item=item,
                    vecino=vecino,
                    territorio=territorio,
                    area=area,
                    fecha=self._fecha(periodo, numero),
                    descripcion=descripcion,
                    accion="Atención en terreno (dato ficticio)",
                    contacto=f"{vecino.nombres} {vecino.apellidos}" if vecino.telefono else "",
                    telefono=vecino.telefono,
                    estado_verificacion=verif,
                    **datos,
                )
                actividad.pondera, actividad.motivo_no_pondera = reglas.calcular_ponderacion(
                    vecino=vecino, contacto=actividad.contacto, telefono=actividad.telefono
                )
                actividad.save()
                self.resumen.anotar("Actividades", True)
                if verif != P:
                    HistorialVerificacion.objects.create(
                        actividad=actividad,
                        usuario=revisor,
                        estado_anterior=P,
                        estado_nuevo=verif,
                        observacion="Revisión de demostración.",
                    )
                if primera:
                    Comentario.objects.create(
                        actividad=actividad,
                        usuario=revisor,
                        texto="Por favor coordinar la visita con la junta de vecinos.",
                    )
                    self.resumen.anotar("Comentarios", True)

    def _felicitacion(self, funcionario, autoriza):
        self._obtener(
            "Felicitaciones/reclamos",
            FelicitacionReclamo,
            {
                "funcionario": funcionario,
                "tipo": FelicitacionReclamo.FELICITACION,
                "motivo": "Felicitación demo por buena atención",
            },
            {"usuario_autoriza": autoriza},
        )

    # --- carga completa (--completo) -------------------------------------------------------
    def _validado(self, nombre, modelo, buscar, defaults=None):
        """Como get_or_create, pero valida con full_clean() antes de guardar (sin bulk_create)."""
        objeto = modelo.objects.filter(**buscar).first()
        if objeto is not None:
            self.resumen.anotar(nombre, False)
            return objeto
        objeto = modelo(**buscar, **(defaults or {}))
        objeto.full_clean()
        objeto.save()
        self.resumen.anotar(nombre, True)
        return objeto

    def _cargar_completo(self, clave):
        if self.hoy <= completo.PERIODO_TERMINO:
            raise CommandError(
                "--completo carga un trimestre ya terminado "
                f"({completo.PERIODO_TERMINO:%d-%m-%Y}); la fecha de hoy es anterior."
            )
        periodo = self._periodo_completo()
        catalogo = self._catalogo_social()
        items = self._cargos_e_items_completos()
        for plan in completo.armar_plan():
            self._delegacion_completa(plan, periodo, catalogo, items, clave)

    def _periodo_completo(self):
        buscar = {
            "fecha_inicio": completo.PERIODO_INICIO,
            "fecha_termino": completo.PERIODO_TERMINO,
        }
        # Cerrado: ya terminó y solo puede haber un período vigente (el del modo básico).
        return self._validado(
            "Períodos",
            Periodo,
            buscar,
            {
                "dias_computables": completo.DIAS_PERIODO,
                "estado": Periodo.CERRADO,
                "version_parametros": completo.VERSION_PERIODO,
            },
        )

    def _catalogo_social(self):
        """Tipos y sub atenciones del área Social; si ya existen con ese nombre se reutilizan."""
        catalogo = []
        for nombre_tipo, subs in completo.CATALOGO_SOCIAL:
            tipo = TipoAtencion.objects.filter(area=Area.SOCIAL, nombre__iexact=nombre_tipo).first()
            if tipo is None:
                tipo = self._validado(
                    "Tipos de atención", TipoAtencion, {"area": Area.SOCIAL, "nombre": nombre_tipo}
                )
            else:
                self.resumen.anotar("Tipos de atención", False)
            sub_atenciones = []
            for nombre_sub in subs:
                sub = SubAtencion.objects.filter(tipo_atencion=tipo, nombre__iexact=nombre_sub)
                if sub.exists():
                    self.resumen.anotar("Sub atenciones", False)
                    sub_atenciones.append(sub.first())
                else:
                    sub_atenciones.append(
                        self._validado(
                            "Sub atenciones",
                            SubAtencion,
                            {"tipo_atencion": tipo, "nombre": nombre_sub},
                        )
                    )
            catalogo.append((tipo, sub_atenciones))
        return catalogo

    def _cargos_e_items_completos(self):
        self.cargos_completos, items = {}, {}
        for nombre_cargo, filas in completo.CARGOS.items():
            cargo = self._validado("Cargos", Cargo, {"nombre": nombre_cargo, "area": None})
            self.cargos_completos[nombre_cargo] = cargo
            items[nombre_cargo] = [
                self._validado(
                    "Ítems",
                    Item,
                    {"cargo": cargo, "nombre": fila[0]},
                    {"ponderador": ponderador, "tipo_meta": Item.CONTEO},
                )
                for fila, ponderador in zip(filas, completo.ponderadores(nombre_cargo))
            ]
        return items

    def _delegacion_completa(self, plan, periodo, catalogo, items, clave):
        delegacion = Delegacion.objects.filter(codigo=plan.codigo).first()
        creada = delegacion is None
        if creada:
            delegacion = Delegacion(codigo=plan.codigo, nombre=plan.nombre)
            delegacion.full_clean()
            delegacion.save()  # al crearla nacen sus 4 áreas (HU17)
        for _ in Area.NOMBRES:
            self.resumen.anotar("Áreas", creada)
        self.resumen.anotar("Delegaciones", creada)
        areas = {a.nombre: a for a in delegacion.areas.all()}
        territorios = [
            self._validado("Territorios", Territorio, {"delegacion": delegacion, "nombre": nombre})
            for nombre in plan.territorios
        ]
        funcionarios, usuarios = {}, {}
        for ident, nombre, local, cuerpo, cargo in plan.fichas:
            ficha_cargo = self.cargos_completos[cargo]
            funcionario = self._validado(
                "Funcionarios",
                Funcionario,
                {"identificador_inst": ident},
                {"nombre": nombre, "cargo": ficha_cargo, "delegacion": delegacion},
            )
            if funcionario.cargo_id != ficha_cargo.pk or funcionario.delegacion_id != delegacion.pk:
                raise CommandError(
                    f"El funcionario {ident} ya existe con otro cargo o delegación. "
                    "Ejecuta cargar_demo --borrar para recrear los datos demo."
                )
            funcionarios[ident] = funcionario
            usuarios[ident] = self._usuario(
                clave, Rol.FUNCIONARIO, f"{local}.{plan.slug}.demo", cuerpo, funcionario, delegacion
            )
        delegado = self._usuario(
            clave,
            Rol.DELEGADO_TERRITORIAL,
            f"delegado.{plan.slug}.demo",
            plan.delegado[1],
            None,
            delegacion,
        )
        encargado = self._usuario(
            clave,
            Rol.ENCARGADO_AREA,
            f"encargado.{plan.slug}.demo",
            plan.encargado[1],
            None,
            delegacion,
        )
        self._metas_completas(plan, periodo, delegacion, funcionarios, items)
        vecinos = self._vecinos_completos(plan, delegacion)
        self._juntas_completas(plan, territorios, vecinos)
        contexto = {
            "areas": areas,
            "territorios": territorios,
            "funcionarios": funcionarios,
            "usuarios": usuarios,
            "verificadores": {"delegado": delegado, "encargado": encargado},
            "items": items,
            "vecinos": vecinos,
            "catalogo": catalogo,
        }
        for registro in plan.registros:
            self._registro_completo(registro, contexto)

    def _metas_completas(self, plan, periodo, delegacion, funcionarios, items):
        for ident, _nombre, _local, _cuerpo, cargo in plan.fichas:
            filas = completo.CARGOS[cargo]
            for item, (_n, _peso, meta_doc, meta_demo) in zip(items[cargo], filas):
                # Meta de la delegación: la del doc; meta individual: reducida para la demo.
                meta_delegacion = self._validado(
                    "Metas de delegación",
                    MetaDelegacion,
                    {"item": item, "delegacion": delegacion, "periodo": periodo},
                    {"valor_objetivo_total": Decimal(meta_doc)},
                )
                self._validado(
                    "Metas individuales",
                    MetaIndividual,
                    {"meta_delegacion": meta_delegacion, "funcionario": funcionarios[ident]},
                    {"valor_objetivo": Decimal(meta_demo), "unidad": "actividades"},
                )

    def _vecinos_completos(self, plan, delegacion):
        return [
            self._fijar_delegacion(
                self._validado(
                    "Vecinos",
                    Vecino,
                    {"rut": rut(cuerpo)},
                    {
                        "nombres": nombres,
                        "apellidos": apellidos,
                        "telefono": telefono,
                        "direccion": direccion,
                        "delegacion": delegacion,
                    },
                ),
                delegacion,
            )
            for cuerpo, nombres, apellidos, telefono, direccion in plan.vecinos
        ]

    def _juntas_completas(self, plan, territorios, vecinos):
        juntas = []
        for numero, nombre, i_territorio, presidente, telefono in plan.juntas:
            juntas.append(
                self._validado(
                    "Juntas de vecinos",
                    JuntaVecinos,
                    {"numero_registro": numero},
                    {
                        "territorio": territorios[i_territorio],
                        "nombre": nombre,
                        "presidente": presidente,
                        "telefono": telefono,
                        "direccion": f"Sede social, {territorios[i_territorio].nombre}",
                    },
                )
            )
        for i_junta, i_vecino, cargo in plan.miembros:
            self._validado(
                "Miembros de juntas",
                MiembroJunta,
                {"junta": juntas[i_junta], "vecino": vecinos[i_vecino]},
                {"cargo": cargo, "fecha_ingreso": date(2025, 3, 15)},
            )

    @staticmethod
    def _aware(momento):
        return timezone.make_aware(momento) if timezone.is_naive(momento) else momento

    @staticmethod
    def _fijar(objeto, **campos):
        """Fija campos auto_now_add (fecha de registro, de verificación, etc.) con la fecha demo."""
        type(objeto).objects.filter(pk=objeto.pk).update(**campos)

    def _registro_completo(self, registro, contexto):
        funcionario = contexto["funcionarios"][registro.ident]
        marcador = f"[demo {registro.ident} n.° {registro.numero}]"
        if Actividad.objects.filter(funcionario=funcionario, descripcion__endswith=marcador):
            self.resumen.anotar("Actividades", False)
            return
        cargo = funcionario.cargo.nombre
        item = contexto["items"][cargo][registro.item]
        vecino = contexto["vecinos"][registro.vecino] if registro.vecino is not None else None
        area = contexto["areas"][completo.AREA_DEL_CARGO[cargo]]
        territorio = contexto["territorios"][registro.territorio]
        tipo = sub = None
        if registro.atencion:
            tipo, subs = contexto["catalogo"][registro.atencion[0]]
            sub = subs[registro.atencion[1]]
        try:
            reglas.validar_consistencia(
                funcionario, item, area, territorio, vecino, tipo_atencion=tipo, sub_atencion=sub
            )
        except ValidationError as error:
            raise CommandError(
                f"Los datos existentes chocan con los demo ({error.message_dict}). "
                "Ejecuta cargar_demo --borrar para recrearlos."
            )
        autor = contexto["usuarios"][registro.ident]
        verificador = contexto["verificadores"][registro.verificador]
        delegado = contexto["verificadores"]["delegado"]
        inicio = self._aware(registro.fecha)
        datos = {}
        if registro.tubo:
            datos = {
                "ingreso_a_tubo": True,
                "responsable": funcionario,
                "fecha_compromiso": inicio.date() + timedelta(days=registro.dias[3]),
            }
        if registro.desde_delegado:
            datos.update(
                origen=Actividad.ORIGEN_DELEGADO,
                delegado_solicitante=delegado,
                prioridad=("alta", "media", "baja")[registro.numero % 3],
            )
        actividad = Actividad(
            tipo_registro=registro.tipo_registro,
            funcionario=funcionario,
            item=item,
            vecino=vecino,
            territorio=territorio,
            area=area,
            tipo_atencion=tipo,
            sub_atencion=sub,
            fecha=inicio,
            descripcion=f"{registro.descripcion} {marcador}",
            accion=registro.accion,
            contacto=f"{vecino.nombres} {vecino.apellidos}" if vecino else "",
            telefono=vecino.telefono if vecino else "",
            **datos,
        )
        actividad.pondera, actividad.motivo_no_pondera = reglas.calcular_ponderacion(
            vecino=vecino, contacto=actividad.contacto, telefono=actividad.telefono
        )
        # No se llama a full_clean() completo: Actividad.clean() rechaza fechas de semanas ya
        # cerradas y estas son históricas. Se validan los campos y la consistencia (arriba).
        actividad.clean_fields()
        actividad.save()
        self._fijar(actividad, fecha_registro=inicio + timedelta(minutes=3))
        self.resumen.anotar("Actividades", True)
        if registro.evidencia:
            self._evidencia(actividad, autor, inicio + timedelta(minutes=10))
        ultimo = inicio
        if registro.tubo:
            ultimo = self._seguimiento_tubo(actividad, registro, autor, verificador)
        if registro.desde_delegado:
            Comentario.objects.create(
                actividad=actividad,
                usuario=delegado,
                texto="Priorizar esta solicitud con el área de apoyo (dato demo).",
                fecha=inicio + timedelta(minutes=30),
            )
            self.resumen.anotar("Comentarios", True)
        self._verificar(actividad, registro, autor, verificador, ultimo)

    def _evidencia(self, actividad, autor, cuando):
        archivo = ContentFile(completo.PNG_MINIMO, name="evidencia-demo.png")
        tipo, _extension = evidencias.validar_archivo(archivo)
        evidencia = Evidencia(
            actividad=actividad,
            autor=autor,
            archivo=archivo,
            nombre_original="evidencia-demo.png",
            tipo_contenido=tipo,
            tamano=archivo.size,
            tiene_imagen=True,
        )
        evidencia.save()
        self._fijar(evidencia, fecha=cuando)
        self.resumen.anotar("Evidencias", True)

    def _seguimiento_tubo(self, actividad, registro, autor, verificador):
        """Visitas a terreno y cambios de estado coherentes con atenciones/terreno.py.

        Devuelve el instante del último cambio (la verificación va después)."""
        d_inicial, d_proceso, d_cierre = registro.dias[:3]
        inicio = actividad.fecha

        def historial(campo, anterior, nuevo, usuario, cuando):
            ActividadHistorial.objects.create(
                actividad=actividad,
                campo=campo,
                valor_anterior=anterior,
                valor_nuevo=nuevo,
                usuario=usuario,
                fecha_cambio=cuando,
            )

        def visita(tipo, observacion, cuando):
            hecha = VisitaTerreno(
                actividad=actividad,
                tipo=tipo,
                resultado=VisitaTerreno.CONFORME,
                observacion=observacion,
                usuario=verificador,
                latitud=Decimal("-29.900000") - Decimal(registro.numero) / 1000,
                longitud=Decimal("-71.250000") - Decimal(registro.numero) / 2000,
            )
            hecha.full_clean()
            hecha.save()
            self._fijar(hecha, fecha=cuando)
            historial(
                ActividadHistorial.VISITA_TERRENO,
                None,
                f"{hecha.get_tipo_display()}: {hecha.get_resultado_display()}",
                verificador,
                cuando,
            )
            self.resumen.anotar("Visitas a terreno", True)

        estado, momento = Actividad.INGRESADO, inicio

        def cambiar(nuevo, cuando):
            nonlocal estado, momento
            historial(ActividadHistorial.ESTADO, estado, nuevo, autor, cuando)
            estado, momento = nuevo, cuando

        momento = inicio + timedelta(days=d_inicial, hours=1)
        visita(VisitaTerreno.INICIAL, "Se verifica la solicitud en terreno (dato demo).", momento)
        if registro.tubo == Actividad.PENDIENTE or registro.via_pendiente:
            cambiar(Actividad.PENDIENTE, momento + timedelta(minutes=30))
        if registro.tubo in (Actividad.EN_PROCESO, Actividad.REALIZADO):
            cambiar(Actividad.EN_PROCESO, momento + timedelta(days=d_proceso))
        if registro.tubo == Actividad.REALIZADO:
            visita(
                VisitaTerreno.CIERRE,
                "Servicio terminado y verificado en terreno (dato demo).",
                momento + timedelta(days=d_cierre),
            )
            cambiar(Actividad.REALIZADO, momento + timedelta(days=d_cierre, hours=1))
        actividad.estado = estado
        actividad.fecha_estado = momento
        actividad.usuario_cambio = autor
        if estado != Actividad.REALIZADO:
            # El compromiso ya venció (el trimestre terminó): se deja el motivo del atraso.
            actividad.motivo_atraso = "Falta respuesta del área de apoyo (dato demo)."
            vencimiento = self._aware(
                datetime.combine(actividad.fecha_compromiso + timedelta(days=1), time(9, 0))
            )
            historial(
                ActividadHistorial.MOTIVO_ATRASO,
                None,
                actividad.motivo_atraso,
                autor,
                max(vencimiento, momento + timedelta(hours=1)),
            )
        actividad.save()
        self.resumen.anotar("Solicitudes del Tubo", True)
        return momento

    def _verificar(self, actividad, registro, autor, verificador, ultimo):
        """Historial de verificación (siempre por un usuario distinto del autor) y estado final."""
        if registro.verif == P:
            return
        cuando = ultimo + timedelta(days=registro.dias[4], hours=2)

        def cambio(usuario, anterior, nuevo, observacion, momento):
            historial = HistorialVerificacion.objects.create(
                actividad=actividad,
                usuario=usuario,
                estado_anterior=anterior,
                estado_nuevo=nuevo,
                observacion=observacion,
            )
            self._fijar(historial, fecha=momento)

        if registro.pasa_por_antecedentes:
            cambio(verificador, P, N, completo.OBS_VERIFICACION[N], cuando)
            cambio(autor, N, P, "Corregida por el autor.", cuando + timedelta(days=1))
            cuando += timedelta(days=2)
        cambio(verificador, P, registro.verif, completo.OBS_VERIFICACION[registro.verif], cuando)
        actividad.estado_verificacion = registro.verif
        actividad.save()

    # --- borrar ----------------------------------------------------------------------------
    def _borrar(self):
        """Borra solo lo demo y lo que cuelga de ello. Si algo no demo depende, falla y revierte."""
        usuarios = Usuario.objects.filter(email__iendswith=DOMINIO)
        funcionarios = Funcionario.objects.filter(
            identificador_inst__startswith=PREFIJO_FUNCIONARIO
        )
        delegaciones = Delegacion.objects.filter(codigo__startswith=PREFIJO_DELEGACION)
        actividades = Actividad.objects.filter(funcionario__in=funcionarios)
        for evidencia in Evidencia.objects.filter(actividad__in=actividades):
            evidencia.archivo.delete(save=False)  # borra también el archivo del disco
        for modelo in (
            Comentario,
            HistorialVerificacion,
            ActividadHistorial,
            VisitaTerreno,
            Evidencia,
        ):
            modelo.objects.filter(actividad__in=actividades).delete()
        actividades.delete()
        ContadorCodigoActividad.objects.filter(delegacion__in=delegaciones).delete()
        FelicitacionReclamo.objects.filter(funcionario__in=funcionarios).delete()
        RecalibracionMeta.objects.filter(meta__funcionario__in=funcionarios).delete()
        MetaIndividual.objects.filter(funcionario__in=funcionarios).delete()
        metas = MetaDelegacion.objects.filter(delegacion__in=delegaciones)
        periodos = list(metas.values_list("periodo_id", flat=True).distinct())
        metas.delete()
        Auditoria.objects.filter(usuario__in=usuarios).delete()
        usuarios.delete()
        funcionarios.delete()
        territorios = Territorio.objects.filter(delegacion__in=delegaciones)
        MiembroJunta.objects.filter(junta__territorio__in=territorios).delete()
        JuntaVecinos.objects.filter(territorio__in=territorios).delete()
        total_vecinos = sum(len(grupo) for grupo in VECINOS)
        ruts = [rut(CUERPO_VECINO + i) for i in range(total_vecinos)]
        ruts += [
            rut(completo.CUERPO_VECINO + i)
            for i in range(len(completo.DELEGACIONES) * completo.VECINOS_POR_DELEGACION)
        ]
        Vecino.objects.filter(
            rut__in=ruts, actividades__isnull=True, membresias__isnull=True
        ).delete()
        # Un vecino no demo registrado en una delegación demo no se borra: solo se suelta de ella
        # para que la delegación (PROTECT) se pueda eliminar.
        Vecino.objects.filter(delegacion__in=delegaciones).update(delegacion=None)
        cargos = list(CARGOS) + list(completo.CARGOS)
        Item.objects.filter(
            cargo__nombre__in=cargos, metas_delegacion__isnull=True, actividades__isnull=True
        ).delete()
        Cargo.objects.filter(nombre__in=cargos, items__isnull=True).delete()
        territorios.delete()
        Area.objects.filter(delegacion__in=delegaciones).delete()
        delegaciones.delete()
        Periodo.objects.filter(
            pk__in=periodos,
            version_parametros__in=[VERSION_PERIODO, completo.VERSION_PERIODO],
            metas_delegacion__isnull=True,
        ).delete()

    # --- salida ----------------------------------------------------------------------------
    def _informar(self):
        escribir = self.stdout.write
        escribir(self.style.SUCCESS("Datos de demostración listos (solo para demo o evaluación)."))
        escribir("Usuarios demo (rol):")
        for nombre_rol, local, *_ in USUARIOS:
            escribir(f"  {local}{DOMINIO}  ->  {nombre_rol}")
        escribir("Filas creadas / ya existentes:")
        for nombre in self.resumen.nombres():
            creadas = self.resumen.creados.get(nombre, 0)
            existentes = self.resumen.existentes.get(nombre, 0)
            escribir(f"  {nombre}: {creadas} creadas, {existentes} ya existían")
        if self.completo:
            escribir("Carga completa (--completo), por cada una de las 6 delegaciones demo:")
            escribir(f"  delegado.<delegación>.demo{DOMINIO}  ->  {Rol.DELEGADO_TERRITORIAL}")
            escribir(f"  encargado.<delegación>.demo{DOMINIO}  ->  {Rol.ENCARGADO_AREA}")
            escribir(f"  <cargo>.<delegación>.demo{DOMINIO}  ->  {Rol.FUNCIONARIO}")
            escribir("  (<cargo>: apoyo, territorial1-2, gestor1-2, planificacion, diserco)")
            escribir("  (<delegación>: " + ", ".join(d[2] for d in completo.DELEGACIONES) + ")")
        escribir("La clave de todos los usuarios demo es la que está en DEMO_CLAVE.")
