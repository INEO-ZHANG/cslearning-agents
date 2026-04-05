from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.settings import get_settings


class ContentFetchError(RuntimeError):
    """Raised when remote content could not be fetched or parsed."""


@dataclass(slots=True)
class FetchedContent:
    title: str
    content: str
    url: str


def fetch_remote_content(url: str) -> FetchedContent:
    settings = get_settings()
    normalized_url = _normalize_url(url)
    headers = {"User-Agent": settings.ingest_user_agent}

    try:
        response = httpx.get(
            normalized_url,
            follow_redirects=True,
            timeout=settings.ingest_fetch_timeout_seconds,
            headers=headers,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise ContentFetchError(f"无法抓取远程资料：{error}") from error

    content_type = response.headers.get("content-type", "").lower()
    page_url = str(response.url)
    if "text/html" in content_type or "<html" in response.text[:500].lower():
        title, content = _extract_html_content(response.text, page_url)
    else:
        title = _derive_title_from_url(page_url)
        content = _normalize_text(response.text)

    if not content:
        raise ContentFetchError("抓取成功，但未能提取出可用的正文内容。")

    return FetchedContent(
        title=title,
        content=content[: settings.ingest_max_content_chars],
        url=page_url,
    )


def _extract_html_content(html: str, url: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for selector in ["script", "style", "noscript", "svg", "footer", "header", "nav", "form", "aside"]:
        for tag in soup.select(selector):
            tag.decompose()

    title = _normalize_text(soup.title.get_text(" ", strip=True) if soup.title else "") or _derive_title_from_url(url)

    candidate = soup.find("main") or soup.find("article") or soup.body or soup
    content = _normalize_text(candidate.get_text("\n", strip=True))
    if len(content) < 120 and soup.body:
        content = _normalize_text(soup.body.get_text("\n", strip=True))

    return title, content


def _normalize_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned.startswith(("http://", "https://")):
        raise ContentFetchError("仅支持 http 或 https 链接。")
    return cleaned


def _derive_title_from_url(url: str) -> str:
    parsed = urlparse(url)
    tail = parsed.path.rstrip("/").split("/")[-1]
    if tail:
        return tail.replace("-", " ").replace("_", " ").strip().title()
    return parsed.netloc or "未命名资料"


def _normalize_text(text: str) -> str:
    cleaned = unescape(text)
    cleaned = cleaned.replace("\r", "\n")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()
