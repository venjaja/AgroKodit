from decimal import Decimal
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.utils import timezone


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, rut, password=None, **extra_fields):
        if not rut:
            raise ValueError("El RUT es obligatorio.")
        rut = rut.strip().upper()
        email = extra_fields.get('email')
        if email:
            extra_fields['email'] = self.normalize_email(email)
        extra_fields.setdefault('rol', 'TRABAJADOR')
        user = self.model(rut=rut, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, rut, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('rol', 'ADMIN')
        if not password:
            raise ValueError("El superusuario debe tener contraseña.")
        return self.create_user(rut, password, **extra_fields)


class Usuario(AbstractUser):
    ROLES = (
        ('ADMIN', 'Administrador'),
        ('GERENTE_RRHH', 'Gerente RRHH'),
        ('JEFE_RRHH', 'Jefe RRHH'),
        ('EMPLEADO_RRHH', 'Empleado RRHH'),
        ('GERENTE_CAMPO', 'Gerente Campo'),
        ('JEFE_CAMPO', 'Jefe Campo'),
        ('EMPLEADO_CAMPO', 'Empleado Campo'),
        ('CONTRATISTA', 'Contratista'),
        ('TRABAJADOR', 'Trabajador'),
    )
    ROLES_EMPLEADO = (
        'ADMIN',
        'GERENTE_RRHH', 'JEFE_RRHH', 'EMPLEADO_RRHH',
        'GERENTE_CAMPO', 'JEFE_CAMPO', 'EMPLEADO_CAMPO',
    )
    ROLES_RRHH = ('GERENTE_RRHH', 'JEFE_RRHH', 'EMPLEADO_RRHH')
    ROLES_CAMPO = ('GERENTE_CAMPO', 'JEFE_CAMPO', 'EMPLEADO_CAMPO')
    ROLES_GERENTES = ('ADMIN', 'GERENTE_RRHH', 'GERENTE_CAMPO')
    ROLES_REPORTES = ('ADMIN', 'GERENTE_RRHH', 'JEFE_RRHH', 'GERENTE_CAMPO', 'JEFE_CAMPO')
    ROLES_TRABAJADOR = ('TRABAJADOR', 'CONTRATISTA')

    username = None
    rut = models.CharField(max_length=12, unique=True, verbose_name="RUT")
    email = models.EmailField(blank=True, null=True, verbose_name="Correo electrónico")
    telefono = models.CharField(max_length=15, blank=True, null=True)
    rol = models.CharField(max_length=20, choices=ROLES, default='TRABAJADOR')
    contratista = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='trabajadores_a_cargo',
        limit_choices_to={'rol': 'CONTRATISTA'},
        verbose_name="Contratista",
    )
    debe_cambiar_password = models.BooleanField(
        default=False,
        verbose_name="Debe cambiar contraseña",
        help_text="Si está activo, el empleado deberá establecer una contraseña personal al ingresar.",
    )
    token_version = models.PositiveIntegerField(
        default=1,
        verbose_name="Versión de token API",
        help_text="Se incrementa al cambiar contraseña, cambiar rol o cerrar sesión para revocar tokens móviles previos.",
    )

    USERNAME_FIELD = 'rut'
    REQUIRED_FIELDS = ['first_name', 'last_name', 'email']

    objects = UsuarioManager()

    groups = models.ManyToManyField(
        'auth.Group',
        related_name='usuario_set',
        blank=True,
        help_text='Los grupos a los que pertenece este usuario.',
        verbose_name='grupos',
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        related_name='usuario_set_permissions',
        blank=True,
        help_text='Permisos específicos para este usuario.',
        verbose_name='permisos de usuario',
    )

    @property
    def es_empleado(self):
        return self.is_superuser or self.rol in self.ROLES_EMPLEADO

    @property
    def requiere_password(self):
        return self.es_empleado

    @property
    def es_solo_lectura(self):
        return not self.es_empleado

    @property
    def puede_ver_dashboard(self):
        return self.is_superuser or self.rol in self.ROLES_GERENTES

    @property
    def puede_ver_reportes(self):
        return self.is_superuser or self.rol in self.ROLES_REPORTES

    def clean(self):
        super().clean()
        if self.rut:
            self.rut = self.rut.strip().upper()
        if self.es_empleado and not self.email:
            raise ValidationError({'email': 'El correo electrónico es obligatorio para empleados.'})
        if self.contratista_id:
            if self.rol != 'TRABAJADOR':
                raise ValidationError({'contratista': 'Solo los usuarios con rol Trabajador pueden vincularse a un contratista.'})
            if self.pk and self.contratista_id == self.pk:
                raise ValidationError({'contratista': 'Un usuario no puede ser su propio contratista.'})
            if self.contratista.rol != 'CONTRATISTA':
                raise ValidationError({'contratista': 'La persona seleccionada debe tener rol Contratista.'})

    def save(self, *args, **kwargs):
        if self.rut:
            self.rut = self.rut.strip().upper()
        if not self.es_empleado and not self.password:
            self.set_unusable_password()
        super().save(*args, **kwargs)

    def __str__(self):
        nombre_completo = self.get_full_name().strip()
        identificador = nombre_completo if nombre_completo else self.rut
        return f"{identificador} ({self.get_rol_display()})"


class Predio(models.Model):
    nombre = models.CharField(max_length=100)
    ubicacion = models.CharField(max_length=200)
    superficie_ha = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Superficie (Ha)")

    def __str__(self):
        return self.nombre


class Huerto(models.Model):
    predio = models.ForeignKey(Predio, on_delete=models.CASCADE, related_name='huertos')
    nombre = models.CharField(max_length=100)
    tipo_fruta = models.CharField(max_length=100)
    superficie_ha = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.nombre} ({self.predio.nombre})"


class Cuartel(models.Model):
    huerto = models.ForeignKey(Huerto, on_delete=models.CASCADE, related_name='cuarteles')
    nombre = models.CharField(max_length=100)
    variedad_fruta = models.CharField(max_length=100)
    superficie_ha = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.nombre} - {self.huerto.nombre}"


class Collera(models.Model):
    nombre = models.CharField(max_length=50)
    trabajador_1 = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='collera_t1')
    trabajador_2 = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='collera_t2')

    def clean(self):
        super().clean()
        if self.trabajador_1_id and self.trabajador_2_id and self.trabajador_1 == self.trabajador_2:
            raise ValidationError("Una collera debe estar conformada por dos trabajadores distintos.")

    def __str__(self):
        t1 = self.trabajador_1.first_name or self.trabajador_1.rut
        t2 = self.trabajador_2.first_name or self.trabajador_2.rut
        return f"{self.nombre}: {t1} y {t2}"


class Cuadrilla(models.Model):
    nombre = models.CharField(max_length=100)
    jefe_cuadrilla = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='cuadrillas_a_cargo')
    trabajadores = models.ManyToManyField(
        Usuario,
        blank=True,
        related_name='cuadrillas_asignadas',
        limit_choices_to={'rol': 'TRABAJADOR'},
    )
    colleras = models.ManyToManyField(Collera, blank=True)

    def __str__(self):
        jefe = self.jefe_cuadrilla.get_full_name().strip() or self.jefe_cuadrilla.rut
        nombre = self.nombre if self.nombre.lower().startswith('cuadrilla') else f"Cuadrilla {self.nombre}"
        return f"{nombre} (Jefe: {jefe})"


# =====================================================================
# NUEVOS MODELOS - Módulos operativos faltantes
# =====================================================================

class Temporada(models.Model):
    """Temporada de cosecha (ej: Temporada Cerezas 2026-2027)"""
    nombre = models.CharField(max_length=150, verbose_name="Nombre de la temporada")
    fecha_inicio = models.DateField(verbose_name="Fecha de inicio")
    fecha_fin = models.DateField(verbose_name="Fecha de término")
    activa = models.BooleanField(default=True, verbose_name="¿Temporada activa?")

    def clean(self):
        super().clean()
        if self.fecha_inicio and self.fecha_fin and self.fecha_inicio >= self.fecha_fin:
            raise ValidationError("La fecha de inicio debe ser anterior a la fecha de término.")

    def __str__(self):
        estado = "✅" if self.activa else "⏸️"
        return f"{estado} {self.nombre} ({self.fecha_inicio} a {self.fecha_fin})"

    class Meta:
        ordering = ['-fecha_inicio']


class Labor(models.Model):
    """Tipos de labores agrícolas asignables (todas editables/eliminables y con cuartel opcional/específico)"""
    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(blank=True, null=True, verbose_name="Descripción")
    requiere_cuartel = models.BooleanField(default=True, verbose_name="¿Especificar cuartel?")
    es_fija = models.BooleanField(default=False, verbose_name="Labor fija")

    def __str__(self):
        return self.nombre

    class Meta:
        verbose_name_plural = "Labores"
        ordering = ['-es_fija', 'id']


class AsignacionEmpleadoLabor(models.Model):
    """Asignación directa de un Empleado de Campo a una labor (opcionalmente en un cuartel)"""
    labor = models.ForeignKey(Labor, on_delete=models.CASCADE, related_name='empleados_asignados')
    empleado = models.ForeignKey(
        Usuario,
        on_delete=models.CASCADE,
        related_name='labores_directas',
        limit_choices_to={'rol': 'EMPLEADO_CAMPO'},
    )
    cuartel = models.ForeignKey(
        Cuartel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='asignaciones_empleado_labor',
        verbose_name="Cuartel",
    )
    fecha_asignacion = models.DateTimeField(auto_now_add=True)
    completada = models.BooleanField(default=False, verbose_name="Completada")
    fecha_termino = models.DateTimeField(null=True, blank=True, verbose_name="Fecha de término")

    def __str__(self):
        base = f"{self.empleado.get_full_name() or self.empleado.rut} → {self.labor.nombre}"
        if self.cuartel:
            return f"{base} ({self.cuartel.nombre})"
        return base

    class Meta:
        verbose_name = "Asignación de Empleado a Labor"
        verbose_name_plural = "Asignaciones de Empleados a Labores"
        ordering = ['-fecha_asignacion']


class Jornada(models.Model):
    """Jornada diaria de trabajo de una cuadrilla — inicio y término confirmados con asistencia"""
    ESTADOS = (
        ('PENDIENTE', 'Por iniciar'),
        ('INICIADA', 'Iniciada'),
        ('TERMINADA', 'Terminada'),
    )
    fecha = models.DateField(verbose_name="Fecha de la jornada")
    cuadrilla = models.ForeignKey(Cuadrilla, on_delete=models.CASCADE, related_name='jornadas')
    temporada = models.ForeignKey(Temporada, on_delete=models.CASCADE, related_name='jornadas')
    cuartel = models.ForeignKey(Cuartel, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='jornadas', verbose_name="Cuartel asignado")
    estado = models.CharField(max_length=20, choices=ESTADOS, default='PENDIENTE')
    planillero = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='jornadas_como_planillero',
        limit_choices_to={'rol': 'EMPLEADO_CAMPO'},
        verbose_name="Planillero asignado (Escáner QR)",
    )
    creado_por = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='jornadas_creadas',
        verbose_name="Creada por",
    )
    iniciada_por = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='jornadas_iniciadas',
        verbose_name="Iniciada por",
    )
    validada_por = models.ForeignKey(Usuario, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='jornadas_validadas')
    fecha_validacion = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-fecha', '-id']

    def __str__(self):
        return f"Jornada {self.fecha} - {self.cuadrilla.nombre} ({self.get_estado_display()})"


class Asistencia(models.Model):
    """Registro de asistencia diaria (entrada y salida) por trabajador dentro de una jornada"""
    ESTADOS_ASISTENCIA = (
        ('PRESENTE', 'Presente'),
        ('AUSENTE', 'Ausente'),
        ('JUSTIFICADO', 'Ausente Justificado'),
    )
    jornada = models.ForeignKey(Jornada, on_delete=models.CASCADE, related_name='asistencias')
    trabajador = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='asistencias')
    estado = models.CharField(max_length=20, choices=ESTADOS_ASISTENCIA, default='PRESENTE')
    hora_llegada = models.TimeField(null=True, blank=True, verbose_name="Hora de entrada")
    hora_salida = models.TimeField(null=True, blank=True, verbose_name="Hora de salida")
    atraso_minutos = models.PositiveIntegerField(default=0, verbose_name="Minutos de atraso")
    horas_trabajadas = models.DecimalField(max_digits=4, decimal_places=1, default=0,
                                           verbose_name="Horas trabajadas")

    class Meta:
        unique_together = ('jornada', 'trabajador')

    def __str__(self):
        return f"{self.trabajador.get_full_name() or self.trabajador.rut} - {self.get_estado_display()}"


class AsignacionLabor(models.Model):
    """Asignación de una labor a un trabajador o collera dentro de una jornada"""
    jornada = models.ForeignKey(Jornada, on_delete=models.CASCADE, related_name='asignaciones')
    trabajador = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='labores_asignadas',
                                   null=True, blank=True)
    collera = models.ForeignKey(Collera, on_delete=models.CASCADE, related_name='labores_asignadas',
                                null=True, blank=True)
    labor = models.ForeignKey(Labor, on_delete=models.CASCADE, related_name='asignaciones')
    cuartel = models.ForeignKey(Cuartel, on_delete=models.CASCADE, related_name='asignaciones_labor',
                                verbose_name="Cuartel de trabajo")

    def clean(self):
        super().clean()
        if not self.trabajador and not self.collera:
            raise ValidationError("Debe asignar la labor a un trabajador o a una collera.")

    def __str__(self):
        asignado = self.collera or self.trabajador
        return f"{self.labor.nombre} → {asignado} ({self.cuartel.nombre})"

    class Meta:
        verbose_name = "Asignación de Labor"
        verbose_name_plural = "Asignaciones de Labores"


class Produccion(models.Model):
    """Registro de producción/cosecha individual en capachos de 4,5 kg por jornada"""
    PESO_CAPACHO_KG = Decimal('4.50')

    jornada = models.ForeignKey(Jornada, on_delete=models.CASCADE, related_name='producciones')
    trabajador = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='producciones',
                                   null=True, blank=True)
    collera = models.ForeignKey(Collera, on_delete=models.CASCADE, related_name='producciones',
                                null=True, blank=True)
    cuartel = models.ForeignKey(Cuartel, on_delete=models.CASCADE, related_name='producciones')
    capachos = models.PositiveIntegerField(default=0, verbose_name="Capachos (4,5 kg)")
    kilos = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="Kilos cosechados")
    bandejas = models.PositiveIntegerField(default=0, verbose_name="Bandejas")
    bins = models.PositiveIntegerField(default=0, verbose_name="Bins")
    registrado_por = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='producciones_registradas',
        verbose_name="Registrado / Escaneado por",
    )

    def save(self, *args, **kwargs):
        if self.capachos and self.capachos > 0:
            self.kilos = (Decimal(self.capachos) * self.PESO_CAPACHO_KG).quantize(Decimal('0.01'))
        elif self.kilos and self.kilos > 0 and not self.capachos:
            self.capachos = max(1, int(round(float(self.kilos) / float(self.PESO_CAPACHO_KG))))
            self.kilos = (Decimal(self.capachos) * self.PESO_CAPACHO_KG).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if not self.trabajador and not self.collera:
            raise ValidationError("Debe registrar la producción para un trabajador o una collera.")

    def __str__(self):
        asignado = self.collera or self.trabajador
        return f"{asignado}: {self.kilos} kg - {self.jornada.fecha}"

    class Meta:
        verbose_name = "Producción"
        verbose_name_plural = "Producciones"


class ControlCalidad(models.Model):
    """Control de calidad y registro de pérdida de fruta"""
    CALIDADES = (
        ('EXPORTACION', 'Exportación'),
        ('NACIONAL', 'Nacional / Mercado Interno'),
        ('DESCARTE', 'Descarte'),
    )
    jornada = models.ForeignKey(Jornada, on_delete=models.CASCADE, related_name='controles_calidad')
    cuartel = models.ForeignKey(Cuartel, on_delete=models.CASCADE, related_name='controles_calidad')
    calidad = models.CharField(max_length=20, choices=CALIDADES, verbose_name="Clasificación de calidad")
    kilos = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Kilos en esta categoría")
    kilos_perdidos = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                         verbose_name="Kilos perdidos / merma")
    motivo_perdida = models.TextField(blank=True, null=True, verbose_name="Motivo de la pérdida")

    def __str__(self):
        return f"Calidad {self.get_calidad_display()} - {self.cuartel.nombre} ({self.jornada.fecha})"

    class Meta:
        verbose_name = "Control de Calidad"
        verbose_name_plural = "Controles de Calidad"


class Observacion(models.Model):
    """Observaciones de terreno registradas por el jefe de cuadrilla"""
    jornada = models.ForeignKey(Jornada, on_delete=models.CASCADE, related_name='observaciones')
    texto = models.TextField(verbose_name="Observación")
    creado_por = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='observaciones_creadas')
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Obs. {self.jornada.fecha} - {self.texto[:50]}..."

    class Meta:
        verbose_name = "Observación"
        verbose_name_plural = "Observaciones"
        ordering = ['-fecha_creacion']


class Contrato(models.Model):
    """Contrato laboral o de prestación de servicios vinculado a una persona"""
    TIPOS_CONTRATO = (
        ('INDEFINIDO', 'Indefinido'),
        ('PLAZO_FIJO', 'Plazo Fijo'),
        ('POR_FAENA', 'Por Faena / Temporada'),
        ('PRESTACION_SERVICIOS', 'Prestación de Servicios (Contratista)'),
    )
    ESTADOS = (
        ('VIGENTE', 'Vigente'),
        ('POR_VENCER', 'Por Vencer'),
        ('FINALIZADO', 'Finalizado'),
    )
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='contratos', verbose_name="Persona")
    tipo_contrato = models.CharField(max_length=30, choices=TIPOS_CONTRATO, default='POR_FAENA', verbose_name="Tipo de contrato")
    fecha_inicio = models.DateField(verbose_name="Fecha de inicio")
    fecha_termino = models.DateField(null=True, blank=True, verbose_name="Fecha de término")
    estado = models.CharField(max_length=20, choices=ESTADOS, default='VIGENTE', verbose_name="Estado")
    observaciones = models.TextField(blank=True, null=True, verbose_name="Observaciones")

    def clean(self):
        super().clean()
        if self.fecha_inicio and self.fecha_termino and self.fecha_termino < self.fecha_inicio:
            raise ValidationError({'fecha_termino': 'La fecha de término no puede ser anterior a la fecha de inicio.'})

    def __str__(self):
        return f"{self.usuario} — {self.get_tipo_contrato_display()} ({self.get_estado_display()})"

    class Meta:
        verbose_name = "Contrato"
        verbose_name_plural = "Contratos"
        ordering = ['-fecha_inicio']


class CodigoQR(models.Model):
    """Código QR persistido para identificar a trabajadores y contratistas en cosecha."""
    usuario = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        related_name='codigo_qr',
        limit_choices_to={'rol__in': ['TRABAJADOR', 'CONTRATISTA']},
        verbose_name="Trabajador o Contratista",
    )
    codigo = models.CharField(max_length=64, unique=True, verbose_name="Código único QR")
    payload_json = models.TextField(verbose_name="Datos codificados (JSON)")
    svg_qr = models.TextField(verbose_name="Imagen QR vectorial (SVG)")
    activo = models.BooleanField(default=True, verbose_name="Activo")
    generado_por = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='codigos_qr_generados',
        verbose_name="Generado por",
    )
    fecha_generacion = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de generación")
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name="Última actualización")

    @classmethod
    def generar_o_actualizar_para(cls, usuario, generado_por=None, regenerar_codigo=False):
        from .qr_utils import generar_codigo_unico_qr, construir_payload_qr, generar_svg_qr

        qr_obj = cls.objects.filter(usuario=usuario).first()
        if qr_obj is None:
            codigo = generar_codigo_unico_qr(usuario)
            payload = construir_payload_qr(usuario, codigo)
            svg = generar_svg_qr(payload)
            return cls.objects.create(
                usuario=usuario,
                codigo=codigo,
                payload_json=payload,
                svg_qr=svg,
                activo=True,
                generado_por=generado_por,
            )

        if regenerar_codigo:
            qr_obj.codigo = generar_codigo_unico_qr(usuario)
        qr_obj.payload_json = construir_payload_qr(usuario, qr_obj.codigo)
        qr_obj.svg_qr = generar_svg_qr(qr_obj.payload_json)
        qr_obj.activo = True
        if generado_por is not None:
            qr_obj.generado_por = generado_por
        qr_obj.save()
        return qr_obj

    def __str__(self):
        return f"{self.codigo} — {self.usuario.get_full_name() or self.usuario.rut}"

    class Meta:
        verbose_name = "Código QR"
        verbose_name_plural = "Códigos QR"
        ordering = ['usuario__rol', 'usuario__last_name', 'usuario__first_name']


class EscaneoQR(models.Model):
    """Registro auditable e idempotente de cada escaneo de capacho (4,5 kg)."""
    ORIGENES = (
        ('QR', 'Escaneo QR'),
        ('MANUAL', 'Ingreso Manual'),
    )
    op_id = models.CharField(
        max_length=80,
        unique=True,
        null=True,
        blank=True,
        verbose_name="ID de operación (idempotencia)",
    )
    jornada = models.ForeignKey(
        Jornada,
        on_delete=models.CASCADE,
        related_name='escaneos_qr',
        verbose_name="Jornada",
    )
    trabajador = models.ForeignKey(
        Usuario,
        on_delete=models.CASCADE,
        related_name='escaneos_qr_recibidos',
        verbose_name="Trabajador / Contratista",
    )
    cuartel = models.ForeignKey(
        Cuartel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='escaneos_qr',
        verbose_name="Cuartel",
    )
    codigo_qr = models.ForeignKey(
        CodigoQR,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='escaneos',
        verbose_name="Credencial QR usada",
    )
    registrado_por = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='escaneos_qr_realizados',
        verbose_name="Escaneado por",
    )
    cantidad = models.PositiveIntegerField(default=1, verbose_name="Capachos")
    kilos = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('4.50'), verbose_name="Kilos")
    origen = models.CharField(max_length=15, choices=ORIGENES, default='QR', verbose_name="Origen")
    offline_sync = models.BooleanField(default=False, verbose_name="Sincronizado offline")
    creado_en = models.DateTimeField(auto_now_add=True, verbose_name="Fecha y hora de registro")

    def __str__(self):
        return f"{self.trabajador} +{self.cantidad} cap ({self.origen}) — {self.creado_en:%d/%m %H:%M}"

    class Meta:
        verbose_name = "Escaneo QR"
        verbose_name_plural = "Escaneos QR"
        ordering = ['-creado_en']
