from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0010_produccion_capachos'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='jornada',
            options={'ordering': ['-fecha', '-id']},
        ),
        migrations.AlterUniqueTogether(
            name='jornada',
            unique_together=set(),
        ),
    ]
