from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0008_usuario_debe_cambiar_password'),
    ]

    operations = [
        migrations.CreateModel(
            name='CodigoQR',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('codigo', models.CharField(max_length=64, unique=True, verbose_name='Código único QR')),
                ('payload_json', models.TextField(verbose_name='Datos codificados (JSON)')),
                ('svg_qr', models.TextField(verbose_name='Imagen QR vectorial (SVG)')),
                ('activo', models.BooleanField(default=True, verbose_name='Activo')),
                ('fecha_generacion', models.DateTimeField(auto_now_add=True, verbose_name='Fecha de generación')),
                ('fecha_actualizacion', models.DateTimeField(auto_now=True, verbose_name='Última actualización')),
                ('generado_por', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='codigos_qr_generados',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Generado por',
                )),
                ('usuario', models.OneToOneField(
                    limit_choices_to={'rol__in': ['TRABAJADOR', 'CONTRATISTA']},
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='codigo_qr',
                    to=settings.AUTH_USER_MODEL,
                    verbose_name='Trabajador o Contratista',
                )),
            ],
            options={
                'verbose_name': 'Código QR',
                'verbose_name_plural': 'Códigos QR',
                'ordering': ['usuario__rol', 'usuario__last_name', 'usuario__first_name'],
            },
        ),
    ]
