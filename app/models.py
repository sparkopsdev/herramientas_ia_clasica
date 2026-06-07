from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional


class TextRequest(BaseModel):
    text: str = Field(..., min_length=1)
    session_id: str | None = None


class TextResponse(BaseModel):
    text: str
    response: str
    session_id: str
    source: str = 'dialogflow'
    metadata: Dict[str, Any] = Field(default_factory=dict)


class VoiceResponse(TextResponse):
    audio_base64: str
    audio_mime: str = 'audio/mpeg'


class DialogflowWebhookResponse(BaseModel):
    fulfillmentText: str
    fulfillmentMessages: List[Dict[str, Any]] | None = None
    outputContexts: Optional[List[Dict[str, Any]]] = None
    source: str = 'pontia-webhook'


class RagAnswer(BaseModel):
    answer: str
    found: bool
    sources: List[Dict[str, Any]] = Field(default_factory=list)
    distances: List[float] = Field(default_factory=list)
