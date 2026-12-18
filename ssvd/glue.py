"""Script assembly — the versions step as one script per interpreter.

The assembled script is ``before`` (user) + fetch glue + ``after`` (user),
all in the ``use`` interpreter, executed once (spec §3.1). The glue resolves
``{VAR}`` url placeholders at runtime by direct name lookup (bash ``${!name}``,
python ``globals()``, js ``eval``), falling back to the ``variables`` map and
the built-ins ``{program}``/``{dest}`` (before-vars win on conflict).
"""

from .errors import SsvdError

#: 100 KiB — above this, RESULT is omitted with a warning.
RESULT_LIMIT = 100 * 1024


def assemble(use: str, before: list[str], after: list[str] | None) -> str:
    """Build the full versions-step script for ``use`` ∈ {bash, python, js}.

    ``after=None`` means url-only mode: the glue prints the fetched bodies
    (they are the pair streams); otherwise ``after`` transforms them.
    """
    if use == "bash":
        return _assemble_bash(before, after)
    if use == "python":
        return _assemble_python(before, after)
    if use == "js":
        return _assemble_js(before, after)
    raise SsvdError(f"unknown versions-step interpreter '{use}'")


def _block(lines: list[str]) -> str:
    return "\n".join(lines) if lines else ""


# --------------------------------------------------------------------------
# bash
# --------------------------------------------------------------------------

_BASH_GLUE = r"""
# --- ssvd glue: begin ---
_svd_program="$SSVD_PROGRAM"
_svd_dest="$SSVD_DEST"
_svd_workdir="$SSVD_WORKDIR"
_svd_limit=__LIMIT__

declare -A _svd_vars=( [program]="$_svd_program" [dest]="$_svd_dest" )
if [ -n "$SSVD_VARIABLES" ]; then
  while IFS=$'\t' read -r _svd_k _svd_v; do
    [ -n "$_svd_k" ] && _svd_vars["$_svd_k"]="$_svd_v"
  done < <(python3 -c 'import json, os
for _k, _v in json.loads(os.environ.get("SSVD_VARIABLES") or "{}").items():
    if isinstance(_v, str):
        print(_k, _v, sep="\t")')
fi

_svd_resolve() {
  local _tpl="$1" _name _repl
  while [[ "$_tpl" == *"{"*"}"* ]]; do
    [[ "$_tpl" =~ \{([A-Za-z_][A-Za-z0-9_]*)\} ]] || break
    _name="${BASH_REMATCH[1]}"
    if [ -n "${!_name+x}" ]; then
      _repl="${!_name}"
    elif [ -n "${_svd_vars[$_name]+x}" ]; then
      _repl="${_svd_vars[$_name]}"
    else
      echo "ssvd: unresolved template variable {_name}" >&2
      exit 1
    fi
    _tpl="${_tpl//\{$_name\}/$_repl}"
  done
  printf '%s' "$_tpl"
}

_svd_fetch() {
  local _url="$1" _out="$2"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL -A ssvd --max-time 60 -o "$_out" "$_url" || return 1
  elif command -v wget >/dev/null 2>&1; then
    wget -q -U ssvd -O "$_out" "$_url" || return 1
  else
    python3 -c 'import sys, urllib.request
try:
    _req = urllib.request.Request(sys.argv[1], headers={"User-Agent": "ssvd"})
    with urllib.request.urlopen(_req, timeout=60) as _r, open(sys.argv[2], "wb") as _f:
        _f.write(_r.read())
except Exception as _e:
    print(f"ssvd: fetch failed: {_e}", file=sys.stderr)
    sys.exit(1)' "$_url" "$_out" || return 1
  fi
}

_svd_count=0
while IFS= read -r _svd_url; do
  [ -n "$_svd_url" ] || continue
  _svd_count=$((_svd_count + 1))
  _svd_out="$_svd_workdir/__RESULT__$_svd_count"
  _svd_fetch "$(_svd_resolve "$_svd_url")" "$_svd_out" || {
    echo "ssvd: fetch failed for $_svd_url" >&2
    exit 1
  }
  export "RESULT_FILE_$_svd_count=$_svd_out"
done <<< "$SSVD_URLS"
export RESULT_COUNT="$_svd_count"

if [ "$_svd_count" -gt 0 ]; then
  export RESULT_FILE="$_svd_workdir/__RESULT__1"
  if [ "$(wc -c < "$RESULT_FILE")" -le "$_svd_limit" ]; then
    RESULT="$(cat "$RESULT_FILE")"
    export RESULT
  else
    echo "ssvd: RESULT omitted (first body over 100 KiB); use RESULT_FILE" >&2
  fi
fi
__TAIL__
"""

_BASH_URL_ONLY_TAIL = r"""
for _svd_i in $(seq 1 "$_svd_count"); do
  _svd_f="$_svd_workdir/__RESULT__$_svd_i"
  [ -f "$_svd_f" ] || continue
  cat "$_svd_f"
  printf '\n'
done
exit 0
"""


def _assemble_bash(before: list[str], after: list[str] | None) -> str:
    tail = _BASH_URL_ONLY_TAIL if after is None else _block(after)
    script = (_block(before) + "\n" + _BASH_GLUE).replace("__TAIL__", tail)
    return script.replace("__RESULT__", "result_").replace(
        "__LIMIT__", str(RESULT_LIMIT)
    )


# --------------------------------------------------------------------------
# python
# --------------------------------------------------------------------------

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


def _assemble_python(before: list[str], after: list[str] | None) -> str:
    tail = _PYTHON_URL_ONLY_TAIL if after is None else _block(after)
    script = (_block(before) + "\n" + _PYTHON_GLUE).replace("__TAIL__", tail)
    return script.replace("__LIMIT__", str(RESULT_LIMIT))


# --------------------------------------------------------------------------
# js (node)
# --------------------------------------------------------------------------

_JS_GLUE = r"""
// --- ssvd glue: begin ---
(async () => {
const _svd_fs = require("fs");
const _svd_path = require("path");
const _svd_program = process.env.SSVD_PROGRAM;
const _svd_dest = process.env.SSVD_DEST;
const _svd_workdir = process.env.SSVD_WORKDIR;
const _svd_limit = __LIMIT__;
const _svd_builtins = { program: _svd_program, dest: _svd_dest };
const _svd_variables = JSON.parse(process.env.SSVD_VARIABLES || "{}");

function _svd_before_var(name) {
  if (name.startsWith("_")) return undefined;
  try {
    // direct eval sees script-scope bindings (let/const/var) from before
    // eslint-disable-next-line no-eval
    return eval(name);
  } catch (_e) {
    return undefined;
  }
}

function _svd_resolve(template) {
  return template.replace(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g, (_m, name) => {
    const before = _svd_before_var(name);
    if (before !== undefined) return String(before);
    if (name in _svd_variables) return String(_svd_variables[name]);
    if (name in _svd_builtins) return String(_svd_builtins[name]);
    process.stderr.write(`ssvd: unresolved template variable {${name}}\n`);
    process.exit(1);
  });
}

async function _svd_fetch(url) {
  const response = await fetch(url, {
    headers: { "User-Agent": "ssvd" },
    redirect: "follow",
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return Buffer.from(await response.arrayBuffer());
}

const _svd_urls = (process.env.SSVD_URLS || "")
  .split("\n")
  .filter((u) => u.trim());
const _svd_paths = [];
for (const [i, url] of _svd_urls.entries()) {
  let body;
  try {
    body = await _svd_fetch(_svd_resolve(url));
  } catch (err) {
    process.stderr.write(`ssvd: fetch failed for ${url}: ${err.message}\n`);
    process.exit(1);
  }
  const file = _svd_path.join(_svd_workdir, "result_" + (i + 1));
  _svd_fs.writeFileSync(file, body);
  _svd_paths.push(file);
  process.env[`RESULT_FILE_${i + 1}`] = file;
}
process.env.RESULT_COUNT = String(_svd_paths.length);
if (_svd_paths.length > 0) {
  process.env.RESULT_FILE = _svd_paths[0];
  const first = _svd_fs.readFileSync(_svd_paths[0]);
  if (first.length <= _svd_limit) {
    process.env.RESULT = first.toString("utf-8");
  } else {
    process.stderr.write(
      "ssvd: RESULT omitted (first body over 100 KiB); use RESULT_FILE\n"
    );
  }
}
__TAIL__
})().catch((err) => {
  process.stderr.write(`ssvd: ${err.message}\n`);
  process.exit(1);
});
"""

_JS_URL_ONLY_TAIL = r"""
for (const file of _svd_paths) {
  const body = _svd_fs.readFileSync(file);
  process.stdout.write(body.toString("utf-8"));
  if (body.length > 0 && body[body.length - 1] !== 0x0a) process.stdout.write("\n");
}
"""


def _assemble_js(before: list[str], after: list[str] | None) -> str:
    tail = _JS_URL_ONLY_TAIL if after is None else _block(after)
    script = (_block(before) + "\n" + _JS_GLUE).replace("__TAIL__", tail)
    return script.replace("__LIMIT__", str(RESULT_LIMIT))