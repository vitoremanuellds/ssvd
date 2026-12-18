"""Run the assembled versions-step script in one subprocess."""

import os
import subprocess
import tempfile
from pathlib import Path

from .errors import SsvdError

#: ``use`` value -> (executable, script filename in the work dir).
_INTERPRETERS = {
    "bash": ("bash", "step.sh"),
    "python": ("python3", "step.py"),
    "js": ("node", "step.js"),
}


def run_script(use: str, script: str, env_extra: dict[str, str]) -> str:
    """Write ``script`` into a fresh work dir and run it once; return stdout.

    ``SSVD_WORKDIR`` points at the work dir (removed afterwards). A non-zero
    exit raises :class:`SsvdError` carrying the script's stderr — fail fast,
    no partial results (spec §3.1).
    """
    if use not in _INTERPRETERS:
        raise SsvdError(f"unknown versions-step interpreter '{use}'")
    command, filename = _INTERPRETERS[use]
    with tempfile.TemporaryDirectory(prefix="ssvd-step-") as workdir:
        script_path = Path(workdir) / filename
        script_path.write_text(script, encoding="utf-8")
        env = {**os.environ, **env_extra, "SSVD_WORKDIR": workdir}
        proc = subprocess.run(
            [command, str(script_path)],
            capture_output=True,
            text=True,
            env=env,
            cwd=workdir,
        )
        if proc.returncode != 0:
            detail = (
                proc.stderr.strip()
                or proc.stdout.strip()
                or f"exit code {proc.returncode}"
            )
            raise SsvdError(f"versions step failed ({use}): {detail}")
        return proc.stdout