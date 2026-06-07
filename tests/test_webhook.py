from app.services.webhook_handlers import DialogflowWebhookHandler


class DummyRAG:
    def answer(self, query):
        class Result:
            found = True
            answer = 'Respuesta RAG de prueba'
            sources = [{'source': 'dummy.md'}]
        return Result()


def test_ticket_status_with_regex():
    handler = DialogflowWebhookHandler(rag_service=DummyRAG())
    response = handler.handle({'session': 's', 'queryResult': {'action': 'ticket.status', 'queryText': 'estado SOP-12345', 'parameters': {}}})
    assert 'SOP-12345' in response['fulfillmentText']


def test_rag_response():
    handler = DialogflowWebhookHandler(rag_service=DummyRAG())
    response = handler.handle({'session': 's', 'queryResult': {'action': 'rag.query', 'queryText': 'docker', 'parameters': {}}})
    assert 'Respuesta RAG' in response['fulfillmentText']
