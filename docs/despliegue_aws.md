# SmartConnect · Despliegue en AWS

Arquitectura: **EC2 (Amazon Linux 2023)** con IP elástica → **nginx** (puertos 80/443, certificado Let's Encrypt)
→ **gunicorn** (127.0.0.1:8000, servicio systemd) → **Django** → **MariaDB 10.11** en la misma instancia.

```
Cliente (Apidog / lector / app) ──HTTPS──► nginx :443 ──► gunicorn :8000 ──► Django ──► MariaDB :3306 (solo local)
```

El dominio es gratuito con **sslip.io**: la IP `54.12.34.56` se escribe `54-12-34-56.sslip.io` y apunta sola a esa IP.
En esta guía `IP` es la IP elástica y `DOMINIO` es `IP-con-guiones.sslip.io`.

> Django 6.1 necesita **Python ≥ 3.12**, **MariaDB ≥ 10.11** y **mysqlclient ≥ 2.2.1**. Amazon Linux 2023 trae Python 3.9 y `mariadb105`
> por defecto, así que se instalan los paquetes `python3.13` y `mariadb1011` (MariaDB 10.11).

## 1. Instancia EC2

1. EC2 → *Launch instance*: **Amazon Linux 2023**, tipo `t3.micro` (capa gratuita), par de llaves `.pem`.
2. *Security group*: entrada **22** (SSH, solo tu IP), **80** y **443** (HTTP/HTTPS, 0.0.0.0/0).
   El puerto 3306 **no** se abre: MariaDB solo escucha en la propia instancia.
3. EC2 → *Elastic IPs* → *Allocate* → *Associate* con la instancia. Esa es la `IP` fija.
4. Conectarse: `ssh -i llave.pem ec2-user@IP`

## 2. Paquetes del sistema

```bash
sudo dnf update -y
sudo dnf install -y git nginx python3.13 python3.13-devel gcc pkgconf-pkg-config \
                    mariadb1011-server mariadb-connector-c-devel
# Si algún nombre no existe en tu versión de AL2023:  dnf list available 'mariadb1011*' 'python3.1*'
sudo systemctl enable --now mariadb nginx
```

## 3. Base de datos MariaDB

```bash
sudo mariadb-secure-installation        # clave de root, quitar usuarios anónimos y la base test
sudo mariadb
```

```sql
CREATE DATABASE smartconnect CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'smartconnect'@'localhost' IDENTIFIED BY 'CLAVE-LARGA-DE-LA-BASE';
GRANT ALL PRIVILEGES ON smartconnect.* TO 'smartconnect'@'localhost';
FLUSH PRIVILEGES;
```

El usuario `smartconnect` solo tiene permisos sobre su base y solo puede entrar desde la misma máquina.

Para que MariaDB escuche solo dentro de la instancia (y no dependa únicamente del grupo de seguridad):

```bash
echo -e "[mariadb]\nbind-address=127.0.0.1" | sudo tee /etc/my.cnf.d/zz-smartconnect.cnf
sudo systemctl restart mariadb
sudo ss -tlnp | grep 3306                # debe decir 127.0.0.1:3306
```

## 4. Código y entorno de Python

```bash
cd ~
git clone https://github.com/yuudhar/smartconnect.git
cd smartconnect
python3.13 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-aws.txt      # requirements.txt + gunicorn + mysqlclient
```

## 5. Archivo `.env` de producción

`cp .env.example .env` y `nano .env`. Valores de AWS (los secretos **no** se suben a GitHub):

```ini
SECRET_KEY=<python -c "import secrets; print(secrets.token_urlsafe(50))">
DEBUG=False
ALLOWED_HOSTS=DOMINIO
CSRF_TRUSTED_ORIGINS=https://DOMINIO
DB_ENGINE=mysql
DB_NAME=smartconnect
DB_USER=smartconnect
DB_PASSWORD=CLAVE-LARGA-DE-LA-BASE
DB_HOST=127.0.0.1
DB_PORT=3306
NUM_PROXIES=1
HTTPS=False                 # se cambia a True en el paso 8, cuando ya hay certificado
LIMITE_CANJE_QR=30/min
CLAVE_PRUEBA=<contraseña de las cuentas de prueba del servidor>
CLAVE_LECTORES=<python -c "import secrets; print(secrets.token_hex(8))">
```

`chmod 600 .env` para que solo `ec2-user` lo pueda leer.

## 6. Migrar, cargar datos y revisar

```bash
python manage.py migrate
python manage.py createcachetable        # contador del límite de canjes QR, compartido por gunicorn
python manage.py cargar_datos --reset    # datos del documento + 4 lectores UID (muestra sus claves)
python manage.py semillas                # +900 registros de escenarios (idempotente)
python manage.py collectstatic --noinput
python manage.py createsuperuser         # opcional: cuenta propia para /admin/
python manage.py check --deploy          # debe terminar sin problemas
```

Guarda las claves de lectores que imprime `cargar_datos` (y `semillas`): no se vuelven a mostrar.
Para crear otro lector o rotar una clave: `python manage.py crear_lector --acceso <id> --nombre "..." [--rotar]`.

## 7. gunicorn como servicio

```bash
sudo cp despliegue/smartconnect.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now smartconnect
systemctl status smartconnect            # active (running)
curl -s -H "Host: DOMINIO" http://127.0.0.1:8000/api/info/   # responde JSON (Host debe estar en ALLOWED_HOSTS)
```

`ec2-user` tiene su carpeta con permisos 700; nginx necesita entrar a `staticfiles/`:
`chmod 711 /home/ec2-user` (o deja que whitenoise sirva los estáticos y borra el bloque `/static/` de nginx).

## 8. nginx y HTTPS

```bash
sed "s/DOMINIO/54-12-34-56.sslip.io/" despliegue/nginx_smartconnect.conf | sudo tee /etc/nginx/conf.d/smartconnect.conf
sudo nginx -t && sudo systemctl reload nginx
curl -s http://DOMINIO/api/info/         # ya responde por http

sudo dnf install -y certbot python3-certbot-nginx
# Si no aparece el plugin de nginx:  dnf list available 'certbot*' 'python3-certbot*'
#   o instálalo en un venv aparte:  sudo python3 -m venv /opt/certbot && sudo /opt/certbot/bin/pip install certbot certbot-nginx
#   y usa /opt/certbot/bin/certbot en vez de certbot.
sudo certbot --nginx -d DOMINIO --agree-tos -m TU-CORREO --redirect
# Si sslip.io alcanza el límite semanal de Let's Encrypt, prueba con nip.io (54-12-34-56.nip.io).
```

Con el certificado listo, en `.env` cambia `HTTPS=True` y reinicia: `sudo systemctl restart smartconnect`.
Con el paquete de dnf la renovación queda en un timer que viene **desactivado**: actívalo con `sudo systemctl enable --now certbot-renew.timer` (y compruébalo con `systemctl list-timers | grep certbot`); con el venv de `/opt/certbot`, agrega `0 3 * * * /opt/certbot/bin/certbot renew --quiet` al crontab de root.

## 9. Probar desde fuera

```bash
curl -s https://DOMINIO/api/info/
curl -s -X POST https://DOMINIO/api/token/ -H "Content-Type: application/json" \
     -d '{"username": "ana", "password": "<CLAVE_PRUEBA>"}'
```

En Apidog: variable `base_url = https://DOMINIO`, `clave_prueba` = la `CLAVE_PRUEBA` del servidor y las claves
de lectores que mostró `cargar_datos`. Prueba de canje simultáneo de un QR contra el servidor real:

```bash
python docs/prueba_canje_simultaneo.py --base https://DOMINIO --usuario ana --acceso 1 --veces 10
```

## 10. Actualizar después de un cambio

```bash
cd ~/smartconnect && git pull
source .venv/bin/activate && pip install -r requirements-aws.txt
python manage.py migrate && python manage.py collectstatic --noinput
sudo systemctl restart smartconnect
```

## Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `502 Bad Gateway` | gunicorn no está corriendo: `journalctl -u smartconnect -n 50` |
| `400 Bad Request` | el dominio no está en `ALLOWED_HOSTS` del `.env` |
| `mysqlclient` no compila | falta `mariadb-connector-c-devel`, `gcc` o `python3.13-devel` |
| `django.db.utils.NotSupportedError: MariaDB 10.11 or later is required` | se instaló `mariadb105`: usar `mariadb1011-server` |
| El admin sin estilos | `collectstatic` y permisos de `/home/ec2-user` (paso 7) |
| `CSRF verification failed` en el admin | `CSRF_TRUSTED_ORIGINS=https://DOMINIO` |
| `python manage.py test` en el servidor falla con `301 != 200` | `HTTPS=True` redirige las peticiones del cliente de pruebas (van por HTTP). Córrelas con `HTTPS=False python manage.py test`; el usuario `smartconnect` necesita además `GRANT ALL PRIVILEGES ON test_smartconnect.*` para crear la base de pruebas |
| Todos los canjes QR comparten límite | falta `NUM_PROXIES=1` o la cabecera `X-Forwarded-For` en nginx |
