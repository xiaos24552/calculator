"""算式语法树：化简与界面排版共用同一棵树。"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Number:
    """一个数字字面量。text 保留写法，value 是它的精确有理数值。"""

    text: str
    value: Fraction


@dataclass(frozen=True)
class Constant:
    """常数：π 或 e。"""

    name: str


@dataclass(frozen=True)
class Unary:
    """一元正负号。"""

    op: str
    operand: "Node"


@dataclass(frozen=True)
class Binary:
    """二元运算（加减乘除）。"""

    op: str
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class Power:
    """幂 a^b。根号即指数为 1/2 的幂。"""

    base: "Node"
    exponent: "Node"


@dataclass(frozen=True)
class Log:
    """对数 log_a(b)。"""

    base: "Node"
    argument: "Node"


@dataclass(frozen=True)
class Call:
    """一元函数调用，例如 ln(x)。"""

    name: str
    argument: "Node"


@dataclass(frozen=True)
class Paren:
    """括号。保留用户输入的括号，界面按原样显示。"""

    inner: "Node"


@dataclass(frozen=True)
class Incomplete:
    """算式尚未输入完整的占位节点（只在容错解析时出现）。"""


Node = (
    Number | Constant | Unary | Binary | Power | Log | Call | Paren | Incomplete
)
