#!/usr/bin/env python3
"""Verify the publicly served assets of the TirWay SOS button."""

import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SITE = "https://tirway.com/"
ASSET_DIRECTORY = "wp-content/plugins/tirway-sos-nearby/assets/"
ASSET_TAGS = {
    "tw-sos-nearby-js": ("sos.js", "src"),
    "tw-sos-locales-js": ("locales.js", "src"),
    "tw-sos-nearby-css": ("sos.css", "href"),
}
VERSION = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,6}){1,3}(?:[-+][0-9A-Za-z.-]{1,24})?")


class CheckError(Exception):
    """The available evidence did not establish the public asset state."""


class SameSiteRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destination = urlsplit(newurl)
        if destination.scheme != "https" or destination.netloc != "tirway.com":
            raise CheckError("Перенаправлення веде за межі TirWay.com.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class SosAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = {}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        marker = attributes.get("id")
        if tag in {"link", "script"} and marker in ASSET_TAGS:
            asset, source = ASSET_TAGS[marker]
            if attributes.get(source):
                self.urls[asset] = attributes[source]


def fetch(url, limit):
    opener = build_opener(SameSiteRedirect())
    request = Request(url, headers={"User-Agent": "TIRWAY-SOS-Health/0.1"})
    with opener.open(request, timeout=12) as response:
        contents = response.read(limit + 1)
    if not contents or len(contents) > limit:
        raise CheckError("Відповідь порожня або завелика для перевірки.")
    return contents


def check_public():
    html = fetch(SITE, 4_000_000).decode("utf-8", errors="replace")
    asset_tags = SosAssets()
    asset_tags.feed(html)
    if "window.TirwayNearbySOS" not in html:
        raise CheckError("У HTML не знайдено конфігурації кнопки SOS.")

    versions = set()
    hashes = {}
    for asset, _ in ASSET_TAGS.values():
        address = urlsplit(urljoin(SITE, asset_tags.urls.get(asset, "")))
        version = parse_qs(address.query).get("ver", [""])[0]
        if (
            address.scheme != "https"
            or address.netloc != "tirway.com"
            or address.path != "/" + ASSET_DIRECTORY + asset
            or not VERSION.fullmatch(version)
        ):
            raise CheckError(f"Не підтверджено URL або версію файла {asset}.")
        contents = fetch(SITE + ASSET_DIRECTORY + asset + "?" + urlencode({"ver": version}), 500_000)
        if contents.lstrip().startswith(b"<"):
            raise CheckError(f"Замість {asset} отримано HTML.")
        versions.add(version)
        hashes[asset] = hashlib.sha256(contents).hexdigest()

    if len(versions) != 1:
        raise CheckError("Публічні файли SOS мають різні версії.")
    version = versions.pop()
    icon = fetch(SITE + ASSET_DIRECTORY + "sos.webp", 500_000)
    if icon[:4] != b"RIFF" or icon[8:12] != b"WEBP":
        raise CheckError("Відповідь сервера не містить зображення SOS у форматі WebP.")
    hashes["sos.webp"] = hashlib.sha256(icon).hexdigest()
    return {"version": version, "sha256": hashes}


if __name__ == "__main__":
    try:
        print(json.dumps(check_public(), sort_keys=True))
    except CheckError as error:
        sys.exit(str(error))
    except (OSError, URLError, ValueError):
        sys.exit("Не вдалося отримати публічні файли SOS.")
