# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import base64
import io

from PIL import Image, ImageDraw

from odoo import Command
from odoo.tests import BaseCase, HttpCase, tagged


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

    def test_manifest_lists_any_and_maskable_icons(self):
        self.company.logo = _png(400, 100, (200, 0, 0))
        icons = self.url_open("/web/manifest.webmanifest").json()["icons"]
        self.assertEqual([(i["purpose"], i["sizes"]) for i in icons],
                         [("any", "192x192"), ("any", "512x512"), ("maskable", "192x192"), ("maskable", "512x512")])
        self.assertTrue(icons[2]["src"].startswith("/web/company_icon/maskable-192.png?v="), icons[2]["src"])
        res = self.url_open(icons[3]["src"])
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Image.open(io.BytesIO(res.content)).size, (512, 512))

    def test_small_favicon_gives_way_to_the_logo_after_cropping(self):
        if not self.website:
            self.skipTest("no website module")
        self.company.logo = _png(400, 100, (0, 0, 200))
        # 64 px favicon whose logo is only 24 px: the visible content is below 192 px
        self.website.favicon = base64.b64encode(_favicon_on_white())
        res = self.url_open("/web/company_icon/192.png")
        icon = Image.open(io.BytesIO(res.content))
        self.assertEqual(icon.getpixel((96, 96)), (0, 0, 200, 255), "the company logo is the source")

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


def _favicon_on_white(edge=64, logo=(20, 20, 44, 44), color=(30, 90, 160)):
    """A small opaque favicon: a coloured logo with a white hole in it, on a white background."""
    img = Image.new("RGB", (edge, edge), (255, 255, 255))
    box = Image.new("RGB", (logo[2] - logo[0], logo[3] - logo[1]), color)
    box.paste((255, 255, 255), (8, 8, 16, 16))  # white detail inside the logo
    img.paste(box, logo[:2])
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


@tagged("post_install", "-at_install")
class TestIconDrawing(BaseCase):
    def test_logo_on_white_is_cropped_and_loses_the_background(self):
        from ..controllers.webmanifest import trim_image

        img, background = trim_image(_favicon_on_white())
        self.assertEqual(background, (255, 255, 255))
        self.assertEqual(img.size, (24, 24), "cropped to the logo")
        self.assertEqual(img.getpixel((2, 2)), (30, 90, 160, 255))
        self.assertEqual(img.getpixel((12, 12))[3], 255, "white detail inside the logo stays opaque")
        self.assertEqual(img.getpixel((12, 12))[:3], (255, 255, 255))

    def test_icon_fills_the_square(self):
        from ..controllers.webmanifest import square_png

        icon = Image.open(io.BytesIO(square_png(_favicon_on_white(), 192)))
        self.assertEqual(icon.mode, "RGBA")
        self.assertEqual(icon.getpixel((2, 2))[3], 0, "transparent, not white")
        self.assertGreaterEqual(icon.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()[0], 0)
        x0, y0, x1, y1 = icon.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        self.assertGreater(x1 - x0, 170, "the logo uses nearly the whole width")

    def test_transparent_margins_are_cropped(self):
        from ..controllers.webmanifest import trim_image

        img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        img.paste((200, 0, 0, 255), (80, 90, 120, 110))
        out = io.BytesIO()
        img.save(out, format="PNG")
        self.assertEqual(trim_image(out.getvalue())[0].size, (40, 20))

    def test_coloured_background_is_kept_but_cropped(self):
        from ..controllers.webmanifest import trim_image

        img = Image.new("RGB", (100, 100), (4, 21, 124))
        img.paste((255, 255, 255), (30, 40, 70, 60))
        out = io.BytesIO()
        img.save(out, format="PNG")
        cropped, background = trim_image(out.getvalue())
        self.assertEqual(background, (4, 21, 124))
        self.assertEqual(cropped.size, (40, 20))
        self.assertEqual(cropped.getpixel((0, 0))[3], 255, "no transparency for a coloured background")

    def test_plain_and_noisy_images_are_left_alone(self):
        from ..controllers.webmanifest import trim_image

        plain = io.BytesIO()
        Image.new("RGB", (80, 40), (200, 0, 0)).save(plain, format="PNG")
        self.assertEqual(trim_image(plain.getvalue())[0].size, (80, 40))
        noisy = Image.effect_noise((64, 64), 80).convert("RGB")
        out = io.BytesIO()
        noisy.save(out, format="PNG")
        self.assertEqual(trim_image(out.getvalue())[0].size, (64, 64))

    def test_maskable_has_a_safe_margin_and_is_full_bleed(self):
        from ..controllers.webmanifest import square_png

        icon = Image.open(io.BytesIO(square_png(_favicon_on_white(), 512, maskable=True)))
        self.assertEqual(icon.mode, "RGB")
        self.assertEqual(icon.getpixel((0, 0)), (255, 255, 255), "full-bleed background")
        self.assertEqual(icon.getpixel((511, 511)), (255, 255, 255))
        dark = icon.convert("L").point(lambda v: 255 if v < 200 else 0).getbbox()
        centre = 256
        corner = ((dark[0] - centre) ** 2 + (dark[1] - centre) ** 2) ** 0.5
        self.assertLessEqual(corner, 0.4 * 512 + 2, "the logo's corners stay inside the safe circle")

    def test_maskable_round_logo_uses_the_safe_circle_fully(self):
        """A round logo on a transparent favicon is scaled by its radius, not by the diagonal of its box."""
        from ..controllers.webmanifest import square_png

        src = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        ImageDraw.Draw(src).ellipse((8, 8, 247, 247), fill=(230, 190, 20, 255))
        buf = io.BytesIO()
        src.save(buf, format="PNG")
        icon = Image.open(io.BytesIO(square_png(buf.getvalue(), 512, maskable=True)))
        self.assertEqual(icon.getpixel((0, 0)), (255, 255, 255), "transparent content sits on white")
        yellow = icon.convert("RGB").point(lambda v: 255 if v < 200 else 0).split()[2].getbbox()
        diameter = yellow[2] - yellow[0]
        self.assertGreaterEqual(diameter, 0.76 * 512, "round content fills about 80 % of the edge")
        self.assertLessEqual(diameter, 0.82 * 512, "and stays inside the safe circle")
