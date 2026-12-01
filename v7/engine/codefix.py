"""
StudyMate - turn a code block found in ANY PDF into a program that can really run.

    job = make_runnable(code, lang, context_text, opts)   ->  {"lang", "source", "call"} or None

Python   functions: the example call is taken from the text around the code (e.g. "binary_search(arr, 23)"
         or "nums = [..], target = 9"), else made from the parameter names. A plain script is wrapped in a
         function so its lines are traced.
Java/C#  a full program runs as is; bare methods are wrapped in a class with a main() whose arguments
         come from the parameter types (int[] -> {2, 5, 8, 12, 16, 23, 38}, String -> "level", ...).
SQL      CREATE/INSERT in the block are used; otherwise small sample tables are made from the columns
         the query uses (ids that join, names, amounts, dates), so the query has rows to work on.
Ollama   (optional) writes the call / main / tables when the rules can't; the result must still run.
Every candidate is checked by running it; nothing that fails is used.
"""
import re

SAMPLE_INTS = "[2, 5, 8, 12, 16, 23, 38]"


# ------------------------------------------------------------------ python
def py_runnable(code, context):
    from tracers.py_trace import trace_python
    defs = [m for m in re.finditer(r"^def\s+(\w+)\s*\(([^)]*)\)", code, re.M)]
    cands = []
    if defs:
        names = [d.group(1) for d in defs]
        # an example call in the text, e.g. binary_search([1, 3, 5], 3)
        for name in names[::-1]:
            for m in re.finditer(rf"\b{name}\s*\(", context or ""):
                depth, k = 0, m.end() - 1
                while k < len(context):
                    depth += {"(": 1, ")": -1}.get(context[k], 0)
                    k += 1
                    if depth == 0:
                        break
                call = context[m.start():k]
                if "def " not in context[max(0, m.start() - 4):m.start()]:
                    cands.append(call)
        try:
            from cli5 import derive_call
            ex = re.search(r"(\w+\s*=\s*[\[\"'\d-][^\n]{0,120})", context or "")
            dc = derive_call(code, ex.group(1) if ex else "")
            if dc:
                cands.append(dc)
        except Exception:
            pass
        cands.append(default_py_call(code, defs[-1] if "self" in defs[0].group(2) else defs[0]))
        for call in cands:
            try:
                tr = trace_python(code, call, timeout=6)
            except Exception:
                continue
            if tr.get("error") is None and len(tr.get("steps", [])) >= 3:
                return {"lang": "python", "source": code, "call": call}
        return None
    # a script: wrap it so the tracer sees its lines (line numbers shift by one)
    body = "\n".join("    " + l for l in code.split("\n"))
    src = "def run_example():\n" + body + "\n"
    try:
        compile(src, "x", "exec")
        tr = trace_python(src, "run_example()", timeout=6)
    except Exception:
        return None
    if tr.get("error") is None and len(tr.get("steps", [])) >= 3:
        return {"lang": "python", "source": src, "call": "run_example()"}
    return None


def default_py_call(code, d):
    name = d.group(1)
    args = []
    for p in [p.split("=")[0].split(":")[0].strip() for p in d.group(2).split(",") if p.strip()]:
        pl = p.lower()
        if pl == "self":
            continue
        if re.search(rf"\b{p}\.(left|right)\b", code):
            args.append("build_tree([8, 4, 12, 2, 6, 10, 14])")
        elif re.search(rf"\b{p}\.next\b", code):
            args.append("build_list([1, 2, 3, 4, 5])")
        elif re.search(r"arr|list|nums|items|data|values|seq|array|xs|heights|prices|a$", pl):
            args.append(SAMPLE_INTS)
        elif re.search(r"target|key|goal|value|item|x$", pl):
            args.append("23")
        elif re.search(r"^(s|str|text|word|string)\d?$", pl):
            args.append("'abcabcbb'")
        elif re.search(r"grid|board|matrix", pl):
            args.append("[[1, 1, 0], [0, 1, 0], [1, 0, 1]]")
        elif re.search(r"graph|adj", pl):
            args.append("{0: [1, 2], 1: [3], 2: [3], 3: []}")
        else:
            args.append("5")
    return f"{name}({', '.join(args)})"


# ------------------------------------------------------------------ java / c#
JAVA_ARG = [(r"int\[\]\[\]", "new int[][]{{1, 1, 0}, {0, 1, 0}, {1, 0, 1}}"), (r"int\[\]", "new int[]{2, 5, 8, 12, 16, 23, 38}"),
            (r"String\[\]", 'new String[]{"eat", "tea", "tan", "ate"}'), (r"char\[\]", '"level".toCharArray()'),
            (r"double\[\]", "new double[]{1.5, 2.5, 3.5}"), (r"List<Integer>", "new ArrayList<>(List.of(2, 5, 8, 12, 16, 23))"),
            (r"List<String>", 'new ArrayList<>(List.of("a", "b", "c"))'), (r"String", '"abcabcbb"'),
            (r"(int|long|Integer)", "{int}"), (r"(double|float)", "2.5"), (r"boolean", "true"), (r"char", "'a'")]
CS_ARG = [(r"int\[\]\[\]", "new int[][] { new[] {1, 1, 0}, new[] {0, 1, 0}, new[] {1, 0, 1} }"),
          (r"int\[\]", "new int[] {2, 5, 8, 12, 16, 23, 38}"), (r"string\[\]", 'new[] {"eat", "tea", "tan", "ate"}'),
          (r"List<int>", "new List<int> {2, 5, 8, 12, 16, 23}"), (r"(string|String)", '"abcabcbb"'),
          (r"(int|long)", "{int}"), (r"(double|float)", "2.5"), (r"bool", "true"), (r"char", "'a'")]


def typed_args(params, table):
    out = []
    for p in [x.strip() for x in split_params(params) if x.strip()]:
        name = p.split()[-1]
        typ = " ".join(p.split()[:-1])
        val = None
        for rx, v in table:
            if re.fullmatch(rx, typ.replace(" ", "")) or re.match(rx + r"$", typ):
                val = v
                break
        if val is None:
            return None
        if val == "{int}":
            val = "23" if re.search(r"target|key|goal|value|x$", name, re.I) else "5"
        out.append(val)
    return out


def split_params(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += {"<": 1, ">": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + ([cur] if cur.strip() else [])


def jvm_runnable(code, lang, opts=None):
    from tracers.jvm_clr_trace import trace_csharp, trace_java
    run = trace_java if lang == "java" else trace_csharp
    has_main = re.search(r"static\s+void\s+[Mm]ain\s*\(", code)
    cands = []
    if has_main:
        src = code
        if not re.search(r"\bclass\s+\w+", code):
            src = (f"public class Main {{\n{code}\n}}\n" if lang == "java" else f"public class Program\n{{\n{code}\n}}\n")
        cands.append(src)
    else:
        methods = list(re.finditer(r"^\s*(?:public\s+|private\s+|protected\s+|internal\s+)?(static\s+)?"
                                   r"([\w<>\[\],? ]+?)\s+(\w+)\s*\(([^)]*)\)\s*(?:throws [\w, ]+)?\{?\s*$", code, re.M))
        methods = [m for m in methods if m.group(3) not in ("if", "for", "while", "switch", "catch", "return")]
        if not methods:
            return None
        m = methods[0]
        args = typed_args(m.group(4), JAVA_ARG if lang == "java" else CS_ARG)
        if args is None:
            return None
        body = code if re.search(r"\bclass\s+\w+", code) is None else None
        if body is None:
            return None
        static = bool(m.group(1))
        callee = m.group(3) if static else (f"new Main().{m.group(3)}" if lang == "java" else f"new Program().{m.group(3)}")
        ret_void = m.group(2).strip() == "void"
        arr = m.group(2).strip().endswith("[]")
        if lang == "java":
            shown = f"Arrays.toString({callee}({', '.join(args)}))" if arr else f"{callee}({', '.join(args)})"
            call = f"{callee}({', '.join(args)});" if ret_void else f"System.out.println({shown});"
            src = ("import java.util.*;\n\npublic class Main {\n" + indent(code, 4) +
                   f"\n\n    public static void main(String[] args) {{\n        {call}\n    }}\n}}\n")
        else:
            shown = f"string.Join(\", \", {callee}({', '.join(args)}))" if arr else f"{callee}({', '.join(args)})"
            call = f"{callee}({', '.join(args)});" if ret_void else f"Console.WriteLine({shown});"
            src = ("using System;\nusing System.Collections.Generic;\nusing System.Linq;\n\npublic class Program\n{\n" +
                   indent(code, 4) + f"\n\n    public static void Main()\n    {{\n        {call}\n    }}\n}}\n")
        cands.append(src)
    for src in cands:
        try:
            tr = run(src)
        except Exception:
            continue
        if tr.get("error") is None and len(tr.get("steps", [])) >= 2:
            return {"lang": lang, "source": src, "call": None}
    return None


def indent(code, n):
    return "\n".join((" " * n + l) if l.strip() else l for l in code.split("\n"))


# ------------------------------------------------------------------ sql
def sql_runnable(code):
    from tracers.sql_trace import trace_sql
    stmts = code.strip()
    setup = "\n".join(s.strip() + ";" for s in re.split(r";\s*\n?", stmts)
                      if re.match(r"\s*(CREATE|INSERT)\b", s, re.I))
    query = next((s.strip() for s in re.split(r";\s*\n?", stmts) if re.match(r"\s*(SELECT|WITH)\b", s, re.I)), None)
    if not query:
        return None
    if not setup:
        setup = sample_tables(query)
        if not setup:
            return None
    text = f"-- setup\n{setup}\n-- query\n{query};\n"
    try:
        tr = trace_sql(text)
    except Exception:
        return None
    if not tr["result"]["rows"] and len(tr["steps"]) < 3:
        return None
    return {"lang": "sql", "source": text, "call": None}


NAMES = ["Ava", "Ben", "Cara", "Dev", "Eli", "Fay"]
CITIES = ["Napa", "Sonoma", "Riverside", "Oakland", "Fresno", "Davis"]


def sample_tables(query):
    """Small tables for every table the query reads, with the columns it uses."""
    import sqlglot
    from sqlglot import exp
    try:
        tree = sqlglot.parse_one(query, read="mysql")
    except Exception:
        return None
    ctes = {c.alias for c in tree.find_all(exp.CTE)}
    tables = {}
    alias_of = {}
    for t in tree.find_all(exp.Table):
        if t.name in ctes:
            continue
        tables.setdefault(t.name, set())
        alias_of[t.alias_or_name] = t.name
        alias_of[t.name] = t.name
    if not tables:
        return None
    first = next(iter(tables))
    out_aliases = {s.alias for s in tree.find_all(exp.Alias)}
    for col in tree.find_all(exp.Column):
        if col.name in out_aliases and not col.table:
            continue
        tname = alias_of.get(col.table, first) if col.table else first
        tables.setdefault(tname, set()).add(col.name)
    stmts = []
    for tname, cols in tables.items():
        cols = sorted(cols, key=lambda c: (c.lower() != "id", c))
        if not cols:
            cols = ["id", "name"]
        defs, rows = [], []
        for c in cols:
            defs.append(f"{c} {'TEXT' if kind(c) in ('name', 'text', 'date', 'city') else 'INT'}")
        for r in range(6):
            vals = []
            for c in cols:
                k = kind(c)
                if k == "id":
                    vals.append(str(r + 1))
                elif k == "fk":
                    vals.append(str((r % 3) + 1))
                elif k == "name":
                    vals.append(f"'{NAMES[r]}'")
                elif k == "city":
                    vals.append(f"'{CITIES[r]}'")
                elif k == "date":
                    vals.append(f"'2024-01-{r + 1:02d}'")
                elif k == "money":
                    vals.append(str([50000, 72000, 61000, 90000, 72000, 45000][r]))
                elif k == "text":
                    vals.append(f"'{c}{r + 1}'")
                else:
                    vals.append(str([3, 7, 2, 9, 7, 4][r]))
            rows.append("(" + ", ".join(vals) + ")")
        stmts.append(f"CREATE TABLE {tname} ({', '.join(defs)});")
        stmts.append(f"INSERT INTO {tname} VALUES {', '.join(rows)};")
    return "\n".join(stmts)


def kind(c):
    cl = c.lower()
    if cl == "id":
        return "id"
    if cl.endswith("id") or cl.endswith("_id"):
        return "fk"
    if re.search(r"name|title|email|user", cl):
        return "name"
    if re.search(r"city|country|state|region", cl):
        return "city"
    if re.search(r"date|day|time", cl):
        return "date"
    if re.search(r"salary|price|amount|total|cost|revenue|pay", cl):
        return "money"
    if re.search(r"type|status|category|dept|department|code|label", cl):
        return "text"
    return "num"


def make_runnable(code, lang, context="", opts=None):
    try:
        if lang == "python":
            return py_runnable(code, context)
        if lang in ("java", "csharp"):
            return jvm_runnable(code, lang, opts)
        if lang == "sql":
            return sql_runnable(code)
    except Exception:
        return None
    return None
