"""排版引擎单元测试：分式、幂、对数、根号、函数与输入行光标。"""

import tkinter as tk
import unittest
from fractions import Fraction

from calc_core import Document, parse_expression
from ui.mathview import (
    EditorView,
    FractionBox,
    MathView,
    ParensBox,
    PlaceholderBox,
    RowBox,
    SqrtBox,
    SupSubBox,
    TextBox,
    build_box,
    result_box,
)


class BuildBoxTests(unittest.TestCase):
    def test_division_becomes_fraction(self):
        self.assertIsInstance(build_box(parse_expression("1/2")), FractionBox)

    def test_nested_fraction_is_recursive(self):
        box = build_box(parse_expression("1/2/3"))
        self.assertIsInstance(box, FractionBox)
        self.assertIsInstance(box.numerator, FractionBox)

    def test_power_uses_superscript(self):
        box = build_box(parse_expression("2^3"))
        self.assertIsInstance(box, SupSubBox)
        self.assertIsNotNone(box.sup)

    def test_half_power_becomes_root(self):
        box = build_box(parse_expression("(2)^(1÷2)"))
        self.assertIsInstance(box, SqrtBox)

    def test_log_uses_subscript(self):
        box = build_box(parse_expression("log(2;8)"))
        self.assertIsInstance(box, RowBox)
        self.assertIsInstance(box.children[0], SupSubBox)
        self.assertIsNotNone(box.children[0].sub)

    def test_call_uses_parentheses(self):
        box = build_box(parse_expression("ln(2)"))
        self.assertIsInstance(box, RowBox)
        self.assertIsInstance(box.children[1], ParensBox)

    def test_constant(self):
        box = build_box(parse_expression("π"))
        self.assertIsInstance(box, TextBox)
        self.assertEqual(box.text, "π")

    def test_incomplete_becomes_placeholder(self):
        box = build_box(parse_expression("1+", tolerant=True))
        self.assertIsInstance(box.children[-1], PlaceholderBox)


class ResultBoxTests(unittest.TestCase):
    def test_integer(self):
        box = result_box(Fraction(6))
        self.assertIsInstance(box, TextBox)
        self.assertEqual(box.text, "6")

    def test_reduced_fraction(self):
        box = result_box(Fraction(2, 4))
        self.assertIsInstance(box, FractionBox)
        self.assertEqual(box.numerator.text, "1")

    def test_negative_fraction(self):
        box = result_box(Fraction(-1, 3))
        self.assertIsInstance(box, RowBox)
        self.assertEqual(box.children[0].text, "−")


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.canvas = tk.Canvas(cls.root, width=420, height=220)
        cls.canvas.pack()
        cls.root.update()
        cls.view = MathView(cls.canvas)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def test_fraction_is_taller_than_text(self):
        text = TextBox("1")
        fraction = FractionBox(TextBox("1"), TextBox("2"))
        self.assertGreater(
            fraction.measure(self.view, 18)[1], text.measure(self.view, 18)[1]
        )

    def test_nested_fraction_is_taller(self):
        simple = FractionBox(TextBox("1"), TextBox("2"))
        nested = FractionBox(FractionBox(TextBox("1"), TextBox("2")), TextBox("3"))
        self.assertGreater(
            nested.measure(self.view, 18)[1], simple.measure(self.view, 18)[1]
        )

    def test_superscript_reserves_space(self):
        base = TextBox("2")
        with_sup = SupSubBox(base, sup=TextBox("3"))
        base_width, base_height, _ = base.measure(self.view, 18)
        sup_width, sup_height, _ = with_sup.measure(self.view, 18)
        self.assertGreater(sup_height, base_height)
        self.assertGreater(sup_width, base_width)

    def test_render_draws_nested_fraction(self):
        self.view.render(build_box(parse_expression("1/2/3")))
        self.assertEqual(self.view.texts, ["1", "2", "3"])


class EditorViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.canvas = tk.Canvas(cls.root, width=420, height=220)
        cls.canvas.pack()
        cls.root.update()
        cls.view = EditorView(cls.canvas)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def _bars(self) -> int:
        return len([
            item for item in self.canvas.find_all()
            if self.canvas.type(item) == "line"
            and "caret" not in self.canvas.gettags(item)
        ])

    def test_fraction_is_drawn_with_two_rows(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("1")
        document.move_down()
        document.insert_text("2")
        self.view.render(document)
        self.assertEqual(self.view.texts, ["1", "2"])
        self.assertEqual(self._bars(), 1)

    def test_power_draws_superscript(self):
        document = Document()
        document.insert_text("2")
        document.insert_power()
        document.insert_text("3")
        self.view.render(document)
        self.assertEqual(self.view.texts, ["2", "3"])
        self.assertEqual(self._bars(), 0)

    def test_sqrt_draws_radical(self):
        document = Document()
        document.insert_text("4")
        document.insert_sqrt()
        self.view.render(document)
        self.assertEqual(self.view.texts, ["4"])
        self.assertGreaterEqual(self._bars(), 1)

    def test_log_draws_label_and_slots(self):
        document = Document()
        document.insert_log()
        document.insert_text("2")
        document.move_down()
        document.insert_text("8")
        self.view.render(document)
        self.assertEqual(self.view.texts, ["log", "2", "8"])

    def test_caret_follows_cursor(self):
        document = Document()
        document.insert_fraction()
        document.insert_text("1")
        self.view.render(document)
        numerator_y = self.view.caret_rect[1]
        document.move_down()
        self.view.render(document)
        self.assertGreater(self.view.caret_rect[1], numerator_y)

    def test_hit_test_returns_nearest_position(self):
        document = Document()
        document.insert_text("12")
        self.view.render(document)
        last = self.view.regions[-1]
        row, index = self.view.hit_test(last[0], last[1])
        self.assertIs(row, document.root)
        self.assertEqual(index, 2)

    def test_hit_test_inside_power_exponent(self):
        document = Document()
        document.insert_text("2")
        document.insert_power()
        document.insert_text("3")
        self.view.render(document)
        power = document.root.items[0]
        regions = [r for r in self.view.regions if r[3] is power.exponent]
        self.assertTrue(regions)
        row, _index = self.view.hit_test(regions[0][0], regions[0][1])
        self.assertIs(row, power.exponent)


if __name__ == "__main__":
    unittest.main()
