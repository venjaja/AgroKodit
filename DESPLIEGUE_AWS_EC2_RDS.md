# Despliegue de AgroKODIT en AWS EC2 + RDS (MySQL) vía GitHub

Guía paso a paso para subir el proyecto a GitHub y desplegarlo en una instancia **EC2 (Ubuntu 22.04/24.04)** conectada a **AWS RDS MySQL 8.0**.

---

## 1. Subir el proyecto a GitHub (desde tu PC Windows)

Abre PowerShell dentro de `c:\Users\venja\Desktop\proyectoIntegrado\agrokodit\agrokodit` y ejecuta:

```powershell
git init
git add .
git commit -m "Preparar AgroKODIT para AWS EC2 y RDS"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/TU_REPO.git
git push -u origin main
```

> El archivo `.gitignore` ya protege `.env`, llaves `.pem`, entornos virtuales y archivos temporales para que nunca se suban credenciales a GitHub.

---

## 2. Configurar AWS RDS y Security Groups

1. **Al crear tu instancia RDS (MySQL 8.0):**
   - **Initial database name** (en *Additional configuration*): `agrokodit_db`
   - Anota: **Endpoint** (`xxxx.rds.amazonaws.com`), **Master username** (ej. `admin`) y **Master password**.
2. **Security Group de EC2 (Inbound rules):**
   - `SSH (22)` → Tu IP
   - `HTTP (80)` → `0.0.0.0/0` (para web y App Android)
   - `HTTPS (443)` → `0.0.0.0/0` (si agregas dominio + SSL)
3. **Security Group de RDS (Inbound rules):**
   - `MYSQL/Aurora (3306)` → **Origen: el Security Group de tu EC2** (nunca `0.0.0.0/0`).

---

## 3. Clonar y desplegar en la instancia EC2

Conéctate por SSH a tu EC2 (`ssh -i tu-llave.pem ubuntu@TU_IP_EC2`):

```bash
git clone https://github.com/TU_USUARIO/TU_REPO.git /home/ubuntu/agrokodit
cd /home/ubuntu/agrokodit

# Crear .env con tus credenciales de RDS y tu IP pública de EC2
cp .env.example .env
nano .env
```

Completa en `.env`:
- `DJANGO_SECRET_KEY`: genera una clave con `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`
- `DJANGO_DEBUG=False`
- `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,TU_IP_PUBLICA_EC2`
- `DB_NAME=agrokodit_db`
- `DB_USER=admin` (tu usuario maestro RDS)
- `DB_PASSWORD=...` (tu contraseña RDS)
- `DB_HOST=tu-endpoint.rds.amazonaws.com`

Luego ejecuta el instalador automático:

```bash
bash deploy/setup_ec2.sh
```

Si quieres poblar la base RDS con los datos iniciales de prueba (predios, huertos, cuarteles, empleados, contratistas, trabajadores, contratos, jornadas y códigos QR):

```bash
source /home/ubuntu/agrokodit/venv/bin/activate
python manage.py cargar_datos_prueba
```

---

## 4. Verificar funcionamiento y conectar la App Android

1. **Verificación rápida desde EC2 o navegador:**
   ```bash
   curl http://TU_IP_PUBLICA_EC2/api/v1/health/
   ```
   Debe responder: `{"ok": true, "service": "AgroKODIT", "db": "connected"}`.
2. **Sistema Web:** abre `http://TU_IP_PUBLICA_EC2/` en tu navegador.
3. **App Android AgroKodit:** en la pantalla de Login toca **Servidor (Cambiar)** e ingresa:
   ```
   http://TU_IP_PUBLICA_EC2
   ```
   (sin `:8000`, porque Nginx atiende directamente en el puerto `80`).

---

## 5. Cómo actualizar después de nuevos `git push`

```bash
cd /home/ubuntu/agrokodit
git pull origin main
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate --noinput
python manage.py collectstatic --noinput
sudo systemctl restart agrokodit
```
