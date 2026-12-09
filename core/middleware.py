from django.shortcuts import redirect
from django.urls import reverse


class ForzarCambioPasswordMiddleware:
    """Si un empleado tiene contraseña temporal/compartida (debe_cambiar_password=True),
    lo redirige a la vista de cambio obligatorio de contraseña antes de usar el sistema."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user and user.is_authenticated and getattr(user, 'es_empleado', False):
            if getattr(user, 'debe_cambiar_password', False):
                ruta_cambio = reverse('cambiar_password_obligatorio')
                ruta_logout = reverse('logout')
                path = request.path
                permitidas = (ruta_cambio, ruta_logout)
                if path not in permitidas and not path.startswith('/static/') and not path.startswith('/api/'):
                    return redirect('cambiar_password_obligatorio')
        return self.get_response(request)
