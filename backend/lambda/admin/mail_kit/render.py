"""Text and HTML from the same pieces.

HTML is one column, at most 600 pixels wide, with inline styles. The
dark-mode rules live in a style block and only refine those colours.
"""

from __future__ import annotations

from mail_kit.brands import SEVERITY_COLOUR, Brand
from mail_kit.layout import Piece
from mail_kit.model import Severity
from mail_kit.textutil import esc, esc_text

_FONT = "-apple-system,Segoe UI,Helvetica,Arial,sans-serif"
# The class repeats the media query so the gallery can force dark without a client setting.
_DARK = """<style>
@media (prefers-color-scheme: dark) {
  .lx-page { background:#121212 !important; }
  .lx-card { background:#1c1c1c !important; }
  .lx-text, .lx-text p, .lx-text li, .lx-text h1, .lx-text td { color:#f3f3f3 !important; }
  .lx-muted, .lx-muted p { color:#d0d0d0 !important; }
  .lx-quote { background:#2a2a2a !important; color:#f3f3f3 !important; border-left-color:#888888 !important; }
}
html.lx-dark .lx-page { background:#121212 !important; }
html.lx-dark .lx-card { background:#1c1c1c !important; }
html.lx-dark .lx-text, html.lx-dark .lx-text p, html.lx-dark .lx-text li,
html.lx-dark .lx-text h1, html.lx-dark .lx-text td { color:#f3f3f3 !important; }
html.lx-dark .lx-muted, html.lx-dark .lx-muted p, html.lx-dark .lx-muted a { color:#d0d0d0 !important; }
html.lx-dark .lx-quote { background:#2a2a2a !important; color:#f3f3f3 !important; border-left-color:#888888 !important; }
html.lx-dark .lx-button { outline:1px solid #f3f3f3; }
@media (prefers-color-scheme: dark) {
  .lx-muted a { color:#d0d0d0 !important; }
  .lx-button { outline:1px solid #f3f3f3; }
}
</style>"""


def render_text(pieces: tuple[Piece, ...]) -> str:
    chunks: list[str] = []
    for piece in pieces:
        if piece.kind == "facts":
            chunks.append("\n".join(f"{label}: {value}" for label, value in piece.rows))
        elif piece.kind == "section":
            lines = "\n".join(f"- {line}" for line in piece.lines)
            chunks.append(f"{piece.text}\n{lines}" if lines else piece.text)
        elif piece.kind == "quote":
            chunks.append("\n".join(f"> {line}" if line else ">" for line in piece.text.split("\n")))
        elif piece.kind == "action":
            chunks.append(f"{piece.label}: {piece.url}")
        else:
            chunks.append(piece.text)
    return "\n\n".join(chunk for chunk in chunks if chunk).rstrip() + "\n"


def render_html(pieces: tuple[Piece, ...], brand: Brand, locale: str) -> str:
    rows = [_row(piece, brand) for piece in pieces]
    lang = {"zh-HK": "zh-Hant", "zh-CN": "zh-Hans"}.get(locale, "en")
    body = "".join(rows)
    return (
        "<!DOCTYPE html>"
        f'<html lang="{esc(lang)}">'
        '<head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width">'
        '<meta name="color-scheme" content="light dark">'
        '<meta name="supported-color-schemes" content="light dark">'
        f"{_DARK}</head>"
        '<body class="lx-page" style="margin:0;padding:0;background:#f4f4f4;">'
        '<table role="presentation" class="lx-page" width="100%" cellspacing="0" cellpadding="0" '
        'style="background:#f4f4f4;">'
        '<tr><td align="center" style="padding:24px 12px;">'
        '<table role="presentation" class="lx-card lx-text" width="100%" cellspacing="0" cellpadding="0" '
        'style="max-width:600px;width:100%;background:#ffffff;'
        f'font-family:{_FONT};color:#222222;font-size:15px;line-height:1.5;">'
        f"{body}</table></td></tr></table></body></html>\n"
    )


def _row(piece: Piece, brand: Brand) -> str:
    if piece.kind == "brand":
        return _band(brand.header, 18, piece.text, pad="20px 28px", colour=brand.header_text)
    if piece.kind == "severity":
        colour = SEVERITY_COLOUR[Severity(piece.label)]
        return _band(colour, 13, piece.text, pad="10px 28px")
    if piece.kind == "headline":
        return _pad(f'<h1 style="margin:0 0 16px;font-size:22px;line-height:1.3;">{esc_text(piece.text)}</h1>')
    if piece.kind in {"greeting", "paragraph", "signoff"}:
        return _pad(f'<p style="margin:0 0 16px;">{esc_text(piece.text)}</p>')
    if piece.kind == "facts":
        return _pad(_facts(piece))
    if piece.kind == "section":
        items = "".join(f"<li>{esc_text(line)}</li>" for line in piece.lines)
        title = f'<p style="margin:0 0 8px;font-weight:700;">{esc_text(piece.text)}</p>'
        listing = f'<ul style="margin:0 0 16px;padding-left:18px;">{items}</ul>' if items else ""
        return _pad(title + listing)
    if piece.kind == "quote":
        return _pad(
            '<blockquote class="lx-quote" style="margin:0 0 16px;padding:8px 12px;'
            f'border-left:4px solid #cccccc;background:#f6f6f6;">{esc_text(piece.text)}</blockquote>'
        )
    if piece.kind == "code":
        return _pad(
            '<p style="margin:0 0 16px;font-family:Consolas,Menlo,monospace;'
            f'font-size:20px;letter-spacing:2px;">{esc_text(piece.text)}</p>'
        )
    if piece.kind == "action":
        button = (
            '<table role="presentation" cellspacing="0" cellpadding="0"><tr>'
            f'<td class="lx-button" style="border-radius:6px;background:{brand.header};">'
            f'<a href="{esc(piece.url)}" style="display:inline-block;padding:12px 18px;color:#ffffff;'
            f'text-decoration:none;font-weight:700;">{esc(piece.label)}</a>'
            "</td></tr></table>"
            f'<p style="margin:8px 0 0;font-size:13px;">{esc(piece.url)}</p>'
        )
        return _pad(button)
    if piece.kind == "footer":
        body = esc_text(piece.text)
        if piece.url:
            escaped = esc(piece.url)
            link = f'<a href="{escaped}">{escaped}</a>'
            body = body.replace(escaped, link)
        return f'<tr><td class="lx-muted" style="padding:8px 28px 24px;color:#4a4a4a;font-size:12px;">{body}</td></tr>'
    return ""


def _band(background: str, size: int, text: str, *, pad: str, colour: str = "#ffffff") -> str:
    return (
        f'<tr><td style="padding:{pad};background:{background};color:{colour};'
        f'font-size:{size}px;font-weight:700;">{esc_text(text)}</td></tr>'
    )


def _pad(inner: str) -> str:
    return f'<tr><td style="padding:8px 28px 0;">{inner}</td></tr>'


def _facts(piece: Piece) -> str:
    rows = []
    for label, value in piece.rows:
        rows.append(
            "<tr>"
            f'<td style="padding:4px 12px 4px 0;color:#4a4a4a;vertical-align:top;">{esc_text(label)}</td>'
            f'<td style="padding:4px 0;vertical-align:top;">{esc_text(value)}</td>'
            "</tr>"
        )
    return (
        '<table role="presentation" cellspacing="0" cellpadding="0" style="margin:0 0 16px;">'
        + "".join(rows)
        + "</table>"
    )
