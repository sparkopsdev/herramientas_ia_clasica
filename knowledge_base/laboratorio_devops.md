# Manual de Laboratorio DevOps

## Arranque del laboratorio

1. Clona el repositorio del modulo.
2. Copia `.env.example` a `.env`.
3. Ejecuta `docker compose up --build`.
4. Comprueba los logs con `docker compose logs -f`.

## Problemas frecuentes

### Puerto ocupado

Si Docker muestra `port is already allocated`, identifica el proceso con `lsof -i :PUERTO` en Linux/macOS o `netstat -ano | findstr PUERTO` en Windows. Cambia el puerto en `docker-compose.yml` o libera el proceso.

### Variables de entorno no cargadas

Si una aplicacion no lee las variables, confirma que el servicio declara `env_file: .env` o la seccion `environment`. No subas el fichero `.env` al repositorio.

### Contenedor se reinicia

Ejecuta `docker compose ps` y `docker compose logs nombre_servicio`. Busca errores de importacion, dependencias no instaladas o credenciales ausentes.
