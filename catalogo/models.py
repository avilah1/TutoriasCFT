from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from usuarios.models import Carrera, Usuario


class Tutoria(models.Model):
    class Modalidad(models.TextChoices):
        PRESENCIAL = "presencial", "Presencial"
        EN_LINEA = "en_linea", "En línea"

    nombre = models.CharField(max_length=140)
    descripcion = models.TextField("descripción")
    area = models.CharField("área", max_length=80)
    carrera = models.ForeignKey(Carrera, on_delete=models.PROTECT, blank=True, null=True)
    fecha = models.DateField()
    hora_inicio = models.TimeField("hora de inicio")
    hora_termino = models.TimeField("hora de término")
    modalidad = models.CharField(max_length=12, choices=Modalidad.choices)
    lugar = models.CharField("sala o enlace", max_length=250)
    cupo_maximo = models.PositiveIntegerField("cupo máximo", validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["fecha", "hora_inicio", "nombre"]
        verbose_name_plural = "tutorías"
        constraints = [
            models.CheckConstraint(condition=Q(cupo_maximo__gte=1), name="tutoria_cupo_positivo"),
            models.CheckConstraint(condition=Q(hora_termino__gt=models.F("hora_inicio")), name="tutoria_horario_valido"),
        ]

    def __str__(self):
        return self.nombre

    def clean(self):
        if self.hora_inicio and self.hora_termino and self.hora_inicio >= self.hora_termino:
            raise ValidationError({"hora_termino": "La hora de término debe ser posterior al inicio."})


class Inscripcion(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        CONFIRMADA = "confirmada", "Confirmada"
        CANCELADA = "cancelada", "Cancelada"

    alumno = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="inscripciones")
    tutoria = models.ForeignKey(Tutoria, on_delete=models.PROTECT, related_name="inscripciones")
    estado = models.CharField(max_length=11, choices=Estado.choices, default=Estado.PENDIENTE)
    creado = models.DateTimeField(auto_now_add=True)
    # MariaDB permite varios NULL en un índice único: las cancelaciones no ocupan cupo.
    activa_unica = models.GeneratedField(
        expression=models.Case(
            models.When(estado__in=["pendiente", "confirmada"], then=models.Value(1)),
            default=models.Value(None),
        ),
        output_field=models.PositiveSmallIntegerField(),
        db_persist=True,
        null=True,
    )

    class Meta:
        verbose_name_plural = "inscripciones"
        constraints = [
            models.UniqueConstraint(
                fields=["alumno", "tutoria", "activa_unica"],
                name="inscripcion_activa_unica",
            ),
        ]

    def __str__(self):
        return f"{self.alumno} · {self.tutoria}"


ESTADOS_ACTIVOS = (Inscripcion.Estado.PENDIENTE, Inscripcion.Estado.CONFIRMADA)


class ComentarioTutoria(models.Model):
    inscripcion = models.OneToOneField(
        Inscripcion, on_delete=models.CASCADE, related_name="comentario",
    )
    texto = models.TextField("comentario", max_length=1000)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado", "-pk"]

    def esta_en_plazo(self, ahora):
        return ahora < self.creado + timedelta(minutes=5)


class ControlAgenda(models.Model):
    """Fila compartida para serializar los cambios de cupo, horario y carrera."""
