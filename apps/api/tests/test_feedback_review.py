from __future__ import annotations

from datetime import datetime

from app.data.repository import InMemoryRepository
from app.graphs.workflows import WorkflowEngine
from app.models import ExercisePack, ExerciseQuestion


class FakeTeachingModel:
    def __init__(self) -> None:
        self.review_called = False
        self.assess_called = False

    def recommendation_reason(self, node, mastery_score, resource):
        return "推荐理由"

    def generate_questions(self, node, difficulty):
        return []

    def reference_answers(self, node, difficulty):
        return []

    def assess_submission(self, exercise, answers):
        self.assess_called = True
        self.assess_args = {
            "exercise_id": exercise.id,
            "answers": answers,
        }
        return 0.78, "proficient"

    def review_submission(self, exercise, answers, average_score, score_band):
        self.review_called = True
        self.review_args = {
            "exercise_id": exercise.id,
            "average_score": average_score,
            "score_band": score_band,
        }
        return ["这是模型生成的优点"], ["这是模型生成的改进建议"]

    def rubric(self, node):
        return ["是否说明核心定义"]

    def tutor_answer(self, question, node, docs, confidence, mastery_context=""):
        return "答疑内容", [], "下一步"


def test_submit_exercise_uses_teaching_model_review():
    repository = InMemoryRepository()
    teaching_model = FakeTeachingModel()
    engine = WorkflowEngine(repository, teaching_model=teaching_model)

    exercise = ExercisePack(
        id="exercise-test-review",
        learner_id="demo-learner",
        theme_id="python_foundations",
        node="loops",
        node_title="循环",
        difficulty="easy",
        questions=[
            ExerciseQuestion(id="q1", type="multiple_choice", prompt="什么情况下适合使用循环？", hint=""),
            ExerciseQuestion(id="q2", type="code_reading", prompt="解释一段 for 循环代码。", hint=""),
            ExerciseQuestion(id="q3", type="short_answer", prompt="总结循环的作用。", hint=""),
        ],
        hints=[],
        rubric=["是否解释了循环如何重复执行逻辑"],
        reference_answers=[
            "循环适合重复执行一段逻辑。",
            "代码阅读时要说明每次迭代如何更新状态。",
            "循环的核心是重复与状态变化。",
        ],
        generated_at=datetime.utcnow(),
    )
    repository.add_exercise(exercise)

    feedback = engine.submit_exercise(
        exercise.id,
        "demo-learner",
        "python_foundations",
        {
            "q1": "循环适合重复执行同类步骤。",
            "q2": "for 循环会逐次取值并更新变量。",
            "q3": "循环能减少重复代码。",
        },
    )

    assert teaching_model.review_called is True
    assert teaching_model.assess_called is True
    assert teaching_model.assess_args["exercise_id"] == exercise.id
    assert teaching_model.review_args["exercise_id"] == exercise.id
    assert teaching_model.review_args["average_score"] == 0.78
    assert teaching_model.review_args["score_band"] == "proficient"
    assert feedback.strengths == ["这是模型生成的优点"]
    assert feedback.mistakes == ["这是模型生成的改进建议"]
