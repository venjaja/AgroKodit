from datetime import date, time, timedelta
from decimal import Decimal
import random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import (
    Usuario, Contrato, Predio, Huerto, Cuartel,
    Temporada, Collera, Cuadrilla, Jornada, Labor,
    Asistencia, Produccion, ControlCalidad, Observacion, CodigoQR,
)


class Command(BaseCommand):
    help = (
        "Carga datos de prueba realistas para Fundo AgroKodit: "
        "3 predios (todos de Fundo AgroKodit), 4 huertos (Cereza, Arándano, Manzana), "
        "6 cuarteles, empleados por rol, 3 contratistas, trabajadores individuales (sin colleras), "
        "contratos vigentes y jornadas con asistencia, horas, kilos y rendimiento coherentes."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--limpiar',
            action='store_true',
            help='Elimina los datos existentes de la app core antes de cargar los datos de prueba.',
        )

    @staticmethod
    def _renombrar_o_crear_predio(nombres_posibles, nombre_final, ubicacion, superficie_ha):
        predio = Predio.objects.filter(nombre__in=nombres_posibles).first()
        if predio:
            predio.nombre = nombre_final
            predio.ubicacion = ubicacion
            predio.superficie_ha = superficie_ha
            predio.save(update_fields=['nombre', 'ubicacion', 'superficie_ha'])
            return predio
        predio, _ = Predio.objects.get_or_create(
            nombre=nombre_final,
            defaults={'ubicacion': ubicacion, 'superficie_ha': superficie_ha},
        )
        return predio

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(2026)

        if options['limpiar']:
            self.stdout.write(self.style.WARNING("Limpiando datos previos de core..."))
            Observacion.objects.all().delete()
            ControlCalidad.objects.all().delete()
            Produccion.objects.all().delete()
            Asistencia.objects.all().delete()
            Jornada.objects.all().delete()
            Cuadrilla.objects.all().delete()
            Collera.objects.all().delete()
            Contrato.objects.all().delete()
            Cuartel.objects.all().delete()
            Huerto.objects.all().delete()
            Predio.objects.all().delete()
            Temporada.objects.all().delete()
            Usuario.objects.all().delete()
        else:
            # Eliminar cualquier dato residual de colleras (operación 100% individual)
            Produccion.objects.filter(collera__isnull=False).delete()
            Produccion.objects.filter(trabajador__isnull=True).delete()
            Collera.objects.all().delete()

        hoy = timezone.now().date()
        inicio_temp = date(hoy.year, 10, 1)
        fin_temp = date(hoy.year + 1, 3, 31)

        # =================================================================
        # 1. CAMPO: 3 Predios (todos pertenecen a Fundo AgroKodit),
        #    4 Huertos (Cereza, Arándano, Manzana) y 6 Cuarteles
        # =================================================================
        p1 = self._renombrar_o_crear_predio(
            nombres_posibles=[
                "Fundo Los Cerezos",
                "Fundo AgroKodit — Predio Los Cerezos",
                "Fundo AgroKodit — Predio Comalle",
            ],
            nombre_final="Fundo AgroKodit — Predio Comalle",
            ubicacion="Curicó, Sector Comalle",
            superficie_ha=Decimal("64.50"),
        )
        p2 = self._renombrar_o_crear_predio(
            nombres_posibles=[
                "Fundo Santa Elena",
                "Fundo AgroKodit — Predio Santa Elena",
                "Fundo AgroKodit — Predio Radal",
            ],
            nombre_final="Fundo AgroKodit — Predio Radal",
            ubicacion="Molina, Camino a Radal Km 8",
            superficie_ha=Decimal("48.20"),
        )
        p3 = self._renombrar_o_crear_predio(
            nombres_posibles=[
                "Fundo AgroKodit — Predio San Clemente",
            ],
            nombre_final="Fundo AgroKodit — Predio San Clemente",
            ubicacion="San Clemente, Ruta CH-115 Km 14",
            superficie_ha=Decimal("72.00"),
        )

        # Huertos existentes en Predios 1 y 2 (Cereza)
        h1, _ = Huerto.objects.get_or_create(
            predio=p1,
            nombre="Huerto Norte",
            defaults={"tipo_fruta": "Cereza", "superficie_ha": Decimal("32.00")},
        )
        h2, _ = Huerto.objects.get_or_create(
            predio=p2,
            nombre="Huerto El Valle",
            defaults={"tipo_fruta": "Cereza", "superficie_ha": Decimal("26.50")},
        )

        # 2 Huertos nuevos en Predio 3 con fruta distinta a cerezas (Arándano y Manzana)
        h3, _ = Huerto.objects.get_or_create(
            predio=p3,
            nombre="Huerto Los Arándanos",
            defaults={"tipo_fruta": "Arándano", "superficie_ha": Decimal("34.00")},
        )
        h4, _ = Huerto.objects.get_or_create(
            predio=p3,
            nombre="Huerto Las Manzanas",
            defaults={"tipo_fruta": "Manzana", "superficie_ha": Decimal("38.00")},
        )

        # Cuarteles existentes en Predios 1 y 2
        c1, _ = Cuartel.objects.get_or_create(
            huerto=h1,
            nombre="Cuartel Lapins A1",
            defaults={"variedad_fruta": "Lapins", "superficie_ha": Decimal("16.00")},
        )
        c2, _ = Cuartel.objects.get_or_create(
            huerto=h2,
            nombre="Cuartel Santina B1",
            defaults={"variedad_fruta": "Santina", "superficie_ha": Decimal("14.25")},
        )

        # 4 Cuarteles nuevos en Predio 3 (2 en Arándano + 2 en Manzana)
        c3, _ = Cuartel.objects.get_or_create(
            huerto=h3,
            nombre="Cuartel Duke C1",
            defaults={"variedad_fruta": "Duke", "superficie_ha": Decimal("17.50")},
        )
        c4, _ = Cuartel.objects.get_or_create(
            huerto=h3,
            nombre="Cuartel Legacy C2",
            defaults={"variedad_fruta": "Legacy", "superficie_ha": Decimal("16.50")},
        )
        c5, _ = Cuartel.objects.get_or_create(
            huerto=h4,
            nombre="Cuartel Royal Gala D1",
            defaults={"variedad_fruta": "Royal Gala", "superficie_ha": Decimal("20.00")},
        )
        c6, _ = Cuartel.objects.get_or_create(
            huerto=h4,
            nombre="Cuartel Fuji D2",
            defaults={"variedad_fruta": "Fuji", "superficie_ha": Decimal("18.00")},
        )

        # Temporada activa (renombra si ya existía como Cerezas)
        temporada = Temporada.objects.filter(
            nombre__in=["Temporada Agrícola 2026-2027", "Temporada Cerezas 2026-2027"]
        ).first()
        if temporada:
            temporada.nombre = "Temporada Agrícola 2026-2027"
            temporada.activa = True
            temporada.save(update_fields=["nombre", "activa"])
        else:
            temporada = Temporada.objects.create(
                nombre="Temporada Agrícola 2026-2027",
                fecha_inicio=inicio_temp,
                fecha_fin=fin_temp,
                activa=True,
            )

        # Labores operativas: todas editables/eliminables y con soporte de cuartel
        labores_base = [
            ("Planillero", "Registro y control de planillas de cosecha, bandejas y asistencia en terreno."),
            ("Aplicación de líquido", "Aplicación fitosanitaria y foliar en cuarteles programados."),
            ("Mantenimiento de cuarteles", "Desmalezado, reparación de estructuras y limpieza de hileras."),
            ("Riego", "Control de válvulas, presión y turnos de riego tecnificado por cuartel."),
        ]
        for nom_l, desc_l in labores_base:
            Labor.objects.update_or_create(
                nombre=nom_l,
                defaults={"descripcion": desc_l, "es_fija": False, "requiere_cuartel": True},
            )
        Labor.objects.all().update(es_fija=False, requiere_cuartel=True)

        # =================================================================
        # 2. EMPLEADOS CUBRIENDO TODOS LOS ROLES RRHH Y CAMPO (clave 'Agro2026!')
        # =================================================================
        password_demo = "Agro2026!"
        empleados_data = [
            ("11.111.111-1", "Benjamín", "Araya", "admin@agrokodit.cl", "+56991000001", "ADMIN", True, True, "INDEFINIDO"),
            # RRHH: Gerente, Jefe y Empleado
            ("15.200.101-2", "Camila", "Rojas", "camila.rojas@agrokodit.cl", "+56991000002", "GERENTE_RRHH", False, False, "INDEFINIDO"),
            ("16.300.202-3", "Diego", "Morales", "diego.morales@agrokodit.cl", "+56991000003", "JEFE_RRHH", False, False, "INDEFINIDO"),
            ("17.400.303-4", "Valentina", "Pino", "valentina.pino@agrokodit.cl", "+56991000004", "EMPLEADO_RRHH", False, False, "PLAZO_FIJO"),
            # Campo: Gerente, 3 Jefes de Campo (1 por cada cuadrilla), 3 Empleados de Campo
            ("14.500.404-5", "Roberto", "Valenzuela", "roberto.valenzuela@agrokodit.cl", "+56991000005", "GERENTE_CAMPO", False, False, "INDEFINIDO"),
            ("14.600.505-6", "Patricia", "Sepúlveda", "patricia.sepulveda@agrokodit.cl", "+56991000006", "JEFE_CAMPO", False, False, "INDEFINIDO"),
            ("15.700.606-7", "Mauricio", "Garrido", "mauricio.garrido@agrokodit.cl", "+56991000007", "JEFE_CAMPO", False, False, "PLAZO_FIJO"),
            ("15.800.650-8", "Rodrigo", "Contreras", "rodrigo.contreras@agrokodit.cl", "+56991000011", "JEFE_CAMPO", False, False, "INDEFINIDO"),
            ("16.800.707-8", "Cristian", "Vega", "cristian.vega@agrokodit.cl", "+56991000008", "EMPLEADO_CAMPO", False, False, "PLAZO_FIJO"),
            ("16.900.808-9", "Daniela", "Olivares", "daniela.olivares@agrokodit.cl", "+56991000009", "EMPLEADO_CAMPO", False, False, "PLAZO_FIJO"),
            ("17.100.909-K", "Felipe", "Núñez", "felipe.nunez@agrokodit.cl", "+56991000010", "EMPLEADO_CAMPO", False, False, "PLAZO_FIJO"),
        ]

        jefes = []
        admin_user = None
        for rut, fn, ln, email, tel, rol, staff, superu, tipo_c in empleados_data:
            user, created = Usuario.objects.update_or_create(
                rut=rut,
                defaults={
                    "first_name": fn,
                    "last_name": ln,
                    "email": email,
                    "telefono": tel,
                    "rol": rol,
                    "is_staff": staff,
                    "is_superuser": superu,
                },
            )
            if created or not user.has_usable_password():
                user.set_password(password_demo)
                user.debe_cambiar_password = True
                user.save()
            Contrato.objects.get_or_create(
                usuario=user,
                defaults={
                    "tipo_contrato": tipo_c,
                    "fecha_inicio": date(hoy.year, 3, 1),
                    "fecha_termino": None if tipo_c == "INDEFINIDO" else fin_temp,
                    "estado": "VIGENTE",
                    "observaciones": f"Contrato {tipo_c.lower().replace('_', ' ')} ({rol}).",
                },
            )
            if rol == "ADMIN":
                admin_user = user
            elif rol == "JEFE_CAMPO":
                jefes.append(user)

        # =================================================================
        # 3. 3 CONTRATISTAS (sin correo ni contraseña, con contrato)
        #    y entre 10 y 15 TRABAJADORES individuales por contratista
        # =================================================================
        contratistas_data = [
            ("13.200.100-1", "Carlos", "Fuentes", "+56982001001", 12),
            ("13.200.200-2", "Marcela", "Bravo", "+56982002002", 14),
            ("13.200.300-3", "Hernán", "Tapia", "+56982003003", 10),
        ]

        nombres_pool = [
            "José", "Luis", "Pedro", "María", "Ana", "Rosa", "Jorge", "Miguel",
            "Elena", "Sofía", "Andrés", "Claudio", "Isabel", "Francisco", "Daniela",
            "Héctor", "Carmen", "Víctor", "Lucía", "Cristian", "Paola", "Sergio",
            "Fernanda", "Eduardo", "Mónica", "Raúl", "Lorena", "Patricio", "Gloria",
            "Esteban", "Carolina", "Manuel", "Verónica", "Oscar", "Alicia", "Gabriel",
        ]
        apellidos_pool = [
            "González", "Muñoz", "Díaz", "Pérez", "Soto", "Contreras", "Silva", "Martínez",
            "Espinoza", "Reyes", "Torres", "Araya", "Flores", "Castillo", "Vargas", "Herrera",
            "Navarro", "Medina", "Castro", "Jara", "Riquelme", "Alarcón", "Cortés", "Poblete",
        ]

        contratistas_objs = []
        trabajadores_por_contratista = {}
        idx_nombre = 0
        rut_base = 18100100

        for idx_c, (rut_c, fn_c, ln_c, tel_c, cant_trab) in enumerate(contratistas_data, start=1):
            contratista, created = Usuario.objects.get_or_create(
                rut=rut_c,
                defaults={
                    "first_name": fn_c,
                    "last_name": ln_c,
                    "email": None,
                    "telefono": tel_c,
                    "rol": "CONTRATISTA",
                },
            )
            if created:
                contratista.set_unusable_password()
                contratista.save()

            Contrato.objects.get_or_create(
                usuario=contratista,
                defaults={
                    "tipo_contrato": "PRESTACION_SERVICIOS",
                    "fecha_inicio": inicio_temp,
                    "fecha_termino": fin_temp,
                    "estado": "VIGENTE",
                    "observaciones": f"Servicio de cuadrilla externa ({cant_trab} trabajadores).",
                },
            )
            contratistas_objs.append(contratista)
            grupo = []

            for i in range(cant_trab):
                rut_num = rut_base + idx_c * 1000 + i + 1
                dv = str((rut_num % 9) + 1)
                rut_str = f"{rut_num // 1000000}.{(rut_num // 1000) % 1000:03d}.{rut_num % 1000:03d}-{dv}"
                fn_t = nombres_pool[idx_nombre % len(nombres_pool)]
                ln_t = apellidos_pool[(idx_nombre * 3 + idx_c) % len(apellidos_pool)]
                idx_nombre += 1

                trab, created_t = Usuario.objects.get_or_create(
                    rut=rut_str,
                    defaults={
                        "first_name": fn_t,
                        "last_name": ln_t,
                        "email": None,
                        "telefono": f"+5697{idx_c}{i:06d}",
                        "rol": "TRABAJADOR",
                        "contratista": contratista,
                    },
                )
                if created_t:
                    trab.set_unusable_password()
                    trab.save()
                elif trab.contratista_id != contratista.id:
                    trab.contratista = contratista
                    trab.save(update_fields=["contratista"])

                Contrato.objects.get_or_create(
                    usuario=trab,
                    defaults={
                        "tipo_contrato": "POR_FAENA",
                        "fecha_inicio": inicio_temp + timedelta(days=5),
                        "fecha_termino": fin_temp,
                        "estado": "VIGENTE",
                        "observaciones": f"Contrato por faena vía contratista {contratista.get_full_name()}.",
                    },
                )
                grupo.append(trab)

            trabajadores_por_contratista[contratista.id] = grupo

        # =================================================================
        # 4. 3 CUADRILLAS CON TRABAJADORES INDIVIDUALES (SIN COLLERAS)
        # =================================================================
        cuadrillas = []
        for idx_c, contratista in enumerate(contratistas_objs):
            jefe = jefes[idx_c % len(jefes)]
            cuadrilla, _ = Cuadrilla.objects.update_or_create(
                nombre=f"Cuadrilla {contratista.last_name}",
                defaults={"jefe_cuadrilla": jefe},
            )
            grupo = trabajadores_por_contratista[contratista.id]
            cuadrilla.trabajadores.set(grupo)
            cuadrilla.colleras.clear()
            cuadrillas.append(cuadrilla)

        # =================================================================
        # 5. JORNADAS INDIVIDUALES (Cereza, Arándano y Manzana)
        #    Con relación coherente de horas, rendimiento (kg/hr), kilos,
        #    bandejas, bins y control de calidad.
        # =================================================================
        # Parámetros realistas por tipo de fruta:
        # (kg_hr_min, kg_hr_max, kg_por_bandeja, kg_por_bin)
        perfil_fruta = {
            "Cereza": (8.5, 13.5, Decimal("5.0"), Decimal("300.0")),
            "Arándano": (4.0, 6.8, Decimal("2.5"), Decimal("180.0")),
            "Manzana": (28.0, 44.0, Decimal("15.0"), Decimal("320.0")),
        }

        jornadas_plan = [
            (hoy - timedelta(days=4), cuadrillas[0], c1, "TERMINADA"),
            (hoy - timedelta(days=3), cuadrillas[1], c3, "TERMINADA"),
            (hoy - timedelta(days=2), cuadrillas[2], c5, "TERMINADA"),
            (hoy - timedelta(days=1), cuadrillas[0], c2, "TERMINADA"),
            (hoy, cuadrillas[1], c4, "INICIADA"),
            (hoy, cuadrillas[2], c6, "INICIADA"),
        ]

        # Limpiar jornadas obsoletas de corridas anteriores para evitar duplicados viejos
        fechas_cuadrillas_plan = {(f, c.id) for f, c, _, _ in jornadas_plan}
        for j_vieja in Jornada.objects.all():
            if (j_vieja.fecha, j_vieja.cuadrilla_id) not in fechas_cuadrillas_plan:
                j_vieja.delete()

        for idx_j, (fecha_j, cuad, cuartel_j, estado_j) in enumerate(jornadas_plan, start=1):
            jornada, _ = Jornada.objects.update_or_create(
                fecha=fecha_j,
                cuadrilla=cuad,
                defaults={
                    "temporada": temporada,
                    "cuartel": cuartel_j,
                    "estado": estado_j,
                    "validada_por": cuad.jefe_cuadrilla if estado_j == "TERMINADA" else None,
                    "fecha_validacion": timezone.now() if estado_j == "TERMINADA" else None,
                },
            )

            trabajadores_j = list(cuad.trabajadores.order_by("first_name", "last_name"))
            fruta = cuartel_j.huerto.tipo_fruta
            r_min, r_max, kg_bandeja, kg_bin = perfil_fruta.get(
                fruta, (8.0, 12.0, Decimal("5.0"), Decimal("300.0"))
            )

            # Regenerar asistencia y producción de esta jornada para consistencia matemática exacta
            jornada.producciones.all().delete()
            total_kilos_jornada = Decimal("0.00")

            for t_idx, trab in enumerate(trabajadores_j):
                if t_idx == len(trabajadores_j) - 1 and idx_j % 2 == 0:
                    est = "AUSENTE"
                    h_lleg = None
                    h_sal = None
                    atraso = 0
                    hrs = Decimal("0.0")
                elif t_idx % 6 == 0:
                    est = "PRESENTE"
                    h_lleg = time(7, 45)
                    h_sal = time(16, 15) if estado_j == "TERMINADA" else None
                    atraso = 15
                    hrs = Decimal("7.5") if estado_j == "TERMINADA" else Decimal("4.0")
                elif t_idx % 4 == 0:
                    est = "PRESENTE"
                    h_lleg = time(7, 30)
                    h_sal = time(17, 0) if estado_j == "TERMINADA" else None
                    atraso = 0
                    hrs = Decimal("8.5") if estado_j == "TERMINADA" else Decimal("4.5")
                else:
                    est = "PRESENTE"
                    h_lleg = time(7, 30)
                    h_sal = time(16, 30) if estado_j == "TERMINADA" else None
                    atraso = 0
                    hrs = Decimal("8.0") if estado_j == "TERMINADA" else Decimal("4.0")

                Asistencia.objects.update_or_create(
                    jornada=jornada,
                    trabajador=trab,
                    defaults={
                        "estado": est,
                        "hora_llegada": h_lleg,
                        "hora_salida": h_sal,
                        "atraso_minutos": atraso,
                        "horas_trabajadas": hrs,
                    },
                )

                if est == "PRESENTE" and hrs > 0:
                    # Cosecha en capachos estándar de 4,5 kg por trabajador
                    factor_persona = 0.85 + ((trab.id % 5) * 0.08)
                    rend_objetivo = rng.uniform(r_min, r_max) * factor_persona
                    kilos_aprox = float(hrs) * rend_objetivo
                    capachos_val = max(1, int(round(kilos_aprox / 4.5)))
                    kilos_val = (Decimal(capachos_val) * Produccion.PESO_CAPACHO_KG).quantize(Decimal("0.01"))
                    bandejas_val = capachos_val
                    bins_val = int(kilos_val // kg_bin)

                    Produccion.objects.create(
                        jornada=jornada,
                        trabajador=trab,
                        collera=None,
                        cuartel=cuartel_j,
                        capachos=capachos_val,
                        kilos=kilos_val,
                        bandejas=bandejas_val,
                        bins=bins_val,
                    )
                    total_kilos_jornada += kilos_val

            # Control de calidad proporcional al total cosechado en la jornada
            jornada.controles_calidad.all().delete()
            pct_merma = Decimal(str(round(rng.uniform(0.025, 0.05), 4)))
            kilos_perdidos = (total_kilos_jornada * pct_merma).quantize(Decimal("0.01"))
            kilos_export = max(Decimal("0.00"), total_kilos_jornada - kilos_perdidos)
            ControlCalidad.objects.create(
                jornada=jornada,
                cuartel=cuartel_j,
                calidad="EXPORTACION",
                kilos=kilos_export,
                kilos_perdidos=kilos_perdidos,
                motivo_perdida=f"Merma menor de {fruta.lower()} por roce en cosecha.",
            )

            jornada.observaciones.all().delete()
            Observacion.objects.create(
                jornada=jornada,
                texto=(
                    f"Jornada #{idx_j} en {cuartel_j.nombre} ({fruta} - {cuartel_j.variedad_fruta}) "
                    f"realizada con cosecha individual. Total acumulado: {total_kilos_jornada} kg."
                ),
                creado_por=cuad.jefe_cuadrilla or admin_user,
            )

        # Garantizar que cualquier usuario preexistente en BD también tenga contrato vigente
        for u_sin_c in Usuario.objects.filter(contratos__isnull=True):
            tipo_default = (
                "INDEFINIDO" if u_sin_c.es_empleado
                else ("PRESTACION_SERVICIOS" if u_sin_c.rol == "CONTRATISTA" else "POR_FAENA")
            )
            Contrato.objects.create(
                usuario=u_sin_c,
                tipo_contrato=tipo_default,
                fecha_inicio=inicio_temp,
                fecha_termino=None if tipo_default == "INDEFINIDO" else fin_temp,
                estado="VIGENTE",
                observaciones="Contrato asignado automáticamente.",
            )

        # Generar y almacenar códigos QR para todos los trabajadores y contratistas
        for persona_qr in Usuario.objects.filter(rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False).select_related('contratista'):
            CodigoQR.generar_o_actualizar_para(persona_qr, generado_por=admin_user, regenerar_codigo=False)

        # =================================================================
        # RESUMEN FINAL
        # =================================================================
        total_trabs = Usuario.objects.filter(rol="TRABAJADOR").count()
        self.stdout.write(self.style.SUCCESS("\n=== DATOS DE PRUEBA FUNDO AGROKODIT CARGADOS CON ÉXITO ==="))
        self.stdout.write(f"  Campo:        {Predio.objects.count()} Predios | {Huerto.objects.count()} Huertos | {Cuartel.objects.count()} Cuarteles")
        self.stdout.write(f"  Temporadas:   {Temporada.objects.count()} (activa: {temporada.nombre})")
        self.stdout.write(f"  Empleados:    {Usuario.objects.filter(rol__in=Usuario.ROLES_EMPLEADO).count()} (Admin, RRHH y Campo)")
        self.stdout.write(f"  Contratistas: {Usuario.objects.filter(rol='CONTRATISTA').count()}")
        self.stdout.write(f"  Trabajadores: {total_trabs} (12 + 14 + 10 individuales, 0 colleras)")
        self.stdout.write(f"  Contratos:    {Contrato.objects.count()} (todos los usuarios tienen contrato vigente)")
        self.stdout.write(f"  Jornadas:     {Jornada.objects.count()} (Cereza, Arándano y Manzana — solo cosecha individual)")
        self.stdout.write(f"  Producciones: {Produccion.objects.count()} registros individuales | Colleras: {Collera.objects.count()}")
        self.stdout.write("\n  Credenciales de acceso rápido (todos los roles):")
        self.stdout.write(f"   - Admin:            RUT 11.111.111-1  | Clave: {password_demo}")
        self.stdout.write(f"   - Gerente RRHH:     RUT 15.200.101-2  | Clave: {password_demo}")
        self.stdout.write(f"   - Jefe RRHH:        RUT 16.300.202-3  | Clave: {password_demo}")
        self.stdout.write(f"   - Empleado RRHH:    RUT 17.400.303-4  | Clave: {password_demo}")
        self.stdout.write(f"   - Gerente Campo:    RUT 14.500.404-5  | Clave: {password_demo}")
        self.stdout.write(f"   - Jefe Campo:       RUT 14.600.505-6  | Clave: {password_demo}")
        self.stdout.write(f"   - Empleado Campo:   RUT 16.800.707-8  | Clave: {password_demo}")
        self.stdout.write("   - Contratista 1:    RUT 13.200.100-1  | (sin contraseña, solo RUT — 12 trabajadores)")
        self.stdout.write("   - Contratista 2:    RUT 13.200.200-2  | (sin contraseña, solo RUT — 14 trabajadores)")
        self.stdout.write("   - Contratista 3:    RUT 13.200.300-3  | (sin contraseña, solo RUT — 10 trabajadores)")
        primer_trab = Usuario.objects.filter(rol="TRABAJADOR").first()
        if primer_trab:
            self.stdout.write(f"   - Trabajador ej.:   RUT {primer_trab.rut} | (sin contraseña, solo RUT)")
