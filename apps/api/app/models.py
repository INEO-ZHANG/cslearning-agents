from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator


ThemeId = Literal["python_foundations", "data_structures", "algorithms"]
KnowledgeNodeId = str
ResourceType = Literal["article", "video", "interactive", "note"]
SourceType = Literal["pdf", "markdown", "link"]
DifficultyLevel = Literal["easy", "medium", "hard"]
ExerciseQuestionType = Literal["multiple_choice", "code_reading", "short_answer"]
ActivityType = Literal[
    "resource_completed",
    "exercise_generated",
    "exercise_submitted",
    "question_asked",
    "recommendation_generated",
]

DEFAULT_THEME_ID: ThemeId = "python_foundations"


class LearningTheme(BaseModel):
    id: ThemeId
    title: str
    description: str
    goals: list[str]
    node_ids: list[KnowledgeNodeId]


class KnowledgeNode(BaseModel):
    id: KnowledgeNodeId
    theme_id: ThemeId
    title: str
    summary: str
    prerequisites: list[KnowledgeNodeId]
    keywords: list[str] = Field(default_factory=list)


class MasteryProgress(BaseModel):
    node_id: KnowledgeNodeId
    title: str
    mastery_score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    last_activity_at: datetime | None = None
    status: Literal["locked", "learning", "ready", "mastered"]


class TodayTask(BaseModel):
    id: str
    kind: Literal["review", "practice", "read", "ask"]
    title: str
    target_node_id: KnowledgeNodeId
    estimated_minutes: int
    reason: str


class ActivityEvent(BaseModel):
    id: str
    type: ActivityType
    title: str
    description: str
    node_id: KnowledgeNodeId | None = None
    created_at: datetime


class RoadmapItem(BaseModel):
    node_id: KnowledgeNodeId
    title: str
    prerequisite_titles: list[str]
    status: Literal["locked", "available", "in_progress", "completed"]


class LearnerSnapshot(BaseModel):
    learner_id: str
    theme_id: ThemeId
    theme_title: str
    goals: list[str]
    mastery_map: dict[KnowledgeNodeId, MasteryProgress]
    roadmap: list[RoadmapItem]
    today_tasks: list[TodayTask]
    recent_activity: list[ActivityEvent]


class ResourceChunk(BaseModel):
    id: str
    title: str
    url: str
    type: ResourceType
    estimated_minutes: int
    content: str
    tags: list[KnowledgeNodeId]


class RecommendationItem(BaseModel):
    id: str
    node_id: KnowledgeNodeId
    title: str
    url: str
    type: ResourceType
    reason: str
    estimated_minutes: int


class RecommendationBundle(BaseModel):
    learner_id: str
    theme_id: ThemeId
    target_nodes: list[KnowledgeNodeId]
    items: list[RecommendationItem]
    discovered_resource_count: int = 0
    discovered_resource_titles: list[str] = Field(default_factory=list)
    discovery_message: str = ""
    next_action: str
    generated_at: datetime


class GenerateRecommendationsRequest(BaseModel):
    learner_id: str = "demo-learner"
    theme_id: ThemeId = DEFAULT_THEME_ID


class ExerciseQuestion(BaseModel):
    id: str
    type: ExerciseQuestionType
    prompt: str
    options: list[str] | None = None
    answer: str | None = None
    hint: str


class ExercisePack(BaseModel):
    id: str
    learner_id: str
    theme_id: ThemeId
    node: KnowledgeNodeId
    node_title: str
    difficulty: DifficultyLevel
    questions: list[ExerciseQuestion]
    hints: list[str]
    rubric: list[str]
    reference_answers: list[str]
    generated_at: datetime


class GenerateExerciseRequest(BaseModel):
    learner_id: str = "demo-learner"
    theme_id: ThemeId = DEFAULT_THEME_ID
    target_node_id: KnowledgeNodeId


class ExerciseSubmissionRequest(BaseModel):
    learner_id: str = "demo-learner"
    theme_id: ThemeId = DEFAULT_THEME_ID
    answers: dict[str, str]


class ExerciseFeedback(BaseModel):
    exercise_id: str
    learner_id: str
    theme_id: ThemeId
    score_band: Literal["needs_support", "developing", "proficient"]
    strengths: list[str]
    mistakes: list[str]
    next_resources: list[RecommendationItem]
    updated_mastery: MasteryProgress


class TutorCitation(BaseModel):
    resource_id: str
    title: str
    snippet: str
    url: str


class TutorAnswer(BaseModel):
    learner_id: str
    theme_id: ThemeId
    node_id: KnowledgeNodeId | None = None
    answer: str
    citations: list[TutorCitation]
    confidence: float = Field(ge=0.0, le=1.0)
    suggested_next_step: str


class TutorAskRequest(BaseModel):
    learner_id: str = "demo-learner"
    theme_id: ThemeId = DEFAULT_THEME_ID
    question: str
    node_id: KnowledgeNodeId | None = None


class ContentUploadRequest(BaseModel):
    source_type: SourceType
    theme_id: ThemeId = DEFAULT_THEME_ID
    title: str | None = None
    url: str | None = None
    content: str | None = None

    @model_validator(mode="after")
    def validate_payload(self) -> "ContentUploadRequest":
        if self.source_type == "link" and not self.url:
            raise ValueError("url is required when source_type is 'link'")
        if self.source_type in {"markdown", "pdf"} and not self.content:
            raise ValueError("content is required when source_type is 'markdown' or 'pdf'")
        if self.source_type != "link" and not self.title:
            raise ValueError("title is required when source_type is not 'link'")
        return self


class IngestionJob(BaseModel):
    job_id: str
    theme_id: ThemeId
    source_type: SourceType
    tag_result: list[KnowledgeNodeId]
    status: Literal["queued", "completed"]


class LearnerProfile(BaseModel):
    learner_id: str
    theme_id: ThemeId
    goals: list[str]
    mastery_map: dict[KnowledgeNodeId, MasteryProgress]
    recent_activity: list[ActivityEvent]


LEARNING_THEMES: list[LearningTheme] = [
    LearningTheme(
        id="python_foundations",
        title="Python 基础",
        description="聚焦语法、控制流、函数与常用数据类型，建立扎实的编程基本功。",
        goals=["系统学习 Python 基础", "建立独立写代码与调试的能力"],
        node_ids=["variables", "conditionals", "loops", "functions", "collections", "strings"],
    ),
    LearningTheme(
        id="data_structures",
        title="数据结构",
        description="围绕经典数据结构理解组织方式、操作成本与典型应用场景。",
        goals=["建立常见数据结构直觉", "能根据问题选择合适的数据结构"],
        node_ids=["stack_queue", "linked_list", "trees", "graphs", "heaps"],
    ),
    LearningTheme(
        id="algorithms",
        title="算法思维",
        description="训练递归、复杂度分析、查找与动态规划等问题求解能力。",
        goals=["形成算法分析思维", "能解释常见算法的核心策略与复杂度"],
        node_ids=["recursion", "complexity", "sorting_searching", "binary_search", "dynamic_programming"],
    ),
]


KNOWLEDGE_NODES: list[KnowledgeNode] = [
    KnowledgeNode(
        id="variables",
        theme_id="python_foundations",
        title="变量",
        summary="理解变量、赋值和基本数据类型。",
        prerequisites=[],
        keywords=["变量", "赋值", "数据类型", "int", "float", "bool"],
    ),
    KnowledgeNode(
        id="conditionals",
        theme_id="python_foundations",
        title="条件",
        summary="掌握 if/elif/else 与布尔表达式。",
        prerequisites=["variables"],
        keywords=["条件", "if", "elif", "else", "布尔", "判断"],
    ),
    KnowledgeNode(
        id="loops",
        theme_id="python_foundations",
        title="循环",
        summary="掌握 for、while 和循环控制。",
        prerequisites=["variables", "conditionals"],
        keywords=["循环", "for", "while", "range", "迭代"],
    ),
    KnowledgeNode(
        id="functions",
        theme_id="python_foundations",
        title="函数",
        summary="掌握参数、返回值和函数抽象。",
        prerequisites=["loops"],
        keywords=["函数", "参数", "返回值", "def"],
    ),
    KnowledgeNode(
        id="collections",
        theme_id="python_foundations",
        title="列表/字典",
        summary="熟悉常见集合类型与遍历方式。",
        prerequisites=["loops"],
        keywords=["列表", "字典", "集合", "list", "dict"],
    ),
    KnowledgeNode(
        id="strings",
        theme_id="python_foundations",
        title="字符串",
        summary="掌握字符串处理、切片和格式化。",
        prerequisites=["variables"],
        keywords=["字符串", "切片", "格式化", "f-string"],
    ),
    KnowledgeNode(
        id="stack_queue",
        theme_id="data_structures",
        title="栈/队列",
        summary="理解栈与队列的行为与应用。",
        prerequisites=[],
        keywords=["栈", "队列", "先进先出", "后进先出"],
    ),
    KnowledgeNode(
        id="linked_list",
        theme_id="data_structures",
        title="链表",
        summary="理解链表结构、遍历和插入删除。",
        prerequisites=[],
        keywords=["链表", "节点", "指针", "next"],
    ),
    KnowledgeNode(
        id="trees",
        theme_id="data_structures",
        title="树",
        summary="掌握树的层次结构与遍历。",
        prerequisites=["linked_list"],
        keywords=["树", "二叉树", "遍历", "根节点", "叶子节点"],
    ),
    KnowledgeNode(
        id="graphs",
        theme_id="data_structures",
        title="图",
        summary="理解图的节点、边以及常见遍历思路。",
        prerequisites=["trees"],
        keywords=["图", "节点", "边", "dfs", "bfs", "邻接表"],
    ),
    KnowledgeNode(
        id="heaps",
        theme_id="data_structures",
        title="堆",
        summary="理解堆的有序性质与优先队列应用。",
        prerequisites=["trees"],
        keywords=["堆", "优先队列", "最大堆", "最小堆"],
    ),
    KnowledgeNode(
        id="recursion",
        theme_id="algorithms",
        title="递归",
        summary="理解递归定义、边界条件与问题拆解。",
        prerequisites=[],
        keywords=["递归", "终止条件", "子问题", "调用自身"],
    ),
    KnowledgeNode(
        id="complexity",
        theme_id="algorithms",
        title="复杂度",
        summary="理解时间复杂度与空间复杂度。",
        prerequisites=[],
        keywords=["复杂度", "时间复杂度", "空间复杂度", "big o", "O("],
    ),
    KnowledgeNode(
        id="sorting_searching",
        theme_id="algorithms",
        title="排序/查找",
        summary="理解常见排序与查找算法的思想。",
        prerequisites=["complexity"],
        keywords=["排序", "查找", "冒泡", "插入", "归并", "搜索"],
    ),
    KnowledgeNode(
        id="binary_search",
        theme_id="algorithms",
        title="二分查找",
        summary="掌握有序区间中折半缩小搜索范围的思想。",
        prerequisites=["sorting_searching"],
        keywords=["二分查找", "折半", "有序数组", "left", "right", "mid"],
    ),
    KnowledgeNode(
        id="dynamic_programming",
        theme_id="algorithms",
        title="动态规划",
        summary="理解状态定义、转移方程与重复子问题。",
        prerequisites=["recursion", "complexity"],
        keywords=["动态规划", "dp", "状态转移", "子问题", "记忆化"],
    ),
]


THEME_BY_ID: dict[ThemeId, LearningTheme] = {theme.id: theme for theme in LEARNING_THEMES}
NODE_BY_ID: dict[KnowledgeNodeId, KnowledgeNode] = {node.id: node for node in KNOWLEDGE_NODES}
NODES_BY_THEME: dict[ThemeId, list[KnowledgeNode]] = {
    theme.id: [NODE_BY_ID[node_id] for node_id in theme.node_ids] for theme in LEARNING_THEMES
}
