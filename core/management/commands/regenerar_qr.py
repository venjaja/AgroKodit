from django.core.management.base import BaseCommand
from core.models import CodigoQR, Usuario


class Command(BaseCommand):
    help = "Regenera los SVG y payloads de todos los Códigos QR almacenados (manteniendo sus códigos únicos)."

    def handle(self, *args, **options):
        personas = Usuario.objects.filter(
            rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False
        ).select_related('contratista')
        total = 0
        for p in personas:
            CodigoQR.generar_o_actualizar_para(p, regenerar_codigo=False)
            total += 1
        self.stdout.write(self.style.SUCCESS(f"OK: {total} códigos QR regenerados y almacenados correctamente."))
