# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import base64
import io

from PIL import Image

from odoo import Command
from odoo.tests import HttpCase, tagged


def _png(width, height, color):
    out = io.BytesIO()
    Image.new("RGB", (width, height), color).save(out, format="PNG")
    return base64.b64encode(out.getvalue())


@tagged("post_install", "-at_install")
class TestCompanyIcon(HttpCase):
    def setUp(self):
        super().setUp()
        self.company = self.env.company
        self.website = self.env["website"].sudo().get_current_website() if "website" in self.env else None
        if self.website:
            self.website.favicon = False

    def test_default_logo_keeps_the_odoo_icon(self):
        self.company.logo = self.company._get_logo()
        self.company.primary_color = False
        self.assertTrue(self.company.uses_default_logo)
        manifest = self.url_open("/web/manifest.webmanifest").json()
        self.assertNotEqual(manifest["theme_color"], "#123456")
        self.assertTrue(all(icon["src"].startswith("/web/static/img/") for icon in manifest["icons"]))
        res = self.url_open("/web/company_icon/192.png", allow_redirects=False)
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/web/static/img/odoo-icon-192x192.png"))

    def test_wide_company_logo_becomes_a_white_square(self):
        self.company.logo = _png(400, 100, (200, 0, 0))
        manifest = self.url_open("/web/manifest.webmanifest").json()
        sources = [i["src"] for i in manifest["icons"]]
        self.assertTrue(sources[0].startswith("/web/company_icon/192.png?v="), sources)
        self.assertTrue(sources[1].startswith("/web/company_icon/512.png?v="), sources)
        self.assertEqual(self.url_open("/web/manifest.webmanifest").headers["Cache-Control"], "no-cache")
        # a new image changes the manifest, so that installed apps update
        self.company.logo = _png(400, 100, (0, 200, 0))
        again = self.url_open("/web/manifest.webmanifest").json()
        self.assertNotEqual(again["icons"][0]["src"], sources[0])
        self.company.logo = _png(400, 100, (200, 0, 0))
        res = self.url_open("/web/company_icon/192.png")
        self.assertEqual(res.headers["Content-Type"], "image/png")
        img = Image.open(io.BytesIO(res.content))
        self.assertEqual(img.size, (192, 192))
        self.assertEqual(img.mode, "RGBA")
        self.assertEqual(img.getpixel((2, 2))[3], 0, "transparent margin")
        self.assertEqual(img.getpixel((96, 96)), (200, 0, 0, 255), "logo in the middle")
        self.assertEqual(img.getpixel((96, 20))[3], 0, "wide logo does not fill the height")
        apple = Image.open(io.BytesIO(self.url_open("/web/company_icon/180.png").content))
        self.assertEqual(apple.mode, "RGB", "apple-touch-icon is solid")
        self.assertEqual(apple.getpixel((2, 2)), (255, 255, 255))

    def test_website_favicon_wins_over_logo(self):
        if not self.website:
            self.skipTest("website not installed")
        self.company.logo = _png(400, 100, (200, 0, 0))
        self.website.favicon = _png(256, 256, (0, 0, 200))
        res = self.url_open("/web/company_icon/512.png")
        img = Image.open(io.BytesIO(res.content))
        self.assertEqual(img.size, (512, 512))
        self.assertEqual(img.getpixel((256, 256))[:3], (0, 0, 200))

    def test_only_known_sizes(self):
        self.assertEqual(self.url_open("/web/company_icon/77.png", allow_redirects=False).status_code, 404)

    def test_backend_page_points_to_the_icons(self):
        self.company.logo = _png(400, 100, (200, 0, 0))
        self.env["res.users"].create({
            "name": "Icon Test", "login": "icon_test_user", "password": "icon-test-Pass-42",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        self.authenticate("icon_test_user", "icon-test-Pass-42")
        html = self.url_open("/odoo").text
        self.assertIn('rel="apple-touch-icon" href="/web/company_icon/180.png"', html)
        self.assertIn('href="/web/company_icon/32.png"', html)

    def test_company_color_is_the_app_color(self):
        self.company.primary_color = "#123456"
        manifest = self.url_open("/web/manifest.webmanifest").json()
        self.assertEqual(manifest["theme_color"], "#123456")
        self.assertEqual(manifest["background_color"], "#123456")
        self.env["res.users"].create({
            "name": "Color Test", "login": "color_test_user", "password": "color-test-Pass-42",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        self.authenticate("color_test_user", "color-test-Pass-42")
        self.assertIn('<meta name="theme-color" content="#123456"', self.url_open("/odoo").text)

    def test_offline_page_shows_the_icon(self):
        self.company.logo = _png(400, 100, (200, 0, 0))
        self.assertIn("data:image/png;base64", self.url_open("/odoo/offline").text)

    def test_small_favicon_does_not_win_over_logo(self):
        if not self.website:
            self.skipTest("website not installed")
        self.company.logo = _png(400, 400, (200, 0, 0))
        self.website.favicon = _png(32, 32, (0, 0, 200))
        img = Image.open(io.BytesIO(self.url_open("/web/company_icon/192.png").content))
        self.assertEqual(img.getpixel((96, 96))[:3], (200, 0, 0), "the company logo is used, not the 32 px favicon")

    def test_small_favicon_fills_the_icon_when_it_is_all_we_have(self):
        if not self.website:
            self.skipTest("website not installed")
        self.company.logo = self.company._get_logo()
        self.assertTrue(self.company.uses_default_logo)
        self.website.favicon = _png(32, 32, (0, 120, 0))
        img = Image.open(io.BytesIO(self.url_open("/web/company_icon/192.png").content))
        self.assertEqual(img.size, (192, 192))
        self.assertGreaterEqual(self._filled_share(img), 0.7)

    def test_square_png_scales_small_images_up(self):
        from odoo.addons.web_app_company_icon.controllers.webmanifest import square_png
        small = base64.b64decode(_png(32, 32, (0, 120, 0)))
        img = Image.open(io.BytesIO(square_png(small, 192)))
        self.assertGreaterEqual(self._filled_share(img), 0.7)

    def test_transparent_template_keeps_its_alpha(self):
        from odoo.addons.web_app_company_icon.controllers.webmanifest import square_png
        circle = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        for x in range(256):
            for y in range(256):
                if (x - 128) ** 2 + (y - 128) ** 2 <= 120 ** 2:
                    circle.putpixel((x, y), (0, 120, 0, 255))
        buf = io.BytesIO()
        circle.save(buf, format="PNG")
        any_icon = Image.open(io.BytesIO(square_png(buf.getvalue(), 192)))
        self.assertEqual(any_icon.mode, "RGBA")
        self.assertEqual(any_icon.getpixel((2, 2))[3], 0, "transparent corner")
        self.assertEqual(any_icon.getpixel((96, 96)), (0, 120, 0, 255))
        solid = Image.open(io.BytesIO(square_png(buf.getvalue(), 180, opaque=True)))
        self.assertEqual(solid.mode, "RGB")
        self.assertEqual(solid.getpixel((2, 2)), (255, 255, 255))

    @staticmethod
    def _filled_share(img):
        """Edge share of the non-transparent area (bounding box) of a square icon."""
        img = img.convert("RGBA")
        box = img.getchannel("A").getbbox()
        return (box[2] - box[0]) / img.width if box else 0.0
