from __future__ import annotations

from app.data.repository import InMemoryRepository
from app.graphs.workflows import WorkflowEngine
from app.models import ContentUploadRequest, TutorAskRequest
from app.services.teaching_model import MockTeachingModel


def test_semantic_search_prefers_query_relevant_chunk():
    repository = InMemoryRepository()
    repository.add_content(
        ContentUploadRequest(
            source_type="markdown",
            title="字符串切片入门",
            content="字符串切片可以通过 s[a:b] 提取子串，并帮助理解起始下标和结束下标。",
        ),
        ["strings"],
    )
    repository.add_content(
        ContentUploadRequest(
            source_type="markdown",
            title="字符串格式化入门",
            content="字符串格式化常用 f-string，可以把变量嵌入文本模板中。",
        ),
        ["strings"],
    )

    results = repository.semantic_search_resources("如何理解字符串切片和下标边界", top_k=2, min_similarity=0.0)

    assert results
    assert results[0].title == "字符串切片入门"


def test_tutor_workflow_uses_semantic_retrieval_for_citations():
    repository = InMemoryRepository()
    repository.add_content(
        ContentUploadRequest(
            source_type="markdown",
            title="字符串切片入门",
            content="字符串切片可以通过 s[a:b] 提取子串，并帮助理解起始下标和结束下标。",
        ),
        ["strings"],
    )
    repository.add_content(
        ContentUploadRequest(
            source_type="markdown",
            title="字符串格式化入门",
            content="字符串格式化常用 f-string，可以把变量嵌入文本模板中。",
        ),
        ["strings"],
    )
    engine = WorkflowEngine(repository, teaching_model=MockTeachingModel())

    answer = engine.run_tutor(
        TutorAskRequest(
            learner_id="demo-learner",
            question="字符串切片中的结束下标是怎么工作的？",
            node_id="strings",
        )
    )

    assert answer.citations
    assert answer.citations[0].title == "字符串切片入门"
