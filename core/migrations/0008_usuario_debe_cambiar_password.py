from django.db import migrations, models


def marcar_empleados_cambio_password(apps, schema_editor):
    Usuario = apps.get_model('core', 'Usuario')
    roles_empleado = (
        'ADMIN',
        'GERENTE_RRHH', 'JEFE_RRHH', 'EMPLEADO_RRHH',
        'GERENTE_CAMPO', 'JEFE_CAMPO', 'EMPLEADO_CAMPO',
    )
    Usuario.objects.filter(rol__in=roles_empleado).update(debe_cambiar_password=True)
    Usuario.objects.filter(is_superuser=True).update(debe_cambiar_password=True)
    Usuario.objects.filter(rol__in=('TRABAJADOR', 'CONTRATISTA'), is_superuser=False).update(
        debe_cambiar_password=False
    )


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0007_cuadrilla_trabajadores_y_labores_cuartel'),
    ]

    operations = [
        migrations.AddField(
            model_name='usuario',
            name='debe_cambiar_password',
            field=models.BooleanField(
                default=False,
                help_text='Si está activo, el empleado deberá establecer una contraseña personal al ingresar.',
                verbose_name='Debe cambiar contraseña',
            ),
        ),
        migrations.RunPython(marcar_empleados_cambio_password, migrations.RunPython.noop),
    ]
