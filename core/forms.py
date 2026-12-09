import re
from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .models import (
    Usuario, Predio, Huerto, Cuartel, Collera, Cuadrilla,
    Temporada, Labor, Jornada, Asistencia, AsignacionLabor,
    Produccion, ControlCalidad, Observacion, Contrato
)


def normalizar_rut(valor):
    """Formatea un RUT chileno al estándar XX.XXX.XXX-K."""
    limpio = re.sub(r'[^0-9kK]', '', (valor or '')).upper()[:9]
    if len(limpio) <= 1:
        return limpio
    cuerpo, dv = limpio[:-1], limpio[-1]
    cuerpo_fmt = f"{int(cuerpo):,}".replace(",", ".") if cuerpo.isdigit() else cuerpo
    return f"{cuerpo_fmt}-{dv}"


def normalizar_telefono(valor):
    """Normaliza un teléfono chileno al formato '+56 9 1234 5678' (máx 15 caracteres).
    Si el campo solo contiene el prefijo base '+56' sin número, devuelve cadena vacía."""
    raw = (valor or '').strip()
    if not raw:
        return ''
    digitos = re.sub(r'\D', '', raw)
    if digitos.startswith('56'):
        digitos = digitos[2:]
    if not digitos:
        return ''
    if len(digitos) != 9:
        raise ValidationError("Ingresa un número chileno válido de 9 dígitos después de +56 (ej: +56 9 1234 5678).")
    return f"+56 {digitos[0]} {digitos[1:5]} {digitos[5:9]}"


def _inicializar_telefono_cl(form):
    """Pre-carga '+56 ' como prefijo base o formatea el teléfono existente al editar."""
    valor_actual = form.initial.get('telefono') or (getattr(form.instance, 'telefono', None) if hasattr(form, 'instance') else '')
    digitos = re.sub(r'\D', '', valor_actual or '')
    if digitos.startswith('56'):
        digitos = digitos[2:]
    if len(digitos) == 9:
        form.initial['telefono'] = f"+56 {digitos[0]} {digitos[1:5]} {digitos[5:9]}"
    elif not valor_actual:
        form.initial['telefono'] = '+56 '


TEL_CL_WIDGET_ATTRS = {
    'class': 'form-control',
    'placeholder': '+56 9 1234 5678',
    'maxlength': '15',
    'inputmode': 'tel',
    'data-telefono-cl': 'true',
}


def _roles_empleado_permitidos_para(actor):
    """Devuelve los roles de empleado que puede gestionar el usuario actual."""
    todos = [
        ('EMPLEADO_RRHH', 'Empleado RRHH'),
        ('JEFE_RRHH', 'Jefe RRHH'),
        ('GERENTE_RRHH', 'Gerente RRHH'),
        ('EMPLEADO_CAMPO', 'Empleado Campo'),
        ('JEFE_CAMPO', 'Jefe Campo'),
        ('GERENTE_CAMPO', 'Gerente Campo'),
    ]
    if actor is None or actor.is_superuser or actor.rol == 'ADMIN':
        return todos + [('ADMIN', 'Administrador')]
    if actor.rol == 'GERENTE_RRHH':
        return todos
    if actor.rol == 'JEFE_RRHH':
        return [
            ('EMPLEADO_RRHH', 'Empleado RRHH'),
            ('EMPLEADO_CAMPO', 'Empleado Campo'),
            ('JEFE_CAMPO', 'Jefe Campo'),
        ]
    return []


# =====================================================================
# FORMULARIOS DE RRHH: EMPLEADOS (con correo y contraseña)
# =====================================================================

class CrearEmpleadoForm(forms.ModelForm):
    """Formulario para crear Empleados (RRHH y Campo).
    Identificador: RUT. Requiere correo electrónico y contraseña."""
    email = forms.EmailField(
        required=True,
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'camila@agrokodit.cl'})
    )
    rol = forms.ChoiceField(
        choices=[],
        label="Rol de empleado",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': '••••••••'}),
        label="Contraseña",
        help_text="Mínimo 8 caracteres, no totalmente numérica."
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': '••••••••'}),
        label="Confirmar contraseña"
    )

    class Meta:
        model = Usuario
        fields = ['rut', 'first_name', 'last_name', 'email', 'telefono', 'rol']
        widgets = {
            'rut': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '17.432.987-6'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Camila'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Rojas'}),
            'telefono': forms.TextInput(attrs=TEL_CL_WIDGET_ATTRS),
        }
        labels = {
            'rut': 'RUT (Identificador de acceso)',
            'first_name': 'Nombre',
            'last_name': 'Apellidos',
            'telefono': 'Teléfono',
        }

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True
        self.fields['rol'].choices = _roles_empleado_permitidos_para(actor)
        _inicializar_telefono_cl(self)

    def clean_rut(self):
        rut = normalizar_rut(self.cleaned_data.get('rut', ''))
        if not rut or '-' not in rut:
            raise ValidationError("Ingresa un RUT chileno válido (ej: 17.432.987-6).")
        return rut

    def clean_telefono(self):
        return normalizar_telefono(self.cleaned_data.get('telefono', ''))

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and confirm_password:
            if password != confirm_password:
                self.add_error('confirm_password', "Las contraseñas no coinciden.")
            else:
                validate_password(password)

        return cleaned_data


class EditarEmpleadoForm(forms.ModelForm):
    """Formulario para editar Empleados (permite cambio opcional de contraseña)."""
    email = forms.EmailField(
        required=True,
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )
    rol = forms.ChoiceField(
        choices=[],
        label="Rol de empleado",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    nueva_password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Dejar vacío para mantener la actual'}),
        label="Nueva contraseña (opcional)",
        help_text="Completa este campo solo si deseas cambiar la contraseña."
    )

    class Meta:
        model = Usuario
        fields = ['rut', 'first_name', 'last_name', 'email', 'telefono', 'rol']
        widgets = {
            'rut': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'telefono': forms.TextInput(attrs=TEL_CL_WIDGET_ATTRS),
        }
        labels = {
            'rut': 'RUT',
            'first_name': 'Nombre',
            'last_name': 'Apellidos',
            'telefono': 'Teléfono',
        }

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['rol'].choices = _roles_empleado_permitidos_para(actor)
        _inicializar_telefono_cl(self)

    def clean_rut(self):
        return normalizar_rut(self.cleaned_data.get('rut', ''))

    def clean_telefono(self):
        return normalizar_telefono(self.cleaned_data.get('telefono', ''))

    def clean_nueva_password(self):
        pwd = self.cleaned_data.get('nueva_password')
        if pwd:
            validate_password(pwd)
        return pwd


class PerfilEmpleadoForm(forms.ModelForm):
    """Permite a cualquier empleado actualizar su propia información personal."""
    email = forms.EmailField(
        required=True,
        label="Correo electrónico",
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'nombre@agrokodit.cl'}),
    )

    class Meta:
        model = Usuario
        fields = ['first_name', 'last_name', 'email', 'telefono']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tu nombre'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tus apellidos'}),
            'telefono': forms.TextInput(attrs=TEL_CL_WIDGET_ATTRS),
        }
        labels = {
            'first_name': 'Nombre',
            'last_name': 'Apellidos',
            'telefono': 'Teléfono de contacto',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _inicializar_telefono_cl(self)

    def clean_telefono(self):
        return normalizar_telefono(self.cleaned_data.get('telefono', ''))

    def clean_first_name(self):
        val = (self.cleaned_data.get('first_name') or '').strip()
        if not val:
            raise ValidationError("El nombre es obligatorio.")
        return val

    def clean_last_name(self):
        val = (self.cleaned_data.get('last_name') or '').strip()
        if not val:
            raise ValidationError("Los apellidos son obligatorios.")
        return val

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if not email:
            raise ValidationError("El correo electrónico es obligatorio para empleados.")
        qs = Usuario.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Este correo electrónico ya está registrado en otra cuenta.")
        return email


class CambiarPasswordEmpleadoForm(forms.Form):
    """Cambio de contraseña para empleados (obligatorio al primer ingreso o voluntario desde Mi Perfil)."""
    password_actual = forms.CharField(
        label="Contraseña actual",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Ingresa tu contraseña actual o temporal',
            'autocomplete': 'current-password',
        }),
    )
    nueva_password = forms.CharField(
        label="Nueva contraseña personalizada",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Mínimo 8 caracteres, letras y números',
            'autocomplete': 'new-password',
        }),
        help_text="Usa al menos 8 caracteres combinando letras, números o símbolos.",
    )
    confirmar_password = forms.CharField(
        label="Confirmar nueva contraseña",
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Vuelve a escribir tu nueva contraseña',
            'autocomplete': 'new-password',
        }),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password_actual(self):
        pwd = self.cleaned_data.get('password_actual', '')
        if self.user and not self.user.check_password(pwd):
            raise ValidationError("La contraseña actual ingresada no es correcta.")
        return pwd

    def clean(self):
        cleaned = super().clean()
        actual = cleaned.get('password_actual')
        nueva = cleaned.get('nueva_password')
        confirmar = cleaned.get('confirmar_password')

        if nueva and confirmar and nueva != confirmar:
            self.add_error('confirmar_password', "Las contraseñas nuevas no coinciden.")

        if nueva:
            if (actual and nueva == actual) or (self.user and self.user.check_password(nueva)):
                self.add_error(
                    'nueva_password',
                    "La nueva contraseña debe ser distinta a la contraseña actual o temporal.",
                )
            else:
                try:
                    validate_password(nueva, user=self.user)
                except ValidationError as exc:
                    for err in exc.messages:
                        self.add_error('nueva_password', err)

        return cleaned


# =====================================================================
# FORMULARIOS DE RRHH: TRABAJADORES Y CONTRATISTAS (sin correo ni clave)
# =====================================================================

class TrabajadorForm(forms.ModelForm):
    """Formulario para crear/editar Trabajadores y Contratistas.
    Identificador: RUT. No requiere correo ni contraseña (acceso solo consulta)."""
    ROLES_CHOICES = [
        ('TRABAJADOR', 'Trabajador'),
        ('CONTRATISTA', 'Contratista'),
    ]

    rol = forms.ChoiceField(
        choices=ROLES_CHOICES,
        label="Tipo de rol (solo lectura)",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    contratista = forms.ModelChoiceField(
        queryset=Usuario.objects.none(),
        required=False,
        empty_label="Sin contratista (directo)",
        label="Contratista a cargo",
        help_text="Vincula al trabajador con el contratista que lo trae (solo aplica para rol Trabajador).",
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    class Meta:
        model = Usuario
        fields = ['rut', 'first_name', 'last_name', 'telefono', 'rol', 'contratista']
        widgets = {
            'rut': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '18.234.567-K'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Pedro'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: González'}),
            'telefono': forms.TextInput(attrs=TEL_CL_WIDGET_ATTRS),
        }
        labels = {
            'rut': 'RUT (Identificador de acceso)',
            'first_name': 'Nombre',
            'last_name': 'Apellidos',
            'telefono': 'Teléfono (opcional)',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True
        qs = Usuario.objects.filter(rol='CONTRATISTA').order_by('first_name', 'last_name')
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        self.fields['contratista'].queryset = qs
        _inicializar_telefono_cl(self)

    def clean_rut(self):
        rut = normalizar_rut(self.cleaned_data.get('rut', ''))
        if not rut or '-' not in rut:
            raise ValidationError("Ingresa un RUT chileno válido (ej: 17.432.987-6).")
        return rut

    def clean_telefono(self):
        return normalizar_telefono(self.cleaned_data.get('telefono', ''))

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('rol') == 'CONTRATISTA':
            cleaned_data['contratista'] = None
        return cleaned_data


class ContratoForm(forms.ModelForm):
    class Meta:
        model = Contrato
        fields = ['usuario', 'tipo_contrato', 'fecha_inicio', 'fecha_termino', 'estado', 'observaciones']
        widgets = {
            'usuario': forms.Select(attrs={'class': 'form-select'}),
            'tipo_contrato': forms.Select(attrs={'class': 'form-select'}),
            'fecha_inicio': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'fecha_termino': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'estado': forms.Select(attrs={'class': 'form-select'}),
            'observaciones': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Detalle o condiciones (opcional)...'}),
        }
        labels = {
            'usuario': 'Persona',
            'tipo_contrato': 'Tipo de contrato',
            'fecha_inicio': 'Fecha de inicio',
            'fecha_termino': 'Fecha de término (dejar vacío si es indefinido)',
            'estado': 'Estado',
            'observaciones': 'Observaciones',
        }

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if actor and not actor.is_superuser:
            if actor.rol == 'EMPLEADO_RRHH':
                qs = Usuario.objects.filter(rol__in=Usuario.ROLES_TRABAJADOR)
            elif actor.rol == 'JEFE_RRHH':
                qs = Usuario.objects.exclude(rol__in=('ADMIN', 'GERENTE_RRHH', 'GERENTE_CAMPO')).filter(is_superuser=False)
            else:
                qs = Usuario.objects.all()
        else:
            qs = Usuario.objects.all()
        self.fields['usuario'].queryset = qs.order_by('rol', 'last_name', 'first_name')


# =====================================================================
# FORMULARIOS DE INFRAESTRUCTURA (CAMPO — GERENTE CAMPO)
# =====================================================================

class PredioForm(forms.ModelForm):
    class Meta:
        model = Predio
        fields = ['nombre', 'ubicacion', 'superficie_ha']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Fundo Los Cerezos'}),
            'ubicacion': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Comalle, Sector Los Aromos'}),
            'superficie_ha': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01', 'placeholder': 'Ej: 45.50'}),
        }
        labels = {
            'nombre': 'Nombre del Predio',
            'ubicacion': 'Ubicación',
            'superficie_ha': 'Superficie Total (Hectáreas)',
        }

    def clean_superficie_ha(self):
        superficie = self.cleaned_data.get('superficie_ha')
        if superficie is not None and superficie <= 0:
            raise ValidationError("La superficie debe ser un valor mayor a cero.")
        return superficie


class HuertoForm(forms.ModelForm):
    class Meta:
        model = Huerto
        fields = ['predio', 'nombre', 'tipo_fruta', 'superficie_ha']
        widgets = {
            'predio': forms.Select(attrs={'class': 'form-select'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Huerto Norte'}),
            'tipo_fruta': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Cereza'}),
            'superficie_ha': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01'}),
        }
        labels = {
            'predio': 'Predio al que pertenece',
            'nombre': 'Nombre del Huerto',
            'tipo_fruta': 'Tipo de Fruta',
            'superficie_ha': 'Superficie (Ha)',
        }


class CuartelForm(forms.ModelForm):
    class Meta:
        model = Cuartel
        fields = ['huerto', 'nombre', 'variedad_fruta', 'superficie_ha']
        widgets = {
            'huerto': forms.Select(attrs={'class': 'form-select'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Cuartel A1'}),
            'variedad_fruta': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Lapins'}),
            'superficie_ha': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01'}),
        }
        labels = {
            'huerto': 'Huerto al que pertenece',
            'nombre': 'Nombre del Cuartel',
            'variedad_fruta': 'Variedad de Fruta',
            'superficie_ha': 'Superficie (Ha)',
        }


# =====================================================================
# FORMULARIOS DE EQUIPOS (Colleras y Cuadrillas)
# =====================================================================

class ColleraForm(forms.ModelForm):
    class Meta:
        model = Collera
        fields = ['nombre', 'trabajador_1', 'trabajador_2']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Collera Alpha'}),
            'trabajador_1': forms.Select(attrs={'class': 'form-select'}),
            'trabajador_2': forms.Select(attrs={'class': 'form-select'}),
        }
        labels = {
            'nombre': 'Nombre de la Collera',
            'trabajador_1': 'Trabajador 1',
            'trabajador_2': 'Trabajador 2',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['trabajador_1'].queryset = Usuario.objects.filter(rol='TRABAJADOR')
        self.fields['trabajador_2'].queryset = Usuario.objects.filter(rol='TRABAJADOR')

    def clean(self):
        cleaned_data = super().clean()
        t1 = cleaned_data.get('trabajador_1')
        t2 = cleaned_data.get('trabajador_2')
        if t1 and t2 and t1 == t2:
            raise ValidationError("Los dos trabajadores de la collera deben ser personas distintas.")
        return cleaned_data


class CuadrillaForm(forms.ModelForm):
    class Meta:
        model = Cuadrilla
        fields = ['nombre', 'jefe_cuadrilla', 'trabajadores']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Cuadrilla Sur'}),
            'jefe_cuadrilla': forms.Select(attrs={'class': 'form-select'}),
            'trabajadores': forms.CheckboxSelectMultiple(),
        }
        labels = {
            'nombre': 'Nombre de la Cuadrilla',
            'jefe_cuadrilla': 'Jefe de Campo a cargo',
            'trabajadores': 'Trabajadores asignados',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['jefe_cuadrilla'].queryset = Usuario.objects.filter(rol='JEFE_CAMPO')
        self.fields['trabajadores'].queryset = Usuario.objects.filter(rol='TRABAJADOR').order_by('last_name', 'first_name')


# =====================================================================
# FORMULARIOS DE TEMPORADAS Y LABORES
# =====================================================================

class TemporadaForm(forms.ModelForm):
    class Meta:
        model = Temporada
        fields = ['nombre', 'fecha_inicio', 'fecha_fin', 'activa']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Temporada Cerezas 2026-2027'}),
            'fecha_inicio': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'fecha_fin': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'activa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class LaborForm(forms.ModelForm):
    class Meta:
        model = Labor
        fields = ['nombre', 'descripcion', 'requiere_cuartel']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Poda de verano'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Descripción opcional de la labor...'}),
            'requiere_cuartel': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'nombre': 'Nombre de la Labor',
            'descripcion': 'Descripción',
            'requiere_cuartel': 'Requiere especificar cuartel al asignar empleado',
        }


# =====================================================================
# FORMULARIOS DE JORNADAS Y OPERACIONES EN TERRENO
# =====================================================================

class JornadaForm(forms.ModelForm):
    class Meta:
        model = Jornada
        fields = ['fecha', 'cuadrilla', 'temporada', 'cuartel']
        widgets = {
            'fecha': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'cuadrilla': forms.Select(attrs={'class': 'form-select'}),
            'temporada': forms.Select(attrs={'class': 'form-select'}),
            'cuartel': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['cuadrilla'].queryset = Cuadrilla.objects.select_related('jefe_cuadrilla').order_by('nombre')
        self.fields['temporada'].queryset = Temporada.objects.order_by('-activa', '-fecha_inicio')
        self.fields['cuartel'].queryset = Cuartel.objects.select_related('huerto', 'huerto__predio').order_by('huerto__predio__nombre', 'nombre')
        self.fields['temporada'].queryset = Temporada.objects.filter(activa=True)


class AsistenciaForm(forms.ModelForm):
    class Meta:
        model = Asistencia
        fields = ['trabajador', 'estado', 'hora_llegada', 'hora_salida', 'atraso_minutos', 'horas_trabajadas']
        widgets = {
            'trabajador': forms.Select(attrs={'class': 'form-select'}),
            'estado': forms.Select(attrs={'class': 'form-select'}),
            'hora_llegada': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'hora_salida': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'atraso_minutos': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'horas_trabajadas': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.5', 'min': '0'}),
        }


class ProduccionForm(forms.ModelForm):
    class Meta:
        model = Produccion
        fields = ['trabajador', 'cuartel', 'capachos']
        widgets = {
            'trabajador': forms.Select(attrs={'class': 'form-select'}),
            'cuartel': forms.Select(attrs={'class': 'form-select'}),
            'capachos': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'step': '1', 'value': '1'}),
        }
        labels = {
            'trabajador': 'Trabajador',
            'cuartel': 'Cuartel',
            'capachos': 'Capachos entregados (4,5 kg c/u)',
        }
        help_texts = {
            'capachos': 'Cada capacho equivale automáticamente a 4,5 kg de fruta (ej: 10 capachos = 45,0 kg).',
        }

    def __init__(self, *args, jornada=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['trabajador'].required = True
        if jornada and jornada.cuadrilla_id and jornada.cuadrilla.trabajadores.exists():
            self.fields['trabajador'].queryset = jornada.cuadrilla.trabajadores.order_by('last_name', 'first_name')
        else:
            self.fields['trabajador'].queryset = Usuario.objects.filter(rol='TRABAJADOR').order_by('last_name', 'first_name')
        if jornada and jornada.cuartel_id and not self.is_bound:
            self.initial.setdefault('cuartel', jornada.cuartel_id)

    def clean_capachos(self):
        val = self.cleaned_data.get('capachos')
        if val is None or val <= 0:
            raise ValidationError("Debes ingresar al menos 1 capacho (4,5 kg).")
        return val


class AsignacionLaborForm(forms.ModelForm):
    class Meta:
        model = AsignacionLabor
        fields = ['trabajador', 'collera', 'labor', 'cuartel']
        widgets = {
            'trabajador': forms.Select(attrs={'class': 'form-select'}),
            'collera': forms.Select(attrs={'class': 'form-select'}),
            'labor': forms.Select(attrs={'class': 'form-select'}),
            'cuartel': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['trabajador'].required = False
        self.fields['trabajador'].queryset = Usuario.objects.filter(rol='EMPLEADO_CAMPO')
        self.fields['collera'].required = False


class ControlCalidadForm(forms.ModelForm):
    class Meta:
        model = ControlCalidad
        fields = ['cuartel', 'calidad', 'kilos', 'kilos_perdidos', 'motivo_perdida']
        widgets = {
            'cuartel': forms.Select(attrs={'class': 'form-select'}),
            'calidad': forms.Select(attrs={'class': 'form-select'}),
            'kilos': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'kilos_perdidos': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'motivo_perdida': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Motivo de la pérdida (opcional)...'}),
        }


class ObservacionForm(forms.ModelForm):
    class Meta:
        model = Observacion
        fields = ['texto']
        widgets = {
            'texto': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Escriba su observación de terreno...'}),
        }
        labels = {
            'texto': 'Observación',
        }
