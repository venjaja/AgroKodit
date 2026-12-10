from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0011_alter_jornada_unique_together'),
    ]

    operations = [
        migrations.AddField(
            model_name='produccion',
            name='registrado_por',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='producciones_registradas',
                to=settings.AUTH_USER_MODEL,
                verbose_name='Registrado / Escaneado por',
            ),
        ),
    ]
