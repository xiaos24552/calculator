"""可编辑文档单元测试：分数、幂、对数、根号、函数与光标移动。"""

import unittest

from calc_core.document import (
    Call,
    Document,
    Fraction,
    Log,
    Power,
    Row,
    Sqrt,
    Text,
    document_from_expression,
)
from calc_core.errors import ExpressionError


def fraction(numerator: str, denominator: str) -> Fraction:
    return Fraction(Row([Text(numerator)]), Row([Text(denominator)]))


class FractionTests(unittest.TestCase):
    def test_insert_fraction_puts_cursor_in_numerator(self):
        document = Document()
        document.insert_fraction()
        self.assertEqual(len(document.root.items), 1)
        self.assertIsInstance(document.root.items[0], Fraction)
        self.assertIs(document.row, document.root.items[0].numerator)

    def test_type_numerator_then_denominator(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("1")
        document.move_down()
        document.insert_text("2")
        self.assertEqual(document.to_expression(), "(1÷2)")
        self.assertTrue(document.is_complete())

    def test_incomplete_until_both_slots_are_filled(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("1")
        self.assertFalse(document.is_complete())
        document.move_down()
        document.insert_text("2")
        self.assertTrue(document.is_complete())

    def test_nested_fraction(self):
        document = Document()
        document.insert_fraction()
        document.insert_fraction()
        document.insert_text("1")
        document.move_down()
        document.insert_text("2")
        document.move_down()
        document.move_down()
        document.insert_text("3")
        self.assertEqual(document.to_expression(), "((1÷2)÷3)")


class PowerTests(unittest.TestCase):
    def test_power_captures_preceding_number(self):
        document = Document()
        document.insert_text("2")
        document.insert_power()
        power = document.root.items[0]
        self.assertIsInstance(power, Power)
        self.assertEqual(power.base.items, [Text("2")])
        self.assertIs(document.row, power.exponent)  # 光标进入指数

    def test_power_without_operand_starts_in_base(self):
        document = Document()
        document.insert_power()
        power = document.root.items[0]
        self.assertIs(document.row, power.base)

    def test_power_expression(self):
        document = Document()
        document.insert_text("2")
        document.insert_power()
        document.insert_text("3")
        self.assertEqual(document.to_expression(), "(2)^(3)")

    def test_up_moves_from_base_to_exponent(self):
        document = Document()
        document.insert_power()
        document.insert_text("2")
        document.move_up()
        self.assertIs(document.row, document.root.items[0].exponent)

    def test_down_moves_from_exponent_to_base(self):
        document = Document()
        document.insert_text("2")
        document.insert_power()
        document.insert_text("3")
        document.move_down()
        self.assertIs(document.row, document.root.items[0].base)

    def test_power_captures_preceding_fraction(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("1")
        document.move_down()
        document.insert_text("2")
        document.move_down()  # 退出分数
        document.insert_power()
        power = document.root.items[0]
        self.assertIsInstance(power.base.items[0], Fraction)


class SqrtTests(unittest.TestCase):
    def test_sqrt_captures_preceding_number(self):
        document = Document()
        document.insert_text("4")
        document.insert_sqrt()
        root = document.root.items[0]
        self.assertIsInstance(root, Sqrt)
        self.assertEqual(root.radicand.items, [Text("4")])
        self.assertIs(document.row, root.radicand)

    def test_sqrt_expression_is_half_power(self):
        document = Document()
        document.insert_text("4")
        document.insert_sqrt()
        self.assertEqual(document.to_expression(), "(4)^(1÷2)")

    def test_empty_sqrt(self):
        document = Document()
        document.insert_sqrt()
        self.assertEqual(document.to_expression(), "()^(1÷2)")
        self.assertFalse(document.is_complete())


class LogTests(unittest.TestCase):
    def test_log_starts_in_base(self):
        document = Document()
        document.insert_log()
        log = document.root.items[0]
        self.assertIsInstance(log, Log)
        self.assertIs(document.row, log.base)

    def test_log_navigation(self):
        document = Document()
        document.insert_log()
        document.insert_text("2")
        document.move_down()  # 底数 → 真值
        self.assertIs(document.row, document.root.items[0].argument)
        document.insert_text("8")
        self.assertEqual(document.to_expression(), "log(2;8)")
        document.move_up()  # 真值 → 底数
        self.assertIs(document.row, document.root.items[0].base)

    def test_log2_prefills_base(self):
        document = Document()
        document.insert_log2()
        log = document.root.items[0]
        self.assertEqual(log.base.items, [Text("2")])
        self.assertIs(document.row, log.argument)
        document.insert_text("8")
        self.assertEqual(document.to_expression(), "log(2;8)")


class CallTests(unittest.TestCase):
    def test_call_starts_in_argument(self):
        document = Document()
        document.insert_call("ln")
        call = document.root.items[0]
        self.assertIsInstance(call, Call)
        self.assertIs(document.row, call.argument)
        document.insert_text("2")
        self.assertEqual(document.to_expression(), "ln(2)")


class CursorTests(unittest.TestCase):
    def test_left_right_within_row(self):
        document = Document()
        document.insert_text("12")
        document.move_left()
        self.assertEqual(document.index, 1)

    def test_left_exits_slot(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("1")
        document.move_left()
        document.move_left()
        self.assertIs(document.row, document.root)
        self.assertEqual(document.index, 0)

    def test_up_down_enter_adjacent_structure(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("1")
        document.move_down()
        document.insert_text("2")
        document.move_down()
        document.move_up()  # 从分数右侧进入分子
        self.assertIs(document.row, document.root.items[0].numerator)

    def test_home_and_end(self):
        document = Document()
        document.insert_text("123")
        document.move_home()
        self.assertEqual(document.index, 0)
        document.move_end()
        self.assertEqual(document.index, 3)


class EditTests(unittest.TestCase):
    def test_backspace_removes_item(self):
        document = Document()
        document.insert_text("12+3")
        document.backspace()
        self.assertEqual(document.to_expression(), "12+")

    def test_backspace_in_empty_slot_removes_structure(self):
        document = Document()
        document.insert_fraction()
        document.backspace()
        self.assertTrue(document.is_empty())

    def test_delete_forward(self):
        document = Document()
        document.insert_text("12+3")
        document.move_home()
        document.move_right()
        document.delete_forward()
        self.assertEqual(document.to_expression(), "1+3")

    def test_clear(self):
        document = Document()
        document.insert_text("12+3")
        document.clear()
        self.assertTrue(document.is_empty())

    def test_clear_entry_clears_current_slot(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("12")
        document.move_down()
        document.insert_text("34")
        document.clear_entry()
        self.assertEqual(document.to_expression(), "(12÷)")

    def test_toggle_sign(self):
        document = Document()
        document.insert_text("5")
        document.toggle_sign()
        self.assertEqual(document.to_expression(), "−5")
        document.toggle_sign()
        self.assertEqual(document.to_expression(), "5")

    def test_fullwidth_is_normalized(self):
        document = Document()
        document.insert_text("1。5（，）！")
        self.assertEqual(document.to_expression(), "1.5(,)!")


class ImplicitMultiplicationTests(unittest.TestCase):
    def test_number_then_fraction(self):
        document = Document()
        document.insert_text("2")
        document._insert_item(fraction("1", "2"))
        self.assertEqual(document.to_expression(), "2×(1÷2)")

    def test_fraction_then_fraction(self):
        document = Document()
        document._insert_item(fraction("1", "2"))
        document._insert_item(fraction("1", "3"))
        self.assertEqual(document.to_expression(), "(1÷2)×(1÷3)")

    def test_number_then_power(self):
        document = Document()
        document.insert_text("2")
        document._insert_item(Power(Row([Text("2")]), Row([Text("3")])))
        self.assertEqual(document.to_expression(), "2×(2)^(3)")

    def test_digits_are_not_separated(self):
        document = Document()
        document.insert_text("1.5")
        self.assertEqual(document.to_expression(), "1.5")

    def test_operator_blocks_implicit_times(self):
        document = Document()
        document.insert_text("1+")
        document._insert_item(fraction("1", "2"))
        self.assertEqual(document.to_expression(), "1+(1÷2)")


class RoundTripTests(unittest.TestCase):
    def test_fraction_round_trip(self):
        document = document_from_expression("1/2+1/3")
        self.assertEqual(document.to_expression(), "(1÷2)+(1÷3)")

    def test_power_round_trip(self):
        document = document_from_expression("2^3")
        self.assertEqual(document.to_expression(), "(2)^(3)")

    def test_half_power_becomes_sqrt(self):
        document = document_from_expression("(4)^(1÷2)")
        self.assertIsInstance(document.root.items[0], Sqrt)

    def test_log_round_trip(self):
        document = document_from_expression("log(2;8)")
        self.assertEqual(document.to_expression(), "log(2;8)")

    def test_call_round_trip(self):
        document = document_from_expression("ln(2)")
        self.assertEqual(document.to_expression(), "ln(2)")

    def test_restored_document_is_editable(self):
        document = document_from_expression("log(2;8)")
        log = document.root.items[0]
        document.set_cursor(log.argument, 1)
        document.backspace()
        document.insert_text("4")
        self.assertEqual(document.to_expression(), "log(2;4)")

    def test_invalid_expression(self):
        with self.assertRaises(ExpressionError):
            document_from_expression("1+")


if __name__ == "__main__":
    unittest.main()
