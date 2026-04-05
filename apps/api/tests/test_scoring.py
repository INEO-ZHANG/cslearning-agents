from app.services.submission_scoring import score_text_answer


def test_score_text_answer_recognizes_partial_chinese_overlap():
    expected = "循环用于重复执行语句，可以使用 for 或 while 控制执行流程。"
    partial_answer = "循环会重复执行语句，常见的写法有 for 和 while。"
    unrelated_answer = "函数用于封装逻辑和返回结果。"

    partial_score = score_text_answer(partial_answer, expected)
    unrelated_score = score_text_answer(unrelated_answer, expected)

    assert partial_score > unrelated_score
    assert partial_score >= 0.45
