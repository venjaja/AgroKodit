from datetime import timedelta
from django.db import migrations, models
from django.utils import timezone


def cargar_historial_labores_muestra(apps, schema_editor):
    AsignacionEmpleadoLabor = apps.get_model('core', 'AsignacionEmpleadoLabor')
    Labor = apps.get_model('core', 'Labor')
    Usuario = apps.get_model('core', 'Usuario')
    Cuartel = apps.get_model('core', 'Cuartel')

    if AsignacionEmpleadoLabor.objects.filter(completada=True).exists():
        return

    empleados = list(Usuario.objects.filter(rol='EMPLEADO_CAMPO').order_by('id'))
    labores = list(Labor.objects.order_by('id'))
    cuarteles = list(Cuartel.objects.order_by('id'))
    if not empleados or not labores:
        return

    ahora = timezone.now()
    # 8 registros de muestra en los últimos días con empleados, labores y cuarteles variados
    plan = [
        (5, 0, 0, 0),
        (4, 1, 1, 1),
        (4, 2, 2, 2),
        (3, 0, 3, 3),
        (2, 1, 0, 4),
        (2, 2, 1, 5),
        (1, 0, 2, 0),
        (1, 1, 3, 2),
    ]
    for dias_atras, e_idx, l_idx, c_idx in plan:
        emp = empleados[e_idx % len(empleados)]
        lab = labores[l_idx % len(labores)]
        cuart = cuarteles[c_idx % len(cuarteles)] if cuarteles else None
        fin_dt = ahora - timedelta(days=dias_atras, hours=2)
        obj = AsignacionEmpleadoLabor.objects.create(
            labor=lab,
            empleado=emp,
            cuartel=cuart,
            completada=True,
            fecha_termino=fin_dt,
        )
        # Ajustar fecha_asignacion un par de horas antes del término
        AsignacionEmpleadoLabor.objects.filter(pk=obj.pk).update(
            fecha_asignacion=fin_dt - timedelta(hours=5)
        )


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0012_produccion_registrado_por'),
    ]

    operations = [
        migrations.AddField(
            model_name='asignacionempleadolabor',
            name='completada',
            field=models.BooleanField(default=False, verbose_name='Completada'),
        ),
        migrations.AddField(
            model_name='asignacionempleadolabor',
            name='fecha_termino',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Fecha de término'),
        ),
        migrations.RunPython(cargar_historial_labores_muestra, migrations.RunPython.noop),
    ]
