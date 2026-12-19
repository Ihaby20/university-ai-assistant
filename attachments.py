import io
import zipfile
from uuid import uuid4
from pathlib import Path
from pypdf import PdfReader
from docx import Document

MAX_BYTES = 10 * 1024 * 1024
MAX_FILES = 5
MAX_TEXT = 60000
MIMES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
         '.webp': 'image/webp', '.pdf': 'application/pdf',
         '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
         '.txt': 'text/plain', '.csv': 'text/csv'}


def extract(file, vision):
    data = file.getvalue()
    ext = Path(file.name).suffix.lower()
    if ext not in MIMES or len(data) > MAX_BYTES or not data:
        raise ValueError('Use a supported, nonempty file of at most 10 MB.')
    text = ''
    if ext in ('.png', '.jpg', '.jpeg', '.webp'):
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > 25000000:
                raise ValueError('Image exceeds 25 million pixels.')
            image.verify()
        if not vision:
            raise ValueError('This model is not configured for image understanding. Select a vision model.')
    elif ext == '.pdf':
        if not data.startswith(b'%PDF-'):
            raise ValueError('Invalid PDF.')
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted or len(reader.pages) > 150:
            raise ValueError('Use an unencrypted PDF of at most 150 pages.')
        text = '\n\n'.join(f'Page {i + 1}\n{p.extract_text() or ""}' for i, p in enumerate(reader.pages))
        if not text.strip():
            raise ValueError('This PDF has no extractable text. Upload page images with a vision model.')
    elif ext == '.docx':
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 30 * 1024 * 1024:
                raise ValueError('Document expands beyond the safe size limit.')
        doc = Document(io.BytesIO(data))
        text = '\n'.join(p.text for p in doc.paragraphs)
        text += '\n' + '\n'.join(' | '.join(c.text for c in r.cells) for t in doc.tables for r in t.rows)
    else:
        text = data.decode('utf-8-sig')
    if len(text) > MAX_TEXT:
        raise ValueError('Document exceeds 60,000 characters. Upload a relevant excerpt.')
    return dict(name=Path(file.name).name, mime=MIMES[ext], text=text, data=data,
                image=ext in ('.png', '.jpg', '.jpeg', '.webp'))


def upload(store, file):
    path = f'{store.uid}/{uuid4()}/{file["name"]}'
    store.db.storage.from_('attachments').upload(path, file['data'], {'content-type': file['mime']})
    return {k: v for k, v in file.items() if k != 'data'} | {'path': path}


def download(store, attachment):
    return store.db.storage.from_('attachments').download(attachment['path'])
