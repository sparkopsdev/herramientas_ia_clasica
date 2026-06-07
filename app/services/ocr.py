import logging
from pathlib import Path
from typing import Iterable

import fitz  # PyMuPDF
import pytesseract
from PIL import Image

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {'.pdf', '.png', '.jpg', '.jpeg', '.tiff', '.bmp', '.txt', '.md'}


def extract_text(path: str | Path, language: str = 'spa+eng') -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in {'.txt', '.md'}:
        return path.read_text(encoding='utf-8', errors='ignore')
    if suffix == '.pdf':
        return extract_pdf(path, language=language)
    if suffix in {'.png', '.jpg', '.jpeg', '.tiff', '.bmp'}:
        return extract_image(path, language=language)
    raise ValueError(f'Extension no soportada para OCR/ingesta: {suffix}')


def extract_image(path: Path, language: str = 'spa+eng') -> str:
    with Image.open(path) as img:
        return pytesseract.image_to_string(img, lang=language)


def extract_pdf(path: Path, language: str = 'spa+eng') -> str:
    chunks: list[str] = []
    with fitz.open(path) as doc:
        for index, page in enumerate(doc, start=1):
            text = page.get_text('text').strip()
            if len(text) < 40:
                logger.info('PDF page %s has little text; running OCR fallback', index)
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                img = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
                text = pytesseract.image_to_string(img, lang=language).strip()
            if text:
                chunks.append(f'--- pagina {index} ---\n{text}')
    return '\n\n'.join(chunks)


def iter_documents(source: str | Path) -> Iterable[Path]:
    source = Path(source)
    if source.is_file() and source.suffix.lower() in SUPPORTED_EXTENSIONS:
        yield source
        return
    for path in sorted(source.rglob('*')):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield path
