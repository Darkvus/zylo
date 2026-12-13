"""Comprehensions, Python lambdas and loop `else` (v0.41): parsing, typing, errors and formatting."""
import pytest

from zylo.domain import ast
from zylo.domain.errors import ZyloError
from zylo.domain.types import INT, STR, DictT, ListT, SetT
from zylo.semantics.checker import check
from zylo.syntax.formatter import format_source
from zylo.syntax.parser import parse


def typed(src: str):
    prog = check(parse("xs = [1, 2, 3]\n" + src))
    return prog.body[1].value.ty


def fails(src: str, match: str) -> None:
    with pytest.raises(ZyloError, match=match):
        check(parse("xs = [1, 2, 3]\n" + src))


def test_comprehension_types():
    assert typed("y = [x * 2 for x in xs if x > 1]\n") == ListT(INT)
    assert typed("y = {x for x in xs}\n") == SetT(INT)
    assert typed("y = {str(x): x for x in xs}\n") == DictT(STR, INT)
    assert typed("y = [str(i + j) for i in xs for j in range(i)]\n") == ListT(STR)


def test_clauses_and_filters_are_parsed():
    e = parse("y = [x for x in a if x > 0 if x < 9 for z in b]\n").body[0].value
    assert isinstance(e, ast.Comp) and len(e.clauses) == 2 and len(e.clauses[0].conds) == 2


def test_conditional_element_is_not_a_filter():
    e = parse("y = [x if x > 0 else 0 for x in a]\n").body[0].value
    assert isinstance(e.elem, ast.IfExpr) and not e.clauses[0].conds


def test_loop_variable_does_not_leak():
    fails("y = [x for x in xs]\nprint(x)\n", "undefined variable 'x'")


def test_filter_must_be_bool():
    fails("y = [x for x in xs if x]\n", "must be a bool|bool")


def test_set_comprehension_needs_a_key_type():
    fails("y = {[x] for x in xs}\n", "set elements must be")


def test_python_lambda_takes_its_types_from_the_context():
    assert typed("y = xs.map(lambda x: x * 2)\n") == ListT(INT)
    fails("f = lambda x: x\n", "needs a type")


def test_loop_else_parses_and_checks():
    prog = check(parse("for x in [1]:\n    break\nelse:\n    print(1)\nwhile false:\n    pass\nelse:\n    print(2)\n"))
    assert prog.body[0].orelse and prog.body[1].orelse


def test_formatter_keeps_the_new_syntax():
    src = ("xs = [1, 2]\ny = [x * 2 for x in xs if x > 0]\nz = {x: str(x) for x in xs}\nw = xs.map(lambda x: x + 1)\n"
           "for x in xs:\n    break\nelse:\n    pass\n")
    assert format_source(src) == src
