"""可编辑的算式文档：支持直接输入分数、幂、对数、根号与函数。

文档是一棵由“输入位”（Row）组成的树：
  * 每个输入位是一行条目，条目可以是字符（Text）或带输入位的结构（Slot）；
  * 分数有分子、分母两个输入位；幂有底数、指数；log 有底数（下标）与真值；
    根号有被开方式；函数有唯一的参数输入位；
  * 任何一个输入位里都可以再放结构，因此可以递归嵌套；
  * 光标停在某个输入位的某个位置，上下方向键在输入位之间移动。

本模块只描述结构与编辑操作，不做任何计算：
求值时由 to_expression() 生成算式文本，交给解析与化简。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction as Rational

from .ast import Binary as AstBinary
from .ast import Call as AstCall
from .ast import Constant as AstConstant
from .ast import Log as AstLog
from .ast import Node
from .ast import Number as AstNumber
from .ast import Paren as AstParen
from .ast import Power as AstPower
from .ast import Unary as AstUnary
from .parser import parse_expression
from .tokenizer import DIVIDE, MINUS, TIMES, sanitize

_NUMBER_CHARS = frozenset("0123456789.")
_OPERATOR_CHARS = frozenset("+−×÷^(")


@dataclass
class Text:
    """一个字符条目：数字、小数点、运算符或括号。"""

    text: str


@dataclass
class Row:
    """一个输入位：一行有序条目。"""

    items: list = field(default_factory=list)
    parent: "Slot | None" = None
    role: str = "root"


@dataclass
class Slot:
    """带输入位的条目：分数、幂、对数、根号、函数。"""

    #: 所属输入位。设为仅限关键字参数，避免抢占子类字段的位置参数。
    parent_row: "Row | None" = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        for role, row in self.slots().items():
            row.parent = self
            row.role = role

    def slots(self) -> dict[str, Row]:
        raise NotImplementedError


@dataclass
class Fraction(Slot):
    """分数：分子、分母各是一个输入位。"""

    numerator: Row = field(default_factory=Row)
    denominator: Row = field(default_factory=Row)

    def slots(self) -> dict[str, Row]:
        return {"numerator": self.numerator, "denominator": self.denominator}


@dataclass
class Power(Slot):
    """幂：底数与指数（指数显示为上标）。"""

    base: Row = field(default_factory=Row)
    exponent: Row = field(default_factory=Row)

    def slots(self) -> dict[str, Row]:
        return {"base": self.base, "exponent": self.exponent}


@dataclass
class Log(Slot):
    """对数 log_a(b)：底数显示为下标。"""

    base: Row = field(default_factory=Row)
    argument: Row = field(default_factory=Row)

    def slots(self) -> dict[str, Row]:
        return {"base": self.base, "argument": self.argument}


@dataclass
class Sqrt(Slot):
    """根号：被开方式是唯一的输入位。"""

    radicand: Row = field(default_factory=Row)

    def slots(self) -> dict[str, Row]:
        return {"radicand": self.radicand}


@dataclass
class Call(Slot):
    """函数调用，例如 ln(x)。"""

    name: str = ""
    argument: Row = field(default_factory=Row)

    def slots(self) -> dict[str, Row]:
        return {"argument": self.argument}


#: 上下方向键在输入位之间的走向：None 表示跳出到外层
_ABOVE = {
    Fraction: {"numerator": None, "denominator": "numerator"},
    Power: {"base": "exponent", "exponent": None},
    Log: {"argument": "base", "base": None},
    Sqrt: {"radicand": None},
    Call: {"argument": None},
}
_BELOW = {
    Fraction: {"numerator": "denominator", "denominator": None},
    Power: {"base": None, "exponent": "base"},
    Log: {"argument": None, "base": "argument"},
    Sqrt: {"radicand": None},
    Call: {"argument": None},
}
#: 从外层按 ↑ / ↓ 进入相邻条目时进入的输入位
_ENTER_ABOVE = {
    Fraction: "numerator",
    Power: "exponent",
    Log: "base",
    Sqrt: "radicand",
    Call: "argument",
}
_ENTER_BELOW = {
    Fraction: "denominator",
    Power: "base",
    Log: "argument",
    Sqrt: "radicand",
    Call: "argument",
}


def _is_number(item) -> bool:
    return isinstance(item, Text) and item.text in _NUMBER_CHARS


def _is_operand(item) -> bool:
    return _is_number(item) or isinstance(item, Slot)


def _implicit_times(previous, current) -> bool:
    """两个运算数之间没有运算符时按乘法处理（数字与结构、结构与结构）。"""
    if previous is None:
        return False
    if _is_number(previous) and _is_number(current):
        return False  # 同一个数字的连续输入
    return _is_operand(previous) and _is_operand(current)


def _item_expression(item) -> str:
    if isinstance(item, Text):
        return item.text
    if isinstance(item, Fraction):
        return (
            "(" + _row_expression(item.numerator) + DIVIDE
            + _row_expression(item.denominator) + ")"
        )
    if isinstance(item, Power):
        return (
            "(" + _row_expression(item.base) + ")^("
            + _row_expression(item.exponent) + ")"
        )
    if isinstance(item, Log):
        return (
            "log(" + _row_expression(item.base) + ";"
            + _row_expression(item.argument) + ")"
        )
    if isinstance(item, Sqrt):
        return "(" + _row_expression(item.radicand) + ")^(1÷2)"
    if isinstance(item, Call):
        return item.name + "(" + _row_expression(item.argument) + ")"
    return ""


def _row_expression(row: Row) -> str:
    """把一个输入位转成算式文本。

    结构整体加括号保证优先级；两个运算数之间没有运算符时补上乘号——
    只影响求值，不改动用户输入的内容。
    """
    parts: list[str] = []
    previous = None
    for item in row.items:
        if _implicit_times(previous, item):
            parts.append(TIMES)
        parts.append(_item_expression(item))
        previous = item
    return "".join(parts)


def _row_complete(row: Row) -> bool:
    for item in row.items:
        if isinstance(item, Slot):
            for child in item.slots().values():
                if not child.items or not _row_complete(child):
                    return False
    return True


def _fix_parents(row: Row) -> None:
    """补全条目与输入位的归属关系（还原文档时使用）。"""
    for item in row.items:
        if isinstance(item, Slot):
            item.parent_row = row
            for child in item.slots().values():
                _fix_parents(child)


def _unwrap(node: Node) -> Node:
    """脱掉外层括号。"""
    while isinstance(node, AstParen):
        node = node.inner
    return node


def _is_half_exponent(node: Node) -> bool:
    """指数是否恰为 1/2（根号）。指数可能是数字 1/2，也可能是 1÷2。"""
    node = _unwrap(node)
    if isinstance(node, AstNumber):
        return node.value == Rational(1, 2)
    if isinstance(node, AstBinary) and node.op == DIVIDE:
        if isinstance(node.left, AstNumber) and isinstance(node.right, AstNumber):
            if node.right.value == 0:
                return False
            return node.left.value / node.right.value == Rational(1, 2)
    return False


def _items_from_node(node: Node) -> list:
    """把语法树还原成条目列表。"""
    if isinstance(node, AstNumber):
        return [Text(ch) for ch in node.text]
    if isinstance(node, AstConstant):
        return [Text(node.name)]
    if isinstance(node, AstParen):
        return [Text("(")] + _items_from_node(node.inner) + [Text(")")]
    if isinstance(node, AstUnary):
        return [Text(node.op)] + _items_from_node(node.operand)
    if isinstance(node, AstBinary):
        if node.op == DIVIDE:
            return [
                Fraction(
                    Row(_items_from_node(node.left)),
                    Row(_items_from_node(node.right)),
                )
            ]
        return (
            _items_from_node(node.left)
            + [Text(node.op)]
            + _items_from_node(node.right)
        )
    if isinstance(node, AstPower):
        exponent = node.exponent
        if _is_half_exponent(exponent):
            return [Sqrt(Row(_items_from_node(node.base)))]
        return [
            Power(
                Row(_items_from_node(node.base)),
                Row(_items_from_node(exponent)),
            )
        ]
    if isinstance(node, AstLog):
        return [
            Log(
                Row(_items_from_node(node.base)),
                Row(_items_from_node(node.argument)),
            )
        ]
    if isinstance(node, AstCall):
        return [Call(node.name, Row(_items_from_node(node.argument)))]
    return []


def document_from_expression(expression: str) -> "Document":
    """把算式文本还原成文档（除法还原为分数、1/2 次方还原为根号）。"""
    document = Document()
    document.root.items = _items_from_node(parse_expression(expression))
    _fix_parents(document.root)
    document.row = document.root
    document.index = len(document.root.items)
    return document


class Document:
    """一份可编辑的算式文档。"""

    def __init__(self) -> None:
        self.root = Row()
        self.row: Row = self.root
        self.index = 0

    # ---------------------------------------------------------------- 查询

    def is_empty(self) -> bool:
        return not self.root.items

    def is_complete(self) -> bool:
        return _row_complete(self.root)

    def to_expression(self) -> str:
        """生成用于求值的算式文本。"""
        return _row_expression(self.root)

    # ---------------------------------------------------------------- 光标

    def set_cursor(self, row: Row, index: int) -> None:
        self.row = row
        self.index = max(0, min(int(index), len(row.items)))

    def move_home(self) -> None:
        self.index = 0

    def move_end(self) -> None:
        self.index = len(self.row.items)

    def move_left(self) -> None:
        if self.index > 0:
            self.index -= 1
            return
        self._exit(before=True)

    def move_right(self) -> None:
        if self.index < len(self.row.items):
            self.index += 1
            return
        self._exit(before=False)

    def move_up(self) -> None:
        item = self.row.parent
        if item is None:
            target = self._adjacent_slot()
            if target is not None:
                self._enter(getattr(target, _ENTER_ABOVE[type(target)]))
            return
        role = _ABOVE[type(item)].get(self.row.role)
        if role is None:
            self._exit(before=True)
        else:
            self._enter(getattr(item, role))

    def move_down(self) -> None:
        item = self.row.parent
        if item is None:
            target = self._adjacent_slot()
            if target is not None:
                self._enter(getattr(target, _ENTER_BELOW[type(target)]))
            return
        role = _BELOW[type(item)].get(self.row.role)
        if role is None:
            self._exit(before=False)
        else:
            self._enter(getattr(item, role))

    # ---------------------------------------------------------------- 编辑

    def insert_text(self, text: str) -> None:
        """在光标处原样插入字符（只做全角/别名归一化，不改写其他内容）。"""
        for ch in sanitize(text):
            if ch in "\r\n\t":
                continue
            self._insert_item(Text(ch))

    def insert_fraction(self) -> None:
        """插入一个空分数，光标进入分子。"""
        fraction = Fraction()
        self._insert_item(fraction)
        self.row = fraction.numerator
        self.index = 0

    def insert_power(self) -> None:
        """插入幂：光标前的运算数作为底数，光标进入指数。"""
        taken = self._take_preceding_operand()
        power = Power(Row(taken), Row())
        for item in taken:
            if isinstance(item, Slot):
                item.parent_row = power.base
        self._insert_item(power)
        self.row = power.exponent if taken else power.base
        self.index = 0

    def insert_sqrt(self) -> None:
        """插入根号：光标前的运算数作为被开方式。"""
        taken = self._take_preceding_operand()
        root = Sqrt(Row(taken))
        for item in taken:
            if isinstance(item, Slot):
                item.parent_row = root.radicand
        self._insert_item(root)
        self.row = root.radicand
        self.index = len(root.radicand.items)

    def insert_log(self) -> None:
        """插入 log_a b：光标先进入底数（下标）。"""
        log = Log()
        self._insert_item(log)
        self.row = log.base
        self.index = 0

    def insert_log2(self) -> None:
        """插入以 2 为底的对数，光标进入真值。"""
        log = Log(Row([Text("2")]), Row())
        self._insert_item(log)
        self.row = log.argument
        self.index = 0

    def insert_call(self, name: str) -> None:
        """插入函数调用，光标进入参数。"""
        call = Call(name, Row())
        self._insert_item(call)
        self.row = call.argument
        self.index = 0

    def backspace(self) -> None:
        if self.index > 0:
            del self.row.items[self.index - 1]
            self.index -= 1
            return
        item = self.row.parent
        if item is None or self.row.items:
            return  # 顶层或输入位里还有内容：不动
        self._remove_slot(item)  # 空的输入位：删掉整个结构

    def delete_forward(self) -> None:
        if self.index < len(self.row.items):
            del self.row.items[self.index]
            return
        item = self.row.parent
        if item is None or self.row.items:
            return
        self._remove_slot(item)

    def clear(self) -> None:
        self.root = Row()
        self.row = self.root
        self.index = 0

    def clear_entry(self) -> None:
        """清空光标所在的输入位（顶层则清空整个算式）。"""
        self.row.items = []
        self.index = 0

    def toggle_sign(self) -> None:
        """切换光标前那个数字的正负号。"""
        items = self.row.items
        end = self.index
        start = end
        while start > 0 and _is_number(items[start - 1]):
            start -= 1
        if start == end:
            self._insert_item(Text(MINUS))  # 光标前没有数字：直接插入负号
            return
        if start > 0 and isinstance(items[start - 1], Text) and items[start - 1].text == MINUS:
            before = items[start - 2] if start >= 2 else None
            if before is None or (
                isinstance(before, Text) and before.text in _OPERATOR_CHARS
            ):
                del items[start - 1]  # 前面是一元负号：去掉它
                self.index -= 1
                return
        items.insert(start, Text(MINUS))
        self.index += 1

    # ---------------------------------------------------------------- 内部工具

    def _insert_item(self, item) -> None:
        if isinstance(item, Slot):
            item.parent_row = self.row
        self.row.items.insert(self.index, item)
        self.index += 1

    def _take_preceding_operand(self) -> list:
        """取出光标前的一个运算数（连续数字或一个结构），用于作为底数/被开方式。"""
        items = self.row.items
        if self.index == 0:
            return []
        previous = items[self.index - 1]
        if _is_number(previous):
            start = self.index
            while start > 0 and _is_number(items[start - 1]):
                start -= 1
            taken = items[start:self.index]
            del items[start:self.index]
            self.index = start
            return taken
        if isinstance(previous, Slot):
            del items[self.index - 1]
            self.index -= 1
            previous.parent_row = None
            return [previous]
        return []

    def _enter(self, row: Row) -> None:
        self.row = row
        self.index = min(self.index, len(row.items))

    def _exit(self, before: bool) -> None:
        """从结构的输入位退出到它的外层输入位。"""
        item = self.row.parent
        if item is None or item.parent_row is None:
            return
        parent_row = item.parent_row
        position = parent_row.items.index(item)
        self.row = parent_row
        self.index = position if before else position + 1

    def _remove_slot(self, item: Slot) -> None:
        parent_row = item.parent_row
        if parent_row is None:
            return
        position = parent_row.items.index(item)
        del parent_row.items[position]
        self.row = parent_row
        self.index = position

    def _adjacent_slot(self) -> Slot | None:
        """光标紧邻的结构条目（先看光标前，再看光标后）。"""
        items = self.row.items
        if self.index > 0 and isinstance(items[self.index - 1], Slot):
            return items[self.index - 1]
        if self.index < len(items) and isinstance(items[self.index], Slot):
            return items[self.index]
        return None
