from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView # Importante para la redirección

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('inventario.urls')), # Conecta las URLs de tu app
    
    # Esto hace que si entras a la página vacía, te mande al inventario
    path('', RedirectView.as_view(url='/inventario/', permanent=True)),
]

admin.site.site_header = "SGIV" 

admin.site.site_title = "SGIV" 

admin.site.index_title = "Gestión de Inventario y Ventas"