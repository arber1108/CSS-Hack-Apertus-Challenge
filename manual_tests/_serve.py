"""Tiny helper for quick-and-dirty manual test pages (stdlib only, localhost only).

Every feature gets one file `manual_tests/<feature>.py` that calls `serve(...)` with its
input fields and a `run(inputs) -> result` function. See `manual_tests/calculator.py`.
Not part of the product: no polish, no tests, never imported from `src/`.
"""

from __future__ import annotations

import html
import json
import os
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass(frozen=True)
class Field:
    name: str  # key in the dict passed to run()
    label: str
    kind: str = "text"  # "text" | "number" | "checkbox" | "textarea"
    default: Any = ""
    hint: str = ""


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body {{ font: 15px/1.4 system-ui, sans-serif; max-width: 720px; margin: 2rem auto; padding: 0 1rem; }}
label {{ display: block; margin: .7rem 0 .2rem; font-weight: 600; }}
small {{ color: #666; font-weight: 400; }}
input[type=text], input[type=number], textarea {{ width: 100%; padding: .4rem; box-sizing: border-box; font: inherit; }}
button {{ padding: .45rem .9rem; margin: .3rem .3rem 0 0; font: inherit; cursor: pointer; }}
#run {{ margin-top: 1rem; font-weight: 700; }}
pre {{ background: #f3f3f3; padding: 1rem; white-space: pre-wrap; word-break: break-word; }}
.err {{ background: #fde8e8; }}
</style></head><body>
<h1>{title}</h1>
<p>{intro}</p>
<div id="presets"></div>
<form id="f">{fields}<button id="run">Run</button></form>
<h2>Result</h2>
<pre id="out">(nothing yet)</pre>
<h2>Input sent</h2>
<pre id="sent">-</pre>
<script>
const PRESETS = {presets};
const f = document.getElementById('f'), out = document.getElementById('out');
function collect() {{
  const d = {{}};
  for (const el of f.elements) {{
    if (!el.name) continue;
    if (el.type === 'checkbox') d[el.name] = el.checked;
    else if (el.value !== '') d[el.name] = el.value;
  }}
  return d;
}}
async function run() {{
  const d = collect();
  document.getElementById('sent').textContent = JSON.stringify(d, null, 2);
  try {{
    const r = await fetch('/run', {{method: 'POST', body: JSON.stringify(d)}});
    const j = await r.json();
    out.className = (!r.ok || (j && j.error)) ? 'err' : '';
    out.textContent = JSON.stringify(j, null, 2);
  }} catch (e) {{ out.className = 'err'; out.textContent = String(e); }}
}}
f.addEventListener('submit', e => {{ e.preventDefault(); run(); }});
for (const [name, values] of Object.entries(PRESETS)) {{
  const b = document.createElement('button');
  b.type = 'button'; b.textContent = name;
  b.onclick = () => {{
    f.reset();
    for (const el of f.elements) {{
      if (!el.name) continue;
      if (el.type === 'checkbox') el.checked = !!values[el.name];
      else el.value = values[el.name] ?? '';
    }}
    run();
  }};
  document.getElementById('presets').appendChild(b);
}}
</script></body></html>"""


def _field_html(field: Field) -> str:
    name, hint = html.escape(field.name), html.escape(field.hint)
    label = f"{html.escape(field.label)} <small>{hint}</small>"
    if field.kind == "checkbox":
        checked = " checked" if field.default else ""
        return f'<label><input type="checkbox" name="{name}"{checked}> {label}</label>'
    if field.kind == "textarea":
        return f'<label>{label}</label><textarea name="{name}" rows="4">{html.escape(str(field.default))}</textarea>'
    extra = ' step="any"' if field.kind == "number" else ""
    return (
        f'<label>{label}</label>'
        f'<input type="{field.kind}" name="{name}" value="{html.escape(str(field.default))}"{extra}>'
    )


def serve(
    title: str,
    fields: list[Field],
    run: Callable[[dict], Any],
    presets: dict[str, dict] | None = None,
    intro: str = "",
) -> None:
    """Serve one form on localhost. `run` gets the filled-in fields (numbers as strings,
    empty fields left out, checkboxes as bool) and returns anything JSON-serialisable."""
    page = PAGE.format(
        title=html.escape(title),
        intro=html.escape(intro),
        fields="".join(_field_html(f) for f in fields),
        presets=json.dumps(presets or {}, ensure_ascii=False).replace("</", "<\\/"),
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            self._send(200, page, "text/html; charset=utf-8")

        def do_POST(self) -> None:  # noqa: N802
            status = 200
            try:
                inputs = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                result = run(inputs)
            except Exception as error:  # noqa: BLE001 - show every failure in the page
                status, result = 500, {"error": f"{type(error).__name__}: {error}"}
            body = json.dumps(result, ensure_ascii=False, default=str).encode()
            self._send(status, body, "application/json; charset=utf-8")

    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"{title}: {url}  (Ctrl+C to stop)")
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
