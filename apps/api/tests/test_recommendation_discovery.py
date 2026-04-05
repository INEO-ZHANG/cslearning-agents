from __future__ import annotations

from app.data.repository import InMemoryRepository
from app.graphs.workflows import WorkflowEngine
from app.models import GenerateRecommendationsRequest, ResourceChunk
from app.services.content_fetcher import ContentFetchError, FetchedContent
from app.services.teaching_model import MockTeachingModel
import app.graphs.workflows as workflows


def test_recommendations_can_discover_and_ingest_remote_resources(monkeypatch):
    repository = InMemoryRepository()
    teaching_model = MockTeachingModel()
    engine = WorkflowEngine(repository, teaching_model=teaching_model)
    engine.settings.web_search_enabled = True
    engine.settings.web_search_max_results_per_node = 1

    monkeypatch.setattr(
        workflows,
        "search_web_resources",
        lambda query, max_results=3: [
            type("SearchResult", (), {"title": "递归教程", "url": "https://example.com/recursion-guide", "snippet": "递归入门"})
        ]
        if "递归" in query
        else [],
    )
    monkeypatch.setattr(
        workflows,
        "fetch_remote_content",
        lambda url: FetchedContent(
            title="递归最小示例讲解",
            content="递归 的关键是终止条件。递归 常用来处理树和嵌套结构。",
            url=url,
        ),
    )

    profile = repository.get_profile("demo-learner", "algorithms")
    recursion_progress = profile.mastery_map["recursion"].model_copy(update={"mastery_score": 0.22, "confidence": 0.4})
    complexity_progress = profile.mastery_map["complexity"].model_copy(update={"mastery_score": 0.74, "confidence": 0.7})
    profile.mastery_map["recursion"] = recursion_progress
    profile.mastery_map["complexity"] = complexity_progress
    repository.save_profile(profile)

    bundle = engine.run_recommendations(
        GenerateRecommendationsRequest(learner_id="demo-learner", theme_id="algorithms")
    )

    assert any(item.node_id == "recursion" for item in bundle.items)
    assert any("递归" in item.title for item in bundle.items)
    assert repository.list_resources(["recursion"])


def test_recommendations_can_fallback_to_search_snippet_when_fetch_fails(monkeypatch):
    repository = InMemoryRepository()
    teaching_model = MockTeachingModel()
    engine = WorkflowEngine(repository, teaching_model=teaching_model)
    engine.settings.web_search_enabled = True
    engine.settings.web_search_max_results_per_node = 1

    monkeypatch.setattr(
        workflows,
        "search_web_resources",
        lambda query, max_results=3: [
            type(
                "SearchResult",
                (),
                {
                    "title": "Python 字符串切片教程",
                    "url": "https://example.com/python-string-slicing",
                    "snippet": "字符串切片可以帮助你按区间提取子串，并理解索引边界。",
                },
            )
        ]
        if "字符串" in query
        else [],
    )
    monkeypatch.setattr(
        workflows,
        "fetch_remote_content",
        lambda url: (_ for _ in ()).throw(ContentFetchError("blocked")),
    )

    bundle = engine.run_recommendations(
        GenerateRecommendationsRequest(learner_id="demo-learner", theme_id="python_foundations")
    )

    assert any(item.node_id == "strings" for item in bundle.items)
    assert any("字符串" in item.title for item in bundle.items)
    resources = repository.list_resources(["strings"])
    assert any("字符串切片教程" in resource.title for resource in resources)


def test_recommendation_items_are_deduplicated_by_url_and_title():
    repository = InMemoryRepository()
    teaching_model = MockTeachingModel()
    engine = WorkflowEngine(repository, teaching_model=teaching_model)

    duplicate_resources = [
        ResourceChunk(
            id="res-functions-dup-1",
            title="函数最佳实践",
            url="https://example.com/functions-guide",
            type="article",
            estimated_minutes=12,
            content="函数可以把重复逻辑抽象出来。",
            tags=["functions"],
        ),
        ResourceChunk(
            id="res-functions-dup-2",
            title="函数最佳实践",
            url="https://example.com/functions-guide",
            type="article",
            estimated_minutes=12,
            content="函数的参数和返回值需要设计清晰。",
            tags=["functions"],
        ),
        ResourceChunk(
            id="res-functions-unique",
            title="函数参数设计",
            url="https://example.com/functions-params",
            type="article",
            estimated_minutes=10,
            content="参数命名要表达语义。",
            tags=["functions"],
        ),
    ]

    items = engine._build_recommendation_items(
        ["functions"],
        "demo-learner",
        "python_foundations",
        resources=duplicate_resources,
    )

    assert len(items) == 2
    assert [item.url for item in items] == [
        "https://example.com/functions-guide",
        "https://example.com/functions-params",
    ]


def test_recommendations_still_search_web_when_local_resources_meet_old_threshold(monkeypatch):
    repository = InMemoryRepository()
    teaching_model = MockTeachingModel()
    engine = WorkflowEngine(repository, teaching_model=teaching_model)
    engine.settings.web_search_enabled = True
    engine.settings.web_search_max_results_per_node = 1

    calls: list[str] = []

    def fake_search(query: str, max_results: int = 3):
        calls.append(query)
        return [
            type(
                "SearchResult",
                (),
                {
                    "title": "循环边界与 range 教程",
                    "url": "https://example.com/loops-range",
                    "snippet": "理解循环边界和 range 的关系。",
                },
            )
        ] if "循环" in query else []

    monkeypatch.setattr(workflows, "search_web_resources", fake_search)
    monkeypatch.setattr(
        workflows,
        "fetch_remote_content",
        lambda url: FetchedContent(
            title="循环边界与 range 教程",
            content="for 循环常和 range 搭配使用，用来控制起点、终点和步长。",
            url=url,
        ),
    )

    profile = repository.get_profile("demo-learner", "python_foundations")
    profile.mastery_map["loops"] = profile.mastery_map["loops"].model_copy(update={"mastery_score": 0.18})
    profile.mastery_map["functions"] = profile.mastery_map["functions"].model_copy(update={"mastery_score": 0.26})
    repository.save_profile(profile)

    bundle = engine.run_recommendations(
        GenerateRecommendationsRequest(learner_id="demo-learner", theme_id="python_foundations")
    )

    assert calls
    assert "执行联网搜索" in bundle.discovery_message
    assert any(item.url == "https://example.com/loops-range" for item in bundle.items)
