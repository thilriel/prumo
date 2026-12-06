"""Core domain models and services (UI-independent where possible)."""

from .document import Document, detect_language
from .file_service import FileReadResult, FileService
from .project_config import EffectiveFileConfig, resolve_file_config

__all__ = [
    "Document",
    "EffectiveFileConfig",
    "FileReadResult",
    "FileService",
    "detect_language",
    "resolve_file_config",
]
