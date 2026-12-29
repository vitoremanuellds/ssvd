"""Registry config schema validation and atomic storage.

Validation mirrors the spec §3 schema (:mod:`ssvd.registry.validation`);
storage writes one JSON file per program under
``$SSVD_HOME/configs/<program>.json`` atomically (temp file + ``os.replace``,
:mod:`ssvd.registry.storage`). The public API is re-exported here so every
``from ssvd.registry import X`` call site keeps working.
"""

from .archives import ARCHIVE_SUFFIXES, extract_archive
from .manifest import (
    MANIFEST_NAME,
    load_manifest,
    validate_manifest,
    validate_program_name,
)
from .records import (
    MODES,
    copy_tree,
    load_record,
    remove_copy,
    save_record,
    source_dir,
)
from .storage import (
    list_programs,
    load_config,
    read_json_object,
    remove_config,
    save_config,
)
from .validation import USE_VALUES, validate_config, validate_versions_step

__all__ = [
    "USE_VALUES",
    "validate_config",
    "validate_versions_step",
    "save_config",
    "load_config",
    "remove_config",
    "list_programs",
    "read_json_object",
    "MANIFEST_NAME",
    "load_manifest",
    "validate_manifest",
    "validate_program_name",
    "MODES",
    "save_record",
    "load_record",
    "source_dir",
    "copy_tree",
    "remove_copy",
    "ARCHIVE_SUFFIXES",
    "extract_archive",
]