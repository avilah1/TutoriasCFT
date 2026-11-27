from datetime import time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalogo.models import Inscripcion, Tutoria
from catalogo.services import bloquear_agenda
from usuarios.models import Carrera, Usuario


class Command(BaseCommand):
    help = "Carga datos ficticios para demostrar el sistema en una base de desarrollo."

    @transaction.atomic
    def handle(self, *args, **options):
        bloquear_agenda()
        if Usuario.objects.filter(username="admin_demo").exists():
            self.stdout.write(self.style.WARNING(
                "Ya existe admin_demo. Los datos actuales se conservan. Usa una base vacía para una demo nueva."
            ))
            return
        nombres = ["alumna_demo", "alumno_demo", "alumna_gestion_demo"]
        if Usuario.objects.filter(username__in=nombres).exists():
            raise CommandError("Uno de los usuarios de ejemplo ya existe. Usa una base vacía.")
        programacion, _ = Carrera.objects.get_or_create(nombre="Analista Programador")
        gestion, _ = Carrera.objects.get_or_create(nombre="Técnico en Administración")
        Carrera.objects.get_or_create(nombre="Técnico en Trabajo Social")

        Usuario.objects.create_user(
            username="admin_demo", password="FaroDemo!482", first_name="Camila",
            last_name="Soto", email="admin@example.com", is_staff=True, is_superuser=True,
        )
        eva = Usuario.objects.create_user(
            username="alumna_demo", password="FaroDemo!482", first_name="Eva",
            last_name="Muñoz", email="eva@example.com", carrera=programacion,
        )
        diego = Usuario.objects.create_user(
            username="alumno_demo", password="FaroDemo!482", first_name="Diego",
            last_name="Rojas", email="diego@example.com", carrera=programacion,
        )
        josefa = Usuario.objects.create_user(
            username="alumna_gestion_demo", password="FaroDemo!482", first_name="Josefa",
            last_name="Silva", email="josefa@example.com", carrera=gestion,
        )

        hoy = timezone.localdate()
        datos = [
            ("Python paso a paso", "Programación", 2, 10, 0, 11, 0, 4, programacion, "Laboratorio 2",
             "Practica funciones, listas y control de errores con ejercicios guiados."),
            ("Consultas SQL desde cero", "Bases de datos", 2, 10, 30, 11, 30, 6, programacion, "Laboratorio 1",
             "Practica SELECT, filtros y relaciones usando consultas de ejemplo."),
            ("Organiza tu semana de estudio", "Técnicas de estudio", 3, 16, 0, 17, 0, 8, None, "Sala 204",
             "Planifica tiempos de estudio y prepara un calendario para tus evaluaciones."),
            ("Matemática para evaluaciones", "Matemáticas", 4, 11, 0, 12, 0, 1, None, "Sala 105",
             "Resuelve ejercicios de porcentajes, proporciones y operaciones en contexto."),
            ("Revisión de proyectos", "Proyectos", 5, 14, 0, 15, 0, 6, None, "Sala virtual de apoyo",
             "Trae los avances de tu proyecto y recibe retroalimentación del tutor."),
            ("Preparación de informes", "Técnicas de estudio", 6, 15, 0, 16, 0, 10, gestion, "Sala 106",
             "Ordena tus evidencias, revisa la rúbrica y prepara la presentación final."),
        ]
        tutorias = []
        for nombre, area, dias, hi, mi, hf, mf, cupo, carrera, lugar, descripcion in datos:
            tutoria = Tutoria.objects.create(
                nombre=nombre, descripcion=descripcion, area=area, fecha=hoy + timedelta(days=dias),
                hora_inicio=time(hi, mi), hora_termino=time(hf, mf), cupo_maximo=cupo, carrera=carrera,
                lugar=lugar, modalidad=Tutoria.Modalidad.EN_LINEA if dias == 5 else Tutoria.Modalidad.PRESENCIAL,
            )
            tutorias.append(tutoria)

        Inscripcion.objects.create(alumno=eva, tutoria=tutorias[0], estado=Inscripcion.Estado.CONFIRMADA)
        Inscripcion.objects.create(alumno=diego, tutoria=tutorias[0])
        Inscripcion.objects.create(alumno=eva, tutoria=tutorias[2])
        Inscripcion.objects.create(alumno=josefa, tutoria=tutorias[3], estado=Inscripcion.Estado.CONFIRMADA)
        self.stdout.write(self.style.SUCCESS("Demo cargada. Revisa README.md para las cuentas y el recorrido."))
