import argparse
import hashlib
import logging
from pathlib import Path
from typing import Iterable, List

import chromadb
from openai import OpenAI

from app.config import get_settings
from app.logging_config import configure_logging
from app.services.ocr import extract_text, iter_documents


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 140) -> List[str]:
    text = ' '.join(text.split())
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = max(0, end - overlap)
    return chunks


def embed_many(client: OpenAI, model: str, texts: List[str]) -> List[List[float]]:
    response = client.embeddings.create(model=model, input=texts)
    return [item.embedding for item in response.data]


def stable_id(source: Path, chunk: str, index: int) -> str:
    digest = hashlib.sha256(f'{source}:{index}:{chunk[:120]}'.encode('utf-8')).hexdigest()[:24]
    return f'{source.stem}-{index}-{digest}'


def main() -> None:
    parser = argparse.ArgumentParser(description='Ingesta OCR/Text -> ChromaDB para RAG')
    parser.add_argument('--source', default='knowledge_base', help='Directorio o fichero a ingestar')
    parser.add_argument('--reset', action='store_true', help='Borra la coleccion antes de ingestar')
    parser.add_argument('--ocr-language', default='spa+eng')
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level)
    logging.info('Iniciando ingesta desde %s', args.source)
    if not settings.openai_api_key:
        raise SystemExit('OPENAI_API_KEY es necesaria para calcular embeddings.')

    chroma = chromadb.PersistentClient(path=str(settings.chroma_dir))
    if args.reset:
        try:
            chroma.delete_collection(settings.chroma_collection)
        except Exception:
            pass
    collection = chroma.get_or_create_collection(name=settings.chroma_collection)
    client = OpenAI(api_key=settings.openai_api_key)

    total_chunks = 0
    for doc_path in iter_documents(args.source):
        logging.info('Procesando %s', doc_path)
        text = extract_text(doc_path, language=args.ocr_language)
        chunks = chunk_text(text)
        if not chunks:
            logging.warning('Sin texto util: %s', doc_path)
            continue
        embeddings = embed_many(client, settings.openai_embedding_model, chunks)
        ids = [stable_id(doc_path, chunk, idx) for idx, chunk in enumerate(chunks)]
        metadatas = [
            {'source': str(doc_path), 'chunk_index': idx, 'filename': doc_path.name}
            for idx in range(len(chunks))
        ]
        collection.upsert(ids=ids, documents=chunks, embeddings=embeddings, metadatas=metadatas)
        total_chunks += len(chunks)
    logging.info('Ingesta terminada. Chunks indexados: %s', total_chunks)


if __name__ == '__main__':
    main()
