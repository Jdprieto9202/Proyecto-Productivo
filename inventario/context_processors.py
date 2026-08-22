from .models import Tienda


from .models import Tienda


def tienda_actual(request):
    """Context processor que añade la tienda activa al contexto de las plantillas

    únicamente cuando el usuario ya ha iniciado sesión.
    """
    # Si el usuario NO está autenticado o está en la pantalla de Login, no enviar datos de tienda
    if not request.user.is_authenticated or request.path == "/login/":
        return {"tienda": None}

    tienda = None
    try:
        tienda = (
            Tienda.objects.filter(activo=True).first() or Tienda.objects.first()
        )
    except Exception:
        tienda = None

    return {"tienda": tienda}