# Asistente de voz PontIA CloudLab

Proyecto de IA conversacional de voz extremo a extremo para soporte académico y técnico en un entorno de laboratorios cloud. El sistema permite hacer preguntas por voz o por texto, transcribir el audio con Whisper local, resolver la intención del usuario, consultar documentación técnica mediante RAG y responder con voz sintética usando la API de OpenAI.

## Funcionalidades principales

- Interfaz web para enviar preguntas por voz o texto.
- Transcripción de audio con Whisper local en CPU.
- Síntesis de voz con OpenAI TTS.
- Resolución local de intents inspirada en Dialogflow ES.
- Más de diez intents conversacionales con frases de entrenamiento.
- Extracción de entidades mediante expresiones regulares.
- Gestión básica de contexto conversacional y flujos multi-turno.
- Webhooks internos para respuestas dinámicas.
- Pipeline RAG con OCR, embeddings y ChromaDB.
- Exportación del agente Dialogflow ES incluida para revisión técnica.
- Despliegue mediante Docker y Docker Compose.

## Arquitectura general

El flujo principal de la aplicación es:

1. El usuario habla o escribe desde la interfaz web.
2. Si hay audio, el backend lo transcribe con Whisper local.
3. El texto resultante se envía al resolver de intents.
4. El resolver identifica la intención, extrae entidades y aplica contexto de sesión.
5. Si la intención requiere lógica dinámica, se invoca el webhook interno.
6. Para consultas técnicas, el webhook ejecuta el flujo RAG sobre la base vectorial.
7. La respuesta final se sintetiza con OpenAI TTS.
8. El navegador reproduce el audio generado y muestra la transcripción y la respuesta.

El diagrama de arquitectura está en:

```text
docs/Diagrama.png
```

El informe del proyecto está en:

```text
docs/Informe Proyecto.pdf
```

## Estructura del proyecto

```text
.
├── app/                    # Aplicación FastAPI, servicios de voz, RAG, intents y frontend
├── app/static/             # Interfaz web: HTML, CSS y JavaScript
├── app/services/           # Servicios de STT, TTS, RAG, OCR, webhooks e intents
├── data/chroma/            # Persistencia local de la base vectorial ChromaDB
├── dialogflow/             # Exportación y fuente del agente Dialogflow ES
├── docs/                   # Informe PDF y diagrama de arquitectura
├── knowledge_base/         # Documentos fuente usados para la ingesta RAG
├── scripts/                # Scripts auxiliares de ingesta, demo y generación de agente
├── secrets/                # Credenciales locales no versionables
├── tests/                  # Pruebas automatizadas
├── Dockerfile              # Imagen de la aplicación
├── docker-compose.yml      # Orquestación local del servicio
├── requirements.txt        # Dependencias Python
└── README.md               # Este documento
```

## Requisitos previos

- Docker y Docker Compose.
- Una API Key de OpenAI.
- Puerto `8000` disponible, o un proxy inverso que apunte al contenedor.
- Opcionalmente, una cuenta de servicio de Google Cloud si se quiere probar Dialogflow ES real.

## Configuración inicial

Crea el archivo `.env` en la raíz del proyecto:

```bash
cp .env.example .env
```

Si no existe `.env.example`, puedes crear `.env` manualmente con este contenido base:

```env
# OpenAI
OPENAI_API_KEY=sk-REEMPLAZAR
OPENAI_TTS_MODEL=gpt-4o-mini-tts
OPENAI_TTS_VOICE=marin
OPENAI_TTS_FORMAT=mp3
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
OPENAI_CHAT_MODEL=gpt-4o-mini

# Resolver de intents
USE_LOCAL_INTENT_RESOLVER=true

# Dialogflow ES opcional
DIALOGFLOW_PROJECT_ID=pontia-vlcl
DIALOGFLOW_LANGUAGE_CODE=es
GOOGLE_APPLICATION_CREDENTIALS=/app/secrets/dialogflow-service-account.json

# Whisper local en CPU
WHISPER_MODEL_SIZE=base
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
WHISPER_LANGUAGE=es

# RAG / ChromaDB
CHROMA_DIR=/app/data/chroma
CHROMA_COLLECTION=pontia_knowledge
RAG_TOP_K=4
RAG_MAX_DISTANCE=0.42

# API
APP_ENV=production
LOG_LEVEL=INFO
CORS_ORIGINS=https://voice.spark-ops.com,http://localhost:8000,http://127.0.0.1:8000
ANONYMIZED_TELEMETRY=False
```

No subas el archivo `.env` a Git, ya que contiene claves privadas.

## Credenciales y secretos

La clave de OpenAI se configura en el archivo `.env`:

```env
OPENAI_API_KEY=sk-REEMPLAZAR
```

Si se quiere probar la integración con Google Dialogflow ES, coloca la cuenta de servicio aquí:

```text
secrets/dialogflow-service-account.json
```

Dentro del contenedor esa ruta se monta como:

```text
/app/secrets/dialogflow-service-account.json
```

Por eso en `.env` debe aparecer:

```env
GOOGLE_APPLICATION_CREDENTIALS=/app/secrets/dialogflow-service-account.json
```

En la versión actual, el runtime principal usa el resolver local de intents:

```env
USE_LOCAL_INTENT_RESOLVER=true
```

## Nota sobre Dialogflow ES

El repositorio incluye la exportación técnica del agente Dialogflow ES en:

```text
dialogflow/DialogFlow-Export.zip
```

También se incluye el código fuente del agente en:

```text
dialogflow/agent_source/
```

Durante las pruebas se importaron los intents en Google Dialogflow ES y se verificó que estaban presentes, pero la llamada `detectIntent` devolvía `None` incluso con frases exactas como `hola` o `que hay que entregar`. Para mantener una demo funcional y cumplir el flujo conversacional requerido, se implementó un resolver local de intents en:

```text
app/services/local_intent_resolver.py
```

Este resolver reproduce los conceptos necesarios para la evaluación: intents, frases de entrenamiento, entidades con expresiones regulares, contexto de sesión, seguimiento multi-turno y llamadas a webhooks internos.

La exportación de Dialogflow se mantiene en el repositorio para revisión técnica.

## Arranque con Docker

Desde la raíz del proyecto:

```bash
docker compose up -d --build
```

Para ver logs:

```bash
docker compose logs -f app
```

Para parar el proyecto:

```bash
docker compose down
```

Para recrear el contenedor después de cambiar `.env`, código o dependencias:

```bash
docker compose up -d --force-recreate --build
```

## Ingesta de la base de conocimiento

Antes de probar consultas RAG, ingesta los documentos de `knowledge_base/`:

```bash
docker compose run --rm app python scripts/ingest.py --source knowledge_base --reset
```

Los documentos incluidos son:

```text
knowledge_base/faq_plataforma.md
knowledge_base/laboratorio_devops.md
```

La base vectorial se guarda en:

```text
data/chroma/
```

## Uso de la aplicación

Una vez arrancado el contenedor, abre:

```text
http://localhost:8000
```

En producción, si el dominio está configurado con proxy inverso y HTTPS:

```text
https://voice.spark-ops.com
```

La interfaz permite:

- grabar una pregunta con el micrófono;
- enviar una pregunta escrita;
- ver la transcripción;
- ver la respuesta textual;
- escuchar la respuesta sintetizada.

El frontend incluye frases de prueba para que los testers sepan qué decir y evitar transcripciones demasiado libres.

## Frases recomendadas para la demo

Pruebas básicas:

```text
hola
que puedes hacer
cual es el horario de soporte
```

Acceso y evaluación:

```text
no puedo entrar a la plataforma
que hay que entregar
como se entrega la evaluacion
```

Tickets y soporte:

```text
consulta el ticket SOP-12345
abre un ticket de docker para DEVOPS-101
quiero crear una incidencia de acceso
```

RAG y documentación técnica:

```text
como arreglo el error de docker no encontrado
que dice el manual sobre kubernetes
tengo un error tecnico en el laboratorio
```

Flujo multi-turno:

```text
quiero modificar mi email
cambia mi correo a alumno@example.com
confirmar
```

## Endpoints principales

```text
GET  /health
GET  /
POST /api/text
POST /api/voice
POST /dialogflow/webhook
```

Ejemplo de prueba textual:

```bash
curl -s -X POST http://127.0.0.1:8000/api/text \
  -H "Content-Type: application/json" \
  -d '{"text":"que hay que entregar","session_id":"test"}' | python3 -m json.tool
```

Ejemplo de prueba del webhook:

```bash
curl -s -X POST http://127.0.0.1:8000/dialogflow/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "session": "local/test",
    "queryResult": {
      "queryText": "como arreglo el error de docker no encontrado",
      "action": "rag.query",
      "parameters": {}
    }
  }' | python3 -m json.tool
```

## Pruebas

Para ejecutar las pruebas automatizadas:

```bash
docker compose run --rm app pytest -q
```

También se puede probar manualmente la salud del servicio:

```bash
curl http://127.0.0.1:8000/health
```

## Entregables incluidos

Este repositorio contiene los elementos necesarios para la entrega técnica:

```text
docs/Informe Proyecto.pdf          # Informe del proyecto
docs/Diagrama.png                  # Diagrama de arquitectura
dialogflow/DialogFlow-Export.zip   # Exportación del agente Dialogflow ES
app/                               # Código fuente de la aplicación
scripts/                           # Scripts de ingesta y utilidades
```