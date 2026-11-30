"""Losslessly pack embedded reports for Pages; keep source snapshots untouched."""

import argparse
import base64
import gzip
import re
import shutil
from pathlib import Path

DATA = re.compile(r'<script type="application/json" id="data">(.*?)</script>', re.S)
APP = re.compile(r'<script>(.*?)</script>', re.S)
LOADER = """<p id="report-loading" role="status">Загрузка данных среза…</p>
<script>
(async () => {
  const status = document.getElementById('report-loading');
  try {
    const data = document.getElementById('data');
    const bytes = Uint8Array.from(atob(data.textContent), c => c.charCodeAt(0));
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
    data.textContent = await new Response(stream).text();
    JSON.parse(data.textContent);
    data.type = 'application/json';
    data.removeAttribute('data-encoding');
    const app = document.createElement('script');
    app.textContent = document.getElementById('report-app').textContent;
    document.body.appendChild(app);
    status.remove();
  } catch (error) {
    status.textContent = 'Не удалось открыть данные. Обновите страницу '
      + 'или скачайте Excel по ссылке в шапке.';
    status.setAttribute('role', 'alert');
    console.error('Report loading failed', error);
  }
})();
</script>"""


def pack_html(content: str) -> str:
    if 'data-encoding="gzip-base64"' in content:
        raise ValueError("Page is already packed")
    data = DATA.search(content)
    if data is None:
        return content
    scripts = list(APP.finditer(content))
    if len(scripts) != 1 or scripts[0].start() < data.end():
        raise ValueError("Expected one application script after embedded report")
    raw = data[1].encode("utf-8")
    packed = base64.b64encode(gzip.compress(raw, compresslevel=6, mtime=0)).decode("ascii")
    assert gzip.decompress(base64.b64decode(packed)) == raw
    # Keep the application a classic script: its global event handlers must survive.
    app = scripts[0]
    content = (content[:app.start()] + '<script type="text/plain" id="report-app">'
               + app[1] + '</script>' + LOADER + content[app.end():])
    replacement = ('<script type="application/octet-stream" id="data" '
                   'data-encoding="gzip-base64">' + packed + '</script>')
    return content[:data.start()] + replacement + content[data.end():]


def pack_site(source: Path, destination: Path) -> None:
    if destination.resolve().is_relative_to(source.resolve()):
        raise ValueError("Destination must be outside source snapshots")
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("Destination must be empty")
    if not (source / "report.json").is_file():
        raise ValueError("Missing source report")
    before = after = pages = 0
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        target = destination / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        before += path.stat().st_size
        if path.suffix == ".html":
            original = path.read_text()
            packed = pack_html(original)
            target.write_text(packed)
            pages += packed != original
        else:
            shutil.copy2(path, target)
        after += target.stat().st_size
    if after >= 1_000_000_000:
        raise ValueError("Packed site still exceeds the Pages size limit")
    print(f"Packed {pages} pages losslessly: {before:,} -> {after:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    pack_site(args.source, args.destination)
