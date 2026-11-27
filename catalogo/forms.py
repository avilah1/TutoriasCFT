from django import forms

from usuarios.models import Carrera
from .models import ComentarioTutoria, ESTADOS_ACTIVOS, Tutoria
from .services import cruces


class FiltroOfertaForm(forms.Form):
    q = forms.CharField(label="Buscar", max_length=120, required=False, widget=forms.TextInput(
        attrs={"placeholder": "Nombre o tema de una tutoría"},
    ))
    area = forms.ChoiceField(label="Área", required=False)
    carrera = forms.ModelChoiceField(label="Carrera", queryset=Carrera.objects.all(), required=False,
                                    empty_label="Todas")
    fecha = forms.DateField(label="Fecha", required=False, widget=forms.DateInput(
        attrs={"type": "date"}, format="%Y-%m-%d",
    ))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        areas = Tutoria.objects.order_by("area").values_list("area", flat=True).distinct()
        self.fields["area"].choices = [("", "Todas"), *((area, area) for area in areas)]


class TutoriaForm(forms.ModelForm):
    modalidad = forms.ChoiceField(
        label="Modalidad",
        choices=[
            ("", "Selecciona una modalidad"),
            *Tutoria.Modalidad.choices,
        ],
    )
    class Meta:
        model = Tutoria
        fields = "__all__"
        widgets = {
            "descripcion": forms.Textarea(attrs={"rows": 4}),
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "hora_inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "hora_termino": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }
        help_texts = {"carrera": "Déjala vacía si la tutoría está abierta a todas las carreras."}

    def clean(self):
        datos = super().clean()
        if not self.instance.pk:
            return datos
        inscritos = self.instance.inscripciones.filter(estado__in=ESTADOS_ACTIVOS)
        cupo = datos.get("cupo_maximo")
        if cupo is not None and cupo < inscritos.count():
            self.add_error("cupo_maximo", "El cupo debe cubrir a los alumnos ya inscritos.")
        carrera = datos.get("carrera")
        if carrera and inscritos.exclude(alumno__carrera=carrera).exists():
            self.add_error("carrera", "Ya hay alumnos inscritos de otra carrera.")
        fecha = datos.get("fecha")
        inicio = datos.get("hora_inicio")
        termino = datos.get("hora_termino")
        if fecha and inicio and termino and cruces(fecha, inicio, termino).exclude(
            tutoria=self.instance,
        ).filter(alumno_id__in=inscritos.values("alumno_id")).exists():
            self.add_error(None, "El horario propuesto se cruza con otra tutoría de un alumno inscrito.")
        return datos


class CambioForm(forms.Form):
    tutoria = forms.ModelChoiceField(
    label="Nueva tutoría",
    queryset=Tutoria.objects.none(),
    empty_label="Seleccionar tutoría",
    )

    def __init__(self, *args, oferta, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tutoria"].queryset = oferta
        self.fields["tutoria"].label_from_instance = lambda t: (
            f"{t.nombre} · {t.fecha:%d/%m/%Y} · {t.hora_inicio:%H:%M}"
        )


class ComentarioTutoriaForm(forms.ModelForm):
    class Meta:
        model = ComentarioTutoria
        fields = ("texto",)
        widgets = {"texto": forms.Textarea(attrs={"rows": 5})}
