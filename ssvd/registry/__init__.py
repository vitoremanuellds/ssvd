"""Program-folder registration: manifests, records, archives, storage.

``ssvd.toml`` manifests validate via :mod:`ssvd.registry.manifest`;
``{program, source, mode}`` records live under
``$SSVD_HOME/configs/<program>.json`` (:mod:`ssvd.registry.records`,
written atomically); archives extract zip-slip-safe via
:mod:`ssvd.registry.archives`. The public API is re-exported here so every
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
from .storage import list_programs, remove_config

__all__ = [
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
    "list_programs",
    "remove_config",
]