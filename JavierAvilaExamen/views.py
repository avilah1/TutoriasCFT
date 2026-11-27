from catalogo.views import oferta


def pagina_inicio(request):
    return oferta(request, plantilla='inicio.html')
