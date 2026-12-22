"""Document files: checking an upload and keeping the file on disk. No database here.

A document is stored exactly as it came. Its type comes from the file name, and the content must
match that type: an .exe renamed to .pdf, or a picture renamed to .docx, is refused. The check
looks at the file's own structure (the PDF header, the Office/ZIP container, text without binary
bytes); it does not open or run anything inside, and a ZIP archive is never unpacked.

Layout under settings.upload_dir: documents/<key>.<ext>, and archive/documents/ for deleted ones.
"""

import unicodedata
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath, PureWindowsPath

from backend.app.core.config import settings

ARCHIVE_DIR = "archive"
_FOLDER = "documents"
NAME_MAX_LENGTH = 200

_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # old Office files: .doc, .xls, .ppt
# Control bytes never found in text (tab, line feed, form feed and carriage return are allowed).
_TEXT_BYTES = bytes(range(32, 256)) + b"\t\n\f\r"


class InvalidDocument(Exception):
    """The type is not accepted, or the content does not match the file name, or the file is empty."""


class DocumentTooLarge(Exception):
    """The file is bigger than settings.max_document_mb."""


def _is_pdf(raw: bytes) -> bool:
    # Some generators put a few bytes before the header; readers look in the first kilobyte.
    return b"%PDF-" in raw[:1024]


def _is_ole(raw: bytes) -> bool:
    return raw.startswith(_OLE_SIGNATURE)


def _zip(raw: bytes) -> zipfile.ZipFile | None:
    """The ZIP container, or None. Only its table of contents is read, nothing is unpacked."""
    try:
        return zipfile.ZipFile(BytesIO(raw))
    except (zipfile.BadZipFile, OSError, ValueError):
        return None


def _is_zip(raw: bytes) -> bool:
    return _zip(raw) is not None


def _ooxml(folder: str) -> Callable[[bytes], bool]:
    """New Office files (.docx, .xlsx, .pptx): a ZIP with [Content_Types].xml and its own folder."""

    def check(raw: bytes) -> bool:
        archive = _zip(raw)
        if archive is None:
            return False
        names = archive.namelist()
        return "[Content_Types].xml" in names and any(name.startswith(folder) for name in names)

    return check


def _odf(mimetype: str) -> Callable[[bytes], bool]:
    """OpenDocument files (.odt, .ods, .odp): a ZIP whose "mimetype" entry names the kind."""

    def check(raw: bytes) -> bool:
        archive = _zip(raw)
        if archive is None:
            return False
        try:
            info = archive.getinfo("mimetype")
            # The entry is a few dozen bytes; a big one is not an OpenDocument file.
            return info.file_size < 256 and archive.read(info).strip() == mimetype.encode()
        except (KeyError, zipfile.BadZipFile, OSError, ValueError, NotImplementedError):
            return False

    return check


def _is_rtf(raw: bytes) -> bool:
    return raw.startswith(b"{\\rtf")


def _is_text(raw: bytes) -> bool:
    """Plain text in any 8-bit encoding (UTF-8, Windows-1251…): no binary control bytes."""
    return not raw.translate(None, _TEXT_BYTES)


@dataclass(frozen=True)
class DocumentType:
    media_type: str
    matches: Callable[[bytes], bool]


_OPENDOCUMENT = "application/vnd.oasis.opendocument"
_OPENXML = "application/vnd.openxmlformats-officedocument"

# Accepted extensions (#46). A new one needs a content check here and a line in DESIGN.md.
DOCUMENT_TYPES: dict[str, DocumentType] = {
    "pdf": DocumentType("application/pdf", _is_pdf),
    "doc": DocumentType("application/msword", _is_ole),
    "docx": DocumentType(f"{_OPENXML}.wordprocessingml.document", _ooxml("word/")),
    "xls": DocumentType("application/vnd.ms-excel", _is_ole),
    "xlsx": DocumentType(f"{_OPENXML}.spreadsheetml.sheet", _ooxml("xl/")),
    "ppt": DocumentType("application/vnd.ms-powerpoint", _is_ole),
    "pptx": DocumentType(f"{_OPENXML}.presentationml.presentation", _ooxml("ppt/")),
    "odt": DocumentType(f"{_OPENDOCUMENT}.text", _odf(f"{_OPENDOCUMENT}.text")),
    "ods": DocumentType(f"{_OPENDOCUMENT}.spreadsheet", _odf(f"{_OPENDOCUMENT}.spreadsheet")),
    "odp": DocumentType(f"{_OPENDOCUMENT}.presentation", _odf(f"{_OPENDOCUMENT}.presentation")),
    "rtf": DocumentType("application/rtf", _is_rtf),
    "txt": DocumentType("text/plain", _is_text),
    "csv": DocumentType("text/csv", _is_text),
    "zip": DocumentType("application/zip", _is_zip),
}


@dataclass(frozen=True)
class PreparedDocument:
    """A checked document, ready to save."""

    data: bytes
    file_name: str
    extension: str


def max_document_bytes() -> int:
    return settings.max_document_mb * 1024 * 1024


def prepare_document(raw: bytes, file_name: str | None) -> PreparedDocument:
    """Check an uploaded document against its name. CPU-bound for big files: run it in a thread."""
    if len(raw) > max_document_bytes():
        raise DocumentTooLarge(len(raw))
    name = clean_file_name(file_name)
    extension = PurePosixPath(name).suffix.lower().lstrip(".")
    document_type = DOCUMENT_TYPES.get(extension)
    if document_type is None or not raw or not document_type.matches(raw):
        raise InvalidDocument(name)
    return PreparedDocument(data=raw, file_name=name, extension=extension)


def clean_file_name(file_name: str | None) -> str:
    """The name to show and to give back on download: no folders, no control characters, not too long."""
    name = PureWindowsPath(PurePosixPath(file_name or "").name).name
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip().strip(".")
    if len(name) > NAME_MAX_LENGTH:
        path = PurePosixPath(name)
        name = path.stem[: NAME_MAX_LENGTH - len(path.suffix)] + path.suffix
    return name or "document"


def media_type(extension: str) -> str:
    return DOCUMENT_TYPES[extension].media_type if extension in DOCUMENT_TYPES else "application/octet-stream"


def new_key() -> str:
    return uuid.uuid4().hex


def save_file(key: str, document: PreparedDocument) -> None:
    path = file_path(key, document.extension)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(document.data)


def file_path(key: str, extension: str, *, archived: bool = False) -> Path:
    base = Path(settings.upload_dir)
    if archived:
        base = base / ARCHIVE_DIR
    return base / _FOLDER / f"{key}.{extension}"


def archive_file(key: str, extension: str) -> None:
    """Move a deleted document to the archive; nothing is erased."""
    source = file_path(key, extension)
    if not source.exists():
        return
    target = file_path(key, extension, archived=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    source.replace(target)


def remove_file(key: str, extension: str) -> None:
    """Undo save_file for a document that never made it into the database."""
    file_path(key, extension).unlink(missing_ok=True)
