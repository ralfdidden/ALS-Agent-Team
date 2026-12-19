"""Private multi-format data investigation and strict read-only Google Drive access for the Personal pALS Environment."""

from .document_analyzer import (
    AnalysisReport,
    CauseHypothesisMatch,
    ParsedDocument,
    PersonalDocumentAnalyzer,
    SUPPORTED_EXTENSIONS,
    SlowingSuggestion,
    extract_document_bytes,
)
from .drive_client import (
    DriveConfig,
    DriveConfigurationError,
    DriveFetchResult,
    DriveFileEntry,
    DriveFolderListing,
    DriveReadOnlyViolationError,
    GoogleDriveReadOnlyClient,
    READONLY_SCOPE,
    load_drive_config,
)
from .file_rules import (
    ALLOWED_EXTENSIONS,
    MAX_FILE_BYTES,
    SkippedFile,
    classify_file,
    is_hidden_or_system_dir,
)

__all__ = [
    "ALLOWED_EXTENSIONS",
    "AnalysisReport",
    "CauseHypothesisMatch",
    "DriveConfig",
    "DriveConfigurationError",
    "DriveFetchResult",
    "DriveFileEntry",
    "DriveFolderListing",
    "DriveReadOnlyViolationError",
    "GoogleDriveReadOnlyClient",
    "MAX_FILE_BYTES",
    "ParsedDocument",
    "PersonalDocumentAnalyzer",
    "READONLY_SCOPE",
    "SUPPORTED_EXTENSIONS",
    "SkippedFile",
    "SlowingSuggestion",
    "classify_file",
    "extract_document_bytes",
    "is_hidden_or_system_dir",
    "load_drive_config",
]
