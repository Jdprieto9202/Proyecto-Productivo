from django import forms
from django.contrib.auth.models import User, Permission
from django.contrib.contenttypes.models import ContentType

ACCIONES_PERMISO_ES = {
    'add': 'Agregar',
    'change': 'Modificar',
    'delete': 'Eliminar',
    'view': 'Ver',
}

# Un permiso por pestaña general del menú (Panel Admin queda fuera: se controla con is_staff)
PERMISOS_MENU = {
    'change_tienda': 'Mi Tienda',
    'view_producto': 'Productos',
    'view_pedidoproveedor': 'Pedidos',
    'add_venta': 'Vender',
    'view_venta': 'Reporte Diario',
    'add_perfilusuario': 'Gestión de Usuarios',
}


class PermisoModelMultipleChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return PERMISOS_MENU.get(obj.codename, obj.name)


class CrearUsuarioEstandardForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'new-password'}))
    permisos = PermisoModelMultipleChoiceField(
        queryset=Permission.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        help_text="Seleccione los permisos que tendrá este usuario."
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'username'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'given-name'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'family-name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}),
        }

    def __init__(self, *args, **kwargs):
        user_actual = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        # Filtramos los permisos asignables (solo modelos de tu aplicación negocio)
        # Opcional: limitar a los permisos que el usuario creador posee
        if user_actual:
            if user_actual.is_superuser:
                self.fields['permisos'].queryset = Permission.objects.filter(codename__in=PERMISOS_MENU.keys())
            else:
                # Solo los permisos que el usuario intermedio tiene asignados
                self.fields['permisos'].queryset = user_actual.user_permissions.filter(codename__in=PERMISOS_MENU.keys())


class EditarPermisosUsuarioForm(forms.Form):
    permisos = PermisoModelMultipleChoiceField(
        queryset=Permission.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        help_text="Seleccione los permisos que tendrá este usuario."
    )

    def __init__(self, *args, **kwargs):
        user_actual = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if user_actual:
            if user_actual.is_superuser:
                self.fields['permisos'].queryset = Permission.objects.filter(codename__in=PERMISOS_MENU.keys())
            else:
                # Solo puede otorgar permisos que él mismo posee
                self.fields['permisos'].queryset = user_actual.user_permissions.filter(codename__in=PERMISOS_MENU.keys())