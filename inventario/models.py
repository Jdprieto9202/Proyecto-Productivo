from django.utils import timezone
from django.db import models
from django.contrib.auth.models import User, Group, Permission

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
    class Categoria(models.TextChoices):
        PAN = 'PAN', 'Pan'
        BEBIDA = 'BEB', 'Bebida'
        OTRO = 'OTR', 'Otro'

    identificador = models.CharField(max_length=50, unique=True, null=True, blank=True)
    nombre = models.CharField(max_length=100)
    codigo_barras = models.CharField(max_length=100, unique=True, null=True, blank=True)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.IntegerField(default=0)
    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE)
    fecha_vencimiento = models.DateField(null=True, blank=True)
    stock_minimo = models.IntegerField(default=5) # Para el reporte de stock bajo
    categoria = models.CharField(max_length=3, choices=Categoria.choices, default=Categoria.OTRO, help_text='Categoría del producto')
    def __str__(self): return self.nombre

    def actualizar_fecha_vencimiento_desde_lotes(self):
        """Deja en fecha_vencimiento la del lote con vencimiento más próximo (para las alertas)."""
        proximo_lote = self.lotes.filter(cantidad__gt=0, fecha_vencimiento__isnull=False).order_by('fecha_vencimiento').first()
        self.fecha_vencimiento = proximo_lote.fecha_vencimiento if proximo_lote else None
        self.save(update_fields=['fecha_vencimiento'])


class LoteProducto(models.Model):
    """Cantidad de un producto agrupada por su fecha de vencimiento (lote recibido)."""
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name='lotes')
    pedido = models.ForeignKey(
        'PedidoProveedor', on_delete=models.SET_NULL, null=True, blank=True, related_name='lotes_generados'
    )
    cantidad = models.PositiveIntegerField(default=0)
    fecha_vencimiento = models.DateField(null=True, blank=True)
    fecha_ingreso = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['fecha_vencimiento']

    def __str__(self):
        return f"{self.producto.nombre} - {self.cantidad} (vence {self.fecha_vencimiento or 'sin fecha'})"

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
    producto = models.ForeignKey('Producto', on_delete=models.CASCADE, null=True, blank=True)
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
    fecha_vencimiento = models.DateField(
        null=True, blank=True, help_text='Fecha de vencimiento del lote pedido'
    )
    notas = models.TextField(blank=True)
    codigo_factura = models.CharField(
        max_length=30,
        unique=True,
        blank=True,
        null=True,
        help_text='Código de factura para facturación electrónica',
    )

    def __str__(self):
        return f"Pedido {self.id} - {self.producto.nombre} ({self.get_estado_display()})"

    class Meta:
        verbose_name = 'Proveedor'
        verbose_name_plural = 'Proveedores'

    def save(self, *args, **kwargs):
        es_nuevo = self._state.adding
        super().save(*args, **kwargs)
        if es_nuevo and not self.codigo_factura:
            self.codigo_factura = f"FE-{self.fecha_pedido:%Y%m%d}-{self.id:06d}"
            super().save(update_fields=['codigo_factura'])


class Tienda(models.Model):
    nombre = models.CharField(max_length=150, help_text='Nombre de la tienda (ej. Panadería La Esperanza)')
    es_tipo = models.CharField(max_length=50, blank=True, help_text='Tipo de establecimiento (ej. Panadería)')
    direccion = models.CharField(max_length=250, blank=True)
    telefono = models.CharField(max_length=50, blank=True)
    correo = models.EmailField(blank=True)
    mensaje_cabecera = models.CharField(max_length=200, blank=True, help_text='Texto breve que se muestra en la página de inicio o tickets')
    logo = models.ImageField(upload_to='tienda_logos/', blank=True, null=True)
    activo = models.BooleanField(default=True, help_text='Marcar como la tienda activa por defecto')

    class Meta:
        verbose_name = 'tienda'
        verbose_name_plural = 'tiendas'

    def __str__(self):
        return self.nombre


class PerfilUsuario(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='perfil')
    creado_por = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='usuarios_creados'
    )
    # True si es un administrador intermedio del negocio
    es_admin_negocio = models.BooleanField(default=False)

    def __str__(self):
        return f"Perfil de {self.user.username}"