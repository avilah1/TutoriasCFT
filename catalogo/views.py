from datetime import timezone as utc_timezone

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from usuarios.models import Usuario
from usuarios.permisos import solo_administrador, solo_alumno
from .forms import CambioForm, ComentarioTutoriaForm, FiltroOfertaForm, TutoriaForm
from .models import ComentarioTutoria, ESTADOS_ACTIVOS, Inscripcion, Tutoria
from .services import bloquear_agenda, fin_tutoria, inicio_tutoria, validar_inscripcion


def con_cupos():
    return Tutoria.objects.select_related("carrera").annotate(
        inscritos=Count("inscripciones", filter=Q(inscripciones__estado__in=ESTADOS_ACTIVOS)),
        disponibles=F("cupo_maximo") - F("inscritos"),
    )


def proximas():
    ahora = timezone.localtime()
    hora = ahora.time().replace(tzinfo=None)
    return con_cupos().filter(Q(fecha__gt=ahora.date()) | Q(fecha=ahora.date(), hora_inicio__gt=hora))


def oferta(request, plantilla="catalogo/oferta.html"):
    form = FiltroOfertaForm(request.GET if request.GET else None)
    tutorias = proximas()
    if form.is_valid():
        datos = form.cleaned_data
        if datos["q"]:
            tutorias = tutorias.filter(Q(nombre__icontains=datos["q"]) | Q(descripcion__icontains=datos["q"]))
        if datos["area"]:
            tutorias = tutorias.filter(area=datos["area"])
        if datos["carrera"]:
            tutorias = tutorias.filter(Q(carrera=datos["carrera"]) | Q(carrera__isnull=True))
        if datos["fecha"]:
            tutorias = tutorias.filter(fecha=datos["fecha"])
    return render(request, plantilla, {"tutorias": tutorias, "form": form})


def detalle(request, pk):
    tutoria = get_object_or_404(con_cupos(), pk=pk)
    inscrito = False
    if request.user.is_authenticated:
        inscrito = tutoria.inscripciones.filter(alumno=request.user, estado__in=ESTADOS_ACTIVOS).exists()
    return render(request, "catalogo/detalle.html", {
        "tutoria": tutoria, "inscrito": inscrito, "comenzada": inicio_tutoria(tutoria) <= timezone.now(),
    })


@solo_alumno
@require_POST
@transaction.atomic
def inscribirse(request, pk):
    bloquear_agenda()
    alumno = get_object_or_404(Usuario, pk=request.user.pk, is_active=True, is_staff=False, carrera__isnull=False)
    tutoria = get_object_or_404(Tutoria, pk=pk)
    try:
        validar_inscripcion(alumno, tutoria)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("catalogo:detalle", pk=pk)
    Inscripcion.objects.create(alumno=alumno, tutoria=tutoria)
    messages.success(request, "Inscripción registrada. Puedes confirmarla desde tu panel.")
    return redirect("catalogo:mis_inscripciones")


@solo_alumno
def mis_inscripciones(request):
    inscripciones = request.user.inscripciones.select_related("tutoria", "comentario").order_by(
        "tutoria__fecha", "tutoria__hora_inicio",
    )
    ahora = timezone.now()
    hoy = timezone.localdate(ahora)
    for inscripcion in inscripciones:
        activa = inscripcion.estado in ESTADOS_ACTIVOS
        comentario = getattr(inscripcion, "comentario", None)
        tiene_comentario = comentario is not None
        inscripcion.puede_editar = activa and inicio_tutoria(inscripcion.tutoria) > ahora
        inscripcion.puede_cancelar = activa and not tiene_comentario and inscripcion.tutoria.fecha > hoy
        inscripcion.puede_comentar = activa and not tiene_comentario and fin_tutoria(inscripcion.tutoria) <= ahora
        inscripcion.puede_modificar_comentario = tiene_comentario and comentario.esta_en_plazo(ahora)
    return render(request, "catalogo/mis_inscripciones.html", {"inscripciones": inscripciones})


@solo_alumno
@require_http_methods(["GET", "POST"])
@transaction.atomic
def comentar(request, pk):
    if request.method == "POST":
        bloquear_agenda()
    inscripcion = get_object_or_404(
        request.user.inscripciones.select_related("tutoria", "comentario"),
        pk=pk,
        estado__in=ESTADOS_ACTIVOS,
    )
    if hasattr(inscripcion, "comentario"):
        messages.info(request, "Ya dejaste un comentario para esta tutoría.")
        return redirect("catalogo:mis_inscripciones")
    if fin_tutoria(inscripcion.tutoria) > timezone.now():
        messages.error(request, "Podrás comentar cuando termine la tutoría.")
        return redirect("catalogo:mis_inscripciones")

    form = ComentarioTutoriaForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        comentario = form.save(commit=False)
        comentario.inscripcion = inscripcion
        comentario.save()
        messages.success(request, "Tu comentario se guardó correctamente.")
        return redirect("catalogo:mis_inscripciones")
    return render(request, "formulario.html", {
        "form": form,
        "titulo": "Dejar comentario",
        "descripcion": f"Tutoría: {inscripcion.tutoria}",
        "volver": reverse("catalogo:mis_inscripciones"),
        "boton": "Guardar comentario",
    })


@solo_alumno
@require_http_methods(["GET", "POST"])
@transaction.atomic
def modificar_comentario(request, pk, eliminar=False):
    if request.method == "POST":
        bloquear_agenda()
    comentario = get_object_or_404(
        ComentarioTutoria.objects.select_related("inscripcion__tutoria"),
        pk=pk,
        inscripcion__alumno=request.user,
    )
    if not comentario.esta_en_plazo(timezone.now()):
        messages.error(request, "Ya pasaron los cinco minutos para modificar tu comentario.")
        return redirect("catalogo:mis_inscripciones")

    tutoria = comentario.inscripcion.tutoria
    volver = reverse("catalogo:mis_inscripciones")
    if eliminar:
        if request.method == "POST":
            comentario.delete()
            messages.success(request, "Comentario eliminado. Puedes volver a comentar esta tutoría.")
            return redirect("catalogo:mis_inscripciones")
        return render(request, "confirmar.html", {
            "titulo": "Eliminar comentario",
            "objeto": tutoria,
            "volver": volver,
            "boton": "Sí, eliminar comentario",
        })

    form = ComentarioTutoriaForm(
        request.POST if request.method == "POST" else None, instance=comentario,
    )
    if form.is_valid():
        form.save()
        messages.success(request, "Tu comentario se actualizó correctamente.")
        return redirect("catalogo:mis_inscripciones")
    return render(request, "formulario.html", {
        "form": form,
        "titulo": "Editar comentario",
        "descripcion": f"Tutoría: {tutoria}",
        "volver": volver,
        "boton": "Guardar cambios",
    })


@solo_alumno
@require_http_methods(["GET", "POST"])
@transaction.atomic
def cambiar(request, pk):
    if request.method == "POST":
        bloquear_agenda()
    alumno = get_object_or_404(Usuario, pk=request.user.pk, is_active=True, is_staff=False, carrera__isnull=False)
    inscripcion = get_object_or_404(
        alumno.inscripciones.select_related("tutoria", "comentario"), pk=pk, estado__in=ESTADOS_ACTIVOS,
    )
    if hasattr(inscripcion, "comentario"):
        messages.error(request, "No puedes cambiar una inscripción que ya tiene un comentario.")
        return redirect("catalogo:mis_inscripciones")
    if inicio_tutoria(inscripcion.tutoria) <= timezone.now():
        messages.error(request, "La tutoría original ya comenzó o pasó.")
        return redirect("catalogo:mis_inscripciones")
    alternativas = proximas().filter(
        Q(carrera=alumno.carrera) | Q(carrera__isnull=True),
    ).exclude(pk=inscripcion.tutoria_id)
    if request.method == "GET":
        alternativas = alternativas.filter(disponibles__gt=0)
    form = CambioForm(request.POST if request.method == "POST" else None, oferta=alternativas)
    if form.is_valid():
        tutoria = form.cleaned_data["tutoria"]
        try:
            validar_inscripcion(alumno, tutoria, anterior=inscripcion.pk)
        except ValidationError as error:
            form.add_error("tutoria", error)
        else:
            inscripcion.tutoria = tutoria
            inscripcion.estado = Inscripcion.Estado.PENDIENTE
            inscripcion.save(update_fields=["tutoria", "estado"])
            messages.success(request, "Inscripción cambiada. Confirma tu participación en la nueva tutoría.")
            return redirect("catalogo:mis_inscripciones")
    return render(request, "formulario.html", {
        "form": form, "titulo": "Cambiar tutoría", "descripcion": f"Inscripción actual: {inscripcion.tutoria}",
        "volver": reverse("catalogo:mis_inscripciones"), "boton": "Cambiar inscripción",
    })


@solo_alumno
@require_POST
@transaction.atomic
def confirmar(request, pk):
    bloquear_agenda()
    inscripcion = get_object_or_404(
        request.user.inscripciones.select_related("tutoria"), pk=pk, estado__in=ESTADOS_ACTIVOS,
    )
    if inicio_tutoria(inscripcion.tutoria) <= timezone.now():
        messages.error(request, "Solo puedes confirmar antes de que comience la tutoría.")
    else:
        inscripcion.estado = Inscripcion.Estado.CONFIRMADA
        inscripcion.save(update_fields=["estado"])
        messages.success(request, "Tu participación está confirmada.")
    return redirect("catalogo:mis_inscripciones")


@solo_alumno
@require_http_methods(["GET", "POST"])
@transaction.atomic
def cancelar(request, pk):
    if request.method == "POST":
        bloquear_agenda()
    inscripcion = get_object_or_404(
        request.user.inscripciones.select_related("tutoria", "comentario"), pk=pk, estado__in=ESTADOS_ACTIVOS,
    )
    if hasattr(inscripcion, "comentario"):
        messages.error(request, "No puedes cancelar una inscripción que ya tiene un comentario.")
        return redirect("catalogo:mis_inscripciones")
    if inscripcion.tutoria.fecha <= timezone.localdate():
        messages.error(request, "Solo puedes cancelar hasta el día anterior a la tutoría.")
        return redirect("catalogo:mis_inscripciones")
    if request.method == "POST":
        inscripcion.estado = Inscripcion.Estado.CANCELADA
        inscripcion.save(update_fields=["estado"])
        messages.success(request, "Inscripción cancelada. El cupo quedó disponible.")
        return redirect("catalogo:mis_inscripciones")
    return render(request, "confirmar.html", {
        "titulo": "Cancelar inscripción", "objeto": inscripcion.tutoria,
        "volver": reverse("catalogo:mis_inscripciones"), "boton": "Sí, cancelar inscripción",
    })


def texto_ical(valor):
    return str(valor).replace("\\", "\\\\").replace("\r\n", "\n").replace(
        "\r", "\n",
    ).replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def plegar_ical(linea):
    partes = []
    parte = ""
    largo = 0
    for caracter in linea:
        bytes_caracter = len(caracter.encode("utf-8"))
        if largo + bytes_caracter > 75:
            partes.append(parte)
            parte, largo = " ", 1
        parte += caracter
        largo += bytes_caracter
    return "\r\n".join([*partes, parte])


@solo_alumno
def calendario(request, pk):
    inscripcion = get_object_or_404(
        request.user.inscripciones.select_related("tutoria"), pk=pk, estado__in=ESTADOS_ACTIVOS,
    )
    tutoria = inscripcion.tutoria
    fin = fin_tutoria(tutoria)
    fecha_utc = "%Y%m%dT%H%M%SZ"
    lineas = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//APR076//Tutorias CFT//ES",
        "BEGIN:VEVENT", f"UID:inscripcion-{inscripcion.pk}@tutorias-cft",
        f"DTSTAMP:{timezone.now():{fecha_utc}}",
        f"DTSTART:{inicio_tutoria(tutoria).astimezone(utc_timezone.utc):{fecha_utc}}",
        f"DTEND:{fin.astimezone(utc_timezone.utc):{fecha_utc}}",
        f"SUMMARY:{texto_ical(tutoria.nombre)}", f"LOCATION:{texto_ical(tutoria.lugar)}",
        f"DESCRIPTION:{texto_ical(tutoria.descripcion)}",
        "BEGIN:VALARM", "TRIGGER:-PT30M", "ACTION:DISPLAY",
        f"DESCRIPTION:{texto_ical(tutoria.nombre)}", "END:VALARM", "END:VEVENT", "END:VCALENDAR",
    ]
    response = HttpResponse("\r\n".join(map(plegar_ical, lineas)) + "\r\n", content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="tutoria.ics"'
    return response


@solo_administrador
def gestion(request):
    return render(request, "catalogo/gestion.html", {"tutorias": con_cupos()})


@solo_administrador
@require_http_methods(["GET"])
def comentarios_tutoria(request, pk):
    tutoria = get_object_or_404(Tutoria, pk=pk)
    comentarios = ComentarioTutoria.objects.filter(inscripcion__tutoria=tutoria).select_related("inscripcion__alumno")
    return render(request, "catalogo/comentarios_tutoria.html", {"tutoria": tutoria, "comentarios": comentarios})


@solo_administrador
@transaction.atomic
def editar_tutoria(request, pk=None):
    if request.method == "POST":
        bloquear_agenda()
    tutoria = get_object_or_404(Tutoria, pk=pk) if pk else None
    form = TutoriaForm(request.POST if request.method == "POST" else None, instance=tutoria)
    if form.is_valid():
        form.save()
        messages.success(request, "Tutoría guardada correctamente.")
        return redirect("catalogo:gestion")
    return render(request, "formulario.html", {
        "form": form, "titulo": "Editar tutoría" if pk else "Nueva tutoría",
        "volver": reverse("catalogo:gestion"),
    })


@solo_administrador
@require_http_methods(["GET", "POST"])
@transaction.atomic
def eliminar_tutoria(request, pk):
    if request.method == "POST":
        bloquear_agenda()
    tutoria = get_object_or_404(Tutoria, pk=pk)
    if tutoria.inscripciones.filter(estado__in=ESTADOS_ACTIVOS).exists():
        messages.error(request, "No se puede eliminar una tutoría con alumnos inscritos.")
        return redirect("catalogo:gestion")
    if request.method == "POST":
        tutoria.inscripciones.filter(estado=Inscripcion.Estado.CANCELADA).delete()
        tutoria.delete()
        messages.success(request, "Tutoría eliminada.")
        return redirect("catalogo:gestion")
    return render(request, "confirmar.html", {
        "titulo": "Eliminar tutoría", "objeto": tutoria, "volver": reverse("catalogo:gestion"),
    })


@solo_administrador
def reportes(request):
    activas = Inscripcion.objects.filter(estado__in=ESTADOS_ACTIVOS)
    totales = activas.aggregate(total=Count("pk"), confirmadas=Count(
        "pk", filter=Q(estado=Inscripcion.Estado.CONFIRMADA),
    ))
    populares = list(con_cupos().filter(inscritos__gt=0).order_by("-inscritos", "nombre")[:8])
    carreras = list(
        activas.values("alumno__carrera__nombre").annotate(total=Count("pk")).order_by(
            "-total", "alumno__carrera__nombre",
        )[:10]
    )
    return render(request, "catalogo/reportes.html", {
        "totales": totales, "populares": populares, "carreras": carreras,
        "max_popular": populares[0].inscritos if populares else 1,
        "max_carrera": carreras[0]["total"] if carreras else 1,
    })
