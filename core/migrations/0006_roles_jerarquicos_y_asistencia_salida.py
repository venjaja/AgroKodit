# Generated for AgroKODIT - Roles jerarquicos RRHH/Campo y asistencia entrada/salida

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def migrar_roles_y_estados(apps, schema_editor):
    Usuario = apps.get_model('core', 'Usuario')
    Jornada = apps.get_model('core', 'Jornada')

    # Mapear roles antiguos a nuevos roles jerarquicos
    Usuario.objects.filter(rol='EMPLEADO').update(rol='EMPLEADO_RRHH')
    Usuario.objects.filter(rol='JEFE_CUADRILLA').update(rol='JEFE_CAMPO')

    # Mapear estados antiguos de jornada
    Jornada.objects.filter(estado__in=['VALIDADA', 'CERRADA']).update(estado='TERMINADA')


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0005_labores_fijas_y_asignaciones'),
    ]

    operations = [
        migrations.AlterField(
            model_name='usuario',
            name='rol',
            field=models.CharField(
                choices=[
                    ('ADMIN', 'Administrador'),
                    ('GERENTE_RRHH', 'Gerente RRHH'),
                    ('JEFE_RRHH', 'Jefe RRHH'),
                    ('EMPLEADO_RRHH', 'Empleado RRHH'),
                    ('GERENTE_CAMPO', 'Gerente Campo'),
                    ('JEFE_CAMPO', 'Jefe Campo'),
                    ('EMPLEADO_CAMPO', 'Empleado Campo'),
                    ('CONTRATISTA', 'Contratista'),
                    ('TRABAJADOR', 'Trabajador'),
                ],
                default='TRABAJADOR',
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name='asignacionempleadolabor',
            name='empleado',
            field=models.ForeignKey(
                limit_choices_to={'rol': 'EMPLEADO_CAMPO'},
                on_delete=django.db.models.deletion.CASCADE,
                related_name='labores_directas',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name='jornada',
            name='estado',
            field=models.CharField(
                choices=[
                    ('PENDIENTE', 'Por iniciar'),
                    ('INICIADA', 'Iniciada'),
                    ('TERMINADA', 'Terminada'),
                ],
                default='PENDIENTE',
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name='asistencia',
            name='hora_llegada',
            field=models.TimeField(blank=True, null=True, verbose_name='Hora de entrada'),
        ),
        migrations.AddField(
            model_name='asistencia',
            name='hora_salida',
            field=models.TimeField(blank=True, null=True, verbose_name='Hora de salida'),
        ),
        migrations.RunPython(migrar_roles_y_estados, migrations.RunPython.noop),
    ]
