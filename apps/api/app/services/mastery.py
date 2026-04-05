from __future__ import annotations

from datetime import datetime

from app.models import (
    DEFAULT_THEME_ID,
    NODES_BY_THEME,
    NODE_BY_ID,
    ActivityEvent,
    KnowledgeNodeId,
    MasteryProgress,
    RoadmapItem,
    ThemeId,
    TodayTask,
)


def _theme_nodes(theme_id: ThemeId):
    return NODES_BY_THEME.get(theme_id, NODES_BY_THEME[DEFAULT_THEME_ID])


def prerequisites_met(theme_id: ThemeId, mastery_map: dict[KnowledgeNodeId, MasteryProgress], node_id: str) -> bool:
    node = NODE_BY_ID[node_id]
    return all(
        mastery_map.get(prerequisite) and mastery_map[prerequisite].mastery_score >= 0.55
        for prerequisite in node.prerequisites
    )


def derive_mastery_status(mastery_score: float, prereqs_met: bool) -> str:
    if mastery_score >= 0.75:
        return "mastered"
    if prereqs_met and mastery_score >= 0.35:
        return "ready"
    if prereqs_met:
        return "learning"
    return "locked"


def roadmap_status(mastery_score: float, prereqs_met: bool) -> str:
    if mastery_score >= 0.75:
        return "completed"
    if prereqs_met and mastery_score > 0.15:
        return "in_progress"
    if prereqs_met:
        return "available"
    return "locked"


def normalize_mastery_map(
    theme_id: ThemeId,
    mastery_map: dict[KnowledgeNodeId, MasteryProgress],
) -> dict[KnowledgeNodeId, MasteryProgress]:
    normalized: dict[KnowledgeNodeId, MasteryProgress] = {}
    for node in _theme_nodes(theme_id):
        progress = mastery_map[node.id]
        prereqs_met = prerequisites_met(theme_id, mastery_map, node.id)
        normalized[node.id] = progress.model_copy(
            update={
                "title": node.title,
                "status": derive_mastery_status(progress.mastery_score, prereqs_met),
            }
        )
    return normalized


def build_roadmap(theme_id: ThemeId, mastery_map: dict[KnowledgeNodeId, MasteryProgress]) -> list[RoadmapItem]:
    roadmap: list[RoadmapItem] = []
    for node in _theme_nodes(theme_id):
        prereqs_met = prerequisites_met(theme_id, mastery_map, node.id)
        roadmap.append(
            RoadmapItem(
                node_id=node.id,
                title=node.title,
                prerequisite_titles=[NODE_BY_ID[prerequisite].title for prerequisite in node.prerequisites],
                status=roadmap_status(mastery_map[node.id].mastery_score, prereqs_met),
            )
        )
    return roadmap


def build_today_tasks(theme_id: ThemeId, mastery_map: dict[KnowledgeNodeId, MasteryProgress]) -> list[TodayTask]:
    candidates = [
        progress
        for progress in mastery_map.values()
        if progress.status in {"learning", "ready"} and progress.mastery_score < 0.75
    ]
    candidates.sort(key=lambda progress: (progress.mastery_score, -progress.confidence))
    tasks: list[TodayTask] = []
    task_kinds = ["read", "practice", "ask"]
    for index, progress in enumerate(candidates[:3]):
        task_kind = task_kinds[index % len(task_kinds)]
        tasks.append(
            TodayTask(
                id=f"task-{theme_id}-{progress.node_id}",
                kind=task_kind,
                title=f"巩固 {progress.title}",
                target_node_id=progress.node_id,
                estimated_minutes=15 + index * 10,
                reason=f"{progress.title} 当前掌握度为 {int(progress.mastery_score * 100)}%，适合继续推进。",
            )
        )
    return tasks


def append_activity(
    activities: list[ActivityEvent],
    *,
    activity_type: str,
    title: str,
    description: str,
    node_id: str | None = None,
) -> list[ActivityEvent]:
    event = ActivityEvent(
        id=f"evt-{len(activities) + 1}",
        type=activity_type,
        title=title,
        description=description,
        node_id=node_id,
        created_at=datetime.utcnow(),
    )
    return [event, *activities][:8]


def update_mastery_after_submission(progress: MasteryProgress, score: float) -> MasteryProgress:
    if score >= progress.mastery_score:
        blended_score = progress.mastery_score * 0.72 + score * 0.28
    else:
        blended_score = progress.mastery_score * 0.9 + score * 0.1

    if score >= 0.75:
        blended_score = max(blended_score, progress.mastery_score + 0.05)
    elif score >= 0.45:
        blended_score = max(blended_score, progress.mastery_score + 0.03)
    elif score >= 0.3:
        blended_score = max(blended_score, progress.mastery_score + 0.01)

    boosted_score = min(1.0, round(blended_score, 2))
    boosted_confidence = min(1.0, round(progress.confidence * 0.6 + 0.4, 2))
    return progress.model_copy(
        update={
            "mastery_score": boosted_score,
            "confidence": boosted_confidence,
            "last_activity_at": datetime.utcnow(),
        }
    )
