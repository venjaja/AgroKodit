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
