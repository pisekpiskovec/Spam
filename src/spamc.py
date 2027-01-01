import re
import sys
from dataclasses import dataclass, field


@dataclass
class CssField:
    c_name: str
    c_type: str
    visibility: str  # "public" | "private"


@dataclass
class CssSpec:
    name: str
    fields: list[CssField] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)


def c_header() -> str:
    return """#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <ctype.h>
#include <time.h>

static int64_t __last_assigned = 0;
static bool __has_last_assigned_num = false;

static int8_t __to_nun8(int64_t v) {
    if (v > 127) return 127;
    if (v < -128) return -128;
    return (int8_t)v;
}

static int8_t __str_to_nun8(const char *s) {
    double prod = 1.0;
    for (size_t i = 0; s[i] != '\\0'; i++) {
        prod *= (unsigned char)s[i];
        if (prod > 127.0) return 127;
    }
    return __to_nun8((int64_t)prod);
}

static int64_t __spam_num(int64_t v) {
    printf("%lld\\n", (long long)v);
    return v;
}

static int64_t __spam_str(const char *s) {
    printf("%s\\n", s);
    int64_t count = 0;
    for (size_t i = 0; s[i] != '\\0'; i++) {
        if (isprint((unsigned char)s[i])) count++;
    }
    return count;
}

static int64_t __div_spam(int64_t a, int64_t b, bool b_is_null) {
    if (b_is_null || b == 0) return 0;
    return a / b;
}

static int64_t __mod_spam(int64_t a, int64_t b, bool b_is_null) {
    if (b_is_null) return 0; // intentional joke
    if (b == 0) return a;
    return a % b;
}

static bool __spam_matches_num(int64_t a, int64_t b) {
    return a == b;
}

static bool __spam_matches_str(const char *a, const char *b) {
    if (!a && !b) return true;
    if (!a || !b) return false;
    return strcmp(a, b) == 0;
}
"""


def strip_spam_comment(line: str) -> str:
    """Strip `==` comments outside string literals."""
    in_str = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == '"' and (i == 0 or line[i - 1] != "\\"):
            in_str = not in_str
        elif not in_str and line.startswith("==", i):
            return line[:i]
        i += 1
    return line


def preprocess_source(source: str) -> list[str]:
    """Strip `==` comments and join lines ending with \\ (outside strings)."""
    merged: list[str] = []
    buf = ""
    for raw_line in source.splitlines():
        cleaned = strip_spam_comment(raw_line).rstrip()
        if not cleaned and not buf:
            continue
        if cleaned.endswith("\\"):
            buf += cleaned[:-1].rstrip() + " "
            continue
        line = (buf + " " + cleaned).strip() if buf else cleaned.strip()
        buf = ""
        if line:
            merged.append(line)
    if buf.strip():
        merged.append(buf.strip())
    return merged


def brace_delta(text: str) -> int:
    in_str = False
    delta = 0
    for i, ch in enumerate(text):
        if ch == '"' and (i == 0 or text[i - 1] != "\\"):
            in_str = not in_str
        elif not in_str:
            if ch == "{":
                delta += 1
            elif ch == "}":
                delta -= 1
    return delta


def classify_field_name(raw_name: str) -> tuple[str, str]:
    """
    _x  -> ("x", "public")
    _x_ -> ("_x", "private")
    x   -> ("x", "local")
    """
    if raw_name.startswith("_") and raw_name.endswith("_") and len(raw_name) > 2:
        return raw_name[:-1], "private"
    if raw_name.startswith("_") and len(raw_name) > 1:
        return raw_name[1:], "public"
    return raw_name, "local"


def infer_c_type(rhs: str) -> str:
    rhs = rhs.strip()
    if rhs.startswith("match "):
        return "int64_t"
    if " matches " in rhs or " matchesnt " in rhs:
        return "bool"
    if rhs.endswith("as aoc") or (rhs.startswith('"') and rhs.endswith('"')):
        return "const char*"
    if rhs.endswith("as tmf") or rhs in ("true", "false"):
        return "bool"
    if rhs.endswith("as nun8"):
        return "int8_t"
    return "int64_t"


def split_top_level_op(expr: str, op: str) -> tuple[str, str] | None:
    depth_paren = 0
    depth_brace = 0
    in_str = False
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch == '"' and (i == 0 or expr[i - 1] != "\\"):
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth_paren += 1
            elif ch == ")":
                depth_paren -= 1
            elif ch == "{":
                depth_brace += 1
            elif ch == "}":
                depth_brace -= 1
            elif depth_paren == 0 and depth_brace == 0 and expr.startswith(op, i):
                prev_ok = i == 0 or not (expr[i - 1].isalnum() or expr[i - 1] == "_")
                next_ok = (i + len(op) == n) or not (expr[i + len(op)].isalnum() or expr[i + len(op)] == "_")
                if prev_ok and next_ok:
                    return expr[:i].strip(), expr[i + len(op):].strip()
        i += 1
    return None


def parse_match_expr(expr: str, css_specs: dict[str, CssSpec], current_css: str | None) -> str:
    cleaned = expr.strip()
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    m = re.match(r'^match\s+(.+?)\s*\{(.*)$', cleaned, re.DOTALL)
    if not m or not m.group(2).rstrip().endswith("}"):
        raise SyntaxError(f"Malformed `match` expression: {expr}")
    target_raw = m.group(1).strip()
    body = m.group(2).rstrip()[:-1].strip()

    target_is_str = target_raw.startswith('"') and target_raw.endswith('"')
    target_c, _ = translate_expr(target_raw, css_specs, current_css)

    arms: list[tuple[str, str]] = []
    for raw_line in body.splitlines():
        ln = raw_line.strip()
        if not ln:
            continue
        if ln.endswith(";"):
            ln = ln[:-1].strip()
        if "=>" not in ln:
            raise SyntaxError(f"Malformed match arm: {ln}")
        pat, arm_expr = ln.split("=>", 1)
        arms.append((pat.strip(), arm_expr.strip()))

    c_lines = ["({"]
    if target_is_str:
        c_lines.append(f"    const char *__mval = {target_c};")
    else:
        c_lines.append(f"    int64_t __mval = (int64_t)({target_c});")
    c_lines.append("    int64_t __mres = 0;")

    first = True
    default_expr = "0"
    for pat, arm_expr in arms:
        arm_c, _ = translate_expr(arm_expr, css_specs, current_css)
        if pat == "_":
            default_expr = arm_c
            continue
        pat_c, _ = translate_expr(pat, css_specs, current_css)
        kw = "if" if first else "else if"
        first = False
        if target_is_str or (pat.startswith('"') and pat.endswith('"')):
            cond = f"__spam_matches_str(__mval, {pat_c})"
        else:
            cond = f"__spam_matches_num(__mval, (int64_t)({pat_c}))"
        c_lines.append(f"    {kw} ({cond}) {{ __mres = (int64_t)({arm_c}); }}")

    if first:
        c_lines.append(f"    __mres = (int64_t)({default_expr});")
    else:
        c_lines.append(f"    else {{ __mres = (int64_t)({default_expr}); }}")
    c_lines.append("    __mres;")
    c_lines.append("})")
    return "\n".join(c_lines)


def translate_expr(expr: str, css_specs: dict[str, CssSpec], current_css: str | None = None) -> tuple[str, bool]:
    expr = expr.strip()
    if expr == "null":
        return "0", True
    if expr == "true":
        return "true", False
    if expr == "false":
        return "false", False

    if expr.startswith("match "):
        return parse_match_expr(expr, css_specs, current_css), False

    # Equality / inequality: matches / matchesnt
    for kw, negate in [("matchesnt", True), ("matches", False)]:
        split = split_top_level_op(expr, kw)
        if split:
            lhs, rhs = split
            cl, _ = translate_expr(lhs, css_specs, current_css)
            cr, _ = translate_expr(rhs, css_specs, current_css)
            lhs_str = lhs.startswith('"') and lhs.endswith('"')
            rhs_str = rhs.startswith('"') and rhs.endswith('"')
            if lhs_str or rhs_str:
                call = f"__spam_matches_str({cl}, {cr})"
            else:
                call = f"__spam_matches_num((int64_t)({cl}), (int64_t)({cr}))"
            return (f"!({call})" if negate else call), False

    # Instantiation: Name()
    m_new = re.match(r'^(\w+)\(\)$', expr)
    if m_new and m_new.group(1) in css_specs:
        return f"{m_new.group(1)}_new()", False

    # Method call: obj.method(args)
    m_call = re.match(r'^(\w+)\.(\w+)\((.*)\)$', expr)
    if m_call:
        obj, method, args = m_call.groups()
        c_args = [f"&{obj}"]
        if args.strip():
            for a in args.split(","):
                ca, _ = translate_expr(a, css_specs, current_css)
                c_args.append(ca)
        return f"{method}_on_self({', '.join(c_args)})", False

    # Cast: "hello" as nun8 or 999 as nun8
    m_cast = re.match(r'^(.*)\s+as\s+(nun8|tmf|aoc)$', expr)
    if m_cast:
        val, ty = m_cast.group(1).strip(), m_cast.group(2)
        if ty == "nun8":
            if val.startswith('"') and val.endswith('"'):
                return f"__str_to_nun8({val})", False
            cval, _ = translate_expr(val, css_specs, current_css)
            return f"__to_nun8({cval})", False
        return translate_expr(val, css_specs, current_css)

    # spam(...)
    m_spam = re.match(r'^spam\((.*)\)$', expr)
    if m_spam:
        inner = m_spam.group(1).strip()
        if inner.startswith('"') and inner.endswith('"'):
            return f"__spam_str({inner})", False
        c_inner, _ = translate_expr(inner, css_specs, current_css)
        return f"__spam_num({c_inner})", False

    # Division and modulo
    for op, fn in [("/", "__div_spam"), ("%", "__mod_spam")]:
        split = split_top_level_op(expr, op)
        if split:
            lhs, rhs = split
            cl, _ = translate_expr(lhs, css_specs, current_css)
            cr, is_null = translate_expr(rhs, css_specs, current_css)
            return f"{fn}({cl}, {cr}, {'true' if is_null else 'false'})", False

    return expr, False


def parse_step_header(header: str, css_specs: dict[str, CssSpec], current_css: str | None) -> str:
    # step-by-step (i from A [included] until B [included])
    m = re.match(
        r'^(\w+)\s+from\s+(.+?)\s+(included\s+)?until\s+(.+?)(?:\s+(included))?$',
        header.strip(),
    )
    if not m:
        raise SyntaxError(f"Invalid `step-by-step` header: {header}")
    var, start_raw, inc_start, end_raw, inc_end = m.groups()
    start_c, _ = translate_expr(start_raw, css_specs, current_css)
    end_c, _ = translate_expr(end_raw, css_specs, current_css)
    start_expr = f"({start_c}) + 1" if inc_start else f"({start_c})"
    cmp_op = "<=" if inc_end else "<"
    return f"for (int64_t {var} = {start_expr}; {var} {cmp_op} ({end_c}); {var}++)"


def check_private_access(stmt: str, css_specs: dict[str, CssSpec], current_css: str | None) -> None:
    for m in re.finditer(r'\b(\w+)\.(_\w+)\b', stmt):
        obj, prop = m.groups()
        if current_css != obj:
            for spec in css_specs.values():
                if any(f.visibility == "private" and f.c_name == prop for f in spec.fields):
                    raise SyntaxError(
                        f"Spam compile error: private field '{prop}' cannot be accessed outside '{spec.name}'."
                    )


def parse_params(params: str) -> tuple[str, dict[str, str]]:
    if not params.strip():
        return "", {}
    out = []
    param_types: dict[str, str] = {}
    for p in params.split(","):
        p = p.strip()
        pm = re.match(r'^(\w+)\s+as\s+(nun8|tmf|aoc)$', p)
        if pm:
            pname, pty = pm.groups()
            ctype = {"nun8": "int8_t", "tmf": "bool", "aoc": "const char*"}[pty]
            out.append(f"{ctype} {pname}")
            param_types[pname] = ctype
        else:
            out.append(f"int64_t {p}")
            param_types[p] = "int64_t"
    return ", ".join(out), param_types


def compile_spam_to_c(source: str) -> str:
    lines = preprocess_source(source)
    css_specs: dict[str, CssSpec] = {}
    free_funcs: list[str] = []
    main_body: list[str] = []

    i = 0
    scope_stack: list[tuple[str, CssSpec | None, list[str]]] = []
    top_types: dict[str, str] = {}
    top_consts: set[str] = set()
    type_stack: list[dict[str, str]] = []
    const_stack: list[set[str]] = []

    ctor_lines: list[str] = []
    css_method_defs: list[str] = []
    active_css: CssSpec | None = None

    def current_buf() -> list[str]:
        if scope_stack:
            return scope_stack[-1][2]
        return main_body

    def current_indent() -> str:
        return "    " * (1 + len(scope_stack))

    def lookup_var_type(name: str) -> str | None:
        for scope_types in reversed(type_stack):
            if name in scope_types:
                return scope_types[name]
        return top_types.get(name)

    def lookup_is_const(name: str) -> bool:
        for scope_consts in reversed(const_stack):
            if name in scope_consts:
                return True
        return name in top_consts

    while i < len(lines):
        line = lines[i]
        i += 1

        # Start css block: css Name {
        m_css = re.match(r'^css\s+(\w+)\s*\{$', line)
        if m_css and not scope_stack:
            name = m_css.group(1)
            active_css = CssSpec(name=name)
            css_specs[name] = active_css
            ctor_lines = [f"{name} {name}_new(void) {{", f"    {name} self = {{0}};"]
            css_method_defs = []
            scope_stack.append(("css", active_css, ctor_lines))
            type_stack.append({})
            const_stack.append(set())
            continue

        # Start function (top-level or inside css)
        m_fn = re.match(r'^fnc\s+(\w+)(?:\s+as\s+(\w+))?\s*\(([^)]*)\)\s*\{$', line)
        if m_fn and (not scope_stack or (len(scope_stack) == 1 and scope_stack[-1][0] == "css")):
            fname, ret_ty, params = m_fn.groups()
            c_ret = {"aoc": "const char*", "tmf": "bool", "nun8": "int8_t"}.get(ret_ty or "", "int64_t")
            c_params, param_types = parse_params(params)
            if scope_stack and scope_stack[-1][0] == "css" and active_css is not None:
                self_param = f"{active_css.name} *self"
                full_params = f"{self_param}, {c_params}" if c_params else self_param
                buf = [f"static {c_ret} {active_css.name}_{fname}({full_params}) {{"]
                active_css.methods.append(fname)
                scope_stack.append(("css_fnc", active_css, buf))
            else:
                buf = [f"{c_ret} {fname}({c_params}) {{"]
                scope_stack.append(("fnc", None, buf))
            type_stack.append(dict(param_types))
            const_stack.append(set())
            continue

        # Infinite loop: merry-go-round {
        if re.match(r'^merry-go-round\s*\{$', line):
            buf = current_buf()
            buf.append(f"{current_indent()}for (;;) {{")
            scope_stack.append(("loop", active_css, buf))
            type_stack.append({})
            const_stack.append(set())
            continue

        # Conditional loop: as-long-as (cond) {
        m_while = re.match(r'^as-long-as\s*\((.+)\)\s*\{$', line)
        if m_while:
            cond_c, _ = translate_expr(m_while.group(1), css_specs, active_css.name if active_css else None)
            buf = current_buf()
            buf.append(f"{current_indent()}while ({cond_c}) {{")
            scope_stack.append(("loop", active_css, buf))
            type_stack.append({})
            const_stack.append(set())
            continue

        # Counted loop: step-by-step (...) {
        m_step = re.match(r'^step-by-step\s*\((.+)\)\s*\{$', line)
        if m_step:
            for_hdr = parse_step_header(m_step.group(1), css_specs, active_css.name if active_css else None)
            buf = current_buf()
            buf.append(f"{current_indent()}{for_hdr} {{")
            scope_stack.append(("loop", active_css, buf))
            type_stack.append({})
            const_stack.append(set())
            continue

        # Closing brace
        if line == "}" and scope_stack:
            kind, _, buf = scope_stack.pop()
            if type_stack:
                type_stack.pop()
            if const_stack:
                const_stack.pop()
            if kind == "loop":
                buf.append(f"{current_indent()}}}")
            elif kind == "fnc":
                buf.append("    return 0;")
                buf.append("}")
                free_funcs.append("\n".join(buf))
            elif kind == "css_fnc":
                buf.append("    return 0;")
                buf.append("}")
                css_method_defs.append("\n".join(buf))
            elif kind == "css" and active_css is not None:
                ctor_lines.append("    return self;")
                ctor_lines.append("}")
                struct_fields = "\n".join(
                    f"    {f.c_type} {f.c_name}; // {f.visibility}" for f in active_css.fields
                )
                struct_def = f"typedef struct {active_css.name} {{\n{struct_fields}\n}} {active_css.name};"
                wrappers = [
                    f"#define {mname}_on_self(s, ...) {active_css.name}_{mname}(s, ##__VA_ARGS__)"
                    for mname in active_css.methods
                ]
                free_funcs.append(struct_def)
                free_funcs.extend(wrappers)
                free_funcs.append("\n".join(ctor_lines))
                free_funcs.extend(css_method_defs)
                active_css = None
                ctor_lines = []
            continue

        # Collect multi-line block expressions (e.g., `set tag to match i { ... };`)
        delta = brace_delta(line)
        while delta > 0 and i < len(lines):
            next_line = lines[i]
            i += 1
            line = f"{line}\n{next_line}"
            delta += brace_delta(next_line)

        has_semi = line.rstrip().endswith(";")
        stmt = line.rstrip()[:-1].strip() if has_semi else line.strip()
        in_css_ctor = bool(scope_stack and scope_stack[-1][0] == "css")
        in_func = any(k in ("fnc", "css_fnc") for k, _, _ in scope_stack)
        indent = current_indent()
        target = current_buf()

        check_private_access(stmt, css_specs, active_css.name if active_css else None)

        # Binding with value
        m_bind = re.match(r'^(const|set)\s+(\w+)\s+to\s+(.+)$', stmt, re.DOTALL)
        if m_bind:
            kw, raw_name, rhs = m_bind.groups()
            c_rhs, _ = translate_expr(rhs, css_specs, active_css.name if active_css else None)
            c_type = infer_c_type(rhs)
            const_kw = "const " if kw == "const" else ""

            if in_css_ctor and active_css is not None:
                c_name, vis = classify_field_name(raw_name)
                if vis == "local":
                    target.append(f"{indent}{const_kw}{c_type} {c_name} = {c_rhs};")
                else:
                    active_css.fields.append(CssField(c_name=c_name, c_type=c_type, visibility=vis))
                    target.append(f"{indent}self.{c_name} = {c_rhs};")
                if not has_semi:
                    target.append(f"{indent}return self;")
                continue

            existing_type = lookup_var_type(raw_name)
            if existing_type is not None:
                if kw == "const" or lookup_is_const(raw_name):
                    raise SyntaxError(f"Spam compile error: cannot reassign `const` '{raw_name}'.")
                if existing_type == "int8_t" and not c_rhs.startswith("__to_nun8("):
                    c_rhs = f"__to_nun8((int64_t)({c_rhs}))"
                target.append(f"{indent}{raw_name} = {c_rhs};")
                eff_type = existing_type
            else:
                target.append(f"{indent}{const_kw}{c_type} {raw_name} = {c_rhs};")
                if type_stack:
                    type_stack[-1][raw_name] = c_type
                    if kw == "const":
                        const_stack[-1].add(raw_name)
                else:
                    top_types[raw_name] = c_type
                    if kw == "const":
                        top_consts.add(raw_name)
                eff_type = c_type

            if not scope_stack:
                if eff_type in ("int64_t", "int8_t"):
                    target.append(f"{indent}__last_assigned = {raw_name}; __has_last_assigned_num = true;")
                else:
                    target.append(f"{indent}__has_last_assigned_num = false;")

            if not has_semi:
                if not scope_stack:
                    target.append(f"{indent}return __has_last_assigned_num ? (int)__last_assigned : 0;")
                elif in_func:
                    target.append(f"{indent}return {raw_name};")
            continue

        # Uninitialized declaration
        m_uninit = re.match(r'^(const|set)\s+(\w+)\s+as\s+(nun8|tmf|aoc)$', stmt)
        if m_uninit:
            kw, raw_name, ty = m_uninit.groups()
            c_type = {"nun8": "int8_t", "tmf": "bool", "aoc": "const char*"}[ty]
            init_val = "(rand() % 2) == 1" if ty == "tmf" else ('""' if ty == "aoc" else "0")

            if in_css_ctor and active_css is not None:
                c_name, vis = classify_field_name(raw_name)
                if vis == "local":
                    target.append(f"{indent}{c_type} {c_name} = {init_val};")
                else:
                    active_css.fields.append(CssField(c_name=c_name, c_type=c_type, visibility=vis))
                    target.append(f"{indent}self.{c_name} = {init_val};")
                if not has_semi:
                    target.append(f"{indent}return self;")
                continue

            const_kw = "const " if kw == "const" else ""
            target.append(f"{indent}{const_kw}{c_type} {raw_name} = {init_val};")
            if type_stack:
                type_stack[-1][raw_name] = c_type
                if kw == "const":
                    const_stack[-1].add(raw_name)
            else:
                top_types[raw_name] = c_type
                if kw == "const":
                    top_consts.add(raw_name)
            if not has_semi:
                target.append(f"{indent}return 0;")
            continue

        # Plain expression
        c_expr, _ = translate_expr(stmt, css_specs, active_css.name if active_css else None)
        if in_css_ctor:
            target.append(f"{indent}(void)({c_expr});")
            if not has_semi:
                target.append(f"{indent}return self;")
            continue

        if not has_semi:
            if not scope_stack:
                target.append(f"{indent}return (int)({c_expr});")
            elif in_func:
                target.append(f"{indent}return {c_expr};")
            else:
                target.append(f"{indent}(void)({c_expr});")
        else:
            if not scope_stack and "." in stmt:
                target.append(f"{indent}__last_assigned = ({c_expr}); __has_last_assigned_num = true;")
            else:
                target.append(f"{indent}(void)({c_expr});")

    out = [c_header()]
    out.extend(free_funcs)
    out.append("\nint main(void) {")
    out.append("    srand((unsigned int)time(NULL));")
    out.extend(main_body)
    out.append("    return 0;")
    out.append("}\n")
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python spamc.py <file.spam>")
        sys.exit(1)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        src = f.read()
    c_code = compile_spam_to_c(src)
    out_c = sys.argv[1].rsplit(".", 1)[0] + ".c"
    with open(out_c, "w", encoding="utf-8") as f:
        f.write(c_code)
    print(f"Generated {out_c}")
