from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from catalogo.models import ESTADOS_ACTIVOS
from catalogo.services import bloquear_agenda

from .forms import AltaUsuarioForm, CarreraForm, RegistroForm, UsuarioForm
from .models import Carrera, Usuario
from .permisos import solo_administrador


def registro(request):
    if request.user.is_authenticated:
        return redirect("catalogo:oferta")
    form = RegistroForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        form.save()
        messages.success(request, "Cuenta creada. Ahora puedes iniciar sesión.")
        return redirect("usuarios:login")
    return render(request, "formulario.html", {
        "form": form, "titulo": "Crear cuenta de alumno", "boton": "Registrarme",
        "volver": reverse("usuarios:login"),
    })


@login_required
def perfil(request):
    return render(request, "usuarios/perfil.html")


@solo_administrador
def usuarios(request):
    lista = Usuario.objects.select_related("carrera").order_by("username")
    return render(request, "usuarios/lista.html", {"usuarios": lista})


@solo_administrador
@transaction.atomic
def editar_usuario(request, pk=None):
    if request.method == "POST":
        bloquear_agenda()
    usuario = get_object_or_404(Usuario, pk=pk) if pk else None
    if usuario and (usuario.is_superuser or usuario == request.user):
        messages.error(request, "La cuenta principal y tu propia cuenta están protegidas.")
        return redirect("usuarios:lista")
    formulario = UsuarioForm if usuario else AltaUsuarioForm
    form = formulario(request.POST if request.method == "POST" else None, instance=usuario)
    if form.is_valid():
        nuevo = form.save(commit=False)
        historial = usuario.inscripciones.all() if usuario else None
        if nuevo.is_staff and historial is not None and historial.exists():
            form.add_error("is_staff", "Este alumno tiene historial de inscripciones.")
        elif historial is not None and historial.filter(
            estado__in=ESTADOS_ACTIVOS, tutoria__carrera__isnull=False,
        ).exclude(tutoria__carrera=nuevo.carrera).exists():
            form.add_error("carrera", "Tiene una inscripción activa en una tutoría de su carrera anterior.")
        else:
            nuevo.save()
            messages.success(request, "Usuario guardado.")
            return redirect("usuarios:lista")
    return render(request, "formulario.html", {
        "form": form, "titulo": "Editar usuario" if pk else "Nuevo usuario",
        "volver": reverse("usuarios:lista"),
    })


@solo_administrador
@require_http_methods(["GET", "POST"])
@transaction.atomic
def eliminar_usuario(request, pk):
    if request.method == "POST":
        bloquear_agenda()
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario.is_superuser or usuario == request.user:
        messages.error(request, "La cuenta principal y tu propia cuenta están protegidas.")
        return redirect("usuarios:lista")
    if request.method == "POST":
        try:
            usuario.delete()
            messages.success(request, "Usuario eliminado.")
        except ProtectedError:
            messages.error(request, "Este usuario tiene historial de inscripciones. Puedes desactivar su cuenta.")
        return redirect("usuarios:lista")
    return render(request, "confirmar.html", {
        "titulo": "Eliminar usuario", "objeto": usuario, "volver": reverse("usuarios:lista"),
    })


@solo_administrador
def carreras(request):
    return render(request, "usuarios/carreras.html", {"carreras": Carrera.objects.all()})


@solo_administrador
def editar_carrera(request, pk=None):
    carrera = get_object_or_404(Carrera, pk=pk) if pk else None
    form = CarreraForm(request.POST if request.method == "POST" else None, instance=carrera)
    if form.is_valid():
        form.save()
        messages.success(request, "Carrera guardada.")
        return redirect("usuarios:carreras")
    return render(request, "formulario.html", {
        "form": form, "titulo": "Editar carrera" if pk else "Nueva carrera",
        "volver": reverse("usuarios:carreras"),
    })


@solo_administrador
@require_http_methods(["GET", "POST"])
def eliminar_carrera(request, pk):
    carrera = get_object_or_404(Carrera, pk=pk)
    if request.method == "POST":
        try:
            carrera.delete()
            messages.success(request, "Carrera eliminada.")
        except ProtectedError:
            messages.error(request, "La carrera está asociada a alumnos o tutorías.")
        return redirect("usuarios:carreras")
    return render(request, "confirmar.html", {
        "titulo": "Eliminar carrera", "objeto": carrera, "volver": reverse("usuarios:carreras"),
    })
