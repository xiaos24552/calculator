"""算式词法分析：把字符串拆成数字、运算符与括号。"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .errors import ExpressionError, NumberFormatError

#: 算式中统一使用的运算符（减号使用与界面一致的 U+2212）
OPERATOR_CHARS = "+−×÷"

#: 允许出现在算式中的字符
ALLOWED_CHARS = frozenset("0123456789.()") | frozenset(OPERATOR_CHARS)

#: 输入别名 -> 标准字符（键盘、粘贴、全角符号都归一化）
CHAR_ALIASES = {
    "+": "+",
    "＋": "+",
    "-": "−",
    "－": "−",
    "–": "−",
    "—": "−",
    "−": "−",
    "*": "×",
    "＊": "×",
    "x": "×",
    "X": "×",
    "×": "×",
    "/": "÷",
    "／": "÷",
    "÷": "÷",
    "(": "(",
    "（": "(",
    ")": ")",
    "）": ")",
}

_NUMBER_CHARS = "0123456789."


@dataclass(frozen=True)
class Token:
    """一个词法单元。kind 取值：number / operator / lparen / rparen。"""

    kind: str
    text: str
    position: int


def sanitize(text: str) -> str:
    """把任意输入清洗成合法算式片段：别名归一化，丢弃非法字符。"""
    out: list[str] = []
    for ch in text:
        ch = CHAR_ALIASES.get(ch, ch)
        if ch in ALLOWED_CHARS:
            out.append(ch)
    return "".join(out)


def parse_number(text: str) -> Fraction:
    """把十进制数字文本精确转换为有理数（0.1 -> 1/10，不经过浮点）。"""
    if text.count(".") > 1:
        raise NumberFormatError("数字中有多余的小数点")
    if not any(ch.isdigit() for ch in text):
        raise NumberFormatError("数字格式有误")
    if text.startswith("."):
        text = "0" + text
    if text.endswith("."):
        text = text + "0"
    return Fraction(text)


def tokenize(expression: str) -> list[Token]:
    """把算式拆成词法单元；无法识别的字符会抛出 ExpressionError。"""
    tokens: list[Token] = []
    i = 0
    length = len(expression)
    while i < length:
        ch = expression[i]
        if ch.isspace():
            i += 1
            continue
        if ch in _NUMBER_CHARS:
            start = i
            while i < length and expression[i] in _NUMBER_CHARS:
                i += 1
            text = expression[start:i]
            parse_number(text)  # 提前校验数字格式
            tokens.append(Token("number", text, start))
            continue
        if ch in OPERATOR_CHARS:
            tokens.append(Token("operator", ch, i))
        elif ch == "(":
            tokens.append(Token("lparen", ch, i))
        elif ch == ")":
            tokens.append(Token("rparen", ch, i))
        else:
            raise ExpressionError(f"无法识别的字符：{ch}")
        i += 1
    return tokens
