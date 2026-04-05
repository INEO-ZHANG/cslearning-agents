from __future__ import annotations

import httpx

from app.services import resource_discovery
from app.settings import Settings


def test_search_web_resources_uses_serpapi_mcp_when_configured(monkeypatch):
    settings = Settings(
        serpapi_api_key="test-key",
    )
    calls: list[dict[str, object]] = []

    def fake_request(method: str, url: str, **kwargs):
        request = httpx.Request(method, url)
        calls.append(
            {
                "method": method,
                "url": url,
                "json": kwargs.get("json"),
                "headers": kwargs.get("headers", {}),
            }
        )
        if method == "POST" and kwargs.get("json", {}).get("method") == "initialize":
            return httpx.Response(
                200,
                request=request,
                headers={"mcp-session-id": "session-1"},
                json={"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": "2024-11-05"}},
            )
        if method == "POST" and kwargs.get("json", {}).get("method") == "notifications/initialized":
            return httpx.Response(202, request=request, text="")
        if method == "POST" and kwargs.get("json", {}).get("method") == "tools/call":
            return httpx.Response(
                200,
                request=request,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "result": {
                        "structuredContent": {
                            "organic_results": [
                                {
                                    "title": "Python 官方教程：for 语句",
                                    "link": "https://docs.python.org/3/tutorial/controlflow.html#for-statements",
                                    "snippet": "官方 for 语句章节，适合学习 range 和遍历。",
                                }
                            ]
                        }
                    },
                },
            )
        if method == "DELETE":
            return httpx.Response(204, request=request, text="")
        raise AssertionError(f"Unexpected MCP request: {method} {url}")

    monkeypatch.setattr(resource_discovery, "get_settings", lambda: settings)
    monkeypatch.setattr(resource_discovery.httpx, "request", fake_request)

    results = resource_discovery.search_web_resources("Python 循环 教程", max_results=1)

    assert len(results) == 1
    assert results[0].title == "Python 官方教程：for 语句"
    assert calls[0]["url"] == "https://mcp.serpapi.com/test-key/mcp"
    assert calls[2]["json"]["method"] == "tools/call"
    arguments = calls[2]["json"]["params"]["arguments"]
    assert arguments["params"]["engine"] == "google"
    assert arguments["params"]["q"] == "Python 循环 教程"
    assert calls[2]["headers"]["mcp-session-id"] == "session-1"


def test_search_web_resources_falls_back_to_curated_results_when_engines_fail(monkeypatch):
    def fake_request(*args, **kwargs):
        raise httpx.ConnectError("network blocked")

    monkeypatch.setattr(resource_discovery.httpx, "request", fake_request)

    results = resource_discovery.search_web_resources("Python 字符串 切片 格式化 教程", max_results=2)

    assert len(results) == 2
    assert any("docs.python.org" in result.url for result in results)
    assert all(result.title for result in results)


def test_parse_duckduckgo_lite_results_extracts_title_and_snippet():
    html = """
    <html>
      <body>
        <table>
          <tr>
            <td><a class="result-link" href="https://docs.python.org/3/tutorial/controlflow.html#for-statements">Python 官方教程：for 语句</a></td>
          </tr>
          <tr>
            <td>官方 for 语句章节，适合学习 range、序列遍历和循环习惯写法。</td>
          </tr>
        </table>
      </body>
    </html>
    """

    results = list(resource_discovery._parse_duckduckgo_lite_results(html, 3))

    assert len(results) == 1
    assert results[0].title == "Python 官方教程：for 语句"
    assert "range" in results[0].snippet
