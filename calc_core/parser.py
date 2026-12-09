"""算式语法分析：把词法单元解析成语法树。

文法（优先级由低到高）：
    expression := term (('+' | '−') term)*
    term       := unary (('×' | '÷') unary)*
    unary      := ('+' | '−') unary | power
    power      := primary ('^' unary)?          # 右结合，指数可带正负号
    primary    := NUMBER | CONSTANT | '(' expression ')'
                | 'log(' expression ';' expression ')'
                | FUNCTION '(' expression ')'

求值与化简在 simplify.py 中完成，这里只负责结构。
"""

from __future__ import annotations

from fractions import Fraction

from .ast import Binary, Call, Constant, Incomplete, Log, Node, Number, Paren, Power, Unary
from .errors import ExpressionError, IncompleteExpressionError, UnsupportedSymbolError
from .tokenizer import (
    DIVIDE,
    MINUS,
    PENDING_SYMBOLS,
    PLUS,
    POWER,
    TIMES,
    Token,
    parse_number,
    tokenize,
)

#: 括号最大嵌套层数，防止异常输入导致递归过深
MAX_PAREN_DEPTH = 64


class _Parser:
    def __init__(self, tokens: list[Token], tolerant: bool = False) -> None:
        self.tokens = tokens
        self.pos = 0
        self.tolerant = tolerant

    def parse(self) -> Node:
        node = self._expression()
        token = self._peek()
        if token is not None:
            if token.kind == "rparen":
                raise ExpressionError("括号不匹配")
            raise ExpressionError("缺少运算符")
        return node

    def _peek(self) -> Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _next(self) -> Token:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def _expect(self, kind: str, message: str) -> Token:
        token = self._peek()
        if token is None or token.kind != kind:
            raise ExpressionError(message)
        return self._next()

    def _expression(self) -> Node:
        node = self._term()
        while True:
            token = self._peek()
            if token is None or token.kind != "operator" or token.text not in (PLUS, MINUS):
                return node
            self._next()
            node = Binary(token.text, node, self._term())

    def _term(self) -> Node:
        node = self._unary()
        while True:
            token = self._peek()
            if token is None or token.kind != "operator" or token.text not in (TIMES, DIVIDE):
                return node
            self._next()
            node = Binary(token.text, node, self._unary())

    def _unary(self) -> Node:
        token = self._peek()
        if token is not None and token.kind == "operator" and token.text in (PLUS, MINUS):
            self._next()
            return Unary(token.text, self._unary())
        return self._power()

    def _power(self) -> Node:
        node = self._primary()
        token = self._peek()
        if token is not None and token.kind == "operator" and token.text == POWER:
            self._next()
            return Power(node, self._unary())  # 右结合：2^3^2 = 2^(3^2)
        return node

    def _primary(self) -> Node:
        token = self._peek()
        if token is None:
            if self.tolerant:
                return Incomplete()
            raise IncompleteExpressionError()
        if token.kind == "number":
            self._next()
            return Number(token.text, parse_number(token.text))
        if token.kind == "constant":
            self._next()
            return Constant(token.text)
        if token.kind == "lparen":
            self._next()
            inner = self._expression()
            closing = self._peek()
            if closing is None:
                if self.tolerant:
                    return Paren(inner)  # 括号还没闭合
                raise ExpressionError("括号不匹配")
            if closing.kind != "rparen":
                # 括号里的算式已经结束，后面却不是右括号：中间少了运算符
                raise ExpressionError("缺少运算符")
            self._next()
            return Paren(inner)
        if token.kind == "log":
            self._next()
            self._expect("lparen", "log 后面缺少左括号")
            base = self._expression()
            self._expect("sep", "log 的底数与真值之间缺少分隔")
            argument = self._expression()
            self._expect("rparen", "log 缺少右括号")
            return Log(base, argument)
        if token.kind == "fn":
            name = self._next().text
            self._expect("lparen", f"{name} 后面缺少左括号")
            argument = self._expression()
            self._expect("rparen", f"{name} 缺少右括号")
            if name == "log2":
                return Log(Number("2", Fraction(2)), argument)
            return Call(name, argument)
        # 运算符或右括号出现在不该出现的位置
        if self.tolerant and self.pos == len(self.tokens) - 1:
            return Incomplete()  # 末尾多打了一个符号，等用户继续输入
        raise ExpressionError("运算符或括号位置有误")


def parse_expression(expression: str, tolerant: bool = False) -> Node:
    """把算式解析成语法树。

    tolerant=True 时允许算式尚未输入完整（结尾停在运算符、括号还没闭合），
    对应位置用 Incomplete 节点占位；真正的格式错误仍然抛异常。
    """
    if expression.count("(") > MAX_PAREN_DEPTH:
        raise ExpressionError("括号嵌套过深")
    tokens = tokenize(expression)
    if not tokens:
        if tolerant:
            return Incomplete()
        raise ExpressionError("请输入算式")
    for token in tokens:
        if token.kind == "pending":
            raise UnsupportedSymbolError(PENDING_SYMBOLS[token.text])
    return _Parser(tokens, tolerant).parse()
