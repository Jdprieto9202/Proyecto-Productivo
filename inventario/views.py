import json
import time
from decimal import Decimal
from types import SimpleNamespace
from datetime import datetime, time as dt_time, timedelta
from urllib.parse import urlencode

from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponse
from django.db import transaction, models
from django.db.models import F, Sum
from django.utils import timezone
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, permission_required, user_passes_test
from django.contrib import messages
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from .models import Producto, Venta, DetalleVenta, PedidoProveedor, Proveedor, LoteProducto

def inicio(request):
    # Si el usuario ya está autenticado, lo enviamos directamente a la app
    if request.user.is_authenticated:
        return redirect('lista_productos')  # O 'registrar_venta'

    context = {
        'next_url': request.POST.get(
            'next', request.GET.get('next', 'lista_productos')
        ),
    }

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        next_url = context['next_url']

        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_active:
            login(request, user)
            return redirect(next_url)

        context['error'] = 'Credenciales inválidas'

    return render(request, 'inventario/inicio.html', context)

@login_required(login_url='inicio')
def cerrar_sesion(request):
    logout(request)
    return redirect('inicio')


@login_required(login_url='inicio')
@permission_required('inventario.view_producto', login_url='inicio', raise_exception=True)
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
            messages.success(request, f'Se creó un pedido para {producto.nombre}.')
        elif action == 'marcar_recibido':
            pedido_id = request.POST.get('pedido_id')
            pedido = get_object_or_404(PedidoProveedor, id=pedido_id)
            if pedido.estado != PedidoProveedor.Estado.RECIBIDO:
                if not pedido.fecha_vencimiento and request.POST.get('fecha_vencimiento'):
                    pedido.fecha_vencimiento = request.POST.get('fecha_vencimiento')
                if not pedido.fecha_vencimiento:
                    messages.error(request, 'Debes indicar la fecha de vencimiento antes de marcar el pedido como recibido.')
                else:
                    pedido.estado = PedidoProveedor.Estado.RECIBIDO
                    pedido.fecha_recepcion = timezone.now().date()
                    pedido.producto.stock += pedido.cantidad
                    pedido.producto.save()
                    LoteProducto.objects.create(
                        producto=pedido.producto,
                        pedido=pedido,
                        cantidad=pedido.cantidad,
                        fecha_vencimiento=pedido.fecha_vencimiento,
                    )
                    pedido.producto.actualizar_fecha_vencimiento_desde_lotes()
                    pedido.save()
                    messages.success(request, 'Pedido marcado como recibido.')
        elif action == 'cancelar_pedido':
            pedido_id = request.POST.get('pedido_id')
            pedido = get_object_or_404(PedidoProveedor, id=pedido_id)
            pedido.estado = PedidoProveedor.Estado.CANCELADO
            pedido.save()
            messages.info(request, 'Pedido cancelado.')
        elif action == 'eliminar_producto':
            producto_id = request.POST.get('producto_id')
            producto = get_object_or_404(Producto, id=producto_id)
            producto.delete()
            messages.success(request, f'Producto eliminado: {producto.nombre}')
        elif action == 'guardar_producto':
            producto_id = request.POST.get('producto_id')
            nombre = request.POST.get('nombre', '').strip()
            identificador = request.POST.get('identificador', '').strip()
            codigo_barras = request.POST.get('codigo_barras', '').strip()
            precio = request.POST.get('precio', '0')
            stock = request.POST.get('stock', '0')
            stock_minimo = request.POST.get('stock_minimo', '0')
            fecha_vencimiento = request.POST.get('fecha_vencimiento', '').strip()
            proveedor_id = request.POST.get('proveedor')

            if not nombre or not proveedor_id:
                messages.error(request, 'El nombre y el proveedor son obligatorios.')
                return redirect('lista_productos')

            try:
                proveedor = Proveedor.objects.get(id=proveedor_id)
                precio_valor = float(precio)
                stock_valor = int(stock)
                stock_minimo_valor = int(stock_minimo)
            except (ValueError, Proveedor.DoesNotExist):
                messages.error(request, 'Datos inválidos para crear o editar el producto.')
                return redirect('lista_productos')

            # Parsear fecha de vencimiento si viene en formato 'YYYY-MM-DD'
            fecha_vencimiento_val = None
            if fecha_vencimiento:
                try:
                    fecha_vencimiento_val = datetime.strptime(fecha_vencimiento, '%Y-%m-%d').date()
                except Exception:
                    fecha_vencimiento_val = None

            if producto_id:
                producto = get_object_or_404(Producto, id=producto_id)
                producto.nombre = nombre
                producto.identificador = identificador or None
                producto.codigo_barras = codigo_barras or None
                producto.precio = precio_valor
                producto.stock = stock_valor
                producto.stock_minimo = stock_minimo_valor
                producto.fecha_vencimiento = fecha_vencimiento_val
                producto.proveedor = proveedor
                producto.save()
                messages.success(request, f'Producto actualizado: {producto.nombre}')
            else:
                # Intentar encontrar un producto existente igual (priorizando codigo_barras)
                # y sólo combinar si la fecha de vencimiento coincide (o ambas nulas).
                producto_existente = None
                if codigo_barras:
                    if fecha_vencimiento_val:
                        producto_existente = Producto.objects.filter(codigo_barras=codigo_barras, fecha_vencimiento=fecha_vencimiento_val).first()
                    else:
                        producto_existente = Producto.objects.filter(codigo_barras=codigo_barras, fecha_vencimiento__isnull=True).first()

                # Si no se encontró por código+fecha, buscar por nombre+proveedor+fecha
                if not producto_existente:
                    if fecha_vencimiento_val:
                        productos_match = Producto.objects.filter(nombre__iexact=nombre, proveedor=proveedor, fecha_vencimiento=fecha_vencimiento_val)
                    else:
                        productos_match = Producto.objects.filter(nombre__iexact=nombre, proveedor=proveedor, fecha_vencimiento__isnull=True)
                    producto_existente = productos_match.first()
                if producto_existente:
                    # Actualizar el producto existente combinando cantidades y campos
                    producto_existente.identificador = identificador or producto_existente.identificador
                    producto_existente.codigo_barras = codigo_barras or producto_existente.codigo_barras
                    producto_existente.precio = precio_valor
                    producto_existente.stock = (producto_existente.stock or 0) + stock_valor
                    # Mantener el menor stock_minimo para seguridad, o usar el nuevo si el anterior es nulo
                    if producto_existente.stock_minimo is None:
                        producto_existente.stock_minimo = stock_minimo_valor
                    else:
                        producto_existente.stock_minimo = min(producto_existente.stock_minimo, stock_minimo_valor)
                    # Si se proporcionó fecha_vencimiento y es más cercana/temprana, actualizarla
                    # Mantener la fecha existente (no sobrescribir) — solo combinamos si coinciden.
                    producto_existente.save()
                    messages.success(request, f'Producto existente actualizado y combinado: {producto_existente.nombre}')
                else:
                    producto = Producto.objects.create(
                        nombre=nombre,
                        identificador=identificador or None,
                        codigo_barras=codigo_barras or None,
                        precio=precio_valor,
                        stock=stock_valor,
                        stock_minimo=stock_minimo_valor,
                        fecha_vencimiento=fecha_vencimiento_val,
                        proveedor=proveedor,
                    )
                    messages.success(request, f'Producto creado: {producto.nombre}')
        return redirect('lista_productos')

    # Consultar los productos que existen en la base de datos.
    # Agrupar productos repetidos por (nombre, proveedor, codigo_barras) y sumar su stock
    # para evitar filas duplicadas en la UI. Se elige un registro representativo
    # (el primero) para campos editables como id, precio y fecha_vencimiento.
    productos_qs = Producto.objects.select_related('proveedor').all()
    grouped = {}
    for p in productos_qs:
        fecha_key = p.fecha_vencimiento.isoformat() if p.fecha_vencimiento else ''
        key = (p.nombre.strip().lower() if p.nombre else '', p.proveedor.id if p.proveedor else None, p.codigo_barras or '', fecha_key)
        if key not in grouped:
            # Representante inicial
            grouped[key] = {
                'id': p.id,
                'ids': [p.id],
                'nombre': p.nombre,
                'proveedor': p.proveedor,
                'precio': p.precio,
                'codigo_barras': p.codigo_barras or '',
                'stock': p.stock or 0,
                'stock_minimo': p.stock_minimo or 0,
                'fecha_vencimiento': p.fecha_vencimiento,
                'dias_restantes': None,
                'dias_restantes_abs': None,
                'cantidad_sugerida': 0,
            }
        else:
            # Sumar stock y ajustar algunos campos si es necesario
            grouped[key]['ids'].append(p.id)
            grouped[key]['stock'] += (p.stock or 0)
            # Mantener el menor stock_minimo para seguridad
            grouped[key]['stock_minimo'] = min(grouped[key]['stock_minimo'], p.stock_minimo or 0)
            # Si alguna fecha_vencimiento es anterior, usarla como la representativa
            if p.fecha_vencimiento:
                if not grouped[key]['fecha_vencimiento'] or p.fecha_vencimiento < grouped[key]['fecha_vencimiento']:
                    grouped[key]['fecha_vencimiento'] = p.fecha_vencimiento

    # Convertir agrupados a objetos similares a instancias de Producto para la plantilla
    productos = []
    for val in grouped.values():
        obj = SimpleNamespace()
        obj.id = val['id']
        obj.ids = val['ids']
        obj.nombre = val['nombre']
        obj.proveedor = val['proveedor']
        obj.precio = val['precio']
        obj.codigo_barras = val.get('codigo_barras', '')
        obj.stock = val['stock']
        obj.stock_minimo = val['stock_minimo']
        obj.fecha_vencimiento = val['fecha_vencimiento']
        obj.dias_restantes = None
        obj.dias_restantes_abs = None
        obj.cantidad_sugerida = 0
        productos.append(obj)
    pedidos = PedidoProveedor.objects.select_related('producto', 'proveedor').order_by('-fecha_pedido')

    # Obtener la fecha actual para comparar los vencimientos en el template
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

        # Desglose de cantidades por fecha de vencimiento (lotes recibidos)
        p.lotes = list(
            LoteProducto.objects.filter(producto_id__in=p.ids, cantidad__gt=0)
            .order_by('fecha_vencimiento')
        )
        for lote in p.lotes:
            lote.dias_restantes = (lote.fecha_vencimiento - hoy).days if lote.fecha_vencimiento else None

    producto_editar_id = request.GET.get('editar_producto')
    producto_editar = None
    if producto_editar_id:
        producto_editar = get_object_or_404(Producto, id=producto_editar_id)

    proveedores = Proveedor.objects.all().order_by('nombre')

    # Estadísticas generales de inventario (todos los productos, no solo panes)
    todos_productos = list(Producto.objects.all())
    total_stock_general = sum(p.stock for p in todos_productos)
    productos_bajo_stock = [p for p in todos_productos if p.stock <= p.stock_minimo]

    hace_24h = timezone.now() - timedelta(hours=24)
    detalles_hoy = list(DetalleVenta.objects.filter(
        venta__fecha__gte=hace_24h
    ).select_related('producto', 'venta'))

    total_vendidos_hoy = sum(d.cantidad for d in detalles_hoy)
    ingresos_hoy = sum((d.subtotal for d in detalles_hoy), Decimal('0.00'))

    # Renderizar la vista con los productos persistidos en la base de datos
    return render(request, 'inventario/lista_productos.html', {
        'productos': productos,
        'hoy': hoy,
        'pedidos': pedidos,
        'proveedores': proveedores,
        'producto_editar': producto_editar,
        'total_stock_general': total_stock_general,
        'productos_bajo_stock': productos_bajo_stock,
        'total_vendidos_hoy': total_vendidos_hoy,
        'ingresos_hoy': ingresos_hoy,
    })


@login_required(login_url='inicio')
def exportar_inventario_excel(request):
    """Genera un archivo Excel con todos los productos del inventario."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Inventario'

    encabezados = [
        'Identificador', 'Nombre', 'Código de Barras', 'Precio', 'Cantidades',
        'Cantidades Mínimas', 'Proveedor', 'Fecha Vencimiento',
    ]
    ws.append(encabezados)

    productos_qs = Producto.objects.select_related('proveedor').all().order_by('nombre')
    for p in productos_qs:
        ws.append([
            p.identificador or '',
            p.nombre,
            p.codigo_barras or '',
            float(p.precio),
            p.stock,
            p.stock_minimo,
            p.proveedor.nombre if p.proveedor else '',
            p.fecha_vencimiento.strftime('%Y-%m-%d') if p.fecha_vencimiento else '',
        ])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="inventario.xlsx"'
    wb.save(response)
    return response


@login_required(login_url='inicio')
@login_required(login_url='inicio')
def importar_inventario_excel(request):
    """Crea o actualiza productos a partir de un archivo Excel."""
    if request.method != 'POST' or not request.FILES.get('archivo_excel'):
        messages.error(request, 'Debes seleccionar un archivo Excel para importar.')
        return redirect('lista_productos')

    archivo = request.FILES['archivo_excel']
    try:
        wb = load_workbook(archivo, data_only=True)
        ws = wb.active
    except Exception:
        messages.error(request, 'El archivo no es un Excel válido.')
        return redirect('lista_productos')

    creados = 0
    actualizados = 0
    errores = 0
    
    from django.db import transaction

    try:
        with transaction.atomic():
            filas = list(ws.iter_rows(min_row=2, values_only=True))
            for fila in filas:
                if not fila or not any(fila):
                    continue
                try:
                    identificador, nombre, codigo_barras, precio, stock, stock_minimo, proveedor_nombre, fecha_vencimiento = (
                        list(fila) + [None] * (8 - len(fila))
                    )[:8]
        
                    if not nombre or not proveedor_nombre:
                        errores += 1
                        continue
        
                    proveedor, _ = Proveedor.objects.get_or_create(nombre=str(proveedor_nombre).strip())
        
                    fecha_vencimiento_val = None
                    if fecha_vencimiento:
                        if isinstance(fecha_vencimiento, datetime):
                            fecha_vencimiento_val = fecha_vencimiento.date()
                        else:
                            try:
                                fecha_vencimiento_val = datetime.strptime(str(fecha_vencimiento)[:10], '%Y-%m-%d').date()
                            except ValueError:
                                fecha_vencimiento_val = None
        
                    codigo_barras_val = str(codigo_barras).strip() if codigo_barras else None
                    producto_existente = None
                    if codigo_barras_val:
                        producto_existente = Producto.objects.filter(codigo_barras=codigo_barras_val).first()
                    if not producto_existente:
                        producto_existente = Producto.objects.filter(
                            nombre__iexact=str(nombre).strip(), proveedor=proveedor
                        ).first()
        
                    if producto_existente:
                        producto_existente.identificador = str(identificador).strip() if identificador else producto_existente.identificador
                        producto_existente.nombre = str(nombre).strip()
                        producto_existente.codigo_barras = codigo_barras_val or producto_existente.codigo_barras
                        producto_existente.precio = Decimal(str(precio or 0))
                        producto_existente.stock = int(stock or 0)
                        producto_existente.stock_minimo = int(stock_minimo or 0)
                        producto_existente.proveedor = proveedor
                        producto_existente.fecha_vencimiento = fecha_vencimiento_val
                        producto_existente.save()
                        actualizados += 1
                    else:
                        Producto.objects.create(
                            identificador=str(identificador).strip() if identificador else None,
                            nombre=str(nombre).strip(),
                            codigo_barras=codigo_barras_val,
                            precio=Decimal(str(precio or 0)),
                            stock=int(stock or 0),
                            stock_minimo=int(stock_minimo or 0),
                            proveedor=proveedor,
                            fecha_vencimiento=fecha_vencimiento_val,
                        )
                        creados += 1
                except Exception as e:
                    # Capturamos el error exacto en la terminal para saber qué pasa
                    print(f"--- ERROR EN FILA ---: {e}")
                    errores += 1
        
        messages.success(
            request,
            f'Importación completada: {creados} creados, {actualizados} actualizados, {errores} con errores.'
        )
        return redirect('lista_productos')
    except Exception as e:
        messages.error(request, f'Error crítico en la transacción: {e}')
        return redirect('lista_productos')
# --- VISTAS DE TRANSACCIÓN (REGISTRO DE VENTAS) ---

def _descontar_stock_fefo(producto, cantidad):
    """Descuenta cantidad de los lotes más próximos a vencer primero (FEFO)."""
    restante = cantidad
    lotes = LoteProducto.objects.select_for_update().filter(
        producto=producto, cantidad__gt=0
    ).order_by(F('fecha_vencimiento').asc(nulls_last=True))
    for lote in lotes:
        if restante <= 0:
            break
        descuento = min(lote.cantidad, restante)
        lote.cantidad -= descuento
        lote.save(update_fields=['cantidad'])
        restante -= descuento
    producto.actualizar_fecha_vencimiento_desde_lotes()


def puede_registrar_venta(user):
    """Permite registrar venta si es superusuario, admin de tienda, o tiene permiso add_venta"""
    return user.is_authenticated and (
        user.is_superuser
        or (getattr(user, 'perfil', None) and user.perfil.es_admin_negocio)
        or user.has_perm('inventario.add_venta')
    )


@login_required(login_url='inicio')
@user_passes_test(puede_registrar_venta, login_url='inicio')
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

            with transaction.atomic():
                nueva_venta = Venta.objects.create(valor_total=total_general)

                for item in productos:
                    cantidad = int(item.get('cantidad', 1))
                    if cantidad <= 0:
                        return JsonResponse({'success': False, 'message': 'Cantidad inválida.'}, status=400)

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
                        producto = get_object_or_404(Producto.objects.select_for_update(), id=item['id'])
                        if producto.stock < cantidad:
                            return JsonResponse({'success': False, 'message': f'Stock insuficiente para {producto.nombre}.'}, status=400)

                        DetalleVenta.objects.create(
                            venta=nueva_venta,
                            producto=producto,
                            cantidad=cantidad,
                            precio_unitario=item['precio'],
                            subtotal=cantidad * item['precio']
                        )

                        Producto.objects.filter(id=producto.id).update(stock=F('stock') - cantidad)
                        _descontar_stock_fefo(producto, cantidad)

            return JsonResponse({'success': True, 'id_venta': nueva_venta.id})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)

    hora_servidor_ts = int(time.time() * 1000)
    productos = list(Producto.objects.values('id', 'nombre', 'precio', 'stock').order_by('nombre'))
    # Obtener solo panes para el menú rápido
    panes = list(Producto.objects.filter(categoria=Producto.Categoria.PAN).values('id', 'nombre', 'precio', 'stock').order_by('nombre'))

    return render(
        request,
        'inventario/registrar_venta.html',
    {
        "hora_servidor_ts": hora_servidor_ts,
        "productos_bd": productos,
        "panes_bd": panes,
    })


@login_required(login_url='inicio')
@permission_required('inventario.add_venta', login_url='inicio', raise_exception=True)
def buscar_producto(request, codigo):
    # Intentar buscar por identificador (campo libre)
    producto = Producto.objects.filter(identificador=codigo).first()
    if producto:
        return JsonResponse({'id': producto.id, 'nombre': producto.nombre, 'precio': float(producto.precio), 'stock': producto.stock})

    # Si no encuentra por identificador, buscar por código de barras.
    # Puede haber múltiples productos con el mismo código (diferentes fechas).
    productos_por_codigo = list(Producto.objects.filter(codigo_barras=codigo).order_by('fecha_vencimiento'))
    if productos_por_codigo:
        if len(productos_por_codigo) == 1:
            producto = productos_por_codigo[0]
            return JsonResponse({'id': producto.id, 'nombre': producto.nombre, 'precio': float(producto.precio), 'stock': producto.stock, 'fecha_vencimiento': producto.fecha_vencimiento.isoformat() if producto.fecha_vencimiento else None})
        # Varias coincidencias: devolver lista de opciones para que el cliente elija lote/fecha
        matches = []
        for prod in productos_por_codigo:
            matches.append({
                'id': prod.id,
                'nombre': prod.nombre,
                'precio': float(prod.precio),
                'stock': prod.stock,
                'fecha_vencimiento': prod.fecha_vencimiento.isoformat() if prod.fecha_vencimiento else None
            })
        return JsonResponse({'matches': matches})

    # Si no existe por código, intentar buscar por ID numérico
    try:
        producto = Producto.objects.filter(id=int(codigo)).first()
        if producto:
            return JsonResponse({'id': producto.id, 'nombre': producto.nombre, 'precio': float(producto.precio), 'stock': producto.stock})
    except ValueError:
        pass

    # Buscar por nombre (coincidencia parcial, sin distinguir mayúsculas)
    productos_por_nombre = list(Producto.objects.filter(nombre__icontains=codigo).order_by('nombre'))
    if productos_por_nombre:
        if len(productos_por_nombre) == 1:
            producto = productos_por_nombre[0]
            return JsonResponse({'id': producto.id, 'nombre': producto.nombre, 'precio': float(producto.precio), 'stock': producto.stock})
        matches = []
        for prod in productos_por_nombre:
            matches.append({
                'id': prod.id,
                'nombre': prod.nombre,
                'precio': float(prod.precio),
                'stock': prod.stock,
                'fecha_vencimiento': prod.fecha_vencimiento.isoformat() if prod.fecha_vencimiento else None
            })
        return JsonResponse({'matches': matches})

    return JsonResponse({'error': 'Producto no encontrado'}, status=404)

@login_required(login_url='inicio')
@permission_required('inventario.add_venta', login_url='inicio', raise_exception=True)
def agregar_producto_manual(request):
    """Permite agregar un producto manualmente con nombre y precio personalizados"""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            nombre = data.get('nombre', '').strip()
            precio = data.get('precio', 0)
            codigo_barras = data.get('codigo_barras', '').strip()
            fecha_vencimiento = data.get('fecha_vencimiento', '').strip()
            fecha_vencimiento_val = None
            if fecha_vencimiento:
                try:
                    fecha_vencimiento_val = datetime.strptime(fecha_vencimiento, '%Y-%m-%d').date()
                except Exception:
                    fecha_vencimiento_val = None
            
            if not nombre:
                return JsonResponse({'success': False, 'message': 'El nombre del producto es requerido.'}, status=400)
            
            precio = float(precio)
            if precio <= 0:
                return JsonResponse({'success': False, 'message': 'El precio debe ser mayor a 0.'}, status=400)
            # Si se proporciona código de barras, intentar buscar primero por él (y por fecha si viene)
            if codigo_barras:
                try:
                    if fecha_vencimiento_val:
                        producto = Producto.objects.get(codigo_barras=codigo_barras, fecha_vencimiento=fecha_vencimiento_val)
                    else:
                        producto = Producto.objects.get(codigo_barras=codigo_barras, fecha_vencimiento__isnull=True)
                    return JsonResponse({'success': True, 'producto': {
                        'id': producto.id,
                        'nombre': producto.nombre,
                        'precio': float(producto.precio),
                        'manual': False,
                        'stock': producto.stock,
                    }})
                except Producto.DoesNotExist:
                    pass

            # Si no hay código o no se encontró por código+fecha, intentar buscar por nombre (y fecha si viene)
            if fecha_vencimiento_val:
                producto_por_nombre = Producto.objects.filter(nombre__iexact=nombre, fecha_vencimiento=fecha_vencimiento_val).first()
            else:
                producto_por_nombre = Producto.objects.filter(nombre__iexact=nombre, fecha_vencimiento__isnull=True).first()
            if producto_por_nombre:
                return JsonResponse({'success': True, 'producto': {
                    'id': producto_por_nombre.id,
                    'nombre': producto_por_nombre.nombre,
                    'precio': float(producto_por_nombre.precio),
                    'manual': False,
                    'stock': producto_por_nombre.stock,
                }})

            # Si no se encuentra coincidencia, retornar producto manual como antes
            return JsonResponse({'success': True, 'producto': {
                'id': 0,  # ID 0 indica producto manual
                'nombre': nombre,
                'precio': precio,
                'manual': True,
                'stock': 999999
            }})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)
    
    return JsonResponse({'success': False, 'message': 'Método no permitido'}, status=405)


@login_required(login_url='inicio')
@permission_required('inventario.add_venta', login_url='inicio', raise_exception=True)
def buscar_por_nombre_venta(request):
    """Busca productos por nombre (case-insensitive) para el buscador de ventas."""
    nombre = request.GET.get('nombre', '').strip()
    if not nombre:
        return JsonResponse({'success': False, 'message': 'Ingrese un nombre.'}, status=400)

    productos = list(
        Producto.objects.filter(nombre__icontains=nombre)
        .order_by('nombre')
        .values('id', 'nombre', 'precio', 'stock')
    )
    if productos:
        return JsonResponse({'success': True, 'productos': productos})
    return JsonResponse({'success': False, 'message': 'Producto no encontrado.'}, status=404)


@login_required(login_url='inicio')
@user_passes_test(puede_registrar_venta, login_url='inicio')
def actualizar_precio_producto(request):
    """Actualiza el precio de un producto desde la pantalla de ventas, reflejándose también en el inventario."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Método no permitido'}, status=405)

    try:
        data = json.loads(request.body)
        producto_id = data.get('producto_id')
        nuevo_precio = data.get('precio')

        producto = get_object_or_404(Producto, id=producto_id)
        precio_valor = Decimal(str(nuevo_precio))
        if precio_valor <= 0:
            return JsonResponse({'success': False, 'message': 'El precio debe ser mayor a 0.'}, status=400)

        producto.precio = precio_valor
        producto.save(update_fields=['precio'])
        return JsonResponse({'success': True, 'precio': float(producto.precio)})
    except Producto.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Producto no encontrado.'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=400)


@login_required(login_url='inicio')
@permission_required('inventario.add_venta', login_url='inicio', raise_exception=True)
def crear_producto_rapido(request):
    """Crea un producto rápido desde la pantalla de ventas (sin proveedor específico)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Método no permitido.'}, status=405)
    try:
        data = json.loads(request.body)
        nombre = data.get('nombre', '').strip()
        precio = data.get('precio', 0)
        stock = int(data.get('stock', 0))

        if not nombre:
            return JsonResponse({'success': False, 'message': 'El nombre es requerido.'}, status=400)
        precio = float(precio)
        if precio <= 0:
            return JsonResponse({'success': False, 'message': 'El precio debe ser mayor a 0.'}, status=400)

        # Obtener o crear proveedor por defecto para productos creados desde ventas
        proveedor, _ = Proveedor.objects.get_or_create(nombre='Sin proveedor')

        # Verificar si ya existe un producto con ese nombre exacto
        producto_existente = Producto.objects.filter(nombre__iexact=nombre).first()
        if producto_existente:
            return JsonResponse({'success': True, 'producto': {
                'id': producto_existente.id,
                'nombre': producto_existente.nombre,
                'precio': float(producto_existente.precio),
                'stock': producto_existente.stock,
                'existia': True,
            }})

        producto = Producto.objects.create(
            nombre=nombre,
            precio=precio,
            stock=stock,
            stock_minimo=0,
            proveedor=proveedor,
        )
        return JsonResponse({'success': True, 'producto': {
            'id': producto.id,
            'nombre': producto.nombre,
            'precio': float(producto.precio),
            'stock': producto.stock,
            'existia': False,
        }})
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=400)




@login_required(login_url="inicio")
@permission_required('inventario.view_venta', login_url='inicio', raise_exception=True)
def reporte_ventas_diario(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "eliminar_venta":
            venta_id = request.POST.get("venta_id")
            try:
                venta = Venta.objects.get(id=venta_id)
                for detalle in venta.detalles.all():
                    producto = detalle.producto
                    if producto is not None:
                        producto.stock += detalle.cantidad
                        producto.save()
                venta.delete()
            except Venta.DoesNotExist:
                pass

        fecha_post = request.POST.get("fecha", "").strip()
        mes_post = request.POST.get("mes", "").strip()
        width_post = request.POST.get("width", "").strip()

        params = {}
        if fecha_post:
            params["fecha"] = fecha_post
        elif mes_post:
            params["mes"] = mes_post

        if width_post:
            params["width"] = width_post

        url_base = reverse("reporte_diario")
        if params:
            return redirect(f"{url_base}?{urlencode(params)}")
        return redirect("reporte_diario")

    # Obtener fecha actual en la zona horaria local (Colombia)
    ahora_local = timezone.localtime(timezone.now())
    hoy = ahora_local.date()
    
    fecha_str = request.GET.get("fecha", "").strip()
    mes_str = request.GET.get("mes", "").strip()
    ancho_impresion = request.GET.get("width", "88")

    filtro_fecha = None
    filtro_mes = None

    if fecha_str:
        try:
            filtro_fecha = datetime.strptime(fecha_str, "%Y-%m-%d").date()
        except ValueError:
            filtro_fecha = None

    if not filtro_fecha and mes_str:
        try:
            filtro_mes = datetime.strptime(mes_str, "%Y-%m").date()
        except ValueError:
            filtro_mes = None

    # Helper para construir rango consciente de la zona horaria
    tz = timezone.get_current_timezone()

    if filtro_fecha:
        inicio_dia = timezone.make_aware(datetime.combine(filtro_fecha, dt_time.min), tz)
        fin_dia = timezone.make_aware(datetime.combine(filtro_fecha, dt_time.max), tz)

        ventas = Venta.objects.filter(fecha__range=(inicio_dia, fin_dia)).order_by("-fecha")
        detalles = (
            DetalleVenta.objects.filter(venta__fecha__range=(inicio_dia, fin_dia))
            .select_related("venta", "producto")
            .order_by("venta__fecha")
        )
        periodo = filtro_fecha.strftime("%d/%m/%Y")
        mes_str = ""
    elif filtro_mes:
        import calendar
        ultimo_dia = calendar.monthrange(filtro_mes.year, filtro_mes.month)[1]
        inicio_mes = timezone.make_aware(datetime.combine(datetime(filtro_mes.year, filtro_mes.month, 1), dt_time.min), tz)
        fin_mes = timezone.make_aware(datetime.combine(datetime(filtro_mes.year, filtro_mes.month, ultimo_dia), dt_time.max), tz)

        ventas = Venta.objects.filter(fecha__range=(inicio_mes, fin_mes)).order_by("-fecha")
        detalles = (
            DetalleVenta.objects.filter(
                venta__fecha__range=(inicio_mes, fin_mes)
            )
            .select_related("venta", "producto")
            .order_by("venta__fecha")
        )
        periodo = filtro_mes.strftime("%m/%Y")
        fecha_str = ""
    else:
        inicio_dia = timezone.make_aware(datetime.combine(hoy, dt_time.min), tz)
        fin_dia = timezone.make_aware(datetime.combine(hoy, dt_time.max), tz)

        ventas = Venta.objects.filter(fecha__range=(inicio_dia, fin_dia)).order_by("-fecha")
        detalles = (
            DetalleVenta.objects.filter(venta__fecha__range=(inicio_dia, fin_dia))
            .select_related("venta", "producto")
            .order_by("venta__fecha")
        )
        periodo = hoy.strftime("%d/%m/%Y")
        fecha_str = hoy.strftime("%Y-%m-%d")
        mes_str = ""

    total_dia = detalles.aggregate(Sum("subtotal"))["subtotal__sum"] or Decimal("0.00")

    detalles_list = list(detalles)
    ventas_grouped = []
    for v in ventas:
        v_detalles = [d for d in detalles_list if d.venta_id == v.id]
        cantidad_items = sum((d.cantidad for d in v_detalles), 0)
        subtotal_venta = (
            sum((d.subtotal for d in v_detalles), Decimal("0.00"))
            if v_detalles
            else v.valor_total
        )
        ventas_grouped.append({
            "venta": v,
            "detalles": v_detalles,
            "cantidad_items": cantidad_items,
            "subtotal": subtotal_venta,
        })

    return render(
        request,
        "inventario/reporte_diario.html",
        {
            "ventas": ventas,
            "detalles": detalles,
            "ventas_grouped": ventas_grouped,
            "total_dia": total_dia,
            "hoy": hoy,
            "periodo": periodo,
            "selected_fecha": fecha_str,
            "selected_mes": mes_str,
            "selected_width": ancho_impresion,
        },
    )

@login_required(login_url='inicio')
@permission_required('inventario.view_producto', login_url='inicio', raise_exception=True)
def reporte_panes(request):
    """Reporte específico de panes: inventario actual y ventas"""
    # Obtener todos los panes
    panes = list(Producto.objects.filter(categoria=Producto.Categoria.PAN).order_by('nombre'))
    
    # Estadísticas de panes
    total_stock_panes = sum(p.stock for p in panes)
    panes_bajo_stock = [p for p in panes if p.stock <= p.stock_minimo]
    
    # Ventas de panes en las últimas 24 horas
    hace_24h = timezone.now() - timedelta(hours=24)
    detalles_panes_hoy = list(DetalleVenta.objects.filter(
        producto__categoria=Producto.Categoria.PAN,
        venta__fecha__gte=hace_24h
    ).select_related('producto', 'venta'))
    
    total_panes_vendidos_hoy = sum(d.cantidad for d in detalles_panes_hoy)
    ingresos_panes_hoy = sum((d.subtotal for d in detalles_panes_hoy), Decimal('0.00'))
    
    context = {
        'panes': panes,
        'total_stock_panes': total_stock_panes,
        'panes_bajo_stock': panes_bajo_stock,
        'detalles_panes_hoy': detalles_panes_hoy,
        'total_panes_vendidos_hoy': total_panes_vendidos_hoy,
        'ingresos_panes_hoy': ingresos_panes_hoy,
    }
    
    return render(request, 'inventario/reporte_panes.html', context)


@login_required(login_url='inicio')
def guia_reportes(request):
    """Página de ayuda para usar los reportes"""
    return render(request, 'inventario/guia_reportes.html')


@login_required(login_url='inicio')
def guia_inventario(request):
    """Página de ayuda para usar el inventario"""
    return render(request, 'inventario/guia_inventario.html')


@login_required(login_url='inicio')
def guia_pedidos(request):
    """Página de ayuda para usar los pedidos a proveedores"""
    return render(request, 'inventario/guia_pedidos.html')


@login_required(login_url='inicio')
def guia_venta(request):
    """Página de ayuda para registrar ventas"""
    return render(request, 'inventario/guia_venta.html')



@login_required(login_url='inicio')
@permission_required('inventario.view_venta', login_url='inicio', raise_exception=True)
def reporte_ventas(request):
    """Reporte integrado de ventas con dos tabs: General y Panes"""
    
    # ===== TAB 1: REPORTE DIARIO GENERAL =====
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "eliminar_venta":
            venta_id = request.POST.get("venta_id")
            try:
                venta = Venta.objects.get(id=venta_id)
                for detalle in venta.detalles.all():
                    producto = detalle.producto
                    if producto is not None:
                        producto.stock += detalle.cantidad
                        producto.save()
                venta.delete()
            except Venta.DoesNotExist:
                pass

        fecha_post = request.POST.get("fecha", "").strip()
        mes_post = request.POST.get("mes", "").strip()
        width_post = request.POST.get("width", "").strip()

        params = {}
        if fecha_post:
            params["fecha"] = fecha_post
        elif mes_post:
            params["mes"] = mes_post

        if width_post:
            params["width"] = width_post

        url_base = reverse("reporte_ventas")
        if params:
            return redirect(f"{url_base}?{urlencode(params)}")
        return redirect("reporte_ventas")

    # Obtener fecha actual en la zona horaria local (Colombia)
    ahora_local = timezone.localtime(timezone.now())
    hoy = ahora_local.date()
    
    fecha_str = request.GET.get("fecha", "").strip()
    mes_str = request.GET.get("mes", "").strip()
    ancho_impresion = request.GET.get("width", "88")

    filtro_fecha = None
    filtro_mes = None

    if fecha_str:
        try:
            filtro_fecha = datetime.strptime(fecha_str, "%Y-%m-%d").date()
        except ValueError:
            filtro_fecha = None

    if not filtro_fecha and mes_str:
        try:
            filtro_mes = datetime.strptime(mes_str, "%Y-%m").date()
        except ValueError:
            filtro_mes = None

    # Helper para construir rango consciente de la zona horaria
    tz = timezone.get_current_timezone()

    if filtro_fecha:
        inicio_dia = timezone.make_aware(datetime.combine(filtro_fecha, dt_time.min), tz)
        fin_dia = timezone.make_aware(datetime.combine(filtro_fecha, dt_time.max), tz)

        ventas = Venta.objects.filter(fecha__range=(inicio_dia, fin_dia)).order_by("-fecha")
        detalles = (
            DetalleVenta.objects.filter(venta__fecha__range=(inicio_dia, fin_dia))
            .select_related("venta", "producto")
            .order_by("venta__fecha")
        )
        periodo = filtro_fecha.strftime("%d/%m/%Y")
        mes_str = ""
    elif filtro_mes:
        import calendar
        ultimo_dia = calendar.monthrange(filtro_mes.year, filtro_mes.month)[1]
        inicio_mes = timezone.make_aware(datetime.combine(datetime(filtro_mes.year, filtro_mes.month, 1), dt_time.min), tz)
        fin_mes = timezone.make_aware(datetime.combine(datetime(filtro_mes.year, filtro_mes.month, ultimo_dia), dt_time.max), tz)

        ventas = Venta.objects.filter(fecha__range=(inicio_mes, fin_mes)).order_by("-fecha")
        detalles = (
            DetalleVenta.objects.filter(
                venta__fecha__range=(inicio_mes, fin_mes)
            )
            .select_related("venta", "producto")
            .order_by("venta__fecha")
        )
        periodo = filtro_mes.strftime("%m/%Y")
        fecha_str = ""
    else:
        inicio_dia = timezone.make_aware(datetime.combine(hoy, dt_time.min), tz)
        fin_dia = timezone.make_aware(datetime.combine(hoy, dt_time.max), tz)

        ventas = Venta.objects.filter(fecha__range=(inicio_dia, fin_dia)).order_by("-fecha")
        detalles = (
            DetalleVenta.objects.filter(venta__fecha__range=(inicio_dia, fin_dia))
            .select_related("venta", "producto")
            .order_by("venta__fecha")
        )
        periodo = hoy.strftime("%d/%m/%Y")
        fecha_str = hoy.strftime("%Y-%m-%d")
        mes_str = ""

    total_dia = detalles.aggregate(Sum("subtotal"))["subtotal__sum"] or Decimal("0.00")

    detalles_list = list(detalles)
    ventas_grouped = []
    for v in ventas:
        v_detalles = [d for d in detalles_list if d.venta_id == v.id]
        cantidad_items = sum((d.cantidad for d in v_detalles), 0)
        subtotal_venta = (
            sum((d.subtotal for d in v_detalles), Decimal("0.00"))
            if v_detalles
            else v.valor_total
        )
        ventas_grouped.append({
            "venta": v,
            "detalles": v_detalles,
            "cantidad_items": cantidad_items,
            "subtotal": subtotal_venta,
        })

    # ===== TAB 2: REPORTE DE PANES =====
    panes = list(Producto.objects.filter(categoria=Producto.Categoria.PAN).order_by('nombre'))
    total_stock_panes = sum(p.stock for p in panes)
    panes_bajo_stock = [p for p in panes if p.stock <= p.stock_minimo]
    
    hace_24h = timezone.now() - timedelta(hours=24)
    detalles_panes_hoy = list(DetalleVenta.objects.filter(
        producto__categoria=Producto.Categoria.PAN,
        venta__fecha__gte=hace_24h
    ).select_related('producto', 'venta'))
    
    total_panes_vendidos_hoy = sum(d.cantidad for d in detalles_panes_hoy)
    ingresos_panes_hoy = sum((d.subtotal for d in detalles_panes_hoy), Decimal('0.00'))

    # ===== CONTEXTO COMBINADO =====
    context = {
        # Datos del reporte diario
        "ventas": ventas,
        "detalles": detalles,
        "ventas_grouped": ventas_grouped,
        "total_dia": total_dia,
        "hoy": hoy,
        "periodo": periodo,
        "selected_fecha": fecha_str,
        "selected_mes": mes_str,
        "selected_width": ancho_impresion,
        # Datos del reporte de panes
        'panes': panes,
        'total_stock_panes': total_stock_panes,
        'panes_bajo_stock': panes_bajo_stock,
        'detalles_panes_hoy': detalles_panes_hoy,
        'total_panes_vendidos_hoy': total_panes_vendidos_hoy,
        'ingresos_panes_hoy': ingresos_panes_hoy,
    }
    
    return render(request, 'inventario/reporte_ventas.html', context)


@login_required(login_url='inicio')
def exportar_ventas_excel(request):
    """Exporta a Excel las ventas del período filtrado (mismos filtros que reporte_ventas)."""
    ahora_local = timezone.localtime(timezone.now())
    hoy = ahora_local.date()

    fecha_str = request.GET.get("fecha", "").strip()
    mes_str = request.GET.get("mes", "").strip()

    filtro_fecha = None
    filtro_mes = None

    if fecha_str:
        try:
            filtro_fecha = datetime.strptime(fecha_str, "%Y-%m-%d").date()
        except ValueError:
            filtro_fecha = None

    if not filtro_fecha and mes_str:
        try:
            filtro_mes = datetime.strptime(mes_str, "%Y-%m").date()
        except ValueError:
            filtro_mes = None

    tz = timezone.get_current_timezone()

    if filtro_fecha:
        inicio = timezone.make_aware(datetime.combine(filtro_fecha, dt_time.min), tz)
        fin = timezone.make_aware(datetime.combine(filtro_fecha, dt_time.max), tz)
        nombre_archivo = filtro_fecha.strftime("ventas_%Y-%m-%d.xlsx")
    elif filtro_mes:
        import calendar
        ultimo_dia = calendar.monthrange(filtro_mes.year, filtro_mes.month)[1]
        inicio = timezone.make_aware(datetime.combine(datetime(filtro_mes.year, filtro_mes.month, 1), dt_time.min), tz)
        fin = timezone.make_aware(datetime.combine(datetime(filtro_mes.year, filtro_mes.month, ultimo_dia), dt_time.max), tz)
        nombre_archivo = filtro_mes.strftime("ventas_%Y-%m.xlsx")
    else:
        inicio = timezone.make_aware(datetime.combine(hoy, dt_time.min), tz)
        fin = timezone.make_aware(datetime.combine(hoy, dt_time.max), tz)
        nombre_archivo = hoy.strftime("ventas_%Y-%m-%d.xlsx")

    detalles = (
        DetalleVenta.objects.filter(venta__fecha__range=(inicio, fin))
        .select_related("venta", "producto")
        .order_by("venta__fecha")
    )

    wb = Workbook()
    ws = wb.active
    ws.title = 'Ventas'
    ws.append(['Venta', 'Fecha/Hora', 'Producto', 'Cantidad', 'Precio Unitario', 'Subtotal'])

    for d in detalles:
        nombre_producto = d.producto.nombre if d.producto else (d.venta.producto_nombre or 'Producto manual')
        ws.append([
            d.venta.id,
            timezone.localtime(d.venta.fecha).strftime('%Y-%m-%d %H:%M'),
            nombre_producto,
            d.cantidad,
            float(d.precio_unitario),
            float(d.subtotal),
        ])

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
    wb.save(response)
    return response


@login_required(login_url='inicio')
@permission_required('inventario.view_pedidoproveedor', login_url='inicio', raise_exception=True)
def pedidos_proveedores(request):
    producto_id = request.GET.get('producto_id')
    if producto_id:
        try:
            producto_filtro = Producto.objects.get(id=producto_id)
        except Producto.DoesNotExist:
            producto_filtro = None
    else:
        producto_filtro = None

    proveedores = Proveedor.objects.all().order_by('nombre')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'crear':
            producto_id_post = request.POST.get('producto')
            proveedor_id_post = request.POST.get('proveedor')
            cantidad = int(request.POST.get('cantidad', 1))
            if cantidad <= 0:
                cantidad = 1
            fecha_vencimiento_post = request.POST.get('fecha_vencimiento') or None
            try:
                producto = Producto.objects.get(id=producto_id_post)
                proveedor = Proveedor.objects.get(id=proveedor_id_post) if proveedor_id_post else producto.proveedor
                PedidoProveedor.objects.create(
                    proveedor=proveedor,
                    producto=producto,
                    cantidad=cantidad,
                    estado=PedidoProveedor.Estado.PENDIENTE,
                    fecha_vencimiento=fecha_vencimiento_post,
                )
                messages.success(request, f'Se creó el pedido para {producto.nombre}.')
            except (Producto.DoesNotExist, Proveedor.DoesNotExist, ValueError):
                messages.error(request, 'No se pudo crear el pedido. Verifica el producto y el proveedor.')
        elif action == 'editar':
            pedido_id = request.POST.get('pedido_id')
            nueva_cantidad = int(request.POST.get('cantidad', 1))
            if nueva_cantidad <= 0:
                nueva_cantidad = 1
            try:
                pedido = PedidoProveedor.objects.get(id=pedido_id)
                if pedido.estado == PedidoProveedor.Estado.RECIBIDO:
                    messages.error(request, 'No se puede modificar la cantidad de un pedido ya recibido.')
                else:
                    pedido.cantidad = nueva_cantidad
                    pedido.save()
                    messages.success(request, f'Cantidad actualizada para {pedido.producto.nombre}.')
            except PedidoProveedor.DoesNotExist:
                pass
        elif action == 'editar_vencimiento':
            pedido_id = request.POST.get('pedido_id')
            fecha_vencimiento_post = request.POST.get('fecha_vencimiento') or None
            try:
                pedido = PedidoProveedor.objects.get(id=pedido_id)
                if pedido.fecha_vencimiento:
                    messages.error(request, 'La fecha de vencimiento ya fue guardada y no se puede modificar.')
                else:
                    pedido.fecha_vencimiento = fecha_vencimiento_post
                    pedido.save()
                    if pedido.estado == PedidoProveedor.Estado.RECIBIDO:
                        # Corrige también el lote ya generado y la alerta del producto
                        pedido.lotes_generados.update(fecha_vencimiento=fecha_vencimiento_post)
                        pedido.producto.actualizar_fecha_vencimiento_desde_lotes()
                    messages.success(request, f'Fecha de vencimiento actualizada para {pedido.producto.nombre}.')
            except PedidoProveedor.DoesNotExist:
                pass
        elif action == 'marcar_recibido':
            pedido_id = request.POST.get('pedido_id')
            try:
                pedido = PedidoProveedor.objects.get(id=pedido_id)
                if pedido.estado != PedidoProveedor.Estado.RECIBIDO:
                    if not pedido.fecha_vencimiento and request.POST.get('fecha_vencimiento'):
                        pedido.fecha_vencimiento = request.POST.get('fecha_vencimiento')
                    if not pedido.fecha_vencimiento:
                        messages.error(request, 'Debes indicar la fecha de vencimiento antes de marcar el pedido como recibido.')
                    else:
                        pedido.estado = PedidoProveedor.Estado.RECIBIDO
                        pedido.fecha_recepcion = timezone.now().date()
                        pedido.producto.stock += pedido.cantidad
                        pedido.producto.save()
                        LoteProducto.objects.create(
                            producto=pedido.producto,
                            pedido=pedido,
                            cantidad=pedido.cantidad,
                            fecha_vencimiento=pedido.fecha_vencimiento,
                        )
                        pedido.producto.actualizar_fecha_vencimiento_desde_lotes()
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

    productos = Producto.objects.select_related('proveedor').all()
    if producto_filtro:
        pedidos = PedidoProveedor.objects.filter(producto=producto_filtro).select_related('producto', 'proveedor').order_by('-fecha_pedido')
    else:
        pedidos = PedidoProveedor.objects.select_related('producto', 'proveedor').order_by('-fecha_pedido')

    estado_filtro = request.GET.get('estado', '')
    if estado_filtro in PedidoProveedor.Estado.values:
        pedidos = pedidos.filter(estado=estado_filtro)

    return render(request, 'inventario/pedidos_proveedores.html', {
        'productos': productos,
        'pedidos': pedidos,
        'producto_filtro': producto_filtro,
        'proveedores': proveedores,
        'estados': PedidoProveedor.Estado.choices,
        'estado_filtro': estado_filtro,
    })


@login_required(login_url='inicio')
@permission_required('inventario.view_pedidoproveedor', login_url='inicio', raise_exception=True)
def imprimir_factura_pedido(request, pedido_id):
    pedido = get_object_or_404(
        PedidoProveedor.objects.select_related('producto', 'proveedor'), id=pedido_id
    )
    return render(request, 'inventario/factura_pedido.html', {'pedido': pedido})


from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from .models import Tienda


@login_required(login_url='inicio')
@permission_required('inventario.change_tienda', login_url='inicio', raise_exception=True)
def editar_tienda(request):
    # Obtiene la primera tienda activa o existente
    tienda = (
        Tienda.objects.filter(activo=True).first() or Tienda.objects.first()
    )

    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        es_tipo = request.POST.get('es_tipo', '').strip()
        direccion = request.POST.get('direccion', '').strip()
        telefono = request.POST.get('telefono', '').strip()
        mensaje_cabecera = request.POST.get('mensaje_cabecera', '').strip()

        if not tienda:
            # Si no existía, la crea
            tienda = Tienda.objects.create(
                nombre=nombre,
                es_tipo=es_tipo,
                direccion=direccion,
                telefono=telefono,
                mensaje_cabecera=mensaje_cabecera,
                activo=True,
            )
        else:
            # Actualiza los datos
            tienda.nombre = nombre
            tienda.es_tipo = es_tipo
            tienda.direccion = direccion
            tienda.telefono = telefono
            tienda.mensaje_cabecera = mensaje_cabecera
            tienda.save()

        messages.success(
            request,
            'Los datos de la tienda se han actualizado correctamente.',
        )
        return redirect('editar_tienda')

    return render(request, 'inventario/editar_tienda.html', {'tienda': tienda})

from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from .forms import CrearUsuarioEstandardForm, EditarPermisosUsuarioForm
from .models import PerfilUsuario

def es_admin_intermedio(user):
    return user.is_authenticated and (
        user.is_superuser
        or (getattr(user, 'perfil', None) and user.perfil.es_admin_negocio)
        or user.has_perm('inventario.add_perfilusuario')
    )

@login_required
@user_passes_test(es_admin_intermedio)
def crear_usuario_estandar(request):
    if request.method == 'POST':
        form = CrearUsuarioEstandardForm(request.POST, user=request.user)
        if form.is_valid():
            nuevo_usuario = form.save(commit=False)
            nuevo_usuario.set_password(form.cleaned_data['password'])
            nuevo_usuario.save()

            # Guardar quién lo creó en el perfil
            PerfilUsuario.objects.create(user=nuevo_usuario, creado_por=request.user)

            # Asignar permisos seleccionados
            permisos_seleccionados = form.cleaned_data['permisos']
            nuevo_usuario.user_permissions.set(permisos_seleccionados)

            messages.success(request, f"Usuario {nuevo_usuario.username} creado correctamente.")
            return redirect('lista_usuarios_estandar')
    else:
        form = CrearUsuarioEstandardForm(user=request.user)

    return render(request, 'inventario/crear_usuario.html', {'form': form})


@login_required
@user_passes_test(es_admin_intermedio)
def editar_usuario_estandar(request, usuario_id):
    # Solo puede editar usuarios que él mismo haya creado (excepto superusuario)
    if request.user.is_superuser:
        usuario_editado = get_object_or_404(User, id=usuario_id)
    else:
        usuario_editado = get_object_or_404(
            User, id=usuario_id, perfil__creado_por=request.user
        )

    if request.method == 'POST':
        form = EditarPermisosUsuarioForm(request.POST, user=request.user)
        if form.is_valid():
            permisos_seleccionados = form.cleaned_data['permisos']
            usuario_editado.user_permissions.set(permisos_seleccionados)

            messages.success(
                request,
                f"Permisos de {usuario_editado.username} actualizados correctamente.",
            )
            return redirect('lista_usuarios_estandar')
    else:
        form = EditarPermisosUsuarioForm(
            user=request.user,
            initial={'permisos': usuario_editado.user_permissions.all()},
        )

    return render(
        request,
        'inventario/editar_usuario.html',
        {'form': form, 'usuario_editado': usuario_editado},
    )


@login_required
@user_passes_test(es_admin_intermedio)
def lista_usuarios_estandar(request):
    # Filtramos los usuarios cuyo perfil indique que fueron creados por el usuario actual
    usuarios = User.objects.filter(perfil__creado_por=request.user)

    return render(request, 'inventario/lista_usuarios.html', {'usuarios': usuarios})


@login_required
@user_passes_test(es_admin_intermedio)
def eliminar_usuario_estandar(request, usuario_id):
    # Solo puede eliminar usuarios que él mismo haya creado (excepto superusuario)
    if request.user.is_superuser:
        usuario_a_eliminar = get_object_or_404(User, id=usuario_id)
    else:
        usuario_a_eliminar = get_object_or_404(
            User, id=usuario_id, perfil__creado_por=request.user
        )

    if request.method == 'POST':
        nombre_usuario = usuario_a_eliminar.username
        usuario_a_eliminar.delete()
        messages.success(request, f"Usuario {nombre_usuario} eliminado correctamente.")

    return redirect('lista_usuarios_estandar')