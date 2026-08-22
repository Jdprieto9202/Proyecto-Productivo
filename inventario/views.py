import json
import time
from decimal import Decimal
from types import SimpleNamespace
from datetime import datetime, time as dt_time, timedelta
from urllib.parse import urlencode

from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.urls import reverse

from .models import Producto, Venta, DetalleVenta, PedidoProveedor, Proveedor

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
                pedido.estado = PedidoProveedor.Estado.RECIBIDO
                pedido.fecha_recepcion = timezone.now().date()
                pedido.producto.stock += pedido.cantidad
                pedido.producto.save()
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

    producto_editar_id = request.GET.get('editar_producto')
    producto_editar = None
    if producto_editar_id:
        producto_editar = get_object_or_404(Producto, id=producto_editar_id)

    proveedores = Proveedor.objects.all().order_by('nombre')

    # Renderizar la vista con los productos persistidos en la base de datos
    return render(request, 'inventario/lista_productos.html', {
        'productos': productos,
        'hoy': hoy,
        'pedidos': pedidos,
        'proveedores': proveedores,
        'producto_editar': producto_editar,
    })

# --- VISTAS DE TRANSACCIÓN (REGISTRO DE VENTAS) ---

@login_required(login_url='inicio')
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

            return JsonResponse({'success': True, 'id_venta': nueva_venta.id})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)

    hora_servidor_ts = int(time.time() * 1000)
    
    return render(
        request,
        'inventario/registrar_venta.html', 
    {
        "hora_servidor_ts": hora_servidor_ts,
    })


@login_required(login_url='inicio')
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

    return JsonResponse({'error': 'Producto no encontrado'}, status=404)

@login_required(login_url='inicio')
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



@login_required(login_url="inicio")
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
        ventas = Venta.objects.filter(
            fecha__year=filtro_mes.year, fecha__month=filtro_mes.month
        ).order_by("-fecha")
        detalles = (
            DetalleVenta.objects.filter(
                venta__fecha__year=filtro_mes.year,
                venta__fecha__month=filtro_mes.month,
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
            try:
                producto = Producto.objects.get(id=producto_id_post)
                proveedor = Proveedor.objects.get(id=proveedor_id_post) if proveedor_id_post else producto.proveedor
                PedidoProveedor.objects.create(
                    proveedor=proveedor,
                    producto=producto,
                    cantidad=cantidad,
                    estado=PedidoProveedor.Estado.PENDIENTE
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

    productos = Producto.objects.select_related('proveedor').all()
    if producto_filtro:
        pedidos = PedidoProveedor.objects.filter(producto=producto_filtro).select_related('producto', 'proveedor').order_by('-fecha_pedido')
    else:
        pedidos = PedidoProveedor.objects.select_related('producto', 'proveedor').order_by('-fecha_pedido')

    return render(request, 'inventario/pedidos_proveedores.html', {
        'productos': productos,
        'pedidos': pedidos,
        'producto_filtro': producto_filtro,
        'proveedores': proveedores,
    })
    
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from .models import Tienda


@login_required(login_url='inicio')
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