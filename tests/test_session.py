"""会话层单元测试：自动计算、分数与新运算、历史记录。"""

import unittest
from fractions import Fraction

from calc_core import CalculatorSession, HistoryEntry, Number


def session_with(text: str) -> CalculatorSession:
    session = CalculatorSession()
    session.insert_text(text)
    return session


class AutoComputeTests(unittest.TestCase):
    def test_result_is_exact_fraction(self):
        session = session_with("1÷3")
        self.assertEqual(session.status, "ok")
        self.assertIsInstance(session.result, Number)
        self.assertEqual(session.result.value, Fraction(1, 3))

    def test_expression_is_never_rewritten(self):
        session = session_with("3×2")
        self.assertEqual(session.result_text, "6")
        session.evaluate()
        session.insert_text("−5")
        self.assertEqual(session.document.to_expression(), "3×2−5")
        self.assertEqual(session.result_text, "1")

    def test_incomplete_expression_has_no_result(self):
        session = session_with("1+")
        self.assertEqual(session.status, "incomplete")
        self.assertIsNone(session.result)

    def test_error_is_reported(self):
        session = session_with("5÷0")
        self.assertEqual(session.status, "error")
        self.assertEqual(session.error, "除数不能为零")

    def test_empty_document(self):
        session = CalculatorSession()
        self.assertEqual(session.status, "empty")

    def test_unknown_characters_are_kept(self):
        session = session_with("12a+3")
        self.assertEqual(session.document.to_expression(), "12a+3")
        self.assertEqual(session.status, "error")

    def test_pending_function_reports_error(self):
        session = CalculatorSession()
        session.insert_call("sin")
        session.insert_text("1")
        self.assertEqual(session.status, "error")
        self.assertEqual(session.error, "暂不支持 sin")


class StructureInputTests(unittest.TestCase):
    def test_fraction_key_computes(self):
        session = CalculatorSession()
        session.insert_fraction()
        session.insert_text("1")
        session.move("down")
        session.insert_text("2")
        self.assertEqual(session.result_text, "1/2")

    def test_power_key_computes(self):
        session = CalculatorSession()
        session.insert_text("2")
        session.insert_power()
        session.insert_text("10")
        self.assertEqual(session.result_text, "1024")

    def test_power_keeps_large_expression(self):
        session = CalculatorSession()
        session.insert_text("2")
        session.insert_power()
        session.insert_text("20")
        self.assertEqual(session.result_text, "(2)^(20)")

    def test_sqrt_key_computes(self):
        session = CalculatorSession()
        session.insert_text("4")
        session.insert_sqrt()
        self.assertEqual(session.result_text, "2")

    def test_sqrt_keeps_unevaluable_root(self):
        session = CalculatorSession()
        session.insert_text("2")
        session.insert_sqrt()
        self.assertEqual(session.result_text, "(2)^(1/2)")

    def test_log_key_computes(self):
        session = CalculatorSession()
        session.insert_log()
        session.insert_text("2")
        session.move("down")
        session.insert_text("8")
        self.assertEqual(session.result_text, "3")

    def test_log2_key_computes(self):
        session = CalculatorSession()
        session.insert_log2()
        session.insert_text("8")
        self.assertEqual(session.result_text, "3")

    def test_log_falls_back_to_ln_ratio(self):
        session = CalculatorSession()
        session.insert_log()
        session.insert_text("2")
        session.move("down")
        session.insert_text("3")
        self.assertEqual(session.result_text, "(ln(3)÷ln(2))")

    def test_power_of_log_simplifies(self):
        session = CalculatorSession()
        session.insert_text("2")
        session.insert_power()
        session.insert_log()
        session.insert_text("2")
        session.move("down")
        session.insert_text("8")
        self.assertEqual(session.result_text, "8")

    def test_ln_key(self):
        session = CalculatorSession()
        session.insert_call("ln")
        session.insert_text("1")
        self.assertEqual(session.result_text, "0")


class HistoryTests(unittest.TestCase):
    def test_equals_records_history(self):
        session = session_with("1÷3")
        self.assertTrue(session.evaluate())
        self.assertEqual(session.history, [HistoryEntry("1÷3", "1/3")])

    def test_equals_does_not_touch_document(self):
        session = session_with("3×2")
        session.evaluate()
        self.assertEqual(session.document.to_expression(), "3×2")

    def test_equals_on_invalid_expression(self):
        session = session_with("5÷0")
        self.assertFalse(session.evaluate())
        self.assertEqual(session.history, [])

    def test_history_load_restores_structure(self):
        session = CalculatorSession()
        session.insert_log()
        session.insert_text("2")
        session.move("down")
        session.insert_text("8")
        session.evaluate()
        session.clear()
        self.assertEqual(session.status, "empty")
        session.load_history(0)
        self.assertEqual(session.document.to_expression(), "log(2;8)")
        self.assertEqual(session.result_text, "3")

    def test_clear_history(self):
        session = session_with("1+1")
        session.evaluate()
        session.clear_history()
        self.assertEqual(session.history, [])


if __name__ == "__main__":
    unittest.main()
