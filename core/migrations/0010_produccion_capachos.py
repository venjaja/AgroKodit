from decimal import Decimal
from django.db import migrations, models


def poblar_capachos_desde_kilos(apps, schema_editor):
    Produccion = apps.get_model('core', 'Produccion')
    peso = Decimal('4.50')
    for p in Produccion.objects.all():
        if p.kilos and p.kilos > 0:
            caps = max(1, int(round(float(p.kilos) / float(peso))))
            p.capachos = caps
            p.kilos = (Decimal(caps) * peso).quantize(Decimal('0.01'))
            p.save(update_fields=['capachos', 'kilos'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0009_codigoqr'),
    ]

    operations = [
        migrations.AddField(
            model_name='produccion',
            name='capachos',
            field=models.PositiveIntegerField(default=0, verbose_name='Capachos (4,5 kg)'),
        ),
        migrations.RunPython(poblar_capachos_desde_kilos, migrations.RunPython.noop),
    ]
