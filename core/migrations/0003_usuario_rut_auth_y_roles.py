# Generated for AgroKODIT - RUT como identificador, rol Empleado/Contratista y eliminacion de username

import core.models
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_operaciones_campo'),
    ]

    operations = [
        migrations.AlterModelManagers(
            name='usuario',
            managers=[
                ('objects', core.models.UsuarioManager()),
            ],
        ),
        migrations.RemoveField(
            model_name='usuario',
            name='username',
        ),
        migrations.AlterField(
            model_name='usuario',
            name='email',
            field=models.EmailField(blank=True, max_length=254, null=True, verbose_name='Correo electrónico'),
        ),
        migrations.AlterField(
            model_name='usuario',
            name='rol',
            field=models.CharField(
                choices=[
                    ('ADMIN', 'Administrador'),
                    ('EMPLEADO', 'Empleado'),
                    ('JEFE_CUADRILLA', 'Jefe de Cuadrilla'),
                    ('CONTRATISTA', 'Contratista'),
                    ('TRABAJADOR', 'Trabajador'),
                ],
                default='TRABAJADOR',
                max_length=20,
            ),
        ),
    ]
