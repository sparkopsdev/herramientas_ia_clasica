import logging
import tempfile
from pathlib import Path

from openai import OpenAI

from app.config import Settings

logger = logging.getLogger(__name__)


class OpenAITTSService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        if not settings.openai_api_key:
            raise RuntimeError('OPENAI_API_KEY no esta configurada; es obligatoria para TTS.')
        self.client = OpenAI(api_key=settings.openai_api_key)

    @property
    def mime_type(self) -> str:
        fmt = self.settings.openai_tts_format.lower()
        return {
            'mp3': 'audio/mpeg',
            'wav': 'audio/wav',
            'opus': 'audio/opus',
            'aac': 'audio/aac',
            'flac': 'audio/flac',
            'pcm': 'audio/pcm',
        }.get(fmt, 'audio/mpeg')

    def synthesize(self, text: str) -> bytes:
        safe_text = text.strip()[:4096]
        if not safe_text:
            safe_text = 'No he recibido texto para sintetizar.'
        suffix = '.' + self.settings.openai_tts_format.lower()
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            with self.client.audio.speech.with_streaming_response.create(
                model=self.settings.openai_tts_model,
                voice=self.settings.openai_tts_voice,
                input=safe_text,
                response_format=self.settings.openai_tts_format,
            ) as response:
                response.stream_to_file(tmp_path)
            data = tmp_path.read_bytes()
            logger.info('TTS synthesized %d bytes', len(data))
            return data
        finally:
            tmp_path.unlink(missing_ok=True)
