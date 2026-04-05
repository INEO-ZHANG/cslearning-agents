from __future__ import annotations

import re
from dataclasses import dataclass
import json
from typing import Callable, Iterable
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.settings import Settings, get_settings


@dataclass(slots=True)
class SearchResult:
    title: str
    url: str
    snippet: str


@dataclass(slots=True)
class SearchStrategy:
    name: str
    method: str
    url: str
    parser: Callable[[str, int], Iterable[SearchResult]]
    params: dict[str, str] | None = None
    data: dict[str, str] | None = None


def search_web_resources(query: str, *, max_results: int = 3) -> list[SearchResult]:
    settings = get_settings()
    serpapi_results = _search_via_serpapi_mcp(query, max_results=max_results, settings=settings)
    if serpapi_results:
        return serpapi_results[:max_results]

    headers = _build_search_headers(settings)
    strategies = [
        SearchStrategy(
            name="duckduckgo_html_get",
            method="GET",
            url=settings.web_search_engine_url,
            params={"q": query},
            parser=_parse_duckduckgo_html_results,
        ),
        SearchStrategy(
            name="duckduckgo_html_post",
            method="POST",
            url=settings.web_search_engine_url,
            data={"q": query},
            parser=_parse_duckduckgo_html_results,
        ),
        SearchStrategy(
            name="duckduckgo_lite_get",
            method="GET",
            url=settings.web_search_lite_engine_url,
            params={"q": query},
            parser=_parse_duckduckgo_lite_results,
        ),
        SearchStrategy(
            name="duckduckgo_lite_post",
            method="POST",
            url=settings.web_search_lite_engine_url,
            data={"q": query},
            parser=_parse_duckduckgo_lite_results,
        ),
    ]

    for strategy in strategies:
        html = _request_search_html(strategy, settings=settings, headers=headers)
        if not html:
            continue
        results = list(strategy.parser(html, max_results))
        if results:
            return results[:max_results]

    return _curated_fallback_results(query, max_results=max_results)


def _search_via_serpapi_mcp(query: str, *, max_results: int, settings: Settings) -> list[SearchResult]:
    endpoint, base_headers = _resolve_serpapi_mcp_endpoint(settings)
    if not endpoint:
        return []

    try:
        init_response = _post_mcp_message(
            endpoint,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "cslearning-agents",
                        "version": "0.1.0",
                    },
                },
            },
            settings=settings,
            headers=base_headers,
        )
        session_id = init_response.headers.get("mcp-session-id")
        session_headers = _with_mcp_session(base_headers, session_id)

        _post_mcp_message(
            endpoint,
            {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            },
            settings=settings,
            headers=session_headers,
        )

        search_params: dict[str, object] = {
            "q": query,
            "engine": settings.serpapi_engine,
            "num": max_results,
            "no_cache": True,
        }
        if settings.serpapi_hl:
            search_params["hl"] = settings.serpapi_hl
        if settings.serpapi_gl:
            search_params["gl"] = settings.serpapi_gl

        tool_response = _post_mcp_message(
            endpoint,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "search",
                    "arguments": {
                        "params": search_params,
                        "mode": "complete",
                    },
                },
            },
            settings=settings,
            headers=session_headers,
        )
        payload = _extract_serpapi_mcp_payload(_safe_json(tool_response))
        return _parse_serpapi_search_results(payload, max_results=max_results)
    except Exception:
        return []
    finally:
        try:
            if "session_id" in locals() and session_id:
                httpx.request(
                    "DELETE",
                    endpoint,
                    timeout=settings.web_search_timeout_seconds,
                    headers=_with_mcp_session(base_headers, session_id),
                )
        except Exception:
            pass


def _resolve_serpapi_mcp_endpoint(settings: Settings) -> tuple[str, dict[str, str]]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if settings.serpapi_mcp_url:
        endpoint = settings.serpapi_mcp_url.strip()
        if "{api_key}" in endpoint and settings.serpapi_api_key:
            endpoint = endpoint.replace("{api_key}", settings.serpapi_api_key)
        elif settings.serpapi_api_key and "/mcp" in endpoint and settings.serpapi_api_key not in endpoint:
            headers["Authorization"] = f"Bearer {settings.serpapi_api_key}"
        return endpoint, headers

    if not settings.serpapi_api_key:
        return "", headers

    return f"https://mcp.serpapi.com/{settings.serpapi_api_key}/mcp", headers


def _post_mcp_message(
    endpoint: str,
    payload: dict[str, object],
    *,
    settings: Settings,
    headers: dict[str, str],
) -> httpx.Response:
    response = httpx.request(
        "POST",
        endpoint,
        json=payload,
        timeout=settings.web_search_timeout_seconds,
        follow_redirects=True,
        headers=headers,
    )
    response.raise_for_status()
    return response


def _with_mcp_session(headers: dict[str, str], session_id: str | None) -> dict[str, str]:
    if not session_id:
        return dict(headers)
    merged = dict(headers)
    merged["mcp-session-id"] = session_id
    return merged


def _safe_json(response: httpx.Response) -> object:
    if not response.text.strip():
        return {}
    return response.json()


def _extract_serpapi_mcp_payload(response_payload: object) -> object:
    if not isinstance(response_payload, dict):
        return {}

    result = response_payload.get("result")
    if not isinstance(result, dict):
        return {}

    structured = result.get("structuredContent")
    if structured:
        return structured

    content = result.get("content")
    if not isinstance(content, list):
        return {}

    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "json":
            if "json" in item:
                return item["json"]
            if "data" in item:
                return item["data"]
        if item.get("type") == "text":
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                continue

    return {}


def _parse_serpapi_search_results(payload: object, *, max_results: int) -> list[SearchResult]:
    if not isinstance(payload, dict) or payload.get("error"):
        return []

    seen_urls: set[str] = set()
    results: list[SearchResult] = []
    collection_keys = (
        "organic_results",
        "news_results",
        "video_results",
        "inline_videos",
        "search_results",
        "results",
    )

    for key in collection_keys:
        collection = payload.get(key)
        if not isinstance(collection, list):
            continue
        for item in collection:
            parsed = _parse_serpapi_result_item(item)
            if not parsed or parsed.url in seen_urls:
                continue
            seen_urls.add(parsed.url)
            results.append(parsed)
            if len(results) >= max_results:
                return results

    return results


def _parse_serpapi_result_item(item: object) -> SearchResult | None:
    if not isinstance(item, dict):
        return None

    title = str(item.get("title") or item.get("source") or "").strip()
    url = str(item.get("link") or item.get("url") or "").strip()
    if not title or not url or not _is_supported_url(url):
        return None

    snippet = ""
    for part in (
        item.get("snippet"),
        item.get("description"),
        item.get("rich_snippet"),
        item.get("snippet_highlighted_words"),
    ):
        if isinstance(part, str) and part.strip():
            snippet = part.strip()
            break
        if isinstance(part, list):
            values = [str(value).strip() for value in part if str(value).strip()]
            if values:
                snippet = " ".join(values)
                break

    return SearchResult(title=title, url=url, snippet=snippet)


def _build_search_headers(settings: Settings) -> dict[str, str]:
    return {
        "User-Agent": settings.web_search_user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Referer": "https://duckduckgo.com/",
    }


def _request_search_html(strategy: SearchStrategy, *, settings: Settings, headers: dict[str, str]) -> str:
    try:
        response = httpx.request(
            strategy.method,
            strategy.url,
            params=strategy.params,
            data=strategy.data,
            timeout=settings.web_search_timeout_seconds,
            follow_redirects=True,
            headers=headers,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        return ""
    return response.text


def _parse_duckduckgo_html_results(html: str, max_results: int) -> Iterable[SearchResult]:
    soup = BeautifulSoup(html, "html.parser")
    selectors = (
        "a.result__a",
        ".result__title a",
        "h2 a",
        "a[data-testid='result-title-a']",
        "a.result-link",
    )
    return _iter_results_from_selectors(soup, selectors, max_results=max_results)


def _parse_duckduckgo_lite_results(html: str, max_results: int) -> Iterable[SearchResult]:
    soup = BeautifulSoup(html, "html.parser")
    selectors = (
        "a.result-link",
        "td.result-snippet a",
        "table a[href]",
    )
    return _iter_results_from_selectors(soup, selectors, max_results=max_results)


def _iter_results_from_selectors(
    soup: BeautifulSoup,
    selectors: tuple[str, ...],
    *,
    max_results: int,
) -> Iterable[SearchResult]:
    seen_urls: set[str] = set()

    for selector in selectors:
        for anchor in soup.select(selector):
            if len(seen_urls) >= max_results:
                return
            if not isinstance(anchor, Tag):
                continue
            result = _build_search_result(anchor)
            if not result or result.url in seen_urls:
                continue
            seen_urls.add(result.url)
            yield result


def _build_search_result(anchor: Tag) -> SearchResult | None:
    href = _unwrap_result_url(anchor.get("href", ""))
    title = anchor.get_text(" ", strip=True)
    if not href or not title or not _is_supported_url(href) or _looks_like_noise(title):
        return None

    return SearchResult(
        title=title,
        url=href,
        snippet=_extract_snippet(anchor, title),
    )


def _extract_snippet(anchor: Tag, title: str) -> str:
    containers = [
        anchor.find_parent(class_="result"),
        anchor.find_parent("article"),
        anchor.find_parent("tr"),
        anchor.parent,
        anchor.parent.parent if anchor.parent else None,
    ]

    for container in containers:
        if not isinstance(container, Tag):
            continue
        snippet_node = container.select_one(".result__snippet") or container.select_one("[data-result='snippet']")
        if isinstance(snippet_node, Tag):
            snippet = snippet_node.get_text(" ", strip=True)
            if snippet:
                return snippet

        text = _clean_text(container.get_text(" ", strip=True))
        if not text or text == title:
            continue
        if title in text:
            text = _clean_text(text.replace(title, "", 1))
        if text:
            return text[:240]

    return ""


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" -|:：·")


def _looks_like_noise(title: str) -> bool:
    normalized = title.strip().lower()
    blocked = {
        "next",
        "more results",
        "feedback",
        "settings",
        "privacy",
        "all regions",
    }
    return len(normalized) < 4 or normalized in blocked


def _unwrap_result_url(href: str) -> str:
    cleaned = href.strip()
    if not cleaned:
        return ""
    if cleaned.startswith("//"):
        cleaned = f"https:{cleaned}"

    parsed = urlparse(cleaned)
    if "duckduckgo.com" in parsed.netloc:
        params = parse_qs(parsed.query)
        uddg = params.get("uddg", [])
        if uddg:
            return unquote(uddg[0])
    return cleaned


def _is_supported_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    blocked_suffixes = (".pdf", ".zip", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".mp4", ".mp3")
    return not parsed.path.lower().endswith(blocked_suffixes)


def _curated_fallback_results(query: str, *, max_results: int) -> list[SearchResult]:
    node_id = _infer_node_id(query)
    results = CURATED_FALLBACKS.get(node_id, CURATED_FALLBACKS["variables"])
    return results[:max_results]


def _infer_node_id(query: str) -> str:
    keyword_map = [
        ("字符串", "strings"),
        ("列表", "collections"),
        ("字典", "collections"),
        ("递归", "recursion"),
        ("复杂度", "complexity"),
        ("栈", "stack_queue"),
        ("队列", "stack_queue"),
        ("链表", "linked_list"),
        ("排序", "sorting_searching"),
        ("查找", "sorting_searching"),
        ("树", "trees"),
        ("函数", "functions"),
        ("循环", "loops"),
        ("条件", "conditionals"),
        ("变量", "variables"),
    ]
    for keyword, node_id in keyword_map:
        if keyword in query:
            return node_id
    return "variables"


CURATED_FALLBACKS: dict[str, list[SearchResult]] = {
    "variables": [
        SearchResult(
            title="Python 官方教程：数字、字符串与变量",
            url="https://docs.python.org/3/tutorial/introduction.html",
            snippet="Python 官方入门教程，覆盖变量绑定、数字、字符串和基本交互式表达式。",
        ),
        SearchResult(
            title="W3Schools Python Variables",
            url="https://www.w3schools.com/python/python_variables.asp",
            snippet="从最基础的变量赋值和命名规则入手，适合快速扫盲和演示。",
        ),
    ],
    "conditionals": [
        SearchResult(
            title="Python 官方教程：if 语句",
            url="https://docs.python.org/3/tutorial/controlflow.html#if-statements",
            snippet="官方控制流章节，介绍 if、elif、else 和条件分支的写法。",
        ),
        SearchResult(
            title="W3Schools Python Conditions",
            url="https://www.w3schools.com/python/python_conditions.asp",
            snippet="用很多小例子讲清楚比较运算与条件执行。",
        ),
    ],
    "loops": [
        SearchResult(
            title="Python 官方教程：for 语句",
            url="https://docs.python.org/3/tutorial/controlflow.html#for-statements",
            snippet="官方 for 语句章节，适合学习 range、序列遍历和循环习惯写法。",
        ),
        SearchResult(
            title="Python 官方教程：break 和 continue",
            url="https://docs.python.org/3/tutorial/controlflow.html#break-and-continue-statements-and-else-clauses-on-loops",
            snippet="理解循环控制、提前结束和跳过迭代时很有帮助。",
        ),
    ],
    "functions": [
        SearchResult(
            title="Python 官方教程：定义函数",
            url="https://docs.python.org/3/tutorial/controlflow.html#defining-functions",
            snippet="官方函数章节，覆盖参数、返回值、默认参数和关键字参数。",
        ),
        SearchResult(
            title="Programiz Python Functions",
            url="https://www.programiz.com/python-programming/function",
            snippet="面向初学者的函数教程，适合巩固输入、处理、输出这条主线。",
        ),
    ],
    "collections": [
        SearchResult(
            title="Python 官方教程：数据结构",
            url="https://docs.python.org/3/tutorial/datastructures.html",
            snippet="官方数据结构教程，涵盖列表、元组、集合、字典与常见操作。",
        ),
        SearchResult(
            title="Python 官方教程：字典",
            url="https://docs.python.org/3/tutorial/datastructures.html#dictionaries",
            snippet="聚焦字典的键值映射、遍历和使用场景。",
        ),
    ],
    "strings": [
        SearchResult(
            title="Python 官方教程：字符串",
            url="https://docs.python.org/3/tutorial/introduction.html#strings",
            snippet="官方字符串入门章节，覆盖索引、切片、引号和基本拼接。",
        ),
        SearchResult(
            title="Python 官方文档：字符串方法",
            url="https://docs.python.org/3/library/stdtypes.html#string-methods",
            snippet="系统汇总常用字符串方法，适合查找 split、join、strip 等操作。",
        ),
    ],
    "recursion": [
        SearchResult(
            title="Programiz Python Recursion",
            url="https://www.programiz.com/python-programming/recursion",
            snippet="通过 factorial 等经典例子解释递归、终止条件与递推关系。",
        ),
        SearchResult(
            title="GeeksforGeeks Recursion in Python",
            url="https://www.geeksforgeeks.org/recursion-in-python/",
            snippet="覆盖递归思想、常见陷阱和递归到迭代的对比。",
        ),
    ],
    "complexity": [
        SearchResult(
            title="GeeksforGeeks Time Complexity Examples",
            url="https://www.geeksforgeeks.org/understanding-time-complexity-simple-examples/",
            snippet="用直观例子说明 O(1)、O(n)、O(n^2) 等常见时间复杂度。",
        ),
        SearchResult(
            title="Programiz Big O Notation",
            url="https://www.programiz.com/dsa/big-o-notation",
            snippet="面向初学者解释算法增长趋势和复杂度分析的基本框架。",
        ),
    ],
    "stack_queue": [
        SearchResult(
            title="GeeksforGeeks Stack Data Structure",
            url="https://www.geeksforgeeks.org/stack-data-structure/",
            snippet="讲解后进先出、典型操作和栈的常见应用场景。",
        ),
        SearchResult(
            title="GeeksforGeeks Queue Data Structure",
            url="https://www.geeksforgeeks.org/queue-data-structure/",
            snippet="讲解先进先出、入队出队和队列的典型应用。",
        ),
    ],
    "linked_list": [
        SearchResult(
            title="GeeksforGeeks Linked List Data Structure",
            url="https://www.geeksforgeeks.org/data-structures/linked-list/",
            snippet="从节点与指针关系切入，帮助建立链表遍历和插入删除的心智模型。",
        ),
        SearchResult(
            title="Programiz Linked List",
            url="https://www.programiz.com/dsa/linked-list",
            snippet="用图解方式理解链表的结构和基础操作。",
        ),
    ],
    "trees": [
        SearchResult(
            title="GeeksforGeeks Binary Tree Data Structure",
            url="https://www.geeksforgeeks.org/binary-tree-data-structure/",
            snippet="介绍树节点、父子关系和基础遍历概念，适合作为入门资料。",
        ),
        SearchResult(
            title="Programiz Tree Data Structure",
            url="https://www.programiz.com/dsa/trees",
            snippet="用结构图和术语说明树的层次关系与常见术语。",
        ),
    ],
    "sorting_searching": [
        SearchResult(
            title="GeeksforGeeks Sorting Algorithms",
            url="https://www.geeksforgeeks.org/sorting-algorithms/",
            snippet="概览冒泡、选择、插入、归并、快速等常见排序算法。",
        ),
        SearchResult(
            title="GeeksforGeeks Binary Search",
            url="https://www.geeksforgeeks.org/binary-search/",
            snippet="讲解二分查找的前提条件、步骤与复杂度。",
        ),
    ],
}
