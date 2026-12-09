"""算式语法分析与求值。

全程使用 fractions.Fraction 做精确有理数运算，不产生任何浮点误差，
因此 1÷3 的结果就是 1/3，而不是 0.3333333。

文法（优先级由低到高）：
    expression := term (('+' | '−') term)*
    term       := unary (('×' | '÷') unary)*
    unary      := ('+' | '−') unary | primary
    primary    := NUMBER | '(' expression ')'
"""

from __future__ import annotations

from fractions import Fraction

from .errors import DivisionByZeroError, ExpressionError
from .tokenizer import Token, parse_number, tokenize

#: 括号最大嵌套层数，防止异常输入导致递归过深
MAX_PAREN_DEPTH = 64


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def parse(self) -> Fraction:
        value = self._expression()
        token = self._peek()
        if token is not None:
            if token.kind == "rparen":
                raise ExpressionError("括号不匹配")
            raise ExpressionError("缺少运算符")
        return value

    def _peek(self) -> Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _next(self) -> Token:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def _expression(self) -> Fraction:
        value = self._term()
        while True:
            token = self._peek()
            if token is None or token.kind != "operator" or token.text not in ("+", "−"):
                return value
            self._next()
            right = self._term()
            value = value + right if token.text == "+" else value - right

    def _term(self) -> Fraction:
        value = self._unary()
        while True:
            token = self._peek()
            if token is None or token.kind != "operator" or token.text not in ("×", "÷"):
                return value
            self._next()
            right = self._unary()
            if token.text == "×":
                value = value * right
            else:
                if right == 0:
                    raise DivisionByZeroError()
                value = value / right

    def _unary(self) -> Fraction:
        token = self._peek()
        if token is not None and token.kind == "operator" and token.text in ("+", "−"):
            self._next()
            value = self._unary()
            return -value if token.text == "−" else value
        return self._primary()

    def _primary(self) -> Fraction:
        token = self._peek()
        if token is None:
            raise ExpressionError("算式不完整")
        if token.kind == "number":
            self._next()
            return parse_number(token.text)
        if token.kind == "lparen":
            self._next()
            value = self._expression()
            closing = self._peek()
            if closing is None or closing.kind != "rparen":
                raise ExpressionError("括号不匹配")
            self._next()
            return value
        raise ExpressionError("运算符或括号位置有误")


def evaluate_expression(expression: str) -> Fraction:
    """计算算式的精确有理数结果。出错时抛出 CalcError 的子类。"""
    if expression.count("(") > MAX_PAREN_DEPTH:
        raise ExpressionError("括号嵌套过深")
    tokens = tokenize(expression)
    if not tokens:
        raise ExpressionError("请输入算式")
    return _Parser(tokens).parse()
