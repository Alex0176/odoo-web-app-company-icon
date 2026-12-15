# Copyright 2026 Biricon IT Services GmbH
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import base64
import hashlib
import io
import math

from PIL import Image, ImageChops, ImageDraw

from odoo import http
from odoo.addons.web.controllers import webmanifest
from odoo.http import request

# size -> stock Odoo file that is served while neither a favicon nor a company logo exists
STOCK_ICONS = {
    32: "/web/static/img/favicon.ico",
    180: "/web/static/img/odoo-icon-ios.png",
    192: "/web/static/img/odoo-icon-192x192.png",
    512: "/web/static/img/odoo-icon-512x512.png",
}
OPAQUE_SIZES = {180}  # apple-touch-icon: iOS fills transparent areas with black, so it gets a solid white square
PADDING = 0.04  # share of the edge that stays free around the cropped content
MIN_CONTENT_EDGE = 192  # a favicon whose visible content is smaller than this (after cropping) gives way to the logo
MASKABLE_SAFE = 0.8  # the content of a maskable icon must fit into a circle of this share of the edge
ALPHA_THRESHOLD = 8  # pixels with less alpha count as empty
BACKGROUND_TOLERANCE = 28  # colour distance (sum over R, G, B) up to which a pixel still counts as the background
BORDER_SHARE = 0.9  # share of the border pixels that must be the background for an opaque image to be cropped
RENDER_REV = b"2"  # change when the drawing changes: it makes installed web apps fetch the new icons
LIGHT_BACKGROUND = 225  # a uniform background whose R, G and B are all at least this high becomes transparent
MARKER = (1, 254, 3)


def _opaque_background(img):
    """Colour (R, G, B) of an opaque image's uniform background, ``None`` when its border is not uniform."""
    rgb = img.convert("RGB")
    width, height = rgb.size
    if width < 3 or height < 3:
        return None
    border = [rgb.getpixel((x, y)) for x in range(width) for y in (0, height - 1)]
    border += [rgb.getpixel((x, y)) for y in range(1, height - 1) for x in (0, width - 1)]
    common = max(set(border), key=border.count)
    near = sum(1 for px in border if sum(abs(a - b) for a, b in zip(px, common)) <= BACKGROUND_TOLERANCE)
    return common if near / len(border) >= BORDER_SHARE else None


def trim_image(data):
    """Image bytes -> ``(RGBA image cropped to its visible content, background colour or None)``.

    Transparent margins go. An opaque image with a uniform border (a favicon: logo on white) loses the background
    that is connected to its border, which becomes transparent; white parts inside the logo stay. An image whose
    border is not uniform (a photo, a full-bleed icon) is only cropped if it has transparent margins."""
    img = Image.open(io.BytesIO(data))
    img.load()
    img = img.convert("RGBA")
    background = None
    box = None
    if img.getchannel("A").getextrema()[0] >= 250:  # opaque: look for a uniform background
        background = _opaque_background(img)
        if background:
            rgb = img.convert("RGB")
            used = {color for _count, color in rgb.getcolors(maxcolors=rgb.width * rgb.height)}
            if MARKER not in used:
                for point in ((0, 0), (rgb.width - 1, 0), (0, rgb.height - 1), (rgb.width - 1, rgb.height - 1)):
                    ImageDraw.floodfill(rgb, point, MARKER, thresh=BACKGROUND_TOLERANCE)
                red, green, blue = ImageChops.difference(rgb, Image.new("RGB", rgb.size, MARKER)).split()
                flooded = ImageChops.lighter(ImageChops.lighter(red, green), blue).point(lambda v: 255 if v == 0 else 0)
                content = flooded.point(lambda v: 255 - v).getbbox()  # what is not background
                if content:  # an image that is nothing but background stays as it is
                    if min(background) >= LIGHT_BACKGROUND:
                        # a white or light background becomes transparent; white parts inside the logo stay
                        img.putalpha(Image.composite(Image.new("L", img.size, 0), img.getchannel("A"), flooded))
                    else:
                        box = content  # a coloured background is part of the icon: only crop to the content
    if box is None:
        box = img.getchannel("A").point(lambda v: 255 if v > ALPHA_THRESHOLD else 0).getbbox()
    if box and box != (0, 0, img.width, img.height):
        img = img.crop(box)
    return img, background


def _content_radius(img):
    """Distance of the farthest visible pixel (alpha above the threshold) from the centre of ``img``, in pixels of
    ``img``. A round logo gives half its edge, a square one the half diagonal: the safe circle of a maskable icon
    then fits the content instead of its bounding box. Measured on a reduced copy, so large images stay cheap."""
    alpha = img.convert("RGBA").getchannel("A")
    step = max(1, max(img.size) // 128)
    small = alpha.resize((max(1, round(img.width / step)), max(1, round(img.height / step))), Image.BOX)
    cx, cy = small.width / 2, small.height / 2
    reach = 0.0
    for i, value in enumerate(small.getdata()):
        if value > ALPHA_THRESHOLD:
            x, y = i % small.width, i // small.width
            # the corner of the pixel farthest from the centre, so the content never pokes out of the circle
            reach = max(reach, math.hypot(abs(x + 0.5 - cx) + 0.5, abs(y + 0.5 - cy) + 0.5))
    reach *= step
    return min(max(reach, 1.0), math.hypot(img.width, img.height) / 2)


def square_png(data, size, opaque=False, maskable=False):
    """Image bytes -> PNG bytes of ``size`` x ``size``: the visible content centered with a small margin.

    The image is cropped to its content first (``trim_image``), so a logo on a white favicon fills the icon.
    The result is RGBA on a transparent square; ``opaque`` puts it on a solid white square instead (iOS fills
    transparent areas with black). ``maskable`` gives a full-bleed square in the image's background colour (white
    when it had none) with the content inside the safe circle (80 % of the edge), as Android's launcher masks
    the icon to a circle, a rounded square or a drop."""
    img, background = trim_image(data)
    if maskable:
        scale = MASKABLE_SAFE * size / 2 / _content_radius(img)
        fill = (*background, 255) if background else (255, 255, 255, 255)
    else:
        scale = size * (1 - 2 * PADDING) / max(img.width, img.height)  # scale up as well as down
        fill = (255, 255, 255, 255) if opaque else (0, 0, 0, 0)
    img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), fill)
    canvas.alpha_composite(img, ((size - img.width) // 2, (size - img.height) // 2))
    out = io.BytesIO()
    (canvas.convert("RGB") if opaque or maskable else canvas).save(out, format="PNG", optimize=True)
    return out.getvalue()


class WebManifest(webmanifest.WebManifest):
    @staticmethod
    def _edge(data):
        """Longer edge in pixels of the visible content of an image (after cropping), 0 when it cannot be read."""
        try:
            return max(trim_image(data)[0].size)
        except Exception:  # noqa: BLE001
            return 0

    def _get_app_icon_source(self):
        """Raw bytes of the image to use. Order: favicon of the current website when its visible content is big
        enough (MIN_CONTENT_EDGE after cropping), else the company logo, else a small favicon (scaled up),
        else None for the Odoo default (a company that still has the default logo and no favicon)."""
        favicon = None
        if "website" in request.env:  # request.website is not set on backend routes
            favicon = request.env["website"].sudo().get_current_website().favicon
        favicon = base64.b64decode(favicon) if favicon else None
        if favicon and self._edge(favicon) >= MIN_CONTENT_EDGE:
            return favicon
        company = request.env.company.sudo()
        if company.logo and not company.uses_default_logo:
            return base64.b64decode(company.logo)
        return favicon if favicon and self._edge(favicon) else None

    def _get_webmanifest(self):
        manifest = super()._get_webmanifest()
        color = request.env.company.sudo().primary_color
        if color:
            manifest["theme_color"] = manifest["background_color"] = color
        source = self._get_app_icon_source()
        if source:
            # the version makes the manifest change whenever the image changes, which is what makes
            # browsers update an installed web app (the same way as for a changed app name)
            version = hashlib.sha1(source + RENDER_REV).hexdigest()[:10]
            manifest["icons"] = [{
                "src": f"/web/company_icon/{'maskable-' if purpose == 'maskable' else ''}{size}.png?v={version}",
                "sizes": f"{size}x{size}",
                "type": "image/png",
                "purpose": purpose,
            } for purpose in ("any", "maskable") for size in (192, 512)]
        return manifest

    @http.route("/web/manifest.webmanifest", type="http", auth="public", methods=["GET"], readonly=True)
    def webmanifest(self):
        response = super().webmanifest()
        response.headers["Cache-Control"] = "no-cache"  # always revalidate: changes reach installed apps at once
        return response

    @http.route("/odoo/offline", type="http", auth="public", methods=["GET"], readonly=True)
    def offline(self):
        source = self._get_app_icon_source()
        png = None
        if source:
            try:
                png = square_png(source, 192)
            except Exception:  # noqa: BLE001
                png = None
        if not png:
            return super().offline()
        return request.render("web.webclient_offline", {"odoo_icon": base64.b64encode(png)})

    @http.route("/web/company_icon/<int:size>.png", type="http", auth="public", methods=["GET"], readonly=True)
    def company_icon(self, size, **kwargs):
        return self._icon_response(size, maskable=False)

    @http.route("/web/company_icon/maskable-<int:size>.png", type="http", auth="public", methods=["GET"],
                readonly=True)
    def company_icon_maskable(self, size, **kwargs):
        return self._icon_response(size, maskable=True)

    def _icon_response(self, size, maskable):
        if size not in STOCK_ICONS:
            return request.not_found()
        source = self._get_app_icon_source()
        png = None
        if source:
            try:
                png = square_png(source, size, opaque=size in OPAQUE_SIZES and not maskable, maskable=maskable)
            except Exception:  # noqa: BLE001 - broken or unsupported image: stock icon
                png = None
        if not png:
            return request.redirect(STOCK_ICONS[size], code=302, local=True)
        return request.make_response(png, [
            ("Content-Type", "image/png"),
            ("Cache-Control", "public, max-age=3600"),
        ])
