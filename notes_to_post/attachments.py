"""Public post attachments: EXIF-stripped notes image plus safe study-source link.

Original uploads, source extracts, secrets and unrelated data stay private.
Only an explicitly opted-in, EXIF-stripped JPEG copy is published under the
site's own base path. Both links are rendered from structured per-post
metadata, never from model-written Markdown.
"""
import re
from pathlib import Path

from PIL import Image, ImageOps

from .sources import validate_url

NOTES_SUBDIR = Path('assets/notes')
FILENAME = re.compile(r'[a-z0-9-]{1,100}\.jpg')
MAX_EDGE = 1600


def public_filename(slug):
    return slug + '.jpg'


def make_public_image(src, dest, edge=MAX_EDGE):
    """Create an EXIF-stripped public JPEG copy of a private notes photo."""
    src, dest = Path(src), Path(dest)
    with Image.open(src) as raw:
        if raw.format not in {'JPEG', 'PNG', 'WEBP'}:
            raise ValueError('Supported notes formats: JPEG, PNG, WebP')
        image = ImageOps.exif_transpose(raw).convert('RGB')
    image.thumbnail((edge, edge))
    dest.parent.mkdir(parents=True, exist_ok=True)
    # No exif argument: the public copy carries no EXIF metadata.
    image.save(dest, 'JPEG', quality=85, optimize=True)
    return dest


def validate_attachments(record):
    """Validate structured attachments; missing key means a legacy post.

    New records carry ``attachments.source_url`` mirroring ``source.url``
    and, only with explicit opt-in, ``attachments.notes_image``. Returns
    ``(notes_file, notes_alt, source_url)`` with ``notes_*`` None when no
    public image is attached. Raises ValueError on unsafe URLs, path
    traversal, or a notes filename that does not match the post slug.
    """
    attachments = record.get('attachments')
    source_url = (record.get('source') or {}).get('url', '')
    if attachments is None:
        if source_url:
            validate_url(source_url)
        return None, None, source_url or None
    if not isinstance(attachments, dict):
        raise ValueError('Attachments must be structured per-post metadata')
    allowed = {'notes_image', 'source_url'}
    if any(key not in allowed for key in attachments):
        raise ValueError('Unsupported attachments field')
    declared = attachments.get('source_url')
    if not isinstance(declared, str) or not declared:
        raise ValueError('Attachments require a structured source URL')
    validate_url(declared)
    if declared != source_url:
        raise ValueError('Attachments source URL must match the post source')
    notes = attachments.get('notes_image')
    if notes is None:
        return None, None, declared
    if not isinstance(notes, dict) or set(notes) != {'file', 'alt'}:
        raise ValueError('Notes image attachment must carry a file and alt text')
    filename, alt = notes['file'], notes['alt']
    if not isinstance(filename, str) or not FILENAME.fullmatch(filename):
        raise ValueError('Notes image filename is invalid')
    if '/' in filename or filename != public_filename(record.get('slug', '')):
        raise ValueError('Notes image must be the slug-named public JPEG')
    if not isinstance(alt, str) or not 8 <= len(alt.strip()) <= 300:
        raise ValueError('Notes image requires meaningful alt text')
    return filename, alt.strip(), declared


def view(record, base):
    """Precompute base-pathed attachment URLs for templates."""
    filename, alt, source_url = validate_attachments(record)
    notes_url = base + 'assets/notes/' + filename if filename else None
    return {'notes_url': notes_url, 'notes_alt': alt, 'source_url': source_url}
