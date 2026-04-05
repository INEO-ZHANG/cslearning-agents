from __future__ import annotations

import json
import re
from textwrap import dedent
from typing import Callable, Literal, Protocol, TypeVar

from pydantic import BaseModel, Field

from app.models import DifficultyLevel, ExercisePack, ExerciseQuestion, KnowledgeNode, ResourceChunk, TutorCitation
from app.services.submission_scoring import ScoreBand, fallback_submission_assessment
from app.settings import Settings


class TeachingModel(Protocol):
    def recommendation_reason(self, node: KnowledgeNode, mastery_score: float, resource: ResourceChunk) -> str: ...

    def generate_questions(self, node: KnowledgeNode, difficulty: DifficultyLevel) -> list[ExerciseQuestion]: ...

    def reference_answers(self, node: KnowledgeNode, difficulty: DifficultyLevel) -> list[str]: ...

    def assess_submission(self, exercise: ExercisePack, answers: dict[str, str]) -> tuple[float, ScoreBand]: ...

    def review_submission(
        self,
        exercise: ExercisePack,
        answers: dict[str, str],
        average_score: float,
        score_band: str,
    ) -> tuple[list[str], list[str]]: ...

    def rubric(self, node: KnowledgeNode) -> list[str]: ...

    def tutor_answer(
        self,
        question: str,
        node: KnowledgeNode | None,
        docs: list[ResourceChunk],
        confidence: float,
        mastery_context: str = "",
    ) -> tuple[str, list[TutorCitation], str]: ...


class MockTeachingModel:
    """Deterministic teaching model so the MVP runs without external API keys."""

    def recommendation_reason(self, node: KnowledgeNode, mastery_score: float, resource: ResourceChunk) -> str:
        return (
            f"你在“{node.title}”上的掌握度约为 {int(mastery_score * 100)}%，"
            f"这份{self._resource_type_label(resource.type)}能帮助你快速补齐 {node.summary}"
        )

    def generate_questions(self, node: KnowledgeNode, difficulty: DifficultyLevel) -> list[ExerciseQuestion]:
        multiple_choice_prompt = f"下面哪种描述最能体现“{node.title}”在编程学习中的核心作用？"
        code_prompt = (
            f"阅读一个与“{node.title}”相关的最小示例，结合“输入 -> 关键步骤 -> 输出/结果”"
            f"说明它为什么符合“{node.summary}”。"
        )
        short_prompt = (
            f"用自己的话总结“{node.title}”的核心概念，并给出一个适合"
            f"{self._difficulty_label(difficulty)}学习者的例子。"
        )
        return [
            ExerciseQuestion(
                id=f"{node.id}-mcq",
                type="multiple_choice",
                prompt=multiple_choice_prompt,
                options=[
                    f"帮助我们理解并运用“{node.title}”来解决问题",
                    "只关注页面样式而不关心逻辑",
                    "完全避免程序中的状态和控制过程",
                    "只背术语，不需要例子和执行过程",
                ],
                hint=f"先回忆 {node.title} 解决的典型问题，再选最贴近场景的描述。",
            ),
            ExerciseQuestion(
                id=f"{node.id}-code",
                type="code_reading",
                prompt=code_prompt,
                hint="按“输入 -> 执行步骤 -> 输出”三段来解释。",
            ),
            ExerciseQuestion(
                id=f"{node.id}-short",
                type="short_answer",
                prompt=short_prompt,
                hint="尽量用一个贴近生活或数据处理的小例子来说明。",
            ),
        ]

    def reference_answers(self, node: KnowledgeNode, difficulty: DifficultyLevel) -> list[str]:
        return [
            f"{node.title} 的典型作用是把问题变成清晰、可执行的程序步骤。",
            f"代码阅读题要说明语句按顺序执行，并联系 {node.title} 的关键语义解释输出。",
            f"合格答案应先定义 {node.title}，再给出一个 {self._difficulty_label(difficulty)} 难度的例子，说明它为什么有用。",
        ]

    def assess_submission(self, exercise: ExercisePack, answers: dict[str, str]) -> tuple[float, ScoreBand]:
        return fallback_submission_assessment(exercise, answers)

    def review_submission(
        self,
        exercise: ExercisePack,
        answers: dict[str, str],
        average_score: float,
        score_band: str,
    ) -> tuple[list[str], list[str]]:
        answered_count = sum(1 for answer in answers.values() if answer.strip())
        score_percent = int(average_score * 100)
        strengths: list[str] = []
        mistakes: list[str] = []

        if answered_count >= 2:
            strengths.append(f"你已经愿意完整作答，大部分题目都有自己的表达，这对巩固“{exercise.node_title}”很重要。")
        if average_score >= 0.65:
            strengths.append(f"你对“{exercise.node_title}”的关键概念已经有比较稳定的理解，当前综合表现约为 {score_percent}%。")
        elif average_score >= 0.3:
            strengths.append(f"你已经抓到“{exercise.node_title}”的一部分核心思路，说明基础方向是对的。")

        if average_score < 0.5:
            mistakes.append("你的答案已经有方向了，下一步可以把“概念定义”和“执行过程”再说得更具体一点。")
        if any(len(answer.strip()) < 8 for answer in answers.values()):
            mistakes.append("有些回答还比较简短，补上一个最小示例或一段逐步推导，效果会更好。")
        if score_band == "needs_support":
            mistakes.append(f"建议先回到“{exercise.node_title}”的定义和最小例子，再带着这次思路重做一遍，会更容易进步。")

        return (
            strengths or ["你已经开始用自己的语言解释概念了。"],
            mistakes or ["继续尝试给出更贴近实际输入的例子。"],
        )

    def rubric(self, node: KnowledgeNode) -> list[str]:
        return [
            f"能否准确说出 {node.title} 的核心定义",
            "能否解释代码执行过程而不是只给结论",
            "能否给出贴切、可运行或可验证的例子",
        ]

    def tutor_answer(
        self,
        question: str,
        node: KnowledgeNode | None,
        docs: list[ResourceChunk],
        confidence: float,
        mastery_context: str = "",
    ) -> tuple[str, list[TutorCitation], str]:
        citations = [
            TutorCitation(
                resource_id=doc.id,
                title=doc.title,
                snippet=doc.content[:120].strip(),
                url=doc.url,
            )
            for doc in docs[:3]
        ]
        if confidence < 0.45 or not docs:
            answer = dedent(
                """
                这个问题我可以先给你一个保守解释：先回到相关知识点的定义、语法和最小示例，
                再用一个很小的输入手动模拟程序执行过程。这样能比直接记答案更稳。
                """
            ).strip()
            next_step = "先阅读系统推荐资源，再回到问答页继续追问具体例子。"
            return answer, citations, next_step

        node_title = node.title if node else "当前主题"
        source_titles = "、".join(doc.title for doc in docs[:2])
        answer = dedent(
            f"""
            你可以把这个问题放到“{node_title}”的语境里理解：
            先抓住定义，再看代码如何一步步执行，最后确认输出或结果为什么会出现。

            结合资料《{source_titles}》，最稳的思路是：
            1. 先找输入和初始状态。
            2. 再看关键语句如何改变状态。
            3. 最后用一句话总结这段逻辑解决了什么问题。

            针对你的问题“{question.strip()}”，建议你先自己复述一次执行过程，然后对照引用资料检查有没有遗漏。
            """
        ).strip()
        next_step = "继续生成一道相关练习题，把解释转成自己的答案。"
        return answer, citations, next_step

    @staticmethod
    def _resource_type_label(resource_type: str) -> str:
        return {
            "article": "文章",
            "video": "视频",
            "interactive": "交互练习",
            "note": "笔记",
        }.get(resource_type, "资料")

    @staticmethod
    def _difficulty_label(difficulty: DifficultyLevel) -> str:
        return {"easy": "入门", "medium": "进阶", "hard": "挑战"}[difficulty]


class _GeneratedQuestion(BaseModel):
    id: str
    type: Literal["multiple_choice", "code_reading", "short_answer"]
    prompt: str
    options: list[str] | None = None
    hint: str


class _GeneratedQuestionSet(BaseModel):
    questions: list[_GeneratedQuestion] = Field(min_length=3, max_length=3)


class _ReferenceAnswerSet(BaseModel):
    answers: list[str] = Field(min_length=3, max_length=3)


class _TutorDraft(BaseModel):
    answer: str
    suggested_next_step: str


class _ExerciseReview(BaseModel):
    strengths: list[str] = Field(min_length=1, max_length=4)
    mistakes: list[str] = Field(min_length=1, max_length=4)


class _SubmissionAssessment(BaseModel):
    average_score: float = Field(ge=0.0, le=1.0)
    score_band: Literal["needs_support", "developing", "proficient"]


ParsedModel = TypeVar("ParsedModel", bound=BaseModel)


class OpenAITeachingModel:
    """Teaching model backed by the official OpenAI Python SDK."""

    def __init__(self, settings: Settings) -> None:
        try:
            from openai import OpenAI
        except ImportError as error:
            raise RuntimeError("OpenAI SDK is not installed. Run `pip install -e .` in apps/api first.") from error

        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured.")

        self.client = OpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            timeout=settings.openai_timeout_seconds,
        )
        self.model = settings.openai_model
        self.max_output_tokens = settings.openai_max_output_tokens
        self._fallback = MockTeachingModel()

    def recommendation_reason(self, node: KnowledgeNode, mastery_score: float, resource: ResourceChunk) -> str:
        prompt = dedent(
            f"""
            学习者正在学习“{node.title}”。
            当前掌握度：{int(mastery_score * 100)}%
            知识点摘要：{node.summary}
            资源标题：{resource.title}
            资源类型：{self._fallback._resource_type_label(resource.type)}
            资源时长：{resource.estimated_minutes} 分钟
            资源内容摘要：{resource.content}

            请生成 1-2 句中文推荐理由，语气像学习伙伴，说明为什么现在适合学这份资源。
            不要使用 Markdown，不要分点。
            """
        ).strip()
        return self._text_response(
            system_prompt="你是一名中文计算机科学学习教练，擅长根据学习进度解释为什么某份资源值得现在学习。",
            user_prompt=prompt,
            fallback=lambda: self._fallback.recommendation_reason(node, mastery_score, resource),
        )

    def generate_questions(self, node: KnowledgeNode, difficulty: DifficultyLevel) -> list[ExerciseQuestion]:
        prompt = dedent(
            f"""
            请围绕“{node.title}”为中文学习者生成一组练习题。
            知识点摘要：{node.summary}
            难度：{self._fallback._difficulty_label(difficulty)}

            输出要求：
            1. 一共 3 题。
            2. 按顺序输出 1 道 multiple_choice、1 道 code_reading、1 道 short_answer。
            3. 每题都要贴近 Python 或数据结构学习场景。
            4. hint 要简洁，帮助学习者思考但不要直接给答案。
            5. multiple_choice 必须提供 4 个选项，且只有 1 个最合适。
            """
        ).strip()
        parsed = self._structured_response(
            output_model=_GeneratedQuestionSet,
            system_prompt="你是一名中文编程教师，擅长为自学者生成清晰、可执行的练习题。",
            user_prompt=prompt,
            fallback=lambda: self._fallback.generate_questions(node, difficulty),
        )
        if isinstance(parsed, list):
            return parsed

        required_types = ["multiple_choice", "code_reading", "short_answer"]
        question_map = {question.type: question for question in parsed.questions}
        if any(question_type not in question_map for question_type in required_types):
            return self._fallback.generate_questions(node, difficulty)

        questions: list[ExerciseQuestion] = []
        for question_type in required_types:
            question = question_map[question_type]
            questions.append(
                ExerciseQuestion(
                    id=question.id or f"{node.id}-{question_type}",
                    type=question.type,
                    prompt=question.prompt,
                    options=question.options if question.type == "multiple_choice" else None,
                    hint=question.hint,
                )
            )
        return questions

    def reference_answers(self, node: KnowledgeNode, difficulty: DifficultyLevel) -> list[str]:
        prompt = dedent(
            f"""
            练习主题：{node.title}
            难度：{self._fallback._difficulty_label(difficulty)}
            请输出 3 条中文参考答案或评分参考，分别对应：
            1. 选择题的判断依据
            2. 代码阅读题的解释思路
            3. 简答题的合格答案结构

            每条控制在 1-3 句，适合给自学者复盘。
            """
        ).strip()
        parsed = self._structured_response(
            output_model=_ReferenceAnswerSet,
            system_prompt="你是一名中文编程教师，请给出简洁、可靠、可教学的参考答案。",
            user_prompt=prompt,
            fallback=lambda: self._fallback.reference_answers(node, difficulty),
        )
        if isinstance(parsed, list):
            return parsed
        return parsed.answers

    def assess_submission(self, exercise: ExercisePack, answers: dict[str, str]) -> tuple[float, ScoreBand]:
        question_blocks = self._build_submission_question_blocks(exercise, answers)
        prompt = dedent(
            f"""
            你需要为一位中文编程学习者评估本次练习表现。
            练习主题：{exercise.node_title}
            练习难度：{self._fallback._difficulty_label(exercise.difficulty)}
            评分标准：{"；".join(exercise.rubric)}

            题目与答案：
            {chr(10).join(question_blocks)}

            请输出 JSON，并严格包含：
            - average_score：0 到 1 之间的小数，表示本次整体掌握度表现
            - score_band：needs_support / developing / proficient 之一

            评分要求：
            - 评价风格偏宽松，优先看核心理解是否到位，不要因为措辞不标准就大幅扣分
            - 如果学员方向正确、解释到关键点、能举出部分例子，应至少给 developing 附近的分数
            - 只有在明显答非所问、缺少关键概念或几乎未作答时，才给 needs_support 的低分
            - proficient 适用于概念、过程和例子都比较完整的答案
            - average_score 与 score_band 要一致
            """
        ).strip()
        parsed = self._structured_response(
            output_model=_SubmissionAssessment,
            system_prompt=(
                "你是一名中文编程导师，负责给练习提交做宽松但可靠的评分。"
                "你要优先识别学习者已经掌握的部分，避免机械地按措辞相似度打低分。"
            ),
            user_prompt=prompt,
            fallback=lambda: self._fallback.assess_submission(exercise, answers),
        )
        if isinstance(parsed, tuple):
            return parsed
        return round(parsed.average_score, 2), parsed.score_band

    def review_submission(
        self,
        exercise: ExercisePack,
        answers: dict[str, str],
        average_score: float,
        score_band: str,
    ) -> tuple[list[str], list[str]]:
        question_blocks = self._build_submission_question_blocks(exercise, answers)

        prompt = dedent(
            f"""
            你需要给一位中文编程学习者做练习点评。
            练习主题：{exercise.node_title}
            练习难度：{self._fallback._difficulty_label(exercise.difficulty)}
            当前综合得分：{int(average_score * 100)}%
            当前评级：{score_band}
            评分标准：{"；".join(exercise.rubric)}

            题目与答案：
            {chr(10).join(question_blocks)}

            请输出 JSON，对学员做具体、可执行的点评：
            - 评价风格要偏宽松和成长导向，学员只要部分答对、方向正确、愿意作答，都应该优先肯定
            - 不要因为表述不完整就把学员说得很差，避免使用“错误很多”“基础很差”这类打击性措辞
            - strengths：1 到 3 条，优先指出已经做对或接近做对的地方，必须结合本次作答内容
            - mistakes：1 到 2 条，只指出最值得补强的点，并给出下一次作答时可操作的建议
            不要输出 Markdown，不要复述题目全文。
            """
        ).strip()
        parsed = self._structured_response(
            output_model=_ExerciseReview,
            system_prompt=(
                "你是一名中文编程导师，批改风格耐心、宽松、鼓励式。"
                "请把部分正确视为积极进展，优先肯定已有理解，再指出最少且最关键的改进点。"
            ),
            user_prompt=prompt,
            fallback=lambda: self._fallback.review_submission(exercise, answers, average_score, score_band),
        )
        if isinstance(parsed, tuple):
            return parsed
        return parsed.strengths, parsed.mistakes

    def rubric(self, node: KnowledgeNode) -> list[str]:
        return self._fallback.rubric(node)

    def tutor_answer(
        self,
        question: str,
        node: KnowledgeNode | None,
        docs: list[ResourceChunk],
        confidence: float,
        mastery_context: str = "",
    ) -> tuple[str, list[TutorCitation], str]:
        citations = [
            TutorCitation(
                resource_id=doc.id,
                title=doc.title,
                snippet=doc.content[:120].strip(),
                url=doc.url,
            )
            for doc in docs[:3]
        ]

        if confidence < 0.45 or not docs:
            return self._fallback.tutor_answer(question, node, docs, confidence)

        node_title = node.title if node else "当前主题"
        context = "\n\n".join(
            f"资料标题：{doc.title}\n资料链接：{doc.url}\n资料摘要：{doc.content}" for doc in docs[:3]
        )
        learner_mastery = mastery_context.strip() or "暂无学习者掌握度信息。"
        prompt = dedent(
            f"""
            学习者问题：{question}
            关联知识点：{node_title}
            学习者掌握度画像：
            {learner_mastery}

            可用资料：
            {context}

            请输出中文教学回答，要求：
            1. 只基于给定资料和常见基础编程知识回答，不要编造未给出的专有事实。
            2. 先解释概念，再给学习步骤。
            3. 回答适合自学者，语气鼓励但不要空泛；如果学习者的问题只部分准确，也先顺着已有理解往前讲，不要上来就否定。
            4. suggested_next_step 必须是一个新的、可执行的下一步动作，不能复述 answer 的内容。
            5. suggested_next_step 控制在 12 到 28 个字，最好以“先/去/试着/接下来”开头。
            6. 请结合学习者当前掌握度调整讲解深浅：如果当前知识点掌握度较低，多用最小示例、分步骤解释；如果掌握度较高，可补充抽象理解与常见误区。
            """
        ).strip()
        parsed = self._structured_response(
            output_model=_TutorDraft,
            system_prompt=(
                "你是一名中文计算机科学导师，回答时要 grounded、清晰、友好。"
                "面对初学者时要优先放大正确部分，少做生硬纠错。"
            ),
            user_prompt=prompt,
            fallback=lambda: self._fallback.tutor_answer(question, node, docs, confidence),
        )
        if isinstance(parsed, tuple):
            return parsed
        return parsed.answer, citations, parsed.suggested_next_step

    def _text_response(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        fallback: Callable[[], str],
    ) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=self.max_output_tokens,
                temperature=0.4,
            )
            text = self._extract_message_text(response.choices[0].message.content).strip()
            return text or fallback()
        except Exception:
            return fallback()

    def _structured_response(
        self,
        *,
        output_model: type[ParsedModel],
        system_prompt: str,
        user_prompt: str,
        fallback: Callable[[], object],
    ) -> ParsedModel | object:
        try:
            schema = json.dumps(output_model.model_json_schema(), ensure_ascii=False)
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": (
                            f"{user_prompt}\n\n"
                            "请只返回一个 JSON 对象，不要使用 Markdown 代码块。"
                            f"\nJSON Schema:\n{schema}"
                        ),
                    },
                ],
                max_tokens=self.max_output_tokens,
                temperature=0.2,
            )
            text = self._extract_message_text(response.choices[0].message.content)
            payload = self._extract_json_payload(text)
            return output_model.model_validate(payload)
        except Exception:
            return fallback()

    @staticmethod
    def _build_submission_question_blocks(exercise: ExercisePack, answers: dict[str, str]) -> list[str]:
        question_blocks = []
        for question, reference_answer in zip(exercise.questions, exercise.reference_answers, strict=True):
            question_blocks.append(
                dedent(
                    f"""
                    题目类型：{question.type}
                    题目：{question.prompt}
                    学员答案：{answers.get(question.id, '').strip() or '未作答'}
                    参考答案：{reference_answer}
                    """
                ).strip()
            )
        return question_blocks

    @staticmethod
    def _extract_message_text(content: object) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts: list[str] = []
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(str(item.get("text", "")))
                else:
                    text = getattr(item, "text", None)
                    if text:
                        parts.append(str(text))
            return "\n".join(parts)
        return str(content or "")

    @staticmethod
    def _extract_json_payload(text: str) -> dict[str, object]:
        cleaned = text.strip()
        fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
        if fenced:
            cleaned = fenced.group(1)
        else:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start : end + 1]
        return json.loads(cleaned)


def build_teaching_model(settings: Settings) -> TeachingModel:
    if settings.openai_api_key:
        return OpenAITeachingModel(settings)
    return MockTeachingModel()
