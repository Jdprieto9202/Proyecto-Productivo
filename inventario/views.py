from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db.models import Sum
from datetime import timedelta, datetime
from .models import Producto, Venta, DetalleVenta, PedidoProveedor
from django.utils import timezone
import json

def lista_productos(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'crear_pedido':
            producto_id = request.POST.get('product_id')
            producto = get_object_or_404(Producto, id=producto_id)
            cantidad = int(request.POST.get('cantidad', producto.stock_minimo))
            if cantidad <= 0:
                cantidad = producto.stock_minimo
            PedidoProveedor.objects.create(
                proveedor=producto.proveedor,
                producto=producto,
                cantidad=cantidad,
                estado=PedidoProveedor.Estado.PENDIENTE
            )
        elif action == 'marcar_recibido':
            pedido_id = request.POST.get('pedido_id')
            pedido = get_object_or_404(PedidoProveedor, id=pedido_id)
            if pedido.estado != PedidoProveedor.Estado.RECIBIDO:
                pedido.estado = PedidoProveedor.Estado.RECIBIDO
                pedido.fecha_recepcion = timezone.now().date()
                pedido.producto.stock += pedido.cantidad
                pedido.producto.save()
                pedido.save()
        elif action == 'cancelar_pedido':
            pedido_id = request.POST.get('pedido_id')
            pedido = get_object_or_404(PedidoProveedor, id=pedido_id)
            pedido.estado = PedidoProveedor.Estado.CANCELADO
            pedido.save()
        return redirect('lista_productos')

    # 1. Eliminación automática: Borra de la base de datos los productos con stock 0 o menos
    # Nota: Esto se ejecutará cada vez que alguien cargue la página de inventario.
    Producto.objects.filter(stock__lte=0).delete()

    # 2. Consultar los productos que quedaron en la base de datos
    productos = Producto.objects.all()
    pedidos = PedidoProveedor.objects.select_related('producto', 'proveedor').order_by('-fecha_pedido')

    # 3. Obtener la fecha actual para comparar los vencimientos en el template
    hoy = timezone.now().date()

    for p in productos:
        if p.fecha_vencimiento:
            p.dias_restantes = (p.fecha_vencimiento - hoy).days
            p.dias_restantes_abs = abs(p.dias_restantes)
        else:
            p.dias_restantes = None
            p.dias_restantes_abs = None
        # Calcular cantidad sugerida para pedidos
        if p.stock <= p.stock_minimo:
            p.cantidad_sugerida = max(p.stock_minimo * 2 - p.stock, p.stock_minimo)
        else:
            p.cantidad_sugerida = 0

    # 4. Renderizar la vista (asegúrate de que el nombre del archivo .html sea el correcto)
    return render(request, 'inventario/lista_productos.html', {
        'productos': productos,
        'hoy': hoy,
        'pedidos': pedidos,
    })

# --- VISTAS DE TRANSACCIÓN (REGISTRO DE VENTAS) ---

def registrar_venta(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            productos = data.get('productos', [])
            total_general = data.get('total_general')

            if not productos:
                return JsonResponse({'success': False, 'message': 'No hay productos en la venta.'}, status=400)
            if total_general is None:
                return JsonResponse({'success': False, 'message': 'Falta el total de la venta.'}, status=400)

            nueva_venta = Venta.objects.create(valor_total=total_general)

            for item in productos:
                cantidad = int(item.get('cantidad', 1))
                if cantidad <= 0:
                    return JsonResponse({'success': False, 'message': f'Cantidad inválida.'}, status=400)
                
                # Si el id es 0, es un producto manual
                if item['id'] == 0 or item['id'] == '0':
                    # Producto manual - no se vincula a BD
                    DetalleVenta.objects.create(
                        venta=nueva_venta,
                        producto_id=None,
                        cantidad=cantidad,
                        precio_unitario=item['precio'],
                        subtotal=cantidad * item['precio']
                    )
                else:
                    # Producto de BD
                    producto = get_object_or_404(Producto, id=item['id'])
                    if producto.stock < cantidad:
                        return JsonResponse({'success': False, 'message': f'Stock insuficiente para {producto.nombre}.'}, status=400)

                    DetalleVenta.objects.create(
                        venta=nueva_venta,
                        producto=producto,
                        cantidad=cantidad,
                        precio_unitario=item['precio'],
                        subtotal=cantidad * item['precio']
                    )

                    producto.stock -= cantidad
                    producto.save()

            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)

    hora_servidor = timezone.now().strftime('%Y-%m-%dT%H:%M:%S')
    return render(request, 'inventario/registrar_venta.html', {
        'hora_servidor': hora_servidor,
    })

def buscar_producto(request, codigo):
    try:
        # Intenta buscar por identificador del producto
        producto = Producto.objects.get(identificador=codigo)
        return JsonResponse({
            'id': producto.id,
            'nombre': producto.nombre,
            'precio': float(producto.precio)
        })
    except Producto.DoesNotExist:
        # Si no encuentra, intenta por código de barras
        try:
            producto = Producto.objects.get(codigo_barras=codigo)
            return JsonResponse({
                'id': producto.id,
                'nombre': producto.nombre,
                'precio': float(producto.precio)
            })
        except Producto.DoesNotExist:
            # Si no existe, intenta buscar por ID
            try:
                producto = Producto.objects.get(id=int(codigo))
                return JsonResponse({
                    'id': producto.id,
                    'nombre': producto.nombre,
                    'precio': float(producto.precio)
                })
            except (Producto.DoesNotExist, ValueError):
                return JsonResponse({'error': 'Producto no encontrado'}, status=404)

def agregar_producto_manual(request):
    """Permite agregar un producto manualmente con nombre y precio personalizados"""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            nombre = data.get('nombre', '').strip()
            precio = data.get('precio', 0)
            
            if not nombre:
                return JsonResponse({'success': False, 'message': 'El nombre del producto es requerido.'}, status=400)
            
            precio = float(precio)
            if precio <= 0:
                return JsonResponse({'success': False, 'message': 'El precio debe ser mayor a 0.'}, status=400)
            
            return JsonResponse({
                'success': True,
                'producto': {
                    'id': 0,  # ID 0 indica producto manual
                    'nombre': nombre,
                    'precio': precio,
                    'manual': True
                }
            })
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)
    
    return JsonResponse({'success': False, 'message': 'Método no permitido'}, status=405)

def reporte_ventas_diario(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'eliminar_venta':
            venta_id = request.POST.get('venta_id')
            try:
                venta = Venta.objects.get(id=venta_id)
                for detalle in venta.detalles.all():
                    producto = detalle.producto
                    producto.stock += detalle.cantidad
                    producto.save()
                venta.delete()
            except Venta.DoesNotExist:
                pass
        return redirect('reporte_diario')

    hoy = timezone.now().date()
    fecha_str = request.GET.get('fecha', '')
    mes_str = request.GET.get('mes', '')
    ancho_impresion = request.GET.get('width', '80')

    if fecha_str:
        try:
            filtro_fecha = datetime.strptime(fecha_str, '%Y-%m-%d').date()
        except ValueError:
            filtro_fecha = hoy
        ventas = Venta.objects.filter(
            fecha__date=filtro_fecha
        ).order_by('-fecha')
        detalles = DetalleVenta.objects.filter(
            venta__fecha__date=filtro_fecha
        ).select_related('venta', 'producto').order_by('venta__fecha')
        periodo = filtro_fecha.strftime('%d/%m/%Y')
    elif mes_str:
        try:
            filtro_mes = datetime.strptime(mes_str, '%Y-%m').date()
        except ValueError:
            filtro_mes = hoy.replace(day=1)
        ventas = Venta.objects.filter(
            fecha__year=filtro_mes.year,
            fecha__month=filtro_mes.month
        ).order_by('-fecha')
        detalles = DetalleVenta.objects.filter(
            venta__fecha__year=filtro_mes.year,
            venta__fecha__month=filtro_mes.month
        ).select_related('venta', 'producto').order_by('venta__fecha')
        periodo = filtro_mes.strftime('%m/%Y')
    else:
        ventas = Venta.objects.filter(
            fecha__date=hoy
        ).order_by('-fecha')
        detalles = DetalleVenta.objects.filter(
            venta__fecha__date=hoy
        ).select_related('venta', 'producto').order_by('venta__fecha')
        periodo = hoy.strftime('%d/%m/%Y')

    total_dia = detalles.aggregate(Sum('subtotal'))['subtotal__sum'] or 0

    return render(request, 'inventario/reporte_diario.html', {
        'ventas': ventas,
        'detalles': detalles,
        'total_dia': total_dia,
        'hoy': hoy,
        'periodo': periodo,
        'selected_fecha': fecha_str,
        'selected_mes': mes_str,
        'selected_width': ancho_impresion,
    })

def pedidos_proveedores(request):
    producto_id = request.GET.get('producto_id')
    if producto_id:
        try:
            producto_filtro = Producto.objects.get(id=producto_id)
        except Producto.DoesNotExist:
            producto_filtro = None
    else:
        producto_filtro = None

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'crear':
            producto_id_post = request.POST.get('producto')
            cantidad = int(request.POST.get('cantidad', 1))
            if cantidad <= 0:
                cantidad = 1
            try:
                producto = Producto.objects.get(id=producto_id_post)
                PedidoProveedor.objects.create(
                    proveedor=producto.proveedor,
                    producto=producto,
                    cantidad=cantidad,
                    estado=PedidoProveedor.Estado.PENDIENTE
                )
            except Producto.DoesNotExist:
                pass
        elif action == 'editar':
            pedido_id = request.POST.get('pedido_id')
            nueva_cantidad = int(request.POST.get('cantidad', 1))
            if nueva_cantidad <= 0:
                nueva_cantidad = 1
            try:
                pedido = PedidoProveedor.objects.get(id=pedido_id)
                if pedido.estado in [PedidoProveedor.Estado.PENDIENTE, PedidoProveedor.Estado.EN_PROCESO]:
                    pedido.cantidad = nueva_cantidad
                    pedido.save()
            except PedidoProveedor.DoesNotExist:
                pass
        elif action == 'eliminar':
            pedido_id = request.POST.get('pedido_id')
            try:
                pedido = PedidoProveedor.objects.get(id=pedido_id)
                pedido.delete()
            except PedidoProveedor.DoesNotExist:
                pass
        elif action == 'marcar_recibido':
            pedido_id = request.POST.get('pedido_id')
            try:
                pedido = PedidoProveedor.objects.get(id=pedido_id)
                if pedido.estado != PedidoProveedor.Estado.RECIBIDO:
                    pedido.estado = PedidoProveedor.Estado.RECIBIDO
                    pedido.fecha_recepcion = timezone.now().date()
                    pedido.producto.stock += pedido.cantidad
                    pedido.producto.save()
                    pedido.save()
            except PedidoProveedor.DoesNotExist:
                pass
        elif action == 'cancelar':
            pedido_id = request.POST.get('pedido_id')
            try:
                pedido = PedidoProveedor.objects.get(id=pedido_id)
                pedido.estado = PedidoProveedor.Estado.CANCELADO
                pedido.save()
            except PedidoProveedor.DoesNotExist:
                pass
        return redirect(request.get_full_path())

    productos = Producto.objects.all()
    if producto_filtro:
        pedidos = PedidoProveedor.objects.filter(producto=producto_filtro).select_related('producto', 'proveedor').order_by('-fecha_pedido')
    else:
        pedidos = PedidoProveedor.objects.select_related('producto', 'proveedor').order_by('-fecha_pedido')

    return render(request, 'inventario/pedidos_proveedores.html', {
        'productos': productos,
        'pedidos': pedidos,
        'producto_filtro': producto_filtro,
    })
    
