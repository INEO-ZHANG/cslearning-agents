from __future__ import annotations

from datetime import datetime
import re
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.data.repository import RepositoryProtocol
from app.models import (
    DEFAULT_THEME_ID,
    NODES_BY_THEME,
    NODE_BY_ID,
    THEME_BY_ID,
    ContentUploadRequest,
    ExerciseFeedback,
    ExercisePack,
    GenerateExerciseRequest,
    GenerateRecommendationsRequest,
    IngestionJob,
    KnowledgeNodeId,
    LearnerProfile,
    RecommendationBundle,
    RecommendationItem,
    ResourceChunk,
    ThemeId,
    TutorAnswer,
    TutorAskRequest,
)
from app.services.content_fetcher import ContentFetchError, fetch_remote_content
from app.services.mastery import normalize_mastery_map, prerequisites_met, update_mastery_after_submission
from app.services.resource_discovery import search_web_resources
from app.services.teaching_model import TeachingModel
from app.settings import get_settings


WorkflowState = dict[str, Any]


def _normalize_text(text: str) -> str:
    return re.sub(r"[\s，。！？；：、,.!?;:'\"“”‘’（）()\-]+", "", text).lower()


def _looks_redundant_next_step(answer: str, next_step: str) -> bool:
    normalized_answer = _normalize_text(answer)
    normalized_next_step = _normalize_text(next_step)
    if not normalized_next_step:
        return True
    if normalized_next_step in normalized_answer or normalized_answer in normalized_next_step:
        return True
    overlap = sum(1 for char in set(normalized_next_step) if char in normalized_answer)
    return overlap / max(len(set(normalized_next_step)), 1) >= 0.75


def _fallback_next_step(node_id: str | None) -> str:
    if node_id and node_id in NODE_BY_ID:
        return f"接下来去做一道“{NODE_BY_ID[node_id].title}”练习，并用最小示例复述刚才的思路。"
    return "接下来挑一条引用资料读 10 分钟，再用自己的话复述一次刚才的解释。"


def _mastery_status_label(status: str) -> str:
    return {
        "locked": "前置未满足",
        "learning": "正在学习",
        "ready": "可以推进",
        "mastered": "已掌握",
    }.get(status, status)


def _build_tutor_mastery_context(
    theme_id: ThemeId,
    mastery_map: dict[KnowledgeNodeId, Any],
    current_node: KnowledgeNodeId | None,
) -> str:
    normalized = normalize_mastery_map(theme_id, mastery_map)
    lines = [f"当前主题：{THEME_BY_ID[theme_id].title}"]

    if current_node and current_node in normalized:
        current_progress = normalized[current_node]
        lines.append(
            (
                f"当前知识点：{current_progress.title}，"
                f"掌握度 {int(current_progress.mastery_score * 100)}%，"
                f"置信度 {int(current_progress.confidence * 100)}%，"
                f"状态：{_mastery_status_label(current_progress.status)}"
            )
        )
    else:
        lines.append("当前知识点：未显式绑定，需结合问题推断。")

    weakest = sorted(normalized.values(), key=lambda progress: progress.mastery_score)[:3]
    strongest = sorted(normalized.values(), key=lambda progress: progress.mastery_score, reverse=True)[:2]

    if weakest:
        lines.append(
            "相对薄弱知识点："
            + "；".join(f"{item.title} {int(item.mastery_score * 100)}%" for item in weakest)
        )
    if strongest:
        lines.append(
            "相对稳固知识点："
            + "；".join(f"{item.title} {int(item.mastery_score * 100)}%" for item in strongest)
        )

    return "\n".join(lines)


def _canonical_resource_key(resource: ResourceChunk) -> tuple[str, str]:
    normalized_url = resource.url.rstrip("/").lower()
    normalized_title = _normalize_text(resource.title) or resource.title.strip().lower()
    return normalized_url, normalized_title


def _theme_nodes(theme_id: ThemeId):
    return NODES_BY_THEME.get(theme_id, NODES_BY_THEME[DEFAULT_THEME_ID])


def _infer_node_from_text(theme_id: ThemeId, text: str) -> KnowledgeNodeId | None:
    lowered = text.lower()
    for node in _theme_nodes(theme_id):
        if any(keyword.lower() in lowered for keyword in node.keywords):
            return node.id
    return None


def _tag_content_for_theme(theme_id: ThemeId, text: str) -> list[str]:
    lowered = text.lower()
    tags: list[str] = []
    for node in _theme_nodes(theme_id):
        if any(keyword.lower() in lowered for keyword in node.keywords):
            tags.append(node.id)
    return tags[:3]


class WorkflowEngine:
    def __init__(self, repository: RepositoryProtocol, teaching_model: TeachingModel) -> None:
        self.repository = repository
        self.teaching_model = teaching_model
        self.settings = get_settings()
        self.recommendation_graph = self._build_recommendation_graph()
        self.exercise_graph = self._build_exercise_graph()
        self.tutor_graph = self._build_tutor_graph()
        self.ingestion_graph = self._build_ingestion_graph()
        self.supervisor_graph = self._build_supervisor_graph()

    def run_recommendations(self, request: GenerateRecommendationsRequest) -> RecommendationBundle:
        state = self._base_state(request.learner_id, request.theme_id, current_intent="recommendation")
        result = self.supervisor_graph.invoke(state)
        return result["recommendation_bundle"]

    def run_exercise(self, request: GenerateExerciseRequest) -> ExercisePack:
        state = self._base_state(
            request.learner_id,
            request.theme_id,
            current_intent="exercise",
            current_node=request.target_node_id,
        )
        result = self.supervisor_graph.invoke(state)
        return result["exercise_pack"]

    def submit_exercise(
        self,
        exercise_id: str,
        learner_id: str,
        theme_id: ThemeId,
        answers: dict[str, str],
    ) -> ExerciseFeedback:
        exercise = self.repository.get_exercise(exercise_id)
        average_score, score_band = self.teaching_model.assess_submission(exercise, answers)
        strengths, mistakes = self.teaching_model.review_submission(exercise, answers, average_score, score_band)
        profile = self.repository.get_profile(learner_id, exercise.theme_id)
        updated_progress = update_mastery_after_submission(profile.mastery_map[exercise.node], average_score)
        updated_progress = updated_progress.model_copy(
            update={
                "status": normalize_mastery_map(
                    exercise.theme_id,
                    {**profile.mastery_map, exercise.node: updated_progress},
                )[exercise.node].status
            }
        )
        self.repository.update_mastery(learner_id, exercise.theme_id, exercise.node, updated_progress)

        next_resources = self._build_recommendation_items(
            [exercise.node],
            learner_id,
            exercise.theme_id,
            resources=self._retrieve_recommendation_resources([exercise.node], learner_id, exercise.theme_id),
        )[:2]
        return ExerciseFeedback(
            exercise_id=exercise.id,
            learner_id=learner_id,
            theme_id=exercise.theme_id,
            score_band=score_band,
            strengths=strengths or ["你已经开始用自己的语言解释概念了。"],
            mistakes=mistakes or ["继续尝试给出更贴近实际输入的例子。"],
            next_resources=next_resources,
            updated_mastery=updated_progress,
        )

    def run_tutor(self, request: TutorAskRequest) -> TutorAnswer:
        state = self._base_state(
            request.learner_id,
            request.theme_id,
            current_intent="tutor",
            current_node=request.node_id,
            user_question=request.question,
        )
        result = self.supervisor_graph.invoke(state)
        answer = result["tutor_answer"]
        self.repository.append_question_activity(request.learner_id, request.theme_id, request.node_id, request.question)
        return answer

    def run_ingestion(self, request: ContentUploadRequest) -> IngestionJob:
        state = self._base_state("demo-learner", request.theme_id, current_intent="ingestion", upload_request=request)
        result = self.supervisor_graph.invoke(state)
        return result["ingestion_job"]

    def _base_state(
        self,
        learner_id: str,
        theme_id: ThemeId,
        *,
        current_intent: str,
        current_node: KnowledgeNodeId | None = None,
        user_question: str | None = None,
        upload_request: ContentUploadRequest | None = None,
    ) -> WorkflowState:
        profile = self.repository.get_profile(learner_id, theme_id)
        return {
            "learner_id": learner_id,
            "theme_id": theme_id,
            "goal": profile.goals[0] if profile.goals else f"完成 {THEME_BY_ID[theme_id].title} 学习路径",
            "mastery_map": profile.mastery_map,
            "recent_events": profile.recent_activity,
            "current_intent": current_intent,
            "current_node": current_node,
            "retrieved_docs": [],
            "draft_output": None,
            "confidence": 0.0,
            "trace": [],
            "user_question": user_question,
            "upload_request": upload_request,
        }

    def _build_supervisor_graph(self):
        graph = StateGraph(dict)
        graph.add_node("route_recommendation", lambda state: self.recommendation_graph.invoke(state))
        graph.add_node("route_exercise", lambda state: self.exercise_graph.invoke(state))
        graph.add_node("route_tutor", lambda state: self.tutor_graph.invoke(state))
        graph.add_node("route_ingestion", lambda state: self.ingestion_graph.invoke(state))
        graph.add_conditional_edges(
            START,
            self._route_intent,
            {
                "recommendation": "route_recommendation",
                "exercise": "route_exercise",
                "tutor": "route_tutor",
                "ingestion": "route_ingestion",
            },
        )
        graph.add_edge("route_recommendation", END)
        graph.add_edge("route_exercise", END)
        graph.add_edge("route_tutor", END)
        graph.add_edge("route_ingestion", END)
        return graph.compile()

    def _route_intent(self, state: WorkflowState) -> str:
        return state["current_intent"]

    def _build_recommendation_graph(self):
        graph = StateGraph(dict)
        graph.add_node("policy_guardrail", self._policy_guardrail)
        graph.add_node("load_profile", self._load_profile)
        graph.add_node("detect_gap", self._detect_gap)
        graph.add_node("retrieve_resources", self._retrieve_resources)
        graph.add_node("discover_web_resources", self._discover_web_resources)
        graph.add_node("rerank_resources", self._rerank_resources)
        graph.add_node("generate_reason", self._generate_reasons)
        graph.add_node("persist_bundle", self._persist_recommendations)
        graph.add_node("structured_output_validation", self._validate_recommendation_output)
        graph.add_node("checkpoint_save", self._checkpoint_save)
        graph.add_node("trace_emit", self._trace_emit)
        graph.add_edge(START, "policy_guardrail")
        graph.add_edge("policy_guardrail", "load_profile")
        graph.add_edge("load_profile", "detect_gap")
        graph.add_edge("detect_gap", "retrieve_resources")
        graph.add_edge("retrieve_resources", "discover_web_resources")
        graph.add_edge("discover_web_resources", "rerank_resources")
        graph.add_edge("rerank_resources", "generate_reason")
        graph.add_edge("generate_reason", "persist_bundle")
        graph.add_edge("persist_bundle", "structured_output_validation")
        graph.add_edge("structured_output_validation", "checkpoint_save")
        graph.add_edge("checkpoint_save", "trace_emit")
        graph.add_edge("trace_emit", END)
        return graph.compile()

    def _build_exercise_graph(self):
        graph = StateGraph(dict)
        graph.add_node("policy_guardrail", self._policy_guardrail)
        graph.add_node("select_target_node", self._select_target_node)
        graph.add_node("set_difficulty", self._set_difficulty)
        graph.add_node("generate_pack", self._generate_pack)
        graph.add_node("schema_validate", self._validate_exercise_output)
        graph.add_node("generate_reference_answer", self._attach_reference_answers)
        graph.add_node("persist_exercise", self._persist_exercise)
        graph.add_node("structured_output_validation", self._validate_exercise_output)
        graph.add_node("checkpoint_save", self._checkpoint_save)
        graph.add_node("trace_emit", self._trace_emit)
        graph.add_edge(START, "policy_guardrail")
        graph.add_edge("policy_guardrail", "select_target_node")
        graph.add_edge("select_target_node", "set_difficulty")
        graph.add_edge("set_difficulty", "generate_pack")
        graph.add_edge("generate_pack", "schema_validate")
        graph.add_edge("schema_validate", "generate_reference_answer")
        graph.add_edge("generate_reference_answer", "persist_exercise")
        graph.add_edge("persist_exercise", "structured_output_validation")
        graph.add_edge("structured_output_validation", "checkpoint_save")
        graph.add_edge("checkpoint_save", "trace_emit")
        graph.add_edge("trace_emit", END)
        return graph.compile()

    def _build_tutor_graph(self):
        graph = StateGraph(dict)
        graph.add_node("policy_guardrail", self._policy_guardrail)
        graph.add_node("rewrite_question", self._rewrite_question)
        graph.add_node("retrieve_context", self._retrieve_tutor_context)
        graph.add_node("draft_answer", self._draft_tutor_answer)
        graph.add_node("groundedness_check", self._groundedness_check)
        graph.add_node("pedagogical_rewrite", self._pedagogical_rewrite)
        graph.add_node("suggest_next_step", self._suggest_next_step)
        graph.add_node("structured_output_validation", self._validate_tutor_output)
        graph.add_node("checkpoint_save", self._checkpoint_save)
        graph.add_node("trace_emit", self._trace_emit)
        graph.add_edge(START, "policy_guardrail")
        graph.add_edge("policy_guardrail", "rewrite_question")
        graph.add_edge("rewrite_question", "retrieve_context")
        graph.add_edge("retrieve_context", "draft_answer")
        graph.add_edge("draft_answer", "groundedness_check")
        graph.add_edge("groundedness_check", "pedagogical_rewrite")
        graph.add_edge("pedagogical_rewrite", "suggest_next_step")
        graph.add_edge("suggest_next_step", "structured_output_validation")
        graph.add_edge("structured_output_validation", "checkpoint_save")
        graph.add_edge("checkpoint_save", "trace_emit")
        graph.add_edge("trace_emit", END)
        return graph.compile()

    def _build_ingestion_graph(self):
        graph = StateGraph(dict)
        graph.add_node("policy_guardrail", self._policy_guardrail)
        graph.add_node("parse_content", self._parse_content)
        graph.add_node("tag_content", self._tag_content)
        graph.add_node("persist_content", self._persist_content)
        graph.add_node("structured_output_validation", self._validate_ingestion_output)
        graph.add_node("checkpoint_save", self._checkpoint_save)
        graph.add_node("trace_emit", self._trace_emit)
        graph.add_edge(START, "policy_guardrail")
        graph.add_edge("policy_guardrail", "parse_content")
        graph.add_edge("parse_content", "tag_content")
        graph.add_edge("tag_content", "persist_content")
        graph.add_edge("persist_content", "structured_output_validation")
        graph.add_edge("structured_output_validation", "checkpoint_save")
        graph.add_edge("checkpoint_save", "trace_emit")
        graph.add_edge("trace_emit", END)
        return graph.compile()

    def _policy_guardrail(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        question = (updated.get("user_question") or "").strip()
        if question:
            updated["user_question"] = question[:500]
        updated["trace"] = [*updated.get("trace", []), "policy_guardrail"]
        return updated

    def _load_profile(self, state: WorkflowState) -> WorkflowState:
        profile = self.repository.get_profile(state["learner_id"], state["theme_id"])
        updated = dict(state)
        updated["profile"] = profile
        updated["mastery_map"] = profile.mastery_map
        updated["trace"] = [*updated.get("trace", []), "load_profile"]
        return updated

    def _detect_gap(self, state: WorkflowState) -> WorkflowState:
        mastery_map = normalize_mastery_map(state["theme_id"], state["mastery_map"])
        ready_nodes = [
            node_id
            for node_id, progress in mastery_map.items()
            if progress.status in {"learning", "ready"}
            and prerequisites_met(state["theme_id"], mastery_map, node_id)
        ]
        if not ready_nodes:
            ready_nodes = [THEME_BY_ID[state["theme_id"]].node_ids[0]]
        ready_nodes.sort(key=lambda node_id: mastery_map[node_id].mastery_score)
        updated = dict(state)
        updated["target_nodes"] = ready_nodes[:2]
        updated["trace"] = [*updated.get("trace", []), "detect_gap"]
        return updated

    def _retrieve_resources(self, state: WorkflowState) -> WorkflowState:
        target_nodes = state.get("target_nodes", [])
        resources = self._retrieve_recommendation_resources(target_nodes, state["learner_id"], state["theme_id"])
        updated = dict(state)
        updated["retrieved_docs"] = resources
        updated["trace"] = [*updated.get("trace", []), "retrieve_resources"]
        return updated

    def _discover_web_resources(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        target_nodes = state.get("target_nodes", [])
        updated["discovered_resources"] = []
        updated["discovered_resource_titles"] = []
        updated["discovery_message"] = ""

        if not self.settings.web_search_enabled or not target_nodes:
            updated["discovery_message"] = "当前未开启联网搜索，所以这次推荐直接使用资料库中的已有内容。"
            updated["trace"] = [*updated.get("trace", []), "discover_web_resources"]
            return updated

        discovered_ids: list[str] = []
        discovered_titles: list[str] = []
        attempted_nodes: list[str] = []
        outcomes: list[str] = []

        for node_id in target_nodes:
            attempted_nodes.append(node_id)
            ids, titles, outcome = self._discover_resources_for_query(
                state["theme_id"],
                node_id,
                self._build_search_query(state["theme_id"], node_id),
                max_results=self.settings.web_search_max_results_per_node,
            )
            discovered_ids.extend(ids)
            discovered_titles.extend(titles)
            outcomes.append(outcome)

        refreshed_resources = self._retrieve_recommendation_resources(target_nodes, state["learner_id"], state["theme_id"])
        updated["retrieved_docs"] = refreshed_resources
        updated["discovered_resources"] = discovered_ids
        updated["discovered_resource_titles"] = discovered_titles
        updated["discovery_message"] = self._build_discovery_message(
            attempted_nodes=attempted_nodes,
            discovered_titles=discovered_titles,
            outcomes=outcomes,
        )
        updated["trace"] = [*updated.get("trace", []), "discover_web_resources"]
        return updated

    def _rerank_resources(self, state: WorkflowState) -> WorkflowState:
        target_nodes = state.get("target_nodes", [])
        learner_id = state["learner_id"]
        updated = dict(state)
        updated["recommendation_items"] = self._build_recommendation_items(
            target_nodes,
            learner_id,
            state["theme_id"],
            resources=state.get("retrieved_docs", []),
        )
        updated["trace"] = [*updated.get("trace", []), "rerank_resources"]
        return updated

    def _generate_reasons(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        target_nodes = state.get("target_nodes", [])
        items = []
        discovered_titles = list(dict.fromkeys(state.get("discovered_resource_titles", [])))
        profile: LearnerProfile = self.repository.get_profile(state["learner_id"], state["theme_id"])
        for item in state.get("recommendation_items", []):
            node = NODE_BY_ID[item.node_id]
            resource = next(resource for resource in state["retrieved_docs"] if resource.id == item.id)
            reason = self.teaching_model.recommendation_reason(node, profile.mastery_map[item.node_id].mastery_score, resource)
            items.append(item.model_copy(update={"reason": reason}))
        bundle = RecommendationBundle(
            learner_id=state["learner_id"],
            theme_id=state["theme_id"],
            target_nodes=target_nodes,
            items=items,
            discovered_resource_count=len(discovered_titles),
            discovered_resource_titles=discovered_titles,
            discovery_message=state.get("discovery_message", ""),
            next_action="先完成 1 个推荐资源，再生成一组对应练习题巩固。",
            generated_at=datetime.utcnow(),
        )
        updated["recommendation_bundle"] = bundle
        updated["trace"] = [*updated.get("trace", []), "generate_reason"]
        return updated

    def _persist_recommendations(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        updated["recommendation_bundle"] = self.repository.add_recommendation(state["recommendation_bundle"])
        updated["trace"] = [*updated.get("trace", []), "persist_bundle"]
        return updated

    def _validate_recommendation_output(self, state: WorkflowState) -> WorkflowState:
        bundle = RecommendationBundle.model_validate(state["recommendation_bundle"])
        updated = dict(state)
        updated["recommendation_bundle"] = bundle
        updated["trace"] = [*updated.get("trace", []), "structured_output_validation"]
        return updated

    def _select_target_node(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        if not updated.get("current_node"):
            mastery_map = normalize_mastery_map(state["theme_id"], state["mastery_map"])
            candidates = sorted(
                mastery_map.values(),
                key=lambda progress: (progress.status not in {"learning", "ready"}, progress.mastery_score),
            )
            updated["current_node"] = candidates[0].node_id
        updated["trace"] = [*updated.get("trace", []), "select_target_node"]
        return updated

    def _set_difficulty(self, state: WorkflowState) -> WorkflowState:
        mastery_score = state["mastery_map"][state["current_node"]].mastery_score
        difficulty = "easy" if mastery_score < 0.35 else "medium" if mastery_score < 0.7 else "hard"
        updated = dict(state)
        updated["difficulty"] = difficulty
        updated["trace"] = [*updated.get("trace", []), "set_difficulty"]
        return updated

    def _generate_pack(self, state: WorkflowState) -> WorkflowState:
        node = NODE_BY_ID[state["current_node"]]
        questions = self.teaching_model.generate_questions(node, state["difficulty"])
        updated = dict(state)
        updated["exercise_pack"] = ExercisePack(
            id=self.repository.next_exercise_id(),
            learner_id=state["learner_id"],
            theme_id=state["theme_id"],
            node=node.id,
            node_title=node.title,
            difficulty=state["difficulty"],
            questions=questions,
            hints=[question.hint for question in questions],
            rubric=self.teaching_model.rubric(node),
            reference_answers=[],
            generated_at=datetime.utcnow(),
        )
        updated["trace"] = [*updated.get("trace", []), "generate_pack"]
        return updated

    def _attach_reference_answers(self, state: WorkflowState) -> WorkflowState:
        pack: ExercisePack = state["exercise_pack"]
        answers = self.teaching_model.reference_answers(NODE_BY_ID[pack.node], pack.difficulty)
        updated = dict(state)
        updated["exercise_pack"] = pack.model_copy(update={"reference_answers": answers})
        updated["trace"] = [*updated.get("trace", []), "generate_reference_answer"]
        return updated

    def _persist_exercise(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        updated["exercise_pack"] = self.repository.add_exercise(state["exercise_pack"])
        updated["trace"] = [*updated.get("trace", []), "persist_exercise"]
        return updated

    def _validate_exercise_output(self, state: WorkflowState) -> WorkflowState:
        pack = ExercisePack.model_validate(state["exercise_pack"])
        updated = dict(state)
        updated["exercise_pack"] = pack
        updated["trace"] = [*updated.get("trace", []), "schema_validate"]
        return updated

    def _rewrite_question(self, state: WorkflowState) -> WorkflowState:
        question = (state.get("user_question") or "").strip()
        updated = dict(state)
        updated["rewritten_question"] = question.replace("请问", "").strip() or question
        updated["trace"] = [*updated.get("trace", []), "rewrite_question"]
        return updated

    def _retrieve_tutor_context(self, state: WorkflowState) -> WorkflowState:
        question = (state.get("rewritten_question") or "")
        node_id = state.get("current_node") or _infer_node_from_text(state["theme_id"], question)
        retrieval_query = state.get("rewritten_question") or (self._build_search_query(state["theme_id"], node_id) if node_id else "")
        docs = self.repository.semantic_search_resources(
            retrieval_query,
            tag_ids=[node_id] if node_id else None,
            top_k=self.settings.rag_tutor_top_k,
            min_similarity=self.settings.rag_min_similarity,
        )
        if not docs and self.settings.web_search_enabled and node_id:
            self._discover_resources_for_query(
                state["theme_id"],
                node_id,
                retrieval_query or self._build_search_query(state["theme_id"], node_id),
                max_results=max(1, min(2, self.settings.web_search_max_results_per_node)),
            )
            docs = self.repository.semantic_search_resources(
                retrieval_query or self._build_search_query(state["theme_id"], node_id),
                tag_ids=[node_id],
                top_k=self.settings.rag_tutor_top_k,
                min_similarity=self.settings.rag_min_similarity,
            )
        updated = dict(state)
        updated["current_node"] = node_id
        updated["retrieved_docs"] = docs[: self.settings.rag_tutor_top_k]
        updated["trace"] = [*updated.get("trace", []), "retrieve_context"]
        return updated

    def _draft_tutor_answer(self, state: WorkflowState) -> WorkflowState:
        docs: list[ResourceChunk] = state.get("retrieved_docs", [])
        confidence = 0.35 + min(len(docs), 3) * 0.2
        node = NODE_BY_ID.get(state.get("current_node")) if state.get("current_node") else None
        mastery_context = _build_tutor_mastery_context(
            state["theme_id"],
            state["mastery_map"],
            state.get("current_node"),
        )
        answer, citations, next_step = self.teaching_model.tutor_answer(
            state.get("rewritten_question", ""),
            node,
            docs,
            confidence,
            mastery_context,
        )
        updated = dict(state)
        updated["draft_output"] = {"answer": answer, "citations": citations, "next_step": next_step}
        updated["confidence"] = round(min(confidence, 0.92), 2)
        updated["mastery_context"] = mastery_context
        updated["trace"] = [*updated.get("trace", []), "draft_answer"]
        return updated

    def _groundedness_check(self, state: WorkflowState) -> WorkflowState:
        confidence = state.get("confidence", 0.0)
        if not state.get("retrieved_docs"):
            confidence = min(confidence, 0.4)
        updated = dict(state)
        updated["confidence"] = confidence
        updated["trace"] = [*updated.get("trace", []), "groundedness_check"]
        return updated

    def _pedagogical_rewrite(self, state: WorkflowState) -> WorkflowState:
        draft = dict(state["draft_output"])
        draft["answer"] = f"{draft['answer']}\n\n学习提示：先自己复述，再拿一个最小示例验证。"
        updated = dict(state)
        updated["draft_output"] = draft
        updated["trace"] = [*updated.get("trace", []), "pedagogical_rewrite"]
        return updated

    def _suggest_next_step(self, state: WorkflowState) -> WorkflowState:
        draft = dict(state["draft_output"])
        next_step = draft["next_step"]
        if _looks_redundant_next_step(draft["answer"], next_step):
            next_step = _fallback_next_step(state.get("current_node"))
        answer = TutorAnswer(
            learner_id=state["learner_id"],
            theme_id=state["theme_id"],
            node_id=state.get("current_node"),
            answer=draft["answer"],
            citations=draft["citations"],
            confidence=state["confidence"],
            suggested_next_step=next_step,
        )
        updated = dict(state)
        updated["tutor_answer"] = answer
        updated["trace"] = [*updated.get("trace", []), "suggest_next_step"]
        return updated

    def _validate_tutor_output(self, state: WorkflowState) -> WorkflowState:
        answer = TutorAnswer.model_validate(state["tutor_answer"])
        updated = dict(state)
        updated["tutor_answer"] = answer
        updated["trace"] = [*updated.get("trace", []), "structured_output_validation"]
        return updated

    def _parse_content(self, state: WorkflowState) -> WorkflowState:
        request: ContentUploadRequest = state["upload_request"]
        normalized_request = request
        if request.source_type == "link":
            fetched = fetch_remote_content(request.url or "")
            normalized_request = request.model_copy(
                update={
                    "title": request.title or fetched.title,
                    "url": fetched.url,
                    "content": fetched.content,
                }
            )
        elif not request.title:
            normalized_request = request.model_copy(update={"title": "未命名资料"})
        updated = dict(state)
        updated["upload_request"] = normalized_request
        updated["trace"] = [*updated.get("trace", []), "parse_content"]
        return updated

    def _tag_content(self, state: WorkflowState) -> WorkflowState:
        request: ContentUploadRequest = state["upload_request"]
        content = f"{request.title or ''}\n{request.content or ''}"
        tags = _tag_content_for_theme(request.theme_id, content)
        updated = dict(state)
        updated["tag_result"] = tags or [THEME_BY_ID[request.theme_id].node_ids[0]]
        updated["trace"] = [*updated.get("trace", []), "tag_content"]
        return updated

    def _persist_content(self, state: WorkflowState) -> WorkflowState:
        request: ContentUploadRequest = state["upload_request"]
        job = self.repository.add_content(request, state.get("tag_result", []))
        updated = dict(state)
        updated["ingestion_job"] = job
        updated["trace"] = [*updated.get("trace", []), "persist_content"]
        return updated

    def _validate_ingestion_output(self, state: WorkflowState) -> WorkflowState:
        job = IngestionJob.model_validate(state["ingestion_job"])
        updated = dict(state)
        updated["ingestion_job"] = job
        updated["trace"] = [*updated.get("trace", []), "structured_output_validation"]
        return updated

    def _checkpoint_save(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        updated["checkpoint_at"] = datetime.utcnow().isoformat()
        updated["trace"] = [*updated.get("trace", []), "checkpoint_save"]
        return updated

    def _trace_emit(self, state: WorkflowState) -> WorkflowState:
        updated = dict(state)
        updated["trace"] = [*updated.get("trace", []), "trace_emit"]
        return updated

    def _build_recommendation_items(
        self,
        target_nodes: list[str],
        learner_id: str,
        theme_id: ThemeId,
        resources: list[ResourceChunk] | None = None,
    ) -> list[RecommendationItem]:
        target_resources = (
            resources
            if resources is not None
            else self._retrieve_recommendation_resources(target_nodes, learner_id, theme_id)
        )
        items: list[RecommendationItem] = []
        seen_keys: set[tuple[str, str]] = set()
        for resource in target_resources:
            dedup_key = _canonical_resource_key(resource)
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            matched_node = next((tag for tag in resource.tags if tag in target_nodes), resource.tags[0])
            items.append(
                RecommendationItem(
                    id=resource.id,
                    node_id=matched_node,
                    title=resource.title,
                    url=resource.url,
                    type=resource.type,
                    reason="",
                    estimated_minutes=resource.estimated_minutes,
                )
            )
            if len(items) >= 4:
                break
        return items

    @staticmethod
    def _build_search_query(theme_id: ThemeId, node_id: str) -> str:
        node = NODE_BY_ID[node_id]
        theme = THEME_BY_ID[theme_id]
        keyword_tail = " ".join(node.keywords[:3])
        return f"{theme.title} {node.title} {node.summary} {keyword_tail} 教程"

    def _build_retrieval_query(self, theme_id: ThemeId, node_id: str, learner_id: str) -> str:
        node = NODE_BY_ID[node_id]
        theme = THEME_BY_ID[theme_id]
        profile = self.repository.get_profile(learner_id, theme_id)
        mastery_score = profile.mastery_map[node_id].mastery_score
        return (
            f"学习主题：{theme.title}\n"
            f"知识点：{node.title}\n"
            f"{node.summary}\n"
            f"学习目标：{profile.goals[0] if profile.goals else theme.description}\n"
            f"当前掌握度：{int(mastery_score * 100)}%\n"
            "请检索最适合当前阶段的学习资料。"
        )

    def _retrieve_recommendation_resources(
        self,
        target_nodes: list[str],
        learner_id: str,
        theme_id: ThemeId,
    ) -> list[ResourceChunk]:
        deduped_resources: dict[tuple[str, str], ResourceChunk] = {}
        for node_id in target_nodes:
            query = self._build_retrieval_query(theme_id, node_id, learner_id)
            resources = self.repository.semantic_search_resources(
                query,
                tag_ids=[node_id],
                top_k=self.settings.rag_recommendation_top_k,
                min_similarity=self.settings.rag_min_similarity,
            )
            for resource in resources:
                deduped_resources.setdefault(_canonical_resource_key(resource), resource)
        return list(deduped_resources.values())

    def _discover_resources_for_query(
        self,
        theme_id: ThemeId,
        node_id: str,
        query: str,
        *,
        max_results: int,
    ) -> tuple[list[str], list[str], str]:
        existing_urls = {resource.url for resource in self.repository.list_resources()}
        discovered_ids: list[str] = []
        discovered_titles: list[str] = []

        search_results = search_web_resources(query, max_results=max_results)
        if not search_results:
            return discovered_ids, discovered_titles, "no_search_results"

        had_fresh_candidate = False
        ingested_candidate = False
        for result in search_results:
            if result.url in existing_urls:
                continue
            had_fresh_candidate = True
            try:
                fetched = fetch_remote_content(result.url)
                title = fetched.title or result.title
                content = fetched.content
                url = fetched.url
            except ContentFetchError:
                if not result.snippet.strip():
                    continue
                title = result.title
                content = result.snippet
                url = result.url

            request = ContentUploadRequest(
                source_type="link",
                theme_id=theme_id,
                title=title,
                url=url,
                content=content,
            )
            self.repository.add_content(request, [node_id])
            existing_urls.add(url)
            discovered_titles.append(title)
            matching_resources = [resource for resource in self.repository.list_resources([node_id]) if resource.url == url]
            discovered_ids.extend(resource.id for resource in matching_resources)
            ingested_candidate = True

        if ingested_candidate:
            return discovered_ids, discovered_titles, "discovered"
        if had_fresh_candidate:
            return discovered_ids, discovered_titles, "filtered_candidates"
        return discovered_ids, discovered_titles, "all_already_indexed"

    def _build_discovery_message(
        self,
        *,
        attempted_nodes: list[str],
        discovered_titles: list[str],
        outcomes: list[str],
    ) -> str:
        attempted_titles = [NODE_BY_ID[node_id].title for node_id in attempted_nodes]

        if discovered_titles:
            return (
                f"本次已为 {', '.join(attempted_titles)} 执行联网搜索，并补充 {len(discovered_titles)} 条新资源；"
                "最终推荐结果会和本地资料库一起融合排序。"
            )

        if "all_already_indexed" in outcomes:
            return "本次已执行联网搜索，但命中的链接大多已经在资料库里，所以最终继续和本地资料融合使用。"

        if "no_search_results" in outcomes:
            return "本次已执行联网搜索，但没有拿到新的可用结果，所以最终推荐主要来自本地资料库。"

        if "filtered_candidates" in outcomes:
            return "本次已执行联网搜索，但抓取正文或摘要后没有形成可入库内容，所以最终推荐仍以本地资料为主。"

        if attempted_titles:
            return f"本次已为 {', '.join(attempted_titles)} 执行联网搜索，但没有形成新的可入库资源，所以最终继续和本地资料融合使用。"

        return "本次推荐会同时参考联网搜索结果和已有资料库。"
