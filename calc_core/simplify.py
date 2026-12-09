"""化简：按规则把算式化简成能直接表示的结果。

规则（递归适用，直到不能再化简）：
  * 幂 a^b：a 为 1 时结果为 1；a^b 是整数且小于十万时输出该整数；
    其余情况保留原表达式（子式仍会递归化简）。
  * 根号就是 0.5 次方：能开根（结果是整数且小于十万）时输出，否则不化简。
  * 对数 log_a(b)：先把 a、b 自身的指数提出来；结果能化成有理数时直接输出，
    否则输出 ln(b)/ln(a) 的形式。
  * a^(log_a c) 化简为 c。

全程使用有理数，不产生浮点误差。
"""

from __future__ import annotations

from fractions import Fraction

from .ast import Binary, Call, Constant, Incomplete, Log, Node, Number, Paren, Power, Unary
from .errors import DivisionByZeroError
from .formatter import format_exact
from .parser import parse_expression
from .tokenizer import DIVIDE, MINUS, PLUS, TIMES

#: 幂运算结果超过这个值就不再化成整数
MAX_POWER_RESULT = 100000
_MAX_EXPONENT = 64
_MAX_ROOT = 64
_MAX_LOG_ROOT = 4
_MAX_LOG_POWER = 32
_MAX_LOG_OPERAND = 10 ** 9


def _number(value: Fraction) -> Number:
    return Number(format_exact(value), value)


def _integer_root(n: int, q: int) -> int | None:
    """n 的 q 次方根（整数），不存在时返回 None。"""
    if n < 0:
        return None
    if n in (0, 1):
        return n
    if n > _MAX_LOG_OPERAND:
        return None
    low, high = 1, n
    while low <= high:
        middle = (low + high) // 2
        power = middle ** q
        if power == n:
            return middle
        if power < n:
            low = middle + 1
        else:
            high = middle - 1
    return None


def _exact_root(value: Fraction, q: int) -> Fraction | None:
    """value 的 q 次方根（有理数），不是有理数时返回 None。"""
    if q <= 0:
        return None
    if q == 1:
        return value
    if value < 0 and q % 2 == 0:
        return None
    sign = -1 if value < 0 else 1
    numerator = _integer_root(abs(value.numerator), q)
    denominator = _integer_root(value.denominator, q)
    if numerator is None or denominator is None:
        return None
    return Fraction(sign * numerator, denominator)


def exact_power(base: Fraction, exponent: Fraction) -> Fraction | None:
    """base ** exponent 的精确有理数值；不是有理数时返回 None。"""
    p, q = exponent.numerator, exponent.denominator
    if abs(p) > _MAX_EXPONENT or q > _MAX_ROOT:
        return None
    if q == 1:
        try:
            return base ** p
        except (OverflowError, ZeroDivisionError):
            return None
    root = _exact_root(base, q)
    if root is None:
        return None
    try:
        return root ** p
    except (OverflowError, ZeroDivisionError):
        return None


def exact_log(base: Fraction, argument: Fraction) -> Fraction | None:
    """log_base(argument) 的精确有理数值；不是有理数时返回 None。"""
    if base <= 0 or base == 1 or argument <= 0:
        return None
    if argument == 1:
        return Fraction(0)
    if base == argument:
        return Fraction(1)
    if base > _MAX_LOG_OPERAND or argument > _MAX_LOG_OPERAND:
        return None
    for q in range(1, _MAX_LOG_ROOT + 1):
        for p in range(-_MAX_LOG_POWER, _MAX_LOG_POWER + 1):
            if p == 0:
                continue
            candidate = Fraction(p, q)
            if exact_power(base, candidate) == argument:
                return candidate
    return None


def simplify(node: Node) -> Node:
    """递归化简语法树，返回有理数或化简后的符号表达式。"""
    if isinstance(node, (Number, Constant, Incomplete)):
        return node
    if isinstance(node, Paren):
        return simplify(node.inner)
    if isinstance(node, Unary):
        operand = simplify(node.operand)
        if isinstance(operand, Number):
            value = -operand.value if node.op == MINUS else operand.value
            return _number(value)
        return Unary(node.op, operand)
    if isinstance(node, Binary):
        return _simplify_binary(node, simplify(node.left), simplify(node.right))
    if isinstance(node, Power):
        return _simplify_power_node(node)
    if isinstance(node, Log):
        return _simplify_log(simplify(node.base), simplify(node.argument))
    if isinstance(node, Call):
        return _simplify_call(node.name, simplify(node.argument))
    return node


def _simplify_binary(node: Binary, left: Node, right: Node) -> Node:
    if isinstance(left, Number) and isinstance(right, Number):
        if node.op == PLUS:
            return _number(left.value + right.value)
        if node.op == MINUS:
            return _number(left.value - right.value)
        if node.op == TIMES:
            return _number(left.value * right.value)
        if right.value == 0:
            raise DivisionByZeroError()
        return _number(left.value / right.value)
    return Binary(node.op, left, right)


def _unwrap(node: Node) -> Node:
    """脱掉外层括号。"""
    while isinstance(node, Paren):
        node = node.inner
    return node


def _simplify_power_node(node: Power) -> Node:
    base = simplify(node.base)
    exponent = _unwrap(node.exponent)
    # a^(log_a c) → c：必须在指数被化简成 ln 形式之前判断
    if isinstance(exponent, Log) and simplify(_unwrap(exponent.base)) == base:
        return simplify(exponent.argument)
    return _simplify_power(base, simplify(exponent))


def _simplify_power(base: Node, exponent: Node) -> Node:
    # a^(log_a c) → c
    if isinstance(exponent, Log) and exponent.base == base:
        return exponent.argument
    if isinstance(base, Number) and base.value == 1:
        return _number(Fraction(1))
    if isinstance(base, Number) and isinstance(exponent, Number):
        value = exact_power(base.value, exponent.value)
        if (
            value is not None
            and value.denominator == 1
            and abs(value.numerator) < MAX_POWER_RESULT
        ):
            return _number(value)
    return Power(base, exponent)


def _simplify_log(base: Node, argument: Node) -> Node:
    factor = Fraction(1)
    # 先把底数、真值自身的指数提出来：log_{x^p}(y^q) = (q/p)·log_x(y)
    if isinstance(base, Power) and isinstance(base.exponent, Number):
        if base.exponent.value != 0:
            factor /= base.exponent.value
            base = base.base
    if isinstance(argument, Power) and isinstance(argument.exponent, Number):
        factor *= argument.exponent.value
        argument = argument.base

    if isinstance(base, Number) and isinstance(argument, Number):
        value = exact_log(base.value, argument.value)
        if value is not None:
            return _number(value * factor)

    ratio = Binary(DIVIDE, Call("ln", argument), Call("ln", base))
    if factor != 1:
        return Binary(TIMES, _number(factor), ratio)
    return ratio


def _simplify_call(name: str, argument: Node) -> Node:
    if name == "ln":
        if isinstance(argument, Number) and argument.value == 1:
            return _number(Fraction(0))
        if isinstance(argument, Constant) and argument.name == "e":
            return _number(Fraction(1))
        return Call("ln", argument)
    if name == "log2":
        return _simplify_log(_number(Fraction(2)), argument)
    return Call(name, argument)


def evaluate_expression(expression: str) -> Node:
    """解析并化简算式，返回结果节点（Number 表示有理数，其余为符号表达式）。"""
    return simplify(parse_expression(expression))
