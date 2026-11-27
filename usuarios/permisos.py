from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from functools import wraps


def solo_administrador(vista):
    @login_required
    @wraps(vista)
    def comprobar(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return vista(request, *args, **kwargs)

    return comprobar


def solo_alumno(vista):
    @login_required
    @wraps(vista)
    def comprobar(request, *args, **kwargs):
        if request.user.is_staff or not request.user.carrera_id:
            raise PermissionDenied
        return vista(request, *args, **kwargs)

    return comprobar
