**19.0.2.0.2 (2026-12-15)**

* The render revision that is part of the icon URL version (`?v=`) is raised, so that browsers and installed apps
  fetch the maskable icons rendered by 19.0.2.0.1 instead of keeping the ones of 19.0.2.0.0.

**19.0.2.0.1 (2026-12-15)**

* Maskable icons: the content is scaled by its real extent (distance of the farthest visible pixel from the centre)
  instead of the diagonal of its bounding box. A round logo now fills about 80 % of the edge instead of about 57 %;
  a square one is scaled as before. Reported by an installation with a round favicon.

**19.0.2.0.0 (2026-12-14)**

* The icon is cropped to its visible content before it is scaled: transparent margins go; a light uniform background
  that is connected to the image border (a logo on white, as in many favicons) becomes transparent, white parts
  inside the logo stay. A coloured uniform background is kept, the image is only cropped to its content. Images with
  a non-uniform border (photos, full-bleed icons) and plain one-colour images are not changed. The margin around the
  content is 4 %.
* A favicon is used for the app icon only when its visible content (after cropping) is at least 192 px, otherwise the
  company logo is used; a small favicon stays the last resort.
* New maskable icons (192 and 512 px) for Android launchers that cut the icon to a circle or a rounded square: full
  bleed in the image's background colour (white without one), content inside the safe circle (80 % of the edge).
  The manifest lists them with `"purpose": "maskable"` next to the `"any"` icons; the version of the icon URLs includes
  a drawing revision, so installed apps fetch the new drawing.

**19.0.1.1.2 (2026-12-13)**

* Transparency is kept: the 192/512 px icons (and the offline page) are RGBA PNGs on a transparent square; only the
  apple-touch-icon (180 px) gets a solid white square, because iOS fills transparent areas with black.
* Small favicons no longer turn into a white square with a tiny dot: a favicon is used for the app icon only when its
  shorter edge is at least 128 px, otherwise the company logo is used (a small favicon only as the last resort); images
  are scaled up as well as down to fill the icon.

**19.0.1.1.0 (2026-11-05)**

* Installed web apps update: the icon URLs in the manifest carry a version of the image, so the manifest changes when
  the logo or favicon changes (like it does when the app name changes); the manifest is no longer cached; the offline
  page shows the icon, too.

**19.0.1.0.0 (2026-11-05)**

* First version: web app manifest, iOS touch icon and browser tab icon from website favicon or company logo; app color from the primary color of the company.
