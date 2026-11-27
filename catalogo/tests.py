from datetime import time, timedelta
from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Inscripcion, Tutoria
from usuarios.models import Carrera, Usuario


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class FlujosTutorias(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.carrera = Carrera.objects.create(nombre="Analista Programador")
        cls.otra_carrera = Carrera.objects.create(nombre="Administración")
        cls.alumna = Usuario.objects.create_user("eva", password="Pruebas!927", carrera=cls.carrera)
        cls.alumno = Usuario.objects.create_user("diego", carrera=cls.carrera)
        cls.admin = Usuario.objects.create_user("administrador", is_staff=True)
        cls.dia = timezone.localdate() + timedelta(days=2)

    def tutoria(self, nombre, inicio=time(10), termino=time(11), **datos):
        return Tutoria.objects.create(
            nombre=nombre, descripcion="Actividad de prueba", area="Programación",
            lugar="Sala 2", modalidad="presencial", fecha=datos.pop("fecha", self.dia),
            hora_inicio=inicio, hora_termino=termino,
            cupo_maximo=datos.pop("cupo_maximo", 4), **datos,
        )

    def ruta(self, nombre, objeto=None):
        return reverse(f"catalogo:{nombre}", args=[objeto.pk] if objeto else [])

    def test_registro_login_perfil_y_logout(self):
        respuesta = self.client.get(reverse("usuarios:registro"))
        self.assertContains(respuesta, "Crear cuenta de alumno")
        registro = {
            "username": "nuevo", "first_name": "Ana", "last_name": "Díaz",
            "email": "ana@example.com", "password1": "RamaSecreta!729", "password2": "RamaSecreta!729",
            "carrera": self.carrera.pk, "is_staff": "1",
        }
        self.assertRedirects(self.client.post(reverse("usuarios:registro"), registro), reverse("usuarios:login"))
        usuario = Usuario.objects.get(username="nuevo")
        self.assertFalse(usuario.is_staff)
        self.assertTrue(usuario.check_password(registro["password1"]))
        self.assertRedirects(self.client.post(reverse("usuarios:login"), {
            "username": "nuevo", "password": registro["password1"],
        }), reverse("inicio"))
        self.assertContains(self.client.get(reverse("usuarios:perfil")), "Ana Díaz")
        self.assertRedirects(self.client.post(reverse("usuarios:logout")), reverse("inicio"))

    def test_oferta_y_filtros(self):
        abierta = self.tutoria("Taller de Python")
        self.tutoria("Ejercicios de matemáticas", carrera=self.otra_carrera)
        self.tutoria("Actividad anterior", fecha=timezone.localdate() - timedelta(days=1))
        respuesta = self.client.get(self.ruta("oferta"), {
            "q": "python", "carrera": self.carrera.pk, "fecha": self.dia.isoformat(),
        })
        self.assertContains(respuesta, abierta.nombre)
        self.assertNotContains(respuesta, "matemáticas")
        self.assertNotContains(respuesta, "Actividad anterior")

    def test_cupos_duplicados_y_cruces(self):
        base = self.tutoria("Python", cupo_maximo=1)
        solapada = self.tutoria("SQL", time(10, 30), time(11, 30))
        contigua = self.tutoria("Estudio", time(11), time(12))
        ajena = self.tutoria("Administración", carrera=self.otra_carrera)
        self.client.force_login(self.alumna)
        self.assertRedirects(self.client.post(self.ruta("inscribirse", base)), self.ruta("mis_inscripciones"))
        self.assertContains(self.client.post(self.ruta("inscribirse", base), follow=True), "Ya tienes una inscripción")
        self.assertContains(self.client.post(self.ruta("inscribirse", solapada), follow=True), "se cruza")
        self.assertContains(self.client.post(self.ruta("inscribirse", ajena), follow=True), "otra carrera")
        self.assertRedirects(self.client.post(self.ruta("inscribirse", contigua)), self.ruta("mis_inscripciones"))
        self.client.force_login(self.alumno)
        self.assertContains(self.client.post(self.ruta("inscribirse", base), follow=True), "La tutoría está llena")
        self.assertEqual(base.inscripciones.count(), 1)

    def test_indice_permite_cancelaciones_y_rechaza_dos_activas(self):
        tutoria = self.tutoria("Cupo con historial")
        for _ in range(2):
            Inscripcion.objects.create(alumno=self.alumna, tutoria=tutoria, estado=Inscripcion.Estado.CANCELADA)
        Inscripcion.objects.create(alumno=self.alumna, tutoria=tutoria)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Inscripcion.objects.create(alumno=self.alumna, tutoria=tutoria, estado=Inscripcion.Estado.CONFIRMADA)

    def test_cambio_confirmacion_calendario_y_cancelacion(self):
        inscripcion = Inscripcion.objects.create(alumno=self.alumna, tutoria=self.tutoria("Original"))
        Inscripcion.objects.create(alumno=self.alumna, tutoria=self.tutoria("Otra", time(13), time(14)))
        llena = self.tutoria("Llena", time(11), time(12), cupo_maximo=1)
        Inscripcion.objects.create(alumno=self.alumno, tutoria=llena)
        cruzada = self.tutoria("Cruce", time(13, 30), time(14, 30))
        nueva = self.tutoria("Nueva tutoría", time(10, 15), time(11, 15))
        self.client.force_login(self.alumna)
        cambio = self.ruta("cambiar", inscripcion)
        self.assertContains(self.client.post(cambio, {"tutoria": llena.pk}), "está llena")
        self.assertContains(self.client.post(cambio, {"tutoria": cruzada.pk}), "se cruza")
        self.assertRedirects(self.client.post(cambio, {"tutoria": nueva.pk}), self.ruta("mis_inscripciones"))
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.tutoria, nueva)
        self.assertRedirects(self.client.post(self.ruta("confirmar", inscripcion)), self.ruta("mis_inscripciones"))
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.estado, Inscripcion.Estado.CONFIRMADA)
        agenda = self.client.get(self.ruta("calendario", inscripcion))
        self.assertIn(b"BEGIN:VCALENDAR\r\n", agenda.content)
        self.assertIn(b"TRIGGER:-PT30M", agenda.content)
        self.assertRedirects(self.client.post(self.ruta("cancelar", inscripcion)), self.ruta("mis_inscripciones"))
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.estado, Inscripcion.Estado.CANCELADA)

    def test_limite_cancelacion_y_acceso_ajeno(self):
        hoy = self.tutoria("Hoy", fecha=timezone.localdate())
        inscripcion = Inscripcion.objects.create(alumno=self.alumna, tutoria=hoy)
        self.client.force_login(self.alumno)
        self.assertEqual(self.client.post(self.ruta("cancelar", inscripcion)).status_code, 404)
        self.assertEqual(self.client.get(self.ruta("calendario", inscripcion)).status_code, 404)
        self.assertEqual(self.client.get(self.ruta("reportes")).status_code, 403)
        self.client.force_login(self.alumna)
        self.assertContains(
            self.client.post(self.ruta("cancelar", inscripcion), follow=True), "hasta el día anterior",
        )
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.estado, Inscripcion.Estado.PENDIENTE)

    def test_gestion_tutorias_y_reportes(self):
        ocupada = self.tutoria("Tutoría con cupos ocupados")
        Inscripcion.objects.create(alumno=self.alumna, tutoria=ocupada, estado=Inscripcion.Estado.CONFIRMADA)
        self.client.force_login(self.admin)
        datos = {
            "nombre": "Nueva de prueba", "descripcion": "Descripción", "area": "Matemáticas",
            "fecha": self.dia.isoformat(), "hora_inicio": "17:00", "hora_termino": "18:00",
            "modalidad": "presencial", "lugar": "Sala 2", "cupo_maximo": 3,
        }
        self.assertRedirects(self.client.post(self.ruta("nueva"), datos), self.ruta("gestion"))
        nueva = Tutoria.objects.get(nombre=datos["nombre"])
        datos["nombre"] = "Editada"
        self.assertRedirects(self.client.post(self.ruta("editar", nueva), datos), self.ruta("gestion"))
        nueva.refresh_from_db()
        self.assertEqual(nueva.nombre, "Editada")
        self.assertRedirects(self.client.post(self.ruta("eliminar", nueva)), self.ruta("gestion"))
        self.assertFalse(Tutoria.objects.filter(pk=nueva.pk).exists())
        self.assertContains(self.client.post(self.ruta("eliminar", ocupada), follow=True), "con alumnos inscritos")
        reporte = self.client.get(self.ruta("reportes"))
        self.assertContains(reporte, ocupada.nombre)
        self.assertContains(reporte, self.carrera.nombre)
        self.assertEqual(reporte.context["totales"], {"total": 1, "confirmadas": 1})

    def test_gestion_usuarios_y_carreras(self):
        self.client.force_login(self.admin)
        urls = lambda nombre, *args: reverse(f"usuarios:{nombre}", args=args)
        self.assertRedirects(self.client.post(urls("carrera_nueva"), {"nombre": "Logística"}), urls("carreras"))
        carrera = Carrera.objects.get(nombre="Logística")
        datos = {
            "username": "prueba", "first_name": "Luis", "last_name": "Flores",
            "email": "luis@example.com", "carrera": carrera.pk, "is_staff": "0", "is_active": "on",
            "password1": "RamaSecreta!729", "password2": "RamaSecreta!729",
        }
        self.assertRedirects(self.client.post(urls("nuevo"), datos), urls("lista"))
        usuario = Usuario.objects.get(username="prueba")
        self.assertTrue(usuario.check_password(datos["password1"]))
        datos["is_staff"] = "1"
        self.assertRedirects(self.client.post(urls("editar", usuario.pk), datos), urls("lista"))
        usuario.refresh_from_db()
        self.assertTrue(usuario.is_staff)
        self.assertIsNone(usuario.carrera)
        self.assertRedirects(self.client.post(urls("eliminar", usuario.pk)), urls("lista"))
        self.assertRedirects(self.client.post(urls("carrera_eliminar", carrera.pk)), urls("carreras"))
        self.assertFalse(Carrera.objects.filter(pk=carrera.pk).exists())

    def test_carga_demo_repetible_sin_duplicar(self):
        salida = StringIO()
        call_command("cargar_demo", stdout=salida)
        self.assertEqual(Tutoria.objects.count(), 6)
        self.assertEqual(Inscripcion.objects.count(), 4)
        call_command("cargar_demo", stdout=salida)
        self.assertEqual(Tutoria.objects.count(), 6)
