"""Python glue for the versions step — the ``python`` ``use`` value.

Resolves ``{VAR}`` by direct ``globals()`` lookup, fetches with
``urllib.request``, and exports bodies as ``RESULT_FILE_1..N`` +
``RESULT_COUNT``. Assembled by :func:`ssvd.glue.assemble`.
"""

_PYTHON_GLUE = '''
# --- ssvd glue: begin ---
import json as _svd_json
import os as _svd_os
import re as _svd_re
import sys as _svd_sys
import urllib.request as _svd_urllib

_svd_program = _svd_os.environ["SSVD_PROGRAM"]
_svd_dest = _svd_os.environ["SSVD_DEST"]
_svd_workdir = _svd_os.environ["SSVD_WORKDIR"]
_svd_limit = __LIMIT__
_svd_builtins = {"program": _svd_program, "dest": _svd_dest}
_svd_variables = _svd_json.loads(_svd_os.environ.get("SSVD_VARIABLES") or "{}")


def _svd_resolve(template):
    def _sub(match):
        name = match.group(1)
        scope = globals()
        if name in scope and not name.startswith("_"):
            return str(scope[name])
        if name in _svd_variables:
            return str(_svd_variables[name])
        if name in _svd_builtins:
            return _svd_builtins[name]
        raise SystemExit(f"ssvd: unresolved template variable {{{name}}}")

    return _svd_re.sub(r"\\{([A-Za-z_][A-Za-z0-9_]*)\\}", _sub, template)


def _svd_fetch(url):
    request = _svd_urllib.Request(url, headers={"User-Agent": "ssvd"})
    with _svd_urllib.urlopen(request, timeout=60) as response:
        return response.read()


_svd_paths = []
for _svd_i, _svd_url in enumerate(
    [u for u in _svd_os.environ.get("SSVD_URLS", "").splitlines() if u.strip()], 1
):
    try:
        _svd_body = _svd_fetch(_svd_resolve(_svd_url))
    except Exception as _svd_err:
        raise SystemExit(f"ssvd: fetch failed for {_svd_url}: {_svd_err}")
    _svd_path = _svd_os.path.join(_svd_workdir, "result_" + str(_svd_i))
    with open(_svd_path, "wb") as _svd_fh:
        _svd_fh.write(_svd_body)
    _svd_paths.append(_svd_path)
    _svd_os.environ[f"RESULT_FILE_{_svd_i}"] = _svd_path

_svd_os.environ["RESULT_COUNT"] = str(len(_svd_paths))
if _svd_paths:
    _svd_os.environ["RESULT_FILE"] = _svd_paths[0]
    if _svd_os.path.getsize(_svd_paths[0]) <= _svd_limit:
        with open(_svd_paths[0], encoding="utf-8") as _svd_fh:
            _svd_os.environ["RESULT"] = _svd_fh.read()
    else:
        print(
            "ssvd: RESULT omitted (first body over 100 KiB); use RESULT_FILE",
            file=_svd_sys.stderr,
        )
__TAIL__
'''

_PYTHON_URL_ONLY_TAIL = '''
for _svd_path in _svd_paths:
    with open(_svd_path, "rb") as _svd_fh:
        _svd_body = _svd_fh.read()
    _svd_sys.stdout.write(_svd_body.decode("utf-8"))
    if not _svd_body.endswith(b"\\n"):
        _svd_sys.stdout.write("\\n")
raise SystemExit(0)
'''