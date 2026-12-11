"""Render the catalogue samples as one HTML page.

From ``backend/lambda/admin``::

    python3 -m mail_kit.gallery -o mail-gallery.html
"""

from __future__ import annotations

import argparse
import html
import re

from mail_kit.build import build_mail
from mail_kit.samples import SAMPLES, Sample


def gallery_html(samples: list[Sample] | None = None) -> str:
    chosen = SAMPLES if samples is None else samples
    parts = [
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width">',
        "<title>Mail kit gallery</title>",
        "<style>body{margin:0;font:15px/1.4 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;",
        "background:#f4f4f4;color:#222}nav{position:sticky;top:0;background:#111;color:#fff;",
        "padding:12px 16px;display:flex;gap:8px;align-items:center}nav button,nav select{color:#111;",
        "font-size:14px;background:#fff;border:1px solid #555;border-radius:4px;padding:4px 8px}",
        "article{max-width:760px;margin:24px auto;padding:0 12px}iframe{width:100%;height:640px;",
        "border:1px solid #ccc;background:#fff}pre{white-space:pre-wrap;background:#fff;padding:12px;",
        "border:1px solid #ccc}</style></head><body>",
        '<nav><button type="button" onclick="scheme(\'light\')">Light</button>'
        '<button type="button" onclick="scheme(\'dark\')">Dark</button>'
        f'<select onchange="location.hash=this.value">{"".join(_option(sample) for sample in chosen)}</select>'
        "</nav>",
        "<script>function scheme(mode){document.querySelectorAll('iframe').forEach(function(frame){"
        "var root=frame.contentDocument&&frame.contentDocument.documentElement;"
        "if(root){root.classList.toggle('lx-dark',mode==='dark');}});}</script>",
    ]
    for sample in chosen:
        built = build_mail(sample.message, sample.delivery)
        src = html.escape(built.html or "<pre>" + html.escape(built.text) + "</pre>", quote=True)
        parts.append(
            f'<article id="{html.escape(_anchor(sample))}">'
            f"<h2>{html.escape(sample.title)}</h2>"
            f"<p>{html.escape(sample.message.catalogue_id)} · {html.escape(sample.message.template.value)} · "
            f"{html.escape(sample.message.locale)}</p>"
            f"<p>From: {html.escape(sample.delivery.from_name)} "
            f"&lt;{html.escape(sample.delivery.from_address)}&gt;<br>"
            f"Subject: {html.escape(built.subject)}</p>"
            f'<iframe title="{html.escape(sample.title)}" style="color-scheme:light dark" srcdoc="{src}"></iframe>'
            f"<pre>{html.escape(built.text)}</pre></article>"
        )
    parts.append("</body></html>")
    return "".join(parts)


def _anchor(sample: Sample) -> str:
    if sample.snapshot and sample.message.locale == "en":
        return sample.message.catalogue_id
    slug = re.sub(r"[^a-z0-9]+", "-", sample.title.lower()).strip("-")
    return f"{sample.message.catalogue_id}--{slug}"


def _option(sample: Sample) -> str:
    return f'<option value="#{html.escape(_anchor(sample))}">{html.escape(sample.title)}</option>'


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the mail kit gallery.")
    parser.add_argument("-o", "--output", default="mail-gallery.html")
    args = parser.parse_args()
    with open(args.output, "w", encoding="utf-8") as handle:
        handle.write(gallery_html())


if __name__ == "__main__":
    main()
