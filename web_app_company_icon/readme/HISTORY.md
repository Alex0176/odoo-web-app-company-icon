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
