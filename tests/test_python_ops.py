"""Python operators and expressions (v0.40): parsing, typing and errors."""
import pytest

from zylo.domain import ast
from zylo.domain.errors import ZyloError
from zylo.semantics.checker import check
from zylo.syntax.formatter import format_source
from zylo.syntax.parser import parse


def expr(src: str) -> ast.Expr:
    return parse(f"x = {src}\n").body[0].value


def fails(src: str, match: str) -> None:
    with pytest.raises(ZyloError, match=match):
        check(parse(src))


def test_power_is_right_associative_and_binds_tighter_than_minus():
    e = expr("-2 ** 3 ** 2")
    assert isinstance(e, ast.UnaryOp) and e.operand.op == "**"
    inner = e.operand
    assert isinstance(inner.right, ast.BinOp) and inner.right.op == "**"


def test_floor_division_has_the_precedence_of_multiplication():
    e = expr("1 + 7 // 2")
    assert e.op == "+" and e.right.op == "//"


def test_comparisons_chain():
    e = expr("0 < a <= b < 10")
    assert isinstance(e, ast.Compare) and e.ops == ["<", "<=", "<"] and len(e.items) == 4


def test_parenthesised_comparison_does_not_chain():
    e = expr("(a < b) == c")
    assert isinstance(e, ast.BinOp) and e.op == "=="


def test_conditional_expression_nests_to_the_right():
    e = expr("1 if a else 2 if b else 3")
    assert isinstance(e, ast.IfExpr) and isinstance(e.other, ast.IfExpr)


def test_assert_with_message():
    s = parse("assert x > 0, \"positive\"\n").body[0]
    assert isinstance(s, ast.Assert) and isinstance(s.msg, ast.Str)


def test_conditional_branches_must_agree():
    fails("x = 1 if true else \"a\"\n", "same type: int and str")


def test_conditional_needs_a_bool():
    fails("x = 1 if 3 else 2\n", "must be a bool")


def test_chained_comparison_types_each_link():
    fails("x = 1 < 2 < \"a\"\n", "types must match")


def test_power_and_floor_division_need_numbers():
    fails("x = \"a\" ** \"b\"\n", r"`\*\*` is not defined for str")
    fails("x = \"a\" // \"b\"\n", "`//` is not defined for str")


def test_assert_needs_a_bool():
    fails("assert 1\n", "assert needs a bool")


def test_print_named_arguments():
    check(parse("print(1, 2, sep=\", \", end=\"\")\n"))
    fails("print(1, file=\"x\")\n", "sep and end")
    fails("print(1, sep=1)\n", "must be a str")


def test_formatter_keeps_the_new_syntax():
    src = ("x = 2\nx //= 2\nx **= 2\ny = -x ** 2\nz = (-x) ** 2\nok = 0 < x < 10\n"
           "s = \"a\" if ok else \"b\"\nassert ok, \"msg\"\nprint(1, 2, sep=\"\", end=\"\")\n")
    assert format_source(src) == src
