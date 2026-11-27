from django.urls import path

from . import views

app_name = "catalogo"
urlpatterns = [
    path("", views.oferta, name="oferta"),
    path("catalogo/<int:pk>/", views.detalle, name="detalle"),
    path("catalogo/<int:pk>/inscribirme/", views.inscribirse, name="inscribirse"),
    path("mis-inscripciones/", views.mis_inscripciones, name="mis_inscripciones"),
    path("mis-inscripciones/<int:pk>/cambiar/", views.cambiar, name="cambiar"),
    path("mis-inscripciones/<int:pk>/confirmar/", views.confirmar, name="confirmar"),
    path("mis-inscripciones/<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("mis-inscripciones/<int:pk>/comentar/", views.comentar, name="comentar"),
    path("mis-inscripciones/comentarios/<int:pk>/editar/", views.modificar_comentario, name="editar_comentario"),
    path(
        "mis-inscripciones/comentarios/<int:pk>/eliminar/",
        views.modificar_comentario, {"eliminar": True}, name="eliminar_comentario",
    ),
    path("mis-inscripciones/<int:pk>/agenda.ics", views.calendario, name="calendario"),
    path("gestion/tutorias/", views.gestion, name="gestion"),
    path("gestion/tutorias/nueva/", views.editar_tutoria, name="nueva"),
    path("gestion/tutorias/<int:pk>/editar/", views.editar_tutoria, name="editar"),
    path("gestion/tutorias/<int:pk>/eliminar/", views.eliminar_tutoria, name="eliminar"),
    path("gestion/tutorias/<int:pk>/comentarios/", views.comentarios_tutoria, name="comentarios_tutoria"),
    path("gestion/reportes/", views.reportes, name="reportes"),
]
