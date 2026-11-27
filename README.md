# JavierAvilaExamen — Tutorías CFT San Agustín

Aplicación web desarrollada con Django para gestionar tutorías y actividades de apoyo académico. Los alumnos pueden buscar tutorías e inscribirse. El administrador puede gestionar usuarios, carreras y tutorías, y consultar reportes.

El proyecto usa MariaDB como base de datos. Las consultas de administración se pueden ejecutar desde HeidiSQL.

## 1. Instalar las dependencias

Abre PowerShell en la carpeta donde se encuentra `manage.py`. Las dependencias incluidas corresponden a Python 3.14 de 64 bits en Windows.

Si ya tienes la carpeta `venv`, ejecuta:

```powershell
.\venv\Scripts\python.exe -m pip install --no-index --find-links .\dependencias -r .\requirements.txt
```

Si todavía no tienes el entorno virtual, créalo primero:

```powershell
py -3.14 -m venv venv
```

## 2. Crear la base de datos en HeidiSQL

Con MariaDB en ejecución, abre tu conexión en HeidiSQL y ejecuta esta consulta:

```sql
CREATE DATABASE IF NOT EXISTS JavierAvilaExamen CHARACTER SET utf8mb4;
```

Revisa la sección `DATABASES` de `JavierAvilaExamen/settings.py`. El nombre de la base debe ser `JavierAvilaExamen`. El servidor, el usuario, la contraseña y el puerto deben coincidir con tu conexión de HeidiSQL. En este proyecto el puerto configurado es `3307`. Si tu conexión usa otro, ajusta ese valor.

## 3. Ejecutar el proyecto

Desde la carpeta que contiene `manage.py`, ejecuta:

```powershell
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py cargar_demo
.\venv\Scripts\python.exe manage.py runserver
```

- `migrate` crea las tablas del proyecto en MariaDB.
- `cargar_demo` carga carreras, usuarios, tutorías e inscripciones de ejemplo. Las fechas de las tutorías se calculan al cargar los datos.
- `runserver` inicia la aplicación. Abre <http://127.0.0.1:8000/> en el navegador.

Puedes actualizar el panel de HeidiSQL y expandir `JavierAvilaExamen` para comprobar que se crearon las tablas.

## 4. Cuentas de demostración

| Perfil | Usuario | Contraseña de demostración |
| --- | --- | --- |
| Administrador | `admin_demo` | `FaroDemo!482` |
| Alumna de programación | `alumna_demo` | `FaroDemo!482` |
| Alumno de programación | `alumno_demo` | `FaroDemo!482` |
| Alumna de administración | `alumna_gestion_demo` | `FaroDemo!482` |

## 5. Recorrido de demostración

1. Ingresa como `alumna_demo`. En **Oferta**, busca una tutoría por nombre o usa los filtros de área, carrera y fecha.
2. Intenta inscribirte en **Consultas SQL desde cero**. El sistema avisa que su horario se cruza con **Python paso a paso**, donde la alumna ya está inscrita.
3. Abre **Matemática para evaluaciones** para ver cómo se informa que los cupos están agotados.
4. En **Mis inscripciones**, cambia **Organiza tu semana de estudio** por **Revisión de proyectos**. Confirma tu participación y descarga el archivo de calendario, que incluye un recordatorio 30 minutos antes.
5. Ingresa como `admin_demo`. Revisa **Tutorías**, **Usuarios**, **Carreras** y **Reportes**. Intenta eliminar una tutoría con alumnos inscritos para comprobar que el sistema bloquea la eliminación.

## 6. Ejecutar las pruebas

Para ejecutar las pruebas con MariaDB, la cuenta configurada debe tener permiso para crear una base temporal de pruebas:

```powershell
.\venv\Scripts\python.exe manage.py test
```

Para ejecutar las mismas pruebas con SQLite en memoria:

```powershell
.\venv\Scripts\python.exe manage.py test --settings=JavierAvilaExamen.settings_pruebas
```

## 7. Manuales de usuario

- [Manual del alumno](manuales/Manual_Alumno.pdf)
- [Manual del administrador](manuales/Manual_Administrador.pdf)