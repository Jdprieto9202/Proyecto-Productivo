from django import forms
from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from django.db import models
from .models import Producto, Proveedor, Venta, PedidoProveedor, PerfilUsuario, LoteProducto
from .models import Tienda


date_widget = forms.DateInput(attrs={'type': 'date'})
datetime_widget = forms.DateTimeInput(attrs={'type': 'datetime-local'})


class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = '__all__'
        widgets = {
            'fecha_vencimiento': date_widget,
        }
        labels = {
            'identificador': 'Identificador',
            'nombre': 'Nombre',
            'codigo_barras': 'Código barras',
            'precio': 'Precio',
            'stock': 'Stock',
            'proveedor': 'Proveedor',
            'fecha_vencimiento': 'Fecha vencimiento',
            'stock_minimo': 'Stock mínimo',
            'categoria': 'Categoría',
        }
        help_texts = {
            'identificador': '',
        }


class VentaForm(forms.ModelForm):
    class Meta:
        model = Venta
        fields = '__all__'
        widgets = {
            'fecha': datetime_widget,
        }
        labels = {
            'fecha': 'Fecha',
            'valor_total': 'Valor total',
            'producto_nombre': 'Nombre producto',
            'cantidad': 'Cantidad',
            'precio_unitario': 'Precio unitario',
            'codigo_barras': 'Código barras',
            'fecha_vencimiento': 'Fecha vencimiento',
        }


class ProductoAdmin(admin.ModelAdmin):
    form = ProductoForm
    formfield_overrides = {
        models.DateField: {'widget': date_widget},
        models.DateTimeField: {'widget': datetime_widget},
    }
    list_display = ('identificador', 'nombre', 'categoria', 'proveedor', 'precio', 'stock', 'stock_minimo', 'fecha_vencimiento')
    list_filter = ('categoria', 'proveedor', 'fecha_vencimiento')
    search_fields = ('identificador', 'nombre', 'proveedor__nombre', 'codigo_barras')
    ordering = ('nombre',)
    actions = ['crear_pedido_a_proveedor']

    class Media:
        css = {
            'all': ('admin/css/custom_admin.css',)
        }

    def crear_pedido_a_proveedor(self, request, queryset):
        pedidos_creados = 0
        for producto in queryset:
            if producto.stock <= producto.stock_minimo:
                cantidad = max(producto.stock_minimo * 2 - producto.stock, producto.stock_minimo)
                PedidoProveedor.objects.create(
                    proveedor=producto.proveedor,
                    producto=producto,
                    cantidad=cantidad,
                    estado=PedidoProveedor.Estado.PENDIENTE
                )
                pedidos_creados += 1
        self.message_user(request, f"Pedidos creados para {pedidos_creados} producto(s) con stock bajo.")
    crear_pedido_a_proveedor.short_description = 'Crear pedido a proveedor para productos con stock bajo'


class ProveedorForm(forms.ModelForm):
    class Meta:
        model = Proveedor
        fields = '__all__'
        labels = {
            'nombre': 'Nombre',
            'direccion': 'Dirección',
            'telefono': 'Teléfono',
        }
        help_texts = {
            'nombre': '',
            'direccion': '',
            'telefono': '',
        }


class ProveedorAdmin(admin.ModelAdmin):
    form = ProveedorForm
    list_display = ('nombre', 'telefono', 'direccion')
    search_fields = ('nombre', 'telefono', 'direccion')
    
    class Media:
        css = {
            'all': ('admin/css/custom_admin.css',)
        }


class VentaAdmin(admin.ModelAdmin):
    form = VentaForm
    formfield_overrides = {
        models.DateField: {'widget': date_widget},
        models.DateTimeField: {'widget': datetime_widget},
    }
    list_display = ('id', 'fecha', 'valor_total', 'producto_nombre', 'cantidad')
    readonly_fields = ('fecha',)
    
    class Media:
        css = {
            'all': ('admin/css/custom_admin.css',)
        }


class PedidoProveedorForm(forms.ModelForm):
    class Meta:
        model = PedidoProveedor
        fields = '__all__'
        widgets = {
            'fecha_pedido': datetime_widget,
            'fecha_recepcion': date_widget,
            'fecha_vencimiento': date_widget,
        }
        labels = {
            'proveedor': 'Proveedor',
            'producto': 'Producto',
            'cantidad': 'Cantidad',
            'fecha_pedido': 'Fecha pedido',
            'estado': 'Estado',
            'fecha_recepcion': 'Fecha recepción',
            'fecha_vencimiento': 'Fecha vencimiento',
            'notas': 'Notas',
        }


class PedidoProveedorAdmin(admin.ModelAdmin):
    form = PedidoProveedorForm
    formfield_overrides = {
        models.DateField: {'widget': date_widget},
        models.DateTimeField: {'widget': datetime_widget},
    }
    list_display = ('producto', 'proveedor', 'cantidad', 'estado', 'fecha_pedido', 'fecha_recepcion', 'fecha_vencimiento', 'codigo_factura')
    list_filter = ('estado', 'proveedor')
    search_fields = ('producto__nombre', 'proveedor__nombre', 'notas', 'codigo_factura')
    readonly_fields = ('codigo_factura',)
    
    class Media:
        css = {
            'all': ('admin/css/custom_admin.css',)
        }


class LogEntryAdmin(admin.ModelAdmin):
    list_display = ('action_time', 'user', 'content_type', 'object_repr', 'action_flag')
    list_filter = ('action_flag', 'content_type', 'user')
    search_fields = ('object_repr', 'change_message', 'user__username')
    actions = ['delete_selected']


class PerfilUsuarioInline(admin.StackedInline):
    model = PerfilUsuario
    can_delete = False
    fk_name = 'user'
    extra = 0
    fields = ('es_admin_negocio', 'creado_por')
    verbose_name_plural = 'Perfil de usuario (negocio)'


class UserAdmin(BaseUserAdmin):
    inlines = (PerfilUsuarioInline,)
    list_display = (
        'username', 'first_name', 'last_name', 'email',
        'is_active', 'is_staff', 'is_superuser', 'creado_por_display', 'last_login',
    )
    list_filter = ('is_active', 'is_staff', 'is_superuser', 'groups')
    search_fields = ('username', 'first_name', 'last_name', 'email')
    ordering = ('username',)

    def get_inline_instances(self, request, obj=None):
        # El perfil solo aplica a usuarios ya existentes
        return super().get_inline_instances(request, obj) if obj else []

    def creado_por_display(self, obj):
        perfil = getattr(obj, 'perfil', None)
        return perfil.creado_por if perfil and perfil.creado_por else '-'
    creado_por_display.short_description = 'Creado por'


class LoteProductoAdmin(admin.ModelAdmin):
    formfield_overrides = {
        models.DateField: {'widget': date_widget},
        models.DateTimeField: {'widget': datetime_widget},
    }
    list_display = ('producto', 'cantidad', 'fecha_vencimiento', 'fecha_ingreso', 'pedido')
    list_filter = ('fecha_vencimiento',)
    search_fields = ('producto__nombre',)


admin.site.unregister(User)
admin.site.register(User, UserAdmin)
admin.site.register(Producto, ProductoAdmin)
admin.site.register(Proveedor, ProveedorAdmin)
admin.site.register(Venta, VentaAdmin)
admin.site.register(PedidoProveedor, PedidoProveedorAdmin)
admin.site.register(LoteProducto, LoteProductoAdmin)
admin.site.register(LogEntry, LogEntryAdmin)



