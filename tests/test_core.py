"""计算模块单元测试：词法、求值、结果格式化。"""

import unittest
from fractions import Fraction

from calc_core import (
    DivisionByZeroError,
    ExpressionError,
    NumberFormatError,
    decimal_info,
    evaluate_expression,
    format_exact,
    sanitize,
    tokenize,
)


class SanitizeTests(unittest.TestCase):
    def test_keyboard_aliases(self):
        self.assertEqual(sanitize("1+2*3/4-5"), "1+2×3÷4−5")

    def test_fullwidth_symbols(self):
        self.assertEqual(sanitize("（1＋2）"), "(1+2)")

    def test_drops_invalid_characters(self):
        self.assertEqual(sanitize("1a2b 3"), "123")


class TokenizeTests(unittest.TestCase):
    def test_kinds(self):
        kinds = [token.kind for token in tokenize("12+(3.5)")]
        self.assertEqual(kinds, ["number", "operator", "lparen", "number", "rparen"])

    def test_unknown_character(self):
        with self.assertRaises(ExpressionError):
            tokenize("1@2")


class EvaluateTests(unittest.TestCase):
    def test_basic_operations(self):
        self.assertEqual(evaluate_expression("1+2"), Fraction(3))
        self.assertEqual(evaluate_expression("7−9"), Fraction(-2))
        self.assertEqual(evaluate_expression("6×7"), Fraction(42))
        self.assertEqual(evaluate_expression("7÷2"), Fraction(7, 2))

    def test_operator_precedence(self):
        self.assertEqual(evaluate_expression("2+3×4"), Fraction(14))
        self.assertEqual(evaluate_expression("(2+3)×4"), Fraction(20))
        self.assertEqual(evaluate_expression("10−6÷3"), Fraction(8))

    def test_division_keeps_exact_fraction(self):
        self.assertEqual(evaluate_expression("1÷3"), Fraction(1, 3))
        self.assertEqual(evaluate_expression("1÷3+1÷3"), Fraction(2, 3))
        self.assertEqual(evaluate_expression("1÷3+1÷6"), Fraction(1, 2))

    def test_decimals_are_exact(self):
        self.assertEqual(evaluate_expression("0.1+0.2"), Fraction(3, 10))
        self.assertEqual(evaluate_expression("0.5×4"), Fraction(2))
        self.assertEqual(evaluate_expression(".5+.5"), Fraction(1))
        self.assertEqual(evaluate_expression("5."), Fraction(5))

    def test_unary_signs(self):
        self.assertEqual(evaluate_expression("−5+3"), Fraction(-2))
        self.assertEqual(evaluate_expression("5−−3"), Fraction(8))
        self.assertEqual(evaluate_expression("5×−3"), Fraction(-15))
        self.assertEqual(evaluate_expression("−−3"), Fraction(3))

    def test_nested_parentheses(self):
        self.assertEqual(evaluate_expression("((1+2)×(3+4))"), Fraction(21))

    def test_division_by_zero(self):
        with self.assertRaises(DivisionByZeroError):
            evaluate_expression("5÷0")
        with self.assertRaises(DivisionByZeroError):
            evaluate_expression("1÷(2−2)")

    def test_syntax_errors(self):
        for expression in ["", "   ", "1+", "(1+2", "1+2)", "2(3)", "5 5", "()"]:
            with self.subTest(expression=expression):
                with self.assertRaises(ExpressionError):
                    evaluate_expression(expression)

    def test_bad_number(self):
        with self.assertRaises(NumberFormatError):
            evaluate_expression("1..2")

    def test_deep_nesting_is_rejected(self):
        with self.assertRaises(ExpressionError):
            evaluate_expression("(" * 200 + "1" + ")" * 200)


class FormatTests(unittest.TestCase):
    def test_exact_text(self):
        self.assertEqual(format_exact(Fraction(1, 3)), "1/3")
        self.assertEqual(format_exact(Fraction(6, 3)), "2")
        self.assertEqual(format_exact(Fraction(-1, 3)), "−1/3")
        self.assertEqual(format_exact(Fraction(0)), "0")
        self.assertEqual(format_exact(Fraction(-7, 2)), "−7/2")

    def test_decimal_info(self):
        self.assertIsNone(decimal_info(Fraction(3)))
        self.assertEqual(decimal_info(Fraction(1, 2)), ("0.5", True))
        self.assertEqual(decimal_info(Fraction(1, 8)), ("0.125", True))
        self.assertEqual(decimal_info(Fraction(-1, 4)), ("−0.25", True))
        text, exact = decimal_info(Fraction(1, 3))
        self.assertFalse(exact)
        self.assertEqual(text, "0.333333333333")


if __name__ == "__main__":
    unittest.main()
