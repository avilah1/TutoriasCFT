from datetime import time, timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalogo.models import ComentarioTutoria, Inscripcion, Tutoria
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

    def test_detalle_muestra_mensaje_acorde_al_rol(self):
        tutoria = self.tutoria("Taller de Python")
        detalle = self.ruta("detalle", tutoria)
        self.assertContains(self.client.get(detalle), "¿Te gustaría participar?")

        self.client.force_login(self.admin)
        respuesta = self.client.get(detalle)
        self.assertContains(respuesta, "Gestiona esta actividad")
        self.assertContains(respuesta, "Editar tutoría")
        self.assertNotContains(respuesta, "¿Te gustaría participar?")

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

    def test_comentarios_disponibles_desde_el_termino_y_solo_una_vez(self):
        ahora = timezone.localtime().replace(hour=11, minute=0, second=0, microsecond=0)
        tutoria = self.tutoria("SQL", fecha=ahora.date())
        pendiente = Inscripcion.objects.create(alumno=self.alumna, tutoria=tutoria)
        confirmada = Inscripcion.objects.create(
            alumno=self.alumno, tutoria=tutoria, estado=Inscripcion.Estado.CONFIRMADA,
        )
        self.client.force_login(self.alumna)
        panel = self.ruta("mis_inscripciones")
        ruta = self.ruta("comentar", pendiente)

        with patch("catalogo.views.timezone.now", return_value=ahora - timedelta(seconds=1)):
            self.assertNotContains(self.client.get(panel), "Dejar comentario")
            self.assertContains(self.client.post(ruta, {"texto": "Antes"}, follow=True), "cuando termine")
            self.assertFalse(ComentarioTutoria.objects.exists())

        with patch("catalogo.views.timezone.now", return_value=ahora):
            self.assertContains(self.client.get(panel), "Dejar comentario")
            self.assertContains(self.client.get(ruta), "Guardar comentario")
            self.assertEqual(self.client.post(ruta, {"texto": " "}).status_code, 200)
            self.assertEqual(self.client.post(ruta, {"texto": "x" * 1001}).status_code, 200)
            self.assertFalse(ComentarioTutoria.objects.exists())
            self.assertRedirects(self.client.post(ruta, {"texto": "Buen ejercicio"}), panel)
            self.assertContains(self.client.get(panel), "Buen ejercicio")
            self.assertNotContains(self.client.get(panel), "Dejar comentario")
            self.assertContains(self.client.post(ruta, {"texto": "Otro"}, follow=True), "Ya dejaste un comentario")
            self.assertEqual(ComentarioTutoria.objects.filter(inscripcion=pendiente).count(), 1)

            self.client.force_login(self.alumno)
            self.assertNotContains(self.client.get(panel), "Buen ejercicio")
            self.assertRedirects(
                self.client.post(self.ruta("comentar", confirmada), {"texto": "Me sirvió"}), panel,
            )
            self.assertEqual(ComentarioTutoria.objects.count(), 2)

    def test_permisos_y_listado_de_comentarios(self):
        dia_anterior = timezone.localdate() - timedelta(days=1)
        sesion = self.tutoria("SQL", fecha=dia_anterior)
        otra_sesion = self.tutoria("Python", fecha=dia_anterior)
        ajena = Inscripcion.objects.create(alumno=self.alumno, tutoria=sesion)
        cancelada = Inscripcion.objects.create(
            alumno=self.alumna, tutoria=sesion, estado=Inscripcion.Estado.CANCELADA,
        )
        otra_inscripcion = Inscripcion.objects.create(alumno=self.alumno, tutoria=otra_sesion)
        ComentarioTutoria.objects.create(inscripcion=ajena, texto="Comentario SQL")
        ComentarioTutoria.objects.create(inscripcion=otra_inscripcion, texto="Comentario Python")
        listado = self.ruta("comentarios_tutoria", sesion)
        self.client.force_login(self.alumna)
        self.assertEqual(self.client.post(self.ruta("comentar", ajena), {"texto": "Intruso"}).status_code, 404)
        self.assertEqual(self.client.post(self.ruta("comentar", cancelada), {"texto": "Cancelada"}).status_code, 404)
        self.assertEqual(self.client.get(listado).status_code, 403)

        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.ruta("gestion")), listado)
        respuesta = self.client.get(listado)
        self.assertContains(respuesta, self.alumno.nombre_visible)
        self.assertContains(respuesta, "Comentario SQL")
        self.assertNotContains(respuesta, "Comentario Python")
        self.assertEqual(self.client.post(self.ruta("comentar", ajena), {"texto": "Administrador"}).status_code, 403)

    def test_editar_y_eliminar_comentario_respetan_el_plazo_y_el_autor(self):
        ahora = timezone.now()
        sesion = self.tutoria("SQL", fecha=timezone.localdate() - timedelta(days=1))
        inscripcion = Inscripcion.objects.create(alumno=self.alumna, tutoria=sesion)
        with patch("catalogo.views.timezone.now", return_value=ahora):
            comentario = ComentarioTutoria.objects.create(inscripcion=inscripcion, texto="Original")
        editar = self.ruta("editar_comentario", comentario)
        eliminar = self.ruta("eliminar_comentario", comentario)
        panel = self.ruta("mis_inscripciones")

        self.client.force_login(self.alumno)
        self.assertEqual(self.client.post(editar, {"texto": "Ajeno"}).status_code, 404)
        self.assertEqual(self.client.post(eliminar).status_code, 404)

        self.client.force_login(self.alumna)
        with patch("catalogo.views.timezone.now", return_value=ahora + timedelta(minutes=4, seconds=59)):
            respuesta = self.client.get(panel)
            self.assertContains(respuesta, editar)
            self.assertContains(respuesta, eliminar)
            self.assertContains(self.client.get(editar), "Original")
            self.assertContains(self.client.get(eliminar), "Sí, eliminar comentario")
            self.assertRedirects(self.client.post(editar, {"texto": "Corregido"}), panel)
            comentario.refresh_from_db()
            self.assertEqual(comentario.creado, ahora)

        with patch("catalogo.views.timezone.now", return_value=ahora + timedelta(minutes=5)):
            self.assertNotContains(self.client.get(panel), editar)
            self.assertContains(self.client.post(editar, {"texto": "Tarde"}, follow=True), "Ya pasaron")
            self.assertContains(self.client.post(eliminar, follow=True), "Ya pasaron")
        comentario.refresh_from_db()
        self.assertEqual(comentario.texto, "Corregido")

    def test_republicar_despues_de_eliminar_reinicia_el_plazo(self):
        primera_hora = timezone.now()
        nueva_hora = primera_hora + timedelta(minutes=4)
        sesion = self.tutoria("SQL", fecha=timezone.localdate() - timedelta(days=1))
        inscripcion = Inscripcion.objects.create(alumno=self.alumna, tutoria=sesion)
        self.client.force_login(self.alumna)
        publicar = self.ruta("comentar", inscripcion)
        panel = self.ruta("mis_inscripciones")
        with patch("catalogo.views.timezone.now", return_value=primera_hora):
            self.assertRedirects(self.client.post(publicar, {"texto": "Primer comentario"}), panel)
        anterior = inscripcion.comentario
        eliminar = self.ruta("eliminar_comentario", anterior)

        with patch("catalogo.views.timezone.now", return_value=nueva_hora):
            self.assertRedirects(self.client.post(eliminar), panel)
            self.assertFalse(ComentarioTutoria.objects.filter(pk=anterior.pk).exists())
            self.assertContains(self.client.get(panel), "Dejar comentario")
            self.assertRedirects(self.client.post(publicar, {"texto": "Nuevo comentario"}), panel)
        nuevo = ComentarioTutoria.objects.get(inscripcion=inscripcion)
        self.assertEqual(nuevo.creado, nueva_hora)

        editar = self.ruta("editar_comentario", nuevo)
        with patch("catalogo.views.timezone.now", return_value=nueva_hora + timedelta(minutes=4, seconds=59)):
            self.assertEqual(self.client.post(eliminar).status_code, 404)
            self.assertRedirects(self.client.post(editar, {"texto": "Nuevo texto"}), panel)
        with patch("catalogo.views.timezone.now", return_value=nueva_hora + timedelta(minutes=5)):
            self.assertContains(self.client.post(editar, {"texto": "Tarde"}, follow=True), "Ya pasaron")
        nuevo.refresh_from_db()
        self.assertEqual(nuevo.texto, "Nuevo texto")

    def test_conserva_el_comentario_si_se_reprograma_la_tutoria(self):
        sesion = self.tutoria("Reprogramada", fecha=timezone.localdate() - timedelta(days=1))
        inscripcion = Inscripcion.objects.create(alumno=self.alumna, tutoria=sesion)
        self.client.force_login(self.alumna)
        self.client.post(self.ruta("comentar", inscripcion), {"texto": "Comentario original"})
        sesion.fecha = self.dia
        sesion.save(update_fields=["fecha"])
        alternativa = self.tutoria("Otra tutoría")
        self.assertContains(
            self.client.post(self.ruta("cambiar", inscripcion), {"tutoria": alternativa.pk}, follow=True),
            "No puedes cambiar",
        )
        self.assertContains(
            self.client.post(self.ruta("cancelar", inscripcion), follow=True), "No puedes cancelar",
        )
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.tutoria, sesion)
        self.assertEqual(inscripcion.estado, Inscripcion.Estado.PENDIENTE)
        self.assertEqual(inscripcion.comentario.texto, "Comentario original")

    def test_carga_demo_repetible_sin_duplicar(self):
        salida = StringIO()
        call_command("cargar_demo", stdout=salida)
        self.assertEqual(Tutoria.objects.count(), 6)
        self.assertEqual(Inscripcion.objects.count(), 4)
        call_command("cargar_demo", stdout=salida)
        self.assertEqual(Tutoria.objects.count(), 6)
