"""Run the assembled versions-step script in one subprocess."""

import os
import subprocess
import tempfile
from pathlib import Path

from .errors import SsvdError
from .utils import failed_detail

#: ``use`` value -> (executable, script filename in the work dir).
_INTERPRETERS = {
    "bash": ("bash", "step.sh"),
    "python": ("python3", "step.py"),
    "js": ("node", "step.js"),
}

#: ``use`` value -> argv that parses-checks a script file without running it.
#: A script that fails its check almost always means ``use`` does not match
#: the ``before``/``after`` code — caught before any network fetch runs.
_SYNTAX_CHECKS = {
    "bash": lambda path: ["bash", "-n", str(path)],
    "python": lambda path: [
        "python3",
        "-c",
        "import sys; compile(open(sys.argv[1], encoding='utf-8').read(), sys.argv[1], 'exec')",
        str(path),
    ],
    "js": lambda path: ["node", "--check", str(path)],
}


def run_script(use: str, script: str, env_extra: dict[str, str]) -> str:
    """Write ``script`` into a fresh work dir and run it once; return stdout.

    ``SSVD_WORKDIR`` points at the work dir (removed afterwards). The script
    is parse-checked with the ``use`` interpreter first — a script that does
    not parse (almost always a ``use`` that does not match the code) raises
    :class:`SsvdError` before anything runs. A non-zero exit then raises
    :class:`SsvdError` carrying the script's stderr — fail fast, no partial
    results (spec §3.1).
    """
    if use not in _INTERPRETERS:
        raise SsvdError(f"unknown versions-step interpreter '{use}'")
    command, filename = _INTERPRETERS[use]
    with tempfile.TemporaryDirectory(prefix="ssvd-step-") as workdir:
        script_path = Path(workdir) / filename
        script_path.write_text(script, encoding="utf-8")
        env = {**os.environ, **env_extra, "SSVD_WORKDIR": workdir}
        check = subprocess.run(
            _SYNTAX_CHECKS[use](script_path),
            capture_output=True,
            text=True,
            cwd=workdir,
        )
        if check.returncode != 0:
            raise SsvdError(
                f"versions step is not valid {use} (check 'use' matches "
                f"your before/after code): {failed_detail(check)}"
            )
        proc = subprocess.run(
            [command, str(script_path)],
            capture_output=True,
            text=True,
            env=env,
            cwd=workdir,
        )
        if proc.returncode != 0:
            raise SsvdError(f"versions step failed ({use}): {failed_detail(proc)}")
        return proc.stdout