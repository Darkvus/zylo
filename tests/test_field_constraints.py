"""`field(...)` on struct fields (v0.37): parsing, type checks and what the checker keeps on the field."""
import pytest

from zylo.domain import ast
from zylo.domain.errors import ZyloError
from zylo.semantics.checker import check
from zylo.syntax.parser import parse


def checked(src: str) -> ast.Program:
    return check(parse(src))


def fails(src: str, match: str) -> None:
    with pytest.raises(ZyloError, match=match):
        checked(src)


def fields(prog: ast.Program) -> list[ast.Field]:
    return next(s for s in prog.body if isinstance(s, ast.StructDef)).fields


def test_field_marker_keeps_default_limits_and_description():
    prog = checked('struct P:\n    name: str = field(min_length=2, description="Name")\n'
                   '    age: int = field(0, ge=0, lt=50)\np = P("ab")\nprint(p.age)\n')
    name, age = fields(prog)
    assert name.default is None and name.limits == {"min_length": 2} and name.doc == "Name"
    assert isinstance(age.default, ast.Int) and age.limits == {"ge": 0, "lt": 50}


def test_written_doc_string_wins_over_description():
    prog = checked('struct P:\n    age: int = field(0, ge=0, description="from marker")\n    "written"\n')
    assert fields(prog)[0].doc == "written"


def test_required_field_after_default_is_an_error():
    fails("struct P:\n    a: int = 1\n    b: str = field(min_length=1)\n", "has no default but follows 'a'")


def test_length_limit_on_int_is_an_error():
    fails("struct P:\n    a: int = field(0, min_length=1)\n", "min_length constrains a str, but field 'a' is int")


def test_number_limit_on_str_is_an_error():
    fails('struct P:\n    a: str = field("x", ge=1)\n', "ge constrains an int or float, but field 'a' is str")


def test_fractional_limit_on_int_is_an_error():
    fails("struct P:\n    a: int = field(0, ge=0.5)\n", "must be a whole number")


def test_non_literal_limit_is_an_error():
    fails("n = 3\nstruct P:\n    a: int = field(0, ge=n)\n", "must be a number literal")


def test_unknown_argument_is_an_error():
    fails("struct P:\n    a: int = field(0, minimum=1)\n", "unknown argument 'minimum'")


def test_field_outside_a_struct_is_an_error():
    fails("x = field(1)\n", r"field\(\.\.\.\) can only be the default of a struct field")


def test_field_marker_in_a_parameter_is_not_allowed():
    fails("fn f(a: int = field(1)) -> int:\n    return a\n", r"field\(\.\.\.\) goes in the default of a struct field")


def test_a_user_function_named_field_is_still_callable():
    checked("fn field(x: int) -> int:\n    return x\nprint(field(1))\n")
