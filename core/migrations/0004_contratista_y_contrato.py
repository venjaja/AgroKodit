# Generated for AgroKODIT - Vinculo Trabajador->Contratista y modelo Contrato

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0003_usuario_rut_auth_y_roles'),
    ]

    operations = [
        migrations.AddField(
            model_name='usuario',
            name='contratista',
            field=models.ForeignKey(
                blank=True,
                limit_choices_to={'rol': 'CONTRATISTA'},
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='trabajadores_a_cargo',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Contratista',
            ),
        ),
        migrations.CreateModel(
            name='Contrato',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tipo_contrato', models.CharField(
                    choices=[
                        ('INDEFINIDO', 'Indefinido'),
                        ('PLAZO_FIJO', 'Plazo Fijo'),
                        ('POR_FAENA', 'Por Faena / Temporada'),
                        ('PRESTACION_SERVICIOS', 'Prestación de Servicios (Contratista)'),
                    ],
                    default='POR_FAENA',
                    max_length=30,
                    verbose_name='Tipo de contrato',
                )),
                ('fecha_inicio', models.DateField(verbose_name='Fecha de inicio')),
                ('fecha_termino', models.DateField(blank=True, null=True, verbose_name='Fecha de término')),
                ('estado', models.CharField(
                    choices=[
                        ('VIGENTE', 'Vigente'),
                        ('POR_VENCER', 'Por Vencer'),
                        ('FINALIZADO', 'Finalizado'),
                    ],
                    default='VIGENTE',
                    max_length=20,
                    verbose_name='Estado',
                )),
                ('observaciones', models.TextField(blank=True, null=True, verbose_name='Observaciones')),
                ('usuario', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='contratos',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Persona',
                )),
            ],
            options={
                'verbose_name': 'Contrato',
                'verbose_name_plural': 'Contratos',
                'ordering': ['-fecha_inicio'],
            },
        ),
    ]
