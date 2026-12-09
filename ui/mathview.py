"""数学排版：把算式、结果或可编辑文档画成二维结构。

支持分式（分子在上、分母在下，可递归嵌套）、幂（上标）、对数（底数下标）、
根号与函数调用；排版盒同时支持上标、下标，为指数、对数运算提供显示。

本模块只负责显示，不做任何计算。
"""

from __future__ import annotations

import tkinter as tk
from fractions import Fraction as Rational
from tkinter import font as tkfont

from calc_core.ast import Binary, Call, Constant, Incomplete, Log, Node, Number, Paren, Power, Unary
from calc_core.document import Document, Fraction, Log as LogItem, Power as PowerItem, Row, Sqrt, Text
from calc_core.document import Call as CallItem
from calc_core.tokenizer import DIVIDE

#: 画布内边距
PADDING = 10
#: 默认字号与最小字号（放不下时逐级缩小）
DEFAULT_SIZE = 18
MIN_SIZE = 8
#: 上下标相对字号的比例与上下偏移
SUB_SCALE = 0.62
SUP_RAISE = 0.55
SUB_DROP = 0.30
#: 上下标之外额外预留的垂直空间（相对字号）
SUP_RESERVE = 0.35
SUB_RESERVE = 0.25
#: 排版内容上下预留的空间（相对行高）
RESERVE_LINES = 0.3
#: 根号左侧引导部分的宽度（相对字号）
RADICAL_LEAD = 0.55

TEXT_COLOR = "#1B1B1B"
SUBTLE_COLOR = "#6E6E6E"


def _fraction_metrics(size: int) -> tuple[float, float, float]:
    """分式的左右留白、上下间距与线宽。"""
    return size * 0.28, size * 0.24, max(1.0, size / 12)


def _small(size: int) -> int:
    """上下标使用的字号。"""
    return max(MIN_SIZE, round(size * SUB_SCALE))


class _Painter:
    """画布绘制工具：字体缓存与基本图元。"""

    def __init__(
        self,
        canvas: tk.Canvas,
        family: str = "Segoe UI",
        default_size: int = DEFAULT_SIZE,
        text_color: str = TEXT_COLOR,
    ) -> None:
        self.canvas = canvas
        self.family = family
        self.default_size = default_size
        self.text_color = text_color
        self._fonts: dict[int, tkfont.Font] = {}
        #: 最近一次绘制出的文字内容，便于测试与调试读取
        self.texts: list[str] = []

    def font(self, size: int) -> tkfont.Font:
        if size not in self._fonts:
            self._fonts[size] = tkfont.Font(
                root=self.canvas, family=self.family, size=size
            )
        return self._fonts[size]

    def _fit(self, node, width: float, height: float) -> int:
        """挑一个放得下的字号（放不下就逐级缩小到下限）。"""
        reserve = self.font(self.default_size).metrics("linespace") * RESERVE_LINES
        available_width = width - PADDING * 2
        available_height = height - reserve * 2
        size = self.default_size
        while size > MIN_SIZE:
            node.measure(self, size)
            if node.width <= available_width and node.height <= available_height:
                break
            size -= 1
        node.measure(self, size)
        return size

    def draw_text(self, text, x, baseline, size, color=None) -> None:
        font = self.font(size)
        metrics = font.metrics()
        center = baseline - (metrics["ascent"] - metrics["descent"]) / 2
        self.canvas.create_text(
            x, center, text=text, anchor="w", font=font, fill=color or self.text_color
        )
        self.texts.append(text)

    def draw_line(self, x0, y0, x1, y1, width) -> None:
        self.canvas.create_line(x0, y0, x1, y1, width=width, fill=self.text_color)

    def draw_paren(self, x, y, width, height, left: bool) -> None:
        self.canvas.create_arc(
            x, y, x + width, y + height,
            start=90 if left else 270, extent=180, style="arc",
            width=max(1.0, round(height / 30)), outline=self.text_color,
        )

    def draw_radical(self, x, y, lead, width, height) -> None:
        """画根号：短横、斜下、斜上，再接顶部横线。"""
        middle = y + height * 0.55
        self.canvas.create_line(
            x, middle,
            x + lead * 0.3, middle,
            x + lead * 0.62, y + height,
            x + lead, y,
            x + width, y,
            width=max(1.0, round(height / 26)), fill=self.text_color,
        )

    def draw_placeholder(self, x, y, width, height) -> None:
        self.canvas.create_rectangle(
            x, y, x + width, y + height, outline=SUBTLE_COLOR, dash=(2, 2)
        )


# ====================================================================== 结果排版


class Box:
    """排版盒：measure 写入并返回 (宽, 高, 基线距顶)，draw 负责在画布上绘制。"""

    width = 0.0
    height = 0.0
    ascent = 0.0

    def measure(self, view: "MathView", size: int) -> tuple[float, float, float]:
        raise NotImplementedError

    def draw(self, view: "MathView", x: float, y: float, size: int) -> None:
        raise NotImplementedError


class TextBox(Box):
    """一段文字。"""

    def __init__(self, text: str, color: str | None = None) -> None:
        self.text = text
        self.color = color

    def measure(self, view, size):
        font = view.font(size)
        self.width = font.measure(self.text)
        self.height = font.metrics("linespace")
        self.ascent = font.metrics("ascent")
        return self.width, self.height, self.ascent

    def draw(self, view, x, y, size):
        self.measure(view, size)
        view.draw_text(self.text, x, y + self.ascent, size, self.color)


class RowBox(Box):
    """水平排列的一行，各子盒按基线对齐。gap 以字号为单位。"""

    def __init__(self, children, gap: float = 0.0) -> None:
        self.children = list(children)
        self.gap = gap

    def measure(self, view, size):
        width = 0.0
        height = 0.0
        ascent = 0.0
        for index, child in enumerate(self.children):
            child_width, child_height, child_ascent = child.measure(view, size)
            if index:
                width += self.gap * size
            width += child_width
            height = max(height, child_height)
            ascent = max(ascent, child_ascent)
        self.width, self.height, self.ascent = width, height, ascent
        return width, height, ascent

    def draw(self, view, x, y, size):
        self.measure(view, size)
        for index, child in enumerate(self.children):
            if index:
                x += self.gap * size
            child_width, _, child_ascent = child.measure(view, size)
            child.draw(view, x, y + self.ascent - child_ascent, size)
            x += child_width


class FractionBox(Box):
    """分式：分子在上、分母在下，基线落在分数线上。"""

    def __init__(self, numerator: Box, denominator: Box) -> None:
        self.numerator = numerator
        self.denominator = denominator

    def measure(self, view, size):
        pad, gap, bar = _fraction_metrics(size)
        numerator_width, numerator_height, _ = self.numerator.measure(view, size)
        denominator_width, denominator_height, _ = self.denominator.measure(view, size)
        self.width = max(numerator_width, denominator_width) + pad * 2
        self.height = numerator_height + gap + bar + gap + denominator_height
        self.ascent = numerator_height + gap + bar / 2
        return self.width, self.height, self.ascent

    def draw(self, view, x, y, size):
        pad, gap, bar = _fraction_metrics(size)
        self.measure(view, size)
        numerator_width, numerator_height, _ = self.numerator.measure(view, size)
        denominator_width, _, _ = self.denominator.measure(view, size)
        self.numerator.draw(view, x + (self.width - numerator_width) / 2, y, size)
        self.denominator.draw(
            view, x + (self.width - denominator_width) / 2,
            y + numerator_height + gap + bar + gap, size,
        )
        view.draw_line(
            x + pad * 0.5, y + self.ascent, x + self.width - pad * 0.5, y + self.ascent, bar
        )


class ParensBox(Box):
    """括号：按内容高度自动放大。"""

    def __init__(self, inner: Box) -> None:
        self.inner = inner

    @staticmethod
    def _paren_width(height: float, size: int) -> float:
        return max(size * 0.34, height * 0.14)

    def measure(self, view, size):
        width, height, ascent = self.inner.measure(view, size)
        paren = self._paren_width(height, size)
        self.width = width + paren * 2 + size * 0.12
        self.height = height
        self.ascent = ascent
        return self.width, self.height, self.ascent

    def draw(self, view, x, y, size):
        self.measure(view, size)
        paren = self._paren_width(self.height, size)
        view.draw_paren(x, y, paren, self.height, left=True)
        self.inner.draw(view, x + paren + size * 0.06, y, size)
        view.draw_paren(x + self.width - paren, y, paren, self.height, left=False)


class SupSubBox(Box):
    """底数加上标、下标：幂与对数底数的显示结构。"""

    def __init__(self, base: Box, sup: Box | None = None, sub: Box | None = None):
        self.base = base
        self.sup = sup
        self.sub = sub

    def measure(self, view, size):
        base_width, base_height, base_ascent = self.base.measure(view, size)
        small = _small(size)
        sup_width = sup_height = sup_ascent = 0.0
        sub_width = sub_height = sub_ascent = 0.0
        if self.sup is not None:
            sup_width, sup_height, sup_ascent = self.sup.measure(view, small)
        if self.sub is not None:
            sub_width, sub_height, sub_ascent = self.sub.measure(view, small)

        sup_top = base_ascent - size * SUP_RAISE - sup_ascent if self.sup else 0.0
        sub_top = base_ascent + size * SUB_DROP - sub_ascent if self.sub else 0.0
        reserve_top = size * SUP_RESERVE if self.sup else 0.0
        reserve_bottom = size * SUB_RESERVE if self.sub else 0.0
        top = min(0.0, sup_top) - reserve_top
        bottom = max(base_height, sub_top + sub_height if self.sub else 0.0) + reserve_bottom
        extra = size * 0.08 if (self.sup or self.sub) else 0.0
        self.width = base_width + max(sup_width, sub_width) + extra
        self.height = bottom - top
        self.ascent = base_ascent - top
        return self.width, self.height, self.ascent

    def draw(self, view, x, y, size):
        self.measure(view, size)
        small = _small(size)
        base_width, _, base_ascent = self.base.measure(view, size)
        base_top = y + self.ascent - base_ascent
        self.base.draw(view, x, base_top, size)
        offset = x + base_width + size * 0.08
        if self.sup is not None:
            _, _, sup_ascent = self.sup.measure(view, small)
            self.sup.draw(
                view, offset, base_top + base_ascent - size * SUP_RAISE - sup_ascent, small
            )
        if self.sub is not None:
            _, _, sub_ascent = self.sub.measure(view, small)
            self.sub.draw(
                view, offset, base_top + base_ascent + size * SUB_DROP - sub_ascent, small
            )


class SqrtBox(Box):
    """根号：根号符号加被开方式。"""

    def __init__(self, inner: Box) -> None:
        self.inner = inner

    def measure(self, view, size):
        width, height, ascent = self.inner.measure(view, size)
        lead = size * RADICAL_LEAD
        self.width = lead + width + size * 0.12
        self.height = height + size * 0.18
        self.ascent = ascent + size * 0.12
        return self.width, self.height, self.ascent

    def draw(self, view, x, y, size):
        self.measure(view, size)
        lead = size * RADICAL_LEAD
        view.draw_radical(x, y, lead, self.width, self.height)
        self.inner.draw(view, x + lead + size * 0.06, y + size * 0.12, size)


class PlaceholderBox(Box):
    """占位框。"""

    def measure(self, view, size):
        font = view.font(size)
        self.width = size * 0.7
        self.height = font.metrics("linespace")
        self.ascent = font.metrics("ascent")
        return self.width, self.height, self.ascent

    def draw(self, view, x, y, size):
        self.measure(view, size)
        view.draw_placeholder(x, y, self.width, self.height)


class MathView(_Painter):
    """把排版盒画到 tk.Canvas 上，放不下时自动缩小字号。"""

    def render(self, box: Box | None, align: str = "right") -> None:
        canvas = self.canvas
        canvas.delete("all")
        self.texts = []
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if box is None or width <= 1 or height <= 1:
            return

        size = self._fit(box, width, height)
        x = width - PADDING - box.width if align == "right" else PADDING
        box.draw(self, x, (height - box.height) / 2, size)


def build_box(node: Node) -> Box:
    """把结果节点转成排版盒。"""
    if isinstance(node, Number):
        return result_box(node.value)
    if isinstance(node, Constant):
        return TextBox(node.name)
    if isinstance(node, Unary):
        return RowBox([TextBox(node.op), build_box(node.operand)], gap=0.06)
    if isinstance(node, Binary):
        if node.op == DIVIDE:
            return FractionBox(build_box(node.left), build_box(node.right))
        return RowBox(
            [build_box(node.left), TextBox(node.op), build_box(node.right)], gap=0.2
        )
    if isinstance(node, Paren):
        return ParensBox(build_box(node.inner))
    if isinstance(node, Power):
        return _power_box(build_box(node.base), node.exponent)
    if isinstance(node, Log):
        return RowBox(
            [SupSubBox(TextBox("log"), sub=build_box(node.base)), build_box(node.argument)],
            gap=0.12,
        )
    if isinstance(node, Call):
        return RowBox([TextBox(node.name), ParensBox(build_box(node.argument))], gap=0.05)
    return PlaceholderBox()


def _unwrap(node: Node) -> Node:
    """脱掉外层括号。"""
    while isinstance(node, Paren):
        node = node.inner
    return node


def _is_half_exponent(node: Node) -> bool:
    """指数是否恰为 1/2（根号）。指数可能是数字 1/2，也可能是 1÷2。"""
    node = _unwrap(node)
    if isinstance(node, Number):
        return node.value == Rational(1, 2)
    if isinstance(node, Binary) and node.op == DIVIDE:
        if isinstance(node.left, Number) and isinstance(node.right, Number):
            if node.right.value == 0:
                return False
            return node.left.value / node.right.value == Rational(1, 2)
    return False


def _power_box(base: Box, exponent: Node) -> Box:
    """幂的显示：指数恰为 1/2 时画成根号，否则画成上标。"""
    if _is_half_exponent(exponent):
        return SqrtBox(base)
    return SupSubBox(base, sup=build_box(exponent))


def result_box(value: Rational, approx: str | None = None,
               approx_color: str | None = None) -> Box:
    """有理数结果的排版盒：整数直接显示，其余显示为分子在上的最简分数。"""
    numerator = abs(value.numerator)
    if value.denominator == 1:
        box: Box = TextBox(str(numerator))
    else:
        box = FractionBox(TextBox(str(numerator)), TextBox(str(value.denominator)))
    if value < 0:
        box = RowBox([TextBox("−"), box], gap=0.08)
    if approx:
        box = RowBox([TextBox(approx, color=approx_color), box], gap=0.5)
    return box


# ====================================================================== 输入行排版


class _Node:
    """输入行布局节点：measure 给出尺寸，draw 负责绘制并记录光标位置。"""

    width = 0.0
    height = 0.0
    ascent = 0.0

    def measure(self, view: "EditorView", size: int) -> None:
        raise NotImplementedError

    def draw(self, view: "EditorView", x: float, y: float, size: int) -> None:
        raise NotImplementedError


class _TextNode(_Node):
    def __init__(self, text: str) -> None:
        self.text = text

    def measure(self, view, size):
        font = view.font(size)
        self.width = font.measure(self.text)
        self.height = font.metrics("linespace")
        self.ascent = font.metrics("ascent")

    def draw(self, view, x, y, size):
        view.draw_text(self.text, x, y + self.ascent, size)


class _RowNode(_Node):
    """一个输入位：记录每个光标位置的坐标，供光标绘制与鼠标定位使用。"""

    def __init__(self, row: Row, children: list[_Node]) -> None:
        self.row = row
        self.children = children
        self.offsets: list[float] = []

    def measure(self, view, size):
        if not self.children:
            font = view.font(size)
            self.width = size * 0.7
            self.height = font.metrics("linespace")
            self.ascent = font.metrics("ascent")
            self.offsets = [0.0]
            return
        width = 0.0
        height = 0.0
        ascent = 0.0
        self.offsets = []
        for child in self.children:
            child.measure(view, size)
            self.offsets.append(width)
            width += child.width
            height = max(height, child.height)
            ascent = max(ascent, child.ascent)
        self.offsets.append(width)
        self.width, self.height, self.ascent = width, height, ascent

    def draw(self, view, x, y, size):
        if not self.children:
            view.draw_placeholder(x, y, self.width, self.height)
        else:
            for index, child in enumerate(self.children):
                child.draw(
                    view, x + self.offsets[index], y + self.ascent - child.ascent, size
                )
        for index, offset in enumerate(self.offsets):
            view.regions.append((x + offset, y, self.height, self.row, index))
        if view.cursor_row is self.row:
            index = min(view.cursor_index, len(self.offsets) - 1)
            view.caret_rect = (x + self.offsets[index], y, self.height)


class _FractionNode(_Node):
    def __init__(self, numerator: _RowNode, denominator: _RowNode) -> None:
        self.numerator = numerator
        self.denominator = denominator

    def measure(self, view, size):
        pad, gap, bar = _fraction_metrics(size)
        self.numerator.measure(view, size)
        self.denominator.measure(view, size)
        self.width = max(self.numerator.width, self.denominator.width) + pad * 2
        self.height = self.numerator.height + gap + bar + gap + self.denominator.height
        self.ascent = self.numerator.height + gap + bar / 2

    def draw(self, view, x, y, size):
        pad, gap, bar = _fraction_metrics(size)
        numerator, denominator = self.numerator, self.denominator
        numerator.draw(view, x + (self.width - numerator.width) / 2, y, size)
        denominator.draw(
            view, x + (self.width - denominator.width) / 2,
            y + numerator.height + gap + bar + gap, size,
        )
        view.draw_line(
            x + pad * 0.5, y + self.ascent, x + self.width - pad * 0.5, y + self.ascent, bar
        )


class _PowerNode(_Node):
    """幂：底数与上标的指数。"""

    def __init__(self, base: _RowNode, exponent: _RowNode) -> None:
        self.base = base
        self.exponent = exponent

    def measure(self, view, size):
        small = _small(size)
        self.base.measure(view, size)
        self.exponent.measure(view, small)
        sup_top = self.base.ascent - size * SUP_RAISE - self.exponent.ascent
        top = min(0.0, sup_top) - size * SUP_RESERVE
        bottom = max(
            self.base.height, sup_top + self.exponent.height
        ) + size * SUP_RESERVE
        self.width = self.base.width + size * 0.08 + self.exponent.width
        self.height = bottom - top
        self.ascent = self.base.ascent - top

    def draw(self, view, x, y, size):
        small = _small(size)
        base_top = y + self.ascent - self.base.ascent
        self.base.draw(view, x, base_top, size)
        sup_baseline = base_top + self.base.ascent - size * SUP_RAISE
        self.exponent.draw(
            view, x + self.base.width + size * 0.08,
            sup_baseline - self.exponent.ascent, small,
        )


class _LogNode(_Node):
    """log_a b：log 文字、底数下标、真值。"""

    def __init__(self, label: _TextNode, base: _RowNode, argument: _RowNode) -> None:
        self.label = label
        self.base = base
        self.argument = argument

    def measure(self, view, size):
        small = _small(size)
        self.label.measure(view, size)
        self.base.measure(view, small)
        self.argument.measure(view, size)
        gap = size * 0.08
        self.width = (
            self.label.width + gap + self.base.width + gap + self.argument.width
        )
        self.ascent = max(self.label.ascent, self.argument.ascent)
        sub_top = self.ascent + size * SUB_DROP - self.base.ascent
        self.height = max(
            self.label.height,
            self.argument.height,
            sub_top + self.base.height,
        ) + size * SUB_RESERVE

    def draw(self, view, x, y, size):
        small = _small(size)
        gap = size * 0.08
        self.label.draw(view, x, y + self.ascent - self.label.ascent, size)
        x += self.label.width + gap
        self.base.draw(view, x, y + self.ascent + size * SUB_DROP - self.base.ascent, small)
        x += self.base.width + gap
        self.argument.draw(view, x, y + self.ascent - self.argument.ascent, size)


class _SqrtNode(_Node):
    """根号：根号符号加被开方式。"""

    def __init__(self, radicand: _RowNode) -> None:
        self.radicand = radicand

    def measure(self, view, size):
        self.radicand.measure(view, size)
        lead = size * RADICAL_LEAD
        self.width = lead + self.radicand.width + size * 0.12
        self.height = self.radicand.height + size * 0.18
        self.ascent = self.radicand.ascent + size * 0.12

    def draw(self, view, x, y, size):
        lead = size * RADICAL_LEAD
        view.draw_radical(x, y, lead, self.width, self.height)
        self.radicand.draw(view, x + lead + size * 0.06, y + size * 0.12, size)


class _CallNode(_Node):
    """函数调用：函数名加括号。"""

    def __init__(self, name: str, argument: _RowNode) -> None:
        self.name = name
        self.argument = argument

    def _paren_width(self, height: float, size: int) -> float:
        return max(size * 0.34, height * 0.14)

    def measure(self, view, size):
        font = view.font(size)
        self.label_width = font.measure(self.name)
        self.label_height = font.metrics("linespace")
        self.label_ascent = font.metrics("ascent")
        self.argument.measure(view, size)
        paren = self._paren_width(self.argument.height, size)
        self.paren = paren
        self.width = (
            self.label_width + size * 0.06 + paren * 2 + size * 0.12
            + self.argument.width
        )
        self.height = max(self.label_height, self.argument.height)
        self.ascent = max(self.label_ascent, self.argument.ascent)

    def draw(self, view, x, y, size):
        view.draw_text(self.name, x, y + self.ascent, size)
        x += self.label_width + size * 0.06
        view.draw_paren(x, y, self.paren, self.height, left=True)
        x += self.paren + size * 0.06
        self.argument.draw(view, x, y + self.ascent - self.argument.ascent, size)
        x += self.argument.width + size * 0.06
        view.draw_paren(x, y, self.paren, self.height, left=False)


def _build_node(row: Row) -> _RowNode:
    children: list[_Node] = []
    for item in row.items:
        if isinstance(item, Text):
            children.append(_TextNode(item.text))
        elif isinstance(item, Fraction):
            children.append(
                _FractionNode(_build_node(item.numerator), _build_node(item.denominator))
            )
        elif isinstance(item, PowerItem):
            children.append(_PowerNode(_build_node(item.base), _build_node(item.exponent)))
        elif isinstance(item, LogItem):
            children.append(
                _LogNode(
                    _TextNode("log"),
                    _build_node(item.base),
                    _build_node(item.argument),
                )
            )
        elif isinstance(item, Sqrt):
            children.append(_SqrtNode(_build_node(item.radicand)))
        elif isinstance(item, CallItem):
            children.append(_CallNode(item.name, _build_node(item.argument)))
    return _RowNode(row, children)


class EditorView(_Painter):
    """把可编辑文档画到画布上：分式上下排列、光标、可点击定位。"""

    def __init__(self, canvas, family: str = "Segoe UI",
                 default_size: int = DEFAULT_SIZE, text_color: str = TEXT_COLOR) -> None:
        super().__init__(canvas, family, default_size, text_color)
        #: 每个光标位置的命中区域：(x, y, 高, 输入位, 位置)
        self.regions: list[tuple] = []
        self.caret_rect: tuple[float, float, float] | None = None
        self.cursor_row: Row | None = None
        self.cursor_index = 0

    def render(self, document: Document, align: str = "right") -> None:
        canvas = self.canvas
        canvas.delete("all")
        self.texts = []
        self.regions = []
        self.caret_rect = None
        self.cursor_row = document.row
        self.cursor_index = document.index

        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width <= 1 or height <= 1:
            return

        node = _build_node(document.root)
        size = self._fit(node, width, height)
        x = width - PADDING - node.width if align == "right" else PADDING
        node.draw(self, x, (height - node.height) / 2, size)

        if self.caret_rect is not None:
            caret_x, caret_y, caret_height = self.caret_rect
            canvas.create_line(
                caret_x, caret_y + 2, caret_x, caret_y + caret_height - 2,
                width=2, fill=self.text_color, tags="caret",
            )

    def hit_test(self, x: float, y: float):
        """返回离点击位置最近的光标位置 (输入位, 位置)；没有可点击区域时返回 None。"""
        best = None
        best_distance = None
        for region_x, region_y, region_height, row, index in self.regions:
            if y < region_y:
                vertical = region_y - y
            elif y > region_y + region_height:
                vertical = y - (region_y + region_height)
            else:
                vertical = 0.0
            distance = abs(x - region_x) + vertical * 2
            if best_distance is None or distance < best_distance:
                best = (row, index)
                best_distance = distance
        return best
