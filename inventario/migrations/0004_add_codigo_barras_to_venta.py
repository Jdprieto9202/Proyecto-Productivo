from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventario', '0003_rename_total_venta_valor_total_remove_venta_vendedor_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='venta',
            name='codigo_barras',
            field=models.CharField(default='', max_length=100),
        ),
    ]
