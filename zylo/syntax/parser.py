"""Parser: tokens to a syntax tree.

A hand-written recursive-descent parser. Statements are dispatched on their leading keyword; expressions use
precedence climbing. It knows the grammar only: whether names and types exist is the checker's concern.
"""

import copy
import dataclasses

from zylo.domain import ast
from zylo.domain.builtins import TYPE_ARG_BUILTINS
from zylo.domain.errors import ZyloError
from zylo.syntax.lexer import Token, tokenize, unescape

# precedence: higher binds tighter. `not` is unary and handled in parse_unary.
PRECEDENCE = {
    "or": 1,
    "and": 2,
    "==": 3, "!=": 3,
    "<": 4, ">": 4, "<=": 4, ">=": 4,
    "in": 4, "not in": 4,
    "+": 5, "-": 5,
    "*": 6, "/": 6, "%": 6, "//": 6,
}
COMPARISONS = {"==", "!=", "<", ">", "<=", ">="}
NOT_PREC = 3  # `not a == b` is `not (a == b)`
IS_PREC = 3  # `x is some and y` is `(x is some) and y`
IS_KINDS = {"some", "none", "ok", "err"}
AUG_OPS = {"+=": "+", "-=": "-", "*=": "*", "/=": "/", "%=": "%", "//=": "//", "**=": "**"}
KIND_NAMES = {
    "NEWLINE": "end of line", "EOF": "end of file", "INDENT": "indentation",
    "DEDENT": "end of block", "IDENT": "a name", "INT": "an integer",
    "FLOAT": "a decimal", "STR": "a string",
}


def describe(tok: Token) -> str:
    """Describe a token for an error message.

    Args:
        tok: The token that was found.

    Returns:
        Its text in quotes, or a readable name such as "end of line" for tokens without text.
    """
    return repr(tok.value) if tok.value else KIND_NAMES.get(tok.kind, tok.kind)


BUILTIN_TYPE_NAMES = {"int", "float", "bool", "str", "list", "set", "dict", "tuple", "Cell", "Result", "fn"}


def typey(t: ast.TypeRef) -> bool:
    """Whether a type could not be mistaken for a variable: a built-in type name or a capitalised name.

    Args:
        t: A parsed type.

    Returns:
        True for `int`, `list[str]`, `Shape`, `mod.Shape`, `T?`..., False for a lowercase user name such as `point`.
    """
    if t.name in BUILTIN_TYPE_NAMES or t.name == "?":
        ok = True
    else:
        last = t.name.replace("\u00b7", ".").rsplit(".", 1)[-1]
        ok = last[:1].isupper()
    return ok and all(typey(a) for a in t.args) and (t.ret is None or typey(t.ret))


def builtin_only(t: ast.TypeRef) -> bool:
    """Whether a parsed type is made only of built-in type names: `int`, `list[str]`, `(int, bool)`, `T?`."""
    ok = t.name in BUILTIN_TYPE_NAMES or t.name == "?"
    return ok and all(builtin_only(a) for a in t.args) and (t.ret is None or builtin_only(t.ret))


class Parser:
    """Recursive-descent parser over a token list.

    Use `parse()` rather than this class directly.
    """
    def __init__(self, tokens: list[Token], collect: bool = False):
        """Create a parser.

        Args:
            tokens: The token list produced by `tokenize`.
            collect: Recover from a syntax error, remember it in `errors` and go on with the next statement, instead
                of raising on the first one.
        """
        self.toks = tokens
        self.pos = 0
        self.depth = 0  # how many INDENTs are open: needed to find the end of a bad statement
        self.errors: list[ZyloError] = []
        self.collect = collect
        # names this file declares with type parameters: `name[...]` after them is always a list of type arguments
        self.generics = {tokens[i + 1].value for i in range(len(tokens) - 2)
                         if tokens[i].kind == "KW" and tokens[i].value in ("fn", "struct", "enum")
                         and tokens[i + 1].kind == "IDENT" and tokens[i + 2].kind == "OP" and tokens[i + 2].value == "["}

    # ---- helpers -------------------------------------------------------------

    @property
    def cur(self) -> Token:
        """The token being looked at."""
        return self.toks[self.pos]

    def peek(self, offset: int = 1) -> Token:
        """Look ahead without consuming.

        Args:
            offset: How many tokens ahead (1 is the next one).

        Returns:
            That token, or the last token if it is past the end.
        """
        return self.toks[min(self.pos + offset, len(self.toks) - 1)]

    def advance(self) -> Token:
        """Consume and return the current token."""
        tok = self.cur
        self.pos += 1
        if tok.kind == "INDENT":
            self.depth += 1
        elif tok.kind == "DEDENT":
            self.depth -= 1
        return tok

    def recover(self, depth: int) -> None:
        """Skip to the end of the statement that failed, so parsing can continue.

        A statement ends at the NEWLINE that returns to `depth`; if that line opens an indented block (the failed
        statement was a block header) the whole block is skipped too.

        Args:
            depth: The indentation depth of the statement that failed.
        """
        start = self.pos
        prev = self.toks[self.pos - 1] if self.pos else None
        if prev is not None and prev.kind == "NEWLINE" and self.depth == depth and not self.check("INDENT"):
            return  # the error was found after the end of the line had already been consumed
        while not self.check("EOF"):
            if self.depth == depth and self.check("DEDENT") and self.pos > start:
                return  # the enclosing block ends here; leave its DEDENT for the caller
            tok = self.advance()
            if tok.kind == "NEWLINE" and self.depth == depth and not self.check("INDENT"):
                return
            if tok.kind == "DEDENT" and self.depth == depth:
                return
        if self.pos == start and not self.check("EOF"):
            self.advance()

    def check(self, kind: str, value: str | None = None) -> bool:
        """Test the current token.

        Args:
            kind: Expected token kind.
            value: Expected text, or None to accept any.

        Returns:
            True if the current token matches.
        """
        tok = self.cur
        return tok.kind == kind and (value is None or tok.value == value)

    def match(self, kind: str, value: str | None = None) -> Token | None:
        """Consume the current token if it matches.

        Args:
            kind: Expected token kind.
            value: Expected text, or None to accept any.

        Returns:
            The consumed token, or None when it did not match.
        """
        return self.advance() if self.check(kind, value) else None

    def expect(self, kind: str, value: str | None = None) -> Token:
        """Consume the current token, which must match.

        Args:
            kind: Expected token kind.
            value: Expected text, or None to accept any.

        Returns:
            The consumed token.

        Raises:
            ZyloError: If the current token does not match.
        """
        tok = self.cur
        if tok.kind != kind or (value is not None and tok.value != value):
            want = repr(value) if value else KIND_NAMES.get(kind, kind)
            raise ZyloError(f"expected {want}, found {describe(tok)}", tok.line, tok.col)
        return self.advance()

    # ---- program and blocks -------------------------------------------------------

    def parse_program(self) -> ast.Program:
        """Parse a whole module.

        Returns:
            The program: every top-level statement in order.
        """
        body = []
        while not self.check("EOF"):
            self.parse_one(body, 0)
        return ast.Program(body, line=1, col=1)

    def parse_one(self, body: list[ast.Stmt], depth: int) -> None:
        """Parse one statement into `body`; in collecting mode a syntax error is recorded and skipped.

        Args:
            body: The statement list being built.
            depth: The indentation depth the statement is at.
        """
        try:
            if self.check("OP", "@"):
                body.extend(self.parse_decorated())
            else:
                body.append(self.parse_stmt())
        except ZyloError as e:
            if not self.collect:
                raise
            self.errors.append(e)
            self.recover(depth)

    def parse_decorated(self) -> list[ast.Stmt]:
        """Parse `@target.method(args)` lines and the top-level `fn` below them, as sugar.

        Each decorator becomes the statement `target.method(args, endpoint(f))` placed after the function, in the order
        the decorators are written. The `endpoint(f)` argument goes after the last positional argument and before the
        named ones. The decorators are also kept on the function (`FnDef.decorators`) for the formatter.

        Returns:
            The function followed by one statement per decorator.

        Raises:
            ZyloError: If the decorator is not a call, is not at the top level, or is not followed by a `fn`.
        """
        if self.depth > 0:
            raise ZyloError("decorators are only allowed on top-level functions", self.cur.line, self.cur.col)
        decorators: list[tuple[Token, ast.Expr]] = []
        while self.check("OP", "@"):
            at = self.advance()
            expr = self.parse_expr()
            if not isinstance(expr, (ast.Call, ast.MethodCall)):
                raise ZyloError("a decorator is a call: `@target.method(args)` or `@name(args)`", at.line, at.col)
            self.expect("NEWLINE")
            decorators.append((at, expr))
        if not self.check("KW", "fn") or self.peek().kind != "IDENT":
            raise ZyloError("a decorator must be followed by a function (`fn name(...)`)", decorators[0][0].line, decorators[0][0].col)
        fn = self.parse_fn()
        fn.decorators = [d for _, d in decorators]
        out: list[ast.Stmt] = [fn]
        for at, d in decorators:
            call = copy.deepcopy(d)
            # a success status written on the decorator (`status=201`) is also the endpoint's: copied, not moved
            moved = [copy.deepcopy(n) for n in call.named if n.name == "status" and isinstance(n.value, ast.Int)
                     and 200 <= n.value.value <= 299]
            call.args.append(ast.Call("endpoint", [ast.Name(fn.name, line=at.line, col=at.col)], named=moved,
                                      line=at.line, col=at.col))
            out.append(ast.ExprStmt(call, sugar=True, line=at.line, col=at.col))
        return out

    def parse_block(self) -> list[ast.Stmt]:
        """Parse `: NEWLINE INDENT statements DEDENT`.

        Returns:
            The statements of the indented block.

        Raises:
            ZyloError: If the block is missing or never closed.
        """
        self.expect("OP", ":")
        self.expect("NEWLINE")
        if not self.check("INDENT"):
            raise ZyloError("expected an indented block", self.cur.line, self.cur.col)
        self.advance()
        body = []
        depth = self.depth
        while not self.check("DEDENT"):
            if self.check("EOF"):
                raise ZyloError("unclosed block", self.cur.line, self.cur.col)
            self.parse_one(body, depth)
        self.expect("DEDENT")
        return body

    # ---- statements ---------------------------------------------------------------

    def parse_stmt(self) -> ast.Stmt:
        """Parse one statement, dispatching on its leading keyword.

        Returns:
            The statement node.
        """
        tok = self.cur
        if tok.kind == "INDENT":
            raise ZyloError("unexpected indentation", tok.line, tok.col)
        if tok.kind == "KW":
            match tok.value:
                case "fn" if self.peek().kind != "IDENT":
                    return self.parse_simple()  # an anonymous function used as an expression
                case "fn" if self.depth > 0:
                    return self.parse_local_fn()
                case "fn":
                    return self.parse_fn()
                case "extern":
                    self.advance()
                    if not self.check("KW", "fn"):
                        raise ZyloError("expected 'fn' after 'extern'", self.cur.line, self.cur.col)
                    return self.parse_fn(extern=True)
                case "struct":
                    return self.parse_struct()
                case "trait":
                    return self.parse_trait()
                case "enum":
                    return self.parse_enum()
                case "match":
                    return self.parse_match()
                case "import":
                    return self.parse_import()
                case "from":
                    return self.parse_from_import()
                case "pub":
                    return self.parse_pub()
                case "const":
                    return self.parse_const()
                case "if":
                    return self.parse_if()
                case "while":
                    return self.parse_while()
                case "for":
                    return self.parse_for()
                case "return":
                    return self.parse_return()
                case "break" | "continue":
                    self.advance()
                    self.expect("NEWLINE")
                    cls = ast.Break if tok.value == "break" else ast.Continue
                    return cls(line=tok.line, col=tok.col)
                case "pass":
                    self.advance()
                    self.expect("NEWLINE")
                    return ast.Pass(line=tok.line, col=tok.col)
                case "assert":
                    self.advance()
                    cond = self.parse_expr()
                    msg = self.parse_expr() if self.match("OP", ",") else None
                    self.expect("NEWLINE")
                    return ast.Assert(cond, msg, line=tok.line, col=tok.col)
                case "else" | "elif":
                    raise ZyloError(f"{tok.value!r} without a preceding 'if'", tok.line, tok.col)
        return self.parse_simple()

    def tuple_tail(self, first: ast.Expr, start: Token) -> ast.Expr:
        """After `first`, a `,` makes a tuple: `a, b, c` (a trailing comma is allowed)."""
        if not self.check("OP", ","):
            return first
        items = [first]
        while self.match("OP", ","):
            if self.check("NEWLINE") or self.check("OP", "=") or self.check("OP", ")"):
                break
            items.append(self.parse_expr())
        if len(items) < 2:
            raise ZyloError("a tuple needs at least 2 elements", start.line, start.col)
        return ast.TupleLit(items, line=start.line, col=start.col)

    def parse_simple(self) -> ast.Stmt:
        """Expression, assignment (`=`, `x: T =`), unpacking (`a, b = ...`) or compound assignment (`+=`)."""
        start = self.cur
        expr = self.tuple_tail(self.parse_expr(), start)
        if isinstance(expr, ast.TupleLit) and self.check("OP", "="):
            if not all(isinstance(t, ast.Name) for t in expr.items):
                raise ZyloError("can only unpack into plain variable names", start.line, start.col)
            self.advance()
            value = self.tuple_tail(self.parse_expr(), start)
            self.expect("NEWLINE")
            return ast.Unpack(expr.items, value, line=start.line, col=start.col)
        if isinstance(expr, ast.Name) and self.check("OP", ":"):
            self.advance()
            ann = self.parse_type()
            self.expect("OP", "=")
            value = self.tuple_tail(self.parse_expr(), start)
            self.expect("NEWLINE")
            return ast.Assign(expr, ann, value, line=start.line, col=start.col)
        if self.check("OP", "="):
            self._check_target(expr, start)
            self.advance()
            value = self.tuple_tail(self.parse_expr(), start)
            self.expect("NEWLINE")
            return ast.Assign(expr, None, value, line=start.line, col=start.col)
        if self.cur.kind == "OP" and self.cur.value in AUG_OPS:
            self._check_target(expr, start)
            op = AUG_OPS[self.advance().value]
            rhs = self.parse_expr()
            self.expect("NEWLINE")
            value = ast.BinOp(op, expr, rhs, line=start.line, col=start.col)
            return ast.Assign(expr, None, value, line=start.line, col=start.col)
        self.expect("NEWLINE")
        return ast.ExprStmt(expr, line=start.line, col=start.col)

    def _check_target(self, expr: ast.Expr, start: Token) -> None:
        if not isinstance(expr, (ast.Name, ast.Index, ast.Attr)):
            raise ZyloError("cannot assign to this expression", start.line, start.col)

    def parse_if(self) -> ast.If:
        """Parse an `if` statement with its `elif` and `else` branches."""
        kw = self.advance()  # `if` o `elif`
        cond = self.parse_expr()
        then = self.parse_block()
        else_: list[ast.Stmt] = []
        if self.check("KW", "elif"):
            else_ = [self.parse_if()]
        elif self.match("KW", "else"):
            else_ = self.parse_block()
        return ast.If(cond, then, else_, line=kw.line, col=kw.col)

    def parse_while(self) -> ast.While:
        """Parse a `while` loop, with an optional `else:` block."""
        kw = self.advance()
        cond = self.parse_expr()
        body = self.parse_block()
        orelse = self.parse_block() if self.match("KW", "else") else []
        return ast.While(cond, body, orelse, line=kw.line, col=kw.col)

    def parse_for(self) -> ast.For:
        """Parse a `for` loop, including tuple unpacking (`for a, b in xs`)."""
        kw = self.advance()
        names = [self.expect("IDENT").value]
        while self.match("OP", ","):
            names.append(self.expect("IDENT").value)
        self.expect("KW", "in")
        it = self.parse_expr()
        body = self.parse_block()
        orelse = self.parse_block() if self.match("KW", "else") else []
        return ast.For(names[0], it, body, targets=names if len(names) > 1 else None, orelse=orelse,
                       line=kw.line, col=kw.col)

    def parse_comp_clauses(self) -> list[ast.For]:
        """Parse the `for a in xs if c ...` clauses of a comprehension (the current token is the first `for`)."""
        clauses: list[ast.For] = []
        while self.check("KW", "for"):
            kw = self.advance()
            names = [self.expect("IDENT").value]
            while self.match("OP", ","):
                names.append(self.expect("IDENT").value)
            self.expect("KW", "in")
            it = self.parse_binary(1)  # Python's `or_test`: an `if` after it is a filter, not a conditional
            clause = ast.For(names[0], it, [], targets=names if len(names) > 1 else None, line=kw.line, col=kw.col)
            while self.match("KW", "if"):
                clause.conds.append(self.parse_binary(1))
            clauses.append(clause)
        return clauses

    def parse_py_lambda(self, kw: Token) -> ast.Lambda:
        """Parse the rest of Python's `lambda a, b: expression`; the parameter types come from the context."""
        params: list[ast.Param] = []
        while not self.check("OP", ":"):
            name = self.expect("IDENT")
            params.append(ast.Param(name.value, None, line=name.line, col=name.col))
            if not self.match("OP", ","):
                break
        self.expect("OP", ":")
        return ast.Lambda(params, None, self.parse_expr(), py=True, line=kw.line, col=kw.col)

    def parse_return(self) -> ast.Return:
        """Parse a `return`, with an optional value or tuple (`return a, b`)."""
        kw = self.advance()
        value = None if self.check("NEWLINE") else self.tuple_tail(self.parse_expr(), self.cur)
        self.expect("NEWLINE")
        return ast.Return(value, line=kw.line, col=kw.col)

    def parse_fn(self, in_struct: bool = False, extern: bool = False, signature: bool = False, local: bool = False) -> ast.FnDef:
        """Parse a function, a method, a trait's method signature or an `extern fn`.

        Args:
            in_struct: True inside a struct, enum or trait body, where a leading `self` parameter is allowed.
            extern: True when the `extern` keyword was already consumed: the body is a Rust string after `=`.
            signature: True inside a trait: the line ends after the return type and there is no body.
            local: True for a function inside a block, which keeps a leading string as an ordinary statement.

        Returns:
            The function node (an `ExternFn` when `extern` is True).
        """
        kw = self.advance()
        name_tok = self.expect("IDENT")
        name = name_tok.value
        tparams = self.parse_tparams()
        if tparams and extern:
            raise ZyloError("an `extern fn` cannot be generic", tparams[0].line, tparams[0].col)
        self.expect("OP", "(")
        params: list[ast.Param] = []
        has_self = False
        if not self.check("OP", ")"):
            if in_struct and self._is_self_param():
                self.advance()
                has_self = True
                if self.match("OP", ",") and not self.check("OP", ")"):
                    params.append(self.parse_param())
            else:
                params.append(self.parse_param())
            while self.match("OP", ",") and not self.check("OP", ")"):  # a trailing comma is allowed
                params.append(self.parse_param())
        self.expect("OP", ")")
        ret = self.parse_type() if self.match("OP", "->") else None
        if signature:
            if not self.check("NEWLINE"):
                raise ZyloError("a trait method is only a signature: `fn name(self, ...) -> type` with no body",
                                self.cur.line, self.cur.col)
            self.advance()
            return ast.FnDef(name, params, ret, [], has_self, tparams=tparams, line=kw.line, col=kw.col)
        if extern:
            self.expect("OP", "=")
            template = self.expect("STR").value
            self.expect("NEWLINE")
            return ast.ExternFn(name, params, ret, [], template=template, line=kw.line, col=kw.col)
        body = self.parse_block()
        doc, doc_line = None, 0
        if not local and body and isinstance(body[0], ast.ExprStmt) and isinstance(body[0].expr, ast.Str):
            doc, doc_line = body[0].expr.value, body[0].line  # a leading string is the doc string, not a statement
            body = body[1:]
        return ast.FnDef(name, params, ret, body, has_self, tparams=tparams, doc=doc, doc_line=doc_line,
                         line=kw.line, col=kw.col)

    def parse_tparams(self) -> list[ast.TypeParam]:
        """Parse the optional type parameters after a definition's name: `[T]`, `[K, V]`, `[T: Ord + Show]`, `[T = int]`.

        Raises:
            ZyloError: On an empty list, a repeated name, a malformed bound, or a parameter without a default after one with.
        """
        if not self.check("OP", "["):
            return []
        open_tok = self.advance()
        found: list[ast.TypeParam] = []
        while True:
            name = self.expect("IDENT")
            if any(p.name == name.value for p in found):
                raise ZyloError(f"duplicate type parameter {name.value!r}", name.line, name.col)
            bounds: list[str] = []
            if self.match("OP", ":"):
                bounds.append(self.parse_dotted())
                while self.match("OP", "+"):
                    bounds.append(self.parse_dotted())
            default = None
            if self.match("OP", "="):
                default = self.parse_type()
            elif any(p.default is not None for p in found):
                raise ZyloError(f"type parameter {name.value!r} has no default but follows one that has", name.line, name.col)
            found.append(ast.TypeParam(name.value, bounds, default, line=name.line, col=name.col))
            if not self.match("OP", ","):
                break
        if not found:
            raise ZyloError("a type parameter list cannot be empty", open_tok.line, open_tok.col)
        self.expect("OP", "]")
        return found

    def parse_local_fn(self) -> ast.Assign:
        """Parse a `fn name(...)` inside a block: a variable holding a function that may use the variables around it.

        Returns:
            An assignment of a block-bodied `Lambda` to `name`.
        """
        f = self.parse_fn(local=True)
        for p in f.params:
            if p.default is not None:
                raise ZyloError(f"a local function cannot have default values ({p.name!r}); write them on a top-level `fn`",
                                p.line, p.col)
        lam = ast.Lambda(f.params, f.ret, None, f.body, f.name, line=f.line, col=f.col)
        return ast.Assign(ast.Name(f.name, line=f.line, col=f.col), None, lam, line=f.line, col=f.col)

    def parse_lambda(self, kw: Token) -> ast.Lambda:
        """Parse the rest of `fn(params) [-> T] => expression`, after the `fn` keyword.

        Args:
            kw: The `fn` token.

        Returns:
            The lambda; a parameter written without a type has `type` None.

        Raises:
            ZyloError: On a malformed parameter list, or a missing `=>` (a block body needs a name: `fn name(...):`).
        """
        self.expect("OP", "(")
        params: list[ast.Param] = []
        while not self.check("OP", ")"):
            name = self.expect("IDENT")
            if name.value == "self":
                raise ZyloError("`self` can only be the first parameter of a method, inside a struct", name.line, name.col)
            typ = self.parse_type() if self.match("OP", ":") else None
            params.append(ast.Param(name.value, typ, line=name.line, col=name.col))
            if not self.match("OP", ","):
                break
        self.expect("OP", ")")
        ret = self.parse_type() if self.match("OP", "->") else None
        if not self.check("OP", "=>"):
            hint = " (for several statements, define a named `fn` inside a function)" if self.check("OP", ":") else ""
            raise ZyloError(f"expected '=>' before the body of an anonymous function, found {describe(self.cur)}{hint}",
                            self.cur.line, self.cur.col)
        self.advance()
        return ast.Lambda(params, ret, self.parse_expr(), line=kw.line, col=kw.col)

    def _is_self_param(self) -> bool:
        nxt = self.peek()
        return self.check("IDENT", "self") and not (nxt.kind == "OP" and nxt.value == ":")

    def parse_dotted(self) -> str:
        """Parse a dotted name such as `utils.text` and return it as one string."""
        name = self.expect("IDENT").value
        while self.check("OP", "."):
            self.advance()
            name += "." + self.expect("IDENT").value
        return name

    def parse_import(self) -> ast.Import:
        """Parse `import a.b [as c]`."""
        kw = self.advance()
        module = self.parse_dotted()
        alias = self.expect("IDENT").value if self.match("KW", "as") else None
        self.expect("NEWLINE")
        return ast.Import(module, alias, line=kw.line, col=kw.col)

    def parse_const(self) -> ast.ConstDef:
        """Parse `const NAME [: type] = value`, which is only allowed at the top level of a module."""
        kw = self.advance()
        if self.depth > 0:
            raise ZyloError("`const` is only allowed at the top level of a module", kw.line, kw.col)
        name = self.expect("IDENT")
        target = ast.Name(name.value, line=name.line, col=name.col)
        ann = None
        if self.match("OP", ":"):
            ann = self.parse_type()
        self.expect("OP", "=")
        value = self.tuple_tail(self.parse_expr(), name)
        self.expect("NEWLINE")
        return ast.ConstDef(target, ann, value, line=kw.line, col=kw.col)

    def parse_pub(self) -> ast.FromImport:
        """Parse `pub from a.b import x [as y], ...`: an import that is also part of this module's public surface."""
        kw = self.advance()
        if not self.check("KW", "from"):
            raise ZyloError("expected 'from' after 'pub' (only imports can be re-exported: `pub from a import x`)",
                            self.cur.line, self.cur.col)
        node = self.parse_from_import()
        node.pub = True
        node.line, node.col = kw.line, kw.col
        return node

    def parse_from_import(self) -> ast.FromImport:
        """Parse `from a.b import x [as y], ...`; the names may be wrapped in parentheses (one per line)."""
        kw = self.advance()
        module = self.parse_dotted()
        self.expect("KW", "import")
        paren = self.match("OP", "(") is not None
        names: list[tuple[str, str | None]] = []
        while True:
            name = self.expect("IDENT").value
            alias = self.expect("IDENT").value if self.match("KW", "as") else None
            names.append((name, alias))
            if not self.match("OP", ",") or (paren and self.check("OP", ")")):
                break
        if paren:
            self.expect("OP", ")")
        self.expect("NEWLINE")
        return ast.FromImport(module, names, line=kw.line, col=kw.col)

    def parse_bases(self) -> list[ast.TypeRef]:
        """Parse the optional traits after a struct's or enum's name: `(Shape)`, `(Shape, shapes.Named)`."""
        if not self.match("OP", "("):
            return []
        found: list[ast.TypeRef] = []
        while True:
            tok = self.cur
            found.append(ast.TypeRef(self.parse_dotted(), [], line=tok.line, col=tok.col))
            if not self.match("OP", ",") or self.check("OP", ")"):
                break
        self.expect("OP", ")")
        return found

    def parse_trait(self) -> ast.TraitDef:
        """Parse a trait: an optional description, then method signatures (`fn name(self, ...) -> type`).

        Raises:
            ZyloError: If the body contains anything else or a method has a body.
        """
        self.advance()
        name = self.expect("IDENT")
        if self.check("OP", "["):
            raise ZyloError("a trait takes no type parameters", self.cur.line, self.cur.col)
        self.expect("OP", ":")
        self.expect("NEWLINE")
        if not self.check("INDENT"):
            raise ZyloError("expected an indented block", self.cur.line, self.cur.col)
        self.advance()
        methods: list[ast.FnDef] = []
        doc: tuple[str, int] | None = None
        while not self.check("DEDENT"):
            tok = self.cur
            if tok.kind == "EOF":
                raise ZyloError("unclosed block", tok.line, tok.col)
            if tok.kind == "STR" and not methods and doc is None:
                doc = self.parse_doc()
            elif self.check("KW", "fn"):
                methods.append(self.parse_fn(in_struct=True, signature=True))
            else:
                raise ZyloError("a trait body can only contain method signatures (`fn name(self) -> type`)", tok.line, tok.col)
        self.expect("DEDENT")
        d = ast.TraitDef(name.value, methods, line=name.line, col=name.col)
        if doc:
            d.doc, d.doc_line = doc
        return d

    def parse_struct(self) -> ast.StructDef:
        """Parse a struct: its traits, fields (`name: type`) and methods (`fn`).

        Raises:
            ZyloError: If the body contains anything else.
        """
        self.advance()
        name = self.expect("IDENT")
        tparams = self.parse_tparams()
        traits = self.parse_bases()
        self.expect("OP", ":")
        self.expect("NEWLINE")
        if not self.check("INDENT"):
            raise ZyloError("expected an indented block", self.cur.line, self.cur.col)
        self.advance()
        fields: list[ast.Field] = []
        methods: list[ast.FnDef] = []
        doc: tuple[str, int] | None = None
        while not self.check("DEDENT"):
            tok = self.cur
            if tok.kind == "EOF":
                raise ZyloError("unclosed block", tok.line, tok.col)
            if tok.kind == "STR":
                target = fields[-1] if fields and not methods else None
                if target is not None and target.doc is None:
                    target.doc, target.doc_line = self.parse_doc()
                elif not fields and not methods and doc is None:
                    doc = self.parse_doc()
                else:
                    raise ZyloError("a description goes first in the struct, or right after a field", tok.line, tok.col)
            elif self.check("KW", "fn"):
                methods.append(self.parse_fn(in_struct=True))
            elif tok.kind == "IDENT" and self.peek().kind == "OP" and self.peek().value == ":":
                self.advance()
                self.advance()
                typ = self.parse_type()
                default = self.parse_expr() if self.match("OP", "=") else None
                self.expect("NEWLINE")
                fields.append(ast.Field(tok.value, typ, default, line=tok.line, col=tok.col))
            else:
                if tok.kind == "OP" and tok.value == "@":
                    raise ZyloError("decorators are only allowed on top-level functions, not on methods", tok.line, tok.col)
                raise ZyloError("a struct body can only contain fields (`name: type`) and methods (`fn`)", tok.line, tok.col)
        self.expect("DEDENT")
        d = ast.StructDef(name.value, fields, methods, tparams=tparams, traits=traits, line=name.line, col=name.col)
        if doc:
            d.doc, d.doc_line = doc
        return d

    def parse_doc(self) -> tuple[str, int]:
        """Parse a description: a string literal alone on its line, in a struct or enum body.

        Returns:
            The text and its line.
        """
        tok = self.advance()
        self.expect("NEWLINE")
        return tok.value, tok.line

    def parse_enum(self) -> ast.EnumDef:
        """Parse an enum: one variant per line, `Name` or `Name(type, ...)`, and methods (`fn`).

        Raises:
            ZyloError: If the body is missing, empty, or contains anything but variants.
        """
        self.advance()
        name = self.expect("IDENT")
        tparams = self.parse_tparams()
        traits = self.parse_bases()
        self.expect("OP", ":")
        self.expect("NEWLINE")
        if not self.check("INDENT"):
            raise ZyloError("expected an indented block", self.cur.line, self.cur.col)
        self.advance()
        variants: list[ast.Variant] = []
        methods: list[ast.FnDef] = []
        doc: tuple[str, int] | None = None
        while not self.check("DEDENT"):
            tok = self.cur
            if tok.kind == "EOF":
                raise ZyloError("unclosed block", tok.line, tok.col)
            if tok.kind == "STR":
                target = variants[-1] if variants and not methods else None
                if target is not None and target.doc is None:
                    target.doc, target.doc_line = self.parse_doc()
                elif not variants and not methods and doc is None:
                    doc = self.parse_doc()
                else:
                    raise ZyloError("a description goes first in the enum, or right after a variant", tok.line, tok.col)
                continue
            if self.check("KW", "fn"):
                methods.append(self.parse_fn(in_struct=True))
                continue
            if tok.kind != "IDENT":
                raise ZyloError("an enum body can only contain variants (`Name` or `Name(type, ...)`) and methods (`fn`)", tok.line, tok.col)
            self.advance()
            fields: list[ast.TypeRef] = []
            if self.match("OP", "("):
                fields.append(self.parse_type())
                while self.match("OP", ","):
                    fields.append(self.parse_type())
                self.expect("OP", ")")
            self.expect("NEWLINE")
            variants.append(ast.Variant(tok.value, fields, line=tok.line, col=tok.col))
        self.expect("DEDENT")
        d = ast.EnumDef(name.value, variants, methods=methods, tparams=tparams, traits=traits, line=name.line, col=name.col)
        if doc:
            d.doc, d.doc_line = doc
        return d

    def parse_match(self) -> ast.Match:
        """Parse `match value:` and its arms.

        Raises:
            ZyloError: If the body is missing, empty, or an arm is malformed.
        """
        kw = self.advance()
        value = self.parse_expr()
        self.expect("OP", ":")
        self.expect("NEWLINE")
        if not self.check("INDENT"):
            raise ZyloError("expected an indented block", self.cur.line, self.cur.col)
        self.advance()
        arms: list[ast.MatchArm] = []
        while not self.check("DEDENT"):
            if self.check("EOF"):
                raise ZyloError("unclosed block", self.cur.line, self.cur.col)
            arms.append(self.parse_arm())
        self.expect("DEDENT")
        if not arms:
            raise ZyloError("a `match` needs at least one arm", kw.line, kw.col)
        return ast.Match(value, arms, line=kw.line, col=kw.col)

    def parse_arm(self) -> ast.MatchArm:
        """Parse one arm and its block.

        An arm is a pattern (alternatives separated by `|` make an or-pattern), optionally followed by a guard
        (`if cond`), then a block. The patterns may be wrapped in parentheses, which lets a long or-pattern span
        several lines.

        Raises:
            ZyloError: If the pattern is malformed.
        """
        first = self.cur
        pattern = self.parse_or_pattern(top=True)
        arm = ast.MatchArm(pattern, [], line=first.line, col=first.col)
        if self.match("KW", "if"):
            arm.guard = self.parse_expr()
        arm.body = self.parse_block()
        return arm

    def parse_or_pattern(self, top: bool = False) -> ast.Pattern:
        """Parse `pattern | pattern | ...`; a single pattern is returned as it is.

        Args:
            top: Whether this is the pattern of an arm, where a bare name catches every value that is left.
        """
        first = self.cur
        alts = [self.parse_pattern(top)]
        while self.match("OP", "|"):
            alts.append(self.parse_pattern(top))
        if len(alts) == 1:
            return alts[0]
        return ast.Pattern("or", subs=alts, line=first.line, col=first.col)

    def parse_pattern(self, top: bool = False) -> ast.Pattern:
        """Parse one pattern.

        The pattern is `_`, a name (a binding), `name @ pattern`, `Enum.Variant`, `Enum.Variant(p, q)`, a struct
        pattern `Point(x=0, y)`, a literal (`1`, `-1`, `"a"`, `true`), an integer range (`1..5`, `1..=5`, `5..`,
        `..=5`), `none`, `some(p)` / `ok(p)` / `err(p)`, a tuple `(p, q)` or a parenthesized or-pattern `(p | q)`.

        Raises:
            ZyloError: If the pattern is malformed.
        """
        first = self.cur
        pos = {"line": first.line, "col": first.col}
        if first.kind == "OP" and first.value == "(":
            self.advance()
            inner = self.parse_or_pattern()
            if self.check("OP", ","):
                items = [inner]
                while self.match("OP", ","):
                    if self.check("OP", ")"):
                        break
                    items.append(self.parse_or_pattern())
                self.expect("OP", ")")
                if len(items) < 2:
                    raise ZyloError("a tuple pattern needs at least two elements", first.line, first.col)
                return ast.Pattern("tuple", subs=items, **pos)
            self.expect("OP", ")")
            return inner
        if first.kind == "KW" and first.value == "none":
            self.advance()
            return ast.Pattern("none", **pos)
        if first.kind == "OP" and first.value in ("..", "..="):
            return self.parse_range(None, pos)
        if first.kind in ("INT", "FLOAT", "STR") or (first.kind == "OP" and first.value == "-") \
                or (first.kind == "KW" and first.value in ("true", "false")):
            lit = self.parse_pattern_literal(first)
            if first.kind == "FLOAT" and (self.check("OP", "..") or self.check("OP", "..=")):
                raise ZyloError("range patterns work on integers only", first.line, first.col)
            if first.kind == "INT" or (first.kind == "OP" and isinstance(lit, ast.UnaryOp)):
                if self.check("OP", "..") or self.check("OP", "..="):
                    return self.parse_range(lit, pos)
            return ast.Pattern("lit", literal=lit, **pos)
        self.expect("IDENT")
        if first.value == "_":
            return ast.Pattern("wild", **pos)
        if self.match("OP", "@"):
            return ast.Pattern("at", name=first.value, subs=[self.parse_pattern()], **pos)
        parts = [first.value]
        targs: list[ast.TypeRef] = []
        while self.match("OP", "."):
            parts.append(self.expect("IDENT").value)
            if self.check("OP", "[") and not targs:
                targs = self.parse_type_args()  # `Opt[int].Some(x)`: the enum with its type arguments
        if not targs and self.check("OP", "[") and len(parts) == 1:
            targs = self.parse_type_args()
            if not self.check("OP", "("):  # `Box[int](v=1)` is a struct pattern, `Opt[int].Some(x)` an enum one
                self.expect("OP", ".")
                parts.append(self.expect("IDENT").value)
        if len(parts) < 2 and not targs and first.value not in ("some", "ok", "err") and not self.check("OP", "("):
            return ast.Pattern("bind", name=first.value, **pos)
        subs: list[ast.Pattern] = []
        names: list[str] = []
        if self.match("OP", "("):
            while not self.check("OP", ")"):
                item = self.cur
                if item.kind == "IDENT" and self.peek().kind == "OP" and self.peek().value == "=":
                    self.advance()
                    self.advance()
                    names.append(item.value)
                else:
                    names.append("")
                subs.append(self.parse_or_pattern())
                if not self.match("OP", ","):
                    break
            self.expect("OP", ")")
        if any(names) or (len(parts) == 1 and first.value not in ("some", "ok", "err")):
            return self.struct_pattern(first, parts, targs, names, subs)
        if len(parts) == 1:  # some(p) / ok(p) / err(p)
            if len(subs) != 1:
                raise ZyloError(f"`{first.value}(...)` holds exactly one pattern: write `{first.value}(x)`", first.line, first.col)
            return ast.Pattern(first.value, subs=subs, **pos)
        typ = ast.TypeRef(".".join(parts[:-1]), targs, line=first.line, col=first.col)
        return ast.Pattern("enum", name=parts[-1], type=typ, subs=subs, **pos)

    def struct_pattern(self, first: Token, parts: list[str], targs: list[ast.TypeRef], names: list[str],
                       subs: list[ast.Pattern]) -> ast.Pattern:
        """Build the pattern `Point(x=0, y)`: each element is `field=pattern` or a bare name, the shorthand for `field=field`.

        Args:
            first: The first token of the pattern.
            parts: The dotted name before the parentheses (`Point`, `mod.Point`).
            targs: The type arguments written after the name.
            names: The field written before each `=`, or "" for an element without one.
            subs: The element patterns.

        Raises:
            ZyloError: If an element without `=` is not a bare name, or a field is named twice.
        """
        fields: list[str] = []
        for name, sub in zip(names, subs):
            if not name:
                if sub.kind != "bind":
                    raise ZyloError("a struct pattern lists its fields as `field=pattern`, or just `field` to bind it", sub.line, sub.col)
                name = sub.name
            if name in fields:
                raise ZyloError(f"the field {name!r} appears twice in this pattern", sub.line, sub.col)
            fields.append(name)
        typ = ast.TypeRef(".".join(parts), targs, line=first.line, col=first.col)
        return ast.Pattern("struct", name=parts[-1], type=typ, subs=subs, fields=fields, line=first.line, col=first.col)

    def parse_pattern_literal(self, first: Token) -> ast.Expr:
        """Parse the literal of a pattern or of the end of a range pattern.

        Raises:
            ZyloError: If it is not a literal.
        """
        lit = self.parse_unary()
        if not isinstance(lit, (ast.Int, ast.Float, ast.Str, ast.Bool, ast.UnaryOp)):
            raise ZyloError("a `match` pattern must be a literal", first.line, first.col)
        return lit

    def parse_range(self, lo: ast.Expr | None, pos: dict) -> ast.Pattern:
        """Parse the `..hi` / `..=hi` / `..` part of an integer range pattern; `lo` was already read."""
        op = self.advance()
        hi = None
        nxt = self.cur
        if nxt.kind == "INT" or (nxt.kind == "OP" and nxt.value == "-"):
            hi = self.parse_pattern_literal(nxt)
        if lo is None and hi is None:
            raise ZyloError("a range pattern needs at least one end: `1..5`, `5..` or `..=5`", op.line, op.col)
        if hi is None and op.value == "..=":
            raise ZyloError("an inclusive range needs an end: write `5..` for an open end", op.line, op.col)
        return ast.Pattern("range", lo=lo, hi=hi, inclusive=op.value == "..=", **pos)

    def parse_param(self) -> ast.Param:
        """Parse one `name: type` or `name: type = default` parameter.

        Raises:
            ZyloError: If the type is missing, or the name is `self` outside a method.
        """
        name = self.expect("IDENT")
        if name.value == "self":
            raise ZyloError("`self` can only be the first parameter of a method, inside a struct or enum", name.line, name.col)
        if not self.check("OP", ":"):
            raise ZyloError(f"parameter {name.value!r} needs a type (`{name.value}: int`)", name.line, name.col)
        self.advance()
        typ = self.parse_type()
        default = self.parse_expr() if self.match("OP", "=") else None
        return ast.Param(name.value, typ, default=default, line=name.line, col=name.col)

    # ---- types --------------------------------------------------------------------

    def parse_type(self) -> ast.TypeRef:
        """Parse a type: `int`, `list[T]`, `tuple[A, B]`, `dict[K, V]`, `set[T]`, `Result[T, E]`, `mod.Struct`, with `?` suffixes.

        Raises:
            ZyloError: On a nested optional (`T??`) or a malformed type.
        """
        if self.check("OP", "("):  # a parenthesised type: `(fn(int) -> int)?`
            self.advance()
            t = self.parse_type()
            self.expect("OP", ")")
            return self._optional_suffix(t)
        if self.check("KW", "fn"):
            return self._optional_suffix(self.parse_fn_type())
        tok = self.expect("IDENT")
        name = tok.value
        while self.check("OP", ".") and self.peek().kind == "IDENT":  # qualified: module.Struct
            self.advance()
            name += "." + self.advance().value
        args: list[ast.TypeRef] = []
        if name == "list":
            self.expect("OP", "[")
            args.append(self.parse_type())
            self.expect("OP", "]")
        elif name in ("set", "Cell"):
            self.expect("OP", "[")
            args.append(self.parse_type())
            self.expect("OP", "]")
        elif name == "dict":
            self.expect("OP", "[")
            args.append(self.parse_type())
            self.expect("OP", ",")
            args.append(self.parse_type())
            self.expect("OP", "]")
        elif name == "tuple":
            self.expect("OP", "[")
            args.append(self.parse_type())
            while self.match("OP", ","):
                args.append(self.parse_type())
            self.expect("OP", "]")
            if len(args) < 2:
                raise ZyloError("a tuple type needs at least 2 element types", tok.line, tok.col)
        elif name == "Result":
            self.expect("OP", "[")
            args.append(self.parse_type())
            self.expect("OP", ",")
            args.append(self.parse_type())
            self.expect("OP", "]")
        elif name not in BUILTIN_TYPE_NAMES and self.check("OP", "["):  # a generic struct or enum: `Box[int]`
            args = self.parse_type_args()
        return self._optional_suffix(ast.TypeRef(name, args, line=tok.line, col=tok.col))

    def parse_type_args(self) -> list[ast.TypeRef]:
        """Parse `[A, B, ...]`: the type arguments of a generic struct, enum or function."""
        open_tok = self.expect("OP", "[")
        args = [self.parse_type()]
        while self.match("OP", ","):
            args.append(self.parse_type())
        self.expect("OP", "]")
        if not args:
            raise ZyloError("a type argument list cannot be empty", open_tok.line, open_tok.col)
        return args

    def try_type_args(self, name: str, follow: tuple[str, ...]) -> list[ast.TypeRef] | None:
        """Read explicit type arguments after a name in an expression, if what follows really is one.

        `first[int](xs)` and `Opt[int].Some(1)` look like an index; they are type arguments when the brackets hold
        types, are followed by one of `follow`, and either name a generic declared in this file or hold only types that
        cannot be a variable (built-in type names, or capitalised names).

        Args:
            name: The name before the `[`.
            follow: Operators allowed right after the closing bracket.

        Returns:
            The type arguments (the parser is then after the `]`), or None, with the parser where it was.
        """
        start = self.pos
        try:
            args = self.parse_type_args()
        except ZyloError:
            self.pos = start
            return None
        nxt = self.cur
        # a generic function of this file, or only built-in types, can also be used as a value: `g = first[int]`
        value_use = name in self.generics or all(builtin_only(a) for a in args)
        if value_use:
            return args
        if nxt.kind != "OP" or nxt.value not in follow or not (name in self.generics or all(typey(a) for a in args)):
            self.pos = start
            return None
        return args

    def parse_fn_type(self) -> ast.TypeRef:
        """Parse a function type `fn(A, B) -> R`; without `-> R` it returns nothing."""
        kw = self.advance()
        self.expect("OP", "(")
        params: list[ast.TypeRef] = []
        while not self.check("OP", ")"):
            params.append(self.parse_type())
            if not self.match("OP", ","):
                break
        self.expect("OP", ")")
        ret = self.parse_type() if self.match("OP", "->") else None
        return ast.TypeRef("fn", params, ret, line=kw.line, col=kw.col)

    def _optional_suffix(self, t: ast.TypeRef) -> ast.TypeRef:
        """Apply any `?` after a type: `T?` is Option, internally `TypeRef("?", [T])`."""
        while self.check("OP", "?"):
            q = self.advance()
            if t.name == "?":
                raise ZyloError("nested Option types (`T??`) are not allowed", q.line, q.col)
            t = ast.TypeRef("?", [t], line=t.line, col=t.col)
        return t

    # ---- expressions ----------------------------------------------------------------

    def parse_expr(self, min_prec: int = 1, ternary: bool = True) -> ast.Expr:
        """Parse an expression with precedence climbing, and at the top a conditional `a if c else b`.

        Args:
            min_prec: Only operators binding at least this tightly are consumed.
            ternary: Whether a trailing `if ... else ...` belongs to the expression (not in a comprehension's iterable).

        Returns:
            The expression node.
        """
        e = self.parse_binary(min_prec)
        if min_prec <= 1 and ternary and self.check("KW", "if"):
            kw = self.advance()
            cond = self.parse_binary(1)
            self.expect("KW", "else")
            other = self.parse_expr()
            return ast.IfExpr(e, cond, other, line=kw.line, col=kw.col)
        return e

    def parse_binary(self, min_prec: int = 1) -> ast.Expr:
        """Parse operators by precedence climbing; a run of comparisons becomes one `Compare` chain."""
        left = self.parse_unary()
        last_cmp: ast.Expr | None = None
        while True:
            if self.check("KW", "is") and IS_PREC >= min_prec:
                left = self.parse_is(left)
                continue
            if self.check("KW", "not") and self.peek().kind == "KW" and self.peek().value == "in":
                if PRECEDENCE["not in"] < min_prec:
                    return left
                op = self.advance()
                self.advance()
                right = self.parse_binary(PRECEDENCE["not in"] + 1)
                left = ast.BinOp("not in", left, right, line=op.line, col=op.col)
                continue
            if not (self._is_binop() and PRECEDENCE[self.cur.value] >= min_prec):
                return left
            op = self.advance()
            right = self.parse_binary(PRECEDENCE[op.value] + 1)
            if op.value in COMPARISONS and last_cmp is not None and left is last_cmp:
                if isinstance(left, ast.Compare):
                    left.ops.append(op.value)
                    left.items.append(right)
                else:
                    left = ast.Compare([left.op, op.value], [left.left, left.right, right], line=left.line, col=left.col)
            else:
                left = ast.BinOp(op.value, left, right, line=op.line, col=op.col)
            last_cmp = left if op.value in COMPARISONS else None

    def parse_is(self, left: ast.Expr) -> ast.IsCheck:
        """Parse the right side of `x is some|none|ok|err`.

        Args:
            left: The already parsed left operand.

        Returns:
            The `IsCheck` node.
        """
        kw = self.advance()
        tok = self.cur
        if tok.value not in IS_KINDS or tok.kind not in ("IDENT", "KW"):
            raise ZyloError("`is` must be followed by some, none, ok or err", tok.line, tok.col)
        self.advance()
        return ast.IsCheck(left, tok.value, line=kw.line, col=kw.col)

    def _is_binop(self) -> bool:
        return self.cur.kind in ("OP", "KW") and self.cur.value in PRECEDENCE

    def parse_unary(self) -> ast.Expr:
        """Parse a prefix `-` or `not`, or fall through to a postfix expression."""
        tok = self.cur
        if tok.kind == "OP" and tok.value == "-":
            self.advance()
            return ast.UnaryOp("-", self.parse_unary(), line=tok.line, col=tok.col)
        if tok.kind == "KW" and tok.value == "not":
            self.advance()
            return ast.UnaryOp("not", self.parse_binary(NOT_PREC), line=tok.line, col=tok.col)
        base = self.parse_postfix()
        if self.check("OP", "**"):  # binds tighter than a prefix `-` on its left, and to the right: 2 ** 3 ** 2
            op = self.advance()
            return ast.BinOp("**", base, self.parse_unary(), line=op.line, col=op.col)
        return base

    def parse_postfix(self) -> ast.Expr:
        """Parse a primary expression followed by any indexes, slices, attributes, method calls and `?`."""
        expr = self.parse_primary()
        while True:
            if self.check("OP", "["):
                lb = self.advance()
                lo = None if self.check("OP", ":") else self.parse_expr()
                if self.match("OP", ":"):
                    hi = None if self.check("OP", "]") else self.parse_expr()
                    self.expect("OP", "]")
                    expr = ast.Slice(expr, lo, hi, line=lb.line, col=lb.col)
                    continue
                if self.check("OP", ",") and lo is not None:
                    lo = self.index_list(lo)
                self.expect("OP", "]")
                expr = ast.Index(expr, lo, line=lb.line, col=lb.col)
            elif self.check("OP", "?"):
                q = self.advance()
                expr = ast.Try(expr, line=q.line, col=q.col)
            elif self.check("OP", "("):  # calling the value of an expression: `table[k](x)`, `make()(x)`
                lp = self.cur
                args, named = self.parse_args()
                if named:
                    raise ZyloError("function values take positional arguments only", named[0].line, named[0].col)
                expr = ast.CallValue(expr, args, line=lp.line, col=lp.col)
            elif self.check("OP", "."):
                self.advance()
                name = self.expect("IDENT")
                targs = self.try_type_args(name.value, ("(", ".")) if self.check("OP", "[") else None
                if self.check("OP", "("):
                    args, named = self.parse_args()
                    expr = ast.MethodCall(expr, name.value, args, named=named, targs=targs or [], line=name.line, col=name.col)
                else:
                    expr = ast.Attr(expr, name.value, targs=targs or [], line=name.line, col=name.col)
            else:
                return expr

    def index_list(self, first: ast.Expr) -> ast.Expr:
        """Read `a, b` inside brackets that are followed by `(`: type arguments of a generic function named by lowercase types.

        `pick[point, int](xs)` cannot be told from an index until the linker knows what `pick` is, so the list is kept as a
        tuple, which the linker turns into type arguments. Anywhere else a comma in brackets is still a syntax error.
        """
        start = self.pos
        items = [first]
        while self.match("OP", ","):
            items.append(self.parse_expr())
        if not (self.check("OP", "]") and self.peek().kind == "OP" and self.peek().value == "("):
            self.pos = start
            return first
        return ast.TupleLit(items, bare=True, line=first.line, col=first.col)

    def parse_primary(self) -> ast.Expr:
        """Parse a literal, name, call, parenthesised expression or tuple, list, dict or set display.

        Raises:
            ZyloError: If the token cannot start an expression.
        """
        tok = self.advance()
        pos = {"line": tok.line, "col": tok.col}
        if tok.kind == "INT":
            return ast.Int(int(tok.value), **pos)
        if tok.kind == "FLOAT":
            return ast.Float(float(tok.value), **pos)
        if tok.kind == "STR":
            return ast.Str(tok.value, **pos)
        if tok.kind == "FSTR":
            return self.parse_fstring(tok)
        if tok.kind == "KW" and tok.value in ("true", "false"):
            return ast.Bool(tok.value == "true", **pos)
        if tok.kind == "KW" and tok.value == "none":
            return ast.NoneLit(**pos)
        if tok.kind == "KW" and tok.value == "fn":
            return self.parse_lambda(tok)
        if tok.kind == "KW" and tok.value == "lambda":
            return self.parse_py_lambda(tok)
        if tok.kind == "IDENT":
            targs = self.try_type_args(tok.value, ("(", ".")) if self.check("OP", "[") else None
            if self.check("OP", "("):
                call = self.parse_call(tok)
                call.targs = targs or []
                return call
            return ast.Name(tok.value, targs=targs or [], **pos)
        if tok.kind == "OP" and tok.value == "(":
            e = self.tuple_tail(self.parse_expr(), tok)
            self.expect("OP", ")")
            return e
        if tok.kind == "OP" and tok.value == "{":
            return self.parse_brace(tok)
        if tok.kind == "OP" and tok.value == "[":
            items: list[ast.Expr] = []
            if not self.check("OP", "]"):
                items.append(self.parse_expr())
                if self.check("KW", "for"):
                    comp = ast.Comp("list", items[0], None, self.parse_comp_clauses(), **pos)
                    self.expect("OP", "]")
                    return comp
                while self.match("OP", ","):
                    if self.check("OP", "]"):
                        break
                    items.append(self.parse_expr())
            self.expect("OP", "]")
            return ast.ListLit(items, **pos)
        raise ZyloError(f"unexpected expression: {describe(tok)}", tok.line, tok.col)

    def parse_brace(self, tok: Token) -> ast.Expr:
        """`{}` (empty dict or set, typed by context), `{k: v, ...}` (dict) or `{a, b, ...}` (set)."""
        pos = {"line": tok.line, "col": tok.col}
        if self.match("OP", "}"):
            return ast.DictLit([], [], **pos)
        first = self.parse_expr()
        if self.check("KW", "for"):
            comp = ast.Comp("set", first, None, self.parse_comp_clauses(), **pos)
            self.expect("OP", "}")
            return comp
        if self.match("OP", ":"):
            keys, values = [first], [self.parse_expr()]
            if self.check("KW", "for"):
                comp = ast.Comp("dict", values[0], first, self.parse_comp_clauses(), **pos)
                self.expect("OP", "}")
                return comp
            while self.match("OP", ","):
                if self.check("OP", "}"):
                    break
                keys.append(self.parse_expr())
                self.expect("OP", ":")
                values.append(self.parse_expr())
            self.expect("OP", "}")
            return ast.DictLit(keys, values, **pos)
        items = [first]
        while self.match("OP", ","):
            if self.check("OP", "}"):
                break
            items.append(self.parse_expr())
        self.expect("OP", "}")
        return ast.SetLit(items, **pos)

    def parse_fstring(self, tok: Token) -> ast.FString:
        """Split an f-string into literal text and `{expression:spec}` fields.

        Args:
            tok: The raw f-string token.

        Returns:
            The `FString` node.

        Raises:
            ZyloError: On an unterminated or empty field, or a stray `}`.
        """
        raw, parts, buf, i = tok.value, [], [], 0

        def flush() -> None:
            if buf:
                parts.append(unescape("".join(buf), tok.line, tok.col))
                buf.clear()

        def fail(msg: str, at: int) -> ZyloError:
            return ZyloError(msg, tok.line, tok.col + 2 + at)

        while i < len(raw):
            c = raw[i]
            if c == "{" and raw[i + 1:i + 2] == "{":
                buf.append("{")
                i += 2
            elif c == "}" and raw[i + 1:i + 2] == "}":
                buf.append("}")
                i += 2
            elif c == "}":
                raise fail("single '}' in f-string (write '}}' for a literal brace)", i)
            elif c == "{":
                j, depth, quote = i + 1, 0, None
                while j < len(raw):
                    ch = raw[j]
                    if quote:
                        quote = None if ch == quote else quote
                    elif ch in "\"'":
                        quote = ch
                    elif ch in "([{":
                        depth += 1
                    elif ch in ")]":
                        depth -= 1
                    elif ch == "}":
                        if depth == 0:
                            break
                        depth -= 1
                    j += 1
                else:
                    raise fail("unterminated '{' in f-string", i)
                inner = raw[i + 1:j]
                expr_text, spec = self.split_spec(inner)
                if not expr_text.strip():
                    raise fail("empty expression in f-string", i)
                flush()
                parts.append(ast.FormatPart(self.sub_expr(expr_text, tok, i + 1), spec, line=tok.line, col=tok.col + 2 + i))
                i = j + 1
            else:
                buf.append(c)
                i += 1
        flush()
        return ast.FString(parts, line=tok.line, col=tok.col)

    @staticmethod
    def split_spec(inner: str) -> tuple[str, str]:
        """Split `expr:spec` at the first top-level colon.

        Args:
            inner: The text between the braces of an f-string field.

        Returns:
            The expression text and the format specification (empty when there is none).
        """
        depth, quote = 0, None
        for k, ch in enumerate(inner):
            if quote:
                quote = None if ch == quote else quote
            elif ch in "\"'":
                quote = ch
            elif ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
            elif ch == ":" and depth == 0:
                return inner[:k], inner[k + 1:]
        return inner, ""

    def sub_expr(self, text: str, tok: Token, offset: int) -> ast.Expr:
        """Parse the expression inside `{...}`; its tokens are placed at the f-string's position."""
        stripped = text.strip()
        try:
            toks = tokenize(stripped)
        except ZyloError as e:
            raise ZyloError(e.msg, tok.line, tok.col + 2 + offset) from None
        base = tok.col + 2 + offset + (len(text) - len(text.lstrip()))
        toks = [dataclasses.replace(t, line=tok.line, col=base + max(t.col - 1, 0)) for t in toks]
        sub = Parser(toks)
        expr = sub.parse_expr()
        if not sub.check("NEWLINE"):
            raise ZyloError(f"unexpected {describe(sub.cur)} in f-string expression", tok.line, base)
        return expr

    def parse_args(self) -> tuple[list[ast.Expr], list[ast.NamedArg]]:
        """Parse a parenthesised, comma-separated argument list: positional arguments, then `name=value` ones.

        Returns:
            The positional arguments and the named ones.

        Raises:
            ZyloError: If a positional argument follows a named one.
        """
        self.expect("OP", "(")
        args: list[ast.Expr] = []
        named: list[ast.NamedArg] = []
        while not self.check("OP", ")"):
            tok = self.cur
            if tok.kind == "IDENT" and self.peek().kind == "OP" and self.peek().value == "=":
                self.advance()
                self.advance()
                named.append(ast.NamedArg(tok.value, self.parse_expr(), line=tok.line, col=tok.col))
            else:
                if named:
                    raise ZyloError("positional arguments must come before named arguments", tok.line, tok.col)
                args.append(self.parse_expr())
            if not self.match("OP", ","):
                break
        self.expect("OP", ")")
        return args, named

    def parse_call(self, name: Token) -> ast.Call:
        """Parse the arguments of a call to the function named by `name`."""
        if name.value in TYPE_ARG_BUILTINS:  # `from_json(list[int], j)`: the first argument is a type
            return self.parse_type_call(name)
        args, named = self.parse_args()
        return ast.Call(name.value, args, named=named, line=name.line, col=name.col)

    def parse_type_call(self, name: Token) -> ast.Call:
        """Parse the arguments of `from_json`, `json_schema` or `json_schema_defs`: a type, then ordinary arguments."""
        self.expect("OP", "(")
        args: list[ast.Expr] = [self.parse_type()]  # type: ignore[list-item]
        while self.match("OP", ","):
            if self.check("OP", ")"):
                break
            args.append(self.parse_expr())
        self.expect("OP", ")")
        return ast.Call(name.value, args, line=name.line, col=name.col)


def parse_collect(src: str, file: str | None = None) -> tuple[ast.Program, list[ZyloError]]:
    """Parse a module and report every syntax error, not only the first.

    After an error the parser skips the bad statement (and its block) and carries on, so one run reports the mistakes
    of several statements. The returned program holds only the statements that parsed.

    Args:
        src: The module's source text.
        file: Its file name, stamped on nodes and errors.

    Returns:
        The (possibly partial) program and the errors found, in source order. A lexical error (an unterminated string,
        a tab) stops the run, so it is the only error reported.
    """
    try:
        tokens = tokenize(src)
    except ZyloError as e:
        e.file = e.file or file
        return ast.Program([], line=1, col=1), [e]
    parser = Parser(tokens, collect=True)
    try:
        prog = parser.parse_program()
    except ZyloError as e:  # an error the recovery could not absorb, such as a block that never closes
        parser.errors.append(e)
        prog = ast.Program([], line=1, col=1)
    for e in parser.errors:
        e.file = e.file or file
    if file is not None:
        ast.stamp(prog, file)
    return prog, parser.errors


def parse(src: str, file: str | None = None) -> ast.Program:
    """Parse a module. `file` (if given) is stamped on every node and on syntax errors."""
    try:
        prog = Parser(tokenize(src)).parse_program()
    except ZyloError as e:
        if e.file is None:
            e.file = file
        raise
    if file is not None:
        ast.stamp(prog, file)
    return prog
