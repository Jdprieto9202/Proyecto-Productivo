"""
Script para crear panes de ejemplo en la base de datos.
Ejecutar con: python manage.py shell < scripts/crear_panes.py
O desde manage.py shell:
  exec(open('scripts/crear_panes.py').read())
"""

from inventario.models import Producto, Proveedor

# Crear un proveedor genérico para los panes si no existe
proveedor, created = Proveedor.objects.get_or_create(
    nombre='Panadería Local',
    defaults={
        'direccion': 'Local',
        'telefono': '3000000000'
    }
)

if created:
    print(f"✓ Proveedor creado: {proveedor.nombre}")
else:
    print(f"✓ Proveedor existente: {proveedor.nombre}")

# Lista de panes a crear
panes = [
    {
        'nombre': 'Pan Hojaldrado',
        'precio': 1000,
        'stock': 50,
        'codigo_barras': 'PAN001',
    },
    {
        'nombre': 'Pan Rollo',
        'precio': 800,
        'stock': 40,
        'codigo_barras': 'PAN002',
    },
    {
        'nombre': 'Pan Chino',
        'precio': 800,
        'stock': 35,
        'codigo_barras': 'PAN003',
    },
    {
        'nombre': 'Pan de Queso',
        'precio': 1200,
        'stock': 30,
        'codigo_barras': 'PAN004',
    },
    {
        'nombre': 'Pan Calentano',
        'precio': 1000,
        'stock': 45,
        'codigo_barras': 'PAN005',
    },
    {
        'nombre': 'Mogolla Negra',
        'precio': 700,
        'stock': 60,
        'codigo_barras': 'PAN006',
    },
    {
        'nombre': 'Mogolla Integral',
        'precio': 800,
        'stock': 50,
        'codigo_barras': 'PAN007',
    },
    {
        'nombre': 'Pan Coco',
        'precio': 1000,
        'stock': 25,
        'codigo_barras': 'PAN008',
    },
    {
        'nombre': 'Pan Blandito',
        'precio': 600,
        'stock': 70,
        'codigo_barras': 'PAN009',
    },
    {
        'nombre': 'Pan Francés',
        'precio': 500,
        'stock': 80,
        'codigo_barras': 'PAN010',
    },
    {
        'nombre': 'Pan de Queso Grande',
        'precio': 3000,
        'stock': 15,
        'codigo_barras': 'PAN011',
    },
    {
        'nombre': 'Pan Dulce',
        'precio': 900,
        'stock': 40,
        'codigo_barras': 'PAN012',
    },
]

# Crear panes
creados = 0
actualizados = 0

for pan_data in panes:
    producto, created = Producto.objects.update_or_create(
        codigo_barras=pan_data['codigo_barras'],
        defaults={
            'nombre': pan_data['nombre'],
            'precio': pan_data['precio'],
            'stock': pan_data['stock'],
            'proveedor': proveedor,
            'categoria': 'PAN',
            'stock_minimo': 10,
        }
    )
    
    if created:
        creados += 1
        print(f"✓ Creado: {pan_data['nombre']} - ${pan_data['precio']} - Stock: {pan_data['stock']}")
    else:
        actualizados += 1
        print(f"↻ Actualizado: {pan_data['nombre']} - ${pan_data['precio']} - Stock: {pan_data['stock']}")

print(f"\n✅ Resumen:")
print(f"   Panes creados: {creados}")
print(f"   Panes actualizados: {actualizados}")
print(f"   Total de panes en BD: {Producto.objects.filter(categoria='PAN').count()}")
