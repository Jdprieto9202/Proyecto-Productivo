"""
Script para crear un usuario administrador de tienda.
Ejecutar con: python manage.py shell -c "exec(open('scripts/crear_admin_tienda.py').read())"
"""

from django.contrib.auth.models import User
from inventario.models import PerfilUsuario

# Datos del usuario
USERNAME = 'admin_tienda'
PASSWORD = 'tienda123'
EMAIL = 'admin@tienda.com'

# Crear o actualizar usuario
user, created = User.objects.get_or_create(
    username=USERNAME,
    defaults={
        'email': EMAIL,
        'first_name': 'Administrador',
        'last_name': 'de Tienda',
        'is_staff': False,
        'is_superuser': False,
        'is_active': True,
    }
)

# Establecer la contraseña
user.set_password(PASSWORD)
user.save()

# Crear o actualizar el perfil
perfil, perfil_created = PerfilUsuario.objects.get_or_create(
    user=user,
    defaults={
        'es_admin_negocio': True,
    }
)

# Si el perfil ya existía, asegurarse de que es_admin_negocio esté en True
if not perfil_created and not perfil.es_admin_negocio:
    perfil.es_admin_negocio = True
    perfil.save()

if created:
    print(f"✓ Usuario creado: {USERNAME}")
else:
    print(f"↻ Usuario actualizado: {USERNAME}")

print(f"\n✅ Credenciales de Administrador de Tienda:")
print(f"   Usuario: {USERNAME}")
print(f"   Contraseña: {PASSWORD}")
print(f"   Email: {EMAIL}")
print(f"   Es Admin de Negocio: {perfil.es_admin_negocio}")
print(f"\n   Permisos:")
print(f"   ✓ Registrar ventas")
print(f"   ✓ Ver productos")
print(f"   ✓ Ver reportes")
print(f"   ✓ Gestionar usuarios")
