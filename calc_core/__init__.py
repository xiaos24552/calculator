"""计算器计算模块（与界面完全解耦）。

界面层只应通过这里导出的接口完成求值与算式编辑，
本包不依赖任何 GUI 框架，可独立测试与复用。
"""

from .errors import CalcError, DivisionByZeroError, ExpressionError, NumberFormatError
from .formatter import decimal_info, format_exact
from .parser import evaluate_expression
from .session import CalculatorSession, HistoryEntry
from .tokenizer import sanitize, tokenize

__all__ = [
    "CalcError",
    "CalculatorSession",
    "DivisionByZeroError",
    "ExpressionError",
    "HistoryEntry",
    "NumberFormatError",
    "decimal_info",
    "evaluate_expression",
    "format_exact",
    "sanitize",
    "tokenize",
]
