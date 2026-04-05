from __future__ import annotations

import json
import sys
import types

from app.data.repository import InMemoryRepository
from app.graphs.workflows import WorkflowEngine
from app.models import NODE_BY_ID, ResourceChunk, TutorAskRequest
from app.services.teaching_model import OpenAITeachingModel
from app.settings import Settings


class CapturingTeachingModel:
    def __init__(self) -> None:
        self.captured_mastery_context = ""

    def recommendation_reason(self, node, mastery_score, resource):
        return "推荐理由"

    def generate_questions(self, node, difficulty):
        return []

    def reference_answers(self, node, difficulty):
        return []

    def assess_submission(self, exercise, answers):
        return 0.6, "developing"

    def review_submission(self, exercise, answers, average_score, score_band):
        return ["优点"], ["建议"]

    def rubric(self, node):
        return ["评分点"]

    def tutor_answer(self, question, node, docs, confidence, mastery_context=""):
        self.captured_mastery_context = mastery_context
        return "答疑内容", [], "下一步"


def test_workflow_passes_mastery_context_to_tutor_model():
    repository = InMemoryRepository()
    teaching_model = CapturingTeachingModel()
    engine = WorkflowEngine(repository, teaching_model=teaching_model)

    engine.run_tutor(
        TutorAskRequest(
            learner_id="demo-learner",
            theme_id="python_foundations",
            question="字符串为什么适合用切片？",
            node_id="strings",
        )
    )

    assert "当前主题：Python 基础" in teaching_model.captured_mastery_context
    assert "当前知识点：字符串" in teaching_model.captured_mastery_context
    assert "相对薄弱知识点：" in teaching_model.captured_mastery_context
    assert "相对稳固知识点：" in teaching_model.captured_mastery_context


def test_openai_tutor_prompt_includes_mastery_context(monkeypatch):
    captured: dict[str, object] = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured["messages"] = kwargs["messages"]
            payload = {"answer": "这是答疑", "suggested_next_step": "先做一个最小示例"}
            return types.SimpleNamespace(
                choices=[
                    types.SimpleNamespace(
                        message=types.SimpleNamespace(content=json.dumps(payload, ensure_ascii=False))
                    )
                ]
            )

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured["client_kwargs"] = kwargs
            self.chat = types.SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))

    model = OpenAITeachingModel(
        Settings(
            openai_api_key="test-key",
            openai_model="test-model",
            openai_base_url="https://example.com/v1",
        )
    )
    mastery_context = (
        "当前主题：Python 基础\n"
        "当前知识点：字符串，掌握度 29%，置信度 54%，状态：正在学习\n"
        "相对薄弱知识点：字符串 29%；函数 31%\n"
        "相对稳固知识点：变量 82%；条件 64%"
    )

    answer, citations, next_step = model.tutor_answer(
        "字符串切片中的结束下标为什么不包含在结果里？",
        NODE_BY_ID["strings"],
        [
            ResourceChunk(
                id="res-strings-slice",
                title="字符串切片入门",
                url="https://example.com/strings-slice",
                type="article",
                estimated_minutes=8,
                content="切片使用 s[a:b]，其中起始下标包含，结束下标不包含。",
                tags=["strings"],
            )
        ],
        0.9,
        mastery_context,
    )

    assert answer == "这是答疑"
    assert citations[0].title == "字符串切片入门"
    assert next_step == "先做一个最小示例"
    user_prompt = captured["messages"][1]["content"]
    assert "学习者掌握度画像" in user_prompt
    assert mastery_context in user_prompt
    assert "请结合学习者当前掌握度调整讲解深浅" in user_prompt
