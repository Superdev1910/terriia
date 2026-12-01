"""Flujo de verificación de actividades y reglas de las evidencias (SCRUM-123).

Estados: pendiente -> aprobada | rechazada | antecedentes; antecedentes -> pendiente cuando el
autor edita. Aprobada y rechazada son finales. Las funciones lanzan excepciones de DRF
(403 / 409 / 400) para que la API responda sin código extra.
Una actividad del Tubo (`ingreso_a_tubo`) solo se aprueba con la verificación de cierre
conforme y en estado Realizado; rechazar y pedir antecedentes siempre se permiten.
"""

from django.db import transaction
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from core import auditoria
from core.models import Rol
from core.permissions import rol_de_usuario

from .models import Actividad, HistorialVerificacion

PENDIENTE = Actividad.VERIF_PENDIENTE
APROBADA = Actividad.VERIF_APROBADA
RECHAZADA = Actividad.VERIF_RECHAZADA
ANTECEDENTES = Actividad.VERIF_ANTECEDENTES

# Cambios permitidos por quien verifica. El paso antecedentes -> pendiente lo hace el autor.
TRANSICIONES = {PENDIENTE: {APROBADA, RECHAZADA, ANTECEDENTES}}
ESTADOS_EDITABLES = (PENDIENTE, ANTECEDENTES)
EXIGEN_OBSERVACION = (RECHAZADA, ANTECEDENTES)
MSJ_APROBAR_SIN_CIERRE = "Requiere verificación de cierre conforme antes de aprobar."
ACCIONES = {
    "aprobar": APROBADA,
    "rechazar": RECHAZADA,
    "antecedentes": ANTECEDENTES,
    APROBADA: APROBADA,
    RECHAZADA: RECHAZADA,
}

ROLES_VERIFICADORES = (
    Rol.DELEGADO_TERRITORIAL,
    Rol.ENCARGADO_AREA,
    Rol.JEFE_DELEGACIONES,
    Rol.ADMINISTRADOR,
)
ROLES_GLOBALES = (Rol.JEFE_DELEGACIONES, Rol.ADMINISTRADOR)
# Quienes ven todas las delegaciones. Un Delegado, Encargado o Funcionario sin delegación NO
# tiene acceso global: no ve nada (el rol, no el dato vacío, decide).
# TODO(Fernando): exigir delegación según el rol al crear o editar usuarios (personas/serializers.py).
ROLES_ACCESO_GLOBAL = (Rol.ADMINISTRADOR, Rol.JEFE_DELEGACIONES, Rol.ALCALDESA)


class Conflicto(APIException):
    status_code = 409
    default_detail = "La operación no es válida para el estado actual."
    default_code = "conflicto"


def acceso_global(usuario):
    return rol_de_usuario(usuario) in ROLES_ACCESO_GLOBAL


def tiene_alcance(usuario):
    """Acceso global o una delegación asignada. Sin ninguno de los dos no se ve nada."""
    return acceso_global(usuario) or usuario.delegacion_id is not None


def tiene_ficha_activa(usuario):
    return bool(usuario.funcionario_id) and usuario.funcionario.estado == "activo"


def es_autor(usuario, actividad):
    return bool(usuario.funcionario_id) and actividad.funcionario_id == usuario.funcionario_id


def es_responsable(usuario, actividad):
    """Funcionario asignado como responsable de la actividad (seguimiento, Épica 2)."""
    return bool(usuario.funcionario_id) and actividad.responsable_id == usuario.funcionario_id


def en_alcance(usuario, actividad):
    """Misma delegación del autor; Administrador, Jefe de delegaciones y Alcaldesa ven todo."""
    if acceso_global(usuario):
        return True
    return (
        usuario.delegacion_id is not None
        and usuario.delegacion_id == actividad.funcionario.delegacion_id
    )


def puede_verificar(usuario, actividad):
    """Delegado y Encargado de su delegación; Jefe de delegaciones y Administrador, de todas.
    Nadie verifica lo propio."""
    rol = rol_de_usuario(usuario)
    if rol not in ROLES_VERIFICADORES or es_autor(usuario, actividad):
        return False
    if rol in ROLES_GLOBALES:
        return True
    return (
        usuario.delegacion_id is not None
        and usuario.delegacion_id == actividad.funcionario.delegacion_id
    )


def puede_gestionar_evidencias(usuario, actividad):
    """Subir o quitar evidencias: el autor, el responsable o un verificador con alcance."""
    if es_autor(usuario, actividad) or es_responsable(usuario, actividad):
        return True
    rol = rol_de_usuario(usuario)
    return rol in ROLES_VERIFICADORES and en_alcance(usuario, actividad)


def puede_ver(usuario, actividad):
    """Ver la actividad y descargar sus evidencias (el Funcionario, las propias o las que
    tiene asignadas como responsable)."""
    if rol_de_usuario(usuario) == Rol.FUNCIONARIO:
        return es_autor(usuario, actividad) or es_responsable(usuario, actividad)
    return en_alcance(usuario, actividad)


def validar_modificable(actividad):
    if actividad.estado_verificacion == APROBADA:
        raise Conflicto("La actividad está aprobada y no se puede modificar.")


def validar_edicion(usuario, actividad):
    """Edita solo el autor y solo en pendiente o antecedentes (409 si ya no es editable)."""
    validar_modificable(actividad)
    if not es_autor(usuario, actividad) or not tiene_ficha_activa(usuario):
        raise PermissionDenied("Solo el autor con ficha activa puede editar la actividad.")
    if actividad.estado_verificacion not in ESTADOS_EDITABLES:
        raise Conflicto("Una actividad rechazada no se puede editar.")


def _registrar_cambio(usuario, actividad, anterior, nuevo, observacion):
    HistorialVerificacion.objects.create(
        actividad=actividad,
        usuario=usuario,
        estado_anterior=anterior,
        estado_nuevo=nuevo,
        observacion=observacion,
    )


def verificar(usuario, actividad, accion, observacion=""):
    """Aplica una transición de quien verifica. Devuelve la actividad actualizada.

    Aprobar una actividad del Tubo exige cierre conforme y estado Realizado (409 si no)."""
    from . import terreno  # import local: terreno importa este módulo al cargarse

    if not puede_verificar(usuario, actividad):
        raise PermissionDenied("No puedes verificar esta actividad.")
    nuevo = ACCIONES.get(str(accion or "").strip().lower())
    if nuevo is None:
        raise ValidationError({"accion": "Use aprobar, rechazar o antecedentes."})
    observacion = (observacion or "").strip()
    with transaction.atomic():
        # Se relee con bloqueo: dos verificadores a la vez no pueden pisarse.
        actividad = Actividad.objects.select_for_update().get(pk=actividad.pk)
        anterior = actividad.estado_verificacion
        if nuevo not in TRANSICIONES.get(anterior, set()):
            raise Conflicto(f"No se puede pasar de {anterior} a {nuevo}.")
        if (
            actividad.ingreso_a_tubo
            and nuevo == APROBADA
            and not (
                terreno.tiene_cierre_conforme(actividad) and actividad.estado == Actividad.REALIZADO
            )
        ):
            raise Conflicto(MSJ_APROBAR_SIN_CIERRE)
        if nuevo in EXIGEN_OBSERVACION and not observacion:
            raise ValidationError({"observacion": "La observación es obligatoria."})
        actividad.estado_verificacion = nuevo
        actividad.save(update_fields=["estado_verificacion"])
        _registrar_cambio(usuario, actividad, anterior, nuevo, observacion)
        auditoria.registrar(
            usuario,
            "verificar",
            actividad,
            anterior={"estado_verificacion": anterior},
            nuevo={"estado_verificacion": nuevo, "observacion": observacion},
        )
    return actividad


def reabrir_por_edicion(usuario, actividad):
    """antecedentes -> pendiente cuando el autor edita (se llama dentro de la transacción)."""
    if actividad.estado_verificacion != ANTECEDENTES:
        return
    actividad.estado_verificacion = PENDIENTE
    actividad.save(update_fields=["estado_verificacion"])
    _registrar_cambio(usuario, actividad, ANTECEDENTES, PENDIENTE, "Corregida por el autor.")
