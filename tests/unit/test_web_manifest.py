import json
from pathlib import Path
from unittest import TestCase

from PIL import Image


class WebManifestTest(TestCase):
    def test_installable_shell_uses_local_icons_and_public_start_url(self) -> None:
        web = Path(__file__).resolve().parents[2] / "web"
        manifest = json.loads(
            (web / "public" / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            (manifest["id"], manifest["start_url"], manifest["scope"]), ("/", "/", "/")
        )
        self.assertEqual(manifest["display"], "standalone")
        self.assertIn(
            'rel="manifest" href="/manifest.json"', (web / "index.html").read_text()
        )
        self.assertEqual(
            {icon["sizes"] for icon in manifest["icons"]}, {"192x192", "512x512"}
        )
        for icon in manifest["icons"]:
            self.assertTrue(icon["src"].startswith("/family-icon-"))
            expected = tuple(map(int, icon["sizes"].split("x")))
            with Image.open(web / "public" / icon["src"].lstrip("/")) as image:
                self.assertEqual((image.format, image.size), ("PNG", expected))
