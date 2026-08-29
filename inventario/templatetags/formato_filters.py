from django import template

register = template.Library()


@register.filter
def precio_cop(valor):
    """Formatea un número como precio colombiano: punto de miles, sin decimales."""
    try:
        numero = int(round(float(valor)))
    except (TypeError, ValueError):
        return valor
    return f"{numero:,}".replace(",", ".")
