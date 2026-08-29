from django.urls import include, path
from . import views

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('logout/', views.cerrar_sesion, name='cerrar_sesion'),
    path('inventario/', views.lista_productos, name='lista_productos'),
    path('inventario/exportar/', views.exportar_inventario_excel, name='exportar_inventario_excel'),
    path('inventario/importar/', views.importar_inventario_excel, name='importar_inventario_excel'),
    path('pedidos/', views.pedidos_proveedores, name='pedidos_proveedores'),
    path('pedidos/<int:pedido_id>/factura/', views.imprimir_factura_pedido, name='imprimir_factura_pedido'),
    path('venta/registrar/', views.registrar_venta, name='registrar_venta'),
    path('reporte-ventas/', views.reporte_ventas, name='reporte_ventas'),
    path('reporte-ventas/exportar/', views.exportar_ventas_excel, name='exportar_ventas_excel'),
    path('reporte-diario/', views.reporte_ventas_diario, name='reporte_diario'),
    path('reporte-panes/', views.reporte_panes, name='reporte_panes'),
    path('guia-reportes/', views.guia_reportes, name='guia_reportes'),
    path('guia-inventario/', views.guia_inventario, name='guia_inventario'),
    path('guia-pedidos/', views.guia_pedidos, name='guia_pedidos'),
    path('guia-venta/', views.guia_venta, name='guia_venta'),
    path('venta/buscar-producto/<str:codigo>/', views.buscar_producto, name='buscar_producto'),
    path('venta/agregar-manual/', views.agregar_producto_manual, name='agregar_producto_manual'),
    path('venta/buscar-nombre/', views.buscar_por_nombre_venta, name='buscar_por_nombre_venta'),
    path('venta/crear-rapido/', views.crear_producto_rapido, name='crear_producto_rapido'),
    path('venta/actualizar-precio/', views.actualizar_precio_producto, name='actualizar_precio_producto'),
    path('tienda/editar/', views.editar_tienda, name='editar_tienda'),
    path('usuarios/', views.lista_usuarios_estandar, name='lista_usuarios_estandar'),
    path('usuarios/crear/', views.crear_usuario_estandar, name='crear_usuario_estandar'),
    path('usuarios/<int:usuario_id>/editar/', views.editar_usuario_estandar, name='editar_usuario_estandar'),
    path('usuarios/<int:usuario_id>/eliminar/', views.eliminar_usuario_estandar, name='eliminar_usuario_estandar'),
    
    # ─── SOLUCIÓN: Sobrescribir el login de Django para que use tu vista 'inicio' ───
    path('cuentas/login/', views.inicio, name='login'),
    
    # Mantiene las demás rutas de autenticación (como recuperación de contraseña)
    path('cuentas/', include('django.contrib.auth.urls')),
]