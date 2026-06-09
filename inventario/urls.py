from django.urls import path
from . import views

urlpatterns = [
    path('inventario/', views.lista_productos, name='lista_productos'),
    path('pedidos/', views.pedidos_proveedores, name='pedidos_proveedores'),
    path('venta/registrar/', views.registrar_venta, name='registrar_venta'),
    path('reporte-diario/', views.reporte_ventas_diario, name='reporte_diario'),
    path('venta/buscar-producto/<str:codigo>/', views.buscar_producto, name='buscar_producto'),
    path('venta/agregar-manual/', views.agregar_producto_manual, name='agregar_producto_manual'),
]