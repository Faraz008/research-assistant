import io
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura
from pypdf import PdfReader

from app.cache import cached
from app.text import keywords

MAX_BYTES = 8_000_000


def check_url(url: str):
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Unsupported URL")
    for info in socket.getaddrinfo(parts.hostname, None):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("Blocked non-public address")


def download(url: str) -> bytes:
    headers = {"User-Agent": "research-assistant (student project)"}
    with httpx.Client(timeout=20, headers=headers) as client:
        for _ in range(5):
            check_url(url)  # checked again after every redirect
            with client.stream("GET", url) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                response.raise_for_status()
                data = bytearray()
                for part in response.iter_bytes():
                    data += part
                    if len(data) > MAX_BYTES:
                        raise ValueError("File too large")
                return bytes(data)
    raise ValueError("Too many redirects")


def get_sections(url: str) -> list[list[str]]:
    def fetch():
        data = download(url)
        if data.startswith(b"%PDF-"):
            pages = PdfReader(io.BytesIO(data)).pages[:20]
            sections = [[f"page {i}", p.extract_text() or ""] for i, p in enumerate(pages, 1)]
        else:
            lines = (trafilatura.extract(data) or "").split("\n")
            sections = [[f"paragraph {i}", line] for i, line in enumerate(lines, 1)]
        # Postgres rejects NUL characters; drop broken Unicode too
        return [
            [place, text.replace("\x00", "").encode("utf-8", "ignore").decode()]
            for place, text in sections
            if text.strip()
        ]

    return cached("page", {"url": url}, fetch)


def chunk(sections, size: int = 3000) -> list[tuple[str, str]]:
    chunks, place, text = [], "", ""
    for location, body in sections:
        for start in range(0, len(body), size):
            piece = body[start : start + size]
            if text and len(text) + len(piece) > size:
                chunks.append((place, text))
                text = ""
            place = place if text else location
            text += piece + "\n"
    if text:
        chunks.append((place, text))
    return chunks


def select(chunks, question: str, top: int = 3):
    wanted = keywords(question)
    best = sorted(
        range(len(chunks)), key=lambda i: len(wanted & keywords(chunks[i][1])), reverse=True
    )[:top]
    return [chunks[i] for i in sorted(best)]
