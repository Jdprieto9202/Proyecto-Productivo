from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('inventario.urls')),
]

admin.site.site_header = "SGIV" 

admin.site.site_title = "SGIV" 

admin.site.index_title = "Gestión de Inventario y Ventas"