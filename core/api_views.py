"""
API REST liviana para la app móvil Android AgroKODIT.
Optimizada para bajo consumo de batería y datos en terreno:
- Autenticación stateless por token firmado (Authorization: Bearer <token>)
- Payloads JSON compactos y consolidados (evita múltiples peticiones)
- Mismas reglas estrictas de roles (RBAC) que el sistema web
- Escaneo QR de cosecha: 1 escaneo = 1 capacho (4,5 kg)
"""

import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .forms import normalizar_rut
from .models import (
    Asistencia,
    AsignacionEmpleadoLabor,
    CodigoQR,
    Contrato,
    ControlCalidad,
    Cuadrilla,
    Cuartel,
    EscaneoQR,
    Huerto,
    Jornada,
    Observacion,
    Predio,
    Produccion,
    Temporada,
    Usuario,
)
from .views import (
    ROLES_COSECHA_TERRENO,
    ROLES_DASHBOARD,
    ROLES_REPORTES,
    ROLES_RRHH_TRABAJADORES,
    ROLES_VER_CAMPO,
    ROLES_VER_TRABAJADORES,
    _calcular_horas,
    _jornadas_visibles_para,
    _parse_hora,
    _usuario_puede_ver_jornada,
)

logger = logging.getLogger(__name__)

TOKEN_SALT = 'agrokodit.mobile.api.v1'
TOKEN_MAX_AGE = 60 * 60 * 24 * 7  # 7 días (revocable vía token_version)
ROLES_ESCANER_QR = ['ADMIN', 'GERENTE_CAMPO', 'JEFE_CAMPO', 'EMPLEADO_CAMPO']
ROLES_INGRESO_MANUAL_QR = ['ADMIN', 'GERENTE_CAMPO', 'JEFE_CAMPO']
ROLES_CACHE_QR_TRABAJADORES = list(set(ROLES_VER_TRABAJADORES + ROLES_ESCANER_QR))
MAX_CAPACHOS_POR_ESCANEO = 5
VENTANA_OFFLINE_DIAS = 1
LOGIN_MAX_INTENTOS_RUT = 10
LOGIN_MAX_INTENTOS_IP = 30
LOGIN_VENTANA_SEG = 300
ESCANEO_COOLDOWN_SEG = 3


def _client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if xff:
        return xff.split(',')[0].strip()
    return (request.META.get('REMOTE_ADDR') or 'unknown').strip()


def _crear_token(usuario):
    return signing.dumps(
        {'uid': usuario.id, 'rut': usuario.rut, 'tv': usuario.token_version},
        salt=TOKEN_SALT,
    )


def _leer_json(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return {}


def _permisos_para(user):
    rol = user.rol
    es_super = user.is_superuser
    return {
        'ver_dashboard': es_super or rol in ROLES_DASHBOARD,
        'gestionar_jornadas': es_super or rol in ROLES_COSECHA_TERRENO,
        'escanear_qr': es_super or rol in ROLES_ESCANER_QR,
        'ver_campo': es_super or rol in ROLES_VER_CAMPO,
        'ver_trabajadores': es_super or rol in ROLES_VER_TRABAJADORES,
        'gestionar_rrhh': es_super or rol in ROLES_RRHH_TRABAJADORES,
        'ver_reportes': es_super or rol in ROLES_REPORTES,
        'ver_mis_labores': rol == 'EMPLEADO_CAMPO',
        'es_trabajador': rol == 'TRABAJADOR',
        'es_contratista': rol == 'CONTRATISTA',
    }


def _serializar_usuario(user):
    return {
        'id': user.id,
        'rut': user.rut,
        'nombre': user.get_full_name().strip() or user.rut,
        'email': user.email or '',
        'telefono': user.telefono or '',
        'rol': user.rol,
        'rol_display': user.get_rol_display(),
        'es_empleado': user.es_empleado,
        'debe_cambiar_password': bool(user.es_empleado and user.debe_cambiar_password),
        'permisos': _permisos_para(user),
    }


def api_auth_requerida(roles_permitidos=None, permitir_clave_temporal=False):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            auth_header = request.META.get('HTTP_AUTHORIZATION', '')
            if not auth_header.startswith('Bearer '):
                return JsonResponse({'error': 'Token de autenticación requerido.'}, status=401)
            token = auth_header[7:].strip()
            try:
                data = signing.loads(token, salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)
            except signing.SignatureExpired:
                return JsonResponse({'error': 'Sesión expirada. Inicia sesión nuevamente.'}, status=401)
            except signing.BadSignature:
                return JsonResponse({'error': 'Token inválido.'}, status=401)

            user = Usuario.objects.filter(pk=data.get('uid'), is_active=True).first()
            if user is None:
                return JsonResponse({'error': 'Usuario no encontrado o inactivo.'}, status=401)

            if data.get('tv') != user.token_version:
                return JsonResponse({'error': 'Sesión revocada. Inicia sesión nuevamente.'}, status=401)

            if not permitir_clave_temporal and user.es_empleado and user.debe_cambiar_password:
                return JsonResponse({
                    'error': 'Debes cambiar tu contraseña temporal antes de continuar.',
                    'debe_cambiar_password': True,
                }, status=403)

            if roles_permitidos is not None:
                if not (user.is_superuser or user.rol in roles_permitidos):
                    return JsonResponse({'error': 'No tienes permisos para esta acción.'}, status=403)

            request.api_user = user
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


# =====================================================================
# HEALTHCHECK (VERIFICAR EC2 + RDS)
# =====================================================================

def api_health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return JsonResponse({'ok': True, 'service': 'AgroKODIT', 'db': 'connected'})
    except Exception:
        logger.exception("Error de conexión a base de datos en api_health")
        return JsonResponse({'ok': False, 'service': 'AgroKODIT', 'db': 'unavailable'}, status=500)


# =====================================================================
# AUTENTICACIÓN, LOGOUT Y CAMBIO DE CONTRASEÑA
# =====================================================================

@csrf_exempt
def api_login(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    body = _leer_json(request)
    rut_ingresado = normalizar_rut(body.get('rut', ''))
    password = (body.get('password') or '').strip()

    if not rut_ingresado:
        return JsonResponse({'error': 'Debes ingresar tu RUT.'}, status=400)

    ip = _client_ip(request)
    key_ip = f"api_login_ip:{ip}"
    key_rut = f"api_login_rut:{ip}:{rut_ingresado}"
    if cache.get(key_ip, 0) >= LOGIN_MAX_INTENTOS_IP or cache.get(key_rut, 0) >= LOGIN_MAX_INTENTOS_RUT:
        return JsonResponse(
            {'error': 'Demasiados intentos de inicio de sesión. Espera unos minutos e intenta nuevamente.'},
            status=429,
        )

    def _registrar_fallo():
        cache.set(key_ip, cache.get(key_ip, 0) + 1, LOGIN_VENTANA_SEG)
        cache.set(key_rut, cache.get(key_rut, 0) + 1, LOGIN_VENTANA_SEG)

    usuario = Usuario.objects.filter(rut__iexact=rut_ingresado, is_active=True).first()
    if usuario is None:
        _registrar_fallo()
        return JsonResponse({'error': 'RUT o contraseña incorrectos.'}, status=401)

    # Trabajadores y Contratistas: solo RUT, sin contraseña (igual que la web)
    if usuario.es_solo_lectura:
        cache.delete(key_rut)
        return JsonResponse({
            'token': _crear_token(usuario),
            'usuario': _serializar_usuario(usuario),
        })

    # Empleados: contraseña obligatoria
    if not password:
        return JsonResponse({
            'error': 'Este perfil de empleado requiere contraseña.',
            'requiere_password': True,
        }, status=400)

    user = authenticate(request, username=usuario.rut, password=password)
    if user is None:
        _registrar_fallo()
        return JsonResponse({'error': 'RUT o contraseña incorrectos.'}, status=401)

    cache.delete(key_rut)
    return JsonResponse({
        'token': _crear_token(user),
        'usuario': _serializar_usuario(user),
    })


@csrf_exempt
@api_auth_requerida(permitir_clave_temporal=True)
def api_logout(request):
    """Revoca todos los tokens móviles vigentes del usuario incrementando token_version."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    user = request.api_user
    user.token_version = (user.token_version or 1) + 1
    user.save(update_fields=['token_version'])
    return JsonResponse({'ok': True, 'mensaje': 'Sesión cerrada y token revocado.'})


@csrf_exempt
@api_auth_requerida(permitir_clave_temporal=True)
def api_cambiar_password(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    user = request.api_user
    if not user.es_empleado:
        return JsonResponse({'error': 'Solo los empleados utilizan contraseña.'}, status=400)

    body = _leer_json(request)
    actual = (body.get('password_actual') or '').strip()
    nueva = (body.get('nueva_password') or '').strip()
    confirmar = (body.get('confirmar_password') or '').strip()

    if not user.check_password(actual):
        return JsonResponse({'error': 'La contraseña actual no es correcta.'}, status=400)
    if not nueva or nueva != confirmar:
        return JsonResponse({'error': 'Las contraseñas nuevas no coinciden.'}, status=400)
    if nueva == actual or user.check_password(nueva):
        return JsonResponse({'error': 'La nueva contraseña debe ser distinta a la actual.'}, status=400)

    try:
        validate_password(nueva, user=user)
    except ValidationError as exc:
        return JsonResponse({'error': ' '.join(exc.messages)}, status=400)

    user.set_password(nueva)
    user.debe_cambiar_password = False
    user.token_version = (user.token_version or 1) + 1
    user.save(update_fields=['password', 'debe_cambiar_password', 'token_version'])

    return JsonResponse({
        'ok': True,
        'mensaje': 'Contraseña personalizada actualizada correctamente.',
        'token': _crear_token(user),
        'usuario': _serializar_usuario(user),
    })


# =====================================================================
# RESUMEN CONSOLIDADO POR ROL (1 SOLA PETICIÓN PARA AHORRAR BATERÍA)
# =====================================================================

@api_auth_requerida()
def api_resumen(request):
    user = request.api_user
    hoy = timezone.now().date()
    data = {'usuario': _serializar_usuario(user)}

    if user.is_superuser or user.rol in ROLES_DASHBOARD:
        prod_tot = Produccion.objects.filter(trabajador__isnull=False).aggregate(
            capachos=Sum('capachos'), kilos=Sum('kilos')
        )
        data['dashboard'] = {
            'predios': Predio.objects.count(),
            'huertos': Huerto.objects.count(),
            'cuarteles': Cuartel.objects.count(),
            'trabajadores': Usuario.objects.filter(rol='TRABAJADOR').count(),
            'contratistas': Usuario.objects.filter(rol='CONTRATISTA').count(),
            'jornadas_activas': Jornada.objects.filter(estado='INICIADA').count(),
            'total_capachos': prod_tot['capachos'] or 0,
            'total_kilos': float(prod_tot['kilos'] or 0),
        }

    if user.rol == 'EMPLEADO_CAMPO':
        labores = AsignacionEmpleadoLabor.objects.filter(
            empleado=user, completada=False
        ).select_related('labor', 'cuartel', 'cuartel__huerto')
        data['mis_labores'] = [
            {
                'id': a.id,
                'labor': a.labor.nombre,
                'descripcion': a.labor.descripcion or '',
                'cuartel': a.cuartel.nombre if a.cuartel else 'General',
                'huerto': a.cuartel.huerto.nombre if a.cuartel else '',
                'fecha': a.fecha_asignacion.strftime('%d/%m/%Y'),
            }
            for a in labores
        ]

    if user.rol == 'TRABAJADOR':
        asist_hoy = Asistencia.objects.filter(trabajador=user, jornada__fecha=hoy).select_related('jornada', 'jornada__cuartel').first()
        prod = Produccion.objects.filter(trabajador=user).aggregate(
            capachos=Sum('capachos'), kilos=Sum('kilos')
        )
        hrs = Asistencia.objects.filter(trabajador=user).aggregate(h=Sum('horas_trabajadas'))['h'] or Decimal('0.0')
        tot_k = float(prod['kilos'] or 0)
        tot_c = int(prod['capachos'] or 0)
        tot_h = float(hrs)
        data['mi_panel'] = {
            'estado_hoy': asist_hoy.get_estado_display() if asist_hoy else 'Sin registro hoy',
            'hora_entrada': asist_hoy.hora_llegada.strftime('%H:%M') if (asist_hoy and asist_hoy.hora_llegada) else '—',
            'hora_salida': asist_hoy.hora_salida.strftime('%H:%M') if (asist_hoy and asist_hoy.hora_salida) else '—',
            'cuartel_hoy': asist_hoy.jornada.cuartel.nombre if (asist_hoy and asist_hoy.jornada.cuartel) else '—',
            'total_capachos': tot_c,
            'total_kilos': tot_k,
            'total_horas': tot_h,
            'rendimiento_kg_hr': round(tot_k / tot_h, 1) if tot_h > 0 else 0.0,
            'capachos_hr': round(tot_c / tot_h, 1) if tot_h > 0 else 0.0,
        }

    if user.rol == 'CONTRATISTA':
        mis_t = Usuario.objects.filter(contratista=user, rol='TRABAJADOR').order_by('last_name', 'first_name')
        ids = list(mis_t.values_list('id', flat=True))
        prod = Produccion.objects.filter(trabajador_id__in=ids).aggregate(
            capachos=Sum('capachos'), kilos=Sum('kilos')
        )
        data['contratista_panel'] = {
            'total_trabajadores': len(ids),
            'total_capachos': int(prod['capachos'] or 0),
            'total_kilos': float(prod['kilos'] or 0),
            'trabajadores': [
                {'id': t.id, 'rut': t.rut, 'nombre': t.get_full_name().strip() or t.rut, 'telefono': t.telefono or ''}
                for t in mis_t
            ],
        }

    return JsonResponse(data)


@csrf_exempt
@api_auth_requerida(roles_permitidos=ROLES_ESCANER_QR)
def api_terminar_labor(request, pk):
    """Permite al empleado de campo marcar su labor asignada como terminada desde la app móvil."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    asignacion = AsignacionEmpleadoLabor.objects.select_related('labor').filter(pk=pk).first()
    if not asignacion:
        return JsonResponse({'error': 'Labor asignada no encontrada.'}, status=404)

    user = request.api_user
    es_dueno = (asignacion.empleado_id == user.id)
    es_jefe_o_sup = user.is_superuser or user.rol in ROLES_COSECHA_TERRENO
    if not (es_dueno or es_jefe_o_sup):
        return JsonResponse({'error': 'No puedes finalizar la labor de otro empleado.'}, status=403)

    asignacion.completada = True
    asignacion.fecha_termino = timezone.now()
    asignacion.save(update_fields=['completada', 'fecha_termino'])

    return JsonResponse({
        'ok': True,
        'mensaje': f'Labor "{asignacion.labor.nombre}" marcada como terminada.',
    })


# =====================================================================
# JORNADAS, ASISTENCIA Y ESCÁNER QR (JEFE_CAMPO, GERENTE_CAMPO, ADMIN)
# =====================================================================

@api_auth_requerida(roles_permitidos=ROLES_ESCANER_QR)
def api_jornadas(request):
    user = request.api_user
    jornadas = _jornadas_visibles_para(user).select_related(
        'cuadrilla', 'cuadrilla__jefe_cuadrilla', 'temporada', 'cuartel', 'cuartel__huerto', 'planillero'
    ).annotate(
        total_capachos=Sum('producciones__capachos'),
        total_kilos=Sum('producciones__kilos'),
        presentes=Count('asistencias', filter=Q(asistencias__estado='PRESENTE'), distinct=True),
    ).order_by('-fecha', '-id')[:30]

    cuadrillas = Cuadrilla.objects.select_related('jefe_cuadrilla').prefetch_related(
        'trabajadores'
    ).annotate(
        num_trabajadores=Count('trabajadores')
    ).order_by('nombre')
    cuarteles = Cuartel.objects.select_related('huerto', 'huerto__predio').order_by('huerto__predio__nombre', 'nombre')
    temporadas = Temporada.objects.filter(activa=True).order_by('-fecha_inicio')
    planilleros = Usuario.objects.filter(rol='EMPLEADO_CAMPO', is_active=True).order_by('first_name', 'last_name')

    return JsonResponse({
        'fecha_hoy': timezone.now().date().isoformat(),
        'hora_chile': (timezone.localtime() - timedelta(hours=1)).strftime('%H:%M'),
        'jornadas': [
            {
                'id': j.id,
                'fecha': j.fecha.isoformat(),
                'estado': j.estado,
                'estado_display': j.get_estado_display(),
                'cuadrilla_id': j.cuadrilla_id,
                'cuadrilla': j.cuadrilla.nombre,
                'jefe': j.cuadrilla.jefe_cuadrilla.get_full_name().strip() or j.cuadrilla.jefe_cuadrilla.rut,
                'planillero_id': j.planillero_id,
                'planillero': (j.planillero.get_full_name().strip() or j.planillero.rut) if j.planillero else '',
                'cuartel_id': j.cuartel_id,
                'cuartel': j.cuartel.nombre if j.cuartel else 'Sin cuartel',
                'fruta': j.cuartel.huerto.tipo_fruta if j.cuartel else '',
                'temporada': j.temporada.nombre,
                'presentes': j.presentes or 0,
                'total_capachos': j.total_capachos or 0,
                'total_kilos': float(j.total_kilos or 0),
            }
            for j in jornadas
        ],
        'cuadrillas': [
            {
                'id': c.id,
                'nombre': str(c),
                'num_trabajadores': c.num_trabajadores,
                'trabajadores': [
                    {
                        'trabajador_id': t.id,
                        'nombre': t.get_full_name().strip() or t.rut,
                        'rut': t.rut,
                    }
                    for t in c.trabajadores.all().order_by('first_name', 'last_name')
                ],
            }
            for c in cuadrillas
        ],
        'cuarteles': [
            {
                'id': q.id,
                'nombre': f"{q.nombre} ({q.huerto.tipo_fruta} - {q.variedad_fruta})",
                'predio': q.huerto.predio.nombre,
            }
            for q in cuarteles
        ],
        'temporadas': [
            {'id': t.id, 'nombre': t.nombre}
            for t in temporadas
        ],
        'planilleros': [
            {
                'id': emp.id,
                'nombre': emp.get_full_name().strip() or emp.rut,
                'rut': emp.rut,
            }
            for emp in planilleros
        ],
    })


@csrf_exempt
@api_auth_requerida(roles_permitidos=ROLES_COSECHA_TERRENO)
def api_crear_jornada(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    body = _leer_json(request)
    cuadrilla_id = body.get('cuadrilla_id')
    cuartel_id = body.get('cuartel_id')
    temporada_id = body.get('temporada_id')
    fecha_raw = (body.get('fecha') or '').strip()

    try:
        fecha = datetime.strptime(fecha_raw, '%Y-%m-%d').date() if fecha_raw else timezone.now().date()
    except ValueError:
        return JsonResponse({'error': 'Formato de fecha inválido (YYYY-MM-DD).'}, status=400)

    cuadrilla = Cuadrilla.objects.filter(pk=cuadrilla_id).first()
    if not cuadrilla:
        return JsonResponse({'error': 'Selecciona una cuadrilla válida.'}, status=400)

    temporada = Temporada.objects.filter(pk=temporada_id).first() or Temporada.objects.filter(activa=True).first()
    if not temporada:
        return JsonResponse({'error': 'No hay una temporada activa disponible.'}, status=400)

    cuartel = Cuartel.objects.filter(pk=cuartel_id).first() if cuartel_id else None

    jornada = Jornada.objects.create(
        fecha=fecha,
        cuadrilla=cuadrilla,
        temporada=temporada,
        cuartel=cuartel,
        estado='PENDIENTE',
        creado_por=request.api_user,
    )
    return JsonResponse({
        'ok': True,
        'jornada_id': jornada.id,
        'estado': jornada.estado,
        'mensaje': 'Jornada creada. Asigna el planillero y toma la asistencia para confirmar el inicio.',
    }, status=201)


@csrf_exempt
@api_auth_requerida(roles_permitidos=ROLES_COSECHA_TERRENO)
def api_asistencia_jornada(request, jornada_pk):
    jornada = Jornada.objects.select_related('cuadrilla', 'cuartel', 'planillero').filter(pk=jornada_pk).first()
    if not jornada:
        return JsonResponse({'error': 'Jornada no encontrada.'}, status=404)
    if not _usuario_puede_ver_jornada(request.api_user, jornada):
        return JsonResponse({'error': 'No tienes permisos para operar esta jornada.'}, status=403)

    trabajadores = list(jornada.cuadrilla.trabajadores.all().order_by('first_name', 'last_name'))
    planilleros = list(Usuario.objects.filter(rol='EMPLEADO_CAMPO', is_active=True).order_by('first_name', 'last_name'))
    hora_chile = (timezone.localtime() - timedelta(hours=1)).strftime('%H:%M')

    if request.method == 'GET':
        modo = request.GET.get('modo', 'inicio' if jornada.estado == 'PENDIENTE' else 'editar')
        existentes = {a.trabajador_id: a for a in jornada.asistencias.all()}
        filas = []
        for t in trabajadores:
            a = existentes.get(t.id)
            if a:
                presente = (a.estado == 'PRESENTE')
                h_in = a.hora_llegada.strftime('%H:%M') if a.hora_llegada else ''
                h_out = a.hora_salida.strftime('%H:%M') if a.hora_salida else (hora_chile if (modo == 'termino' and presente) else '')
                atraso = a.atraso_minutos
            else:
                presente = (modo == 'inicio')
                h_in = hora_chile if presente else ''
                h_out = hora_chile if (modo == 'termino' and presente) else ''
                atraso = 0

            horas_auto = float(_calcular_horas(_parse_hora(h_in), _parse_hora(h_out))) if (modo == 'termino' and presente and h_in and h_out) else 0.0
            filas.append({
                'trabajador_id': t.id,
                'nombre': t.get_full_name().strip() or t.rut,
                'rut': t.rut,
                'presente': presente,
                'hora_entrada': h_in,
                'hora_salida': h_out,
                'atraso_minutos': atraso,
                'horas_auto': horas_auto,
            })

        return JsonResponse({
            'jornada_id': jornada.id,
            'fecha': jornada.fecha.isoformat(),
            'cuadrilla': jornada.cuadrilla.nombre,
            'cuartel': jornada.cuartel.nombre if jornada.cuartel else 'Sin cuartel',
            'estado': jornada.estado,
            'modo': modo,
            'hora_chile': hora_chile,
            'planillero_id': jornada.planillero_id,
            'planillero': (jornada.planillero.get_full_name().strip() or jornada.planillero.rut) if jornada.planillero else '',
            'planilleros': [
                {'id': emp.id, 'nombre': emp.get_full_name().strip() or emp.rut, 'rut': emp.rut}
                for emp in planilleros
            ],
            'trabajadores': filas,
        })

    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    if jornada.estado == 'TERMINADA':
        return JsonResponse({'error': 'Esta jornada ya se encuentra terminada.'}, status=400)

    body = _leer_json(request)
    modo = body.get('modo', 'inicio')
    registros = body.get('registros', [])
    por_id = {int(r['trabajador_id']): r for r in registros if 'trabajador_id' in r}

    if modo in ('inicio', 'editar') and 'planillero_id' in body:
        plan_id = body.get('planillero_id')
        if plan_id not in (None, '', 0, '0'):
            try:
                plan_obj = Usuario.objects.filter(pk=int(plan_id), rol='EMPLEADO_CAMPO', is_active=True).first()
                if plan_obj is None:
                    return JsonResponse({'error': 'El planillero seleccionado no es un Empleado de Campo válido.'}, status=400)
                jornada.planillero = plan_obj
            except (TypeError, ValueError):
                return JsonResponse({'error': 'ID de planillero inválido.'}, status=400)
        else:
            jornada.planillero = None

    for t in trabajadores:
        r = por_id.get(t.id, {})
        presente = bool(r.get('presente', False))
        estado = 'PRESENTE' if presente else 'AUSENTE'
        hora_ent = _parse_hora(r.get('hora_entrada', '')) if presente else None
        hora_sal = _parse_hora(r.get('hora_salida', '')) if (modo == 'termino' and presente) else None
        try:
            atraso = max(0, int(r.get('atraso_minutos', 0) or 0))
        except (TypeError, ValueError):
            atraso = 0

        horas_val = _calcular_horas(hora_ent, hora_sal) if (modo == 'termino' and presente and hora_ent and hora_sal) else Decimal('0.0')

        defaults = {
            'estado': estado,
            'hora_llegada': hora_ent,
            'atraso_minutos': atraso if presente else 0,
            'horas_trabajadas': horas_val,
        }
        if modo == 'termino':
            defaults['hora_salida'] = hora_sal

        Asistencia.objects.update_or_create(jornada=jornada, trabajador=t, defaults=defaults)

    if modo == 'inicio':
        jornada.estado = 'INICIADA'
        jornada.iniciada_por = request.api_user
        jornada.save(update_fields=['estado', 'iniciada_por', 'planillero'])
        extra_p = f" · Planillero: {jornada.planillero.get_full_name() or jornada.planillero.rut}" if jornada.planillero else ""
        msg = f'Inicio de jornada confirmado con asistencia.{extra_p}'
    elif modo == 'termino':
        jornada.estado = 'TERMINADA'
        jornada.validada_por = request.api_user
        jornada.fecha_validacion = timezone.now()
        jornada.save(update_fields=['estado', 'validada_por', 'fecha_validacion'])
        msg = 'Término de jornada confirmado y horas calculadas automáticamente.'
    else:
        if 'planillero_id' in body:
            jornada.save(update_fields=['planillero'])
        msg = 'Asistencia y atrasos actualizados.'

    return JsonResponse({
        'ok': True,
        'estado': jornada.estado,
        'planillero_id': jornada.planillero_id,
        'planillero': (jornada.planillero.get_full_name().strip() or jornada.planillero.rut) if jornada.planillero else '',
        'mensaje': msg,
    })


@csrf_exempt
@api_auth_requerida(roles_permitidos=ROLES_ESCANER_QR)
def api_escanear_qr_capacho(request, jornada_pk):
    """Registra capachos (4,5 kg) al escanear el QR activo de un trabajador/contratista
    con validación estricta de credencial, cuadrilla, asistencia, cuartel e idempotencia."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    jornada = Jornada.objects.select_related('cuadrilla', 'cuartel', 'planillero').filter(pk=jornada_pk).first()
    if not jornada:
        return JsonResponse({'error': 'Jornada no encontrada.'}, status=404)
    if not _usuario_puede_ver_jornada(request.api_user, jornada):
        if request.api_user.rol == 'EMPLEADO_CAMPO':
            return JsonResponse(
                {'error': 'Solo el planillero asignado a esta jornada puede escanear QR aquí.'},
                status=403,
            )
        return JsonResponse(
            {'error': 'Solo puedes escanear capachos en jornadas creadas o iniciadas por ti.'},
            status=403,
        )

    body = _leer_json(request)
    es_sync_offline = bool(body.get('offline_sync', False))
    origen = (body.get('origen') or 'QR').strip().upper()
    if origen not in ('QR', 'MANUAL'):
        origen = 'QR'
    op_id = (body.get('op_id') or '').strip()[:80]

    # 1. Control estricto del estado de la jornada (no permitir inyección en PENDIENTE ni en TERMINADA antigua)
    if jornada.estado == 'PENDIENTE':
        return JsonResponse({'error': 'No puedes escanear capachos en una jornada que aún no ha iniciado.'}, status=400)
    if jornada.estado != 'INICIADA':
        hoy_local = timezone.localdate()
        limite_offline = jornada.fecha + timedelta(days=VENTANA_OFFLINE_DIAS)
        if not (es_sync_offline and hoy_local <= limite_offline):
            return JsonResponse(
                {'error': 'Solo puedes escanear capachos en jornadas INICIADAS (o sincronizar offline dentro de 24 h).'},
                status=400,
            )

    # 2. Idempotencia: si esta operación offline/reintento ya fue procesada, devolver totales sin duplicar
    if op_id:
        existente = EscaneoQR.objects.select_related('trabajador', 'cuartel', 'registrado_por').filter(op_id=op_id).first()
        if existente is not None:
            tot_trab_hoy = existente.jornada.producciones.filter(trabajador=existente.trabajador).aggregate(
                capachos=Sum('capachos'), kilos=Sum('kilos')
            )
            tot_jornada = existente.jornada.producciones.aggregate(
                capachos=Sum('capachos'), kilos=Sum('kilos')
            )
            return JsonResponse({
                'ok': True,
                'duplicado': True,
                'trabajador_id': existente.trabajador_id,
                'trabajador_nombre': existente.trabajador.get_full_name().strip() or existente.trabajador.rut,
                'trabajador_rut': existente.trabajador.rut,
                'rol': existente.trabajador.get_rol_display(),
                'cuartel': existente.cuartel.nombre if existente.cuartel else '',
                'registrado_por': (
                    existente.registrado_por.get_full_name().strip() or existente.registrado_por.rut
                    if existente.registrado_por else ''
                ),
                'capachos_agregados': 0,
                'kilos_agregados': 0.0,
                'total_capachos_trabajador': int(tot_trab_hoy['capachos'] or 0),
                'total_kilos_trabajador': float(tot_trab_hoy['kilos'] or 0),
                'total_capachos_jornada': int(tot_jornada['capachos'] or 0),
                'total_kilos_jornada': float(tot_jornada['kilos'] or 0),
            })

    qr_raw = (body.get('qr_raw') or '').strip()
    if not qr_raw:
        return JsonResponse({'error': 'Código QR vacío.'}, status=400)

    # 3. Validación estricta de cantidad (evita inyección masiva)
    try:
        cantidad = int(body.get('cantidad', 1))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Cantidad de capachos inválida.'}, status=400)
    if cantidad < 1 or cantidad > MAX_CAPACHOS_POR_ESCANEO:
        return JsonResponse(
            {'error': f'Cantidad fuera de rango permitido (1 a {MAX_CAPACHOS_POR_ESCANEO} capachos por escaneo).'},
            status=400,
        )

    # 4. Resolución estricta de identidad (sin fallback a RUT/ID ante QR revocado o falsificado)
    usuario = None
    qr_obj = None
    codigo_detectado = ''
    try:
        qr_data = json.loads(qr_raw)
        if isinstance(qr_data, dict):
            codigo_detectado = (qr_data.get('codigo') or '').strip()
    except ValueError:
        if qr_raw.upper().startswith('AK-QR-'):
            codigo_detectado = qr_raw.strip()

    if origen == 'MANUAL':
        if not (request.api_user.is_superuser or request.api_user.rol in ROLES_INGRESO_MANUAL_QR):
            return JsonResponse(
                {'error': 'Solo Jefes o Gerentes de Campo pueden usar ingreso manual. Escanea el código QR físico.'},
                status=403,
            )
        if codigo_detectado:
            qr_obj = CodigoQR.objects.select_related('usuario').filter(codigo=codigo_detectado).first()
            if qr_obj is None:
                return JsonResponse({'error': 'Código QR no registrado en AgroKODIT.'}, status=404)
            if not qr_obj.activo or not qr_obj.usuario.is_active or qr_obj.usuario.rol not in Usuario.ROLES_TRABAJADOR:
                return JsonResponse({'error': 'Esta credencial QR fue revocada o la persona está inactiva.'}, status=403)
            usuario = qr_obj.usuario
        else:
            rut_norm = normalizar_rut(qr_raw)
            usuario = Usuario.objects.filter(
                rut__iexact=rut_norm,
                rol__in=Usuario.ROLES_TRABAJADOR,
                is_active=True,
            ).first()
            if usuario is not None:
                qr_obj = CodigoQR.objects.filter(usuario=usuario, activo=True).first()
    else:
        if not codigo_detectado:
            return JsonResponse(
                {'error': 'Código QR no válido. Escanea una credencial QR oficial de AgroKODIT.'},
                status=400,
            )
        qr_obj = CodigoQR.objects.select_related('usuario').filter(codigo=codigo_detectado).first()
        if qr_obj is None:
            return JsonResponse({'error': 'Código QR no registrado en AgroKODIT.'}, status=404)
        if not qr_obj.activo or not qr_obj.usuario.is_active or qr_obj.usuario.rol not in Usuario.ROLES_TRABAJADOR:
            return JsonResponse({'error': 'Esta credencial QR fue revocada o la persona está inactiva.'}, status=403)
        usuario = qr_obj.usuario

    if usuario is None:
        return JsonResponse({'error': 'Persona no reconocida o inactiva en AgroKODIT.'}, status=404)

    # 5. Validar pertenencia a la cuadrilla y asistencia PRESENTE en la jornada
    pertenece_cuadrilla = False
    if usuario.rol == 'TRABAJADOR':
        pertenece_cuadrilla = (
            jornada.cuadrilla.trabajadores.filter(pk=usuario.pk).exists()
            or Asistencia.objects.filter(jornada=jornada, trabajador=usuario).exists()
        )
    elif usuario.rol == 'CONTRATISTA':
        pertenece_cuadrilla = (
            jornada.cuadrilla.trabajadores.filter(contratista=usuario).exists()
            or Asistencia.objects.filter(jornada=jornada, trabajador=usuario).exists()
        )

    if not pertenece_cuadrilla:
        return JsonResponse(
            {'error': f'{usuario.get_full_name() or usuario.rut} no pertenece a la cuadrilla de esta jornada.'},
            status=403,
        )

    if usuario.rol == 'TRABAJADOR' and jornada.asistencias.exists():
        esta_presente = Asistencia.objects.filter(
            jornada=jornada,
            trabajador=usuario,
            estado='PRESENTE',
        ).exists()
        if not esta_presente:
            return JsonResponse(
                {'error': f'{usuario.get_full_name() or usuario.rut} no figura PRESENTE en la asistencia de esta jornada.'},
                status=400,
            )

    # 6. Validar cuartel explícito o de la jornada (sin fallback silencioso a Cuartel.objects.first())
    cuartel_id_req = body.get('cuartel_id')
    if cuartel_id_req not in (None, ''):
        cuartel = Cuartel.objects.filter(pk=cuartel_id_req).first()
        if cuartel is None:
            return JsonResponse({'error': 'El cuartel especificado no existe.'}, status=400)
    else:
        cuartel = jornada.cuartel
        if cuartel is None:
            return JsonResponse({'error': 'La jornada no tiene un cuartel asignado.'}, status=400)

    # 7. Rate limit en servidor para evitar ráfagas de escaneo en tiempo real
    if not es_sync_offline:
        cd_key = f"qr_cd:{jornada.id}:{usuario.id}"
        if cache.get(cd_key):
            return JsonResponse(
                {'error': 'Escaneo duplicado muy rápido para esta persona. Espera unos segundos.'},
                status=429,
            )
        cache.set(cd_key, 1, ESCANEO_COOLDOWN_SEG)

    kilos_dec = (Decimal(cantidad) * Produccion.PESO_CAPACHO_KG).quantize(Decimal('0.01'))

    # 8. Registrar evento auditable EscaneoQR y actualizar Producción de forma atómica
    try:
        with transaction.atomic():
            EscaneoQR.objects.create(
                op_id=op_id or None,
                jornada=jornada,
                trabajador=usuario,
                cuartel=cuartel,
                codigo_qr=qr_obj,
                registrado_por=request.api_user,
                cantidad=cantidad,
                kilos=kilos_dec,
                origen=origen,
                offline_sync=es_sync_offline,
            )
            prod = Produccion.objects.select_for_update().filter(
                jornada=jornada,
                trabajador=usuario,
                cuartel=cuartel,
                collera__isnull=True,
                registrado_por=request.api_user,
            ).first()
            if prod:
                prod.capachos += cantidad
                prod.save()  # Recalcula kilos = capachos * 4.50 automáticamente
            else:
                prod = Produccion.objects.create(
                    jornada=jornada,
                    trabajador=usuario,
                    cuartel=cuartel,
                    capachos=cantidad,
                    registrado_por=request.api_user,
                )
    except IntegrityError:
        # Condición de carrera en op_id duplicado: responder de forma idempotente
        tot_trab_hoy = jornada.producciones.filter(trabajador=usuario).aggregate(
            capachos=Sum('capachos'), kilos=Sum('kilos')
        )
        tot_jornada = jornada.producciones.aggregate(
            capachos=Sum('capachos'), kilos=Sum('kilos')
        )
        return JsonResponse({
            'ok': True,
            'duplicado': True,
            'trabajador_id': usuario.id,
            'trabajador_nombre': usuario.get_full_name().strip() or usuario.rut,
            'trabajador_rut': usuario.rut,
            'rol': usuario.get_rol_display(),
            'cuartel': cuartel.nombre,
            'registrado_por': request.api_user.get_full_name().strip() or request.api_user.rut,
            'capachos_agregados': 0,
            'kilos_agregados': 0.0,
            'total_capachos_trabajador': int(tot_trab_hoy['capachos'] or 0),
            'total_kilos_trabajador': float(tot_trab_hoy['kilos'] or 0),
            'total_capachos_jornada': int(tot_jornada['capachos'] or 0),
            'total_kilos_jornada': float(tot_jornada['kilos'] or 0),
        })

    tot_trab_hoy = jornada.producciones.filter(trabajador=usuario).aggregate(
        capachos=Sum('capachos'), kilos=Sum('kilos')
    )
    tot_jornada = jornada.producciones.aggregate(
        capachos=Sum('capachos'), kilos=Sum('kilos')
    )
    kilos_agregados = float(kilos_dec)

    return JsonResponse({
        'ok': True,
        'duplicado': False,
        'origen': origen,
        'trabajador_id': usuario.id,
        'trabajador_nombre': usuario.get_full_name().strip() or usuario.rut,
        'trabajador_rut': usuario.rut,
        'rol': usuario.get_rol_display(),
        'cuartel': cuartel.nombre,
        'registrado_por': request.api_user.get_full_name().strip() or request.api_user.rut,
        'capachos_agregados': cantidad,
        'kilos_agregados': kilos_agregados,
        'total_capachos_trabajador': int(tot_trab_hoy['capachos'] or prod.capachos),
        'total_kilos_trabajador': float(tot_trab_hoy['kilos'] or prod.kilos),
        'total_capachos_jornada': int(tot_jornada['capachos'] or 0),
        'total_kilos_jornada': float(tot_jornada['kilos'] or 0),
    })


@csrf_exempt
@api_auth_requerida(roles_permitidos=ROLES_COSECHA_TERRENO)
def api_terreno_jornada(request, jornada_pk):
    """Consulta y registro de Control de Calidad/Mermas y Observaciones de Terreno desde la app móvil."""
    jornada = Jornada.objects.select_related('cuadrilla', 'cuartel', 'planillero').filter(pk=jornada_pk).first()
    if not jornada:
        return JsonResponse({'error': 'Jornada no encontrada.'}, status=404)
    if not _usuario_puede_ver_jornada(request.api_user, jornada):
        return JsonResponse({'error': 'No tienes permisos para acceder a esta jornada.'}, status=403)

    if request.method == 'GET':
        cuarteles = Cuartel.objects.select_related('huerto', 'huerto__predio').order_by('huerto__predio__nombre', 'nombre')
        calidades = jornada.controles_calidad.select_related('cuartel').order_by('-id')
        observaciones = jornada.observaciones.select_related('creado_por').order_by('-fecha_creacion')
        return JsonResponse({
            'jornada_id': jornada.id,
            'fecha': jornada.fecha.isoformat(),
            'cuadrilla': jornada.cuadrilla.nombre,
            'estado': jornada.estado,
            'cuartel_id': jornada.cuartel_id,
            'cuartel': jornada.cuartel.nombre if jornada.cuartel else 'Sin cuartel',
            'planillero': (jornada.planillero.get_full_name().strip() or jornada.planillero.rut) if jornada.planillero else '',
            'cuarteles': [
                {'id': c.id, 'nombre': f"{c.nombre} ({c.huerto.tipo_fruta})", 'predio': c.huerto.predio.nombre}
                for c in cuarteles
            ],
            'calidades': [
                {
                    'id': cc.id,
                    'cuartel_id': cc.cuartel_id,
                    'cuartel': cc.cuartel.nombre,
                    'calidad': cc.calidad,
                    'calidad_display': cc.get_calidad_display(),
                    'kilos': float(cc.kilos),
                    'kilos_perdidos': float(cc.kilos_perdidos),
                    'motivo_perdida': cc.motivo_perdida or '',
                }
                for cc in calidades
            ],
            'observaciones': [
                {
                    'id': obs.id,
                    'texto': obs.texto,
                    'autor': obs.creado_por.get_full_name().strip() or obs.creado_por.rut,
                    'fecha_creacion': timezone.localtime(obs.fecha_creacion).strftime('%d/%m/%Y %H:%M'),
                }
                for obs in observaciones
            ],
        })

    if request.method != 'POST':
        return JsonResponse({'error': 'Método no permitido.'}, status=405)

    if jornada.estado == 'TERMINADA':
        return JsonResponse({'error': 'No se pueden agregar registros a una jornada terminada.'}, status=400)

    body = _leer_json(request)
    tipo = (body.get('tipo') or '').strip().lower()

    if tipo == 'calidad':
        calidad_val = (body.get('calidad') or '').strip().upper()
        if calidad_val not in ('EXPORTACION', 'NACIONAL', 'DESCARTE'):
            return JsonResponse({'error': 'Clasificación de calidad inválida.'}, status=400)

        cuartel_id = body.get('cuartel_id') or jornada.cuartel_id
        cuartel = Cuartel.objects.filter(pk=cuartel_id).first() if cuartel_id else None
        if cuartel is None:
            return JsonResponse({'error': 'Selecciona un cuartel válido.'}, status=400)

        try:
            kilos = Decimal(str(body.get('kilos', '0') or '0')).quantize(Decimal('0.01'))
            kilos_perdidos = Decimal(str(body.get('kilos_perdidos', '0') or '0')).quantize(Decimal('0.01'))
        except Exception:
            return JsonResponse({'error': 'Los kilos ingresados deben ser valores numéricos válidos.'}, status=400)

        if kilos < 0 or kilos_perdidos < 0:
            return JsonResponse({'error': 'Los kilos no pueden ser negativos.'}, status=400)
        if kilos == 0 and kilos_perdidos == 0:
            return JsonResponse({'error': 'Ingresa kilos clasificados o kilos de merma mayores a 0.'}, status=400)

        motivo = (body.get('motivo_perdida') or '').strip()
        ctrl = ControlCalidad.objects.create(
            jornada=jornada,
            cuartel=cuartel,
            calidad=calidad_val,
            kilos=kilos,
            kilos_perdidos=kilos_perdidos,
            motivo_perdida=motivo or None,
        )
        return JsonResponse({
            'ok': True,
            'mensaje': 'Control de calidad y mermas registrado.',
            'item': {
                'id': ctrl.id,
                'cuartel_id': ctrl.cuartel_id,
                'cuartel': ctrl.cuartel.nombre,
                'calidad': ctrl.calidad,
                'calidad_display': ctrl.get_calidad_display(),
                'kilos': float(ctrl.kilos),
                'kilos_perdidos': float(ctrl.kilos_perdidos),
                'motivo_perdida': ctrl.motivo_perdida or '',
            },
        }, status=201)

    if tipo == 'observacion':
        texto = (body.get('texto') or '').strip()
        if not texto:
            return JsonResponse({'error': 'Escribe el texto de la observación de terreno.'}, status=400)

        obs = Observacion.objects.create(
            jornada=jornada,
            texto=texto,
            creado_por=request.api_user,
        )
        return JsonResponse({
            'ok': True,
            'mensaje': 'Observación de terreno agregada.',
            'item': {
                'id': obs.id,
                'texto': obs.texto,
                'autor': obs.creado_por.get_full_name().strip() or obs.creado_por.rut,
                'fecha_creacion': timezone.localtime(obs.fecha_creacion).strftime('%d/%m/%Y %H:%M'),
            },
        }, status=201)

    return JsonResponse({'error': 'Tipo de registro inválido (usa "calidad" u "observacion").'}, status=400)


# =====================================================================
# CONSULTA DE CAMPO Y TRABAJADORES (SEGÚN RBAC)
# =====================================================================

@api_auth_requerida(roles_permitidos=ROLES_VER_CAMPO)
def api_campo(request):
    predios = Predio.objects.annotate(num_huertos=Count('huertos')).order_by('id')
    huertos = Huerto.objects.select_related('predio').annotate(num_cuarteles=Count('cuarteles')).order_by('id')
    cuarteles = Cuartel.objects.select_related('huerto', 'huerto__predio').order_by('id')
    return JsonResponse({
        'predios': [
            {
                'id': p.id, 'nombre': p.nombre, 'ubicacion': p.ubicacion,
                'superficie_ha': float(p.superficie_ha), 'num_huertos': p.num_huertos,
            }
            for p in predios
        ],
        'huertos': [
            {
                'id': h.id, 'nombre': h.nombre, 'predio': h.predio.nombre,
                'tipo_fruta': h.tipo_fruta, 'superficie_ha': float(h.superficie_ha),
                'num_cuarteles': h.num_cuarteles,
            }
            for h in huertos
        ],
        'cuarteles': [
            {
                'id': c.id, 'nombre': c.nombre, 'huerto': c.huerto.nombre,
                'predio': c.huerto.predio.nombre, 'variedad': c.variedad_fruta,
                'fruta': c.huerto.tipo_fruta, 'superficie_ha': float(c.superficie_ha),
            }
            for c in cuarteles
        ],
    })


@api_auth_requerida(roles_permitidos=ROLES_CACHE_QR_TRABAJADORES)
def api_trabajadores(request):
    user = request.api_user
    es_empleado_campo = (user.rol == 'EMPLEADO_CAMPO' and not user.is_superuser)

    if es_empleado_campo:
        # Mínimo privilegio: EmpleadoCampo solo recibe trabajadores/contratistas de las jornadas INICIADAS donde es planillero
        cuadrillas_activas = list(
            Jornada.objects.filter(estado='INICIADA', planillero=user).values_list('cuadrilla_id', flat=True).distinct()
        )
        trab_ids = list(
            Usuario.objects.filter(
                cuadrillas_asignadas__id__in=cuadrillas_activas,
                rol='TRABAJADOR',
                is_active=True,
            ).values_list('id', flat=True).distinct()
        )
        cont_ids = list(
            Usuario.objects.filter(id__in=trab_ids, contratista__isnull=False)
            .values_list('contratista_id', flat=True).distinct()
        )
        personas = Usuario.objects.filter(
            id__in=set(trab_ids + cont_ids),
            rol__in=Usuario.ROLES_TRABAJADOR,
            is_active=True,
            is_superuser=False,
        ).select_related('contratista', 'codigo_qr').order_by('rol', 'last_name', 'first_name')
    else:
        personas = Usuario.objects.filter(
            rol__in=Usuario.ROLES_TRABAJADOR, is_active=True, is_superuser=False
        ).select_related('contratista', 'codigo_qr').order_by('rol', 'last_name', 'first_name')

    return JsonResponse({
        'personas': [
            {
                'id': u.id,
                'rut': '' if es_empleado_campo else u.rut,
                'nombre': u.get_full_name().strip() or u.rut,
                'rol': u.rol,
                'rol_display': u.get_rol_display(),
                'telefono': '' if es_empleado_campo else (u.telefono or ''),
                'contratista': u.contratista.get_full_name().strip() if u.contratista else '',
                'tiene_qr': bool(getattr(u, 'codigo_qr', None) and u.codigo_qr.activo),
                'codigo_qr': (
                    u.codigo_qr.codigo
                    if (getattr(u, 'codigo_qr', None) and u.codigo_qr.activo)
                    else ''
                ),
            }
            for u in personas
        ],
    })
