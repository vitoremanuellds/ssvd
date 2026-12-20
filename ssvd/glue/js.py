"""Node (js) glue for the versions step — the ``js`` ``use`` value.

Resolves ``{VAR}`` by direct ``eval`` of script-scope bindings, fetches with
the global ``fetch``, and exports bodies as ``RESULT_FILE_1..N`` +
``RESULT_COUNT``. Assembled by :func:`ssvd.glue.assemble`.
"""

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