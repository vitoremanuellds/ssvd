"""Registry config schema validation and atomic storage.

Validation mirrors the spec §3 schema (:mod:`ssvd.registry.validation`);
storage writes one JSON file per program under
``$SSVD_HOME/configs/<program>.json`` atomically (temp file + ``os.replace``,
:mod:`ssvd.registry.storage`). The public API is re-exported here so every
``from ssvd.registry import X`` call site keeps working.
"""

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
]