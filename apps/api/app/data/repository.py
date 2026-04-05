from __future__ import annotations

from datetime import datetime
from itertools import count
from typing import Iterable, Protocol

from app.models import (
    DEFAULT_THEME_ID,
    LEARNING_THEMES,
    NODE_BY_ID,
    THEME_BY_ID,
    ActivityEvent,
    ContentUploadRequest,
    ExercisePack,
    IngestionJob,
    KnowledgeNode,
    KnowledgeNodeId,
    LearnerProfile,
    LearnerSnapshot,
    MasteryProgress,
    RecommendationBundle,
    ResourceChunk,
    ThemeId,
)
from app.services.embedding_model import EmbeddingModel, HashEmbeddingModel, cosine_similarity
from app.services.mastery import append_activity, build_roadmap, build_today_tasks, normalize_mastery_map


class RepositoryProtocol(Protocol):
    backend: str
    cache_backend: str

    def get_profile(self, learner_id: str, theme_id: ThemeId = DEFAULT_THEME_ID) -> LearnerProfile: ...

    def save_profile(self, profile: LearnerProfile) -> LearnerProfile: ...

    def build_snapshot(self, learner_id: str, theme_id: ThemeId = DEFAULT_THEME_ID) -> LearnerSnapshot: ...

    def list_resources(self, tag_ids: list[str] | None = None) -> list[ResourceChunk]: ...

    def semantic_search_resources(
        self,
        query: str,
        *,
        tag_ids: list[KnowledgeNodeId] | None = None,
        top_k: int = 4,
        min_similarity: float = 0.1,
    ) -> list[ResourceChunk]: ...

    def add_recommendation(self, bundle: RecommendationBundle) -> RecommendationBundle: ...

    def add_exercise(self, exercise_pack: ExercisePack) -> ExercisePack: ...

    def get_exercise(self, exercise_id: str) -> ExercisePack: ...

    def next_exercise_id(self) -> str: ...

    def append_question_activity(
        self,
        learner_id: str,
        theme_id: ThemeId,
        node_id: str | None,
        question: str,
    ) -> None: ...

    def update_mastery(
        self,
        learner_id: str,
        theme_id: ThemeId,
        node_id: str,
        progress: MasteryProgress,
    ) -> MasteryProgress: ...

    def add_content(self, request: ContentUploadRequest, tag_result: list[str]) -> IngestionJob: ...


def build_demo_profile(theme_id: ThemeId) -> LearnerProfile:
    theme = THEME_BY_ID[theme_id]
    score_map: dict[ThemeId, dict[str, tuple[float, float, datetime | None]]] = {
        "python_foundations": {
            "variables": (0.82, 0.8, datetime.utcnow()),
            "conditionals": (0.61, 0.65, datetime.utcnow()),
            "loops": (0.42, 0.5, datetime.utcnow()),
            "functions": (0.31, 0.42, None),
            "collections": (0.18, 0.35, None),
            "strings": (0.22, 0.32, None),
        },
        "data_structures": {
            "stack_queue": (0.28, 0.35, datetime.utcnow()),
            "linked_list": (0.17, 0.28, None),
            "trees": (0.06, 0.18, None),
            "graphs": (0.0, 0.12, None),
            "heaps": (0.0, 0.12, None),
        },
        "algorithms": {
            "recursion": (0.24, 0.32, datetime.utcnow()),
            "complexity": (0.18, 0.26, None),
            "sorting_searching": (0.09, 0.18, None),
            "binary_search": (0.0, 0.12, None),
            "dynamic_programming": (0.0, 0.1, None),
        },
    }
    mastery_map = {
        node_id: MasteryProgress(
            node_id=node_id,
            title=NODE_BY_ID[node_id].title,
            mastery_score=score_map[theme_id][node_id][0],
            confidence=score_map[theme_id][node_id][1],
            last_activity_at=score_map[theme_id][node_id][2],
            status="learning",
        )
        for node_id in theme.node_ids
    }
    recent_activity = [
        ActivityEvent(
            id=f"evt-seed-{theme_id}-1",
            type="resource_completed",
            title=f"完成 {NODE_BY_ID[theme.node_ids[0]].title} 入门",
            description=f"你完成了“{theme.title}”主题下的第一条基础资源。",
            node_id=theme.node_ids[0],
            created_at=datetime.utcnow(),
        )
    ]
    return LearnerProfile(
        learner_id="demo-learner",
        theme_id=theme_id,
        goals=theme.goals,
        mastery_map=mastery_map,
        recent_activity=recent_activity,
    )


def iter_demo_profiles() -> Iterable[LearnerProfile]:
    for theme in LEARNING_THEMES:
        yield build_demo_profile(theme.id)


def iter_seed_resources() -> Iterable[ResourceChunk]:
    return [
        ResourceChunk(
            id="seed-variables-python-basics",
            title="Python 变量与基本数据类型入门",
            url="https://docs.python.org/3/tutorial/introduction.html",
            type="article",
            estimated_minutes=12,
            content="变量用于保存程序运行过程中的状态，理解赋值和基本数据类型是写程序的第一步。",
            tags=["variables"],
        ),
        ResourceChunk(
            id="seed-conditionals-control-flow",
            title="Python 条件语句 if/elif/else",
            url="https://docs.python.org/3/tutorial/controlflow.html#if-statements",
            type="article",
            estimated_minutes=10,
            content="条件语句用于根据布尔表达式选择不同分支，学习重点是比较运算、逻辑运算和规则表达。",
            tags=["conditionals"],
        ),
        ResourceChunk(
            id="seed-loops-for-while",
            title="Python for 与 while 循环",
            url="https://docs.python.org/3/tutorial/controlflow.html#for-statements",
            type="article",
            estimated_minutes=12,
            content="循环用于重复执行任务，需要理解 for 遍历和 while 条件控制的差异。",
            tags=["loops"],
        ),
        ResourceChunk(
            id="seed-functions-defining-functions",
            title="Python 函数：参数、返回值与抽象",
            url="https://docs.python.org/3/tutorial/controlflow.html#defining-functions",
            type="article",
            estimated_minutes=12,
            content="函数把可复用逻辑封装成独立单元，能帮助你减少重复代码并提升可维护性。",
            tags=["functions"],
        ),
        ResourceChunk(
            id="seed-collections-list-dict",
            title="Python 列表与字典常用操作",
            url="https://docs.python.org/3/tutorial/datastructures.html",
            type="article",
            estimated_minutes=15,
            content="列表适合按顺序保存数据，字典适合用键值对组织信息，二者都是 Python 基础中的核心结构。",
            tags=["collections"],
        ),
        ResourceChunk(
            id="seed-strings-slicing-formatting",
            title="Python 字符串切片与格式化",
            url="https://docs.python.org/3/tutorial/introduction.html#strings",
            type="article",
            estimated_minutes=10,
            content="字符串处理包括切片、拼接和格式化，掌握这些能力能更高效地处理文本。",
            tags=["strings"],
        ),
        ResourceChunk(
            id="seed-stack-queue-intro",
            title="栈与队列的行为模型",
            url="https://www.geeksforgeeks.org/stack-data-structure/",
            type="article",
            estimated_minutes=14,
            content="栈是后进先出，队列是先进先出，理解访问顺序是掌握这两类结构的关键。",
            tags=["stack_queue"],
        ),
        ResourceChunk(
            id="seed-linked-list-intro",
            title="链表结构、遍历与插入删除",
            url="https://www.geeksforgeeks.org/data-structures/linked-list/",
            type="article",
            estimated_minutes=16,
            content="链表由节点通过 next 指针连接，擅长局部插入与删除，是数组之外的重要线性结构。",
            tags=["linked_list"],
        ),
        ResourceChunk(
            id="seed-trees-intro",
            title="树结构与基本遍历",
            url="https://www.geeksforgeeks.org/introduction-to-tree-data-structure/",
            type="article",
            estimated_minutes=18,
            content="树是一种层次化结构，学习重点是节点关系、层次概念和常见遍历方式。",
            tags=["trees"],
        ),
        ResourceChunk(
            id="seed-graphs-intro",
            title="图结构与 DFS/BFS 入门",
            url="https://www.geeksforgeeks.org/graph-data-structure-and-algorithms/",
            type="article",
            estimated_minutes=20,
            content="图由节点和边组成，常见学习重点包括邻接表表示、深度优先搜索和广度优先搜索。",
            tags=["graphs"],
        ),
        ResourceChunk(
            id="seed-heaps-intro",
            title="堆与优先队列基础",
            url="https://www.geeksforgeeks.org/heap-data-structure/",
            type="article",
            estimated_minutes=16,
            content="堆是一种满足局部有序性质的树结构，常用于高效获取当前最小值或最大值。",
            tags=["heaps"],
        ),
        ResourceChunk(
            id="seed-recursion-thinking-recursively",
            title="递归思维：终止条件与递推关系",
            url="https://realpython.com/python-thinking-recursively/",
            type="article",
            estimated_minutes=18,
            content="递归的关键是把大问题拆成同类小问题，同时设置清晰的终止条件。",
            tags=["recursion"],
        ),
        ResourceChunk(
            id="seed-complexity-big-o-basics",
            title="时间复杂度与空间复杂度基础",
            url="https://www.geeksforgeeks.org/understanding-time-complexity-simple-examples/",
            type="article",
            estimated_minutes=14,
            content="复杂度用于衡量算法在输入规模增长时的开销，理解 O(1)、O(n)、O(n log n) 很重要。",
            tags=["complexity"],
        ),
        ResourceChunk(
            id="seed-sorting-searching-intro",
            title="排序与查找算法入门",
            url="https://www.geeksforgeeks.org/sorting-algorithms/",
            type="article",
            estimated_minutes=18,
            content="排序与查找是算法学习的高频主题，重点是理解不同策略的核心思想和复杂度差异。",
            tags=["sorting_searching"],
        ),
        ResourceChunk(
            id="seed-binary-search-intro",
            title="二分查找的边界与循环不变式",
            url="https://www.geeksforgeeks.org/binary-search/",
            type="article",
            estimated_minutes=14,
            content="二分查找要求数据有序，关键是维护左右边界并不断折半缩小搜索范围。",
            tags=["binary_search"],
        ),
        ResourceChunk(
            id="seed-dynamic-programming-intro",
            title="动态规划入门：状态、转移与记忆化",
            url="https://www.geeksforgeeks.org/dynamic-programming/",
            type="article",
            estimated_minutes=20,
            content="动态规划关注重复子问题和最优子结构，需要先定义状态，再设计转移关系。",
            tags=["dynamic_programming"],
        ),
    ]


class InMemoryRepository:
    backend = "memory"
    cache_backend = "none"

    def __init__(self, embedding_model: EmbeddingModel | None = None) -> None:
        self._exercise_counter = count(1)
        self._resource_counter = count(100)
        self._ingestion_counter = count(1)
        self.embedding_model = embedding_model or HashEmbeddingModel()
        self.learners: dict[str, LearnerProfile] = {}
        self.resources: dict[str, ResourceChunk] = {}
        self.resource_embeddings: dict[str, list[float]] = {}
        self.exercises: dict[str, ExercisePack] = {}
        self.recommendations: list[RecommendationBundle] = []
        self.ingestion_jobs: dict[str, IngestionJob] = {}
        self._seed()

    def _seed(self) -> None:
        for profile in iter_demo_profiles():
            normalized = normalize_mastery_map(profile.theme_id, profile.mastery_map)
            self.learners[self._profile_key(profile.learner_id, profile.theme_id)] = profile.model_copy(
                update={"mastery_map": normalized},
                deep=True,
            )

        for resource in iter_seed_resources():
            self._store_resource(resource)

    @staticmethod
    def _profile_key(learner_id: str, theme_id: ThemeId) -> str:
        return f"{learner_id}::{theme_id}"

    def get_profile(self, learner_id: str, theme_id: ThemeId = DEFAULT_THEME_ID) -> LearnerProfile:
        key = self._profile_key(learner_id, theme_id)
        if key not in self.learners:
            raise KeyError(f"unknown learner_id/theme_id: {learner_id}/{theme_id}")
        return self.learners[key].model_copy(deep=True)

    def save_profile(self, profile: LearnerProfile) -> LearnerProfile:
        normalized = normalize_mastery_map(profile.theme_id, profile.mastery_map)
        stored = profile.model_copy(update={"mastery_map": normalized}, deep=True)
        self.learners[self._profile_key(profile.learner_id, profile.theme_id)] = stored
        return stored.model_copy(deep=True)

    def build_snapshot(self, learner_id: str, theme_id: ThemeId = DEFAULT_THEME_ID) -> LearnerSnapshot:
        profile = self.get_profile(learner_id, theme_id)
        normalized = normalize_mastery_map(profile.theme_id, profile.mastery_map)
        theme = THEME_BY_ID[profile.theme_id]
        return LearnerSnapshot(
            learner_id=profile.learner_id,
            theme_id=profile.theme_id,
            theme_title=theme.title,
            goals=profile.goals,
            mastery_map=normalized,
            roadmap=build_roadmap(profile.theme_id, normalized),
            today_tasks=build_today_tasks(profile.theme_id, normalized),
            recent_activity=profile.recent_activity[:6],
        )

    def list_resources(self, tag_ids: list[str] | None = None) -> list[ResourceChunk]:
        resources = list(self.resources.values())
        if not tag_ids:
            return resources
        return [resource for resource in resources if any(tag in resource.tags for tag in tag_ids)]

    def semantic_search_resources(
        self,
        query: str,
        *,
        tag_ids: list[KnowledgeNodeId] | None = None,
        top_k: int = 4,
        min_similarity: float = 0.1,
    ) -> list[ResourceChunk]:
        candidates = self.list_resources(tag_ids)
        if not candidates:
            return []

        if not query.strip():
            return sorted(candidates, key=lambda resource: resource.estimated_minutes)[:top_k]

        query_embedding = self.embedding_model.embed_query(query)
        scored: list[tuple[float, ResourceChunk]] = []
        for resource in candidates:
            similarity = cosine_similarity(query_embedding, self.resource_embeddings[resource.id])
            if similarity >= min_similarity:
                scored.append((similarity, resource))

        scored.sort(key=lambda item: (-item[0], item[1].estimated_minutes, item[1].id))
        if scored:
            return [resource for _, resource in scored[:top_k]]
        if tag_ids:
            return sorted(candidates, key=lambda resource: resource.estimated_minutes)[:top_k]
        return []

    def add_recommendation(self, bundle: RecommendationBundle) -> RecommendationBundle:
        self.recommendations.append(bundle.model_copy(deep=True))
        profile = self.get_profile(bundle.learner_id, bundle.theme_id)
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="recommendation_generated",
            title="生成学习推荐",
            description=f"系统围绕 {', '.join(bundle.target_nodes)} 生成了新的学习建议。",
            node_id=bundle.target_nodes[0] if bundle.target_nodes else None,
        )
        self.save_profile(profile)
        return bundle

    def add_exercise(self, exercise_pack: ExercisePack) -> ExercisePack:
        self.exercises[exercise_pack.id] = exercise_pack.model_copy(deep=True)
        profile = self.get_profile(exercise_pack.learner_id, exercise_pack.theme_id)
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="exercise_generated",
            title="生成练习题",
            description=f"系统为 {exercise_pack.node_title} 生成了一组 {exercise_pack.difficulty} 难度练习。",
            node_id=exercise_pack.node,
        )
        self.save_profile(profile)
        return exercise_pack.model_copy(deep=True)

    def get_exercise(self, exercise_id: str) -> ExercisePack:
        if exercise_id not in self.exercises:
            raise KeyError(f"unknown exercise_id: {exercise_id}")
        return self.exercises[exercise_id].model_copy(deep=True)

    def next_exercise_id(self) -> str:
        return f"exercise-{next(self._exercise_counter)}"

    def append_question_activity(
        self,
        learner_id: str,
        theme_id: ThemeId,
        node_id: str | None,
        question: str,
    ) -> None:
        profile = self.get_profile(learner_id, theme_id)
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="question_asked",
            title="提出学习问题",
            description=f"问题摘要：{question[:40]}",
            node_id=node_id,
        )
        self.save_profile(profile)

    def update_mastery(
        self,
        learner_id: str,
        theme_id: ThemeId,
        node_id: str,
        progress: MasteryProgress,
    ) -> MasteryProgress:
        profile = self.get_profile(learner_id, theme_id)
        profile.mastery_map[node_id] = progress
        profile.recent_activity = append_activity(
            profile.recent_activity,
            activity_type="exercise_submitted",
            title="提交练习",
            description=f"{NODE_BY_ID[node_id].title} 的掌握度已更新到 {int(progress.mastery_score * 100)}%。",
            node_id=node_id,
        )
        self.save_profile(profile)
        return progress

    def add_content(self, request: ContentUploadRequest, tag_result: list[str]) -> IngestionJob:
        job_id = f"ingestion-{next(self._ingestion_counter)}"
        job = IngestionJob(
            job_id=job_id,
            theme_id=request.theme_id,
            source_type=request.source_type,
            tag_result=tag_result,
            status="completed",
        )
        self.ingestion_jobs[job_id] = job

        raw_content = (request.content or "").strip()
        chunks = [chunk.strip() for chunk in raw_content.split("\n\n") if chunk.strip()] or [raw_content]

        for chunk in chunks[:3]:
            resource_id = f"res-upload-{next(self._resource_counter)}"
            resource = ResourceChunk(
                id=resource_id,
                title=request.title or "未命名资料",
                url=request.url or f"https://uploaded.local/{resource_id}",
                type="note" if request.source_type != "link" else "article",
                estimated_minutes=8,
                content=chunk,
                tags=tag_result or [THEME_BY_ID[request.theme_id].node_ids[0]],
            )
            self._store_resource(resource)

        return job

    def _store_resource(self, resource: ResourceChunk) -> None:
        self.resources[resource.id] = resource.model_copy(deep=True)
        self.resource_embeddings[resource.id] = self.embedding_model.embed_query(self._resource_embedding_text(resource))

    @staticmethod
    def _resource_embedding_text(resource: ResourceChunk) -> str:
        tag_text = " ".join(
            f"{NODE_BY_ID[tag].title} {NODE_BY_ID[tag].summary}" for tag in resource.tags if tag in NODE_BY_ID
        )
        return "\n".join(part for part in [resource.title, tag_text, resource.content] if part)
