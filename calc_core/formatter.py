"""结果的文本化：精确的有理数形式，以及可再次解析的结果文本。"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction

from .ast import Binary, Call, Constant, Log, Node, Number, Paren, Power, Unary
from .tokenizer import MINUS

#: 辅助十进制近似值最多保留的有效数字
MAX_DECIMAL_DIGITS = 12


def _with_minus(text: str, value: Fraction) -> str:
    return MINUS + text if value < 0 else text


def format_exact(value: Fraction) -> str:
    """精确结果：整数输出为整数，其余输出为最简分数（如 1/3、−7/2）。"""
    numerator = abs(value.numerator)
    if value.denominator == 1:
        return _with_minus(str(numerator), value)
    return _with_minus(f"{numerator}/{value.denominator}", value)


def decimal_info(
    value: Fraction, max_digits: int = MAX_DECIMAL_DIGITS
) -> tuple[str, bool] | None:
    """返回 (十进制文本, 是否为精确值)；整数返回 None。

    1/2  -> ("0.5", True)              有限小数，精确
    1/3  -> ("0.333333333333", False)  无限循环小数，仅作参考
    """
    if value.denominator == 1:
        return None

    numerator = abs(value.numerator)
    denominator = value.denominator

    twos = fives = 0
    rest = denominator
    while rest % 2 == 0:
        rest //= 2
        twos += 1
    while rest % 5 == 0:
        rest //= 5
        fives += 1
    terminating = rest == 1
    places = max(twos, fives)

    with localcontext() as ctx:
        ctx.prec = 60
        exact = Decimal(numerator) / Decimal(denominator)
        if terminating and places <= max_digits:
            try:
                text = format(exact.quantize(Decimal(1).scaleb(-places)), "f")
            except Exception:  # 位数过大时退化为近似值
                pass
            else:
                return _with_minus(text, value), True
        ctx.prec = max_digits
        ctx.rounding = ROUND_HALF_UP
        rounded = +exact

    text = format(rounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return _with_minus(text, value), False


def format_node(node: Node) -> str:
    """把结果节点写成可再次解析的算式文本（用于历史记录）。"""
    if isinstance(node, Number):
        return format_exact(node.value)
    if isinstance(node, Constant):
        return node.name
    if isinstance(node, Unary):
        return node.op + format_node(node.operand)
    if isinstance(node, Binary):
        return f"({format_node(node.left)}{node.op}{format_node(node.right)})"
    if isinstance(node, Power):
        return f"({format_node(node.base)})^({format_node(node.exponent)})"
    if isinstance(node, Log):
        return f"log({format_node(node.base)};{format_node(node.argument)})"
    if isinstance(node, Call):
        return f"{node.name}({format_node(node.argument)})"
    if isinstance(node, Paren):
        return f"({format_node(node.inner)})"
    return "?"
