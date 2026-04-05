from app.models import MasteryProgress
from app.services.mastery import derive_mastery_status, prerequisites_met, update_mastery_after_submission


def test_prerequisites_met_requires_threshold():
    mastery_map = {
        "variables": MasteryProgress(
            node_id="variables",
            title="变量",
            mastery_score=0.8,
            confidence=0.8,
            status="mastered",
        ),
        "conditionals": MasteryProgress(
            node_id="conditionals",
            title="条件",
            mastery_score=0.6,
            confidence=0.7,
            status="ready",
        ),
        "loops": MasteryProgress(
            node_id="loops",
            title="循环",
            mastery_score=0.2,
            confidence=0.3,
            status="learning",
        ),
    }
    assert prerequisites_met("python_foundations", mastery_map, "loops") is True


def test_derive_mastery_status_changes_by_score():
    assert derive_mastery_status(0.8, True) == "mastered"
    assert derive_mastery_status(0.4, True) == "ready"
    assert derive_mastery_status(0.1, True) == "learning"
    assert derive_mastery_status(0.1, False) == "locked"


def test_update_mastery_after_submission_boosts_score_and_confidence():
    progress = MasteryProgress(
        node_id="loops",
        title="循环",
        mastery_score=0.3,
        confidence=0.4,
        status="learning",
    )
    updated = update_mastery_after_submission(progress, 0.9)
    assert updated.mastery_score > progress.mastery_score
    assert updated.confidence > progress.confidence


def test_update_mastery_after_submission_partially_correct_answer_still_moves_forward():
    progress = MasteryProgress(
        node_id="loops",
        title="循环",
        mastery_score=0.42,
        confidence=0.5,
        status="learning",
    )

    updated = update_mastery_after_submission(progress, 0.5)

    assert updated.mastery_score > progress.mastery_score
