import os
import sys
import django
from datetime import datetime, timedelta
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'sgiv.settings')
django.setup()

from django.utils import timezone
from inventario.models import Producto, Venta, DetalleVenta

def crear_ventas_test():
    panes = list(Producto.objects.filter(categoria=Producto.Categoria.PAN)[:5])
    
    if not panes:
        print("ERROR: No hay panes en la base de datos.")
        return
    
    ventas_creadas = 0
    ahora = timezone.now()
    
    for i in range(10):
        horas_atras = (i % 24)
        minutos = (i * 15) % 60
        fecha_venta = ahora - timedelta(hours=horas_atras, minutes=minutos)
        
        try:
            venta = Venta.objects.create(fecha=fecha_venta, producto_nombre=None)
            
            for j in range(1, (i % 3) + 2):
                pan = panes[j % len(panes)]
                cantidad = (j % 3) + 1
                precio = pan.precio
                subtotal = precio * cantidad
                
                DetalleVenta.objects.create(
                    venta=venta,
                    producto=pan,
                    cantidad=cantidad,
                    precio_unitario=precio,
                    subtotal=subtotal
                )
                
                pan.stock = max(0, pan.stock - cantidad)
                pan.save()
            
            ventas_creadas += 1
            print("Venta creada: " + str(venta.id))
            
        except Exception as e:
            print("Error: " + str(e))
    
    print("Total ventas creadas: " + str(ventas_creadas))

crear_ventas_test()
