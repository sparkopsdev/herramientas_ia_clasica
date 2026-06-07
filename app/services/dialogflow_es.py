import logging
import uuid
from typing import Any, Dict

from google.auth.exceptions import DefaultCredentialsError
from google.cloud import dialogflow_v2 as dialogflow
from google.api_core.exceptions import GoogleAPIError

from app.config import Settings
from app.services.local_intent_resolver import LocalIntentResolver
from app.services.webhook_handlers import DialogflowWebhookHandler

logger = logging.getLogger(__name__)


class DialogflowESService:
    def __init__(self, settings: Settings, webhook_handler: DialogflowWebhookHandler | None = None) -> None:
        self.settings = settings
        self.webhook_handler = webhook_handler or DialogflowWebhookHandler()
        self.local_resolver = LocalIntentResolver(self.webhook_handler)
        self.client = None
        if settings.dialogflow_project_id and not settings.use_local_intent_resolver:
            self.client = dialogflow.SessionsClient()

    def detect_text(self, text: str, session_id: str | None = None) -> Dict[str, Any]:
        session_id = session_id or str(uuid.uuid4())

        if self.settings.use_local_intent_resolver:
            logger.info('Resolviendo intent en local para session=%s', session_id)
            return self.local_resolver.detect_text(text, session_id)

        if not self.client or not self.settings.dialogflow_project_id:
            logger.warning('Dialogflow no configurado; usando resolver local')
            return self.local_resolver.detect_text(text, session_id)

        try:
            return self._detect_with_dialogflow(text, session_id)
        except (DefaultCredentialsError, GoogleAPIError, RuntimeError) as exc:
            logger.warning('Dialogflow ES no disponible; usando resolver local. error=%s', exc)
            result = self.local_resolver.detect_text(text, session_id)
            result['source'] = f"{result['source']}+dialogflow-fallback"
            result['metadata']['dialogflow_error'] = exc.__class__.__name__
            return result

    def _detect_with_dialogflow(self, text: str, session_id: str) -> Dict[str, Any]:
        session_path = self.client.session_path(self.settings.dialogflow_project_id, session_id)
        text_input = dialogflow.TextInput(text=text, language_code=self.settings.dialogflow_language_code)
        query_input = dialogflow.QueryInput(text=text_input)
        response = self.client.detect_intent(request={'session': session_path, 'query_input': query_input})
        query_result = response.query_result

        intent_name = query_result.intent.display_name if query_result.intent else None
        action = query_result.action or None
        confidence = query_result.intent_detection_confidence
        answer = (query_result.fulfillment_text or '').strip()

        if not answer:
            for message in query_result.fulfillment_messages:
                if message.text and message.text.text:
                    for candidate in message.text.text:
                        candidate = (candidate or '').strip()
                        if candidate:
                            answer = candidate
                            break
                if answer:
                    break

        if intent_name and answer:
            return {
                'text': text,
                'response': answer,
                'session_id': session_id,
                'source': 'dialogflow-es',
                'metadata': {
                    'intent': intent_name,
                    'matched': True,
                    'confidence': confidence,
                    'action': action,
                    'parameters': dict(query_result.parameters),
                    'resolver': 'dialogflow-es',
                },
            }

        logger.warning(
            'Dialogflow no encontro intent o devolvio respuesta vacia; usando resolver local. text=%s intent=%s action=%s confidence=%s',
            text,
            intent_name,
            action,
            confidence,
        )
        result = self.local_resolver.detect_text(text, session_id)
        result['source'] = f"{result['source']}+dialogflow-fallback"
        result['metadata']['dialogflow_intent'] = intent_name
        result['metadata']['dialogflow_matched'] = False
        result['metadata']['dialogflow_confidence'] = confidence
        result['metadata']['dialogflow_action'] = action
        result['metadata']['dialogflow_parameters'] = dict(query_result.parameters)
        return result
