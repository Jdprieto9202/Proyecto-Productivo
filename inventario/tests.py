from django.test import SimpleTestCase, TestCase
from django.contrib.auth import get_user_model
from .models import DetalleVenta, Producto, Proveedor


class DetalleVentaTests(SimpleTestCase):
    def test_detalle_venta_puede_guardar_producto_nulo(self):
        field = DetalleVenta._meta.get_field('producto')
        self.assertTrue(field.null)


class VistasProtegidasTest(TestCase):
    def test_paginas_protegidas_redirigen_al_login_sin_sesion(self):
        rutas = [
            '/inventario/',
            '/pedidos/',
            '/venta/registrar/',
            '/reporte-diario/',
        ]

        for ruta in rutas:
            response = self.client.get(ruta)
            self.assertEqual(response.status_code, 302)
            self.assertIn('/login/', response.headers['Location'])


class PaginasPublicasTest(TestCase):
    def test_pagina_raiz_muestra_el_inicio(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'inventario/inicio.html')

    def test_login_get_muestra_pagina_login(self):
        response = self.client.get('/login/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'inventario/login.html')


class GestionProductosTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='tester', password='secret123')
        self.proveedor = Proveedor.objects.create(nombre='Proveedor Test')

    def test_puede_crear_un_producto_desde_la_vista_de_inventario(self):
        self.client.login(username='tester', password='secret123')

        response = self.client.post('/inventario/', {
            'action': 'guardar_producto',
            'nombre': 'Arroz Premium',
            'identificador': 'AR-001',
            'codigo_barras': '7501234567890',
            'precio': '35.50',
            'stock': '12',
            'stock_minimo': '4',
            'proveedor': self.proveedor.id,
        })

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Producto.objects.filter(nombre='Arroz Premium').exists())

    def test_puede_editar_un_producto_desde_la_vista_de_inventario(self):
        producto = Producto.objects.create(
            identificador='AR-002',
            nombre='Arroz Basico',
            codigo_barras='7500000000002',
            precio=20.00,
            stock=5,
            proveedor=self.proveedor,
            stock_minimo=3,
        )
        self.client.login(username='tester', password='secret123')

        response = self.client.post('/inventario/', {
            'action': 'guardar_producto',
            'producto_id': producto.id,
            'nombre': 'Arroz Especial',
            'identificador': 'AR-002',
            'codigo_barras': '7500000000002',
            'precio': '25.00',
            'stock': '8',
            'stock_minimo': '4',
            'proveedor': self.proveedor.id,
        })

        self.assertEqual(response.status_code, 302)
        producto.refresh_from_db()
        self.assertEqual(producto.nombre, 'Arroz Especial')
        self.assertEqual(producto.precio, 25.00)
