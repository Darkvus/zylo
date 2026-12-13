# Zylo language guide

Code blocks marked `zylo` are complete programs that are type-checked by the test suite.

## Program structure

A program is a sequence of statements. Top-level statements run in order, like a script.
`fn` and `struct` definitions are allowed only at the top level, and a function may be used
before the line that defines it.

Blocks are made with indentation (spaces only, no tabs) after a `:`. Comments start with `#`.

```zylo
# Hello
fn greet(name: str):
    print("hello " + name)

greet("zylo")
```

## Types

| Type | Meaning | Rust |
|---|---|---|
| `int` | 64-bit signed integer | `i64` |
| `float` | 64-bit float | `f64` |
| `bool` | `true` / `false` | `bool` |
| `str` | text | `String` |
| `list[T]` | growable list | `Vec<T>` |
| `tuple[A, B, ...]` | fixed group of 2+ values | `(A, B, ...)` |
| `dict[K, V]` | key → value map, sorted by key | `BTreeMap<K, V>` |
| `set[T]` | set of distinct values, sorted | `BTreeSet<T>` |
| `Cell[T]` | a shared, mutable box holding one `T` (see [Shared state](#shared-state-with-cell)) | `Rc<RefCell<T>>` |
| `Name` | a struct you define | `struct` |
| `Name[T]` | an instance of a generic struct or enum (see [Generics](#generics)) | one `struct` per `T` |
| `T?` | optional value (`T` or nothing) | `Option<T>` |
| `Result[T, E]` | a `T` or an error `E` | `Result<T, E>` |

There is **no implicit coercion**: `1 + 2.0` is an error. Convert explicitly with `int(x)`,
`float(x)` and `str(x)`.

## Variables

`x = 1` declares `x` the first time and reassigns it afterwards (the type cannot change).
Annotate when you want to be explicit, or when the type cannot be inferred (an empty list).
Variables are scoped to their block: one declared inside an `if` or loop does not exist after it.
Functions only see their own parameters and locals, never top-level variables; to share a value with them, define a
[`const`](#constants-module-level-bindings).

```zylo
total = 0
names: list[str] = []
for i in range(3):
    total += i
append(names, "ana")
print(total)
print(len(names))
```

## Operators

- Arithmetic: `+ - * / % // **`. `int / int` is **integer division** (truncating, like Rust; this differs from
  Python, where it gives a float). `//` is **floor division** as in Python (`-7 // 2` is `-4`; on floats,
  `7.5 // 2.0` is `3.0`). `**` is the power: right-associative and tighter than a prefix minus, as in Python
  (`2 ** 3 ** 2` is `512`, `-2 ** 2` is `-4`); `int ** int` needs a non-negative exponent (a negative one stops the
  program: write `float(x) ** y`), `float ** float` is `powf`. `+` also joins strings. `%` keeps Rust's sign rule
  (`-7 % 2` is `-1`, Python gives `1`).
- Comparison: `== != < > <= >=` (`<` and friends work on `int`, `float` and `str`; `==` works on every type).
  Comparisons **chain** as in Python: `0 < x <= 10` means `0 < x and x <= 10`, each operand is evaluated once, and
  the rest is skipped after a false link. Parentheses stop the chain: `(a < b) == c` compares a bool.
- Membership: `x in c` and `x not in c` for a list, `str` (substring), `set` or `dict` (keys).
- Logic: `and`, `or`, `not` (operands must be `bool`).
- Conditional expression: `a if cond else b`, as in Python. `cond` is a bool, both sides have the same type, and it
  nests to the right (`"neg" if n < 0 else "zero" if n == 0 else "pos"`).
- Compound assignment: `+= -= *= /= %= //= **=`.

```zylo
n = 7
print(n // 2, -n // 2, 2 ** 10)          # 3 -4 1024
print(0 < n < 10, 0 < n < 5)             # true false
print("odd" if n % 2 == 1 else "even")  # odd
```

`assert cond` and `assert cond, message` stop the program (exit code 101) with `AssertionError` or
`AssertionError: message` when `cond` is false; the message can be any printable value.

`print` takes Python's `sep=` (between the values, a space by default) and `end=` (after them, a newline by
default), both strings: `print(1, 2, 3, sep=", ")` prints `1, 2, 3`, `print("loading", end="")` prints no newline.

## Control flow

```zylo
fn classify(n: int) -> str:
    if n < 0:
        return "negative"
    elif n == 0:
        return "zero"
    else:
        return "positive"

i = 0
while i < 3:
    i += 1
    if i == 2:
        continue
    print(classify(i))

for k in range(1, 4):
    print(k)
for x in [10, 20]:
    print(x)
```

`range(n)` and `range(a, b)` can be iterated by a `for` (or a comprehension's `for`).

A `for` or `while` may end with an `else:` block, as in Python: it runs when the loop finishes normally, and is
skipped when the loop is left by `break`:

```zylo
for x in [3, 8, 5]:
    if x > 10:
        print("found", x)
        break
else:
    print("nothing above 10")
```

### Comprehensions

List, set and dict comprehensions are written as in Python. Each `for` clause may have `if` filters, and several
clauses nest from left to right:

```zylo
xs = [3, -1, 4, -1, 5]
print([x * 2 for x in xs if x > 0])            # [6, 8, 10]
print({x for x in xs})                         # {-1, 3, 4, 5}
print({w: len(w) for w in ["a", "bb"]})        # {"a": 1, "bb": 2}
print([(i, j) for i in range(3) for j in range(i)])   # [(1, 0), (2, 0), (2, 1)]
print([x if x > 0 else 0 for x in xs])         # a conditional element: [3, 0, 4, 0, 5]
```

The loop variables are local to the comprehension. A set element or dict key must be an `int`, `str`, `bool` or a
tuple of those. A comprehension builds the whole collection (there are no lazy generator expressions yet).

`pass` is a statement that does nothing, for a block that has nothing to do, such as a `match` arm:

```zylo
enum Event:
    Click
    Key(str)

fn on_event(e: Event):
    match e:
        Event.Click:
            pass                     # nothing to do for a click
        Event.Key(k):
            print("key", k)
```

Several statements can share a line when separated by `;`: `a = 1; b = 2`. A `;` at the end of a line is allowed and
ignored; `zylo fmt` puts every statement on its own line. A `;` cannot appear inside brackets.

## Functions

Parameters need types; the return type is optional (omit it for no value). A function with a
return type must return on every path.

```zylo
fn gcd(a: int, b: int) -> int:
    while b != 0:
        t = a % b
        a = b
        b = t
    return a

print(gcd(48, 18))
```

Arguments are passed **by value**: a function that changes a list, dict, set or struct parameter changes its
own copy, never the caller's. When a function modifies a parameter in place (`a.names[k] = v`, `append(xs, 1)`,
`p.bump()`) and then never uses it, the change can only be lost, so the checker rejects it:

```text
error: parameter 'a' is modified but the changes are not visible to the caller: arguments are passed by value;
return it (`-> A`), make the function a method of its struct, or share the state with a `Cell`
```

Use the modified copy (return it, read it, pass it on), make the function a method (`self` is modified in place), or
keep the state in a [`Cell`](#shared-state-with-cell). The same rule applies to the parameters of anonymous functions.

```zylo
struct A:
    names: dict[str, str]

    fn add(self, k: str):
        self.names[k] = "v"          # a method modifies the value it is called on

fn with_name(a: A, k: str) -> A:
    a.names[k] = "v"                 # fine: the changed copy is returned
    return a

a = A({})
a.add("x")
a = with_name(a, "y")
print(a.names)
```

The variable of a `for` loop is a copy of each element too, so the same rule applies to it: `for q in ps: q.x = 9`
changes a value that is thrown away, and is the error `loop variable 'q' is modified but the changes are lost`. Loop over
the indexes (`for i in range(len(ps)): ps[i].x = 9`) to change the list, or use the copy afterwards (`append(out, q)`),
which makes it deliberate.

### Documenting functions

A string literal as the first line of a function or method body is its doc string. It is not a statement: it does not
run and is not part of the body, so a function whose body is only a doc string is valid (it does nothing, and a
function that returns a value still needs its `return`). Only the first string counts; one later in the body is an
ordinary expression statement. A local `fn` inside another function keeps a leading string as a plain statement.

```zylo
fn area(w: int, h: int) -> int:
    "The area of a rectangle."
    return w * h
```

The formatter keeps it, hover and signature help in the editor show it, and the generated Rust carries it as a `///`
doc comment on the function. The compiler also keeps it with the function, so a later feature can read it.

### Default and named arguments

A parameter can have a default value, written `name: type = value`. Callers may leave it out, and may
pass any argument **by name**.

```zylo
fn greet(name: str, greeting: str = "Hello", times: int = 1) -> str:
    return f"{greeting}, {name}!".repeat(times)

print(greet("Ana"))                       # Hello, Ana!
print(greet("Ana", "Hi"))                 # Hi, Ana!
print(greet("Ana", times=2))              # Hello, Ana!Hello, Ana!
print(greet(times=3, name="Bo", greeting="Yo"))
```

- Parameters with a default must come **after** the ones without.
- In a call, positional arguments come first, then named ones (`name=value`). Every parameter is given at most
  once, and every parameter without a default must be given.
- A default must be a compile-time constant: a number, string, `true` / `false`, `none`, an empty list `[]` or dict
  `{}`, an enum variant (`Color.Red`, `Shape.Circle(1.0)`), or a tuple of those. There is no shared mutable default as in Python: every call gets a fresh value.
- Arguments are evaluated in **parameter order**, not in the order written, so `f(b=g(), a=h())` calls `h` first.
- Methods work the same way (`p.move(dy=1.0)`). Built-in functions and variant constructors take positional
  arguments only.

## Functions are values

A function can be passed around, stored and returned. Its type is written `fn(A, B) -> R` (`fn(A)` when it returns
nothing, `fn() -> R` when it takes nothing) and can be used anywhere a type can: parameters, return types, struct
fields, and the elements of lists, dicts, tuples, `Option` and `Result`.

```zylo
fn double(x: int) -> int:
    return x * 2

fn apply(f: fn(int) -> int, x: int) -> int:
    return f(x)

fn twice(f: fn(int) -> int) -> fn(int) -> int:
    return fn(x: int) => f(f(x))

print(apply(double, 3))          # 6: a top-level function used as a value
print(twice(double)(5))          # 20: calling the result of a call
ops: dict[str, fn(int, int) -> int] = {"add": fn(a: int, b: int) => a + b, "mul": fn(a: int, b: int) => a * b}
print(ops["add"](2, 3), ops["mul"](2, 3))
```

Write `(fn(int) -> int)?` for an optional function: a `?` after a function type would otherwise belong to its return type.

### Anonymous functions

`fn(params) => expression` is a function without a name. Parameter types are required, unless the context already says
what the function must be (an argument of a function or built-in method, a typed variable...), and then they may be
left out. The return type is inferred from the expression; write `-> T` before the `=>` to state it.

```zylo
inc = fn(x: int) => x + 1
parse = fn(s: str) -> int? => parse_int(s)
print(inc(1))                    # 2
print([1, 2, 3].map(fn(x) => x * x))
```

Python's `lambda a, b: expression` is accepted too, and means the same as `fn(a, b) => expression`. Its parameters
have no annotations, so it needs a context that gives their types: `xs.map(lambda x: x * 2)` works, but
`f = lambda x: x` alone is an error (write `fn(x: int) => x`).

I chose `=>` after the parameter list over Python's `lambda x: ...` for three reasons: it keeps the word `fn` for
every kind of function, so the same parameter and type syntax is used everywhere; a `:` would be ambiguous inside a
dict literal (`{"k": fn(x: int): x}`) and in `if`/`while` headers; and it makes a one-expression body look like a
value, which is what a callback is. The body is a single expression and ends at the next `,` or `)`.

For a function that needs several statements, define it inside another function with a normal `fn`. It is an ordinary function that can use the variables around it, and its name is a variable holding it:

```zylo
fn make_counter_report(limit: int) -> list[str]:
    fn label(n: int) -> str:
        if n > limit:
            return "big"
        return "small"
    return [1, 5, 9].map(label)

print(make_counter_report(4))    # ["small", "big", "big"]
```

A local `fn` is defined when the line runs, so it cannot call itself (its name does not exist yet inside its own
body); use a top-level function for recursion.

### Closures capture copies

An anonymous or local function can use the variables around it. Like everything in Zylo it captures **values**: when the
function is created it takes a copy of each variable it uses.

```zylo
n = 10
add_n = fn(x: int) => x + n
n = 99
print(add_n(1))                  # 11: it kept the n of 10
```

So a change made after the function was created is not seen inside, and a function can never change the variables it
captured. The checker rejects an assignment (`n = 1`, `xs[0] = 1`, `xs.append(1)`...) to a captured variable inside the
function, because it would silently change a copy; build and return a new value instead, or share the state through a
[`Cell`](#shared-state-with-cell). Parameters and variables
declared inside the function are its own and can be changed freely. `self` cannot be captured: copy what you need into a
local first (`size = self.size`).

### Shared state with `Cell`

Because closures capture copies, two of them cannot share a counter or a list. A `Cell[T]` is a box that can be
shared: `cell(value)` creates one, and **copies of a cell share the same storage**, so a closure that captures it, a
struct that holds it and a function that receives it all see the same value.

```zylo
fn make_counter(count: Cell[int]) -> fn() -> int:
    fn next() -> int:
        count.update(fn(n: int) => n + 1)
        return count.get()
    return next

hits = cell(0)
a = make_counter(hits)
b = make_counter(hits)
print(a(), b(), a(), hits.get())     # 1 2 3 3

names: Cell[list[str]] = cell([])    # an empty literal needs the annotation
names.set(["ana"])
```

| Expression | Meaning |
|---|---|
| `cell(v)` | a new cell holding `v` (any type that has a value) |
| `c.get() -> T` | a **copy** of the current value (changing that copy, for example appending to a list, does not change the cell) |
| `c.set(v)` | replace the value; `v` must be a `T` |
| `c.update(fn(T) -> T)` | replace the value with the function's result |

`Cell[T]` is an ordinary type: it works as a variable annotation, a function parameter or result and a struct field,
and structs holding cells still compare and print. Assigning a cell (`b = a`) or passing it does not copy the box, only
the handle. Two cells are equal when their values are equal (identity does not matter), and a cell prints as
`Cell(value)`. A cell is not JSON data: `to_json` rejects a struct that holds one. Cells are single-threaded (they are
`Rc<RefCell<T>>`); the server in `std.http` runs handlers on one thread, so handlers can share a cell.

### Constants: module-level bindings

A function cannot see the variables of the top level, but it can see a **`const`**: a module-level binding written
`const NAME = value` (or `const NAME: T = value`) at the top level of a file.

```zylo
struct Pet:
    id: int
    name: str

const limit = 10
const greeting = "hello " + "world"
const store: Cell[list[Pet]] = cell([])      # shared, mutable state lives in a Cell

fn add(p: Pet):
    pets = store.get()
    pets.append(p)
    store.set(pets)

fn how_many() -> int:
    return len(store.get())

add(Pet(1, "rex"))
print(how_many(), limit)                    # 1 10
```

The rules:

- **Where**: only at the top level of a module (a `const` inside a function, `if` or loop is a syntax error). Every
  function, method and closure of the module reads it by its name; a parameter or local with the same name hides it.
- **The value** is computed once, the first time it is read, so it can only build data: literals, operators, list,
  dict, set and tuple literals, struct and enum-variant constructors, `cell(...)`, `some`, `ok`, `err`, and **the
  constants defined above it**. Calling a function or a method, an f-string, a closure or a variable is an error. So
  constants cannot depend on each other in a cycle: a value can only use constants that come before it.
- **Reading** a constant gives a copy of its value, like reading a variable. It cannot be reassigned or modified in
  place (`x = 2`, `xs.append(1)`, `p.a = 2` are errors, at the top level too). A `Cell` is how a constant holds state
  that changes: the constant (the handle) never changes, `store.set(...)` and `store.update(...)` change what it holds.
  An empty collection needs the annotation (`const names: Cell[list[str]] = cell([])`).
- **Modules**: constants of a library module are importable like functions (`import lib` then `lib.store`, or
  `from lib import store`); a name starting with `_` is private. All the importers see the same cell. A constant has
  to be of the module that defines it: assigning to an imported one is an error.
- **Visibility**: a constant is visible only in its own module and in the modules that import it by name. A `const` of
  the entry file is not visible to the modules it imports (the entry file cannot be imported), so a local variable of
  a library function may have the same name as it without any clash; a library cannot read a constant of the entry file
  or of a module it does not import.
- **Threads**: a constant compiles to a Rust `thread_local!` (consistent with `Cell` being `Rc<RefCell<T>>`), so every
  thread has its own copy. The `std.http` server runs handlers on the thread that called `serve`, so handlers share
  the state of the constants initialised there. Zylo has no threads of its own.

### Calling function values

`f(x)` calls a variable of function type, `handlers["GET"](req)` the result of any expression, and
`self.handler(req)` a field of function type (the field and a method cannot share a name, so there is no ambiguity).

```zylo
struct Button:
    label: str
    on_click: fn(str) -> str

    fn click(self) -> str:
        return self.on_click(self.label)

b = Button("ok", fn(s: str) => f"clicked {s}")
print(b.click())
print(b.on_click("direct"))
```

Function values are cheap to copy (they are reference counted), so passing and storing them never clones the code.
They cannot be compared or printed: `==`, `print`, f-strings and `str()` reject a function, or a struct, enum or
collection that contains one. A struct holding a function still works as any other struct otherwise. To use a method as a
value, wrap it: `fn(x: int) => counter.add(x)` (the receiver is captured by copy). Built-in and `extern` functions are
wrapped the same way.

## Lists

```zylo
xs = [3, 1, 2]
xs.append(10)
xs[0] = 99
print(xs)              # [99, 1, 2, 10]
print(xs[1:3])         # [1, 2]
print(xs[-1], xs[:-1]) # 10 [99, 1, 2]
grid = [[1, 2], [3, 4]]
grid[1][0] = 7
print(grid)            # [[1, 2], [7, 4]]
print(2 in xs, len(xs))
```

- Indexing starts at 0 and is checked: an out-of-range index stops the program (exit code 101).
  A negative index counts from the end (`xs[-1]` is the last element) when the list is a variable or field.
- Slices `xs[a:b]`, `xs[:b]`, `xs[a:]`, `xs[:]` never fail: bounds are clamped, and may be negative.
- Assigning a list to another variable copies it.
- Methods: `append(v)`, `pop()` (an `int?`: `none` on an empty list), `insert(i, v)`, `remove(v)` (a `bool`:
  was it there?), `clear()`, `reverse()`, `sort()`, `extend(other)`, `index(v)` (an `int?`), `count(v)`.
  `append(xs, v)` is the same as `xs.append(v)`.
- Methods that take a function (see [Functions are values](#functions-are-values)); `T` is the element type:

| Method | Result |
|---|---|
| `xs.map(f)` | `f: fn(T) -> U`; a new `list[U]` |
| `xs.filter(f)` | `f: fn(T) -> bool`; a new list with the elements for which it is true |
| `xs.fold(init, f)` | `f: fn(U, T) -> U`; folds from the left starting at `init`; returns `U` |
| `xs.reduce(f)` | `f: fn(T, T) -> T`; like `fold` with the first element as start; a `T?` (`none` when empty) |
| `xs.sort_by(key)` | `key: fn(T) -> K` (`K` int, float, str, bool or tuples of those); sorts in place, stable |
| `xs.any(f)`, `xs.all(f)` | `f: fn(T) -> bool`; a `bool` (`all` of an empty list is true) |
| `xs.find(f)` | `f: fn(T) -> bool`; the first element for which it is true, a `T?` |

```zylo
words = ["pear", "fig", "banana", "kiwi"]
lengths = words.map(fn(w) => len(w))
long_ones = words.filter(fn(w) => len(w) > 3)
total = lengths.fold(0, fn(acc, n) => acc + n)
words.sort_by(fn(w) => len(w))
print(lengths, long_ones, total, words)
print(words.any(fn(w) => w == "fig"), words.all(fn(w) => len(w) > 3), words.find(fn(w) => w.startswith("b")))
```

## Strings

```zylo
name = "Ana"
n = 3
print(f"hi {name}! {n + 1} {2.5:.2f} {n:>4} {n:03d}")   # f-strings
print("tab\there", 'single quotes', "a" + "b")
s = "  Hello, World  ".strip()
print(s.upper(), s.split(", "), s[0:5], s[-1])
print(",".join(["a", "b"]), s.replace("World", "Zylo"), s.find("World"))
print("lo" in s, len("héllo"))
for ch in "hi":
    print(ch)
```

- Strings use `"` or `'`. Escapes: `\n \t \r \0 \\ \" \'`.
- **f-strings** `f"... {expr} ..."` accept any expression, and a format spec after `:` — a width and
  alignment (`>8`, `<8`, `^8`, `05`), a precision (`.2`) and a type (`f`, `d`, `s`, `x`, `X`, `b`).
  Write `{{` and `}}` for literal braces. Inside an f-string use the other quote type for nested strings.
- Strings are indexed and sliced by **character**: `s[i]` is a one-character `str`; `len(s)` counts characters.
- Methods: `strip()`, `upper()`, `lower()`, `split()` (on whitespace) or `split(sep)`, `join(list)` (called on the
  separator), `replace(a, b)`, `startswith(p)`, `endswith(p)`, `find(sub)` (an `int?`), `count(sub)`, `lines()`,
  `chars()`, `repeat(n)`.
- `x in s` tests for a substring. Iterating over a string yields its characters.

## Tuples

```zylo
fn divmod(a: int, b: int) -> tuple[int, int]:
    return a / b, a % b

q, r = divmod(17, 5)
print(q, r)                  # 3 2
a, b = 1, 2
a, b = b, a                  # swap
pair = (1, "x")
print(pair, pair[1])         # (1, "x") x
for n, s in [(1, "a"), (2, "b")]:
    print(n, s)
```

A tuple groups two or more values of any types: `tuple[int, str]`. It is immutable, compared field by
field, and indexed with a **literal** (`t[0]`). `a, b = ...` unpacks into variables (new or existing), also in
a `for` header and in `return a, b`.

## Dicts and sets

```zylo
ages = {"ana": 30, "bob": 25}
ages["cy"] = 41
ages["ana"] += 1
print(ages)                           # {"ana": 31, "bob": 25, "cy": 41}
print("bob" in ages, len(ages))
for name, age in ages.items():
    print(name, age)
print(ages.get("zed"), ages.get("zed", 0))   # None 0
tags: set[str] = {"b", "a"}
tags.add("c")
print(tags, "a" in tags)              # {"a", "b", "c"} true
empty: dict[str, list[int]] = {}
```

- `dict[K, V]` and `set[T]`; keys and elements must be `int`, `str`, `bool` or tuples of those.
- **Iteration and printing are in sorted key order**, so output is deterministic (this differs from Python,
  which keeps insertion order). Iterating a dict yields its keys.
- `d[k]` on a missing key stops the program (exit code 101); use `d.get(k)` (a `V?`) or `d.get(k, default)`.
- `{}` and `{x}` need context to tell dict from set: annotate empty ones (`d: dict[str, int] = {}`).
- Dict methods: `get`, `keys()`, `values()`, `items()` (a list of `(key, value)` tuples), `pop(k)` (a `V?`),
  `clear()`. Set methods: `add(v)`, `remove(v)` (a `bool`), `union(o)`, `intersection(o)`, `difference(o)`, `clear()`.

## Input, output and files

```zylo
args = argv()                       # the arguments after the program: `zylo run prog.zy a b`
name = input("name? ")              # prints the prompt, reads one line
print(f"hello {name}, you passed {len(args)} arguments")

total = 0
while true:
    line = read_line()              # a str?: none at the end of the input
    if line is none:
        break
    n = parse_int(line)
    if n is none:
        eprint("skipping", line)    # to standard error
        continue
    total += n
print(total)

result = write_file("notes.txt", "one\ntwo\n")
if result is err:
    print("could not write:", result)
else:
    print(read_file("notes.txt"))   # Ok("one\ntwo\n")
print(env("HOME").unwrap_or("?"), file_exists("notes.txt"))
```

- **Arguments:** `zylo run prog.zy a b` passes `a` and `b` to the program. A built binary receives them directly.
  Put `--` first to pass something that looks like an option.
- **Input:** `input(prompt)` reads a line without its line ending and stops the program (exit code 101) at the end of the
  input; `read_line()` returns `none` instead; `read_stdin()` reads everything.
- **Files** return a `Result` whose error is a message that includes the path, so failures are values, not crashes:
  `read_file(path)` (`Result[str, str]`), `write_file(path, text)` and `append_file(path, text)` (`Result[int, str]`: the
  number of characters written), `list_dir(path)` (`Result[list[str], str]`, sorted) and `file_exists(path)` (`bool`).
- **Environment:** `env(name)` is a `str?`. `eprint(...)` is `print` for standard error.
- **Time:** `time()` is the Unix time in seconds (a `float`), `sleep(seconds)` pauses.

## Structs

```zylo
struct Point:
    x: float
    y: float

    fn dist2(self) -> float:
        return self.x * self.x + self.y * self.y

    fn move(self, dx: float, dy: float):
        self.x += dx
        self.y += dy

p = Point(3.0, 4.0)
print(p.dist2())    # 25.0
p.move(1.0, 1.0)
print(p)            # Point(x=4.0, y=5.0)
```

- The constructor takes the fields in order, positionally or by name (see below).
- Structs are **values**: `q = p` copies. Passing one to a function copies it too.
- Methods take `self` first. The compiler infers whether a method modifies `self` (also when it
  does so by calling another method that does), so there is no `mutating` keyword.
- Fields can be structs or lists, and `==` compares structs field by field. A struct cannot contain
  itself directly; use a `list` of it.
- Structs and methods are defined at the top level.

### Field defaults and named constructor arguments

A field may have a default value (a compile-time constant, like a parameter default). The constructor then lets
you skip it, and any field can be passed by name.

```zylo
struct Config:
    host: str = "localhost"
    port: int = 8080
    tags: list[str] = []
    debug: bool = false

a = Config()
b = Config(port=9000, debug=true)
c = Config("example.com", 80)
print(a)    # Config(host="localhost", port=8080, tags=[], debug=false)
print(b.port, c.host)
```

Fields with defaults must come after the ones without, exactly like parameters.

## Enums and `match`

An enum is a value that is exactly one of several **variants**, and each variant can carry its own data.

```zylo
enum Shape:
    Circle(float)
    Rect(float, float)
    Empty

fn area(s: Shape) -> float:
    match s:
        Shape.Circle(r):
            return 3.0 * r * r
        Shape.Rect(w, h):
            return w * h
        Shape.Empty:
            return 0.0

print(area(Shape.Rect(2.0, 3.5)))    # 7.0
print(Shape.Circle(1.0))             # Circle(1.0)
```

- Build a variant with the enum's name: `Shape.Circle(2.0)`, or `Shape.Empty` when it carries nothing.
- `match` takes one arm per variant, written `Enum.Variant(a, b):`; the names bind the variant's data, in order, and
  live only inside the arm. Use `_` as a name to ignore one value.
- A `match` must cover **every** variant, or end with a `_:` arm for the rest. Forgetting a variant is a compile
  error, so adding a variant to an enum shows you everything that has to change.
- A `_` arm that could never run (everything is already matched) and a variant matched twice are errors too.
- Enums are values, like structs: they are copied when assigned or passed, compare with `==`, and can be stored in
  lists, dicts' values, structs, `Option` and `Result`. An enum cannot contain itself directly; use a `list`.
- Enums, like structs, are defined at the top level and can be imported: `sh.Shape.Circle(1.0)`.
- `match` also works on `int`, `str`, `bool`, `Option` and `Result` (see below).

### Methods on enums

An enum can have methods, written like struct methods after the variants. `self` is the enum value, and the usual
body is a `match self:`.

```zylo
enum Shape:
    Circle(float)
    Rect(float, float)
    Empty

    fn area(self) -> float:
        match self:
            Shape.Circle(r):
                return 3.0 * r * r
            Shape.Rect(w, h):
                return w * h
            Shape.Empty:
                return 0.0

    fn scaled(self, k: float = 2.0) -> Shape:
        match self:
            Shape.Circle(r):
                return Shape.Circle(r * k)
            Shape.Rect(w, h):
                return Shape.Rect(w * k, h * k)
            _:
                return self

print(Shape.Rect(2.0, 3.0).scaled().area())    # 24.0
```

Enum values are immutable, so a method cannot change `self`; it returns a new value instead.

### Matching on values, `Option` and `Result`

`match` also takes an `int`, `str` or `bool` and matches literals, and takes an `Option` or `Result` and matches
`some(x)` / `none` and `ok(v)` / `err(e)`, binding the inner value.

```zylo
fn describe(n: int) -> str:
    match n:
        0:
            return "zero"
        1:
            return "one"
        -1:
            return "minus one"
        _:
            return "many"

fn command(s: str) -> int:
    match s:
        "start":
            return 1
        "stop":
            return 2
        _:
            return 0

fn show(x: int?) -> str:
    match x:
        some(v):
            return f"got {v}"
        none:
            return "nothing"

fn unwrap_or_zero(r: Result[int, str]) -> int:
    match r:
        ok(v):
            return v
        err(_):
            return 0

fn yes_no(b: bool) -> str:
    match b:
        true:
            return "yes"
        false:
            return "no"

print(describe(1), command("stop"), show(some(3)), unwrap_or_zero(err("x")), yes_no(true))
```

- Literal arms are integers (optionally negative), strings and `true` / `false`. Floats are not matched (equality on
  floats is a trap); use `if`.
- A `match` on an `int` or `str` must end with a `_:` arm (an `int` match can also be complete with
  [range patterns](#nested-patterns-and-ranges)). A `match` on a `bool` is complete with both `true` and
  `false`; `Option` needs `some` and `none`, `Result` needs `ok` and `err`; otherwise add `_:`.
- As with enums, an arm that can never run (a repeated literal, a `_` after everything is covered) is an error.
- `some(x)`, `ok(v)` and `err(e)` hold exactly one pattern: a name that binds it, `_` that ignores it, or a nested
  pattern. The bound names live inside the arm.
- `is some` / `is ok` narrowing is unchanged and still the lighter way to test a single case.

### Guards and or-patterns

An arm can carry a guard, `Pattern if condition:`, which may use the names the pattern binds. Several patterns can
share one arm with `|`.

```zylo
enum Color:
    Red
    Green
    Blue
    Rgb(int, int)
    Gray(int)

fn describe(c: Color) -> str:
    match c:
        Color.Red | Color.Green:
            return "warm-ish"
        Color.Rgb(a, b) if a > b:
            return "a is bigger"
        Color.Rgb(a, _) | Color.Gray(a):
            return f"level {a}"
        Color.Blue:
            return "blue"

fn size(n: int) -> str:
    match n:
        0 | 1:
            return "tiny"
        _ if n < 0:
            return "negative"
        _:
            return "big"

print(describe(Color.Red), describe(Color.Gray(4)), size(1), size(-3))
```

- A guard must be a `bool`. Guards work on every kind of pattern, including `_` and literals.
- An arm with a guard does **not** count toward exhaustiveness, because the guard may reject the value: another arm
  (or a final `_:`) must still cover the case. A `_ if cond:` arm is not a catch-all.
- In an or-pattern every alternative must bind the same names with the same types (`Color.Rgb(a, _) | Color.Gray(a)`
  is fine; `Color.Rgb(a, b) | Color.Gray(a)` is an error). Alternatives that bind nothing, such as literals and
  data-less variants, combine freely. `_` cannot be an alternative, since it already matches everything.
- Repeating a value or variant that an earlier unguarded arm (or alternative) already matched is an error.
- With a guard, the whole arm is `Pattern | Pattern if cond:`: the guard applies to all alternatives.

### Nested patterns and ranges

Patterns nest: the data of a variant, the value inside `some` / `ok` / `err` and the elements of a tuple are patterns
themselves. Inside another pattern a bare name binds the value, `_` ignores it and anything else (a literal, a range, a
variant) tests it. An `int` can be matched against ranges: `1..5` (5 excluded), `1..=5` (5 included), `5..` (no upper
end), `..5` and `..=5` (no lower end); the ends are integer literals, negative ones included. A `match` can also take a
tuple, `match (a, b):`.

```zylo
enum Shape:
    Circle(float?)
    Rect(int, int)
    Named(str, int?)

fn describe(s: Shape) -> str:
    match s:
        Shape.Circle(some(r)):
            return f"circle {r}"
        Shape.Circle(none):
            return "circle of unknown size"
        Shape.Rect(0, _) | Shape.Rect(_, 0):
            return "flat"
        Shape.Rect(w, h) if w == h:
            return f"square {w}"
        Shape.Rect(w, h):
            return f"{w} by {h}"
        Shape.Named("sun", _):
            return "the sun"
        Shape.Named(name, some(n)):
            return f"{name} #{n}"
        Shape.Named(name, none):
            return name

fn age(n: int) -> str:
    match n:
        ..0:
            return "invalid"
        0..3:
            return "baby"
        3..=12:
            return "child"
        13..:
            return "older"

fn parse(r: Result[tuple[int, str], str]) -> str:
    match r:
        ok((0, label)):
            return f"zero {label}"
        ok((n, _)) if n < 0:
            return "negative"
        ok((n, label)):
            return f"{label}: {n}"
        err(e):
            return e

fn both(a: bool, b: int?) -> int:
    match (a, b):
        (true, some(1 | 2)):
            return 1
        (true, some(_)) | (_, none):
            return 2
        (false, some(n)):
            return n

print(describe(Shape.Rect(2, 2)), age(7), age(-1), parse(ok((3, "x"))), both(true, some(2)))
```

How a `match` with nested patterns is checked:

- **Exhaustiveness is exact.** The compiler works out the values no arm matches and names them in the error, with `_`
  for the parts that do not matter: `` `match` on Shape does not cover Shape.Circle(none) ``, or
  `` `match` on int does not cover 0..=4 ``. Ranges can therefore cover a whole `int` without a `_:`
  (`..0`, `0..=9`, `10..`), while a plain `int` or `str` match still needs one. As before, an arm with a guard never
  counts.
- **Unreachable arms are errors.** An arm (or one alternative of an or-pattern) that every earlier unguarded arm
  already matches can never run: `this arm can never run`, or `` `some(1)` is matched twice `` when it repeats an earlier
  pattern exactly. Overlapping ranges are fine as long as the later arm still matches something new.
- **Or-patterns nest too**: `some(1 | 2)`, `(1 | 2, true)`. Every alternative binds the same names with the same types,
  and `_` cannot be an alternative.
- A name cannot be bound twice in one pattern, a range must contain at least one value (`5..5` is an error), and a
  binding named like a variant of the enum it matches (`some(Red)`) is rejected: write `Color.Red` or pick another name.
- Strings can be matched at any depth (`Shape.Named("sun", _)`); `str` has infinitely many values, so some arm must
  still cover the rest.
- Generic enums and functions work in patterns: `Opt.Some(some(x))` inside `fn pick[T](o: Opt[T?], d: T) -> T`.

The algorithm is Maranget's usefulness check, documented in `zylo/semantics/exhaustive.py`.

### Struct patterns, `@` bindings and catch-all names

A struct is matched by naming the type and the fields to look at: `Point(x=0, y)`. Each element is `field=pattern`, or just
`field`, the shorthand for `field=field` that binds the field to a variable of the same name. Fields that are not
mentioned match anything, so `Point(x=0)` is a partial pattern and `Point()` matches every `Point`. The patterns of the
fields are ordinary patterns, so they nest, take guards, or-patterns and ranges, and work on generic structs
(`Box(value=0)`, or `Box[int](label)`) and on structs of another module (`geo.Point(x=0)`).

`name @ pattern` matches what the pattern matches *and* binds the whole value to `name`: `n @ 1..=9`, `big @ (100 | 200)`,
`c @ Shape.Circle(_)`. The pattern after the `@` cannot bind names of its own (`c @ Shape.Circle(r)` is an error): bind the
whole value or its parts.

A bare name at the top of an arm is a catch-all that binds the whole value, like `_` with a name: `other:`. It
matches everything the earlier arms left, so an arm after it can never run. There is no ambiguity with enum variants
or constants: a variant is always written with its enum (`Shape.Circle`), a pattern is never a constant, and a bare name
that is also a variant of the matched enum (`Circle:`) is an error that tells you to write `Shape.Circle`.

```zylo
struct Point:
    x: int
    y: int

struct Segment:
    from_: Point
    to: Point
    label: str

enum Shape:
    Circle(int)
    Dot(Point)

fn place(p: Point) -> str:
    match p:
        Point(x=0, y=0):
            return "origin"
        Point(x=0, y):
            return f"on the y axis at {y}"
        Point(y=0, x=far @ 100..):
            return f"far on the x axis ({far})"
        Point(x, y=0):
            return f"on the x axis at {x}"
        other:
            return f"at ({other.x}, {other.y})"

fn describe(seg: Segment) -> str:
    match seg:
        Segment(from_=Point(x=0, y=0), to=Point(x, y), label="path"):
            return f"path from the origin to {x},{y}"
        Segment(label=name @ ("a" | "b")):
            return f"short name {name}"
        Segment(label):
            return label

fn kind(s: Shape) -> str:
    match s:
        c @ Shape.Circle(_):
            return f"round {c}"
        Shape.Dot(Point(x=0)):
            return "dot on the y axis"
        rest:
            return f"{rest}"

fn grade(n: int) -> str:
    match n:
        d @ 1..=9:
            return f"digit {d}"
        other:
            return f"number {other}"

print(place(Point(0, 3)), describe(Segment(Point(0, 0), Point(1, 2), "path")), kind(Shape.Circle(2)), grade(7))
```

How these are checked:

- A field must exist (`struct Point has no field 'z'`), is written once, and its pattern must fit the field's type.
  Exhaustiveness treats a struct as a tuple of its fields, so the error names what is left over: `` `match` on Point does
  not cover Point(x=..=-1), Point(x=1..) `` for a lone `Point(x=0)`.
- A struct pattern names the struct as a type (`Point(...)`), while a variant needs its enum (`Shape.Dot(...)`); writing
  `Dot(...)` is an error that says so.
- Alternatives *inside* a pattern are checked against each other, not only the alternatives of a whole arm:
  `some(1 | 1)` is an error (`` `1` is matched twice ``), and so is `some(1..=5 | 2..=3)` (the second alternative can never run).
- On a `str` scrutinee, `other:` and `s @ "a"` bind a `String`; inside a struct, a tuple or a variant a bound string is
  already one.

## Option and Result

Zylo has no exceptions. A value that may be missing is `T?`; an operation that may fail is
`Result[T, E]`.

Constructors are `none`, `some(x)`, `ok(x)` and `err(e)`. They take their type from context —
an annotation, a parameter, a return type, a field — so an unannotated `none` or `ok(1)` is an error.

```zylo
fn find_positive(xs: list[int]) -> int?:
    for x in xs:
        if x > 0:
            return some(x)
    return none

print(find_positive([-1, 3]))     # Some(3)
print(find_positive([-1]))        # None
```

### Checking with `is` — and type narrowing

`x is some`, `x is none`, `r is ok` and `r is err` are boolean expressions. When you test a plain
variable in an `if`, its type is **narrowed** inside the branches:

```zylo
fn describe(r: Result[int, str]) -> str:
    if r is ok:
        return "value " + str(r)     # r is an int here
    return "error " + r              # ...and a str here (r is err)

x: Result[int, str] = ok(1)
print(describe(x))
```

**Early exit** narrows the rest of the block. This is the idiomatic way to unwrap:

```zylo
fn add_one(s: str) -> int?:
    n = parse_int(s)
    if n is none:
        return none
    return some(n + 1)       # n is a plain int from here on

print(add_one("41"))
```

**Fields narrow too.** A field path (`p.name`, `self.limit`, `req.user.email`) can be tested like a variable, so you
no longer copy it to a local first:

```zylo
struct Patch:
    name: str?
    age: int?

fn describe(p: Patch) -> str:
    if p.name is some:
        return "name " + p.name          # p.name is a plain str here
    return "no name"

fn next_age(p: Patch) -> int:
    if p.age is none:
        return -1
    return p.age + 1                     # narrowed for the rest of the block

print(describe(Patch(name=some("Ada"), age=none)))
print(next_age(Patch(name=none, age=some(41))))
```

Narrowing rules and limits:

- It applies to plain variables (`x is some`) and to field paths made only of names and fields (`p.name`, `self.a.b`),
  not to call results or indexed elements (`xs[0].name`).
- The condition must be exactly one `is` check (`x is some and y > 0` does not narrow).
- A narrowed variable cannot be reassigned inside the region where it is narrowed.
- A narrowed field path is narrowed only while nothing can change it. In the region where it holds (the branch, or the
  rest of the block after an early exit) it is an error to assign the path, a part of it, or its owner (`p.name = ...`,
  `p = ...`), or to call a method that modifies the owner (`p.clear()`). Writing a sibling field
  (`p.items.append(1)`, `p.n = 2`) is fine.
- Closures and local functions do not see a field narrowing: copy the field to a local first.
- For a `Result`, the `ok` branch sees the value and the `err` branch sees the error.
- The narrowed value is already unwrapped: `op.field.unwrap()` or `x.unwrap_or(0)` inside the branch is an error
  that says *already narrowed* (it is not silently accepted, so a stray `.unwrap()` is never mistaken for a second check).
  Drop the call and use the value directly.

### Multi-line literals

Inside `(...)`, `[...]` or `{...}` a line break does not end the statement, and indentation does not matter, so long
lists, dicts, tuples and calls can be written one item per line. A trailing comma is allowed. Comments and blank lines may
appear between the items.

```zylo
routes = {
    "home": [1, 2],
    "about": [
        3,
        4,
    ],
}
point = (
    10,
    20,
)
print(len(routes), point)
```

A line that is not indented past the line that opened a bracket and does not start with a closing bracket is taken as
the start of the next statement, so a forgotten `)` is reported where it happened. `zylo fmt` prints such a literal on
one line when it fits in 88 columns and one item per line otherwise (see [the formatter](editors.md#the-formatter)).

### The `?` operator

`expr?` unwraps an `Option` or `Result`, or returns early with `none` / the error. The enclosing
function must return an `Option` (for an `Option`) or a `Result` (for a `Result`) whose error type is the same or
can hold it (see [Custom error types](#custom-error-types)).

```zylo
fn parse_pair(a: str, b: str) -> Result[int, str]:
    x = parse_int(a)
    y = parse_int(b)
    if x is none:
        return err("not a number: " + a)
    if y is none:
        return err("not a number: " + b)
    return ok(x + y)

fn double_sum(a: str, b: str) -> Result[int, str]:
    s = parse_pair(a, b)?
    return ok(s * 2)

print(double_sum("4", "5"))      # Ok(18)
```

### Custom error types

An error type is an ordinary `enum`. When a function returns `Result[T, AppError]` and `?` meets a `Result` with a
different error type `E`, it wraps the error in the variant of `AppError` that holds exactly one `E`:

```zylo
enum ParseError:
    Empty
    NotANumber(str)

enum AppError:
    Parse(ParseError)
    Io(str)

fn parse(s: str) -> Result[int, ParseError]:
    if s == "":
        return err(ParseError.Empty)
    n = parse_int(s).ok_or(ParseError.NotANumber(s))
    return ok(n?)

fn load(name: str) -> Result[str, str]:
    if name == "missing":
        return err("no such file: " + name)
    return ok("42")

fn run(name: str) -> Result[int, AppError]:
    text = load(name)?        # a str error becomes AppError.Io(...)
    n = parse(text)?          # a ParseError becomes AppError.Parse(...)
    return ok(n)

print(run("ok"))              # Ok(42)
print(run("missing"))         # Err(Io("no such file: missing"))
```

The rules:

- The variant must hold exactly one value of the error's type, and only one variant may (two `str` variants are
  ambiguous: convert with `map_err` instead).
- Only one step: `?` does not chain conversions (`ParseError` inside `Parse` inside another enum).
- With no matching variant, the error says which one to add, for example *add a variant like `Parse(ParseError)` to
  AppError*.
- A `?` on an `Option` still needs the function to return an `Option`; turn it into a `Result` first with
  `ok_or(error)`.

### Methods

`x.unwrap()` returns the value or crashes (exit code 101). `x.unwrap_or(default)` returns the
value or the default.

On an `Option`, `x.ok_or(e)` gives a `Result`: `ok(value)`, or `err(e)` when there is none. On a `Result`,
`r.map_err(f)` keeps a success and passes an error through the function `f`, so the error type can change:

```zylo
fn check(n: int) -> Result[int, int]:
    if n > 100:
        return err(n)
    return ok(n)

r = check(500).map_err(fn(n: int) => "too big: " + str(n))
print(r)                      # Err("too big: 500")
age: int? = none
print(age.ok_or("no age"))    # Err("no age")
```

`print` shows these values as `Some(3)`, `None`, `Ok(18)` and `Err("message")`.

## Generics

A function, struct or enum can take **type parameters** in square brackets, so one definition works for many types:

```zylo
fn first[T](xs: list[T]) -> T:
    return xs[0]

struct Box[T]:
    value: T

    fn get(self) -> T:
        return self.value

    fn set(self, v: T):
        self.value = v

enum Maybe[T]:
    Just(T)
    Nothing

    fn or_else(self, fallback: T) -> T:
        match self:
            Maybe.Just(x):
                return x
            Maybe.Nothing:
                return fallback

print(first([1, 2, 3]), first(["a", "b"]))     # 1 a
b = Box(value=1.5)
b.set(b.get() * 2.0)
print(b)                                        # Box(value=3.0)
print(Maybe.Just(4).or_else(0))                 # 4
```

**Type arguments are inferred.** At a call the compiler matches each argument's type with the declared parameter type
(`list[T]` with `list[int]` gives `T = int`); every use of the same `T` must agree. What the arguments do not decide
comes from the type the context expects, and an argument that cannot be typed alone (`none`, `[]`, an anonymous function
whose parameter types depend on `T`) is checked last:

```zylo
struct Box[T]:
    value: T

enum Maybe[T]:
    Just(T)
    Nothing

fn map_all[T, U](xs: list[T], f: fn(T) -> U) -> list[U]:
    out: list[U] = []
    for x in xs:
        append(out, f(x))
    return out

fn or_default[T](x: T?, fallback: T) -> T:
    return fallback

lengths = map_all(["a", "bb"], fn(s) => len(s))   # list[int]: U comes from the function's result
nothing: Maybe[str] = Maybe.Nothing                # T comes from the annotation
empty: Box[list[int]] = Box(value=[])
print(or_default(none, 3))                         # 3
```

A type parameter that nothing determines is an error that tells you so (`cannot infer type parameter T of make`).
**Write the arguments yourself** when you want to, or must: `first[int](xs)`, `Box[str](value="x")`,
`Maybe[int].Nothing`, `util.first[Point](points)`, and in types `Box[int]`, `Pair[str, list[int]]`. The brackets after a
name are read as type arguments when they hold types (built-in names or capitalised names) and a `(` or `.` follows;
`table[key](x)` still indexes a variable. A function cannot be indexed, so once the compiler knows that a name is a
function, the brackets after it are type arguments whatever they hold: `first[point](xs)` and `pick[point, int](a, 1)`
work with a lowercase struct even when `first` comes from another module.

**The body is checked once, for every type.** Inside a generic definition a `T` can be stored, passed around and returned,
but nothing more: `a > b`, `a + b`, `print(a)` or `a == b` on a plain `T` are errors, because some type might not allow them.
Ask for what you need with a **bound**: `T: Ord`, or several with `+`:

| Bound | Gives `T` | Accepted types |
|---|---|---|
| `Eq` | `==`, `!=`, `in` | anything without a function inside |
| `Show` | `print`, f-strings | anything without a function inside |
| `Ord` | `<` `>` `<=` `>=`, `min`, `max`, `sorted` | `int`, `float`, `str` |
| `Num` | arithmetic, `abs`, `float(x)`, `sum` | `int`, `float` |
| `Key` | dict keys and set elements | `int`, `str`, `bool`, tuples of those |

`Ord`, `Num` and `Key` include `Eq` and `Show` (and `Num`, `Key` include `Ord`).

```zylo
fn largest[T: Ord](xs: list[T]) -> T:
    best = xs[0]
    for x in xs:
        if x > best:
            best = x
    return best

fn describe[T: Eq + Show](a: T, b: T) -> str:
    if a == b:
        return f"{a} equals {b}"
    return f"{a} differs from {b}"

struct Counter[K: Key]:
    counts: dict[K, int]

    fn add(self, k: K):
        if k in self.counts:
            self.counts[k] = self.counts[k] + 1
        else:
            self.counts[k] = 1

print(largest([3, 9, 4]), largest(["pear", "apple"]))   # 9 pear
print(describe("a", "b"))                               # a differs from b
```

Using a type that lacks the bound is reported where you call: `largest([Point(...)])` says that `Point` cannot be used
for `T`, which is bound by `Ord`. Your own bounds are [traits](#traits).

### Default type arguments

A type parameter can name the type it takes when nothing else decides it, with `= type`. The parameters that have a default
come last, and a default is a plain type (it cannot mention another parameter):

```zylo
struct Counter[T = int]:
    items: list[T] = []

    fn size(self) -> int:
        return len(self.items)

fn zero[T: Num = int]() -> T:
    return 0

a: Counter = Counter()                  # Counter[int]
b = Counter(items=["x", "y"])           # the argument decides: Counter[str]
c = Counter[float]()                    # written
print(a.size(), b.size(), zero())       # 0 2 0
```

A bare `Counter` in a type, and a call that nothing decides, use the default; arguments and the expected type win over it.
The default has to satisfy the parameter's bounds (`T: Num = str` is an error where it is declared). Methods' own type
parameters take no defaults.

### Generic methods

A method can have type parameters of its own, besides those of its struct or enum. They are written after the method's
name and inferred at the call like those of a function (or written: `b.map[str](f)`):

```zylo
struct Box[T]:
    value: T

    fn map[U](self, f: fn(T) -> U) -> Box[U]:
        return Box(value=f(self.value))

    fn pair[U](self, other: U) -> tuple[T, U]:
        return (self.value, other)

enum Maybe[T]:
    Just(T)
    Nothing

    fn map[U](self, f: fn(T) -> U) -> Maybe[U]:
        match self:
            Maybe.Just(x):
                return Maybe.Just(f(x))
            Maybe.Nothing:
                return Maybe.Nothing

struct Log:
    count: int

    fn tag[T: Show](self, x: T) -> str:
        return f"{x}#{self.count}"

b = Box(value=21)
print(b.map(fn(x) => x * 2).value)             # 42
print(b.map(fn(x) => f"<{x}>").value)          # <21>
print(b.map[float](fn(x) => float(x)).value)   # 21.0
print(b.pair("a"))                             # (21, "a")
print(Maybe.Just(2).map(fn(x) => x > 1))       # Just(true)
print(Log(count=3).tag(2.5))                   # 2.5#3
```

A method's parameters may have bounds (`[T: Show]`) and must not reuse a name the struct or enum already declares. The
body is checked once for every type, like any generic. Each list of type arguments a program uses makes an ordinary
method of the struct or enum (`Box[int].map[str]`).

### Generic functions as values

A generic function can be passed around once its type arguments are decided: written (`first[int]`), or taken from the
function type the context expects (a variable with a type, a parameter, a return type). It is an ordinary function value
after that.

```zylo
fn first[T](xs: list[T]) -> T:
    return xs[0]

fn apply_all[T, U](xs: list[T], f: fn(T) -> U) -> list[U]:
    out: list[U] = []
    for x in xs:
        append(out, f(x))
    return out

g = first[int]
h: fn(list[str]) -> str = first
print(g([4, 5]), h(["p", "q"]))                 # 4 p
print(apply_all([[1, 2], [3]], first))          # [1, 3]
```

`g = first` alone is an error: nothing says which `T` is meant. Bounds are checked for the chosen types.

### Numbers in generics

An integer literal can take the type of a parameter bounded by `Num`: it is an `int` when `T` is `int` and a `float`
when `T` is `float`. The other operand (or the declared type, or the other arguments of the call) says which `T` it is:

```zylo
fn add_one[T: Num](a: T) -> T:
    return a + 1

fn total[T: Num](xs: list[T]) -> T:
    acc: T = 0
    for x in xs:
        acc = acc + x
    return acc

fn clamp[T: Num](x: T, low: T, high: T) -> T:
    if x < low:
        return low
    if x > high:
        return high
    return x

print(add_one(1), add_one(1.5))                 # 2 2.5
print(total([1, 2, 3]), total([0.5, 0.25]))     # 6 0.75
```

Only integer literals work this way (a float literal would be wrong for `T = int`: compute in `float(a)` instead), and
only with `Num`: `a + 1` on a `T: Ord` or a plain `T` is an error that says so.

### How generics compile

Generics are **monomorphized**: for every list of type arguments a program uses, the compiler makes a copy of the
definition for those types (`first[int]`, `Box[str]`) and compiles it like hand-written code, so generic code is exactly
as fast as the specialised version and nothing is boxed. The same goes for `to_json`, `from_json` and `json_schema` on a
generic struct (`Pair[int, Point]` has its own functions, and appears in schemas as `Pair_int_Point`). Generics work
across modules and re-exports. See [design.md](design.md#generics) for the reasoning.

- A generic function used as a value needs its type arguments decided (`first[int]`, or an expected function type);
  `g = first` is an error.
- A generic that keeps instantiating itself with bigger types (`f[T]` calling `f[list[T]]`) is stopped with an error
  after 12 levels of nesting.
- Float literals cannot be a `T`.
- In the editor, hovering a name inside a generic body shows its type with the bounds of the parameters it mentions and
  the types the program instantiated them with.

## Traits

A **trait** names a set of methods. A struct or enum **implements** it by listing it after its name and defining those
methods; generic code then asks for it as a **bound**, and may call the trait's methods on its `T`:

```zylo
trait Shape:
    "Something with an area."
    fn area(self) -> float
    fn scale(self, by: float) -> Self

struct Circle(Shape):
    r: float

    fn area(self) -> float:
        return 3.0 * self.r * self.r

    fn scale(self, by: float) -> Circle:
        return Circle(r=self.r * by)

enum Unit(Shape):
    Square(float)

    fn area(self) -> float:
        match self:
            Unit.Square(side):
                return side * side

    fn scale(self, by: float) -> Unit:
        match self:
            Unit.Square(side):
                return Unit.Square(side * by)

fn total[T: Shape](xs: list[T]) -> float:
    acc = 0.0
    for x in xs:
        acc += x.area()
    return acc

fn grown_area[T: Shape + Show](x: T) -> str:
    return f"{x} grows to {x.scale(2.0).area()}"

print(total([Circle(r=1.0), Circle(r=2.0)]))       # 15.0
print(grown_area(Unit.Square(3.0)))                # Square(3.0) grows to 36.0
```

- **Declaring.** `trait Name:` holds method signatures: `fn name(self, a: T) -> R` with no body. There are no default
  methods, and a trait takes no type parameters and has no methods of its own type parameters. `Self` stands for the type
  that implements the trait. A trait may start with a description string, like a struct.
- **Implementing.** `struct Circle(Shape, Named):` (or `enum`) lists the traits, and the type has to define every method
  with the same parameter names, parameter types and result, `Self` replaced by the type itself. Whether a method changes
  `self` does not matter. A generic struct may implement a trait too (`struct Team[T](Named):`).
- **Using.** A bound `T: Shape` can be combined with the built-in bounds (`T: Shape + Show`) and with other traits
  (`T: Shape + Named`), and the trait can come from another module (`T: shapes.Shape`, or imported by name and
  re-exported like a function or a struct). Inside the function the only methods a `T` has are the ones its bounds
  declare, and the body is checked once for every type, like any generic. A type that does not implement the trait is
  reported where you call: *`Sq does not implement trait Shape, which bounds T`*, with the line to add.
- **Cost.** Traits cost nothing at run time: each use of a generic is compiled for its real types (see
  [How generics compile](#how-generics-compile)), so `x.area()` is a plain method call, with no lookup table and no boxing.

What a trait is not: a type. You cannot write `x: Shape` or keep a `list[Shape]` of mixed types (there are no trait
objects); write `list[T]` with `T: Shape`, or an `enum` with one variant per type. A trait can only be implemented by
structs and enums you write (not by `int` or `list`), has no default methods, no supertraits and no type parameters.
`trait` is a keyword.

The mistakes are reported where the trait is listed or implemented, and each says what to write:

| Mistake | Message |
|---|---|
| A method is missing | `'Circle' implements trait 'Shape' but has no method 'scale'; add fn scale(self, by: float) -> Circle:` |
| A signature differs | `method 'scale' of 'Circle' does not match trait 'Shape': expected fn scale(self, by: float) -> Circle, found ...` |
| The trait does not exist, or is a struct | `unknown trait 'Shap' (declared: Shape)`, `'Sq' is a struct, not a trait` |
| A trait is listed twice | `'Circle' implements trait 'Shape' twice` |
| A bound that is neither built-in nor a trait | `unknown bound 'Nope' on type parameter 'T' (available: Eq, Ord, ...)` |
| A method no bound declares | `type parameter T has no method 'area'; declare it with a bound: T: Shape` |

## Typed JSON

`to_json`, `from_json`, `json_schema` and `json_schema_defs` convert between your own types and the `Json` value of
[`std.json`](stdlib.md#stdjson). They are compiler-known built-ins, not generic functions: the type is worked out at
compile time and the compiler writes the conversion code for it (ordinary Zylo functions, one per type). `std.json` is
loaded for you when a program uses them.

```zylo
import std.json as json

enum Role:
    Admin
    Guest

struct User:
    "A registered user."
    name: str
    "Display name."
    age: int
    nickname: str?
    role: Role = Role.Guest
    tags: list[str] = []

u = User("Ana", 31, none, Role.Admin, ["a", "b"])
j = to_json(u)
print(json.stringify(j))
# {"age":31,"name":"Ana","nickname":null,"role":"Admin","tags":["a","b"]}

back = from_json(User, j)                     # Result[User, str]
print(back == ok(u))                          # true

bad = json.parse('{"name": "Bo", "age": "x"}').unwrap()
print(from_json(User, bad))                   # Err("$.age: expected int, got string")
print(from_json(list[int], json.parse("[1, 2.5]").unwrap()))   # Err("$[1]: expected int, got 2.5 (not a whole number)")
print(json.pretty(json_schema(User)))         # the JSON Schema of User
```

- `to_json(value) -> Json` works on `int`, `float`, `bool`, `str`, `list[T]`, `set[T]`, `tuple[...]`, `dict[str, T]` and
  `dict[int, T]`, `T?`, structs and enums built from those, and on `Json` itself (kept as is). A `Result` or a function
  type anywhere inside is a compile error that names the field.
- `from_json(Type, j) -> Result[Type, str]` takes the type as its first argument, written like any type
  (`from_json(list[User], j)`, `from_json(dict[str, int], j)`, `from_json(shapes.Point, j)`).
- `json_schema(Type) -> Json` is the JSON Schema (draft 2020-12, as used by OpenAPI 3.1) of a type.
  `json_schema_defs(Type) -> Json` is an object with the schema of every struct and enum that the type is, or
  contains, keyed by name. A struct or enum nested in another schema is a `{"$ref": "#/components/schemas/Name"}`,
  so `{"components": {"schemas": json_schema_defs(T)}}` is what an OpenAPI document needs.

### How values are encoded

| Zylo | JSON |
|---|---|
| `int`, `float` | number (an `int` is written as a float: integers beyond 2^53 lose precision) |
| `bool`, `str` | boolean, string |
| `list[T]`, `set[T]` | array (a set is written in sorted order) |
| `tuple[A, B]` | array of exactly that many items |
| `dict[str, T]` | object; `dict[int, T]` uses the decimal text of the key (`{"1": ...}`) |
| `T?` | `null` for `none`, otherwise the value |
| struct | object with one member per field, by field name; a `none` field is written as `null` |
| enum with no data in any variant | the variant name as a string: `"Admin"` |
| enum with data | object tagged by `type`: `{"type": "Circle", "value": 2.0}`; several values are `"values": [..]`; a variant without data is `{"type": "Empty"}` |

The tagged form is what OpenAPI generators and most JSON libraries call a discriminated union, it is easy to
describe with `oneOf`, and it reads back unambiguously.

### Reading JSON back

- Errors say where: `$.items[2].price: expected float, got string`. `$` is the root, `.name` a field,
  `[2]` an array position and `["key"]` a dict key.
- A missing field is an error (`$.name: missing required field`) unless the field has a default (the default is used)
  or is an `Option` (`none`). `null` is accepted for an `Option` field only.
- Unknown fields in an object are **ignored**: clients may send more than you read.
- An `int` is read from a whole number that fits 64 bits (`3` and `3.0` are fine, `3.5` and `1e30` are errors).
- A set with repeated items is read as the set of them.

### Documenting types

A string literal as the first line of a struct or enum is its description, and a string literal right after a field
(or an enum variant) describes that field. They become `description` in the schema and nothing else; the formatter
keeps them.

## Endpoints

`endpoint(f)` describes a function as an HTTP endpoint. `f` must be the name of an ordinary top-level function (not
generic, not an `extern fn`); the result is a `std.web.Endpoint`, and `std.web` is loaded for you:

```zylo
import std.web as web
from std.http import Request

struct Pet:
    id: int
    name: str

struct NewPet:
    name: str

fn list_pets(limit: int = 10, tag: str? = none) -> list[Pet]:
    "List pets.\nOptionally filtered by tag."
    return [Pet(1, "rex")]

fn create_pet(body: NewPet) -> Pet:
    return Pet(7, body.name)

fn get_pet(id: int) -> Result[Pet, web.HttpError]:
    if id == 1:
        return ok(Pet(1, "rex"))
    return err(web.HttpError(404, "pet not found"))

ep = endpoint(get_pet)
print(ep.operation.summary)          # "Find a pet." when get_pet has that doc string
reply = ep.handler                   # fn(Request) -> Response: call it with a Request
```

An `Endpoint` has three fields:

- `handler: fn(Request) -> Response` answers one request. It does not know its URL: a router matches the path and
  puts the matched `{name}` segments in `req.path_params` before calling it.
- `operation: Operation` is the OpenAPI description built from the signature, the return type and the doc string (the
  first line is `summary`, the rest `description`). `method` and `path` are empty, and every scalar parameter is a
  `query` parameter: `web.route_operation(op, "GET", "/pets/{id}")` fills in the route and turns the parameters named
  in the path into required `path` parameters.
- `schemas: dict[str, Json]` holds the JSON Schema of every struct and enum the body and the return type mention
  (the same entries as `json_schema_defs`), to be merged into `components/schemas`.

How each parameter is read:

| Parameter | Source |
|---|---|
| `int`, `float`, `bool`, `str` | the path parameter of that name if the route has one, else the query string; required unless it has a default or is `T?` |
| `T?` of these | optional; `none` when missing |
| an enum none of whose variants has data | like a scalar: the variant name (`?sort=Desc`), `422` with `type` `enum` when unknown; described by a `$ref` in `Param.schema` |
| a struct, an enum with data, `Json`, list or dict | the JSON request body (at most one); required unless it has a default |
| `Request` | the raw request |
| default `query(...)` / `path(...)` | the same parameter with a default, constraints and a description, see [Constraints](#constraints-query-and-path) |
| default `depends(g)` | a dependency, see [Dependencies](#dependencies-depends) |

(An enum is a body only when some variant carries data; `Json` is always a body.) Anything else (a tuple, a set, a `Cell`, a function) is a compile error naming the parameter. Query values are
converted with `int`, `float`, `bool` (`true`/`false`/`1`/`0`/`yes`/`no`/`on`/`off`) or as they are.

What the handler answers:

- The return value is serialised with `to_json`: `200` with the JSON body. A function with no return type answers
  `200` and `null`; one returning a `Response` is passed through unchanged.
- `Result[T, HttpError]` documents `T` and turns `err(HttpError(status, detail))` into `{"detail": detail}` with that
  status. Any other error type is a compile error.
- Bad input answers `422` with `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}`, listing every problem:
  `loc` is `["query", "limit"]`, `["path", "id"]` or `["body", "tags", 1, "name"]` (the JSON path of a `from_json`
  error), `type` is `missing`, `int_parsing`, `float_parsing`, `bool_parsing`, `type_error`, `value_error`, or a constraint (see [Constraints](#constraints-query-and-path)). A body that
  is not JSON answers `400` with `{"detail": "invalid JSON body: ..."}`.

The handler and the `Endpoint` constructor are ordinary Zylo functions written by the checker (`_zw_h_*`, `_zw_ep_*`),
like the helpers of typed JSON, so they work across modules and are checked and compiled like user code.

### Success status, operation id and error statuses

- `endpoint(f, status=201)` sets the success status: the handler answers it and the operation's success
  `ResponseSpec` has it. It must be a number literal from 200 to 299 (default 200). A decorator that says
  `status=201` (`@pets.post("/", status=201)`) is still passed to the route function as written, and a success status
  literal is also given to `endpoint(f, status=...)`, so the handler answers 201 too; the route function must declare
  a `status` parameter, as before.
- `operation.operation_id` is the function's name (the part after the module prefix).
- For a function that returns `Result[T, HttpError]` (or uses a dependency that does), `operation.responses` also
  lists one entry per status found in `HttpError(404, ...)` constructors written in the function's own body (and in the
  dependencies it uses), described by the standard reason phrase (`Not Found`). Only a number literal as the first
  argument (or `status=`) is detected; an `HttpError` built elsewhere or with a computed status is still answered but
  not listed.
- **Error bodies are described** like FastAPI does: the `422` response of an endpoint that reads anything from the
  request has the schema `{"$ref": "#/components/schemas/HTTPValidationError"}` (a `detail` list of `ValidationError`
  items: `loc`, `msg`, `type` and an optional `ctx`), and every listed `HttpError` status has
  `{"$ref": "#/components/schemas/HTTPError"}` (`{"detail": "..."}`). Those schemas are added to the endpoint's
  `schemas`, so they reach `components.schemas`. A struct or enum of yours with one of these names keeps its own
  schema (the references then point to it, so avoid the names).

### Constraints: `query` and `path`

A scalar parameter may use `query(...)` (or `path(...)`) as its default, like FastAPI's `Query(...)`. Both are built-in
names (no import), only meaningful in a function given to `endpoint`, and they add a default, constraints and a
description:

```zylo
struct Pet:
    id: int

fn list_pets(
    id: int = path(ge=1, description="The shop"),
    name: str = query(min_length=2, max_length=20),
    limit: int = query(10, ge=1, le=100, description="Page size"),
    min_price: float? = query(none, gt=0.0),
) -> list[Pet]:
    return []
```

- **The default**: the first positional argument of `query(...)` is the default value (a constant, as for any default).
  `query(ge=1)` with no default makes the parameter required. `path(...)` takes no default: a path parameter is always
  required (it is the same as a `query` with no default; the route decides where the value comes from, and the
  operation marks it `in: path` when the route has `{name}`). The usual rule still holds: a required parameter cannot
  follow one with a default, so write the required ones first. A parameter that is `depends(...)` does not count.
- **Constraints** (named arguments, every value a literal): `ge`, `gt`, `le`, `lt` for `int` and `float` (and their
  optionals; an `int` takes whole numbers, a `float` takes either, `-1` and `-0.5` are fine), `min_length` and
  `max_length` (whole numbers, 0 or more) for `str` and `str?`. `description="..."` is a string literal. A constraint on
  another type, a value that is not a literal, a repeated or unknown name, or `query` on a body type (struct, list...)
  is a compile error naming the parameter. (Lists are not read from the query string, so there is no list constraint.)
- **Validation**: a value that parses but breaks a constraint is a `422` item in the same `detail` list as the other
  problems, with FastAPI's `type` and an optional `ctx` holding the limit:
  `{"loc": ["query", "limit"], "msg": "Input should be greater than or equal to 1", "type": "greater_than_equal", "ctx": {"ge": 1}}`.
  The types are `greater_than_equal` (`ge`), `greater_than` (`gt`), `less_than_equal` (`le`), `less_than` (`lt`),
  `string_too_short` (`min_length`) and `string_too_long` (`max_length`). Only the first broken limit of a parameter is
  reported (`ge`, `gt`, `le`, `lt` in that order). Defaults are not validated.
- **The operation**: the parameter's `Param.schema` becomes `{"type": "integer", "minimum": 1, "maximum": 100}` (also
  `exclusiveMinimum`, `exclusiveMaximum`, `minLength`, `maxLength`) and `Param.description` is the description.
- **Dependencies**: the same markers work in the parameters of a `depends(g)` function. A parameter name read by the
  endpoint and by dependencies is one parameter: their constraints are merged (each constraint is checked and reported
  once, the first description wins). Giving the same constraint different values (`ge=1` in one, `ge=2` in the other) is
  a compile error.
- **Calling the function yourself** uses the default of `query(10, ...)` (a `query(...)` with no default is a required
  argument); constraints are not checked then, only by the handler.
- `query` and `path` may still be used as the names of your own functions or variables; in the default of a parameter
  they always mean the markers.

`body(description=...)` is not available: a request body is described by the schema of its type (see
[Documenting types](#documenting-types)).

### Headers and cookies: `header` and `cookie`

`header(...)` and `cookie(...)` work like `query(...)` (same default, constraints and description), but the value comes
from a request header or a cookie, like FastAPI's `Header` and `Cookie`:

```zylo
fn me(
    session: str = cookie(description="Session id"),
    x_token: str = header(min_length=3),
    user_agent: str = header("unknown"),
    retries: int = header(0, ge=0, le=5),
    theme: str? = cookie(none),
) -> str:
    return session + " " + user_agent
```

- **Header names**: an underscore in the parameter name is a hyphen in the header (`x_token` reads `x-token`,
  `user_agent` reads `user-agent`); header names are not case sensitive. The OpenAPI parameter and the `loc` of a 422
  use the header's name: `{"loc": ["header", "x-token"], ...}`.
- **Cookies** are read from the `Cookie` header (`Cookie: theme=dark; session=s1`) by the parameter's name; the `loc` is
  `["cookie", "session"]`.
- **Types**: the same scalars as a query parameter (`int`, `float`, `bool`, `str`, a data-less enum, and their
  optionals). A missing required header or cookie is a `missing` item; a bad value or a broken constraint is reported as
  for a query parameter.
- **The operation** lists them with `in: header` or `in: cookie`. A `header`/`cookie` parameter is never turned into a
  path parameter, even when the route has `{name}`.
- **Dependencies** may read headers and cookies too (an API key check is `fn key(x_api_key: str = header()) -> str`). A
  name read from a header by one function and from the query string by another is a compile error.

### Field constraints: `field`

The fields of a struct take the same constraints with `field(...)` as their default, like Pydantic's `Field(...)`. They
are checked by `from_json`, so a request body breaking them answers `422`, and they are written into the struct's JSON
Schema, so they appear in the OpenAPI document:

```zylo
struct NewPet:
    "A pet to create."
    name: str = field(min_length=2, max_length=10, description="The pet's name.")
    age: int = field(0, ge=0, lt=50)
    weight: float? = field(none, gt=0.5)

fn create_pet(body: NewPet) -> str:
    return body.name
```

- **The default** is the first positional argument; `field(min_length=2)` with none makes the field required. As for
  any field, a required field cannot follow one with a default.
- **Constraints and description**: `ge`, `gt`, `le`, `lt`, `min_length`, `max_length` and `description`, with the same
  rules as `query` (literals only, number limits on `int`/`float`, length limits on `str`, and their optionals; a
  `none` value is not checked). `description` is the field's description unless a doc string follows the field.
- **`from_json`** reports the first broken constraint of a field with FastAPI's message:
  `Err("$.age: Input should be less than 50")`.
- **A request body** turns it into `{"loc": ["body", "age"], "msg": "Input should be less than 50", "type": "less_than",
  "ctx": {"lt": 50}}`, with the same types as above. Like other body errors, only the first problem of the body is
  reported.
- **The schema** of the field gets `minimum`, `exclusiveMinimum`, `maximum`, `exclusiveMaximum`, `minLength` and
  `maxLength`: `{"type": "integer", "default": 0, "minimum": 0, "exclusiveMaximum": 50}`.
- **Building the struct yourself** (`NewPet("x", 99, none)`) does not check the constraints; only reading JSON does.
- `field` may still be the name of your own function; then `field(...)` in a struct is that function call (and must be a
  constant default, so it is an error).

### Dependencies: `depends`

A parameter whose default is `depends(g)` is not read from the request: the handler calls `g` and passes the result.

```zylo
import std.web as web
from std.http import Request

struct Pet:
    id: int
    name: str

const store: Cell[list[Pet]] = cell([])

fn get_store() -> list[Pet]:
    return store.get()

fn current_user(req: Request) -> Result[str, web.HttpError]:
    match req.query.get("user"):
        some(name):
            return ok(name)
        none:
            return err(web.HttpError(401, "who are you?"))

fn list_pets(limit: int = 10, pets: list[Pet] = depends(get_store), user: str = depends(current_user)) -> list[Pet]:
    return pets

ep = endpoint(list_pets)
```

- `g` is a top-level function (not generic, not an `extern fn`) that returns a value. Its own parameters are read like
  an endpoint function's, by the same rules: `Request` is the raw request, scalars and data-less enums come from the
  path or the query string, a struct, an enum with data, `Json`, list or dict is the JSON body, a default or `T?` makes
  a parameter optional, and `depends(...)` nests. An unsupported type is a compile error naming the parameter and the
  dependency.
- Its parameters are read and validated together with the endpoint's own: every problem of the endpoint and of all
  its dependencies is collected in the same `422` `detail` list (`loc` as before), before any dependency runs.
- The operation merges the inputs: parameters with the same name and the same type (ignoring optionality) become one
  `Param`, required when any function requires it, and the value is read once for the error report (each function still
  applies its own default); the same name with different types is a compile error. At most one JSON body may be read by
  the endpoint and all its dependencies together (a second is a compile error); it becomes the `request_body`. The
  dependency's struct/enum types are part of `schemas`.

```zylo
import std.web as web
from std.http import Request

struct Page:
    limit: int
    offset: int

fn paging(limit: int = 10, offset: int = 0) -> Page:
    return Page(limit, offset)

fn auth(req: Request, token: str) -> Result[str, web.HttpError]:
    if token != "s3cret":
        return err(web.HttpError(403, "bad token"))
    return ok(req.headers.get("x-user").unwrap_or("anon"))

fn list_notes(page: Page = depends(paging), who: str = depends(auth)) -> str:
    return who + " " + str(page.limit)

# params: limit, offset (optional), token (required); a missing token and a bad limit are both in one 422
```

- It runs **once per request**: the handler calls each distinct dependency once, dependencies before their
  dependents, and every parameter or dependency that names it receives that same value. (The order is known at compile
  time, so there is no run-time cache.) Dependency cycles are a compile error.
- The parameter's type is what `g` returns. If `g` returns `Result[T, HttpError]`, the parameter may be declared `T`
  (an `err` answers the request with its status and `{"detail": ...}` and the function is not called) or the whole
  `Result` (the function sees the outcome itself). Any other type is a compile error.
- Dependencies run after the parameters were read and validated: bad input answers 422 before any dependency runs.
- A dependency's own parameters do appear in the operation (see above); the `depends(...)` parameters themselves do not.
- `depends(g)` only means something in a function given to `endpoint`. Calling such a function yourself must pass the
  parameter explicitly; leaving it out is an error. A dependency parameter does not count as optional for the rule that
  required parameters cannot follow optional ones. `depends` is a built-in name (no import) and cannot be redefined.

### Decorators

A decorator is sugar for a call that registers a function. `@target.method(args)` on its own line above a top-level `fn`
means: define the function, then run the statement `target.method(args, endpoint(f))`.

```
@pets.get("/")
fn list_pets(limit: int = 10) -> list[Pet]:
    "List pets."
    return store.list(limit)

# means exactly
fn list_pets(limit: int = 10) -> list[Pet]:
    "List pets."
    return store.list(limit)
pets.get("/", endpoint(list_pets))
```

- `endpoint(f)` is inserted after the last positional argument and before the named ones, so
  `@app.get("/x", summary="a")` becomes `app.get("/x", endpoint(f), summary="a")`. With no arguments, `@app.get()`
  becomes `app.get(endpoint(f))`.
- `@name(args)` (no dot) calls the function `name`: `name(args, endpoint(f))`.
- Several decorators are allowed; their statements follow the function in the order written, top to bottom.
- Decorators work on top-level `fn` only (not methods, local functions or `extern fn`), and must be calls. The module
  needs `import std.web`, as with any use of `endpoint`.
- The rewrite happens in the parser, so the checker sees ordinary code; errors point at the decorator line. `zylo fmt`
  keeps decorators as written.

#### Decorators in library modules

A library module (any file that is not the entry file) may hold decorated functions, so a program can split its
routes over files:

```
# routes/pets.zy
from app import router          # `const router = Router(...)` defined in app.zy

@router.get("/pets")
fn list_pets() -> list[Pet]:
    return []
```

The statement a decorator stands for is a *registration*. Registrations of library modules are not run when the
module is imported (a module has no top-level code), but when the program starts. The exact rules:

- **Target**: the decorator must be a method call on a `const`: a constant of the same module, one imported by name
  (`from app import router`), or one reached through a module (`@app.router.get(...)`). A decorator that is a plain
  call (`@name(args)`), or whose target is anything else, is a compile error in a library module (it stays allowed in
  the entry file, where it is an ordinary top-level statement). The constant normally holds a `Cell`: that is what a
  registration changes.
- **Only decorators**: a hand-written `router.get(...)` line is still rejected in a library module ("library modules
  can only contain..."); decorators are the one way for a library to run something.
- **When**: once, before the entry file's own statements (so before everything it prints or serves). Constants are
  computed on first read, so the constant a registration uses is created right then, and every module that imports it
  shares it.
- **Order**: modules in import order, then source order. Imports are loaded depth-first in the order written: a module's
  own imports are registered before the module itself, a module imported from several places registers once (at its
  first position), and the entry file's own decorators come last, interleaved with its other statements as written. In
  one module the decorated functions register top to bottom, and the several decorators of one function in the order
  written (top to bottom).
- **Reaching a library**: a module only registers if it is part of the program, which means something imports it. A
  module with only decorators is imported for its effect: `import routes.pets` (no name needs to be used).
- The arguments of the decorator (`"/pets"`, `status=201`, ...) are evaluated at start-up, like those of the entry
  file; keep them to constants and literals.


## Modules and packages

A program can be split over several files, and use libraries written by others.

```
# shapes.zy                      # main.zy
struct Rect:                     import shapes
    w: int                       from shapes import Rect as R
    h: int                       print(shapes.area(R(3, 4)))

fn area(r: Rect) -> int:
    return r.w * r.h
```

- `import shapes` gives you `shapes.area(...)`, `shapes.Rect(...)` and the type `shapes.Rect`.
  `from shapes import area, Rect` brings the names in directly; `as` renames either form.
- `pub from shapes import Rect, area` inside a module re-exports those names, so a package's entry file can offer
  one import point (`from mylib import Rect, area`); see [packages.md](packages.md#re-exports).
- A library module may only contain imports, constants, functions (decorated or not, see [Decorators](#decorators)), structs, enums and traits. Names starting with `_` are private.
- `import a.b` loads `a/b.zy`, relative to the file that imports it; if there is no such file, it
  looks for an installed package named `a`.
- Import cycles are an error.

Install packages from git into a per-project environment:

```
zylo init myapp                          # zylo.toml + src/main.zy
zylo venv                                # create .zylo-env/
zylo add github.com/ana/textkit@v1.0.0   # install it, update zylo.toml and zylo.lock
zylo run src/main.zy                     # finds .zylo-env on its own
```

Everything about modules, environments, the lock file and the security model is in
[packages.md](packages.md).

## Standard library

Zylo ships a library written in Zylo, imported with the reserved prefix `std`: `std.json` (parse and write JSON),
`std.math`, `std.text` and `std.os`. Nothing has to be installed, and no local file or package can shadow `std`.

```zylo
import std.json as json
from std.math import gcd

doc = json.parse('{"id": 7, "tags": ["a", "b"]}').unwrap()
print(json.as_int(json.get(doc, "id").unwrap()))     # Some(7)
print(json.stringify(doc), gcd(12, 18))              # {"id":7,"tags":["a","b"]} 6
```

Every module, with its functions and design decisions, is described in [stdlib.md](stdlib.md).

## Calling Rust

`extern fn` declares a Zylo function whose body is Rust: a path, or a template where `{0}`, `{1}`... are the
arguments. Crates come from `[rust-dependencies]` in `zylo.toml`.

```zylo
extern fn hypot(a: float, b: float) -> float = "f64::hypot"
extern fn shout(s: str) -> str = "{0}.to_uppercase()"
extern fn parse_hex(s: str) -> Result[int, str] = "i64::from_str_radix(&{0}, 16).map_err(|e| e.to_string())"

print(hypot(3.0, 4.0), shout("hi"), parse_hex("ff"))
```

Packages from the community may not call Rust unless your project trusts them. Details, the type mapping and the
trust rules are in [rust-interop.md](rust-interop.md).

## Tools

- `zylo check file.zy` reports **every** mistake in a program, not only the first. After a syntax error the parser skips
  the bad statement and carries on; the type checker checks each statement on its own and does not repeat an error for
  a variable whose declaration already failed. The output ends with `error: aborting due to N previous errors`.
- `zylo fmt` formats files in the canonical style and `zylo lsp` runs a language server (diagnostics, hover, go to
  definition, rename, signature help, completion, quick fixes). Both, and the Visual Studio Code extension, are described in
  [editors.md](editors.md). A string literal as the first statement of a function is its description, shown on hover and in
  signature help; it has no other effect.

## Built-in functions

| Function | Description |
|---|---|
| `type_name(T)` | the name of a type as a `str` (`int`, `list[str]`, `Box[int]`); inside a generic function it is the type argument of each copy, e.g. `type_name(T)` is `"int"` in `first[int]` |
| `print(a, b, ...)` | print any values separated by spaces (`print()` prints an empty line) |
| `len(x)` | length of a `str` (characters), `list`, `dict` or `set` |
| `append(xs, v)` | same as `xs.append(v)` |
| `int(x)`, `float(x)`, `str(x)` | explicit conversions (`int("abc")` crashes; use `parse_int`) |
| `parse_int(s)`, `parse_float(s)` | `int?` / `float?` — the number in `s`, or `none` |
| `some(x)`, `ok(x)`, `err(e)`, `none` | `Option` / `Result` constructors |
| `sum(xs)` | total of a list of `int` or `float` |
| `min(xs)`, `max(xs)`, `min(a, b)`, `max(a, b)` | smallest / largest (of a non-empty list, or of two values) |
| `abs(x)` | absolute value of an `int` or `float` |
| `sorted(xs)`, `reversed(xs)` | a new sorted / reversed list |
| `enumerate(xs)`, `zip(a, b)` | lists of `(index, item)` and `(a_item, b_item)` tuples |
| `sqrt(x)`, `pow(x, y)` | `float` math |
| `round(x)`, `floor(x)`, `ceil(x)` | a `float` to an `int` (`round` rounds half away from zero, unlike Python) |
| `argv()` | the program's arguments, a `list[str]` |
| `input(prompt)`, `read_line()`, `read_stdin()` | read standard input (see above) |
| `read_file(p)`, `write_file(p, t)`, `append_file(p, t)`, `list_dir(p)`, `file_exists(p)` | files |
| `env(name)`, `eprint(...)`, `time()`, `sleep(s)` | environment, standard error, clock |
| `exit(code)` | stop the program with an exit code |
| `cell(v)` | a shared mutable `Cell[T]`, see above |
| `to_json(x)`, `from_json(T, j)`, `json_schema(T)`, `json_schema_defs(T)` | typed JSON, see above |
| `endpoint(f)`, `endpoint(f, status=201)` | an HTTP `Endpoint` for the function `f`, see [Endpoints](#endpoints) |
| `depends(g)` | only as a parameter default of a function given to `endpoint`: injects the result of `g`, see [Endpoints](#endpoints) |
| `query(default, ge=, gt=, le=, lt=, min_length=, max_length=, description=)`, `path(...)` | only as a parameter default of a function given to `endpoint`: default, constraints and description of a query or path parameter, see [Endpoints](#constraints-query-and-path) |
| `range(n)`, `range(a, b)` | only in a `for` |

A program may define its own function with the name of any built-in above except the core ones
(`print`, `len`, `int`, `float`, `str`, `append`, `range`, `exit`, `some`, `ok`, `err`), `endpoint`, `depends` and the typed JSON built-ins. (`query` and `path` can be redefined, but as a parameter default they always mean the markers.)

## Runtime errors

These stop the program with exit code **101**: integer overflow (compile with
`--no-overflow-checks` to wrap instead), division by zero, list index out of range, `unwrap()` on
`none` or `err`, `int(...)` / `float(...)` of text that is not a number, a false `assert`, and `int ** int` with a
negative exponent.

## Known limitations

No list comprehensions, no recursive local functions, and no multi-statement anonymous functions (use a local `fn`). See the [roadmap](../ROADMAP.md).
