from django.urls import path
from . import views, api_views

urlpatterns = [
    # --- Inicio, Autenticación por RUT y Perfil de Empleado ---
    path('', views.inicio_view, name='inicio'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('mi-perfil/', views.perfil_empleado, name='perfil_empleado'),
    path('cambiar-password/', views.cambiar_password_obligatorio, name='cambiar_password_obligatorio'),
    path('dashboard/', views.dashboard_view, name='dashboard'),

    # --- Paneles por rol ---
    path('jefe-cuadrilla/', views.panel_jefe, name='panel_jefe'),
    path('mi-panel-campo/', views.panel_empleado_campo, name='panel_empleado_campo'),
    path('mi-panel-campo/labor/<int:pk>/terminar/', views.terminar_labor_empleado, name='terminar_labor_empleado'),
    path('mi-perfil-trabajador/', views.panel_trabajador, name='panel_trabajador'),
    path('mi-panel-contratista/', views.panel_contratista, name='panel_contratista'),

    # --- RRHH: Empleados (con correo y contraseña) ---
    path('empleados/', views.lista_empleados, name='lista_empleados'),
    path('empleados/nuevo/', views.crear_empleado, name='crear_empleado'),
    path('empleados/<int:pk>/editar/', views.editar_empleado, name='editar_empleado'),
    path('empleados/<int:pk>/eliminar/', views.eliminar_empleado, name='eliminar_empleado'),

    # --- RRHH: Trabajadores y Contratistas (solo RUT, sin contraseña) ---
    path('trabajadores/', views.lista_trabajadores, name='lista_trabajadores'),
    path('trabajadores/nuevo/', views.crear_trabajador, name='crear_trabajador'),
    path('trabajadores/<int:pk>/editar/', views.editar_trabajador, name='editar_trabajador'),
    path('trabajadores/<int:pk>/eliminar/', views.eliminar_trabajador, name='eliminar_trabajador'),

    # Alias retrocompatibles apuntando a trabajadores
    path('usuarios/', views.lista_trabajadores, name='lista_usuarios'),
    path('usuarios/nuevo/', views.crear_trabajador, name='crear_usuario'),
    path('usuarios/<int:pk>/editar/', views.editar_trabajador, name='editar_usuario'),
    path('usuarios/<int:pk>/eliminar/', views.eliminar_trabajador, name='eliminar_usuario'),

    # --- RRHH: Contratos ---
    path('contratos/', views.lista_contratos, name='lista_contratos'),
    path('contratos/nuevo/', views.crear_contrato, name='crear_contrato'),
    path('contratos/<int:pk>/editar/', views.editar_contrato, name='editar_contrato'),
    path('contratos/<int:pk>/eliminar/', views.eliminar_contrato, name='eliminar_contrato'),

    # --- RRHH: Códigos QR de Trabajadores y Contratistas ---
    path('rrhh/codigos-qr/', views.lista_codigos_qr, name='lista_codigos_qr'),
    path('rrhh/codigos-qr/generar-todos/', views.generar_todos_qr, name='generar_todos_qr'),
    path('rrhh/codigos-qr/imprimir-lote/', views.imprimir_qr_lote, name='imprimir_qr_lote'),
    path('rrhh/codigos-qr/<int:usuario_pk>/generar/', views.generar_qr_usuario, name='generar_qr_usuario'),
    path('rrhh/codigos-qr/<int:usuario_pk>/imprimir/', views.imprimir_qr_usuario, name='imprimir_qr_usuario'),
    path('rrhh/codigos-qr/<int:usuario_pk>/descargar/', views.descargar_qr_svg, name='descargar_qr_svg'),

    # --- Campo (Vista Unificada: Predios, Huertos y Cuarteles) ---
    path('campo/', views.campo_view, name='campo'),

    # --- Infraestructura: Predios ---
    path('predios/', views.lista_predios, name='lista_predios'),
    path('predios/nuevo/', views.crear_predio, name='crear_predio'),
    path('predios/<int:pk>/editar/', views.editar_predio, name='editar_predio'),
    path('predios/<int:pk>/eliminar/', views.eliminar_predio, name='eliminar_predio'),

    # --- Infraestructura: Huertos ---
    path('huertos/', views.lista_huertos, name='lista_huertos'),
    path('huertos/nuevo/', views.crear_huerto, name='crear_huerto'),
    path('huertos/<int:pk>/editar/', views.editar_huerto, name='editar_huerto'),
    path('huertos/<int:pk>/eliminar/', views.eliminar_huerto, name='eliminar_huerto'),

    # --- Infraestructura: Cuarteles ---
    path('cuarteles/', views.lista_cuarteles, name='lista_cuarteles'),
    path('cuarteles/nuevo/', views.crear_cuartel, name='crear_cuartel'),
    path('cuarteles/<int:pk>/editar/', views.editar_cuartel, name='editar_cuartel'),
    path('cuarteles/<int:pk>/eliminar/', views.eliminar_cuartel, name='eliminar_cuartel'),

    # --- Equipos: Colleras y Cuadrillas ---
    path('colleras/', views.lista_colleras, name='lista_colleras'),
    path('colleras/nuevo/', views.crear_collera, name='crear_collera'),
    path('colleras/<int:pk>/editar/', views.editar_collera, name='editar_collera'),
    path('colleras/<int:pk>/eliminar/', views.eliminar_collera, name='eliminar_collera'),

    path('cuadrillas/', views.lista_cuadrillas, name='lista_cuadrillas'),
    path('cuadrillas/nuevo/', views.crear_cuadrilla, name='crear_cuadrilla'),
    path('cuadrillas/<int:pk>/editar/', views.editar_cuadrilla, name='editar_cuadrilla'),
    path('cuadrillas/<int:pk>/eliminar/', views.eliminar_cuadrilla, name='eliminar_cuadrilla'),

    # --- Cosecha: Temporadas y Labores ---
    path('temporadas/', views.lista_temporadas, name='lista_temporadas'),
    path('temporadas/nuevo/', views.crear_temporada, name='crear_temporada'),
    path('temporadas/<int:pk>/editar/', views.editar_temporada, name='editar_temporada'),
    path('labores/', views.lista_labores, name='lista_labores'),
    path('labores/historial/', views.historial_labores, name='historial_labores'),
    path('labores/nuevo/', views.crear_labor, name='crear_labor'),
    path('labores/<int:pk>/asignar/', views.asignar_empleado_labor, name='asignar_empleado_labor'),
    path('labores/asignacion/<int:pk>/quitar/', views.quitar_asignacion_labor, name='quitar_asignacion_labor'),
    path('labores/<int:pk>/eliminar/', views.eliminar_labor, name='eliminar_labor'),

    # --- Cosecha: Jornadas ---
    path('jornadas/', views.lista_jornadas, name='lista_jornadas'),
    path('jornadas/nueva/', views.crear_jornada, name='crear_jornada'),
    path('jornadas/<int:pk>/', views.detalle_jornada, name='detalle_jornada'),
    path('jornadas/<int:pk>/validar/', views.validar_jornada, name='validar_jornada'),

    # --- Operaciones dentro de una Jornada (Inicio / Edición Atrasos / Término con Asistencia) ---
    path('jornadas/<int:jornada_pk>/asistencia/', views.registrar_asistencia, name='registrar_asistencia'),
    path('jornadas/<int:jornada_pk>/asistencia/inicio/', views.asistencia_jornada, {'modo': 'inicio'}, name='iniciar_jornada_asistencia'),
    path('jornadas/<int:jornada_pk>/asistencia/editar/', views.asistencia_jornada, {'modo': 'editar'}, name='editar_jornada_asistencia'),
    path('jornadas/<int:jornada_pk>/asistencia/termino/', views.asistencia_jornada, {'modo': 'termino'}, name='terminar_jornada_asistencia'),
    path('jornadas/<int:jornada_pk>/produccion/', views.registrar_produccion, name='registrar_produccion'),
    path('jornadas/<int:jornada_pk>/capachos/editar/', views.editar_capachos_jornada, name='editar_capachos_jornada'),
    path('jornadas/<int:jornada_pk>/labor/', views.asignar_labor, name='asignar_labor'),
    path('jornadas/<int:jornada_pk>/calidad/', views.registrar_calidad, name='registrar_calidad'),
    path('jornadas/<int:jornada_pk>/observacion/', views.agregar_observacion, name='agregar_observacion'),
    path('observaciones/<int:pk>/eliminar/', views.eliminar_observacion, name='eliminar_observacion'),

    # --- Reportes y Exportación PDF ---
    path('reportes/', views.reportes_vista, name='reportes'),
    path('reportes/produccion/', views.reporte_produccion, name='reporte_produccion'),
    path('reportes/produccion/pdf/', views.reporte_produccion_pdf, name='reporte_produccion_pdf'),
    path('reportes/asistencia/', views.reporte_asistencia, name='reporte_asistencia'),
    path('reportes/asistencia/pdf/', views.reporte_asistencia_pdf, name='reporte_asistencia_pdf'),
    path('reportes/rendimiento/', views.reporte_rendimiento, name='reporte_rendimiento'),
    path('reportes/rendimiento/pdf/', views.reporte_rendimiento_pdf, name='reporte_rendimiento_pdf'),

    # --- API REST Liviana para App Móvil Android ---
    path('api/v1/health/', api_views.api_health, name='api_health'),
    path('api/v1/auth/login/', api_views.api_login, name='api_login'),
    path('api/v1/auth/logout/', api_views.api_logout, name='api_logout'),
    path('api/v1/auth/cambiar-password/', api_views.api_cambiar_password, name='api_cambiar_password'),
    path('api/v1/resumen/', api_views.api_resumen, name='api_resumen'),
    path('api/v1/labores/<int:pk>/terminar/', api_views.api_terminar_labor, name='api_terminar_labor'),
    path('api/v1/jornadas/', api_views.api_jornadas, name='api_jornadas'),
    path('api/v1/jornadas/crear/', api_views.api_crear_jornada, name='api_crear_jornada'),
    path('api/v1/jornadas/<int:jornada_pk>/asistencia/', api_views.api_asistencia_jornada, name='api_asistencia_jornada'),
    path('api/v1/jornadas/<int:jornada_pk>/escanear-qr/', api_views.api_escanear_qr_capacho, name='api_escanear_qr_capacho'),
    path('api/v1/jornadas/<int:jornada_pk>/terreno/', api_views.api_terreno_jornada, name='api_terreno_jornada'),
    path('api/v1/campo/', api_views.api_campo, name='api_campo'),
    path('api/v1/trabajadores/', api_views.api_trabajadores, name='api_trabajadores'),
]
