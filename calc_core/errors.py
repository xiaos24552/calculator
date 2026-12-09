"""计算模块的异常定义。异常携带可直接展示给用户的中文提示。"""

from __future__ import annotations


class CalcError(Exception):
    """计算模块所有异常的基类。"""

    default_message = "计算出错"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class ExpressionError(CalcError):
    """算式不完整、括号不匹配或缺少运算符。"""

    default_message = "算式不完整或格式有误"


class NumberFormatError(CalcError):
    """数字格式有误，例如出现两个小数点。"""

    default_message = "数字格式有误"


class DivisionByZeroError(CalcError):
    """除数为零。"""

    default_message = "除数不能为零"
