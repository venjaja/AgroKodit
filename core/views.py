from datetime import datetime, time, timedelta
from decimal import Decimal

from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q, Sum, Count, Avg, Prefetch
from django.utils import timezone

from .models import (
    Usuario, Predio, Huerto, Cuartel, Cuadrilla, Collera,
    Temporada, Labor, Jornada, Asistencia, AsignacionLabor,
    Produccion, ControlCalidad, Observacion, Contrato,
    AsignacionEmpleadoLabor, CodigoQR
)
from .forms import (
    normalizar_rut,
    CrearEmpleadoForm, EditarEmpleadoForm, PerfilEmpleadoForm, CambiarPasswordEmpleadoForm,
    TrabajadorForm, ContratoForm,
    PredioForm, HuertoForm, CuartelForm, ColleraForm, CuadrillaForm,
    TemporadaForm, LaborForm, JornadaForm,
    ProduccionForm, AsignacionLaborForm, ControlCalidadForm,
    ObservacionForm
)
from .decorators import rol_requerido
from .pdf_utils import generar_respuesta_pdf


# Grupos de permisos por rol (RBAC estricto)
ROLES_DASHBOARD = ['ADMIN', 'GERENTE_RRHH', 'GERENTE_CAMPO']
ROLES_REPORTES = ['ADMIN', 'GERENTE_RRHH', 'JEFE_RRHH', 'GERENTE_CAMPO', 'JEFE_CAMPO']
ROLES_RRHH_TRABAJADORES = ['ADMIN', 'GERENTE_RRHH', 'JEFE_RRHH', 'EMPLEADO_RRHH']
ROLES_VER_TRABAJADORES = ['ADMIN', 'GERENTE_RRHH', 'JEFE_RRHH', 'EMPLEADO_RRHH', 'JEFE_CAMPO']
ROLES_RRHH_EMPLEADOS = ['ADMIN', 'GERENTE_RRHH', 'JEFE_RRHH']
ROLES_CAMPO_INFRA = ['ADMIN', 'GERENTE_CAMPO']
ROLES_VER_CAMPO = ['ADMIN', 'GERENTE_CAMPO', 'JEFE_CAMPO']
ROLES_COSECHA_TERRENO = ['ADMIN', 'GERENTE_CAMPO', 'JEFE_CAMPO']


# =====================================================================
# PÁGINA DE INICIO Y AUTENTICACIÓN POR RUT
# =====================================================================

def inicio_view(request):
    stats = {
        'predios': Predio.objects.count(),
        'huertos': Huerto.objects.count(),
        'cuarteles': Cuartel.objects.count(),
        'empleados': Usuario.objects.filter(rol__in=Usuario.ROLES_EMPLEADO).count(),
        'trabajadores': Usuario.objects.filter(rol__in=Usuario.ROLES_TRABAJADOR).count(),
        'temporadas': Temporada.objects.count(),
    }
    return render(request, 'core/inicio.html', {'stats': stats})


def _redirigir_por_rol(user):
    if user.is_superuser or user.rol in ('ADMIN', 'GERENTE_RRHH', 'GERENTE_CAMPO'):
        return redirect('dashboard')
    elif user.rol == 'JEFE_RRHH':
        return redirect('lista_empleados')
    elif user.rol == 'EMPLEADO_RRHH':
        return redirect('lista_trabajadores')
    elif user.rol == 'JEFE_CAMPO':
        return redirect('lista_jornadas')
    elif user.rol == 'EMPLEADO_CAMPO':
        return redirect('panel_empleado_campo')
    elif user.rol == 'CONTRATISTA':
        return redirect('panel_contratista')
    else:
        return redirect('panel_trabajador')


def login_view(request):
    if request.user.is_authenticated:
        return _redirigir_por_rol(request.user)

    rut_ingresado = ''
    requiere_clave = False

    if request.method == 'POST':
        rut_ingresado = normalizar_rut(request.POST.get('rut', ''))
        password = request.POST.get('password', '').strip()

        if not rut_ingresado:
            messages.error(request, 'Debes ingresar tu RUT.')
            return render(request, 'core/login.html', {'rut_ingresado': rut_ingresado})

        usuario = Usuario.objects.filter(rut__iexact=rut_ingresado).first()

        if usuario is None or not usuario.is_active:
            messages.error(request, 'RUT o contraseña incorrectos.')
            return render(request, 'core/login.html', {'rut_ingresado': rut_ingresado})

        # Trabajadores y Contratistas ingresan solo con RUT (solo lectura, sin contraseña)
        if usuario.es_solo_lectura:
            login(request, usuario, backend='django.contrib.auth.backends.ModelBackend')
            return _redirigir_por_rol(usuario)

        # Empleados requieren contraseña obligatoria
        if not password:
            requiere_clave = True
            messages.error(request, 'Este perfil de empleado requiere contraseña para ingresar.')
            return render(request, 'core/login.html', {
                'rut_ingresado': rut_ingresado,
                'requiere_clave': requiere_clave,
            })

        user = authenticate(request, username=usuario.rut, password=password)
        if user is not None:
            login(request, user)
            if user.es_empleado and user.debe_cambiar_password:
                messages.warning(
                    request,
                    'Por seguridad, debes establecer una contraseña personalizada antes de continuar.',
                )
                return redirect('cambiar_password_obligatorio')
            return _redirigir_por_rol(user)
        else:
            messages.error(request, 'RUT o contraseña incorrectos.')

    return render(request, 'core/login.html', {
        'rut_ingresado': rut_ingresado,
        'requiere_clave': requiere_clave,
    })


def logout_view(request):
    logout(request)
    return redirect('inicio')


# =====================================================================
# PERFIL DE EMPLEADO Y CAMBIO OBLIGATORIO DE CONTRASEÑA
# =====================================================================

@login_required
def cambiar_password_obligatorio(request):
    """Exige a los empleados con clave temporal/compartida definir su propia contraseña."""
    if not request.user.es_empleado:
        return _redirigir_por_rol(request.user)

    if request.method == 'POST':
        form = CambiarPasswordEmpleadoForm(request.POST, user=request.user)
        if form.is_valid():
            nueva = form.cleaned_data['nueva_password']
            request.user.set_password(nueva)
            request.user.debe_cambiar_password = False
            request.user.token_version = (request.user.token_version or 1) + 1
            request.user.save(update_fields=['password', 'debe_cambiar_password', 'token_version'])
            update_session_auth_hash(request, request.user)
            messages.success(
                request,
                '¡Contraseña personalizada guardada correctamente! Ya puedes operar con normalidad.',
            )
            return _redirigir_por_rol(request.user)
        else:
            messages.error(request, 'Revisa los errores del formulario para actualizar tu contraseña.')
    else:
        form = CambiarPasswordEmpleadoForm(user=request.user)

    return render(request, 'core/cambiar_password_obligatorio.html', {
        'form': form,
        'es_obligatorio': request.user.debe_cambiar_password,
    })


@login_required
@rol_requerido(roles_permitidos=list(Usuario.ROLES_EMPLEADO))
def perfil_empleado(request):
    """Página de perfil para que cada empleado consulte y actualice sus datos personales y contraseña."""
    perfil_form = PerfilEmpleadoForm(instance=request.user)
    password_form = CambiarPasswordEmpleadoForm(user=request.user)

    if request.method == 'POST':
        accion = request.POST.get('accion', 'datos')
        if accion == 'datos':
            perfil_form = PerfilEmpleadoForm(request.POST, instance=request.user)
            if perfil_form.is_valid():
                perfil_form.save()
                messages.success(request, 'Tu información personal ha sido actualizada correctamente.')
                return redirect('perfil_empleado')
            else:
                messages.error(request, 'Por favor corrige los errores en tus datos personales.')
        elif accion == 'password':
            password_form = CambiarPasswordEmpleadoForm(request.POST, user=request.user)
            if password_form.is_valid():
                nueva = password_form.cleaned_data['nueva_password']
                request.user.set_password(nueva)
                request.user.debe_cambiar_password = False
                request.user.token_version = (request.user.token_version or 1) + 1
                request.user.save(update_fields=['password', 'debe_cambiar_password', 'token_version'])
                update_session_auth_hash(request, request.user)
                messages.success(request, 'Tu contraseña ha sido actualizada correctamente.')
                return redirect('perfil_empleado')
            else:
                messages.error(request, 'No se pudo actualizar la contraseña. Revisa los errores indicados.')

    contrato_vigente = (
        request.user.contratos.filter(estado='VIGENTE').first()
        or request.user.contratos.first()
    )
    return render(request, 'core/perfil_empleado.html', {
        'perfil_form': perfil_form,
        'password_form': password_form,
        'contrato_vigente': contrato_vigente,
    })


# =====================================================================
# DASHBOARD (SOLO GERENTES Y ADMIN)
# =====================================================================

@login_required
def dashboard_view(request):
    if not (request.user.is_superuser or request.user.rol in ROLES_DASHBOARD):
        return _redirigir_por_rol(request.user)

    temporada_activa = Temporada.objects.filter(activa=True).first()
    jornadas_activas = Jornada.objects.filter(estado='INICIADA').count()
    jornadas_recientes = Jornada.objects.select_related('cuadrilla', 'temporada', 'cuartel').order_by('-fecha', '-id')[:5]

    context = {
        'total_predios': Predio.objects.count(),
        'total_huertos': Huerto.objects.count(),
        'total_cuarteles': Cuartel.objects.count(),
        'total_empleados': Usuario.objects.filter(rol__in=Usuario.ROLES_EMPLEADO).count(),
        'total_contratistas': Usuario.objects.filter(rol='CONTRATISTA').count(),
        'total_trabajadores': Usuario.objects.filter(rol='TRABAJADOR').count(),
        'total_contratos_vigentes': Contrato.objects.filter(estado='VIGENTE').count(),
        'total_cuadrillas': Cuadrilla.objects.count(),
        'temporada_activa': temporada_activa,
        'jornadas_activas': jornadas_activas,
        'jornadas_hoy': jornadas_activas,
        'jornadas_recientes': jornadas_recientes,
        'es_gerente_rrhh': request.user.rol == 'GERENTE_RRHH' and not request.user.is_superuser,
        'es_gerente_campo': request.user.rol == 'GERENTE_CAMPO' and not request.user.is_superuser,
    }
    return render(request, 'core/dashboard.html', context)


# =====================================================================
# RRHH — EMPLEADOS (GERENTE_RRHH todos; JEFE_RRHH empleados no-gerentes)
# =====================================================================

def _puede_gestionar_empleado(actor, objetivo):
    if actor.is_superuser or actor.rol in ('ADMIN', 'GERENTE_RRHH'):
        if objetivo.is_superuser and not actor.is_superuser:
            return False
        return True
    if actor.rol == 'JEFE_RRHH':
        return objetivo.rol in ('EMPLEADO_RRHH', 'EMPLEADO_CAMPO', 'JEFE_CAMPO') and not objetivo.is_superuser
    return False


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_EMPLEADOS)
def lista_empleados(request):
    if request.user.is_superuser or request.user.rol in ('ADMIN', 'GERENTE_RRHH'):
        empleados = Usuario.objects.filter(
            Q(rol__in=Usuario.ROLES_EMPLEADO) | Q(is_superuser=True)
        ).order_by('rol', 'last_name', 'first_name')
    else:
        # JefeRRHH ve y gestiona empleados no-gerentes
        empleados = Usuario.objects.filter(
            rol__in=('EMPLEADO_RRHH', 'EMPLEADO_CAMPO', 'JEFE_CAMPO'),
            is_superuser=False,
        ).order_by('rol', 'last_name', 'first_name')
    return render(request, 'core/empleados_list.html', {'empleados': empleados})


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_EMPLEADOS)
def crear_empleado(request):
    if request.method == 'POST':
        form = CrearEmpleadoForm(request.POST, actor=request.user)
        if form.is_valid():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data['password'])
            user.debe_cambiar_password = True
            user.save()
            messages.success(
                request,
                f'Empleado {user.get_full_name()} ({user.rut}) creado correctamente. Al ingresar deberá definir una contraseña personal.',
            )
            return redirect('lista_empleados')
        else:
            messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = CrearEmpleadoForm(actor=request.user)
    return render(request, 'core/empleado_form.html', {'form': form, 'editando': False})


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_EMPLEADOS)
def editar_empleado(request, pk):
    empleado = get_object_or_404(Usuario, pk=pk)
    if not _puede_gestionar_empleado(request.user, empleado):
        messages.warning(request, 'No tienes permisos para editar a ese empleado.')
        return redirect('lista_empleados')
    if request.method == 'POST':
        rol_anterior = empleado.rol
        activo_anterior = empleado.is_active
        form = EditarEmpleadoForm(request.POST, instance=empleado, actor=request.user)
        if form.is_valid():
            user = form.save(commit=False)
            nueva_pwd = form.cleaned_data.get('nueva_password')
            if nueva_pwd:
                user.set_password(nueva_pwd)
                if user.pk != request.user.pk:
                    user.debe_cambiar_password = True
            if nueva_pwd or user.rol != rol_anterior or user.is_active != activo_anterior:
                user.token_version = (user.token_version or 1) + 1
            user.save()
            if nueva_pwd and user.pk == request.user.pk:
                update_session_auth_hash(request, user)
            messages.success(request, f'Empleado {user.get_full_name()} ({user.rut}) actualizado.')
            return redirect('lista_empleados')
        else:
            messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = EditarEmpleadoForm(instance=empleado, actor=request.user)
    return render(request, 'core/empleado_form.html', {'form': form, 'editando': True, 'empleado': empleado})


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_EMPLEADOS)
def eliminar_empleado(request, pk):
    empleado = get_object_or_404(Usuario, pk=pk)
    if not _puede_gestionar_empleado(request.user, empleado):
        messages.warning(request, 'No tienes permisos para eliminar a ese empleado.')
        return redirect('lista_empleados')
    if empleado == request.user:
        messages.error(request, 'No puedes eliminar tu propia cuenta activa.')
        return redirect('lista_empleados')
    if request.method == 'POST':
        rut = empleado.rut
        empleado.delete()
        messages.success(request, f'Empleado {rut} eliminado.')
        return redirect('lista_empleados')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': empleado, 'tipo': 'empleado', 'url_cancelar': 'lista_empleados'
    })


# =====================================================================
# RRHH — TRABAJADORES Y CONTRATISTAS (EMPLEADO_RRHH, JEFE_RRHH, GERENTE_RRHH)
# =====================================================================

@login_required
@rol_requerido(roles_permitidos=ROLES_VER_TRABAJADORES)
def lista_trabajadores(request):
    contratista_id = request.GET.get('contratista', '').strip()
    contratistas = Usuario.objects.filter(
        rol='CONTRATISTA', is_superuser=False
    ).annotate(num_trabajadores=Count('trabajadores_a_cargo')).order_by('first_name', 'last_name')

    trabajadores = Usuario.objects.filter(
        rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False
    ).select_related('contratista').annotate(
        num_trabajadores=Count('trabajadores_a_cargo')
    ).order_by('rol', 'contratista__first_name', 'last_name', 'first_name')

    if contratista_id == 'sin_contratista':
        trabajadores = trabajadores.filter(rol='TRABAJADOR', contratista__isnull=True)
    elif contratista_id.isdigit():
        trabajadores = trabajadores.filter(Q(id=int(contratista_id)) | Q(contratista_id=int(contratista_id)))

    puede_gestionar = request.user.is_superuser or request.user.rol in ROLES_RRHH_TRABAJADORES
    puede_ver_emp = request.user.is_superuser or request.user.rol in ROLES_RRHH_EMPLEADOS

    return render(request, 'core/usuarios_list.html', {
        'usuarios': trabajadores,
        'contratistas': contratistas,
        'contratista_seleccionado': contratista_id,
        'puede_gestionar_trabajadores': puede_gestionar,
        'puede_ver_empleados': puede_ver_emp,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def crear_trabajador(request):
    if request.method == 'POST':
        form = TrabajadorForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.email = None
            user.set_unusable_password()
            user.save()
            CodigoQR.generar_o_actualizar_para(user, generado_por=request.user)
            messages.success(request, f'{user.get_rol_display()} {user.get_full_name()} ({user.rut}) registrado y su código QR fue generado.')
            return redirect('lista_trabajadores')
        else:
            messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = TrabajadorForm()
    return render(request, 'core/usuario_form.html', {'form': form, 'editando': False})


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def editar_trabajador(request, pk):
    trabajador = get_object_or_404(Usuario, pk=pk, rol__in=Usuario.ROLES_TRABAJADOR)
    if request.method == 'POST':
        form = TrabajadorForm(request.POST, instance=trabajador)
        if form.is_valid():
            user = form.save(commit=False)
            user.email = None
            user.set_unusable_password()
            user.save()
            CodigoQR.generar_o_actualizar_para(user, generado_por=request.user)
            messages.success(request, f'{user.get_rol_display()} {user.get_full_name()} ({user.rut}) y su código QR actualizados.')
            return redirect('lista_trabajadores')
        else:
            messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = TrabajadorForm(instance=trabajador)
    return render(request, 'core/usuario_form.html', {'form': form, 'editando': True, 'trabajador': trabajador})


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def eliminar_trabajador(request, pk):
    trabajador = get_object_or_404(Usuario, pk=pk, rol__in=Usuario.ROLES_TRABAJADOR)
    if request.method == 'POST':
        rut = trabajador.rut
        trabajador.delete()
        messages.success(request, f'Registro {rut} eliminado.')
        return redirect('lista_trabajadores')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': trabajador, 'tipo': 'trabajador / contratista', 'url_cancelar': 'lista_trabajadores'
    })


# =====================================================================
# RRHH — CONTRATOS (filtrado según alcance del rol RRHH)
# =====================================================================

def _contratos_queryset_para(user):
    qs = Contrato.objects.select_related('usuario', 'usuario__contratista').all()
    if user.is_superuser or user.rol in ('ADMIN', 'GERENTE_RRHH'):
        return qs
    if user.rol == 'JEFE_RRHH':
        return qs.exclude(usuario__rol__in=('ADMIN', 'GERENTE_RRHH', 'GERENTE_CAMPO')).filter(usuario__is_superuser=False)
    # EMPLEADO_RRHH solo ve contratos de contratistas y trabajadores
    return qs.filter(usuario__rol__in=Usuario.ROLES_TRABAJADOR)


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def lista_contratos(request):
    filtro_rol = request.GET.get('rol', '').strip()
    base_qs = _contratos_queryset_para(request.user)
    contratos = base_qs

    if filtro_rol == 'EMPLEADOS':
        contratos = contratos.filter(usuario__rol__in=Usuario.ROLES_EMPLEADO)
    elif filtro_rol == 'CONTRATISTAS':
        contratos = contratos.filter(usuario__rol='CONTRATISTA')
    elif filtro_rol == 'TRABAJADORES':
        contratos = contratos.filter(usuario__rol='TRABAJADOR')

    resumen = {
        'total': base_qs.count(),
        'vigentes': base_qs.filter(estado='VIGENTE').count(),
        'empleados': base_qs.filter(usuario__rol__in=Usuario.ROLES_EMPLEADO).count(),
        'contratistas': base_qs.filter(usuario__rol='CONTRATISTA').count(),
        'trabajadores': base_qs.filter(usuario__rol='TRABAJADOR').count(),
    }
    return render(request, 'core/contratos_list.html', {
        'contratos': contratos,
        'resumen': resumen,
        'filtro_rol': filtro_rol,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def crear_contrato(request):
    if request.method == 'POST':
        form = ContratoForm(request.POST, actor=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Contrato registrado correctamente.')
            return redirect('lista_contratos')
    else:
        form = ContratoForm(actor=request.user)
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Nuevo Contrato', 'url_cancelar': 'lista_contratos'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def editar_contrato(request, pk):
    contrato = get_object_or_404(_contratos_queryset_para(request.user), pk=pk)
    if request.method == 'POST':
        form = ContratoForm(request.POST, instance=contrato, actor=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Contrato actualizado.')
            return redirect('lista_contratos')
    else:
        form = ContratoForm(instance=contrato, actor=request.user)
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': f'Editar Contrato — {contrato.usuario.rut}', 'url_cancelar': 'lista_contratos'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def eliminar_contrato(request, pk):
    contrato = get_object_or_404(_contratos_queryset_para(request.user), pk=pk)
    if request.method == 'POST':
        contrato.delete()
        messages.success(request, 'Contrato eliminado.')
        return redirect('lista_contratos')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': contrato, 'tipo': 'contrato', 'url_cancelar': 'lista_contratos'
    })


# =====================================================================
# RRHH — CÓDIGOS QR DE TRABAJADORES Y CONTRATISTAS (ALMACENAMIENTO E IMPRESIÓN)
# =====================================================================

@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def lista_codigos_qr(request):
    """Panel RRHH para generar, almacenar, revisar e imprimir los códigos QR
    de trabajadores y contratistas (acceso de EmpleadoRRHH a GerenteRRHH y Admin)."""
    contratista_id = request.GET.get('contratista', '').strip()
    filtro_rol = request.GET.get('rol', '').strip()

    contratistas = Usuario.objects.filter(
        rol='CONTRATISTA', is_superuser=False
    ).annotate(num_trabajadores=Count('trabajadores_a_cargo')).order_by('first_name', 'last_name')

    personas = Usuario.objects.filter(
        rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False
    ).select_related('contratista', 'codigo_qr', 'codigo_qr__generado_por').order_by(
        'rol', 'contratista__first_name', 'last_name', 'first_name'
    )

    if contratista_id == 'sin_contratista':
        personas = personas.filter(rol='TRABAJADOR', contratista__isnull=True)
    elif contratista_id.isdigit():
        personas = personas.filter(Q(id=int(contratista_id)) | Q(contratista_id=int(contratista_id)))

    if filtro_rol in ('TRABAJADOR', 'CONTRATISTA'):
        personas = personas.filter(rol=filtro_rol)

    total_nomina = Usuario.objects.filter(rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False).count()
    total_con_qr = CodigoQR.objects.filter(usuario__rol__in=Usuario.ROLES_TRABAJADOR, activo=True).count()
    total_pendientes = max(0, total_nomina - total_con_qr)

    return render(request, 'core/codigos_qr_list.html', {
        'personas': personas,
        'contratistas': contratistas,
        'contratista_seleccionado': contratista_id,
        'filtro_rol': filtro_rol,
        'total_nomina': total_nomina,
        'total_con_qr': total_con_qr,
        'total_pendientes': total_pendientes,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def generar_qr_usuario(request, usuario_pk):
    persona = get_object_or_404(Usuario, pk=usuario_pk, rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False)
    if request.method == 'POST':
        regenerar = request.POST.get('regenerar') == '1'
        qr_obj = CodigoQR.generar_o_actualizar_para(
            persona,
            generado_por=request.user,
            regenerar_codigo=regenerar,
        )
        accion = 'regenerado con nuevo código' if regenerar else 'generado y almacenado'
        messages.success(request, f'Código QR ({qr_obj.codigo}) {accion} para {persona.get_full_name() or persona.rut}.')
    return redirect('lista_codigos_qr')


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def generar_todos_qr(request):
    if request.method == 'POST':
        solo_faltantes = request.POST.get('modo', 'faltantes') == 'faltantes'
        qs = Usuario.objects.filter(rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False).select_related('contratista')
        if solo_faltantes:
            qs = qs.filter(codigo_qr__isnull=True)
        creados = 0
        for persona in qs:
            CodigoQR.generar_o_actualizar_para(persona, generado_por=request.user, regenerar_codigo=False)
            creados += 1
        if creados:
            messages.success(request, f'Se generaron y almacenaron {creados} códigos QR correctamente.')
        else:
            messages.info(request, 'Todos los trabajadores y contratistas ya cuentan con su código QR almacenado.')
    return redirect('lista_codigos_qr')


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def imprimir_qr_usuario(request, usuario_pk):
    persona = get_object_or_404(Usuario, pk=usuario_pk, rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False)
    qr_obj = CodigoQR.objects.filter(usuario=persona, activo=True).first()
    if qr_obj is None:
        messages.warning(
            request,
            f'{persona.get_full_name() or persona.rut} aún no tiene un código QR activo. Genéralo primero desde el panel QR.',
        )
        return redirect('lista_codigos_qr')
    return render(request, 'core/codigos_qr_imprimir.html', {
        'items': [qr_obj],
        'titulo_impresion': f'Credencial QR — {persona.get_full_name() or persona.rut}',
        'es_individual': True,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def imprimir_qr_lote(request):
    ids_raw = request.GET.getlist('ids') or request.POST.getlist('ids')
    contratista_id = (request.GET.get('contratista') or request.POST.get('contratista') or '').strip()
    filtro_rol = (request.GET.get('rol') or request.POST.get('rol') or '').strip()

    qs = Usuario.objects.filter(
        rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False
    ).select_related('contratista', 'codigo_qr').order_by(
        'rol', 'contratista__first_name', 'last_name', 'first_name'
    )

    if ids_raw:
        ids_int = [int(x) for x in ids_raw if str(x).isdigit()][:200]
        if ids_int:
            qs = qs.filter(pk__in=ids_int)
    else:
        if contratista_id == 'sin_contratista':
            qs = qs.filter(rol='TRABAJADOR', contratista__isnull=True)
        elif contratista_id.isdigit():
            qs = qs.filter(Q(id=int(contratista_id)) | Q(contratista_id=int(contratista_id)))
        if filtro_rol in ('TRABAJADOR', 'CONTRATISTA'):
            qs = qs.filter(rol=filtro_rol)

    items = []
    sin_qr = 0
    for persona in qs:
        qr_obj = getattr(persona, 'codigo_qr', None)
        if qr_obj is not None and qr_obj.activo:
            items.append(qr_obj)
        else:
            sin_qr += 1

    if not items:
        messages.warning(
            request,
            'No hay códigos QR activos para los seleccionados. Genera primero los QR faltantes con el botón "Generar QR faltantes".',
        )
        return redirect('lista_codigos_qr')

    if sin_qr:
        messages.info(request, f'Se omitieron {sin_qr} persona(s) sin código QR activo generado.')

    return render(request, 'core/codigos_qr_imprimir.html', {
        'items': items,
        'titulo_impresion': f'Lote de Credenciales QR ({len(items)} personas)',
        'es_individual': len(items) == 1,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_RRHH_TRABAJADORES)
def descargar_qr_svg(request, usuario_pk):
    persona = get_object_or_404(Usuario, pk=usuario_pk, rol__in=Usuario.ROLES_TRABAJADOR, is_superuser=False)
    qr_obj = CodigoQR.objects.filter(usuario=persona, activo=True).first()
    if qr_obj is None:
        messages.warning(
            request,
            f'{persona.get_full_name() or persona.rut} no tiene un código QR activo para descargar. Genéralo primero.',
        )
        return redirect('lista_codigos_qr')
    rut_slug = persona.rut.replace('.', '').replace('-', '_')
    resp = HttpResponse(qr_obj.svg_qr, content_type='image/svg+xml; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="QR_{rut_slug}.svg"'
    resp['Content-Security-Policy'] = "default-src 'none'; style-src 'none'; script-src 'none'; sandbox"
    resp['X-Content-Type-Options'] = 'nosniff'
    return resp


# =====================================================================
# CAMPO (GERENTE_CAMPO y ADMIN gestionan; JEFE_CAMPO solo lectura)
# =====================================================================

@login_required
@rol_requerido(roles_permitidos=ROLES_VER_CAMPO)
def campo_view(request):
    predios = Predio.objects.annotate(num_huertos=Count('huertos')).all()
    huertos = Huerto.objects.select_related('predio').annotate(num_cuarteles=Count('cuarteles')).all()
    cuarteles = Cuartel.objects.select_related('huerto', 'huerto__predio').all()

    total_ha_predios = predios.aggregate(total=Sum('superficie_ha'))['total'] or 0
    total_ha_huertos = huertos.aggregate(total=Sum('superficie_ha'))['total'] or 0
    total_ha_cuarteles = cuarteles.aggregate(total=Sum('superficie_ha'))['total'] or 0
    puede_gestionar = request.user.is_superuser or request.user.rol in ROLES_CAMPO_INFRA

    context = {
        'predios': predios,
        'huertos': huertos,
        'cuarteles': cuarteles,
        'total_ha_predios': total_ha_predios,
        'total_ha_huertos': total_ha_huertos,
        'total_ha_cuarteles': total_ha_cuarteles,
        'puede_gestionar_campo': puede_gestionar,
    }
    return render(request, 'core/campo.html', context)


@login_required
@rol_requerido(roles_permitidos=ROLES_VER_CAMPO)
def lista_predios(request):
    return redirect('campo')


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def crear_predio(request):
    if request.method == 'POST':
        form = PredioForm(request.POST)
        if form.is_valid():
            predio = form.save()
            messages.success(request, f'Predio "{predio.nombre}" registrado exitosamente.')
            return redirect('campo')
        else:
            messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = PredioForm()
    return render(request, 'core/predio_form.html', {'form': form})


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def editar_predio(request, pk):
    predio = get_object_or_404(Predio, pk=pk)
    if request.method == 'POST':
        form = PredioForm(request.POST, instance=predio)
        if form.is_valid():
            form.save()
            messages.success(request, f'Predio "{predio.nombre}" actualizado.')
            return redirect('campo')
    else:
        form = PredioForm(instance=predio)
    return render(request, 'core/predio_form.html', {'form': form, 'editando': True})


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def eliminar_predio(request, pk):
    predio = get_object_or_404(Predio, pk=pk)
    if request.method == 'POST':
        predio.delete()
        messages.success(request, 'Predio eliminado.')
        return redirect('campo')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': predio, 'tipo': 'predio', 'url_cancelar': 'campo'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_VER_CAMPO)
def lista_huertos(request):
    return redirect('campo')


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def crear_huerto(request):
    if request.method == 'POST':
        form = HuertoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Huerto registrado.')
            return redirect('campo')
    else:
        form = HuertoForm()
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Nuevo Huerto', 'url_cancelar': 'campo'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def editar_huerto(request, pk):
    huerto = get_object_or_404(Huerto, pk=pk)
    if request.method == 'POST':
        form = HuertoForm(request.POST, instance=huerto)
        if form.is_valid():
            form.save()
            messages.success(request, 'Huerto actualizado.')
            return redirect('campo')
    else:
        form = HuertoForm(instance=huerto)
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Editar Huerto', 'url_cancelar': 'campo'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def eliminar_huerto(request, pk):
    huerto = get_object_or_404(Huerto, pk=pk)
    if request.method == 'POST':
        huerto.delete()
        messages.success(request, 'Huerto eliminado.')
        return redirect('campo')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': huerto, 'tipo': 'huerto', 'url_cancelar': 'campo'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_VER_CAMPO)
def lista_cuarteles(request):
    return redirect('campo')


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def crear_cuartel(request):
    if request.method == 'POST':
        form = CuartelForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cuartel registrado.')
            return redirect('campo')
    else:
        form = CuartelForm()
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Nuevo Cuartel', 'url_cancelar': 'campo'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def editar_cuartel(request, pk):
    cuartel = get_object_or_404(Cuartel, pk=pk)
    if request.method == 'POST':
        form = CuartelForm(request.POST, instance=cuartel)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cuartel actualizado.')
            return redirect('campo')
    else:
        form = CuartelForm(instance=cuartel)
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Editar Cuartel', 'url_cancelar': 'campo'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def eliminar_cuartel(request, pk):
    cuartel = get_object_or_404(Cuartel, pk=pk)
    if request.method == 'POST':
        cuartel.delete()
        messages.success(request, 'Cuartel eliminado.')
        return redirect('campo')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': cuartel, 'tipo': 'cuartel', 'url_cancelar': 'campo'
    })


# =====================================================================
# EQUIPOS: Colleras y Cuadrillas (JEFE_CAMPO / GERENTE_CAMPO / ADMIN)
# =====================================================================

@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def lista_colleras(request):
    colleras = Collera.objects.select_related('trabajador_1', 'trabajador_2').all()
    return render(request, 'core/colleras_list.html', {'colleras': colleras})


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def crear_collera(request):
    if request.method == 'POST':
        form = ColleraForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Collera creada.')
            return redirect('lista_colleras')
    else:
        form = ColleraForm()
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Nueva Collera', 'url_cancelar': 'lista_colleras'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def editar_collera(request, pk):
    collera = get_object_or_404(Collera, pk=pk)
    if request.method == 'POST':
        form = ColleraForm(request.POST, instance=collera)
        if form.is_valid():
            form.save()
            messages.success(request, 'Collera actualizada.')
            return redirect('lista_colleras')
    else:
        form = ColleraForm(instance=collera)
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Editar Collera', 'url_cancelar': 'lista_colleras'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def eliminar_collera(request, pk):
    collera = get_object_or_404(Collera, pk=pk)
    if request.method == 'POST':
        collera.delete()
        messages.success(request, 'Collera eliminada.')
        return redirect('lista_colleras')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': collera, 'tipo': 'collera', 'url_cancelar': 'lista_colleras'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def lista_cuadrillas(request):
    cuadrillas = Cuadrilla.objects.select_related('jefe_cuadrilla').prefetch_related('colleras').all()
    return render(request, 'core/cuadrillas_list.html', {'cuadrillas': cuadrillas})


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def crear_cuadrilla(request):
    if request.method == 'POST':
        form = CuadrillaForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cuadrilla creada.')
            return redirect('lista_cuadrillas')
    else:
        form = CuadrillaForm()
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Nueva Cuadrilla', 'url_cancelar': 'lista_cuadrillas'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def editar_cuadrilla(request, pk):
    cuadrilla = get_object_or_404(Cuadrilla, pk=pk)
    if request.method == 'POST':
        form = CuadrillaForm(request.POST, instance=cuadrilla)
        if form.is_valid():
            form.save()
            messages.success(request, 'Cuadrilla actualizada.')
            return redirect('lista_cuadrillas')
    else:
        form = CuadrillaForm(instance=cuadrilla)
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Editar Cuadrilla', 'url_cancelar': 'lista_cuadrillas'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def eliminar_cuadrilla(request, pk):
    cuadrilla = get_object_or_404(Cuadrilla, pk=pk)
    if request.method == 'POST':
        cuadrilla.delete()
        messages.success(request, 'Cuadrilla eliminada.')
        return redirect('lista_cuadrillas')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': cuadrilla, 'tipo': 'cuadrilla', 'url_cancelar': 'lista_cuadrillas'
    })


# =====================================================================
# COSECHA — TEMPORADAS (GERENTE_CAMPO / ADMIN) Y LABORES (JEFE_CAMPO / GERENTE_CAMPO / ADMIN)
# =====================================================================

@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def lista_temporadas(request):
    temporadas = Temporada.objects.all()
    return render(request, 'core/temporadas_list.html', {'temporadas': temporadas})


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def crear_temporada(request):
    if request.method == 'POST':
        form = TemporadaForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Temporada creada.')
            return redirect('lista_temporadas')
    else:
        form = TemporadaForm()
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Nueva Temporada', 'url_cancelar': 'lista_temporadas'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_CAMPO_INFRA)
def editar_temporada(request, pk):
    temporada = get_object_or_404(Temporada, pk=pk)
    if request.method == 'POST':
        form = TemporadaForm(request.POST, instance=temporada)
        if form.is_valid():
            form.save()
            messages.success(request, 'Temporada actualizada.')
            return redirect('lista_temporadas')
    else:
        form = TemporadaForm(instance=temporada)
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Editar Temporada', 'url_cancelar': 'lista_temporadas'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def lista_labores(request):
    activas_qs = AsignacionEmpleadoLabor.objects.filter(completada=False).select_related(
        'empleado', 'cuartel', 'cuartel__huerto'
    )
    labores = Labor.objects.prefetch_related(
        Prefetch('empleados_asignados', queryset=activas_qs, to_attr='asignaciones_activas')
    ).all()
    # Las labores se asignan a los EmpleadoCampo
    empleados = Usuario.objects.filter(rol='EMPLEADO_CAMPO').order_by('first_name', 'last_name')
    cuarteles = Cuartel.objects.select_related('huerto', 'huerto__predio').all().order_by('nombre')

    total_asignaciones = AsignacionEmpleadoLabor.objects.filter(completada=False).count()
    total_completadas = AsignacionEmpleadoLabor.objects.filter(completada=True).count()
    labores_con_cuartel = labores.filter(requiere_cuartel=True).count()

    return render(request, 'core/labores_list.html', {
        'labores': labores,
        'empleados': empleados,
        'cuarteles': cuarteles,
        'total_asignaciones': total_asignaciones,
        'total_completadas': total_completadas,
        'labores_con_cuartel': labores_con_cuartel,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def crear_labor(request):
    if request.method == 'POST':
        form = LaborForm(request.POST)
        if form.is_valid():
            labor = form.save()
            messages.success(request, f'Labor "{labor.nombre}" creada correctamente.')
            return redirect('lista_labores')
    else:
        form = LaborForm()
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Nueva Labor', 'url_cancelar': 'lista_labores'
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def asignar_empleado_labor(request, pk):
    labor = get_object_or_404(Labor, pk=pk)
    if request.method == 'POST':
        empleado_id = request.POST.get('empleado_id', '').strip()
        empleado_texto = request.POST.get('empleado_busqueda', '').strip()
        cuartel_id = request.POST.get('cuartel_id', '').strip()

        empleados_qs = Usuario.objects.filter(rol='EMPLEADO_CAMPO')

        empleado = None
        if empleado_id.isdigit():
            empleado = empleados_qs.filter(pk=int(empleado_id)).first()
        elif empleado_texto:
            for e in empleados_qs:
                nombre_full = e.get_full_name().strip().lower()
                if empleado_texto.lower() in (nombre_full, e.rut.lower()):
                    empleado = e
                    break

        if not empleado:
            messages.error(request, 'Debes seleccionar un Empleado de Campo válido de la lista.')
            return redirect('lista_labores')

        cuartel = None
        if cuartel_id.isdigit():
            cuartel = get_object_or_404(Cuartel, pk=int(cuartel_id))

        existe = AsignacionEmpleadoLabor.objects.filter(
            labor=labor, empleado=empleado, cuartel=cuartel, completada=False
        ).exists()
        if existe:
            messages.info(request, f'{empleado.get_full_name() or empleado.rut} ya está asignado a "{labor.nombre}".')
        else:
            AsignacionEmpleadoLabor.objects.create(
                labor=labor, empleado=empleado, cuartel=cuartel
            )
            extra = f' en {cuartel.nombre}' if cuartel else ''
            messages.success(
                request,
                f'{empleado.get_full_name() or empleado.rut} asignado a "{labor.nombre}"{extra}.'
            )

    return redirect('lista_labores')


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def quitar_asignacion_labor(request, pk):
    asignacion = get_object_or_404(AsignacionEmpleadoLabor, pk=pk)
    if request.method == 'POST':
        nombre_emp = asignacion.empleado.get_full_name() or asignacion.empleado.rut
        nombre_lab = asignacion.labor.nombre
        asignacion.delete()
        messages.success(request, f'Se quitó a {nombre_emp} de "{nombre_lab}".')
    return redirect('lista_labores')


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def eliminar_labor(request, pk):
    labor = get_object_or_404(Labor, pk=pk)
    if request.method == 'POST':
        nombre = labor.nombre
        labor.delete()
        messages.success(request, f'Labor "{nombre}" eliminada.')
        return redirect('lista_labores')
    return render(request, 'core/confirmar_eliminar.html', {
        'objeto': labor, 'tipo': 'labor', 'url_cancelar': 'lista_labores'
    })


@login_required
@rol_requerido(roles_permitidos=['ADMIN', 'GERENTE_CAMPO', 'JEFE_CAMPO', 'EMPLEADO_CAMPO'])
def historial_labores(request):
    """Historial de labores completadas con empleado que la realizó y día en que la completó."""
    es_empleado_campo = (request.user.rol == 'EMPLEADO_CAMPO' and not request.user.is_superuser)

    qs = AsignacionEmpleadoLabor.objects.filter(completada=True).select_related(
        'labor', 'empleado', 'cuartel', 'cuartel__huerto', 'cuartel__huerto__predio'
    ).order_by('-fecha_termino', '-fecha_asignacion')

    if es_empleado_campo:
        qs = qs.filter(empleado=request.user)

    empleado_id = request.GET.get('empleado', '').strip()
    labor_id = request.GET.get('labor', '').strip()
    fecha_desde = request.GET.get('desde', '').strip()
    fecha_hasta = request.GET.get('hasta', '').strip()

    if not es_empleado_campo and empleado_id.isdigit():
        qs = qs.filter(empleado_id=int(empleado_id))
    if labor_id.isdigit():
        qs = qs.filter(labor_id=int(labor_id))
    if fecha_desde:
        qs = qs.filter(fecha_termino__date__gte=fecha_desde)
    if fecha_hasta:
        qs = qs.filter(fecha_termino__date__lte=fecha_hasta)

    empleados_campo = Usuario.objects.filter(rol='EMPLEADO_CAMPO').order_by('first_name', 'last_name')
    labores_cat = Labor.objects.all().order_by('nombre')

    return render(request, 'core/labores_historial.html', {
        'historial': qs,
        'empleados_campo': empleados_campo,
        'labores_cat': labores_cat,
        'es_empleado_campo': es_empleado_campo,
        'filtro_empleado': empleado_id,
        'filtro_labor': labor_id,
        'fecha_desde': fecha_desde,
        'fecha_hasta': fecha_hasta,
        'total_registros': qs.count(),
    })


# =====================================================================
# OPERACIONES DE CAMPO: PANEL JEFE CAMPO Y JORNADAS (INICIO / TÉRMINO)
# =====================================================================

def _jornadas_visibles_para(user):
    """Regla de visibilidad de jornadas por rol:
    - ADMIN / GERENTE_CAMPO / superuser: todas las jornadas.
    - JEFE_CAMPO: solo jornadas que creó o inició él mismo.
    - EMPLEADO_CAMPO: solo jornadas donde está asignado como planillero.
    """
    if user.is_superuser or user.rol in ('ADMIN', 'GERENTE_CAMPO'):
        return Jornada.objects.all()
    if user.rol == 'JEFE_CAMPO':
        return Jornada.objects.filter(Q(creado_por=user) | Q(iniciada_por=user))
    if user.rol == 'EMPLEADO_CAMPO':
        return Jornada.objects.filter(planillero=user)
    return Jornada.objects.none()


def _usuario_puede_ver_jornada(user, jornada):
    if user.is_superuser or user.rol in ('ADMIN', 'GERENTE_CAMPO'):
        return True
    if user.rol == 'JEFE_CAMPO':
        return jornada.creado_por_id == user.id or jornada.iniciada_por_id == user.id
    if user.rol == 'EMPLEADO_CAMPO':
        return jornada.planillero_id == user.id
    return False


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def panel_jefe(request):
    if request.user.is_superuser or request.user.rol in ('ADMIN', 'GERENTE_CAMPO'):
        mis_cuadrillas = Cuadrilla.objects.all()
    else:
        mis_cuadrillas = Cuadrilla.objects.filter(jefe_cuadrilla=request.user)
        if not mis_cuadrillas.exists():
            mis_cuadrillas = Cuadrilla.objects.all()

    hoy = timezone.now().date()
    jornadas_hoy = _jornadas_visibles_para(request.user).filter(
        fecha=hoy
    ).select_related('cuadrilla', 'cuartel', 'planillero')

    context = {
        'cuadrillas': mis_cuadrillas,
        'jornadas_hoy': jornadas_hoy,
        'fecha_hoy': hoy,
    }
    return render(request, 'core/panel_jefe.html', context)


@login_required
@rol_requerido(roles_permitidos=['ADMIN', 'GERENTE_CAMPO', 'JEFE_CAMPO', 'EMPLEADO_CAMPO'])
def lista_jornadas(request):
    jornadas = _jornadas_visibles_para(request.user).select_related(
        'cuadrilla', 'cuadrilla__jefe_cuadrilla', 'temporada', 'cuartel', 'planillero', 'creado_por', 'iniciada_por'
    ).order_by('-fecha', '-id')
    puede_crear_jornada = request.user.is_superuser or request.user.rol in ROLES_COSECHA_TERRENO
    return render(request, 'core/jornadas_list.html', {
        'jornadas': jornadas,
        'puede_crear_jornada': puede_crear_jornada,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def crear_jornada(request):
    """Al crear/iniciar una jornada redirige directamente a la página de asistencia
    de la cuadrilla asignada con botón 'Confirmar Inicio'."""
    if request.method == 'POST':
        form = JornadaForm(request.POST, user=request.user)
        if form.is_valid():
            jornada = form.save(commit=False)
            jornada.estado = 'PENDIENTE'
            jornada.creado_por = request.user
            jornada.save()
            messages.info(request, 'Asigna el planillero, toma la asistencia de entrada y pulsa "Confirmar Inicio".')
            return redirect('iniciar_jornada_asistencia', jornada_pk=jornada.pk)
        else:
            messages.error(request, 'Por favor corrige los errores del formulario.')
    else:
        form = JornadaForm(user=request.user, initial={'fecha': timezone.now().date()})
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': 'Iniciar Nueva Jornada', 'url_cancelar': 'lista_jornadas'
    })


@login_required
@rol_requerido(roles_permitidos=['ADMIN', 'GERENTE_CAMPO', 'JEFE_CAMPO', 'EMPLEADO_CAMPO'])
def detalle_jornada(request, pk):
    jornada = get_object_or_404(
        Jornada.objects.select_related('cuadrilla', 'temporada', 'cuartel', 'planillero', 'creado_por', 'iniciada_por', 'validada_por'),
        pk=pk,
    )
    if not _usuario_puede_ver_jornada(request.user, jornada):
        messages.warning(request, 'No tienes permisos para ver esta jornada.')
        if request.user.rol == 'EMPLEADO_CAMPO':
            return redirect('panel_empleado_campo')
        return redirect('lista_jornadas')

    asistencias = jornada.asistencias.select_related('trabajador').all()
    producciones = jornada.producciones.select_related('trabajador', 'collera', 'cuartel', 'registrado_por').all()
    asignaciones = jornada.asignaciones.select_related('trabajador', 'collera', 'labor', 'cuartel').all()
    calidades = jornada.controles_calidad.select_related('cuartel').all()
    observaciones = jornada.observaciones.select_related('creado_por').all()

    total_kilos = producciones.aggregate(total=Sum('kilos'))['total'] or 0
    total_capachos = producciones.aggregate(total=Sum('capachos'))['total'] or 0
    total_presentes = asistencias.filter(estado='PRESENTE').count()

    puede_operar_jornada = request.user.is_superuser or request.user.rol in ROLES_COSECHA_TERRENO
    puede_editar_capachos = request.user.is_superuser or request.user.rol == 'GERENTE_CAMPO'

    context = {
        'jornada': jornada,
        'asistencias': asistencias,
        'producciones': producciones,
        'asignaciones': asignaciones,
        'calidades': calidades,
        'observaciones': observaciones,
        'total_kilos': total_kilos,
        'total_capachos': total_capachos,
        'total_presentes': total_presentes,
        'puede_operar_jornada': puede_operar_jornada,
        'puede_editar_capachos': puede_editar_capachos,
    }
    return render(request, 'core/jornada_detalle.html', context)


@login_required
@rol_requerido(roles_permitidos=['GERENTE_CAMPO'])
def editar_capachos_jornada(request, jornada_pk):
    """Página exclusiva para el Gerente de Campo para corregir o ajustar los capachos registrados en una jornada."""
    jornada = get_object_or_404(
        Jornada.objects.select_related('cuadrilla', 'temporada', 'cuartel', 'planillero'),
        pk=jornada_pk,
    )
    producciones = list(
        jornada.producciones.select_related('trabajador', 'cuartel', 'registrado_por')
        .filter(collera__isnull=True)
        .order_by('trabajador__last_name', 'trabajador__first_name', 'id')
    )
    trabajadores_cuadrilla = jornada.cuadrilla.trabajadores.filter(is_active=True).order_by('first_name', 'last_name')
    cuarteles = Cuartel.objects.select_related('huerto', 'huerto__predio').order_by('huerto__predio__nombre', 'nombre')

    if request.method == 'POST':
        accion = request.POST.get('accion', 'actualizar')
        if accion == 'agregar':
            trab_id = request.POST.get('nuevo_trabajador_id', '').strip()
            cuart_id = request.POST.get('nuevo_cuartel_id', '').strip()
            cap_raw = request.POST.get('nuevo_capachos', '').strip()
            try:
                cap_num = int(cap_raw)
            except (TypeError, ValueError):
                cap_num = 0
            trab = trabajadores_cuadrilla.filter(pk=trab_id).first() if trab_id.isdigit() else None
            cuart = Cuartel.objects.filter(pk=cuart_id).first() if cuart_id.isdigit() else jornada.cuartel
            if not trab:
                messages.error(request, 'Selecciona un trabajador válido de la cuadrilla.')
            elif not cuart:
                messages.error(request, 'Selecciona un cuartel válido.')
            elif cap_num < 1:
                messages.error(request, 'Debes ingresar al menos 1 capacho.')
            else:
                prod_ex = Produccion.objects.filter(
                    jornada=jornada,
                    trabajador=trab,
                    cuartel=cuart,
                    collera__isnull=True,
                    registrado_por=request.user,
                ).first()
                if prod_ex:
                    prod_ex.capachos += cap_num
                    prod_ex.save()
                else:
                    Produccion.objects.create(
                        jornada=jornada,
                        trabajador=trab,
                        cuartel=cuart,
                        capachos=cap_num,
                        registrado_por=request.user,
                    )
                messages.success(
                    request,
                    f'Se agregaron {cap_num} capacho(s) ({Decimal(cap_num) * Produccion.PESO_CAPACHO_KG:.2f} kg) para {trab.get_full_name() or trab.rut}.',
                )
            return redirect('editar_capachos_jornada', jornada_pk=jornada.pk)

        actualizados = 0
        eliminados = 0
        for p in producciones:
            val_raw = request.POST.get(f'capachos_{p.id}', '').strip()
            if val_raw == '':
                continue
            try:
                nuevo_cap = int(val_raw)
            except ValueError:
                continue
            if nuevo_cap < 0:
                continue
            if nuevo_cap == 0:
                p.delete()
                eliminados += 1
            elif nuevo_cap != p.capachos:
                p.capachos = nuevo_cap
                p.save()  # Recalcula kilos = capachos * 4.50 automáticamente
                actualizados += 1

        partes = []
        if actualizados:
            partes.append(f'{actualizados} registro(s) actualizado(s)')
        if eliminados:
            partes.append(f'{eliminados} registro(s) eliminado(s) por quedar en 0')
        if partes:
            messages.success(request, 'Capachos ajustados: ' + ' y '.join(partes) + '.')
        else:
            messages.info(request, 'No se realizaron cambios en los capachos.')
        return redirect('detalle_jornada', pk=jornada.pk)

    total_capachos = sum(p.capachos for p in producciones)
    total_kilos = sum(p.kilos for p in producciones)

    return render(request, 'core/editar_capachos_jornada.html', {
        'jornada': jornada,
        'producciones': producciones,
        'trabajadores_cuadrilla': trabajadores_cuadrilla,
        'cuarteles': cuarteles,
        'total_capachos': total_capachos,
        'total_kilos': total_kilos,
        'peso_capacho': Produccion.PESO_CAPACHO_KG,
    })


def _parse_hora(valor):
    if not valor:
        return None
    for fmt in ('%H:%M', '%H:%M:%S'):
        try:
            return datetime.strptime(valor.strip(), fmt).time()
        except ValueError:
            continue
    return None


def _calcular_horas(hora_entrada, hora_salida):
    if not hora_entrada or not hora_salida:
        return Decimal('0.0')
    dt_in = datetime.combine(datetime.today(), hora_entrada)
    dt_out = datetime.combine(datetime.today(), hora_salida)
    diff_sec = (dt_out - dt_in).total_seconds()
    if diff_sec <= 0:
        return Decimal('0.0')
    return Decimal(str(round(diff_sec / 3600.0, 1)))


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def asistencia_jornada(request, jornada_pk, modo='inicio'):
    """Página simplificada de asistencia:
    - modo='inicio': Asigna planillero, toma asistencia de entrada y 'Confirmar Inicio' (pasa a INICIADA).
    - modo='editar': Permite volver a entrar durante la jornada para atrasos o cambiar planillero.
    - modo='termino': Registra salida, calcula horas trabajadas automáticamente y 'Confirmar Término' (pasa a TERMINADA).
    """
    jornada = get_object_or_404(Jornada, pk=jornada_pk)
    if not _usuario_puede_ver_jornada(request.user, jornada):
        messages.warning(request, 'No tienes permisos para operar esta jornada.')
        return redirect('lista_jornadas')
    if jornada.estado == 'TERMINADA':
        messages.error(request, 'Esta jornada ya se encuentra terminada y no puede modificarse.')
        return redirect('detalle_jornada', pk=jornada_pk)

    if modo == 'inicio' and jornada.estado == 'INICIADA':
        return redirect('editar_jornada_asistencia', jornada_pk=jornada_pk)

    trabajadores = jornada.cuadrilla.trabajadores.all().order_by('first_name', 'last_name')
    planilleros = Usuario.objects.filter(rol='EMPLEADO_CAMPO', is_active=True).order_by('first_name', 'last_name')

    # Ajuste de -1 hora para coincidir exactamente con horario chileno (UTC-4)
    hora_actual_str = (timezone.localtime() - timedelta(hours=1)).strftime('%H:%M')

    if request.method == 'POST':
        if modo in ('inicio', 'editar') and 'planillero_id' in request.POST:
            planillero_raw = request.POST.get('planillero_id', '').strip()
            if planillero_raw.isdigit():
                jornada.planillero = planilleros.filter(pk=int(planillero_raw)).first()
            else:
                jornada.planillero = None

        for t in trabajadores:
            esta_presente = request.POST.get(f'presente_{t.id}') == '1'
            estado = 'PRESENTE' if esta_presente else 'AUSENTE'
            hora_ent_raw = request.POST.get(f'hora_{t.id}', '').strip()
            hora_sal_raw = request.POST.get(f'hora_salida_{t.id}', '').strip()
            atraso_raw = request.POST.get(f'atraso_{t.id}', '0').strip() or '0'

            try:
                atraso_min = max(0, int(atraso_raw))
            except ValueError:
                atraso_min = 0

            hora_ent = _parse_hora(hora_ent_raw) if esta_presente else None
            hora_sal = _parse_hora(hora_sal_raw) if (modo == 'termino' and esta_presente) else None

            # Cálculo 100% automático de horas trabajadas (sin ingreso manual)
            if modo == 'termino' and esta_presente and hora_ent and hora_sal:
                horas_val = _calcular_horas(hora_ent, hora_sal)
            else:
                horas_val = Decimal('0.0')

            defaults = {
                'estado': estado,
                'hora_llegada': hora_ent,
                'atraso_minutos': atraso_min if esta_presente else 0,
                'horas_trabajadas': horas_val,
            }
            if modo == 'termino':
                defaults['hora_salida'] = hora_sal

            Asistencia.objects.update_or_create(
                jornada=jornada,
                trabajador=t,
                defaults=defaults,
            )

        if modo == 'inicio':
            jornada.estado = 'INICIADA'
            jornada.iniciada_por = request.user
            jornada.save(update_fields=['estado', 'iniciada_por', 'planillero'])
            extra_plan = f' · Planillero: {jornada.planillero.get_full_name() or jornada.planillero.rut}' if jornada.planillero else ''
            messages.success(request, f'Inicio de jornada ({jornada.fecha}) confirmado con asistencia de entrada.{extra_plan}')
        elif modo == 'editar':
            jornada.save(update_fields=['planillero'])
            messages.success(request, f'Asistencia y atrasos actualizados para la jornada ({jornada.fecha}).')
        else:
            jornada.estado = 'TERMINADA'
            jornada.validada_por = request.user
            jornada.fecha_validacion = timezone.now()
            jornada.save(update_fields=['estado', 'validada_por', 'fecha_validacion'])
            messages.success(request, f'Término de jornada ({jornada.fecha}) confirmado con horas calculadas automáticamente.')

        return redirect('detalle_jornada', pk=jornada_pk)

    asistencias_existentes = {a.trabajador_id: a for a in jornada.asistencias.all()}
    contexto_trabajadores = []
    for t in trabajadores:
        a = asistencias_existentes.get(t.id)
        if a:
            presente = (a.estado == 'PRESENTE')
            hora_in = a.hora_llegada.strftime('%H:%M') if a.hora_llegada else ''
            hora_out = a.hora_salida.strftime('%H:%M') if a.hora_salida else (hora_actual_str if (modo == 'termino' and presente) else '')
            atraso = a.atraso_minutos
        else:
            presente = True if modo == 'inicio' else False
            hora_in = hora_actual_str if presente else ''
            hora_out = hora_actual_str if (modo == 'termino' and presente) else ''
            atraso = 0

        horas_auto = _calcular_horas(_parse_hora(hora_in), _parse_hora(hora_out)) if (modo == 'termino' and presente and hora_in and hora_out) else Decimal('0.0')
        contexto_trabajadores.append({
            'trabajador': t,
            'presente': presente,
            'estado': 'PRESENTE' if presente else 'AUSENTE',
            'hora_llegada': hora_in,
            'hora_salida': hora_out,
            'atraso_minutos': atraso,
            'horas_trabajadas': horas_auto,
        })

    return render(request, 'core/asistencia_form.html', {
        'jornada': jornada,
        'modo': modo,
        'hora_actual': hora_actual_str,
        'trabajadores_ctx': contexto_trabajadores,
        'planilleros': planilleros,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def registrar_asistencia(request, jornada_pk):
    jornada = get_object_or_404(Jornada, pk=jornada_pk)
    if not _usuario_puede_ver_jornada(request.user, jornada):
        messages.warning(request, 'No tienes permisos para operar esta jornada.')
        return redirect('lista_jornadas')
    if jornada.estado == 'PENDIENTE':
        return redirect('iniciar_jornada_asistencia', jornada_pk=jornada_pk)
    if jornada.estado == 'INICIADA':
        return redirect('editar_jornada_asistencia', jornada_pk=jornada_pk)
    return redirect('detalle_jornada', pk=jornada_pk)


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def validar_jornada(request, pk):
    """Redirige al flujo de asistencia de inicio o término según el estado de la jornada."""
    jornada = get_object_or_404(Jornada, pk=pk)
    if not _usuario_puede_ver_jornada(request.user, jornada):
        messages.warning(request, 'No tienes permisos para operar esta jornada.')
        return redirect('lista_jornadas')
    if jornada.estado == 'PENDIENTE':
        return redirect('iniciar_jornada_asistencia', jornada_pk=pk)
    elif jornada.estado == 'INICIADA':
        return redirect('terminar_jornada_asistencia', jornada_pk=pk)
    return redirect('detalle_jornada', pk=pk)


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def registrar_produccion(request, jornada_pk):
    jornada = get_object_or_404(Jornada, pk=jornada_pk)
    if not _usuario_puede_ver_jornada(request.user, jornada):
        messages.warning(request, 'No tienes permisos para operar esta jornada.')
        return redirect('lista_jornadas')
    if jornada.estado == 'TERMINADA':
        messages.error(request, 'No se puede modificar una jornada terminada.')
        return redirect('detalle_jornada', pk=jornada_pk)

    if request.method == 'POST':
        form = ProduccionForm(request.POST, jornada=jornada)
        if form.is_valid():
            prod = form.save(commit=False)
            prod.jornada = jornada
            prod.registrado_por = request.user
            prod.save()
            messages.success(
                request,
                f'Producción registrada: {prod.capachos} capacho(s) ({prod.kilos} kg) para {prod.trabajador.get_full_name() or prod.trabajador.rut}.',
            )
            return redirect('detalle_jornada', pk=jornada_pk)
    else:
        form = ProduccionForm(jornada=jornada)

    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': f'Registrar Capachos (4,5 kg) - {jornada.fecha}',
        'url_cancelar_pk': ('detalle_jornada', jornada_pk),
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def asignar_labor(request, jornada_pk):
    jornada = get_object_or_404(Jornada, pk=jornada_pk)
    if jornada.estado == 'TERMINADA':
        messages.error(request, 'No se puede modificar una jornada terminada.')
        return redirect('detalle_jornada', pk=jornada_pk)

    if request.method == 'POST':
        form = AsignacionLaborForm(request.POST)
        if form.is_valid():
            asig = form.save(commit=False)
            asig.jornada = jornada
            asig.save()
            messages.success(request, 'Labor asignada.')
            return redirect('detalle_jornada', pk=jornada_pk)
    else:
        form = AsignacionLaborForm()

    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': f'Asignar Labor - {jornada.fecha}',
        'url_cancelar_pk': ('detalle_jornada', jornada_pk),
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def registrar_calidad(request, jornada_pk):
    jornada = get_object_or_404(Jornada, pk=jornada_pk)
    if not _usuario_puede_ver_jornada(request.user, jornada):
        messages.warning(request, 'No tienes permisos para operar esta jornada.')
        return redirect('lista_jornadas')
    if jornada.estado == 'TERMINADA':
        messages.error(request, 'No se puede modificar una jornada terminada.')
        return redirect('detalle_jornada', pk=jornada_pk)

    if request.method == 'POST':
        form = ControlCalidadForm(request.POST)
        if form.is_valid():
            ctrl = form.save(commit=False)
            ctrl.jornada = jornada
            ctrl.save()
            messages.success(request, 'Control de calidad registrado.')
            return redirect('detalle_jornada', pk=jornada_pk)
    else:
        form = ControlCalidadForm()

    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': f'Control de Calidad - {jornada.fecha}',
        'url_cancelar_pk': ('detalle_jornada', jornada_pk),
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def agregar_observacion(request, jornada_pk):
    jornada = get_object_or_404(Jornada, pk=jornada_pk)
    if not _usuario_puede_ver_jornada(request.user, jornada):
        messages.warning(request, 'No tienes permisos para operar esta jornada.')
        return redirect('lista_jornadas')
    if jornada.estado == 'TERMINADA':
        messages.error(request, 'No se pueden agregar observaciones a una jornada terminada.')
        return redirect('detalle_jornada', pk=jornada_pk)
    if request.method == 'POST':
        form = ObservacionForm(request.POST)
        if form.is_valid():
            obs = form.save(commit=False)
            obs.jornada = jornada
            obs.creado_por = request.user
            obs.save()
            messages.success(request, 'Observación agregada.')
            return redirect('detalle_jornada', pk=jornada_pk)
    else:
        form = ObservacionForm()
    return render(request, 'core/generico_form.html', {
        'form': form, 'titulo': f'Nueva Observación - {jornada.fecha}',
        'url_cancelar_pk': ('detalle_jornada', jornada_pk),
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_COSECHA_TERRENO)
def eliminar_observacion(request, pk):
    obs = get_object_or_404(Observacion, pk=pk)
    if not _usuario_puede_ver_jornada(request.user, obs.jornada):
        messages.warning(request, 'No tienes permisos para operar esta jornada.')
        return redirect('lista_jornadas')
    jornada_pk = obs.jornada.pk
    if request.method == 'POST' and obs.jornada.estado != 'TERMINADA':
        obs.delete()
        messages.success(request, 'Observación eliminada.')
    return redirect('detalle_jornada', pk=jornada_pk)


# =====================================================================
# PANEL EMPLEADO DE CAMPO (SUS TAREAS ASIGNADAS Y JORNADAS DE PLANILLERO)
# =====================================================================

@login_required
@rol_requerido(roles_permitidos=['EMPLEADO_CAMPO', 'JEFE_CAMPO', 'GERENTE_CAMPO', 'ADMIN'])
def panel_empleado_campo(request):
    """Muestra al EmpleadoCampo sus labores activas pendientes y las jornadas donde es Planillero."""
    labores_directas = AsignacionEmpleadoLabor.objects.filter(
        empleado=request.user, completada=False
    ).select_related('labor', 'cuartel', 'cuartel__huerto', 'cuartel__huerto__predio')

    mis_completadas_count = AsignacionEmpleadoLabor.objects.filter(
        empleado=request.user, completada=True
    ).count()

    jornadas_planillero = Jornada.objects.filter(
        planillero=request.user
    ).select_related('cuadrilla', 'cuartel', 'temporada').order_by('-fecha', '-id')[:10]

    labores_jornada = AsignacionLabor.objects.filter(
        trabajador=request.user
    ).select_related('labor', 'cuartel', 'jornada').order_by('-jornada__fecha')[:10]

    temporada_activa = Temporada.objects.filter(activa=True).first()
    mi_contrato = Contrato.objects.filter(usuario=request.user).first()

    return render(request, 'core/panel_empleado_campo.html', {
        'labores_directas': labores_directas,
        'mis_completadas_count': mis_completadas_count,
        'jornadas_planillero': jornadas_planillero,
        'labores_jornada': labores_jornada,
        'temporada_activa': temporada_activa,
        'mi_contrato': mi_contrato,
    })


@login_required
@rol_requerido(roles_permitidos=['EMPLEADO_CAMPO', 'JEFE_CAMPO', 'GERENTE_CAMPO', 'ADMIN'])
def terminar_labor_empleado(request, pk):
    """Marca una labor asignada como terminada: la quita de Labores activas y la envía al Historial."""
    asignacion = get_object_or_404(AsignacionEmpleadoLabor, pk=pk)
    es_dueno = (asignacion.empleado_id == request.user.id)
    es_jefe_o_sup = request.user.is_superuser or request.user.rol in ROLES_COSECHA_TERRENO

    if not (es_dueno or es_jefe_o_sup):
        messages.warning(request, 'No tienes permisos para finalizar la labor de otro empleado.')
        return redirect('panel_empleado_campo')

    if request.method == 'POST':
        asignacion.completada = True
        asignacion.fecha_termino = timezone.now()
        asignacion.save(update_fields=['completada', 'fecha_termino'])
        messages.success(
            request,
            f'Labor "{asignacion.labor.nombre}" marcada como terminada y registrada en el historial.',
        )

    if request.user.rol == 'EMPLEADO_CAMPO' and not request.user.is_superuser:
        return redirect('panel_empleado_campo')
    return redirect('lista_labores')


# =====================================================================
# PANELES DE SOLO LECTURA (TRABAJADOR Y CONTRATISTA)
# =====================================================================

@login_required
@rol_requerido(roles_permitidos=['TRABAJADOR', 'ADMIN'])
def panel_trabajador(request):
    user = request.user
    hoy = timezone.now().date()
    asistencia_hoy = Asistencia.objects.filter(trabajador=user, jornada__fecha=hoy).first()

    mi_produccion = Produccion.objects.filter(trabajador=user).aggregate(
        total_capachos=Sum('capachos'), total_kilos=Sum('kilos'), total_bandejas=Sum('bandejas'), total_bins=Sum('bins')
    )
    total_horas = Asistencia.objects.filter(trabajador=user).aggregate(total=Sum('horas_trabajadas'))['total'] or Decimal('0.0')
    total_kilos = mi_produccion['total_kilos'] or Decimal('0.0')
    total_capachos = mi_produccion['total_capachos'] or 0
    rendimiento_personal = round(float(total_kilos) / float(total_horas), 1) if total_horas > 0 else 0
    capachos_por_hora = round(float(total_capachos) / float(total_horas), 1) if total_horas > 0 else 0

    historial_asistencia = Asistencia.objects.filter(
        trabajador=user
    ).select_related('jornada', 'jornada__cuartel').order_by('-jornada__fecha')[:10]

    cuartel_hoy = asistencia_hoy.jornada.cuartel if (asistencia_hoy and asistencia_hoy.jornada.cuartel) else None

    context = {
        'asistencia_hoy': asistencia_hoy,
        'cuartel_hoy': cuartel_hoy,
        'mi_produccion': mi_produccion,
        'total_horas': total_horas,
        'rendimiento_personal': rendimiento_personal,
        'capachos_por_hora': capachos_por_hora,
        'historial_asistencia': historial_asistencia,
    }
    return render(request, 'core/panel_trabajador.html', context)


@login_required
@rol_requerido(roles_permitidos=['CONTRATISTA', 'ADMIN'])
def panel_contratista(request):
    """Vista informativa de solo lectura para Contratistas (trabajadores individuales)."""
    temporada_activa = Temporada.objects.filter(activa=True).first()

    if request.user.rol == 'CONTRATISTA':
        mis_trabajadores = Usuario.objects.filter(
            contratista=request.user, rol='TRABAJADOR'
        ).order_by('last_name', 'first_name')
        trabajadores_ids = list(mis_trabajadores.values_list('id', flat=True))
        producciones_qs = Produccion.objects.filter(trabajador_id__in=trabajadores_ids)
        jornadas_recientes = Jornada.objects.filter(
            Q(asistencias__trabajador_id__in=trabajadores_ids) | Q(producciones__trabajador_id__in=trabajadores_ids)
        ).select_related('cuadrilla', 'temporada', 'cuartel').distinct().order_by('-fecha')[:15]
    else:
        mis_trabajadores = Usuario.objects.filter(rol='TRABAJADOR').select_related('contratista').order_by('last_name', 'first_name')
        producciones_qs = Produccion.objects.filter(trabajador__isnull=False)
        jornadas_recientes = Jornada.objects.select_related('cuadrilla', 'temporada', 'cuartel').order_by('-fecha')[:15]

    produccion_resumen = producciones_qs.aggregate(
        total_capachos=Sum('capachos'),
        total_kilos=Sum('kilos'),
        total_bandejas=Sum('bandejas'),
        total_bins=Sum('bins'),
    )
    mi_contrato = Contrato.objects.filter(usuario=request.user).first()

    context = {
        'temporada_activa': temporada_activa,
        'mis_trabajadores': mis_trabajadores,
        'jornadas_recientes': jornadas_recientes,
        'produccion_resumen': produccion_resumen,
        'total_trabajadores': mis_trabajadores.count(),
        'mi_contrato': mi_contrato,
    }
    return render(request, 'core/panel_contratista.html', context)


# =====================================================================
# REPORTES Y EXPORTACIÓN PDF (SOLO JEFES, GERENTES Y ADMIN)
# =====================================================================

def _texto_periodo(fecha_desde, fecha_hasta):
    if fecha_desde and fecha_hasta:
        return f"Período: {fecha_desde} al {fecha_hasta}"
    if fecha_desde:
        return f"Desde: {fecha_desde}"
    if fecha_hasta:
        return f"Hasta: {fecha_hasta}"
    return "Período: Histórico completo"


def _datos_reporte_produccion(fecha_desde, fecha_hasta):
    producciones = Produccion.objects.filter(trabajador__isnull=False).select_related(
        'jornada', 'trabajador', 'cuartel', 'cuartel__huerto'
    )
    if fecha_desde:
        producciones = producciones.filter(jornada__fecha__gte=fecha_desde)
    if fecha_hasta:
        producciones = producciones.filter(jornada__fecha__lte=fecha_hasta)

    totales = producciones.aggregate(
        total_capachos=Sum('capachos'),
        total_kilos=Sum('kilos'),
        total_bandejas=Sum('bandejas'),
        total_bins=Sum('bins'),
    )
    por_cuartel = producciones.values(
        'cuartel__nombre', 'cuartel__huerto__tipo_fruta', 'cuartel__variedad_fruta'
    ).annotate(
        capachos=Sum('capachos'), kilos=Sum('kilos'), bandejas=Sum('bandejas')
    ).order_by('-kilos')
    return producciones, totales, por_cuartel


def _datos_reporte_asistencia(fecha_desde, fecha_hasta):
    asistencias = Asistencia.objects.select_related('jornada', 'trabajador')
    if fecha_desde:
        asistencias = asistencias.filter(jornada__fecha__gte=fecha_desde)
    if fecha_hasta:
        asistencias = asistencias.filter(jornada__fecha__lte=fecha_hasta)

    total = asistencias.count()
    presentes = asistencias.filter(estado='PRESENTE').count()
    ausentes = asistencias.filter(estado='AUSENTE').count()
    justificados = asistencias.filter(estado='JUSTIFICADO').count()
    porcentaje = round((presentes / total * 100), 1) if total > 0 else 0

    por_trabajador = asistencias.values(
        'trabajador__first_name', 'trabajador__last_name', 'trabajador__rut'
    ).annotate(
        dias_presente=Count('id', filter=Q(estado='PRESENTE')),
        dias_ausente=Count('id', filter=Q(estado='AUSENTE')),
        total_atrasos=Sum('atraso_minutos'),
        promedio_horas=Avg('horas_trabajadas'),
    ).order_by('trabajador__last_name', 'trabajador__first_name')
    return total, presentes, ausentes, justificados, porcentaje, por_trabajador


def _datos_reporte_rendimiento(fecha_desde, fecha_hasta):
    producciones = Produccion.objects.filter(trabajador__isnull=False).select_related(
        'jornada', 'trabajador', 'trabajador__contratista'
    )
    asistencias = Asistencia.objects.select_related('jornada', 'trabajador')
    if fecha_desde:
        producciones = producciones.filter(jornada__fecha__gte=fecha_desde)
        asistencias = asistencias.filter(jornada__fecha__gte=fecha_desde)
    if fecha_hasta:
        producciones = producciones.filter(jornada__fecha__lte=fecha_hasta)
        asistencias = asistencias.filter(jornada__fecha__lte=fecha_hasta)

    por_trabajador = []
    trabajadores_con_produccion = producciones.values(
        'trabajador__id',
        'trabajador__first_name',
        'trabajador__last_name',
        'trabajador__contratista__first_name',
        'trabajador__contratista__last_name',
    ).annotate(total_capachos=Sum('capachos'), total_kilos=Sum('kilos'))

    for t in trabajadores_con_produccion:
        horas = asistencias.filter(
            trabajador_id=t['trabajador__id']
        ).aggregate(total=Sum('horas_trabajadas'))['total'] or Decimal('0.0')
        capachos_t = t['total_capachos'] or 0
        rendimiento = round(float(t['total_kilos']) / float(horas), 1) if horas > 0 else 0
        cap_hr = round(float(capachos_t) / float(horas), 1) if horas > 0 else 0
        cont_nom = f"{t['trabajador__contratista__first_name'] or ''} {t['trabajador__contratista__last_name'] or ''}".strip()
        por_trabajador.append({
            'nombre': f"{t['trabajador__first_name']} {t['trabajador__last_name']}",
            'contratista': cont_nom or 'Directo',
            'capachos': capachos_t,
            'kilos': t['total_kilos'],
            'horas': horas,
            'rendimiento': rendimiento,
            'capachos_hr': cap_hr,
        })

    por_trabajador.sort(key=lambda x: x['rendimiento'], reverse=True)

    por_contratista = producciones.filter(
        trabajador__contratista__isnull=False
    ).values(
        'trabajador__contratista__first_name', 'trabajador__contratista__last_name'
    ).annotate(total_capachos=Sum('capachos'), total_kilos=Sum('kilos')).order_by('-total_kilos')

    por_cuadrilla = producciones.values(
        'jornada__cuadrilla__nombre'
    ).annotate(total_capachos=Sum('capachos'), total_kilos=Sum('kilos')).order_by('-total_kilos')

    return por_trabajador, por_contratista, por_cuadrilla


@login_required
@rol_requerido(roles_permitidos=ROLES_REPORTES)
def reportes_vista(request):
    return render(request, 'core/reportes_menu.html')


@login_required
@rol_requerido(roles_permitidos=ROLES_REPORTES)
def reporte_produccion(request):
    fecha_desde = request.GET.get('desde', '')
    fecha_hasta = request.GET.get('hasta', '')
    producciones, totales, por_cuartel = _datos_reporte_produccion(fecha_desde, fecha_hasta)

    return render(request, 'core/reporte_produccion.html', {
        'producciones': producciones.order_by('-jornada__fecha')[:100],
        'totales': totales,
        'por_cuartel': por_cuartel,
        'fecha_desde': fecha_desde,
        'fecha_hasta': fecha_hasta,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_REPORTES)
def reporte_produccion_pdf(request):
    fecha_desde = request.GET.get('desde', '')
    fecha_hasta = request.GET.get('hasta', '')
    producciones, totales, por_cuartel = _datos_reporte_produccion(fecha_desde, fecha_hasta)

    kpis = [
        ("Total Capachos (4,5 kg)", f"{totales['total_capachos'] or 0}"),
        ("Total Kilos", f"{totales['total_kilos'] or 0} kg"),
        ("Peso por Capacho", "4,5 kg"),
    ]
    rows_cuartel = [
        [
            c['cuartel__nombre'],
            f"{c['cuartel__huerto__tipo_fruta']} ({c['cuartel__variedad_fruta']})",
            str(c['capachos'] or 0),
            f"{c['kilos']} kg",
        ]
        for c in por_cuartel
    ]
    rows_detalle = [
        [
            str(p.jornada.fecha),
            p.trabajador.get_full_name() or p.trabajador.rut,
            p.cuartel.nombre,
            str(p.capachos),
            f"{p.kilos} kg",
        ]
        for p in producciones.order_by('-jornada__fecha')[:120]
    ]
    secciones = [
        {
            "titulo": "Distribución de Producción por Cuartel (Capachos de 4,5 kg)",
            "headers": ["Cuartel", "Fruta / Variedad", "Capachos", "Kilos"],
            "rows": rows_cuartel,
            "widths": [0.30, 0.34, 0.16, 0.20],
        },
        {
            "titulo": "Detalle de Cosecha Individual (Capachos de 4,5 kg)",
            "headers": ["Fecha", "Trabajador", "Cuartel", "Capachos", "Kilos"],
            "rows": rows_detalle,
            "widths": [0.15, 0.32, 0.26, 0.12, 0.15],
        },
    ]
    return generar_respuesta_pdf(
        filename="reporte_produccion_agrokodit.pdf",
        titulo="Reporte de Producción y Cosecha",
        subtitulo=_texto_periodo(fecha_desde, fecha_hasta),
        kpis=kpis,
        secciones=secciones,
    )


@login_required
@rol_requerido(roles_permitidos=ROLES_REPORTES)
def reporte_asistencia(request):
    fecha_desde = request.GET.get('desde', '')
    fecha_hasta = request.GET.get('hasta', '')
    total, presentes, ausentes, justificados, porcentaje, por_trabajador = _datos_reporte_asistencia(fecha_desde, fecha_hasta)

    return render(request, 'core/reporte_asistencia.html', {
        'total': total,
        'presentes': presentes,
        'ausentes': ausentes,
        'justificados': justificados,
        'porcentaje': porcentaje,
        'por_trabajador': por_trabajador,
        'fecha_desde': fecha_desde,
        'fecha_hasta': fecha_hasta,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_REPORTES)
def reporte_asistencia_pdf(request):
    fecha_desde = request.GET.get('desde', '')
    fecha_hasta = request.GET.get('hasta', '')
    total, presentes, ausentes, justificados, porcentaje, por_trabajador = _datos_reporte_asistencia(fecha_desde, fecha_hasta)

    kpis = [
        ("Registros", str(total)),
        ("Presentes", str(presentes)),
        ("Ausentes", str(ausentes)),
        ("% Presentismo", f"{porcentaje}%"),
    ]
    rows_trab = [
        [
            f"{t['trabajador__first_name']} {t['trabajador__last_name']}",
            t['trabajador__rut'],
            str(t['dias_presente']),
            str(t['dias_ausente']),
            f"{t['total_atrasos'] or 0} min",
            f"{(t['promedio_horas'] or 0):.1f} hrs",
        ]
        for t in por_trabajador
    ]
    secciones = [
        {
            "titulo": "Resumen de Asistencia por Trabajador",
            "headers": ["Trabajador", "RUT", "Presentes", "Ausentes", "Atrasos", "Prom. Hrs/Día"],
            "rows": rows_trab,
            "widths": [0.28, 0.18, 0.12, 0.12, 0.14, 0.16],
        }
    ]
    return generar_respuesta_pdf(
        filename="reporte_asistencia_agrokodit.pdf",
        titulo="Reporte de Asistencia y Atrasos",
        subtitulo=_texto_periodo(fecha_desde, fecha_hasta),
        kpis=kpis,
        secciones=secciones,
    )


@login_required
@rol_requerido(roles_permitidos=ROLES_REPORTES)
def reporte_rendimiento(request):
    fecha_desde = request.GET.get('desde', '')
    fecha_hasta = request.GET.get('hasta', '')
    por_trabajador, por_contratista, por_cuadrilla = _datos_reporte_rendimiento(fecha_desde, fecha_hasta)

    return render(request, 'core/reporte_rendimiento.html', {
        'por_trabajador': por_trabajador,
        'por_contratista': por_contratista,
        'por_cuadrilla': por_cuadrilla,
        'fecha_desde': fecha_desde,
        'fecha_hasta': fecha_hasta,
    })


@login_required
@rol_requerido(roles_permitidos=ROLES_REPORTES)
def reporte_rendimiento_pdf(request):
    fecha_desde = request.GET.get('desde', '')
    fecha_hasta = request.GET.get('hasta', '')
    por_trabajador, por_contratista, por_cuadrilla = _datos_reporte_rendimiento(fecha_desde, fecha_hasta)

    total_caps = sum(int(t['capachos']) for t in por_trabajador)
    total_k = sum(float(t['kilos']) for t in por_trabajador)
    total_h = sum(float(t['horas']) for t in por_trabajador)
    prom_global = round(total_k / total_h, 1) if total_h > 0 else 0

    kpis = [
        ("Total Capachos (4,5 kg)", str(total_caps)),
        ("Total Kilos", f"{total_k:.1f} kg"),
        ("Total Horas", f"{total_h:.1f} hrs"),
        ("Rendimiento Promedio", f"{prom_global} kg/hr"),
    ]
    rows_trab = [
        [str(i), t['nombre'], t['contratista'], str(t['capachos']), f"{t['kilos']} kg", f"{t['horas']} h", f"{t['rendimiento']} kg/h"]
        for i, t in enumerate(por_trabajador, start=1)
    ]
    rows_cont = [
        [f"{c['trabajador__contratista__first_name']} {c['trabajador__contratista__last_name']}", str(c['total_capachos'] or 0), f"{c['total_kilos']} kg"]
        for c in por_contratista
    ]
    rows_cuad = [
        [c['jornada__cuadrilla__nombre'], str(c['total_capachos'] or 0), f"{c['total_kilos']} kg"]
        for c in por_cuadrilla
    ]
    secciones = [
        {
            "titulo": "Ranking de Rendimiento Individual (Capachos 4,5 kg y kg/hora)",
            "headers": ["#", "Trabajador", "Contratista", "Capachos", "Kilos", "Horas", "Rend."],
            "rows": rows_trab,
            "widths": [0.05, 0.25, 0.20, 0.11, 0.13, 0.10, 0.16],
        },
        {
            "titulo": "Producción Total por Contratista",
            "headers": ["Contratista", "Capachos", "Total Kilos"],
            "rows": rows_cont,
            "widths": [0.52, 0.22, 0.26],
        },
        {
            "titulo": "Producción Total por Cuadrilla",
            "headers": ["Cuadrilla", "Capachos", "Total Kilos"],
            "rows": rows_cuad,
            "widths": [0.52, 0.22, 0.26],
        },
    ]
    return generar_respuesta_pdf(
        filename="reporte_rendimiento_agrokodit.pdf",
        titulo="Reporte de Rendimiento Comparativo",
        subtitulo=_texto_periodo(fecha_desde, fecha_hasta),
        kpis=kpis,
        secciones=secciones,
    )
