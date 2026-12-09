# Generated for AgroKODIT - Modulos Operativos

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='Labor',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=100, unique=True)),
                ('descripcion', models.TextField(blank=True, null=True, verbose_name='Descripción')),
            ],
            options={
                'verbose_name_plural': 'Labores',
            },
        ),
        migrations.CreateModel(
            name='Temporada',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=150, verbose_name='Nombre de la temporada')),
                ('fecha_inicio', models.DateField(verbose_name='Fecha de inicio')),
                ('fecha_fin', models.DateField(verbose_name='Fecha de término')),
                ('activa', models.BooleanField(default=True, verbose_name='¿Temporada activa?')),
            ],
            options={
                'ordering': ['-fecha_inicio'],
            },
        ),
        migrations.CreateModel(
            name='Jornada',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha', models.DateField(verbose_name='Fecha de la jornada')),
                ('estado', models.CharField(choices=[('INICIADA', 'Iniciada'), ('VALIDADA', 'Validada'), ('CERRADA', 'Cerrada')], default='INICIADA', max_length=20)),
                ('fecha_validacion', models.DateTimeField(blank=True, null=True)),
                ('cuadrilla', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='jornadas', to='core.cuadrilla')),
                ('cuartel', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='jornadas', to='core.cuartel', verbose_name='Cuartel asignado')),
                ('temporada', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='jornadas', to='core.temporada')),
                ('validada_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='jornadas_validadas', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-fecha'],
                'unique_together': {('fecha', 'cuadrilla')},
            },
        ),
        migrations.CreateModel(
            name='Produccion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kilos', models.DecimalField(decimal_places=2, default=0, max_digits=10, verbose_name='Kilos cosechados')),
                ('bandejas', models.PositiveIntegerField(default=0, verbose_name='Bandejas')),
                ('bins', models.PositiveIntegerField(default=0, verbose_name='Bins')),
                ('collera', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='producciones', to='core.collera')),
                ('cuartel', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='producciones', to='core.cuartel')),
                ('jornada', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='producciones', to='core.jornada')),
                ('trabajador', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='producciones', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Producción',
                'verbose_name_plural': 'Producciones',
            },
        ),
        migrations.CreateModel(
            name='Observacion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('texto', models.TextField(verbose_name='Observación')),
                ('fecha_creacion', models.DateTimeField(auto_now_add=True)),
                ('creado_por', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='observaciones_creadas', to=settings.AUTH_USER_MODEL)),
                ('jornada', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='observaciones', to='core.jornada')),
            ],
            options={
                'verbose_name': 'Observación',
                'verbose_name_plural': 'Observaciones',
                'ordering': ['-fecha_creacion'],
            },
        ),
        migrations.CreateModel(
            name='ControlCalidad',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('calidad', models.CharField(choices=[('EXPORTACION', 'Exportación'), ('NACIONAL', 'Nacional / Mercado Interno'), ('DESCARTE', 'Descarte')], max_length=20, verbose_name='Clasificación de calidad')),
                ('kilos', models.DecimalField(decimal_places=2, max_digits=10, verbose_name='Kilos en esta categoría')),
                ('kilos_perdidos', models.DecimalField(decimal_places=2, default=0, max_digits=10, verbose_name='Kilos perdidos / merma')),
                ('motivo_perdida', models.TextField(blank=True, null=True, verbose_name='Motivo de la pérdida')),
                ('cuartel', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='controles_calidad', to='core.cuartel')),
                ('jornada', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='controles_calidad', to='core.jornada')),
            ],
            options={
                'verbose_name': 'Control de Calidad',
                'verbose_name_plural': 'Controles de Calidad',
            },
        ),
        migrations.CreateModel(
            name='AsignacionLabor',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('collera', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='labores_asignadas', to='core.collera')),
                ('cuartel', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='asignaciones_labor', to='core.cuartel', verbose_name='Cuartel de trabajo')),
                ('jornada', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='asignaciones', to='core.jornada')),
                ('labor', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='asignaciones', to='core.labor')),
                ('trabajador', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='labores_asignadas', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Asignación de Labor',
                'verbose_name_plural': 'Asignaciones de Labores',
            },
        ),
        migrations.CreateModel(
            name='Asistencia',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('estado', models.CharField(choices=[('PRESENTE', 'Presente'), ('AUSENTE', 'Ausente'), ('JUSTIFICADO', 'Ausente Justificado')], default='PRESENTE', max_length=20)),
                ('hora_llegada', models.TimeField(blank=True, null=True, verbose_name='Hora de llegada')),
                ('atraso_minutos', models.PositiveIntegerField(default=0, verbose_name='Minutos de atraso')),
                ('horas_trabajadas', models.DecimalField(decimal_places=1, default=0, max_digits=4, verbose_name='Horas trabajadas')),
                ('jornada', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='asistencias', to='core.jornada')),
                ('trabajador', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='asistencias', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'unique_together': {('jornada', 'trabajador')},
            },
        ),
    ]
