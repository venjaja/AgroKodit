#!/usr/bin/env bash
set -euo pipefail

# Script de despliegue para AWS EC2 (Ubuntu 22.04 / 24.04) + RDS MySQL
APP_DIR="${APP_DIR:-/home/ubuntu/agrokodit}"

echo "==> [1/6] Instalando paquetes base del sistema (Python, venv, Nginx)..."
sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip nginx

cd "$APP_DIR"

echo "==> [2/6] Creando entorno virtual e instalando requirements.txt..."
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f ".env" ]; then
    echo ""
    echo "ATENCIÓN: No existe el archivo .env en $APP_DIR."
    echo "Crea .env a partir de .env.example con el endpoint de tu RDS:"
    echo "  cp .env.example .env && nano .env"
    echo "Luego vuelve a ejecutar: bash deploy/setup_ec2.sh"
    exit 1
fi

echo "==> [3/6] Ejecutando migraciones en RDS MySQL..."
python manage.py migrate --noinput

echo "==> [4/6] Recolectando archivos estáticos y ajustando permisos para Nginx..."
python manage.py collectstatic --noinput
sudo chmod o+rx "$(dirname "$APP_DIR")" "$APP_DIR"
sudo chmod -R a+rX "$APP_DIR/staticfiles"

echo "==> [5/6] Configurando servicio systemd (Gunicorn)..."
sudo cp deploy/gunicorn.service /etc/systemd/system/agrokodit.service
sudo sed -i "s|/home/ubuntu/agrokodit|$APP_DIR|g" /etc/systemd/system/agrokodit.service
sudo sed -i "s|User=ubuntu|User=$(whoami)|g" /etc/systemd/system/agrokodit.service
sudo systemctl daemon-reload
sudo systemctl enable agrokodit
sudo systemctl restart agrokodit

echo "==> [6/6] Configurando Nginx en puerto 80..."
sudo cp deploy/nginx_agrokodit.conf /etc/nginx/sites-available/agrokodit
sudo sed -i "s|/home/ubuntu/agrokodit|$APP_DIR|g" /etc/nginx/sites-available/agrokodit
sudo ln -sf /etc/nginx/sites-available/agrokodit /etc/nginx/sites-enabled/agrokodit
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

echo ""
echo "=========================================================="
echo " AgroKODIT desplegado correctamente en EC2 + RDS!"
echo " Verifica salud: curl http://127.0.0.1/api/v1/health/"
echo " Si deseas cargar datos de prueba (opcional):"
echo "   source $APP_DIR/venv/bin/activate && python manage.py cargar_datos_prueba"
echo "=========================================================="
