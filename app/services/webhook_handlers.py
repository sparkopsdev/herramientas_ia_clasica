import logging
import random
import re
from datetime import datetime
from typing import Any, Dict, List

from app.models import DialogflowWebhookResponse
from app.services.rag import RAGService

logger = logging.getLogger(__name__)

TICKET_RE = re.compile(r'\b[A-Z]{2,4}-\d{4,8}\b', re.IGNORECASE)
COURSE_RE = re.compile(r'\b(?:IA|DEVOPS|CLOUD)-\d{3}\b', re.IGNORECASE)


def text_response(text: str, output_contexts: List[Dict[str, Any]] | None = None) -> Dict[str, Any]:
    payload = DialogflowWebhookResponse(
        fulfillmentText=text,
        fulfillmentMessages=[{'text': {'text': [text]}}],
        outputContexts=output_contexts,
    )
    return payload.model_dump(exclude_none=True)


def _get_query(req: Dict[str, Any]) -> str:
    return (req.get('queryResult') or {}).get('queryText') or ''


def _get_params(req: Dict[str, Any]) -> Dict[str, Any]:
    return (req.get('queryResult') or {}).get('parameters') or {}


def _get_action(req: Dict[str, Any]) -> str:
    query_result = req.get('queryResult') or {}
    return query_result.get('action') or (query_result.get('intent') or {}).get('displayName') or ''


def _session(req: Dict[str, Any]) -> str:
    return req.get('session') or 'local-session'


def _ctx(session: str, name: str, lifespan: int, parameters: Dict[str, Any] | None = None) -> Dict[str, Any]:
    return {
        'name': f'{session}/contexts/{name}',
        'lifespanCount': lifespan,
        'parameters': parameters or {},
    }


class DialogflowWebhookHandler:
    def __init__(self, rag_service: RAGService | None = None) -> None:
        self.rag_service = rag_service or RAGService()

    def handle(self, req: Dict[str, Any]) -> Dict[str, Any]:
        action = _get_action(req)
        query = _get_query(req)
        params = _get_params(req)
        logger.info('Webhook action=%s query=%s params=%s', action, query, params)

        if action == 'rag.query' or 'documentacion' in action.lower():
            return self.handle_rag(query)
        if action == 'ticket.create':
            return self.create_ticket(req)
        if action == 'ticket.status':
            return self.ticket_status(req)
        if action == 'email.change.request':
            return self.email_change_request(req)
        if action == 'email.change.confirm':
            return self.email_change_confirm(req)
        if action == 'course.schedule':
            return self.course_schedule(req)
        if action == 'topic.resume':
            return text_response('Retomamos el flujo anterior. Dime el codigo de ticket o vuelve a formular la consulta tecnica.')
        if action == 'cancel':
            return text_response('Operacion cancelada. Podemos empezar de nuevo cuando quieras.')
        return text_response('He recibido tu solicitud, pero este webhook no tiene un manejador especifico para esa accion.')

    def handle_rag(self, query: str) -> Dict[str, Any]:
        result = self.rag_service.answer(query)
        if not result.found:
            return text_response(result.answer)
        source_hint = ''
        if result.sources:
            readable = ', '.join(sorted({str(src.get('source', 'documento')) for src in result.sources if src}))
            source_hint = f'\n\nFuentes consultadas: {readable}' if readable else ''
        return text_response(result.answer + source_hint)

    def create_ticket(self, req: Dict[str, Any]) -> Dict[str, Any]:
        query = _get_query(req)
        params = _get_params(req)
        course = params.get('codigo_curso') or self._first(COURSE_RE, query) or 'sin curso indicado'
        issue_type = params.get('tipo_incidencia') or 'incidencia tecnica'
        code = f'SOP-{random.randint(10000, 99999)}'
        text = (
            f'He creado el ticket {code} para {issue_type} en {course}. '
            'Lo he marcado con prioridad normal. Recibiras actualizacion cuando soporte lo revise.'
        )
        return text_response(text, [_ctx(_session(req), 'last_ticket', 5, {'codigo_ticket': code})])

    def ticket_status(self, req: Dict[str, Any]) -> Dict[str, Any]:
        query = _get_query(req)
        params = _get_params(req)
        code = params.get('codigo_ticket') or self._first(TICKET_RE, query)
        if not code:
            return text_response('Necesito el codigo del ticket. Por ejemplo: SOP-12345.', [_ctx(_session(req), 'awaiting_ticket_code', 3)])
        code = str(code).upper()
        states = ['abierto y pendiente de asignacion', 'en revision por soporte', 'resuelto y pendiente de confirmacion']
        state = states[sum(ord(c) for c in code) % len(states)]
        return text_response(f'El ticket {code} esta {state}.')

    def email_change_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        params = _get_params(req)
        email = params.get('email') or params.get('mail')
        if not email:
            return text_response('Indica el nuevo correo electronico que quieres asociar a tu cuenta.', [_ctx(_session(req), 'awaiting_new_email', 3)])
        return text_response(
            f'Voy a cambiar el correo a {email}. Di confirmar para aplicar el cambio o cancelar para descartarlo.',
            [_ctx(_session(req), 'confirm_email_change', 3, {'email': email})],
        )

    def email_change_confirm(self, req: Dict[str, Any]) -> Dict[str, Any]:
        output_contexts = (req.get('queryResult') or {}).get('outputContexts') or []
        email = None
        for ctx in output_contexts:
            if 'confirm_email_change' in ctx.get('name', ''):
                email = (ctx.get('parameters') or {}).get('email')
                break
        if not email:
            return text_response('No encuentro un cambio de correo pendiente. Vuelve a indicar el nuevo email.')
        return text_response(f'Confirmado. He registrado la solicitud de cambio de correo a {email}.')

    def course_schedule(self, req: Dict[str, Any]) -> Dict[str, Any]:
        query = _get_query(req)
        params = _get_params(req)
        course = params.get('codigo_curso') or self._first(COURSE_RE, query) or 'el curso solicitado'
        date = params.get('date') or params.get('fecha') or 'la proxima sesion programada'
        return text_response(f'Para {course}, la clase practica asociada a {date} se imparte de 18:00 a 20:00 hora peninsular.')

    @staticmethod
    def _first(pattern: re.Pattern[str], text: str) -> str | None:
        match = pattern.search(text or '')
        return match.group(0) if match else None
