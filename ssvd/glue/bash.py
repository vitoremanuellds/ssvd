"""Bash glue for the versions step — the ``bash`` ``use`` value.

Resolves ``{VAR}`` by bash indirect expansion (``${!name}``), fetches via
curl → wget → python3 fallback, and exports bodies as ``RESULT_FILE_1..N`` +
``RESULT_COUNT``. Assembled by :func:`ssvd.glue.assemble`; the bash-specific
``__RESULT__`` → ``result_`` replacement is declared in its assembly table.
"""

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