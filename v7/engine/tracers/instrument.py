"""
StudyMate v5 - make Java / C# code report its own execution, line by line.

Before every statement inside a method we add, on the SAME line,

    T.s(<line>, "i", i, "seen", seen, ...);      every local variable in scope

and every `return x;` becomes `{ var __r = x; T.r(<line>, __r); return __r; }`.
Line numbers never move, so the trace lines up with the code the student sees.
The code then compiles and runs for real (javac/java, dotnet); T writes the
values as JSON (see T.java / T.cs).

Built for interview-style code: one statement per line, braces or a single
statement after if/for/while. Lines it is unsure about are simply not traced.
"""
import re

KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "new", "else", "do", "try", "foreach",
            "using", "lock", "throw", "case", "yield", "await", "goto", "break", "continue"}
CONTROL = re.compile(r"^(?:\}\s*)?(?:else\s+if|if|for|foreach|while|else)\b")
TYPE = r"(?:final\s+|readonly\s+|const\s+)?[A-Za-z_][\w.]*(?:\s*<[^;=()]*?>)?(?:\s*\[\s*\])*\??(?:\s*\[\s*\])*"
DECL = re.compile(rf"^(?:{TYPE})\s+([A-Za-z_]\w*)\s*(=|;)")
FOR_DECL = re.compile(rf"^for\s*\(\s*({TYPE})\s+([A-Za-z_]\w*)\s*(?:=|:)")
FOREACH = re.compile(rf"^foreach\s*\(\s*(?:{TYPE})\s+([A-Za-z_]\w*)\s+in\b")
METHOD = re.compile(r"^(?:(?:public|private|protected|internal|static|final|override|virtual|async|sealed|unsafe)\s+)*"
                    r"(?:[\w.<>\[\],?\s]+?)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)\s*(?:throws\s+[\w.,\s]+)?\{?\s*$")
RETURN = re.compile(r"^return\b\s*(.*?);\s*(//.*)?$")


def strip_comment(line):
    out, q = [], None
    i = 0
    while i < len(line):
        ch = line[i]
        if q:
            out.append(ch)
            if ch == "\\" and i + 1 < len(line):
                out.append(line[i + 1])
                i += 1
            elif ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            out.append(ch)
        elif line.startswith("//", i):
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def count_braces(code_line):
    s = re.sub(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", "", code_line)
    return s.count("{"), s.count("}")


def params_of(text):
    names = []
    depth, cur = 0, ""
    for ch in text:
        if ch in "<[(":
            depth += 1
        elif ch in ">])":
            depth -= 1
        if ch == "," and depth == 0:
            names.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        names.append(cur)
    out = []
    for p in names:
        p = re.sub(r"\b(final|ref|out|in|params|this)\b", "", p).strip()
        m = re.search(r"([A-Za-z_]\w*)\s*(?:=.*)?$", p)
        if m and " " in p.strip():
            out.append(m.group(1))
    return out


def ret_block(n, expr):
    if not expr:
        return f"{{ T.r({n}, null); return; }}"
    if expr in ("null", "default"):
        return f"{{ T.r({n}, null); return {expr}; }}"
    return f"{{ var __r = {expr}; T.r({n}, __r); return __r; }}"


def instrument(code, lang, skip_methods=("main", "Main")):
    """Return code with trace calls. lang: 'java' or 'csharp'."""
    lines = code.split("\n")
    others = [m.group(1) for m in (METHOD.match(strip_comment(l).strip()) for l in lines)
              if m and m.group(1) not in KEYWORDS and m.group(1) not in skip_methods]
    if not others:
        skip_methods = ()            # a program that is only main(): trace main itself
    out = []
    in_method = False
    method_depth = 0          # brace depth at which the method body opened
    depth = 0                 # current brace depth
    scopes = []               # list of (depth, [names])
    pending = []              # names that become visible on the next line
    pending_block = []        # loop variables visible inside the next block
    prev_code = ""            # previous non-blank code line (comments stripped)
    for n, raw in enumerate(lines, start=1):
        code_line = strip_comment(raw).rstrip()
        s = code_line.strip()
        indent = raw[: len(raw) - len(raw.lstrip())]
        opens, closes = count_braces(code_line)
        if not in_method:
            m = METHOD.match(s)
            if m and m.group(1) not in KEYWORDS and m.group(1) not in skip_methods and not s.startswith("new "):
                # a method (not a constructor: constructors have no return type -> group would be the class name
                # with nothing before it, which METHOD needs at least one word for)
                in_method = True
                method_depth = depth + (1 if "{" in s else 0)
                scopes = [(method_depth, params_of(m.group(2)))]
                pending, pending_block = [], []
                depth += opens - closes
                out.append(raw)
                prev_code = s
                if "{" not in s:
                    method_depth = depth + 1
                continue
            depth += opens - closes
            out.append(raw)
            if s:
                prev_code = s
            continue

        # ---- inside a method ----
        if scopes and pending:
            scopes[-1][1].extend(pending)
            pending = []
        new_line = raw
        brace_less_body = bool(prev_code) and CONTROL.match(prev_code) and not prev_code.endswith("{") \
            and not prev_code.endswith(";") and not prev_code.endswith("}")
        continuation = bool(prev_code) and not re.search(r"[;{}]$", prev_code) and not prev_code.startswith("//") \
            and not CONTROL.match(prev_code) and not METHOD.match(prev_code)
        is_stmt = (s and not s.startswith(("}", "{", "else", "catch", "finally", "case ", "default", "//", "#", "@"))
                   and not brace_less_body and not continuation)
        if is_stmt:
            visible = []
            for _, names in scopes:
                for x in names:
                    if x not in visible:
                        visible.append(x)
            args = "".join(f', "{x}", {x}' for x in visible)
            call = f"T.s({n}{args}); "
            rm = RETURN.match(s)
            if rm:
                expr = rm.group(1).strip()
                rep = ret_block(n, expr)
                body = s[: rm.start()] + rep
                new_line = indent + call + body
            else:
                new_line = indent + call + raw.lstrip()
            d = DECL.match(s)
            if d and d.group(2) == "=" and not s.startswith(("return", "new ")) and d.group(1) not in KEYWORDS:
                first = s.split()[0]
                if first not in KEYWORDS:
                    pending.append(d.group(1))
            dm = re.match(r"^var\s*\(([^)]*)\)\s*=", s)          # C#: var (a, b) = ...
            if dm:
                pending.extend(x.strip().split()[-1] for x in dm.group(1).split(",") if x.strip())
            fm = FOR_DECL.match(s) or FOREACH.match(s)
            if fm:
                pending_block.append(fm.groups()[-1])
        elif s and brace_less_body:
            # single statement body of an if/for/while: leave it, but trace returns
            rm = RETURN.match(s)
            if rm:
                expr = rm.group(1).strip()
                rep = ret_block(n, expr)
                new_line = indent + s[: rm.start()] + rep
        # braces / scopes
        if s.startswith("}"):
            # close first, then open (e.g. "} else {")
            for _ in range(closes):
                depth -= 1
                while scopes and scopes[-1][0] > depth:
                    scopes.pop()
            for _ in range(opens):
                depth += 1
                scopes.append((depth, list(pending_block)))
                pending_block = []
        else:
            for _ in range(opens):
                depth += 1
                scopes.append((depth, list(pending_block)))
                pending_block = []
            for _ in range(closes):
                depth -= 1
                while scopes and scopes[-1][0] > depth:
                    scopes.pop()
        if depth < method_depth:
            in_method = False
            scopes, pending, pending_block = [], [], []
        out.append(new_line)
        if s:
            prev_code = s
    return "\n".join(out)


if __name__ == "__main__":
    import sys
    src = open(sys.argv[1], encoding="utf-8").read()
    print(instrument(src, "java" if sys.argv[1].endswith(".java") else "csharp"))
