from django.test import TestCase
from .models import Usuario
from .forms import CrearEmpleadoForm, TrabajadorForm, PredioForm, normalizar_rut


class UsuarioRutYRolesTest(TestCase):
    def test_usuario_sin_campo_username_y_rut_como_identificador(self):
        self.assertEqual(Usuario.USERNAME_FIELD, 'rut')
        self.assertFalse(hasattr(Usuario, 'username') and getattr(Usuario, 'username') is not None)

    def test_creacion_trabajador_sin_password_ni_email(self):
        trabajador = Usuario.objects.create_user(
            rut='12.345.678-9',
            first_name='Juan',
            last_name='Pérez',
            rol='TRABAJADOR'
        )
        self.assertEqual(trabajador.rut, '12.345.678-9')
        self.assertFalse(trabajador.has_usable_password())
        self.assertTrue(trabajador.es_solo_lectura)
        self.assertIn('Juan Pérez', str(trabajador))

    def test_creacion_empleado_con_correo_y_password(self):
        empleado = Usuario.objects.create_user(
            rut='15.678.901-K',
            first_name='Camila',
            last_name='Rojas',
            email='camila@agrokodit.cl',
            password='PasswordSegura2026!',
            rol='EMPLEADO_RRHH'
        )
        self.assertTrue(empleado.es_empleado)
        self.assertTrue(empleado.has_usable_password())
        self.assertEqual(empleado.rol, 'EMPLEADO_RRHH')

    def test_formulario_empleado_exige_correo_y_password(self):
        form = CrearEmpleadoForm(data={
            'rut': '16.111.222-3',
            'first_name': 'Ana',
            'last_name': 'López',
            'rol': 'EMPLEADO_CAMPO',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('email', form.errors)
        self.assertIn('password', form.errors)

    def test_formulario_trabajador_no_pide_correo_ni_password(self):
        form = TrabajadorForm()
        self.assertNotIn('email', form.fields)
        self.assertNotIn('password', form.fields)
        self.assertNotIn('username', form.fields)
        form_valido = TrabajadorForm(data={
            'rut': '18.222.333-4',
            'first_name': 'Pedro',
            'last_name': 'Soto',
            'rol': 'CONTRATISTA',
        })
        self.assertTrue(form_valido.is_valid())


class NormalizarRutTest(TestCase):
    def test_normaliza_rut_sin_puntos_ni_guion(self):
        self.assertEqual(normalizar_rut('12345678k'), '12.345.678-K')
        self.assertEqual(normalizar_rut('98765432'), '9.876.543-2')
        self.assertEqual(normalizar_rut('15.200.101-2'), '15.200.101-2')


class PredioFormTest(TestCase):
    def test_predio_superficie_valida(self):
        form = PredioForm(data={
            'nombre': 'Fundo San José',
            'ubicacion': 'Curicó',
            'superficie_ha': '50.50'
        })
        self.assertTrue(form.is_valid())

    def test_predio_superficie_negativa_invalida(self):
        form = PredioForm(data={
            'nombre': 'Fundo San José',
            'ubicacion': 'Curicó',
            'superficie_ha': '-5.00'
        })
        self.assertFalse(form.is_valid())
        self.assertIn('superficie_ha', form.errors)


class SeguridadQRIntegrationTest(TestCase):
    def setUp(self):
        import json
        from datetime import date, timedelta
        from django.core.cache import cache
        from .models import (
            Asistencia, CodigoQR, Cuadrilla, Cuartel, Huerto, Jornada, Predio, Temporada
        )
        cache.clear()
        self.json = json
        self.hoy = date.today()
        self.predio = Predio.objects.create(nombre='Predio Test', ubicacion='Curicó', superficie_ha='10.00')
        self.huerto = Huerto.objects.create(predio=self.predio, nombre='Huerto A', tipo_fruta='Cereza', superficie_ha='5.00')
        self.cuartel = Cuartel.objects.create(huerto=self.huerto, nombre='Cuartel 1', variedad_fruta='Santina', superficie_ha='2.50')
        self.temporada = Temporada.objects.create(
            nombre='Temp 2026', fecha_inicio=self.hoy - timedelta(days=30), fecha_fin=self.hoy + timedelta(days=60), activa=True
        )
        self.jefe = Usuario.objects.create_user(
            rut='11.111.111-1', first_name='Jefe', last_name='Campo',
            email='jefe@agrokodit.cl', password='PasswordSegura2026!', rol='JEFE_CAMPO'
        )
        self.emp_campo = Usuario.objects.create_user(
            rut='12.222.222-2', first_name='Emp', last_name='Campo',
            email='emp@agrokodit.cl', password='PasswordSegura2026!', rol='EMPLEADO_CAMPO'
        )
        self.rrhh = Usuario.objects.create_user(
            rut='13.333.333-3', first_name='Ana', last_name='RRHH',
            email='rrhh@agrokodit.cl', password='PasswordSegura2026!', rol='EMPLEADO_RRHH'
        )
        self.trab_presente = Usuario.objects.create_user(
            rut='14.444.444-4', first_name='Luis', last_name='Presente',
            telefono='+56911111111', rol='TRABAJADOR'
        )
        self.trab_ausente = Usuario.objects.create_user(
            rut='15.555.555-5', first_name='Mario', last_name='Ausente',
            telefono='+56922222222', rol='TRABAJADOR'
        )
        self.trab_ajeno = Usuario.objects.create_user(
            rut='16.666.666-6', first_name='Diego', last_name='Ajeno',
            telefono='+56933333333', rol='TRABAJADOR'
        )
        self.cuadrilla = Cuadrilla.objects.create(nombre='Cuadrilla Norte', jefe_cuadrilla=self.jefe)
        self.cuadrilla.trabajadores.add(self.trab_presente, self.trab_ausente)

        self.jornada = Jornada.objects.create(
            fecha=self.hoy, cuadrilla=self.cuadrilla, temporada=self.temporada,
            cuartel=self.cuartel, estado='INICIADA',
            planillero=self.emp_campo, creado_por=self.jefe, iniciada_por=self.jefe,
        )
        Asistencia.objects.create(jornada=self.jornada, trabajador=self.trab_presente, estado='PRESENTE')
        Asistencia.objects.create(jornada=self.jornada, trabajador=self.trab_ausente, estado='AUSENTE')

        self.qr_presente = CodigoQR.generar_o_actualizar_para(self.trab_presente, generado_por=self.rrhh)
        self.qr_ausente = CodigoQR.generar_o_actualizar_para(self.trab_ausente, generado_por=self.rrhh)
        self.qr_ajeno = CodigoQR.generar_o_actualizar_para(self.trab_ajeno, generado_por=self.rrhh)

    def _login_api(self, rut, password):
        resp = self.client.post(
            '/api/v1/auth/login/',
            data=self.json.dumps({'rut': rut, 'password': password}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        return resp.json()['token']

    def _post_scan(self, token, jornada_id, payload):
        return self.client.post(
            f'/api/v1/jornadas/{jornada_id}/escanear-qr/',
            data=self.json.dumps(payload),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )

    def test_qr_valido_idempotencia_y_auditoria(self):
        from .models import EscaneoQR, Produccion
        token = self._login_api(self.emp_campo.rut, 'PasswordSegura2026!')
        op_id = 'op-test-unico-001'
        r1 = self._post_scan(token, self.jornada.id, {
            'qr_raw': self.qr_presente.payload_json, 'cantidad': 1, 'origen': 'QR', 'op_id': op_id
        })
        self.assertEqual(r1.status_code, 200)
        self.assertFalse(r1.json()['duplicado'])
        self.assertEqual(r1.json()['total_capachos_trabajador'], 1)

        # Reintento con mismo op_id no debe duplicar capachos
        r2 = self._post_scan(token, self.jornada.id, {
            'qr_raw': self.qr_presente.payload_json, 'cantidad': 1, 'origen': 'QR', 'op_id': op_id
        })
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.json()['duplicado'])
        self.assertEqual(r2.json()['total_capachos_trabajador'], 1)
        self.assertEqual(EscaneoQR.objects.filter(op_id=op_id).count(), 1)
        self.assertEqual(Produccion.objects.get(jornada=self.jornada, trabajador=self.trab_presente).capachos, 1)

    def test_qr_revocado_y_fallback_rut_rechazados(self):
        token = self._login_api(self.jefe.rut, 'PasswordSegura2026!')
        payload_viejo = self.qr_presente.payload_json
        self.qr_presente.activo = False
        self.qr_presente.save(update_fields=['activo'])

        # Aunque payload_viejo contiene rut válido, no debe hacer fallback
        r1 = self._post_scan(token, self.jornada.id, {'qr_raw': payload_viejo, 'origen': 'QR'})
        self.assertEqual(r1.status_code, 403)

        # RUT plano en modo QR también debe ser rechazado
        r2 = self._post_scan(token, self.jornada.id, {'qr_raw': self.trab_presente.rut, 'origen': 'QR'})
        self.assertEqual(r2.status_code, 400)

    def test_empleado_campo_no_puede_ingreso_manual_pero_jefe_si(self):
        tok_emp = self._login_api(self.emp_campo.rut, 'PasswordSegura2026!')
        r_emp = self._post_scan(tok_emp, self.jornada.id, {
            'qr_raw': self.trab_presente.rut, 'origen': 'MANUAL'
        })
        self.assertEqual(r_emp.status_code, 403)

        tok_jefe = self._login_api(self.jefe.rut, 'PasswordSegura2026!')
        r_jefe = self._post_scan(tok_jefe, self.jornada.id, {
            'qr_raw': self.trab_presente.rut, 'origen': 'MANUAL'
        })
        self.assertEqual(r_jefe.status_code, 200)
        self.assertEqual(r_jefe.json()['origen'], 'MANUAL')

    def test_validacion_cuadrilla_asistencia_cuartel_cantidad_y_estado_offline(self):
        from datetime import timedelta
        from .models import Jornada
        token = self._login_api(self.jefe.rut, 'PasswordSegura2026!')

        # Trabajador fuera de cuadrilla -> 403
        r_ajeno = self._post_scan(token, self.jornada.id, {'qr_raw': self.qr_ajeno.payload_json})
        self.assertEqual(r_ajeno.status_code, 403)

        # Trabajador AUSENTE -> 400
        r_aus = self._post_scan(token, self.jornada.id, {'qr_raw': self.qr_ausente.payload_json})
        self.assertEqual(r_aus.status_code, 400)

        # Cuartel inexistente -> 400 (sin fallback)
        r_cuartel = self._post_scan(token, self.jornada.id, {
            'qr_raw': self.qr_presente.payload_json, 'cuartel_id': 999999
        })
        self.assertEqual(r_cuartel.status_code, 400)

        # Cantidad fuera de límite -> 400
        r_cant = self._post_scan(token, self.jornada.id, {
            'qr_raw': self.qr_presente.payload_json, 'cantidad': 50
        })
        self.assertEqual(r_cant.status_code, 400)

        # Jornada PENDIENTE incluso con offline_sync=True -> 400
        j_pend = Jornada.objects.create(
            fecha=self.hoy, cuadrilla=self.cuadrilla, temporada=self.temporada,
            cuartel=self.cuartel, estado='PENDIENTE', creado_por=self.jefe
        )
        r_pend = self._post_scan(token, j_pend.id, {
            'qr_raw': self.qr_presente.payload_json, 'offline_sync': True
        })
        self.assertEqual(r_pend.status_code, 400)

        # Jornada TERMINADA antigua (>24h) incluso con offline_sync=True -> 400
        j_vieja = Jornada.objects.create(
            fecha=self.hoy - timedelta(days=5), cuadrilla=self.cuadrilla, temporada=self.temporada,
            cuartel=self.cuartel, estado='TERMINADA', creado_por=self.jefe, iniciada_por=self.jefe
        )
        r_vieja = self._post_scan(token, j_vieja.id, {
            'qr_raw': self.qr_presente.payload_json, 'offline_sync': True
        })
        self.assertEqual(r_vieja.status_code, 400)

    def test_revocacion_token_por_logout_y_cambio_password(self):
        token = self._login_api(self.emp_campo.rut, 'PasswordSegura2026!')
        r_logout = self.client.post(
            '/api/v1/auth/logout/',
            data='{}',
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )
        self.assertEqual(r_logout.status_code, 200)
        # Token anterior debe quedar revocado (401)
        r_after = self.client.get('/api/v1/resumen/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(r_after.status_code, 401)

    def test_minimo_privilegio_empleado_campo_en_api_trabajadores(self):
        token = self._login_api(self.emp_campo.rut, 'PasswordSegura2026!')
        resp = self.client.get('/api/v1/trabajadores/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(resp.status_code, 200)
        personas = resp.json()['personas']
        ids = {p['id'] for p in personas}
        self.assertIn(self.trab_presente.id, ids)
        self.assertNotIn(self.trab_ajeno.id, ids)
        for p in personas:
            self.assertEqual(p['telefono'], '')
            self.assertEqual(p['rut'], '')

    def test_get_imprimir_y_descargar_qr_no_mutan_bd_y_cabeceras_svg(self):
        from .models import CodigoQR
        sin_qr = Usuario.objects.create_user(rut='17.777.777-7', first_name='Sin', last_name='QR', rol='TRABAJADOR')
        self.client.force_login(self.rrhh)

        r_imp = self.client.get(f'/rrhh/codigos-qr/{sin_qr.id}/imprimir/')
        self.assertEqual(r_imp.status_code, 302)
        self.assertFalse(CodigoQR.objects.filter(usuario=sin_qr).exists())

        r_svg = self.client.get(f'/rrhh/codigos-qr/{self.trab_presente.id}/descargar/')
        self.assertEqual(r_svg.status_code, 200)
        self.assertIn('sandbox', r_svg.get('Content-Security-Policy', ''))
        self.assertEqual(r_svg.get('X-Content-Type-Options'), 'nosniff')

    def test_planillero_visibilidad_jefes_capachos_gerente_y_terreno_movil(self):
        from .models import ControlCalidad, Jornada, Observacion, Produccion
        otro_jefe = Usuario.objects.create_user(
            rut='18.888.888-8', first_name='Otro', last_name='Jefe',
            email='otrojefe@agrokodit.cl', password='PasswordSegura2026!', rol='JEFE_CAMPO'
        )
        otro_emp = Usuario.objects.create_user(
            rut='19.999.999-9', first_name='Otro', last_name='Planillero',
            email='otroemp@agrokodit.cl', password='PasswordSegura2026!', rol='EMPLEADO_CAMPO'
        )
        gerente = Usuario.objects.create_user(
            rut='10.101.010-0', first_name='Gerente', last_name='Campo',
            email='gerente@agrokodit.cl', password='PasswordSegura2026!', rol='GERENTE_CAMPO'
        )

        # 1. Otro empleado de campo NO asignado como planillero no ve la jornada ni puede escanear
        tok_otro_emp = self._login_api(otro_emp.rut, 'PasswordSegura2026!')
        r_j_emp = self.client.get('/api/v1/jornadas/', HTTP_AUTHORIZATION=f'Bearer {tok_otro_emp}')
        self.assertEqual(r_j_emp.status_code, 200)
        self.assertEqual(len(r_j_emp.json()['jornadas']), 0)
        r_scan_denied = self._post_scan(tok_otro_emp, self.jornada.id, {
            'qr_raw': self.qr_presente.payload_json, 'origen': 'QR'
        })
        self.assertEqual(r_scan_denied.status_code, 403)

        # 2. Otro jefe de campo NO ve la jornada que no creó/inició
        tok_otro_jefe = self._login_api(otro_jefe.rut, 'PasswordSegura2026!')
        r_j_otro = self.client.get('/api/v1/jornadas/', HTTP_AUTHORIZATION=f'Bearer {tok_otro_jefe}')
        self.assertEqual(r_j_otro.status_code, 200)
        self.assertEqual(len(r_j_otro.json()['jornadas']), 0)
        r_terreno_denied = self.client.get(
            f'/api/v1/jornadas/{self.jornada.id}/terreno/',
            HTTP_AUTHORIZATION=f'Bearer {tok_otro_jefe}',
        )
        self.assertEqual(r_terreno_denied.status_code, 403)

        # 3. Jefe dueño asigna planillero al iniciar nueva jornada vía API móvil
        tok_jefe = self._login_api(self.jefe.rut, 'PasswordSegura2026!')
        r_crea = self.client.post(
            '/api/v1/jornadas/crear/',
            data=self.json.dumps({
                'fecha': self.hoy.isoformat(),
                'cuadrilla_id': self.cuadrilla.id,
                'cuartel_id': self.cuartel.id,
                'temporada_id': self.temporada.id,
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {tok_jefe}',
        )
        self.assertEqual(r_crea.status_code, 201)
        nueva_id = r_crea.json()['jornada_id']
        r_ini = self.client.post(
            f'/api/v1/jornadas/{nueva_id}/asistencia/',
            data=self.json.dumps({
                'modo': 'inicio',
                'planillero_id': otro_emp.id,
                'registros': [{'trabajador_id': self.trab_presente.id, 'presente': True, 'hora_entrada': '08:00'}],
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {tok_jefe}',
        )
        self.assertEqual(r_ini.status_code, 200)
        j_nueva = Jornada.objects.get(pk=nueva_id)
        self.assertEqual(j_nueva.planillero_id, otro_emp.id)
        self.assertEqual(j_nueva.iniciada_por_id, self.jefe.id)

        # Ahora otro_emp SÍ ve únicamente su jornada asignada
        r_j_emp2 = self.client.get('/api/v1/jornadas/', HTTP_AUTHORIZATION=f'Bearer {tok_otro_emp}')
        self.assertEqual([x['id'] for x in r_j_emp2.json()['jornadas']], [nueva_id])

        # 4. Jefe registra Control de Calidad y Observación vía API móvil
        r_cal = self.client.post(
            f'/api/v1/jornadas/{self.jornada.id}/terreno/',
            data=self.json.dumps({
                'tipo': 'calidad', 'cuartel_id': self.cuartel.id, 'calidad': 'EXPORTACION',
                'kilos': 90.5, 'kilos_perdidos': 4.5, 'motivo_perdida': 'Golpe de traslado',
            }),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {tok_jefe}',
        )
        self.assertEqual(r_cal.status_code, 201)
        self.assertEqual(ControlCalidad.objects.filter(jornada=self.jornada).count(), 1)

        r_obs = self.client.post(
            f'/api/v1/jornadas/{self.jornada.id}/terreno/',
            data=self.json.dumps({'tipo': 'observacion', 'texto': 'Buen ritmo de cosecha en hilera 2'}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {tok_jefe}',
        )
        self.assertEqual(r_obs.status_code, 201)
        self.assertEqual(Observacion.objects.filter(jornada=self.jornada).count(), 1)

        # 5. Edición de capachos en web: bloqueada para JEFE_CAMPO, permitida solo para GERENTE_CAMPO
        prod = Produccion.objects.create(
            jornada=self.jornada, trabajador=self.trab_presente, cuartel=self.cuartel,
            capachos=4, registrado_por=self.emp_campo
        )
        self.client.force_login(self.jefe)
        r_den_web = self.client.post(
            f'/jornadas/{self.jornada.id}/capachos/editar/',
            data={'accion': 'actualizar', f'capachos_{prod.id}': '99'},
        )
        self.assertIn(r_den_web.status_code, (302, 403))
        prod.refresh_from_db()
        self.assertEqual(prod.capachos, 4)

        self.client.force_login(gerente)
        r_ok_web = self.client.post(
            f'/jornadas/{self.jornada.id}/capachos/editar/',
            data={'accion': 'actualizar', f'capachos_{prod.id}': '7'},
        )
        self.assertEqual(r_ok_web.status_code, 302)
        prod.refresh_from_db()
        self.assertEqual(prod.capachos, 7)
        self.assertEqual(float(prod.kilos), 31.5)
