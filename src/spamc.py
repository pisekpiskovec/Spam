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
"""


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
    if rhs.endswith("as aoc") or (rhs.startswith('"') and rhs.endswith('"')):
        return "const char*"
    if rhs.endswith("as tmf") or rhs in ("true", "false"):
        return "bool"
    if rhs.endswith("as nun8"):
        return "int8_t"
    return "int64_t"


def translate_expr(expr: str, css_specs: dict[str, CssSpec], current_css: str | None = None) -> tuple[str, bool]:
    expr = expr.strip()
    if expr == "null":
        return "0", True
    if expr == "true":
        return "true", False
    if expr == "false":
        return "false", False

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
        return f"{method}_on_{obj}({', '.join(c_args)})", False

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

    # Division and modulo (simple binary form: lhs / rhs or lhs % rhs)
    for op, fn in [("/", "__div_spam"), ("%", "__mod_spam")]:
        if f" {op} " in expr:
            lhs, rhs = expr.split(f" {op} ", 1)
            cl, _ = translate_expr(lhs, css_specs, current_css)
            cr, is_null = translate_expr(rhs, css_specs, current_css)
            return f"{fn}({cl}, {cr}, {'true' if is_null else 'false'})", False

    return expr, False


def check_private_access(stmt: str, css_specs: dict[str, CssSpec], current_css: str | None) -> None:
    for m in re.finditer(r'\b(\w+)\.(_\w+)\b', stmt):
        obj, prop = m.groups()
        if current_css != obj:
            for spec in css_specs.values():
                if any(f.visibility == "private" and f.c_name == prop for f in spec.fields):
                    raise SyntaxError(f"Spam compile error: private field '{prop}' cannot be accessed outside '{spec.name}'.")


def parse_params(params: str) -> str:
    if not params.strip():
        return ""
    out = []
    for p in params.split(","):
        p = p.strip()
        pm = re.match(r'^(\w+)\s+as\s+(nun8|tmf|aoc)$', p)
        if pm:
            pname, pty = pm.groups()
            ctype = {"nun8": "int8_t", "tmf": "bool", "aoc": "const char*"}[pty]
            out.append(f"{ctype} {pname}")
        else:
            out.append(f"int64_t {p}")
    return ", ".join(out)


def compile_spam_to_c(source: str) -> str:
    lines = [ln.strip() for ln in source.splitlines()]
    css_specs: dict[str, CssSpec] = {}
    free_funcs: list[str] = []
    main_body: list[str] = []

    i = 0
    mode = "top"  # "top" | "fnc" | "css" | "css_fnc"
    active_css: CssSpec | None = None
    ctor_lines: list[str] = []
    func_buf: list[str] = []
    css_method_defs: list[str] = []

    while i < len(lines):
        line = lines[i]
        i += 1
        if not line or line.startswith("=="):
            continue

        # Start css block: css Name {
        m_css = re.match(r'^css\s+(\w+)\s*\{$', line)
        if m_css and mode == "top":
            name = m_css.group(1)
            active_css = CssSpec(name=name)
            css_specs[name] = active_css
            ctor_lines = [
                f"{name} {name}_new(void) {{",
                f"    {name} self = {{0}};",
            ]
            css_method_defs = []
            mode = "css"
            continue

        # Start function (top-level or inside css)
        m_fn = re.match(r'^fnc\s+(\w+)(?:\s+as\s+(\w+))?\s*\(([^)]*)\)\s*\{$', line)
        if m_fn and mode in ("top", "css"):
            fname, ret_ty, params = m_fn.groups()
            c_ret = {"aoc": "const char*", "tmf": "bool", "nun8": "int8_t"}.get(ret_ty or "", "int64_t")
            c_params = parse_params(params)
            if mode == "css" and active_css is not None:
                self_param = f"{active_css.name} *self"
                full_params = f"{self_param}, {c_params}" if c_params else self_param
                func_buf = [f"static {c_ret} {active_css.name}_{fname}({full_params}) {{"]
                active_css.methods.append(fname)
                mode = "css_fnc"
            else:
                func_buf = [f"{c_ret} {fname}({c_params}) {{"]
                mode = "fnc"
            continue

        if line == "}" and mode == "fnc":
            func_buf.append("    return 0;")
            func_buf.append("}")
            free_funcs.append("\n".join(func_buf))
            func_buf = []
            mode = "top"
            continue

        if line == "}" and mode == "css_fnc" and active_css is not None:
            func_buf.append("    return 0;")
            func_buf.append("}")
            css_method_defs.append("\n".join(func_buf))
            func_buf = []
            mode = "css"
            continue

        if line == "}" and mode == "css" and active_css is not None:
            ctor_lines.append("    return self;")
            ctor_lines.append("}")

            struct_fields = "\n".join(
                f"    {f.c_type} {f.c_name}; // {f.visibility}" for f in active_css.fields
            )
            struct_def = f"typedef struct {active_css.name} {{\n{struct_fields}\n}} {active_css.name};"

            # Emit forward method wrappers for obj.method(...) calls
            wrappers = []
            for mname in active_css.methods:
                wrappers.append(
                    f"#define {mname}_on_self(s, ...) {active_css.name}_{mname}(s, ##__VA_ARGS__)"
                )

            free_funcs.append(struct_def)
            free_funcs.extend(wrappers)
            free_funcs.append("\n".join(ctor_lines))
            free_funcs.extend(css_method_defs)

            active_css = None
            ctor_lines = []
            mode = "top"
            continue

        has_semi = line.endswith(";")
        stmt = line[:-1].strip() if has_semi else line
        check_private_access(stmt, css_specs, active_css.name if active_css else None)

        # Bindings inside css constructor
        m_bind = re.match(r'^(const|set)\s+(\w+)\s+to\s+(.+)$', stmt)
        if m_bind and mode == "css" and active_css is not None:
            kw, raw_name, rhs = m_bind.groups()
            c_name, vis = classify_field_name(raw_name)
            c_type = infer_c_type(rhs)
            c_rhs, _ = translate_expr(rhs, css_specs, active_css.name)

            if vis == "local":
                const_kw = "const " if kw == "const" else ""
                ctor_lines.append(f"    {const_kw}{c_type} {c_name} = {c_rhs};")
            else:
                active_css.fields.append(CssField(c_name=c_name, c_type=c_type, visibility=vis))
                ctor_lines.append(f"    self.{c_name} = {c_rhs};")

            if not has_semi:
                ctor_lines.append("    return self;")
            continue

        # Uninitialized declaration inside css constructor
        m_uninit = re.match(r'^(const|set)\s+(\w+)\s+as\s+(nun8|tmf|aoc)$', stmt)
        if m_uninit and mode == "css" and active_css is not None:
            kw, raw_name, ty = m_uninit.groups()
            c_name, vis = classify_field_name(raw_name)
            c_type = {"nun8": "int8_t", "tmf": "bool", "aoc": "const char*"}[ty]
            init_val = "(rand() % 2) == 1" if ty == "tmf" else ('""' if ty == "aoc" else "0")

            if vis == "local":
                ctor_lines.append(f"    {c_type} {c_name} = {init_val};")
            else:
                active_css.fields.append(CssField(c_name=c_name, c_type=c_type, visibility=vis))
                ctor_lines.append(f"    self.{c_name} = {init_val};")

            if not has_semi:
                ctor_lines.append("    return self;")
            continue

        # Normal bindings in fnc / css_fnc / top
        target = func_buf if mode in ("fnc", "css_fnc") else main_body
        indent = "    "

        if m_bind:
            kw, name, rhs = m_bind.groups()
            c_rhs, _ = translate_expr(rhs, css_specs, active_css.name if active_css else None)
            const_kw = "const " if kw == "const" else ""
            c_type = infer_c_type(rhs)
            target.append(f"{indent}{const_kw}{c_type} {name} = {c_rhs};")

            if mode == "top":
                if c_type in ("int64_t", "int8_t"):
                    target.append(f"{indent}__last_assigned = {name}; __has_last_assigned_num = true;")
                else:
                    target.append(f"{indent}__has_last_assigned_num = false;")

            if not has_semi:
                if mode == "top":
                    target.append(f"{indent}return __has_last_assigned_num ? (int)__last_assigned : 0;")
                else:
                    target.append(f"{indent}return {name};")
            continue

        if m_uninit:
            kw, name, ty = m_uninit.groups()
            const_kw = "const " if kw == "const" else ""
            if ty == "tmf":
                target.append(f"{indent}{const_kw}bool {name} = (rand() % 2) == 1;")
            elif ty == "nun8":
                target.append(f"{indent}{const_kw}int8_t {name} = 0;")
            elif ty == "aoc":
                target.append(f"{indent}{const_kw}const char *{name} = \"\";")
            if not has_semi:
                target.append(f"{indent}return 0;")
            continue

        # Plain expression (including method calls & spam)
        c_expr, _ = translate_expr(stmt, css_specs, active_css.name if active_css else None)
        if mode == "css":
            if not has_semi:
                ctor_lines.append(f"    (void)({c_expr});")
                ctor_lines.append("    return self;")
            else:
                ctor_lines.append(f"    (void)({c_expr});")
            continue

        if not has_semi:
            if mode == "top":
                target.append(f"{indent}return (int)({c_expr});")
            else:
                target.append(f"{indent}return {c_expr};")
        else:
            if mode == "top" and "." in stmt:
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
