"""计算器计算模块（与界面完全解耦）。

界面层只应通过这里导出的接口完成求值、排版与算式编辑，
本包不依赖任何 GUI 框架，可独立测试与复用。
"""

from .ast import (
    Binary,
    Call,
    Constant,
    Incomplete,
    Log,
    Node,
    Number,
    Paren,
    Power,
    Unary,
)
from .document import (
    Call as CallItem,
    Document,
    Fraction,
    Log as LogItem,
    Power as PowerItem,
    Row,
    Sqrt,
    Text,
    document_from_expression,
)
from .errors import (
    CalcError,
    DivisionByZeroError,
    ExpressionError,
    IncompleteExpressionError,
    NumberFormatError,
    UnsupportedSymbolError,
)
from .formatter import decimal_info, format_exact, format_node
from .parser import parse_expression
from .session import CalculatorSession, HistoryEntry
from .simplify import evaluate_expression, exact_log, exact_power, simplify
from .tokenizer import sanitize, tokenize

__all__ = [
    "Binary",
    "CalcError",
    "CalculatorSession",
    "Call",
    "CallItem",
    "Constant",
    "Document",
    "DivisionByZeroError",
    "ExpressionError",
    "Fraction",
    "HistoryEntry",
    "Incomplete",
    "IncompleteExpressionError",
    "Log",
    "LogItem",
    "Node",
    "Number",
    "NumberFormatError",
    "Paren",
    "Power",
    "PowerItem",
    "Row",
    "Sqrt",
    "Text",
    "Unary",
    "UnsupportedSymbolError",
    "decimal_info",
    "document_from_expression",
    "evaluate_expression",
    "exact_log",
    "exact_power",
    "format_exact",
    "format_node",
    "parse_expression",
    "sanitize",
    "simplify",
    "tokenize",
]
