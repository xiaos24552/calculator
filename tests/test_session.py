"""会话层单元测试：算式编辑规则、求值、历史记录。"""

import unittest
from fractions import Fraction

from calc_core import CalculatorSession, HistoryEntry


def session_with(expression: str, caret: int | None = None) -> CalculatorSession:
    """构造一个已输入指定算式的会话，光标默认在末尾。"""
    session = CalculatorSession()
    session.insert(expression)
    session.sync(session.expression, len(session.expression) if caret is None else caret)
    return session


class InsertTests(unittest.TestCase):
    def test_typing_builds_expression(self):
        session = CalculatorSession()
        for char in "12+34":
            session.insert(char)
        self.assertEqual(session.expression, "12+34")
        self.assertEqual(session.caret, 5)

    def test_insert_at_caret(self):
        session = session_with("1+2", caret=1)
        session.insert("9")
        self.assertEqual(session.expression, "19+2")
        self.assertEqual(session.caret, 2)

    def test_insert_replaces_selection(self):
        session = session_with("12+34")
        session.sync("12+34", 1, (1, 3))
        session.insert("×")
        self.assertEqual(session.expression, "1×34")

    def test_paste_is_sanitized(self):
        session = CalculatorSession()
        session.insert("1 + 2 * 3")
        self.assertEqual(session.expression, "1+2×3")
        session = CalculatorSession()
        session.insert("12a+3")
        self.assertEqual(session.expression, "12+3")

    def test_operator_replacement(self):
        session = session_with("5×")
        session.insert("+")
        self.assertEqual(session.expression, "5+")
        session = session_with("5+")
        session.insert("−")
        self.assertEqual(session.expression, "5−")
        session = session_with("5−")
        session.insert("−")
        self.assertEqual(session.expression, "5−")
        session = session_with("5×")
        session.insert("−")
        self.assertEqual(session.expression, "5×−")

    def test_operator_not_allowed_at_start(self):
        session = CalculatorSession()
        session.insert("×")
        self.assertEqual(session.expression, "")
        session.insert("−")
        self.assertEqual(session.expression, "−")
        session = session_with("(")
        session.insert("×")
        self.assertEqual(session.expression, "(")
        session.insert("−")
        self.assertEqual(session.expression, "(−")

    def test_decimal_point_rules(self):
        session = CalculatorSession()
        session.insert(".")
        self.assertEqual(session.expression, "0.")
        session = session_with("1.5")
        session.insert(".")
        self.assertEqual(session.expression, "1.5")
        session = session_with("12")
        session.insert(".")
        self.assertEqual(session.expression, "12.")

    def test_implicit_multiplication(self):
        session = session_with("2")
        session.insert("(")
        self.assertEqual(session.expression, "2×(")
        session = session_with("(1+2)")
        session.insert("5")
        self.assertEqual(session.expression, "(1+2)×5")

    def test_closing_parenthesis_guard(self):
        session = session_with("1+2")
        session.insert(")")
        self.assertEqual(session.expression, "1+2")
        session = session_with("(1+2")
        session.insert(")")
        self.assertEqual(session.expression, "(1+2)")
        session = session_with("(1+")
        session.insert(")")
        self.assertEqual(session.expression, "(1+")

    def test_length_limits(self):
        session = CalculatorSession()
        session.insert("1" * 60)  # 粘贴超长数字：只保留前 40 位
        self.assertEqual(session.expression, "1" * 40)
        session = CalculatorSession()
        for _ in range(60):
            session.insert("7")  # 逐键输入：第 41 位起被忽略
        self.assertEqual(session.expression, "7" * 40)
        session = CalculatorSession()
        session.insert("1+" * 400)
        self.assertLessEqual(len(session.expression), 500)


class EditTests(unittest.TestCase):
    def test_backspace(self):
        session = session_with("12+3")
        session.backspace()
        self.assertEqual(session.expression, "12+")
        session = session_with("12+3", caret=0)
        session.backspace()
        self.assertEqual(session.expression, "12+3")

    def test_backspace_removes_selection(self):
        session = session_with("12+34")
        session.sync("12+34", 3, (1, 3))
        session.backspace()
        self.assertEqual(session.expression, "134")
        self.assertEqual(session.caret, 1)

    def test_delete_forward(self):
        session = session_with("12+3", caret=2)
        session.delete_forward()
        self.assertEqual(session.expression, "12" + "3")

    def test_clear(self):
        session = session_with("12+3")
        session.evaluate()
        session.clear()
        self.assertEqual(session.expression, "")
        self.assertIsNone(session.result)
        self.assertIsNone(session.error)

    def test_clear_entry(self):
        session = session_with("12+345")
        session.clear_entry()
        self.assertEqual(session.expression, "12+")
        session = session_with("12+345", caret=3)
        session.clear_entry()
        self.assertEqual(session.expression, "12+")
        self.assertEqual(session.caret, 3)

    def test_toggle_sign(self):
        session = session_with("5")
        session.toggle_sign()
        self.assertEqual(session.expression, "−5")
        session.toggle_sign()
        self.assertEqual(session.expression, "5")

    def test_toggle_sign_after_operator(self):
        session = session_with("1+2")
        session.toggle_sign()
        self.assertEqual(session.expression, "1+−2")
        session.toggle_sign()
        self.assertEqual(session.expression, "1+2")

    def test_toggle_sign_of_binary_minus_operand(self):
        session = session_with("5−3")
        session.toggle_sign()
        self.assertEqual(session.expression, "5−−3")
        self.assertTrue(session.evaluate())
        self.assertEqual(session.result, Fraction(8))


class EvaluateTests(unittest.TestCase):
    def test_result_is_exact_fraction(self):
        session = session_with("1÷3")
        self.assertTrue(session.evaluate())
        self.assertEqual(session.result, Fraction(1, 3))
        self.assertEqual(session.result_text, "1/3")
        # 算式保持原样，仍然可以继续编辑
        self.assertEqual(session.expression, "1÷3")
        self.assertTrue(session.just_evaluated)

    def test_result_line_is_not_rounded(self):
        session = session_with("1÷3+1÷3")
        session.evaluate()
        self.assertEqual(session.result_text, "2/3")

    def test_continue_from_result(self):
        session = session_with("1÷3")
        session.evaluate()
        session.insert("+")
        self.assertEqual(session.expression, "1÷3+")
        session.insert("1÷3")
        self.assertTrue(session.evaluate())
        self.assertEqual(session.result_text, "2/3")

    def test_digit_after_equal_starts_new(self):
        session = session_with("1÷3")
        session.evaluate()
        session.insert("7")
        self.assertEqual(session.expression, "7")

    def test_editing_after_equal(self):
        session = session_with("1÷3")
        session.evaluate()
        session.sync("1÷3", 1)  # 用户点击输入框修改算式
        session.insert("2")
        self.assertEqual(session.expression, "12÷3")
        self.assertTrue(session.evaluate())
        self.assertEqual(session.result, Fraction(4))

    def test_negative_result_is_wrapped_when_continuing(self):
        session = session_with("1−2")
        session.evaluate()
        session.insert("×")
        self.assertEqual(session.expression, "(−1)×")

    def test_division_by_zero_keeps_expression(self):
        session = session_with("5÷0")
        self.assertFalse(session.evaluate())
        self.assertEqual(session.error, "除数不能为零")
        self.assertEqual(session.expression, "5÷0")
        session.insert("1")
        self.assertIsNone(session.error)

    def test_empty_expression(self):
        session = CalculatorSession()
        self.assertFalse(session.evaluate())
        self.assertEqual(session.error, "请输入算式")

    def test_preview(self):
        session = session_with("1÷3")
        self.assertEqual(session.preview(), Fraction(1, 3))
        session = session_with("1÷")
        self.assertIsNone(session.preview())
        session = CalculatorSession()
        self.assertIsNone(session.preview())

    def test_history(self):
        session = session_with("1÷3")
        session.evaluate()
        session.clear()
        session.insert("2+2")
        session.evaluate()
        self.assertEqual(
            session.history,
            [HistoryEntry("2+2", "4"), HistoryEntry("1÷3", "1/3")],
        )
        session.load_history(1)
        self.assertEqual(session.expression, "1÷3")
        self.assertEqual(session.caret, 3)

    def test_repeated_equal_does_not_duplicate_history(self):
        session = session_with("1÷3")
        session.evaluate()
        session.evaluate()
        self.assertEqual(len(session.history), 1)


class SyncTests(unittest.TestCase):
    def test_sync_sanitizes_and_clamps(self):
        session = CalculatorSession()
        session.sync("1+2*3abc", 99)
        self.assertEqual(session.expression, "1+2×3")
        self.assertEqual(session.caret, 5)

    def test_sync_marks_editing(self):
        session = session_with("1÷3")
        session.evaluate()
        self.assertTrue(session.just_evaluated)
        session.sync("1÷3", 2)
        self.assertFalse(session.just_evaluated)


if __name__ == "__main__":
    unittest.main()
