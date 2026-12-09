from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect


def destino_inicio_por_rol(user):
    if user.is_superuser or user.rol in ('ADMIN', 'GERENTE_RRHH', 'GERENTE_CAMPO'):
        return 'dashboard'
    if user.rol == 'JEFE_RRHH':
        return 'lista_empleados'
    if user.rol == 'EMPLEADO_RRHH':
        return 'lista_trabajadores'
    if user.rol == 'JEFE_CAMPO':
        return 'lista_jornadas'
    if user.rol == 'EMPLEADO_CAMPO':
        return 'panel_empleado_campo'
    if user.rol == 'CONTRATISTA':
        return 'panel_contratista'
    return 'panel_trabajador'


def rol_requerido(roles_permitidos=None):
    if roles_permitidos is None:
        roles_permitidos = []

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            if request.user.rol in roles_permitidos or request.user.is_superuser:
                return view_func(request, *args, **kwargs)
            messages.warning(
                request,
                'No tienes permisos para acceder a esa sección. Fuiste redirigido a tu panel principal.',
            )
            return redirect(destino_inicio_por_rol(request.user))
        return _wrapped_view
    return decorator
