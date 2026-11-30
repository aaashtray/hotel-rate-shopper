"""Synthetic packing tests; no fabricated hotel observations."""

import base64
import gzip
import json
import re
import runpy
import tempfile
import unittest
from pathlib import Path

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/pack-site.py"))
pack_html = module["pack_html"]
pack_site = module["pack_site"]


class PackingTests(unittest.TestCase):
    def test_preserves_exact_data_and_classic_application(self) -> None:
        raw = json.dumps({"synthetic": True, "text": "Савой <>&", "value": "123.45"})
        app = "const R=JSON.parse(document.getElementById('data').textContent);"
        html = ('<header>Archive link</header><script type="application/json" id="data">'
                + raw + '</script><script type="application/json" id="map-data">{}</script>'
                + '<script>' + app + '</script>')
        packed = pack_html(html)
        match = re.search(r'data-encoding="gzip-base64">(.*?)</script>', packed)
        self.assertIsNotNone(match)
        self.assertEqual(gzip.decompress(base64.b64decode(match[1])).decode(), raw)
        self.assertIn('<script type="text/plain" id="report-app">' + app, packed)
        self.assertIn('<script type="application/json" id="map-data">{}</script>', packed)
        self.assertTrue(packed.startswith('<header>Archive link</header>'))
        with self.assertRaises(ValueError):
            pack_html(packed)

    def test_rejects_unexpected_script_order(self) -> None:
        html = '<script>boot()</script><script type="application/json" id="data">{}</script>'
        with self.assertRaises(ValueError):
            pack_html(html)

    def test_retains_history_and_workbook_bytes_without_mutating_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source, destination = Path(directory) / "site", Path(directory) / "dist"
            (source / "history/old").mkdir(parents=True)
            (source / "report.json").write_bytes(b'{"synthetic":true}')
            (source / "history/old/hotel-rates.xlsx").write_bytes(b"synthetic workbook")
            (source / "index.html").write_text('<meta http-equiv="refresh" content="0;url=x.html">')
            original = {str(p.relative_to(source)): p.read_bytes()
                        for p in source.rglob("*") if p.is_file()}
            pack_site(source, destination)
            for name, content in original.items():
                self.assertEqual((source / name).read_bytes(), content)
                self.assertEqual((destination / name).read_bytes(), content)
            with self.assertRaises(ValueError):
                pack_site(source, source / "nested")
            with self.assertRaises(ValueError):
                pack_site(source, destination)
