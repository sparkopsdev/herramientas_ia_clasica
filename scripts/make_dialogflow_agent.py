"""Genera la exportacion Dialogflow ES incluida en dialogflow/agent_export.zip."""
from __future__ import annotations

import json
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dialogflow' / 'agent_source'
ZIP = ROOT / 'dialogflow' / 'agent_export.zip'


def uid() -> str:
    return str(uuid.uuid4())


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def phrase(text: str, annotations: List[Dict[str, Any]] | None = None) -> Dict[str, Any]:
    if not annotations:
        return {'id': uid(), 'data': [{'text': text}], 'isTemplate': False, 'count': 0, 'updated': 0}
    data = []
    pos = 0
    for ann in sorted(annotations, key=lambda item: text.index(item['text'])):
        start = text.index(ann['text'], pos)
        if start > pos:
            data.append({'text': text[pos:start]})
        data.append({
            'text': ann['text'],
            'alias': ann['alias'],
            'meta': ann['meta'],
            'userDefined': True,
        })
        pos = start + len(ann['text'])
    if pos < len(text):
        data.append({'text': text[pos:]})
    return {'id': uid(), 'data': data, 'isTemplate': False, 'count': 0, 'updated': 0}


def intent(name: str, training: List[Dict[str, Any]], speech: List[str], action: str = '', webhook: bool = False, contexts: List[str] | None = None, affected: List[str] | None = None, parameters: List[Dict[str, Any]] | None = None) -> None:
    body = {
        'id': uid(),
        'name': name,
        'auto': True,
        'contexts': contexts or [],
        'responses': [{
            'resetContexts': False,
            'action': action,
            'affectedContexts': [{'name': ctx, 'lifespan': 3} for ctx in (affected or [])],
            'parameters': parameters or [],
            'messages': [{'type': 0, 'title': '', 'textToSpeech': '', 'lang': 'es', 'speech': [] if webhook else speech}],
            'defaultResponsePlatforms': {},
            'speech': [],
        }],
        'priority': 500000,
        'webhookUsed': webhook,
        'webhookForSlotFilling': False,
        'fallbackIntent': False,
        'events': [],
        'conditionalResponses': [],
        'condition': '',
        'conditionalFollowupEvents': [],
    }
    write_json(OUT / 'intents' / f'{name}.json', body)
    write_json(OUT / 'intents' / f'{name}_usersays_es.json', training)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    if ZIP.exists():
        ZIP.unlink()
    (OUT / 'intents').mkdir(parents=True)
    (OUT / 'entities').mkdir(parents=True)

    write_json(OUT / 'agent.json', {
        'description': 'Asistente de soporte tecnico para PontIA CloudLab con webhook RAG y servicios de voz externos.',
        'language': 'es',
        'shortDescription': 'Soporte tecnico CloudLab',
        'examples': '',
        'linkToDocs': '',
        'displayName': 'PontIA CloudLab Voice Agent',
        'disableInteractionLogs': False,
        'disableStackdriverLogs': True,
        'defaultTimezone': 'Europe/Madrid',
        'webhook': {
            'url': 'https://REEMPLAZAR-POR-TU-DOMINIO/dialogflow/webhook',
            'headers': {},
            'available': True,
            'useForDomains': False,
            'cloudFunctionsEnabled': False,
            'cloudFunctionsInitialized': False,
        },
        'isPrivate': True,
        'customClassifierMode': 'use.after',
    })
    write_json(OUT / 'package.json', {'version': '1.0.0'})

    # Entidades personalizadas, dos de ellas Regexp.
    entities = {
        'codigo_ticket': {'regexp': True, 'entries': [r'[A-Z]{2,4}-\d{4,8}', r'[A-Z]{2,4}\s?\d{4,8}']},
        'codigo_curso': {'regexp': True, 'entries': [r'(IA|DEVOPS|CLOUD)-\d{3}', r'(IA|DEVOPS|CLOUD)\s?\d{3}']},
        'tipo_incidencia': {'regexp': False, 'entries': ['acceso', 'laboratorio', 'docker', 'kubernetes', 'evaluacion', 'credenciales']},
    }
    for name, cfg in entities.items():
        write_json(OUT / 'entities' / f'{name}.json', {
            'id': uid(),
            'name': name,
            'isOverridable': True,
            'isEnum': not cfg['regexp'],
            'isRegexp': cfg['regexp'],
            'automatedExpansion': False,
            'allowFuzzyExtraction': False,
            'kind': 'KIND_REGEXP' if cfg['regexp'] else 'KIND_MAP',
        })
        write_json(OUT / 'entities' / f'{name}_entries_es.json', [
            {'value': value, 'synonyms': [value]} for value in cfg['entries']
        ])

    intent('Saludo soporte', [phrase(t) for t in ['hola', 'buenas', 'buenos dias', 'necesito ayuda']], [
        'Hola, soy el asistente de soporte de PontIA CloudLab. Puedes preguntarme por acceso, horarios, tickets o documentacion tecnica.'
    ])
    intent('Ayuda general', [phrase(t) for t in ['que puedes hacer', 'en que me ayudas', 'opciones disponibles']], [
        'Puedo ayudarte con acceso, horarios, tickets, incidencias de laboratorio y consultas tecnicas mediante RAG.'
    ])
    intent('Horario soporte', [phrase(t) for t in ['cual es el horario de soporte', 'cuando atiende soporte', 'horario de atencion']], [
        'El soporte atiende de lunes a viernes de 9:00 a 18:00 hora peninsular. Fuera de horario puedes dejar un ticket.'
    ])
    intent('Acceso plataforma', [phrase(t) for t in ['no puedo entrar a la plataforma', 'como accedo al campus', 'he olvidado mi contraseña']], [
        'Accede al campus con tu correo de matricula. Si olvidaste la contrasena, usa recuperar contrasena y revisa spam antes de abrir ticket.'
    ])
    intent('Informacion evaluacion', [phrase(t) for t in ['como se entrega la evaluacion', 'que hay que entregar', 'criterios de evaluacion']], [
        'La entrega debe incluir informe PDF, video de demostracion, codigo fuente y exportacion ZIP del agente Dialogflow ES.'
    ])
    intent('Consultar Documentacion RAG', [phrase(t) for t in [
        'como arreglo el error de docker no encontrado',
        'consulta en la documentacion como levantar el laboratorio',
        'que dice el manual sobre kubernetes',
        'tengo un error tecnico en el laboratorio',
    ]], [], action='rag.query', webhook=True, affected=['rag_active'])
    intent('Crear ticket soporte', [
        phrase('abre un ticket de docker para DEVOPS-101', [{'text': 'docker', 'alias': 'tipo_incidencia', 'meta': '@tipo_incidencia'}, {'text': 'DEVOPS-101', 'alias': 'codigo_curso', 'meta': '@codigo_curso'}]),
        phrase('quiero crear una incidencia de acceso', [{'text': 'acceso', 'alias': 'tipo_incidencia', 'meta': '@tipo_incidencia'}]),
        phrase('abre una incidencia para el laboratorio'),
    ], [], action='ticket.create', webhook=True, affected=['last_ticket'], parameters=[
        {'id': uid(), 'required': False, 'dataType': '@tipo_incidencia', 'name': 'tipo_incidencia', 'value': '$tipo_incidencia', 'isList': False},
        {'id': uid(), 'required': False, 'dataType': '@codigo_curso', 'name': 'codigo_curso', 'value': '$codigo_curso', 'isList': False},
    ])
    intent('Consultar estado ticket', [
        phrase('consulta el ticket SOP-12345', [{'text': 'SOP-12345', 'alias': 'codigo_ticket', 'meta': '@codigo_ticket'}]),
        phrase('como va mi ticket ABC-98765', [{'text': 'ABC-98765', 'alias': 'codigo_ticket', 'meta': '@codigo_ticket'}]),
        phrase('estado del ticket'),
    ], [], action='ticket.status', webhook=True, affected=['awaiting_ticket_code'], parameters=[
        {'id': uid(), 'required': False, 'dataType': '@codigo_ticket', 'name': 'codigo_ticket', 'value': '$codigo_ticket', 'isList': False},
    ])
    intent('Cambiar email solicitud', [
        phrase('cambia mi correo a alumno@example.com', [{'text': 'alumno@example.com', 'alias': 'email', 'meta': '@sys.email'}]),
        phrase('quiero modificar mi email'),
    ], [], action='email.change.request', webhook=True, affected=['confirm_email_change'], parameters=[
        {'id': uid(), 'required': False, 'dataType': '@sys.email', 'name': 'email', 'value': '$email', 'isList': False},
    ])
    intent('Cambiar email confirmar', [phrase(t) for t in ['confirmar', 'si confirmo', 'aplica el cambio']], [], action='email.change.confirm', webhook=True, contexts=['confirm_email_change'])
    intent('Horario curso', [
        phrase('cuando es la clase de IA-101 el viernes', [{'text': 'IA-101', 'alias': 'codigo_curso', 'meta': '@codigo_curso'}, {'text': 'viernes', 'alias': 'date', 'meta': '@sys.date'}]),
        phrase('horario de CLOUD-201', [{'text': 'CLOUD-201', 'alias': 'codigo_curso', 'meta': '@codigo_curso'}]),
    ], [], action='course.schedule', webhook=True, parameters=[
        {'id': uid(), 'required': False, 'dataType': '@codigo_curso', 'name': 'codigo_curso', 'value': '$codigo_curso', 'isList': False},
        {'id': uid(), 'required': False, 'dataType': '@sys.date', 'name': 'date', 'value': '$date', 'isList': False},
    ])
    intent('Cancelar operacion', [phrase(t) for t in ['cancelar', 'olvida eso', 'no quiero continuar']], [], action='cancel', webhook=True)
    intent('Volver tema anterior', [phrase(t) for t in ['volvamos al tema anterior', 'retoma la consulta', 'sigue con lo de antes']], [], action='topic.resume', webhook=True)

    with zipfile.ZipFile(ZIP, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for path in OUT.rglob('*'):
            if path.is_file():
                zf.write(path, path.relative_to(OUT))
    print(f'Generated {ZIP}')


if __name__ == '__main__':
    main()
