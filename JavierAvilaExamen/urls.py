from django.contrib import admin
from django.urls import path, include
from JavierAvilaExamen.views import pagina_inicio
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', pagina_inicio, name='inicio'),
    path('catalogo/', include('catalogo.urls')),
    path('usuarios/', include('usuarios.urls')),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
