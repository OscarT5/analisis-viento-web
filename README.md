# Turbulencia Web

Migración web de la aplicación de análisis de turbulencia.

## Arquitectura

- `frontend/`: React + Vite + TypeScript + Tailwind CSS + Plotly.js local.
- `backend/`: FastAPI + SQLAlchemy + Celery.
- PostgreSQL: estado de análisis y resultados.
- Redis: cola de tareas y resultados de Celery.

## Momentos diarios

El modo **Momentos de velocidad** permite analizar datos sin procesar seleccionando una o más componentes U, V y W, o importar una magnitud V que ya venga calculada en archivos CSV o Excel. Al analizar componentes, se calcula la magnitud y sus potencias; en archivos importados, si existen V², V³ y V⁴ se usan esas columnas y, si faltan, se derivan a partir de V. Las filas sin valores válidos se omiten y, si un día no tiene muestras, sus sumas quedan nulas y la gráfica indica que no hay datos.

Cada resultado guarda la fecha y hora de inicio, el conteo de muestras, las sumas ΣV, ΣV², ΣV³ y ΣV⁴, además de las etiquetas. En Historial se puede filtrar el rango de fechas, seleccionar resultados y exportarlos a Excel o CSV. Todas las exportaciones se generan en segundo plano y aparecen en la pestaña **Exportaciones** al estar listas. El Excel de momentos puede incluir una primera hoja con el promedio diario y una hoja por fecha con cada muestra de 0,1 s: Ux, Uy, Uz disponibles, V y V², V³, V⁴. El archivo fuente de los análisis de momentos se conserva hasta que se elimina el análisis para permitir ese detalle. Los nombres de archivo incluyen el rango de fechas.

## Ejecutar con Docker

Desde esta carpeta:

```powershell
docker compose up --build
```

Servicios:

- Frontend: http://localhost:5173
- API: http://localhost:8000/docs
- Health: http://localhost:8000/api/health
- pgAdmin: http://localhost:5050

Credenciales de pgAdmin en desarrollo:

```text
Usuario: admin@turbulencia.dev
Contraseña: turbulencia_admin
```

El servidor `Turbulencia PostgreSQL` aparece preconfigurado. Dentro de Docker, el host de la base es `db`, no `localhost`; la contraseña de PostgreSQL es `turbulencia_dev`.

El worker procesa los archivos en segundo plano. La interfaz consulta el estado del análisis y renderiza los resultados con Plotly servido desde el bundle npm local.

## Espectro de Fourier y Van der Hoven

El modo **Fourier / Van der Hoven** centra la serie temporal, calcula su FFT y muestra la densidad espectral de potencia contra la frecuencia en Hertz (Hz). También reconstruye las bandas micro (hasta 10 minutos), brecha de Van der Hoven (10 minutos a 2 horas) y macro (más de 2 horas) para observar qué escalas dominan el comportamiento.

La frecuencia de muestreo usada es de 10 mediciones por segundo, igual que en los análisis de turbulencia existentes. Los resultados se guardan en PostgreSQL y se incluyen en la exportación del análisis.

## Ejecutar sin Docker

Terminal 1, backend:

```powershell
cd backend
..\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
..\\.venv\\Scripts\\uvicorn.exe app.main:app --reload --port 8000
```

Terminal 2, worker:

```powershell
cd backend
..\\.venv\\Scripts\\celery.exe -A app.celery_app:celery_app worker --loglevel=info
```

Terminal 3, frontend:

```powershell
cd frontend
npm install
npm run dev
```

El backend, Redis y PostgreSQL deben estar disponibles para ejecutar análisis. No se admite SQLite, ni siquiera para pruebas locales.

## Despliegue con Nginx

El archivo `docker-compose.prod.yml` usa una imagen separada para producción:

- `backend`: FastAPI servido con Gunicorn.
- `worker`: Celery para cálculos en segundo plano.
- `db`: PostgreSQL persistente.
- `redis`: cola de Celery.
- `nginx`: sirve el frontend compilado y hace proxy de `/api/` hacia FastAPI.

Ejecutar desde `turbulencia-web/`:

```powershell
docker compose -f docker-compose.prod.yml up -d --build
```

La aplicación queda disponible mediante HTTPS en el puerto definido por `HTTPS_PORT` (443 por defecto). El puerto HTTP solo redirige a HTTPS.

Antes de iniciar producción, coloca el certificado y la clave privada en `certs/`:

```text
certs/fullchain.pem
certs/privkey.pem
```

Estos archivos deben corresponder al dominio público de la aplicación y no deben subirse al repositorio. Puedes obtenerlos con una autoridad certificadora como Let's Encrypt. Si los certificados están en otra ubicación, configura `TLS_CERT_DIR` en `.env`.

Después inicia los servicios:

```powershell
docker compose -f docker-compose.prod.yml up -d --build
```

## Migraciones Alembic

Las migraciones PostgreSQL están en `backend/alembic/versions/`. Para aplicar todas las migraciones:

```powershell
docker compose run --rm migrate
```

El servicio `migrate` se ejecuta automáticamente antes de FastAPI y Celery cuando se usa `docker compose up`.
