"""Brand names, colours and sign-offs.

Colours are the background of the header bar, with white text. Each pair
clears WCAG AA for normal text. A logo URL can be added later; until
then the header is the brand name as text, which is also the fallback
when a client blocks images.
"""

from __future__ import annotations

from dataclasses import dataclass

from mail_kit.model import MailKitError, Severity


@dataclass(frozen=True)
class Brand:
    key: str
    names: dict[str, str]
    header: str
    header_text: str
    sign_offs: dict[str, str]
    support: str

    def name(self, locale: str) -> str:
        return self.names.get(locale) or self.names["en"]

    def sign_off(self, locale: str) -> str:
        return self.sign_offs.get(locale) or self.sign_offs["en"]


BRANDS: dict[str, Brand] = {
    "siutindei": Brand(
        key="siutindei",
        names={"en": "Siu Tin Dei", "zh-HK": "小天地", "zh-CN": "小天地"},
        header="#163A2E",
        header_text="#ffffff",
        # zh-CN keeps the traditional sign-off until that copy is reviewed.
        sign_offs={"en": "The Siu Tin Dei team", "zh-HK": "小天地團隊", "zh-CN": "小天地團隊"},
        support="hello@siutindei.com",
    ),
    "evolvesprouts": Brand(
        key="evolvesprouts",
        names={"en": "Evolve Sprouts", "zh-HK": "Evolve Sprouts", "zh-CN": "Evolve Sprouts"},
        header="#C84A16",
        header_text="#ffffff",
        sign_offs={
            "en": "Thank you,\nEvolve Sprouts",
            "zh-HK": "謝謝，\nEvolve Sprouts",
            "zh-CN": "谢谢，\nEvolve Sprouts",
        },
        support="hello@evolvesprouts.com",
    ),
    "findingalpha": Brand(
        key="findingalpha",
        names={"en": "Finding Alpha"},
        header="#1B3A4B",
        header_text="#ffffff",
        sign_offs={"en": "Finding Alpha"},
        support="",
    ),
    "lx-software": Brand(
        key="lx-software",
        names={"en": "LX Software"},
        header="#111111",
        header_text="#ffffff",
        sign_offs={"en": "LX Software"},
        support="",
    ),
}

SEVERITY_COLOUR: dict[Severity, str] = {
    Severity.INFO: "#1d4e89",
    Severity.SUCCESS: "#1e7a46",
    Severity.WARNING: "#8a5a00",
    Severity.FAILURE: "#9b2335",
    Severity.RECOVERED: "#1e7a46",
    Severity.SECURITY: "#5c2d91",
}

SEVERITY_WORD: dict[Severity, str] = {
    Severity.INFO: "Info",
    Severity.SUCCESS: "Succeeded",
    Severity.WARNING: "Warning",
    Severity.FAILURE: "Failed",
    Severity.RECOVERED: "Recovered",
    Severity.SECURITY: "Security",
}


def get_brand(key: str) -> Brand:
    try:
        return BRANDS[key]
    except KeyError as exc:
        raise MailKitError(f"Unknown brand {key!r}.") from exc
