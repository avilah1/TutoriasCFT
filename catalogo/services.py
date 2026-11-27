from datetime import datetime

from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import ControlAgenda, ESTADOS_ACTIVOS, Inscripcion


def bloquear_agenda():
    """Usar dentro de una transacción, antes de consultar o modificar la agenda."""
    ControlAgenda.objects.select_for_update().get(pk=1)


def inicio_tutoria(tutoria):
    return timezone.make_aware(datetime.combine(tutoria.fecha, tutoria.hora_inicio))


def fin_tutoria(tutoria):
    return timezone.make_aware(datetime.combine(tutoria.fecha, tutoria.hora_termino))


def cruces(fecha, hora_inicio, hora_termino):
    # Si una termina cuando la otra comienza, ambas se pueden tomar.
    return Inscripcion.objects.filter(
        estado__in=ESTADOS_ACTIVOS,
        tutoria__fecha=fecha,
        tutoria__hora_inicio__lt=hora_termino,
        tutoria__hora_termino__gt=hora_inicio,
    )


def validar_inscripcion(alumno, tutoria, anterior=None):
    if inicio_tutoria(tutoria) <= timezone.now():
        raise ValidationError("La tutoría ya comenzó o pasó.")
    if tutoria.carrera_id and tutoria.carrera_id != alumno.carrera_id:
        raise ValidationError("La tutoría está dirigida a alumnos de otra carrera.")
    if Inscripcion.objects.filter(
        alumno=alumno, tutoria=tutoria, estado__in=ESTADOS_ACTIVOS,
    ).exclude(pk=anterior).exists():
        raise ValidationError("Ya tienes una inscripción para esta tutoría.")
    if tutoria.inscripciones.filter(estado__in=ESTADOS_ACTIVOS).count() >= tutoria.cupo_maximo:
        raise ValidationError("La tutoría está llena. Elige otra con cupos disponibles.")
    if cruces(tutoria.fecha, tutoria.hora_inicio, tutoria.hora_termino).filter(
        alumno=alumno,
    ).exclude(pk=anterior).exists():
        raise ValidationError("El horario se cruza con otra de tus tutorías.")
