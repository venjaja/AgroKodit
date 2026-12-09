# Generated for AgroKODIT - Trabajadores individuales en Cuadrilla, sin colleras, y cuartel en todas las labores

from django.conf import settings
from django.db import migrations, models


def migrar_trabajadores_y_labores(apps, schema_editor):
    Cuadrilla = apps.get_model('core', 'Cuadrilla')
    Collera = apps.get_model('core', 'Collera')
    Produccion = apps.get_model('core', 'Produccion')
    Labor = apps.get_model('core', 'Labor')

    # 1. Mover trabajadores desde colleras directamente a Cuadrilla.trabajadores
    for cuad in Cuadrilla.objects.all():
        ids = set()
        for col in cuad.colleras.all():
            if col.trabajador_1_id:
                ids.add(col.trabajador_1_id)
            if col.trabajador_2_id:
                ids.add(col.trabajador_2_id)
        if ids:
            cuad.trabajadores.add(*ids)
        cuad.colleras.clear()

    # 2. Eliminar producciones por collera y eliminar todas las colleras
    Produccion.objects.filter(collera__isnull=False).delete()
    Collera.objects.all().delete()

    # 3. Permitir cuartel específico y eliminación en todas las labores existentes
    Labor.objects.all().update(requiere_cuartel=True, es_fija=False)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0006_roles_jerarquicos_y_asistencia_salida'),
    ]

    operations = [
        migrations.AddField(
            model_name='cuadrilla',
            name='trabajadores',
            field=models.ManyToManyField(
                blank=True,
                limit_choices_to={'rol': 'TRABAJADOR'},
                related_name='cuadrillas_asignadas',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name='labor',
            name='requiere_cuartel',
            field=models.BooleanField(default=True, verbose_name='¿Especificar cuartel?'),
        ),
        migrations.RunPython(migrar_trabajadores_y_labores, migrations.RunPython.noop),
    ]
