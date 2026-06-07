import logging
from typing import Any, Dict, List

import chromadb
from openai import OpenAI

from app.config import Settings, get_settings
from app.models import RagAnswer

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Eres un asistente tecnico de soporte para estudiantes de PontIA CloudLab.
Responde en espanol, de forma breve y accionable. Usa exclusivamente el contexto recuperado.
Si el contexto no contiene la respuesta, dilo claramente y sugiere abrir un ticket.
No inventes URLs, credenciales, plazos ni politicas."""


class RAGService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = OpenAI(api_key=self.settings.openai_api_key) if self.settings.openai_api_key else None
        self.chroma = chromadb.PersistentClient(path=str(self.settings.chroma_dir))
        self.collection = self.chroma.get_or_create_collection(name=self.settings.chroma_collection)

    def _require_openai(self) -> OpenAI:
        if not self.client:
            raise RuntimeError('OPENAI_API_KEY no esta configurada; RAG necesita embeddings y generacion.')
        return self.client

    def embed(self, text: str) -> List[float]:
        client = self._require_openai()
        response = client.embeddings.create(model=self.settings.openai_embedding_model, input=text)
        return response.data[0].embedding

    def retrieve(self, query: str) -> Dict[str, Any]:
        embedding = self.embed(query)
        return self.collection.query(
            query_embeddings=[embedding],
            n_results=self.settings.rag_top_k,
            include=['documents', 'metadatas', 'distances'],
        )

    def answer(self, query: str) -> RagAnswer:
        try:
            results = self.retrieve(query)
        except Exception as exc:
            logger.exception('RAG retrieval failed')
            return RagAnswer(
                answer=f'No puedo consultar la base de conocimiento ahora mismo: {exc}',
                found=False,
                sources=[],
            )

        docs = (results.get('documents') or [[]])[0]
        metadatas = (results.get('metadatas') or [[]])[0]
        distances = (results.get('distances') or [[]])[0]
        if not docs:
            return RagAnswer(answer='No encuentro informacion relevante en la base de conocimiento.', found=False)

        best_distance = min(distances) if distances else 1.0
        if best_distance > self.settings.rag_max_distance:
            return RagAnswer(
                answer='No tengo informacion suficiente en la base de conocimiento para responder con seguridad.',
                found=False,
                sources=[dict(m or {}) for m in metadatas],
                distances=[float(d) for d in distances],
            )

        context_blocks = []
        for idx, doc in enumerate(docs, start=1):
            meta = metadatas[idx - 1] if idx - 1 < len(metadatas) else {}
            source = meta.get('source', 'documento') if isinstance(meta, dict) else 'documento'
            context_blocks.append(f'[Fuente {idx}: {source}]\n{doc}')
        context = '\n\n'.join(context_blocks)

        client = self._require_openai()
        try:
            completion = client.chat.completions.create(
                model=self.settings.openai_chat_model,
                temperature=0.2,
                messages=[
                    {'role': 'system', 'content': SYSTEM_PROMPT},
                    {'role': 'user', 'content': f'Contexto recuperado:\n{context}\n\nPregunta del usuario: {query}'},
                ],
            )
            answer = completion.choices[0].message.content or 'No he podido generar una respuesta.'
        except Exception as exc:
            logger.exception('LLM generation failed')
            answer = f'He recuperado informacion, pero no he podido generar la respuesta final: {exc}'

        sources = []
        for meta, distance in zip(metadatas, distances):
            item = dict(meta or {})
            item['distance'] = float(distance)
            sources.append(item)

        return RagAnswer(answer=answer.strip(), found=True, sources=sources, distances=[float(d) for d in distances])
