"""计算模块的异常定义。异常携带可直接展示给用户的中文提示。"""

from __future__ import annotations


class CalcError(Exception):
    """计算模块所有异常的基类。"""

    default_message = "计算出错"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class ExpressionError(CalcError):
    """算式格式有误：括号不匹配、缺少运算符等。"""

    default_message = "算式不完整或格式有误"


class IncompleteExpressionError(ExpressionError):
    """算式还没输入完整（例如结尾停在运算符上）。"""

    default_message = "算式不完整"


class NumberFormatError(CalcError):
    """数字格式有误，例如出现两个小数点。"""

    default_message = "数字格式有误"


class DivisionByZeroError(CalcError):
    """除数为零。"""

    default_message = "除数不能为零"


class UnsupportedSymbolError(CalcError):
    """算式中出现了允许输入、但功能尚未开发的符号（如逗号、感叹号）。"""

    default_message = "该符号的功能尚未开发"
