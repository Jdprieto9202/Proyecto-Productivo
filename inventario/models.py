from django.utils import timezone
from django.db import models

class Proveedor(models.Model):
    nombre = models.CharField(max_length=100)
    direccion = models.CharField(max_length=200, blank=True)
    telefono = models.CharField(max_length=20, blank=True)

    class Meta:
        verbose_name = 'proveedor'
        verbose_name_plural = 'proveedores'

    def __str__(self):
        return self.nombre

class Producto(models.Model):
    identificador = models.CharField(max_length=50, unique=True, null=True, blank=True)
    nombre = models.CharField(max_length=100)
    codigo_barras = models.CharField(max_length=100, unique=True, null=True, blank=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.IntegerField(default=0)
    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE)
    fecha_vencimiento = models.DateField(null=True, blank=True)
    stock_minimo = models.IntegerField(default=5) # Para el reporte de stock bajo
    def __str__(self): return self.nombre

class Venta(models.Model):
    fecha = models.DateTimeField(default=timezone.now)
    valor_total = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    producto_nombre = models.CharField(max_length=200, default='')
    cantidad = models.IntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    codigo_barras = models.CharField(max_length=100, default='')
    fecha_vencimiento = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"Venta {self.id} - {self.fecha.strftime('%d/%m/%Y %H:%M')}"

# En lugar de usar la clase directa Producto, usa el nombre como string
class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, related_name='detalles', on_delete=models.CASCADE)
    producto = models.ForeignKey('Producto', on_delete=models.CASCADE)
    cantidad = models.PositiveIntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)

class PedidoProveedor(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = 'P', 'Pendiente'
        EN_PROCESO = 'E', 'En Proceso'
        RECIBIDO = 'R', 'Recibido'
        CANCELADO = 'C', 'Cancelado'

    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE)
    cantidad = models.PositiveIntegerField(default=1)
    fecha_pedido = models.DateTimeField(default=timezone.now)
    estado = models.CharField(max_length=1, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_recepcion = models.DateField(null=True, blank=True)
    notas = models.TextField(blank=True)

    def __str__(self):
        return f"Pedido {self.id} - {self.producto.nombre} ({self.get_estado_display()})"
