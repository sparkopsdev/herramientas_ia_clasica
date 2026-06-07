import logging
from functools import lru_cache
from pathlib import Path

from faster_whisper import WhisperModel

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class WhisperSTTService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        logger.info(
            'Loading Whisper model=%s device=%s compute_type=%s',
            settings.whisper_model_size,
            settings.whisper_device,
            settings.whisper_compute_type,
        )
        self.model = WhisperModel(
            settings.whisper_model_size,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
        )

    def transcribe(self, audio_path: str | Path) -> str:
        segments, info = self.model.transcribe(
            str(audio_path),
            language=self.settings.whisper_language or None,
            vad_filter=True,
            beam_size=5,
        )
        text = ' '.join(segment.text.strip() for segment in segments).strip()
        logger.info('Transcription language=%s prob=%.2f text=%s', info.language, info.language_probability, text[:120])
        return text


@lru_cache
def get_stt_service() -> WhisperSTTService:
    return WhisperSTTService(get_settings())
