# Spam

The new programming language that you will not want to program in it.

## Core Rules

- **Implicit `main`:** Any code outside `fnc` and `css` declarations runs inside an implicit `main` function.
- **Bindings & `to`:** `const x to v` (immutable) and `set x to v` (mutable), where `to` is `=`. Both update `last_assigned` in the enclosing scope.
- **Universal early exit (omitted `;`):** Omitting `;` on a statement or expression returns early from the current scope:
  - Inside `fnc`: returns the value immediately and skips lines below it.
  - Inside `css`: aborts construction early (leaving later `_x` / `_x_` fields uninitialized).
  - Inside implicit `main`: exits the process immediately.
  - Including `;` suppresses early exit and lets execution continue.
- **EOF exit code:** If `main` reaches EOF without an early exit, a trailing `;` on the final binding clears the exit code to `null` (`0`). Otherwise, if `last_assigned` is a number, exit with it; else `0`.
- **`spam(expr)`:** Prints `expr` and evaluates to `expr` (if number) or the printable character count (if string; unprintable characters are excluded). Early exit is still controlled by omitting `;`.

## Types, `as`, and Casting

Use `as` to attach types to bindings, parameters, and function return types.

| Type   | Meaning                                        | Equivalent       | Example                    |
| :----- | :--------------------------------------------- | :--------------- | :------------------------- |
| `nun8` | **N**ot **U**nsigned **N**umber (8-bit signed) | `i8`             | `set x to 4 as nun8;`      |
| `tmf`  | **T**rue **M**aybe **F**alse                   | `bool`           | `const y to true as tmf;`  |
| `aoc`  | **A**rray **O**f **C**haracters                | `str` / `string` | `fnc z as aoc () { "hi" }` |

### Functions & Parameters

Function parameters use the same declaration syntax as variables, minus `const` or `set`:

```
fnc add(x as nun8, y as nun8) as nun8 {
    set result to x + y;
    result
}

fnc z as aoc () {
    "hello"
}
```

### Uninitialized Variables

- Most types default to `null` (which behaves like `0`).
- Exception (`tmf` / `bool`): Declaring without a value randomly assigns `true` or `false` at declaration time.

```
set count as nun8;   // null -> 0
set flag as tmf;     // randomly true or false
```

### Casts & Coercion

- `nun8` overflow/underflow: Saturates to `[-128, 127]`.
- `aoc` to `nun8`: Multiplies the character codes of all characters (including repeats), then saturates to `[-128, 127]`.

```
set x to 999 as nun8;       // saturates to 127
set y to "hello" as nun8;   // 104 * 101 * 108 * 108 * 111 = 13,599,570,816 -> 127
```

## Zero-division, Modulo, and `null`

`null` behaves like `0` everywhere - except for the deliberate `%` vs. `0` contradiction.

```
set x to 10 / 0;     // 0
set y to 10 % 0;     // 10 (dividend)

set a to 10 / null;  // 0
set b to 10 % null;  // 0 (intentional exception vs. % 0)
set c to null;       // 0
add(null, 4);        // 4
```

## `css` Constructors, Visibility, and Methods

Anything outside `fnc` methods inside a `css` block acts as its constructor:

- `set x to ...;` - constructor-local variable
- `set _x to ...;` - public field (referenced later as `x`)
- `set _x_ to ...;` - private field (referenced later as `_x`)
- Omitting `;` inside the `css` body aborts construction early.
- Calling a `css` method from implicit `main` can mutate `main`'s `last_assigned` slot (still subject to trailing `;` clearing at EOF).

```
css User {
    set raw_age to -1;
    set _name to "anon";   // public -> name
    set _token_ to "xyz";  // private -> _token

    spam("bad user")       // no ";" -> aborts construction early
    set _active to 1;      // unreachable
}
```

## `test.spam` Traces

```
fnc add(x, y) {
    set result to x + y;
    result
}

const result to add(10, 4);
spam(result)
set fork to 1;
```

Prints `14`, omits `;` → early exit from `main` with `14`; `fork` is not created.

```
fnc add(x, y) {
    set result to x + y;
    result
}

const result to add(10, 4);
spam(result);
set fork to 1;
```

Prints `14`, `;` continues; EOF binding has `;` -> exit `0`.

```
fnc add(x, y) {
    set result to x + y;
    result
}

const result to add(10, 4);
spam(result);
set fork to 2
```

Prints `14`, `;` continues; `last_assigned` is `2` (no `;`) -> exit `2`.
