"""Pruebas de `cargar_demo --completo` (se carga una sola vez por clase para no alargar la suite)."""

import os
import re
import secrets
import shutil
import tempfile
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from atenciones import terreno
from atenciones.models import (
    Actividad,
    ActividadHistorial,
    Evidencia,
    HistorialVerificacion,
    SubAtencion,
    TipoAtencion,
    VisitaTerreno,
)
from core.management.commands import _demo_completo as datos
from core.management.commands.cargar_demo import Command
from core.models import Rol
from metas.models import Item, MetaDelegacion, MetaIndividual, Periodo
from metas.services import CalculoMetasService
from organizacion.models import Area, Cargo, Delegacion
from personas.models import Funcionario, Usuario
from territorio.models import JuntaVecinos, MiembroJunta, Territorio, Vecino

CODIGOS = [d[0] for d in datos.DELEGACIONES]
MD5 = ["django.contrib.auth.hashers.MD5PasswordHasher"]


class BaseCargaCompleta(TestCase):
    """Prepara entorno: clave por mock, MEDIA_ROOT temporal y hash rápido (solo en pruebas)."""

    @classmethod
    def setUpClass(cls):
        cls.clave = secrets.token_urlsafe(16)
        cls._media = tempfile.mkdtemp(prefix="terriia-demo-")
        parche = mock.patch.dict(os.environ, {"DEMO_CLAVE": cls.clave})
        parche.start()
        cls.addClassCleanup(parche.stop)
        cls.addClassCleanup(shutil.rmtree, cls._media, ignore_errors=True)
        ajustes = override_settings(MEDIA_ROOT=cls._media, PASSWORD_HASHERS=MD5)
        ajustes.enable()
        cls.addClassCleanup(ajustes.disable)
        super().setUpClass()

    @staticmethod
    def cargar(*args):
        salida = StringIO()
        call_command("cargar_demo", *args, stdout=salida)
        return salida.getvalue()

    @staticmethod
    def conteos():
        modelos = (
            Usuario,
            Funcionario,
            Delegacion,
            Area,
            Territorio,
            Cargo,
            Item,
            Periodo,
            MetaDelegacion,
            MetaIndividual,
            Vecino,
            JuntaVecinos,
            MiembroJunta,
            TipoAtencion,
            SubAtencion,
            Actividad,
            Evidencia,
            VisitaTerreno,
            HistorialVerificacion,
            ActividadHistorial,
        )
        return {modelo.__name__: modelo.objects.count() for modelo in modelos}

    @classmethod
    def archivos_media(cls):
        return [f for _raiz, _dirs, archivos in os.walk(cls._media) for f in archivos]


class CargaCompletaTests(BaseCargaCompleta):
    @classmethod
    def setUpTestData(cls):
        cls.primera = cls.cargar("--completo")
        cls.antes = cls.conteos()
        cls.archivos_antes = len(cls.archivos_media())
        cls.segunda = cls.cargar("--completo")
        cls.despues = cls.conteos()

    def test_dos_corridas_no_duplican(self):
        self.assertEqual(self.antes, self.despues)
        self.assertEqual(len(self.archivos_media()), self.archivos_antes)
        creadas = [int(n) for n in re.findall(r"(\d+) creadas", self.segunda)]
        self.assertTrue(creadas)
        self.assertEqual(sum(creadas), 0, self.segunda)
        self.assertNotIn(self.clave, self.primera + self.segunda)

    def test_estructura_pedida(self):
        self.assertEqual(Delegacion.objects.filter(codigo__in=CODIGOS).count(), 6)
        for delegacion in Delegacion.objects.filter(codigo__in=CODIGOS):
            self.assertLessEqual(len(delegacion.codigo), 10)
            self.assertTrue(delegacion.nombre.endswith(" (demo)"))
            self.assertEqual(delegacion.areas.count(), 4)
            self.assertEqual(delegacion.territorios.count(), 2)
            self.assertEqual(Funcionario.objects.filter(delegacion=delegacion).count(), 7)
            for rol in (Rol.DELEGADO_TERRITORIAL, Rol.ENCARGADO_AREA):
                self.assertEqual(
                    Usuario.objects.filter(delegacion=delegacion, rol__nombre=rol).count(), 1
                )
            self.assertEqual(
                Usuario.objects.filter(delegacion=delegacion, rol__nombre=Rol.FUNCIONARIO).count(),
                7,
            )
            juntas = JuntaVecinos.objects.filter(territorio__delegacion=delegacion)
            self.assertIn(juntas.count(), (2, 3))
            self.assertTrue(
                MiembroJunta.objects.filter(junta__in=juntas, cargo="presidente").exists()
            )
        self.assertEqual(Vecino.objects.filter(rut__startswith="181").count(), 90)
        self.assertEqual(Vecino.objects.filter(rut__startswith="181", telefono="").count(), 18)
        periodo = Periodo.objects.get(version_parametros=datos.VERSION_PERIODO)
        self.assertEqual(
            (periodo.fecha_inicio.isoformat(), periodo.fecha_termino.isoformat()),
            ("2026-07-01", "2026-09-30"),
        )
        self.assertEqual(periodo.dias_computables, 91)
        for correo in ("delegado.centro.demo", "encargado.rural.demo", "apoyo.lapampa.demo"):
            usuario = Usuario.objects.get(email=f"{correo}@terriia.test")
            self.assertTrue(usuario.check_password(self.clave))

    def test_ponderadores_de_cada_cargo_suman_100(self):
        for nombre in datos.CARGOS:
            items = Item.objects.filter(cargo__nombre=nombre)
            self.assertEqual(items.count(), len(datos.CARGOS[nombre]), nombre)
            self.assertEqual(sum(i.ponderador for i in items), Decimal("100.00"), nombre)
            self.assertTrue(all(i.tipo_meta == Item.CONTEO for i in items))
        self.assertFalse(Item.objects.filter(nombre__contains="%").exists())

    def test_actividades_por_delegacion_y_fechas(self):
        periodo = Periodo.objects.get(version_parametros=datos.VERSION_PERIODO)
        for codigo in CODIGOS:
            actividades = Actividad.objects.filter(funcionario__delegacion__codigo=codigo)
            self.assertTrue(40 <= actividades.count() <= 80, codigo)
            for actividad in actividades:
                fecha = actividad.fecha.date()
                self.assertTrue(periodo.fecha_inicio <= fecha <= periodo.fecha_termino)
                self.assertGreaterEqual(actividad.fecha_registro, actividad.fecha)
            con_evidencia = actividades.filter(evidencias__isnull=False).distinct().count()
            self.assertTrue(0.6 <= con_evidencia / actividades.count() <= 0.8, codigo)
            estados = set(actividades.values_list("estado_verificacion", flat=True))
            self.assertEqual(estados, {"aprobada", "pendiente", "rechazada", "antecedentes"})
            self.assertTrue(actividades.filter(pondera=False).exists())

    def test_verificacion_por_otro_usuario_y_fechas_coherentes(self):
        for actividad in Actividad.objects.filter(
            funcionario__identificador_inst__regex=r"^DEMO-[A-Z]{3}-"
        ):
            autor = actividad.funcionario
            for cambio in actividad.historial_verificacion.all():
                self.assertGreaterEqual(cambio.fecha, actividad.fecha)
                if cambio.estado_nuevo != Actividad.VERIF_PENDIENTE:
                    self.assertNotEqual(cambio.usuario.funcionario_id, autor.pk)
                    self.assertIn(
                        cambio.usuario.rol.nombre, (Rol.DELEGADO_TERRITORIAL, Rol.ENCARGADO_AREA)
                    )
            if actividad.estado_verificacion != Actividad.VERIF_PENDIENTE:
                self.assertTrue(actividad.historial_verificacion.exists())
            for cambio in actividad.historial_seguimiento.all():
                self.assertGreaterEqual(cambio.fecha_cambio, actividad.fecha)

    def test_tubo_proporciones_y_regla_de_cierre(self):
        for codigo in CODIGOS:
            actividades = Actividad.objects.filter(funcionario__delegacion__codigo=codigo)
            tubo = actividades.filter(ingreso_a_tubo=True)
            self.assertTrue(0.10 <= tubo.count() / actividades.count() <= 0.16, codigo)
            por_estado = {e: tubo.filter(estado=e).count() for e in dict(Actividad.ESTADOS)}
            self.assertEqual(por_estado[Actividad.PENDIENTE], 1)
            self.assertIn(por_estado[Actividad.REALIZADO], (3, 4))
            self.assertEqual(por_estado[Actividad.EN_PROCESO], por_estado[Actividad.REALIZADO])
            self.assertEqual(por_estado[Actividad.INGRESADO], 0)
        for actividad in Actividad.objects.filter(ingreso_a_tubo=True):
            self.assertTrue(terreno.tiene_inicial_conforme(actividad), actividad.codigo)
            if actividad.estado == Actividad.REALIZADO:
                self.assertTrue(terreno.tiene_cierre_conforme(actividad), actividad.codigo)
            if actividad.estado_verificacion == Actividad.VERIF_APROBADA:
                self.assertEqual(actividad.estado, Actividad.REALIZADO, actividad.codigo)
                self.assertTrue(terreno.tiene_cierre_conforme(actividad), actividad.codigo)

    def test_ninguna_aprobada_cuenta_sin_regla(self):
        aprobadas = Actividad.objects.filter(
            ingreso_a_tubo=True, estado_verificacion=Actividad.VERIF_APROBADA
        )
        self.assertTrue(aprobadas.exists())
        for actividad in aprobadas:
            self.assertTrue(terreno.tiene_cierre_conforme(actividad))
            self.assertEqual(actividad.estado, Actividad.REALIZADO)

    def test_semaforo_en_las_tres_bandas_segun_el_codigo(self):
        periodo = Periodo.objects.get(version_parametros=datos.VERSION_PERIODO)
        cliente = APIClient()
        cliente.force_authenticate(Usuario.objects.get(email="alcaldesa.demo@terriia.test"))
        respuesta = cliente.get(reverse("dashboard-ejecutivo"), {"periodo": periodo.pk})
        self.assertEqual(respuesta.status_code, 200)
        por_codigo = {d["codigo"]: d for d in respuesta.json()["delegaciones"]}
        esperado = CalculoMetasService.calcular_porcentaje_esperado(periodo)
        bandas = {}
        for codigo, _n, _s, _o, banda in datos.DELEGACIONES:
            delegacion = por_codigo[codigo]
            self.assertEqual(delegacion["color_semaforo"], banda, codigo)
            self.assertEqual(
                delegacion["color_semaforo"],
                CalculoMetasService.calcular_color_semaforo(
                    Decimal(str(delegacion["cumplimiento_pct"])), esperado
                ),
            )
            bandas[codigo] = delegacion["color_semaforo"]
        self.assertEqual(set(bandas.values()), {"verde", "ambar", "rojo"})
        # Por funcionario hay avances desde ~7 % hasta el tope de 120 %.
        valores = [
            CalculoMetasService.calcular_cumplimiento_funcionario(f.pk, periodo.pk)[
                "cumplimiento_computable"
            ]
            for f in Funcionario.objects.filter(identificador_inst__regex=r"^DEMO-[A-Z]{3}-")
        ]
        self.assertLessEqual(min(valores), 10)
        self.assertEqual(max(valores), 120)

    def test_cada_vecino_demo_queda_en_su_delegacion(self):
        """HU27: el vecino es de la delegación que lo atiende; sus juntas y actividades, también."""
        demo = Vecino.objects.filter(delegacion__codigo__startswith="DEMO")
        self.assertEqual(Vecino.objects.filter(rut__startswith="181", delegacion=None).count(), 0)
        for vecino in demo:
            delegaciones = set(
                vecino.actividades.values_list("funcionario__delegacion_id", flat=True)
            ) | set(vecino.membresias.values_list("junta__territorio__delegacion_id", flat=True))
            self.assertLessEqual(delegaciones, {vecino.delegacion_id}, vecino.rut)

    def test_el_modo_basico_sigue_igual_y_convive(self):
        self.assertEqual(
            Funcionario.objects.filter(identificador_inst__startswith="DEMO-FUN").count(), 3
        )
        self.assertEqual(Periodo.objects.filter(estado=Periodo.VIGENTE).count(), 1)
        self.assertEqual(Usuario.objects.filter(email__endswith="@terriia.test").count(), 8 + 54)


class ReinicioCompletoTests(BaseCargaCompleta):
    def test_reset_borra_solo_lo_demo(self):
        ajeno = Usuario.objects.create_user(
            email="otro@terriia.cl",
            rut="11111111-1",
            password=secrets.token_urlsafe(16),
            rol=Rol.objects.get(nombre=Rol.FUNCIONARIO),
        )
        delegacion = Delegacion.objects.create(codigo="REAL1", nombre="Delegación real")
        territorio = Territorio.objects.create(delegacion=delegacion, nombre="Sector real")
        vecino = Vecino.objects.create(rut="12345678-5", nombres="Real", apellidos="Vecino")
        self.cargar("--completo")
        # Vecino no demo registrado en una delegación demo: el reset no lo borra, solo lo suelta.
        en_demo = Vecino.objects.create(
            rut="9876543-3",
            nombres="Ajeno",
            apellidos="En demo",
            delegacion=Delegacion.objects.get(codigo="DEMOCEN"),
        )
        self.assertGreater(len(self.archivos_media()), 0)
        previos = self.conteos()
        ids_previos = set(Actividad.objects.values_list("pk", flat=True))

        Command()._borrar()  # solo borra (sin recargar)
        for modelo in (
            Actividad,
            Evidencia,
            VisitaTerreno,
            JuntaVecinos,
            MiembroJunta,
            MetaIndividual,
            MetaDelegacion,
        ):
            self.assertEqual(modelo.objects.count(), 0, modelo.__name__)
        self.assertEqual(self.archivos_media(), [])
        self.assertEqual(Usuario.objects.filter(email__endswith="@terriia.test").count(), 0)
        self.assertEqual(Funcionario.objects.count(), 0)
        self.assertEqual(Delegacion.objects.filter(codigo__startswith="DEMO").count(), 0)
        self.assertEqual(Cargo.objects.count(), 0)
        self.assertEqual(Item.objects.count(), 0)
        self.assertEqual(Periodo.objects.count(), 0)
        self.assertEqual(Vecino.objects.filter(rut__startswith="181").count(), 0)
        self.assertTrue(Usuario.objects.filter(pk=ajeno.pk).exists())
        self.assertTrue(Delegacion.objects.filter(pk=delegacion.pk).exists())
        self.assertTrue(Territorio.objects.filter(pk=territorio.pk).exists())
        self.assertTrue(Vecino.objects.filter(pk=vecino.pk).exists())
        en_demo.refresh_from_db()
        self.assertIsNone(en_demo.delegacion_id)

        self.cargar("--completo", "--reset")  # recarga: mismos conteos y sin ids repetidos
        posteriores = self.conteos()
        self.assertEqual(posteriores, previos)
        self.assertFalse(ids_previos & set(Actividad.objects.values_list("pk", flat=True)))
