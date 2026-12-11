from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (
    Usuario, Predio, Huerto, Cuartel, Collera, Cuadrilla,
    Temporada, Labor, Jornada, Asistencia, AsignacionLabor,
    Produccion, ControlCalidad, Observacion, Contrato,
    AsignacionEmpleadoLabor, CodigoQR, EscaneoQR
)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ('rut', 'first_name', 'last_name', 'email', 'rol', 'contratista', 'debe_cambiar_password', 'is_active')
    list_filter = ('rol', 'contratista', 'debe_cambiar_password', 'is_staff', 'is_active')
    search_fields = ('rut', 'first_name', 'last_name', 'email')
    ordering = ('rut',)

    fieldsets = (
        (None, {'fields': ('rut', 'password', 'debe_cambiar_password')}),
        ('Información Personal', {'fields': ('first_name', 'last_name', 'email', 'telefono', 'rol', 'contratista')}),
        ('Permisos', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Fechas importantes', {'fields': ('last_login', 'date_joined')}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('rut', 'first_name', 'last_name', 'email', 'telefono', 'rol', 'contratista', 'password1', 'password2'),
        }),
    )


@admin.register(Predio)
class PredioAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'ubicacion', 'superficie_ha')
    search_fields = ('nombre', 'ubicacion')


@admin.register(Huerto)
class HuertoAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'predio', 'tipo_fruta', 'superficie_ha')
    list_filter = ('tipo_fruta', 'predio')
    search_fields = ('nombre', 'predio__nombre')


@admin.register(Cuartel)
class CuartelAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'huerto', 'variedad_fruta', 'superficie_ha')
    list_filter = ('variedad_fruta', 'huerto')
    search_fields = ('nombre', 'huerto__nombre')


@admin.register(Cuadrilla)
class CuadrillaAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'jefe_cuadrilla')
    search_fields = ('nombre', 'jefe_cuadrilla__rut')
    filter_horizontal = ('trabajadores',)


@admin.register(Temporada)
class TemporadaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'fecha_inicio', 'fecha_fin', 'activa')
    list_filter = ('activa',)


@admin.register(Labor)
class LaborAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'requiere_cuartel', 'es_fija', 'descripcion')
    list_filter = ('requiere_cuartel', 'es_fija')
    search_fields = ('nombre',)


@admin.register(AsignacionEmpleadoLabor)
class AsignacionEmpleadoLaborAdmin(admin.ModelAdmin):
    list_display = ('labor', 'empleado', 'cuartel', 'fecha_asignacion')
    list_filter = ('labor', 'cuartel')
    search_fields = ('empleado__first_name', 'empleado__last_name', 'empleado__rut', 'labor__nombre')


@admin.register(Jornada)
class JornadaAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'cuadrilla', 'temporada', 'cuartel', 'estado', 'planillero', 'creado_por', 'iniciada_por', 'validada_por')
    list_filter = ('estado', 'temporada', 'cuadrilla', 'planillero')
    date_hierarchy = 'fecha'


@admin.register(Asistencia)
class AsistenciaAdmin(admin.ModelAdmin):
    list_display = ('jornada', 'trabajador', 'estado', 'hora_llegada', 'hora_salida', 'atraso_minutos', 'horas_trabajadas')
    list_filter = ('estado',)


@admin.register(AsignacionLabor)
class AsignacionLaborAdmin(admin.ModelAdmin):
    list_display = ('jornada', 'trabajador', 'collera', 'labor', 'cuartel')
    list_filter = ('labor',)


@admin.register(Produccion)
class ProduccionAdmin(admin.ModelAdmin):
    list_display = ('jornada', 'trabajador', 'cuartel', 'capachos', 'kilos', 'registrado_por')
    list_filter = ('cuartel', 'registrado_por')


@admin.register(ControlCalidad)
class ControlCalidadAdmin(admin.ModelAdmin):
    list_display = ('jornada', 'cuartel', 'calidad', 'kilos', 'kilos_perdidos')
    list_filter = ('calidad',)


@admin.register(Observacion)
class ObservacionAdmin(admin.ModelAdmin):
    list_display = ('jornada', 'creado_por', 'fecha_creacion', 'texto')
    list_filter = ('creado_por',)


@admin.register(Contrato)
class ContratoAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'tipo_contrato', 'fecha_inicio', 'fecha_termino', 'estado')
    list_filter = ('tipo_contrato', 'estado', 'usuario__rol')
    search_fields = ('usuario__rut', 'usuario__first_name', 'usuario__last_name')


@admin.register(CodigoQR)
class CodigoQRAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'usuario', 'activo', 'generado_por', 'fecha_generacion', 'fecha_actualizacion')
    list_filter = ('activo', 'usuario__rol')
    search_fields = ('codigo', 'usuario__rut', 'usuario__first_name', 'usuario__last_name')
    readonly_fields = ('fecha_generacion', 'fecha_actualizacion')


@admin.register(EscaneoQR)
class EscaneoQRAdmin(admin.ModelAdmin):
    list_display = ('creado_en', 'jornada', 'trabajador', 'cuartel', 'cantidad', 'kilos', 'origen', 'offline_sync', 'registrado_por')
    list_filter = ('origen', 'offline_sync', 'cuartel')
    search_fields = ('op_id', 'trabajador__rut', 'trabajador__first_name', 'trabajador__last_name', 'registrado_por__rut')
    readonly_fields = ('creado_en',)
