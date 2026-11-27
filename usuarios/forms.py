from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Carrera, Usuario


class RegistroForm(UserCreationForm):
    first_name = forms.CharField(label="Nombre", max_length=150)
    last_name = forms.CharField(label="Apellido", max_length=150)
    email = forms.EmailField(label="Correo electrónico")
    carrera = forms.ModelChoiceField(label="Carrera", queryset=Carrera.objects.all())

    class Meta:
        model = Usuario
        fields = ("username", "first_name", "last_name", "email", "carrera")


class UsuarioForm(forms.ModelForm):
    is_staff = forms.TypedChoiceField(
        label="Perfil", choices=[("0", "Alumno"), ("1", "Administrador")],
        coerce=lambda valor: valor in ("1", True), initial="0",
    )

    class Meta:
        model = Usuario
        fields = ("username", "first_name", "last_name", "email", "carrera", "is_staff", "is_active")
        labels = {"first_name": "Nombre", "last_name": "Apellido", "is_active": "Cuenta activa"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["is_staff"].initial = "1" if self.instance.is_staff else "0"
        self.initial["is_staff"] = self.fields["is_staff"].initial
        for campo in ("first_name", "last_name", "email"):
            self.fields[campo].required = True

    def clean(self):
        datos = super().clean()
        if datos.get("is_staff") is False and not datos.get("carrera"):
            self.add_error("carrera", "Selecciona una carrera para el alumno.")
        if datos.get("is_staff"):
            datos["carrera"] = None
        return datos


class AltaUsuarioForm(UsuarioForm, UserCreationForm):
    class Meta(UsuarioForm.Meta):
        fields = UsuarioForm.Meta.fields


class CarreraForm(forms.ModelForm):
    class Meta:
        model = Carrera
        fields = ("nombre",)
