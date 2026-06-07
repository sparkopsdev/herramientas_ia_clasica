from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

    app_env: str = Field(default='local', alias='APP_ENV')
    log_level: str = Field(default='INFO', alias='LOG_LEVEL')
    cors_origins: str = Field(default='http://localhost:8000,http://127.0.0.1:8000', alias='CORS_ORIGINS')

    openai_api_key: str | None = Field(default=None, alias='OPENAI_API_KEY')
    openai_tts_model: str = Field(default='gpt-4o-mini-tts', alias='OPENAI_TTS_MODEL')
    openai_tts_voice: str = Field(default='marin', alias='OPENAI_TTS_VOICE')
    openai_tts_format: str = Field(default='mp3', alias='OPENAI_TTS_FORMAT')
    openai_embedding_model: str = Field(default='text-embedding-3-small', alias='OPENAI_EMBEDDING_MODEL')
    openai_chat_model: str = Field(default='gpt-4o-mini', alias='OPENAI_CHAT_MODEL')

    use_local_intent_resolver: bool = Field(default=True, alias='USE_LOCAL_INTENT_RESOLVER')
    dialogflow_project_id: str | None = Field(default=None, alias='DIALOGFLOW_PROJECT_ID')
    dialogflow_language_code: str = Field(default='es', alias='DIALOGFLOW_LANGUAGE_CODE')

    whisper_model_size: str = Field(default='base', alias='WHISPER_MODEL_SIZE')
    whisper_device: str = Field(default='cpu', alias='WHISPER_DEVICE')
    whisper_compute_type: str = Field(default='int8', alias='WHISPER_COMPUTE_TYPE')
    whisper_language: str = Field(default='es', alias='WHISPER_LANGUAGE')

    chroma_dir: Path = Field(default=Path('/app/data/chroma'), alias='CHROMA_DIR')
    chroma_collection: str = Field(default='pontia_knowledge', alias='CHROMA_COLLECTION')
    rag_top_k: int = Field(default=4, alias='RAG_TOP_K')
    rag_max_distance: float = Field(default=0.42, alias='RAG_MAX_DISTANCE')

    @property
    def cors_origin_list(self) -> List[str]:
        return [item.strip() for item in self.cors_origins.split(',') if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
