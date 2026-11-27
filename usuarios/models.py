from django.contrib.auth.models import AbstractUser
from django.db import models


class Carrera(models.Model):
    nombre = models.CharField("nombre", max_length=120, unique=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Usuario(AbstractUser):
    carrera = models.ForeignKey(
        Carrera, on_delete=models.PROTECT, null=True, blank=True, related_name="alumnos",
    )

    @property
    def nombre_visible(self):
        return self.get_full_name() or self.username
