"""计算模块单元测试：词法、语法、化简规则、结果文本。"""

import unittest
from fractions import Fraction

from calc_core import (
    Binary,
    Call,
    Constant,
    DivisionByZeroError,
    ExpressionError,
    Incomplete,
    IncompleteExpressionError,
    Log,
    Number,
    NumberFormatError,
    Paren,
    Power,
    UnsupportedSymbolError,
    decimal_info,
    evaluate_expression,
    format_exact,
    format_node,
    parse_expression,
    sanitize,
    simplify,
    tokenize,
)


def rational(text: str) -> Fraction:
    """化简结果必须是有理数，返回它的值。"""
    node = evaluate_expression(text)
    if not isinstance(node, Number):
        raise AssertionError(f"{text} 的结果不是有理数：{node!r}")
    return node.value


class SanitizeTests(unittest.TestCase):
    def test_keyboard_aliases(self):
        self.assertEqual(sanitize("1+2*3/4-5"), "1+2×3÷4−5")

    def test_fullwidth_symbols(self):
        self.assertEqual(sanitize("1。5（，）！"), "1.5(,)!")

    def test_unknown_characters_are_kept(self):
        self.assertEqual(sanitize("1a2b 3"), "1a2b 3")


class TokenizeTests(unittest.TestCase):
    def test_kinds(self):
        kinds = [token.kind for token in tokenize("12+(3.5)")]
        self.assertEqual(kinds, ["number", "operator", "lparen", "number", "rparen"])

    def test_identifiers_and_constants(self):
        kinds = [token.kind for token in tokenize("log(2;8) ln(e) π")]
        self.assertEqual(
            kinds, ["log", "lparen", "number", "sep", "number", "rparen",
                    "fn", "lparen", "constant", "rparen", "constant"],
        )

    def test_unknown_character(self):
        with self.assertRaises(ExpressionError):
            tokenize("1@2")

    def test_unknown_identifier(self):
        with self.assertRaises(ExpressionError):
            tokenize("foo(1)")

    def test_pending_symbols(self):
        with self.assertRaises(UnsupportedSymbolError) as ctx:
            tokenize("1,2")
        self.assertEqual(ctx.exception.message, "暂不支持逗号")
        with self.assertRaises(UnsupportedSymbolError) as ctx:
            tokenize("sin(1)")
        self.assertEqual(ctx.exception.message, "暂不支持 sin")
        with self.assertRaises(UnsupportedSymbolError) as ctx:
            tokenize("i")
        self.assertEqual(ctx.exception.message, "暂不支持虚数 i")


class ParseTests(unittest.TestCase):
    def test_division_tree(self):
        node = parse_expression("1/2")
        self.assertIsInstance(node, Binary)
        self.assertEqual(node.op, "÷")

    def test_power_is_right_associative(self):
        node = parse_expression("2^3^2")
        self.assertIsInstance(node, Power)
        self.assertIsInstance(node.exponent, Power)

    def test_unary_minus_binds_looser_than_power(self):
        node = parse_expression("−2^2")
        self.assertIsInstance(node, object)
        self.assertEqual(rational("−2^2"), Fraction(-4))

    def test_log_and_call(self):
        node = parse_expression("log(2;8)")
        self.assertIsInstance(node, Log)
        self.assertIsInstance(parse_expression("ln(3)"), Call)
        self.assertIsInstance(parse_expression("π"), Constant)
        self.assertIsInstance(parse_expression("e"), Constant)

    def test_log2_becomes_log_with_base_two(self):
        node = parse_expression("log2(8)")
        self.assertIsInstance(node, Log)
        self.assertEqual(node.base, Number("2", Fraction(2)))

    def test_missing_operator_inside_parentheses(self):
        with self.assertRaises(ExpressionError) as ctx:
            parse_expression("(1(2))")
        self.assertEqual(ctx.exception.message, "缺少运算符")

    def test_unclosed_parenthesis_message(self):
        with self.assertRaises(ExpressionError) as ctx:
            parse_expression("(1+2")
        self.assertEqual(ctx.exception.message, "括号不匹配")

    def test_tolerant_mode_marks_incomplete(self):
        node = parse_expression("1+", tolerant=True)
        self.assertIsInstance(node, Binary)
        self.assertIsInstance(node.right, Incomplete)

    def test_strict_mode_rejects_incomplete(self):
        with self.assertRaises(IncompleteExpressionError):
            parse_expression("1+")


class SimplifyTests(unittest.TestCase):
    def test_arithmetic_is_exact(self):
        self.assertEqual(rational("1+2"), Fraction(3))
        self.assertEqual(rational("1÷3+1÷3"), Fraction(2, 3))
        self.assertEqual(rational("0.1+0.2"), Fraction(3, 10))

    def test_power_evaluates_small_integers(self):
        self.assertEqual(rational("2^10"), Fraction(1024))
        self.assertEqual(rational("2^0"), Fraction(1))
        self.assertEqual(rational("3^3"), Fraction(27))

    def test_power_keeps_expression_when_too_large(self):
        node = evaluate_expression("2^20")  # 1048576 超过十万
        self.assertIsInstance(node, Power)

    def test_power_of_one(self):
        self.assertEqual(rational("1^999"), Fraction(1))

    def test_power_keeps_non_integer_result(self):
        node = evaluate_expression("2^−1")
        self.assertIsInstance(node, Power)  # 1/2 不是整数，保留原表达式

    def test_root_is_half_power(self):
        self.assertEqual(rational("(4)^(1÷2)"), Fraction(2))
        self.assertEqual(rational("(8)^(1÷3)"), Fraction(2))
        node = evaluate_expression("(2)^(1÷2)")  # 开不出来就不化简
        self.assertIsInstance(node, Power)
        self.assertEqual(node.exponent, Number("1/2", Fraction(1, 2)))

    def test_log_evaluates_to_rational(self):
        self.assertEqual(rational("log(2;8)"), Fraction(3))
        self.assertEqual(rational("log(2;1)"), Fraction(0))
        self.assertEqual(rational("log(4;8)"), Fraction(3, 2))
        self.assertEqual(rational("log2(8)"), Fraction(3))

    def test_log_falls_back_to_ln_ratio(self):
        node = evaluate_expression("log(2;3)")
        self.assertIsInstance(node, Binary)
        self.assertEqual(node.op, "÷")
        self.assertEqual(node.left, Call("ln", Number("3", Fraction(3))))
        self.assertEqual(node.right, Call("ln", Number("2", Fraction(2))))

    def test_log_pulls_exponents_out(self):
        # log_{2^2}(2^3) = (3/2)·log_2(2) = 3/2
        self.assertEqual(rational("log((2)^(2);(2)^(3))"), Fraction(3, 2))

    def test_power_of_log_simplifies(self):
        self.assertEqual(rational("(2)^(log(2;8))"), Fraction(8))
        self.assertEqual(rational("(3)^(log(3;5))"), Fraction(5))

    def test_ln_special_values(self):
        self.assertEqual(rational("ln(1)"), Fraction(0))
        self.assertEqual(rational("ln(e)"), Fraction(1))

    def test_symbolic_results_keep_structure(self):
        node = evaluate_expression("ln(2)")
        self.assertEqual(node, Call("ln", Number("2", Fraction(2))))
        self.assertIsInstance(evaluate_expression("π"), Constant)

    def test_division_by_zero(self):
        with self.assertRaises(DivisionByZeroError):
            evaluate_expression("5÷0")

    def test_syntax_errors(self):
        for expression in ["", "1+", "(1+2", "1+2)", "2(3)", "()"]:
            with self.subTest(expression=expression):
                with self.assertRaises(ExpressionError):
                    evaluate_expression(expression)

    def test_bad_number(self):
        with self.assertRaises(NumberFormatError):
            evaluate_expression("1..2")

    def test_simplify_is_idempotent(self):
        node = evaluate_expression("log(2;3)")
        self.assertEqual(simplify(node), node)


class FormatTests(unittest.TestCase):
    def test_exact_text(self):
        self.assertEqual(format_exact(Fraction(1, 3)), "1/3")
        self.assertEqual(format_exact(Fraction(6, 3)), "2")
        self.assertEqual(format_exact(Fraction(-1, 3)), "−1/3")

    def test_decimal_info(self):
        self.assertIsNone(decimal_info(Fraction(3)))
        self.assertEqual(decimal_info(Fraction(1, 2)), ("0.5", True))
        text, exact = decimal_info(Fraction(1, 3))
        self.assertFalse(exact)
        self.assertEqual(text, "0.333333333333")

    def test_format_node_round_trip(self):
        for text in ["1/3", "2^20", "log(2;3)", "ln(2)", "π"]:
            with self.subTest(text=text):
                node = evaluate_expression(text)
                again = evaluate_expression(format_node(node))
                self.assertEqual(again, node)


if __name__ == "__main__":
    unittest.main()
