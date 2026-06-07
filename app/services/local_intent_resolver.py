import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Pattern

from app.services.webhook_handlers import DialogflowWebhookHandler

logger = logging.getLogger(__name__)

TICKET_RE = re.compile(r'\b[A-Z]{2,4}-\d{4,8}\b', re.IGNORECASE)
COURSE_RE = re.compile(r'\b(?:IA|DEVOPS|CLOUD)-\d{3}\b', re.IGNORECASE)
EMAIL_RE = re.compile(r'\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b', re.IGNORECASE)
DATE_RE = re.compile(
    r'\b(?:\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|'
    r'lunes|martes|miercoles|miércoles|jueves|viernes|sabado|sábado|domingo|'
    r'hoy|manana|mañana|pasado manana|pasado mañana)\b',
    re.IGNORECASE,
)

STOPWORDS = {
    'a', 'al', 'algo', 'como', 'con', 'cual', 'cuando', 'de', 'del', 'dime', 'el',
    'en', 'es', 'hay', 'la', 'las', 'lo', 'los', 'me', 'mi', 'mis', 'para', 'por',
    'que', 'quiero', 'se', 'sobre', 'un', 'una', 'y', 'yo', 'puedes', 'podrias',
}


def normalize(text: str) -> str:
    value = unicodedata.normalize('NFKD', text or '')
    value = ''.join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower()
    value = re.sub(r'[^a-z0-9@._+-]+', ' ', value)
    return re.sub(r'\s+', ' ', value).strip()


def tokens(text: str) -> set[str]:
    return {token for token in normalize(text).split() if token and token not in STOPWORDS}


@dataclass(frozen=True)
class IntentDefinition:
    name: str
    action: str
    training_phrases: List[str]
    response: str | None = None
    patterns: List[Pattern[str]] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    webhook: bool = False
    required_context: str | None = None
    output_context: str | None = None
    clears_context: bool = False
    score_boost: float = 0.0


@dataclass
class SessionState:
    contexts: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    last_intent: str | None = None
    last_response: str | None = None
    last_params: Dict[str, Any] = field(default_factory=dict)


class LocalIntentResolver:
    """Deterministic local replacement for Dialogflow ES intent resolution.

    It keeps the same conceptual pieces used in the Dialogflow export: intents,
    training phrases, regex entities, actions, fulfillment/webhook actions and
    conversational contexts. State is in memory and keyed by session_id.
    """

    _sessions: Dict[str, SessionState] = {}

    def __init__(self, webhook_handler: DialogflowWebhookHandler | None = None) -> None:
        self.webhook_handler = webhook_handler or DialogflowWebhookHandler()
        self.intents = self._build_intents()

    def detect_text(self, text: str, session_id: str) -> Dict[str, Any]:
        state = self._sessions.setdefault(session_id, SessionState())
        clean_text = text or ''
        params = self._extract_entities(clean_text)

        interrupt_intent = self._detect_interrupt(clean_text)
        if interrupt_intent:
            result = self._execute(interrupt_intent, clean_text, session_id, params, state, score=1.0)
            return result

        contextual_intent = self._detect_contextual(clean_text, state)
        if contextual_intent:
            result = self._execute(contextual_intent, clean_text, session_id, params, state, score=1.0)
            return result

        intent, score = self._best_intent(clean_text)
        if not intent or score < 0.18:
            intent = self._fallback_intent()
            score = 0.0

        return self._execute(intent, clean_text, session_id, params, state, score=score)

    def _execute(
        self,
        intent: IntentDefinition,
        text: str,
        session_id: str,
        params: Dict[str, Any],
        state: SessionState,
        score: float,
    ) -> Dict[str, Any]:
        if intent.clears_context:
            state.contexts.clear()

        if intent.name == 'Volver tema anterior':
            response_text = self._resume_previous_topic(state)
            state.last_intent = intent.name
            state.last_response = response_text
            return self._response(text, response_text, session_id, intent, params, score, 'local-static')

        response_text = ''
        source = 'local-static'

        if intent.webhook:
            webhook_req = self._webhook_request(intent, text, session_id, params, state)
            webhook_response = self.webhook_handler.handle(webhook_req)
            response_text = webhook_response.get('fulfillmentText') or ''
            output_contexts = webhook_response.get('outputContexts') or []
            self._merge_output_contexts(state, output_contexts)
            source = 'local-webhook' if intent.action != 'rag.query' else 'local-rag'
        elif callable(getattr(self, f'_handle_{intent.action.replace(".", "_")}', None)):
            handler: Callable[[str, Dict[str, Any], SessionState], str] = getattr(
                self, f'_handle_{intent.action.replace(".", "_")}'
            )
            response_text = handler(text, params, state)
        else:
            response_text = intent.response or 'Puedo ayudarte con acceso, horarios, tickets y documentacion tecnica.'

        if intent.output_context:
            state.contexts[intent.output_context] = {'lifespan': 3, 'parameters': params}

        state.last_intent = intent.name
        state.last_response = response_text
        state.last_params = params
        self._decrease_contexts(state)
        return self._response(text, response_text, session_id, intent, params, score, source)

    def _response(
        self,
        text: str,
        response_text: str,
        session_id: str,
        intent: IntentDefinition,
        params: Dict[str, Any],
        score: float,
        source: str,
    ) -> Dict[str, Any]:
        return {
            'text': text,
            'response': response_text,
            'session_id': session_id,
            'source': source,
            'metadata': {
                'intent': intent.name,
                'action': intent.action,
                'confidence': round(score, 3),
                'matched': intent.name != 'Default Fallback Intent',
                'parameters': params,
                'resolver': 'local-intent-resolver',
            },
        }

    def _best_intent(self, text: str) -> tuple[IntentDefinition | None, float]:
        normalized = normalize(text)
        input_tokens = tokens(text)
        best: tuple[IntentDefinition | None, float] = (None, 0.0)

        for intent in self.intents:
            if intent.required_context:
                continue
            if intent.name == 'Default Fallback Intent':
                continue

            score = intent.score_boost
            for pattern in intent.patterns:
                if pattern.search(text):
                    score += 0.55

            for keyword in intent.keywords:
                if normalize(keyword) in normalized:
                    score += 0.20

            for phrase in intent.training_phrases:
                phrase_norm = normalize(phrase)
                phrase_tokens = tokens(phrase)
                if not phrase_tokens:
                    continue
                if normalized == phrase_norm:
                    score += 1.0
                elif phrase_norm in normalized or normalized in phrase_norm:
                    score += 0.70
                else:
                    overlap = len(input_tokens & phrase_tokens) / max(len(phrase_tokens), 1)
                    if overlap >= 0.50:
                        score += overlap * 0.55

            if score > best[1]:
                best = (intent, score)

        return best

    def _detect_interrupt(self, text: str) -> IntentDefinition | None:
        normalized = normalize(text)
        if any(word in normalized for word in ['cancelar', 'cancela', 'olvida eso', 'no quiero continuar']):
            return self._intent_by_name('Cancelar operacion')
        if any(word in normalized for word in ['volvamos', 'retoma', 'sigue con lo de antes']):
            return self._intent_by_name('Volver tema anterior')
        return None

    def _detect_contextual(self, text: str, state: SessionState) -> IntentDefinition | None:
        normalized = normalize(text)
        if 'awaiting_ticket_code' in state.contexts and TICKET_RE.search(text):
            return self._intent_by_name('Consultar estado ticket')
        if 'awaiting_new_email' in state.contexts and EMAIL_RE.search(text):
            return self._intent_by_name('Cambiar email solicitud')
        if 'confirm_email_change' in state.contexts and any(word in normalized.split() for word in ['si', 'confirmo', 'confirmar', 'aplica']):
            return self._intent_by_name('Cambiar email confirmar')
        if 'confirm_email_change' in state.contexts and any(word in normalized for word in ['cancelar', 'no confirmar', 'descarta']):
            return self._intent_by_name('Cancelar operacion')
        return None

    def _extract_entities(self, text: str) -> Dict[str, Any]:
        params: Dict[str, Any] = {}
        if match := TICKET_RE.search(text):
            params['codigo_ticket'] = match.group(0).upper()
        if match := COURSE_RE.search(text):
            params['codigo_curso'] = match.group(0).upper()
        if match := EMAIL_RE.search(text):
            params['email'] = match.group(0)
        if match := DATE_RE.search(text):
            params['fecha'] = match.group(0)
        issue_type = self._issue_type(text)
        if issue_type:
            params['tipo_incidencia'] = issue_type
        return params

    def _issue_type(self, text: str) -> str | None:
        normalized = normalize(text)
        if 'docker' in normalized:
            return 'incidencia de Docker'
        if 'kubernetes' in normalized or 'k8s' in normalized:
            return 'incidencia de Kubernetes'
        if 'acceso' in normalized or 'entrar' in normalized or 'password' in normalized or 'contrasena' in normalized:
            return 'incidencia de acceso'
        if 'laboratorio' in normalized or 'error' in normalized:
            return 'incidencia tecnica de laboratorio'
        return None

    def _webhook_request(
        self,
        intent: IntentDefinition,
        text: str,
        session_id: str,
        params: Dict[str, Any],
        state: SessionState,
    ) -> Dict[str, Any]:
        output_contexts = []
        for ctx_name, ctx_value in state.contexts.items():
            output_contexts.append(
                {
                    'name': f'local/{session_id}/contexts/{ctx_name}',
                    'lifespanCount': ctx_value.get('lifespan', 1),
                    'parameters': ctx_value.get('parameters', {}),
                }
            )
        return {
            'session': f'local/{session_id}',
            'queryResult': {
                'queryText': text,
                'action': intent.action,
                'parameters': params,
                'intent': {'displayName': intent.name},
                'outputContexts': output_contexts,
            },
        }

    def _merge_output_contexts(self, state: SessionState, contexts: List[Dict[str, Any]]) -> None:
        for ctx in contexts:
            name = (ctx.get('name') or '').split('/contexts/')[-1]
            if not name:
                continue
            lifespan = int(ctx.get('lifespanCount') or 0)
            if lifespan <= 0:
                state.contexts.pop(name, None)
                continue
            state.contexts[name] = {'lifespan': lifespan, 'parameters': ctx.get('parameters') or {}}

    def _decrease_contexts(self, state: SessionState) -> None:
        for name in list(state.contexts):
            state.contexts[name]['lifespan'] = int(state.contexts[name].get('lifespan', 1)) - 1
            if state.contexts[name]['lifespan'] <= 0:
                state.contexts.pop(name, None)

    def _handle_platform_access(self, text: str, params: Dict[str, Any], state: SessionState) -> str:
        return (
            'Para recuperar el acceso, revisa primero que estas usando el correo academico correcto. '
            'Si has olvidado la contrasena, solicita el restablecimiento desde la pantalla de login. '
            'Si sigue fallando, puedo abrir una incidencia de acceso.'
        )

    def _handle_support_schedule(self, text: str, params: Dict[str, Any], state: SessionState) -> str:
        return 'El horario de soporte es de lunes a viernes de 9:00 a 18:00. Para incidencias criticas de laboratorio se prioriza la respuesta dentro del mismo dia lectivo.'

    def _handle_evaluation_info(self, text: str, params: Dict[str, Any], state: SessionState) -> str:
        return (
            'La entrega debe incluir el informe PDF, el video de demostracion, el codigo fuente con README y la exportacion del agente. '
            'Para la demo conviene mostrar una pregunta estatica, una operacion dinamica con webhook y una consulta RAG.'
        )

    def _handle_help(self, text: str, params: Dict[str, Any], state: SessionState) -> str:
        return (
            'Puedo ayudarte con acceso a la plataforma, horarios de soporte, informacion de entrega, creacion y consulta de tickets, '
            'cambios de email y preguntas tecnicas de laboratorios usando RAG.'
        )

    def _handle_greeting(self, text: str, params: Dict[str, Any], state: SessionState) -> str:
        return 'Hola, soy el asistente de voz de PontIA CloudLab. Puedes preguntarme por acceso, horarios, tickets, entrega de la evaluacion o errores de laboratorio.'

    def _handle_cancel(self, text: str, params: Dict[str, Any], state: SessionState) -> str:
        return 'Operacion cancelada. Podemos empezar de nuevo cuando quieras.'

    def _handle_fallback(self, text: str, params: Dict[str, Any], state: SessionState) -> str:
        return (
            'No he encontrado una intencion clara para esa frase. Puedes probar con: que puedes hacer, '
            'no puedo entrar a la plataforma, cual es el horario de soporte, que hay que entregar, '
            'consulta el ticket SOP-12345 o tengo un error tecnico en el laboratorio.'
        )

    def _resume_previous_topic(self, state: SessionState) -> str:
        if state.last_response:
            return f'Retomo el tema anterior. {state.last_response}'
        return 'No tengo un tema anterior activo. Puedes preguntarme por acceso, horarios, tickets o documentacion tecnica.'

    def _intent_by_name(self, name: str) -> IntentDefinition:
        for intent in self.intents:
            if intent.name == name:
                return intent
        return self._fallback_intent()

    def _fallback_intent(self) -> IntentDefinition:
        return self._intent_by_name('Default Fallback Intent') if any(i.name == 'Default Fallback Intent' for i in self.intents) else self.intents[-1]

    def _build_intents(self) -> List[IntentDefinition]:
        return [
            IntentDefinition(
                name='Cambiar email solicitud',
                action='email.change.request',
                training_phrases=['cambia mi correo a alumno@example.com', 'quiero modificar mi email', 'actualiza mi correo electronico'],
                patterns=[EMAIL_RE],
                keywords=['correo', 'email', 'mail'],
                webhook=True,
            ),
            IntentDefinition(
                name='Consultar Documentacion RAG',
                action='rag.query',
                training_phrases=[
                    'como arreglo el error de docker no encontrado',
                    'consulta en la documentacion como levantar el laboratorio',
                    'que dice el manual sobre kubernetes',
                    'tengo un error tecnico en el laboratorio',
                ],
                keywords=['documentacion', 'manual', 'docker', 'kubernetes', 'laboratorio', 'error', 'comando', 'contenedor'],
                webhook=True,
                score_boost=0.05,
            ),
            IntentDefinition(
                name='Acceso plataforma',
                action='platform.access',
                training_phrases=['no puedo entrar a la plataforma', 'como accedo al campus', 'he olvidado mi contraseña', 'no puedo iniciar sesion'],
                keywords=['entrar', 'acceso', 'campus', 'plataforma', 'login', 'contrasena', 'password'],
            ),
            IntentDefinition(
                name='Consultar estado ticket',
                action='ticket.status',
                training_phrases=['consulta el ticket SOP-12345', 'como va mi ticket ABC-98765', 'estado del ticket'],
                patterns=[TICKET_RE],
                keywords=['estado', 'consulta', 'ticket', 'como va'],
                webhook=True,
            ),
            IntentDefinition(
                name='Informacion evaluacion',
                action='evaluation.info',
                training_phrases=['como se entrega la evaluacion', 'que hay que entregar', 'criterios de evaluacion'],
                keywords=['entrega', 'entregar', 'evaluacion', 'criterios', 'video', 'informe', 'codigo fuente'],
            ),
            IntentDefinition(
                name='Volver tema anterior',
                action='topic.resume',
                training_phrases=['volvamos al tema anterior', 'retoma la consulta', 'sigue con lo de antes'],
                keywords=['volvamos', 'retoma', 'anterior'],
            ),
            IntentDefinition(
                name='Ayuda general',
                action='help',
                training_phrases=['que puedes hacer', 'en que me ayudas', 'opciones disponibles'],
                keywords=['ayuda', 'opciones', 'puedes hacer'],
            ),
            IntentDefinition(
                name='Cancelar operacion',
                action='cancel',
                training_phrases=['cancelar', 'olvida eso', 'no quiero continuar'],
                keywords=['cancelar', 'olvida', 'descarta'],
                clears_context=True,
            ),
            IntentDefinition(
                name='Saludo soporte',
                action='greeting',
                training_phrases=['hola', 'buenas', 'buenos dias', 'necesito ayuda'],
                keywords=['hola', 'buenas', 'saludos'],
            ),
            IntentDefinition(
                name='Crear ticket soporte',
                action='ticket.create',
                training_phrases=['abre un ticket de docker para DEVOPS-101', 'quiero crear una incidencia de acceso', 'abre una incidencia para el laboratorio'],
                patterns=[COURSE_RE],
                keywords=['abre', 'crear', 'ticket', 'incidencia', 'soporte'],
                webhook=True,
            ),
            IntentDefinition(
                name='Cambiar email confirmar',
                action='email.change.confirm',
                training_phrases=['confirmar', 'si confirmo', 'aplica el cambio'],
                keywords=['confirmar', 'confirmo', 'aplica'],
                webhook=True,
                required_context='confirm_email_change',
            ),
            IntentDefinition(
                name='Horario curso',
                action='course.schedule',
                training_phrases=['cuando es la clase de IA-101 el viernes', 'horario de CLOUD-201', 'cuando tengo clase de DEVOPS-101'],
                patterns=[COURSE_RE, DATE_RE],
                keywords=['clase', 'curso', 'horario', 'viernes', 'lunes', 'martes', 'miercoles', 'jueves'],
                webhook=True,
            ),
            IntentDefinition(
                name='Horario soporte',
                action='support.schedule',
                training_phrases=['cual es el horario de soporte', 'cuando atiende soporte', 'horario de atencion'],
                keywords=['horario de soporte', 'soporte', 'atiende', 'atencion'],
            ),
            IntentDefinition(
                name='Default Fallback Intent',
                action='fallback',
                training_phrases=[],
            ),
        ]
