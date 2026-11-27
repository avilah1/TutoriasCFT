from django.contrib import admin

from .models import Carrera, Usuario


@admin.register(Carrera, Usuario)
class UsuariosLecturaAdmin(admin.ModelAdmin):
    """Las cuentas y carreras se gestionan desde las pantallas del proyecto."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
