# Generated for AgroKODIT - Labores fijas, soporte de cuartel y asignacion directa de empleados

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def crear_labores_fijas(apps, schema_editor):
    Labor = apps.get_model('core', 'Labor')
    labores_iniciales = [
        (
            'Planillero',
            'Registro y control de asistencia, rendimientos y planillas en terreno.',
            False,
            True,
        ),
        (
            'Aplicación de líquido',
            'Preparación y aplicación de productos fitosanitarios y foliares.',
            False,
            True,
        ),
        (
            'Mantenimiento de cuarteles',
            'Mantención de estructuras, cercos, limpieza y conservación por cuartel.',
            True,
            True,
        ),
        (
            'Riego',
            'Control, apertura y supervisión del riego por cuartel.',
            True,
            True,
        ),
    ]
    for nombre, descripcion, requiere_cuartel, es_fija in labores_iniciales:
        Labor.objects.update_or_create(
            nombre=nombre,
            defaults={
                'descripcion': descripcion,
                'requiere_cuartel': requiere_cuartel,
                'es_fija': es_fija,
            },
        )


def revertir_labores_fijas(apps, schema_editor):
    Labor = apps.get_model('core', 'Labor')
    Labor.objects.filter(
        nombre__in=['Planillero', 'Aplicación de líquido', 'Mantenimiento de cuarteles', 'Riego']
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_contratista_y_contrato'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='labor',
            options={'ordering': ['-es_fija', 'id'], 'verbose_name_plural': 'Labores'},
        ),
        migrations.AddField(
            model_name='labor',
            name='es_fija',
            field=models.BooleanField(default=False, verbose_name='Labor fija'),
        ),
        migrations.AddField(
            model_name='labor',
            name='requiere_cuartel',
            field=models.BooleanField(default=False, verbose_name='¿Especificar cuartel?'),
        ),
        migrations.CreateModel(
            name='AsignacionEmpleadoLabor',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_asignacion', models.DateTimeField(auto_now_add=True)),
                ('cuartel', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='asignaciones_empleado_labor',
                    to='core.cuartel',
                    verbose_name='Cuartel',
                )),
                ('empleado', models.ForeignKey(
                    limit_choices_to={'rol__in': ('ADMIN', 'EMPLEADO', 'JEFE_CUADRILLA')},
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='labores_directas',
                    to=settings.AUTH_USER_MODEL,
                )),
                ('labor', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='empleados_asignados',
                    to='core.labor',
                )),
            ],
            options={
                'verbose_name': 'Asignación de Empleado a Labor',
                'verbose_name_plural': 'Asignaciones de Empleados a Labores',
                'ordering': ['-fecha_asignacion'],
            },
        ),
        migrations.RunPython(crear_labores_fijas, revertir_labores_fijas),
    ]
