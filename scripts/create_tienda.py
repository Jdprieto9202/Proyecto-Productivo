import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'sgiv.settings')
django.setup()

from inventario.models import Tienda

# Cambia los valores aquí si quieres
nombre = 'Panadería La Esperanza'
es_tipo = 'Panadería'
direccion = 'Calle Falsa 123'
telefono = '000 000 000'
mensaje = 'Panadería La Esperanza - Pan fresco cada día'

# Crear o actualizar la tienda activa
try:
    tienda, created = Tienda.objects.get_or_create(nombre=nombre, defaults={
        'es_tipo': es_tipo,
        'direccion': direccion,
        'telefono': telefono,
        'mensaje_cabecera': mensaje,
        'activo': True
    })
    if not created:
        tienda.es_tipo = es_tipo
        tienda.direccion = direccion
        tienda.telefono = telefono
        tienda.mensaje_cabecera = mensaje
        tienda.activo = True
        tienda.save()
    print('Tienda creada/actualizada:', tienda.id, tienda.nombre)
except Exception as e:
    print('Error creando tienda:', e)
