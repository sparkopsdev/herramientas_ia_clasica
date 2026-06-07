import base64
import logging
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.models import TextRequest, TextResponse, VoiceResponse
from app.services.dialogflow_es import DialogflowESService
from app.services.stt_whisper import get_stt_service
from app.services.tts_openai import OpenAITTSService
from app.services.webhook_handlers import DialogflowWebhookHandler

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title='PontIA Voice Conversational Agent', version='1.0.0')
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)
app.mount('/static', StaticFiles(directory='app/static'), name='static')


def get_dialogflow_service(settings: Settings = Depends(get_settings)) -> DialogflowESService:
    return DialogflowESService(settings=settings)


@app.get('/', response_class=HTMLResponse)
def index() -> str:
    return Path('app/static/index.html').read_text(encoding='utf-8')


@app.get('/health')
def health(settings: Settings = Depends(get_settings)) -> Dict[str, Any]:
    return {
        'status': 'ok',
        'intent_resolver': 'local' if settings.use_local_intent_resolver else 'dialogflow-es',
        'dialogflow_enabled': bool(settings.dialogflow_project_id) and not settings.use_local_intent_resolver,
        'tts_enabled': bool(settings.openai_api_key),
        'whisper_device': settings.whisper_device,
        'chroma_dir': str(settings.chroma_dir),
    }


@app.post('/api/text', response_model=TextResponse)
def chat_text(payload: TextRequest, dialogflow_service: DialogflowESService = Depends(get_dialogflow_service)) -> Dict[str, Any]:
    return dialogflow_service.detect_text(payload.text, payload.session_id)


@app.post('/api/voice', response_model=VoiceResponse)
async def chat_voice(
    audio: UploadFile = File(...),
    session_id: str | None = Form(None),
    settings: Settings = Depends(get_settings),
    dialogflow_service: DialogflowESService = Depends(get_dialogflow_service),
) -> Dict[str, Any]:
    suffix = Path(audio.filename or 'audio.webm').suffix or '.webm'
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(await audio.read())
        audio_path = Path(tmp.name)
    try:
        text = get_stt_service().transcribe(audio_path)
        if not text:
            raise HTTPException(status_code=422, detail='No se ha podido transcribir audio con contenido.')
        result = dialogflow_service.detect_text(text, session_id or str(uuid.uuid4()))
        tts = OpenAITTSService(settings)
        audio_bytes = tts.synthesize(result['response'])
        return {
            **result,
            'audio_base64': base64.b64encode(audio_bytes).decode('ascii'),
            'audio_mime': tts.mime_type,
        }
    finally:
        audio_path.unlink(missing_ok=True)


@app.post('/dialogflow/webhook')
async def dialogflow_webhook(request: Request) -> Dict[str, Any]:
    body = await request.json()
    handler = DialogflowWebhookHandler()
    return handler.handle(body)
