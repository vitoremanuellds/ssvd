"""Script assembly — the versions step as one script per interpreter.

The assembled script is ``before`` (user) + fetch glue + ``after`` (user),
all in the ``use`` interpreter, executed once (spec §3.1). The glue resolves
``{VAR}`` url placeholders at runtime by direct name lookup (bash ``${!name}``,
python ``globals()``, js ``eval``), falling back to the ``variables`` map and
the built-ins ``{program}``/``{dest}`` (before-vars win on conflict).

One module per interpreter (:mod:`ssvd.glue.bash`, :mod:`ssvd.glue.python`,
:mod:`ssvd.glue.js`); the table-driven :func:`assemble` and ``RESULT_LIMIT``
below are the package's public API.
"""

from ..errors import SsvdError

from .bash import _BASH_GLUE, _BASH_URL_ONLY_TAIL
from .js import _JS_GLUE, _JS_URL_ONLY_TAIL
from .python import _PYTHON_GLUE, _PYTHON_URL_ONLY_TAIL

#: 100 KiB — above this, RESULT is omitted with a warning.
RESULT_LIMIT = 100 * 1024


def assemble(use: str, before: list[str], after: list[str] | None) -> str:
    """Build the full versions-step script for ``use`` ∈ {bash, python, js}.

    ``after=None`` means url-only mode: the glue prints the fetched bodies
    (they are the pair streams); otherwise ``after`` transforms them.
    """
    try:
        glue, url_only_tail, extras = _ASSEMBLIES[use]
    except KeyError:
        raise SsvdError(f"unknown versions-step interpreter '{use}'")
    tail = url_only_tail if after is None else _block(after)
    script = (_block(before) + "\n" + glue).replace("__TAIL__", tail)
    for placeholder, replacement in extras.items():
        script = script.replace(placeholder, replacement)
    return script.replace("__LIMIT__", str(RESULT_LIMIT))


def _block(lines: list[str]) -> str:
    return "\n".join(lines) if lines else ""


_ASSEMBLIES = {
    "bash": (_BASH_GLUE, _BASH_URL_ONLY_TAIL, {"__RESULT__": "result_"}),
    "python": (_PYTHON_GLUE, _PYTHON_URL_ONLY_TAIL, {}),
    "js": (_JS_GLUE, _JS_URL_ONLY_TAIL, {}),
}