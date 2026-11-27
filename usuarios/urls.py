from django.contrib.auth import views as auth
from django.urls import path

from . import views

app_name = "usuarios"
urlpatterns = [
    path("login/", auth.LoginView.as_view(template_name="usuarios/login.html", redirect_authenticated_user=True), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("registro/", views.registro, name="registro"),
    path("perfil/", views.perfil, name="perfil"),
    path("gestion/usuarios/", views.usuarios, name="lista"),
    path("gestion/usuarios/nuevo/", views.editar_usuario, name="nuevo"),
    path("gestion/usuarios/<int:pk>/editar/", views.editar_usuario, name="editar"),
    path("gestion/usuarios/<int:pk>/eliminar/", views.eliminar_usuario, name="eliminar"),
    path("gestion/carreras/", views.carreras, name="carreras"),
    path("gestion/carreras/nueva/", views.editar_carrera, name="carrera_nueva"),
    path("gestion/carreras/<int:pk>/editar/", views.editar_carrera, name="carrera_editar"),
    path("gestion/carreras/<int:pk>/eliminar/", views.eliminar_carrera, name="carrera_eliminar"),
]
