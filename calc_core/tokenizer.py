"""算式词法分析：把字符串拆成数字、常数、运算符、括号与函数。"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .errors import ExpressionError, NumberFormatError, UnsupportedSymbolError

#: 算式中统一使用的运算符（减号使用与界面一致的 U+2212）
PLUS = "+"
MINUS = "−"
TIMES = "×"
DIVIDE = "÷"
POWER = "^"
OPERATOR_CHARS = PLUS + MINUS + TIMES + DIVIDE + POWER

#: 允许出现在算式中的字符
ALLOWED_CHARS = (
    frozenset("0123456789.(),!;^")
    | frozenset(OPERATOR_CHARS)
    | frozenset("πe")
)

#: 允许输入、但功能尚未开发的符号
PENDING_SYMBOLS = {
    ",": "暂不支持逗号",
    "!": "暂不支持感叹号",
    "i": "暂不支持虚数 i",
    "sin": "暂不支持 sin",
    "cos": "暂不支持 cos",
    "tan": "暂不支持 tan",
}

#: 已实现的一元函数
FUNCTIONS = frozenset({"ln", "log2"})

#: 输入别名 -> 标准字符（键盘、全角符号都归一化成统一的显示写法）
CHAR_ALIASES = {
    "+": PLUS,
    "＋": PLUS,
    "-": MINUS,
    "－": MINUS,
    "–": MINUS,
    "—": MINUS,
    "−": MINUS,
    "*": TIMES,
    "＊": TIMES,
    "x": TIMES,
    "X": TIMES,
    "×": TIMES,
    "/": DIVIDE,
    "／": DIVIDE,
    "÷": DIVIDE,
    "(": "(",
    "（": "(",
    ")": ")",
    "）": ")",
    "。": ".",
    "．": ".",
    "，": ",",
    "！": "!",
}

_NUMBER_CHARS = "0123456789."


@dataclass(frozen=True)
class Token:
    """一个词法单元。

    kind 取值：number / constant / operator / lparen / rparen / log / fn /
    sep（对数内部的基与真值分隔符）/ pending（功能待开发的符号）。
    """

    kind: str
    text: str
    position: int


def sanitize(text: str) -> str:
    """把输入归一化成统一写法（全角符号、键盘别名转成标准半角符号）。

    不删除任何字符：用户输入什么就保留什么，无法识别的内容在求值时报错。
    """
    return "".join(CHAR_ALIASES.get(ch, ch) for ch in text)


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


def _canonical(ch: str) -> str:
    """把全角、键盘别名等字符映射为标准字符；未知字符原样返回。"""
    return CHAR_ALIASES.get(ch, ch)


def tokenize(expression: str) -> list[Token]:
    """把算式拆成词法单元。

    输入中的全角符号与键盘别名会先归一化；无法识别的内容会抛出异常。
    """
    tokens: list[Token] = []
    i = 0
    length = len(expression)
    while i < length:
        raw = expression[i]
        ch = _canonical(raw)
        if ch.isspace():
            i += 1
            continue
        if ch in _NUMBER_CHARS:
            start = i
            while i < length and _canonical(expression[i]) in _NUMBER_CHARS:
                i += 1
            text = "".join(_canonical(c) for c in expression[start:i])
            parse_number(text)  # 提前校验数字格式
            tokens.append(Token("number", text, start))
            continue
        if ch.isascii() and ch.isalpha():
            start = i
            while (
                i < length
                and expression[i].isascii()
                and expression[i].isalnum()
            ):
                i += 1
            name = expression[start:i]
            if name == "log":
                tokens.append(Token("log", name, start))
            elif name in FUNCTIONS:
                tokens.append(Token("fn", name, start))
            elif name == "e":
                tokens.append(Token("constant", name, start))
            elif name in PENDING_SYMBOLS:
                raise UnsupportedSymbolError(PENDING_SYMBOLS[name])
            else:
                raise ExpressionError(f"无法识别的标识符：{name}")
            continue
        if ch in OPERATOR_CHARS:
            tokens.append(Token("operator", ch, i))
        elif ch == "(":
            tokens.append(Token("lparen", ch, i))
        elif ch == ")":
            tokens.append(Token("rparen", ch, i))
        elif ch == ";":
            tokens.append(Token("sep", ch, i))
        elif ch == "π":
            tokens.append(Token("constant", ch, i))
        elif ch in PENDING_SYMBOLS:
            raise UnsupportedSymbolError(PENDING_SYMBOLS[ch])
        else:
            raise ExpressionError(f"无法识别的字符：{raw}")
        i += 1
    return tokens
