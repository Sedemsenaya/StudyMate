"""
StudyMate v5 - run a SQL query clause by clause in SQLite and record every intermediate table.

    trace = trace_sql(text)     # text = a .sql file: "-- setup" statements, then "-- query"

SQL runs in the order the database thinks about it, not the order it is written:

    WITH (each CTE) -> FROM + JOIN -> WHERE -> GROUP BY -> HAVING -> SELECT (+ window) -> DISTINCT
    -> ORDER BY -> LIMIT

Every stage is a real query (sqlglot rewrites the parts; LeetCode's MySQL is translated to SQLite),
so the rows on screen are the rows the database produced. Steps:

    {"stage": "WHERE", "lines": [4], "cols": [...], "rows": [[...]], "keep": [true, false, ...],
     "groups": [0, 0, 1, ...] (optional), "note": "..."}
"""
import re
import sqlite3

import sqlglot
from sqlglot import exp

DIALECT_IN = "mysql"


def parse_file(text):
    meta, setup, query, mode = {"idea": []}, [], [], None
    for line in text.splitlines():
        m = re.match(r"^\s*--\s*(\w+)\s*:\s*(.*)$", line)
        if m and mode is None:
            k, v = m.group(1).lower(), m.group(2).strip()
            if k == "idea":
                meta["idea"].append(v)
            else:
                meta[k] = v
            continue
        if re.match(r"^\s*--\s*setup\s*$", line, re.I):
            mode = "setup"
            continue
        if re.match(r"^\s*--\s*query\s*$", line, re.I):
            mode = "query"
            continue
        if mode == "setup":
            setup.append(line)
        elif mode == "query":
            query.append(line)
    return meta, "\n".join(setup).strip(), "\n".join(query).strip()


def sqlite(e):
    return e.sql(dialect="sqlite") if isinstance(e, exp.Expression) else str(e)


def my(e):
    """How the student wrote it (MySQL), for captions."""
    return e.sql(dialect=DIALECT_IN) if isinstance(e, exp.Expression) else str(e)


def run(con, q):
    cur = con.execute(q)
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = [list(r) for r in cur.fetchall()]
    return cols, rows


def find_line(query_lines, pattern, start=0):
    rx = re.compile(pattern, re.I)
    for i in range(start, len(query_lines)):
        if rx.search(query_lines[i]):
            return i + 1
    return None


def trace_sql(text):
    meta, setup, query = parse_file(text)
    con = sqlite3.connect(":memory:")
    con.executescript(setup)
    qlines = query.split("\n")
    steps = []
    tree = sqlglot.parse_one(query, read=DIALECT_IN)
    tables_used = sorted({t.name for t in tree.find_all(exp.Table)}, key=str.lower)
    known = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for tname in tables_used:
        if tname in known:
            cols, rows = run(con, f'SELECT * FROM "{tname}"')
            steps.append({"stage": "TABLE", "name": tname, "lines": [], "cols": cols, "rows": rows,
                          "note": f"Input table {tname}: {len(rows)} rows."})

    WITH_KEY = "with_" if "with_" in tree.args else "with"
    with_ = tree.args.get(WITH_KEY)
    cte_sql = ""
    main_start = 0
    if with_:
        parts = []
        for cte in with_.expressions:
            parts.append(cte)
            cte_sql = "WITH " + ", ".join(sqlite(c) for c in parts) + " "
            cols, rows = run(con, cte_sql + f'SELECT * FROM "{cte.alias}"')
            first = find_line(qlines, rf"\b{re.escape(cte.alias)}\b\s+AS\s*\(") or 1
            last = first
            depth = 0
            for i in range(first - 1, len(qlines)):
                depth += qlines[i].count("(") - qlines[i].count(")")
                last = i + 1
                if depth <= 0 and i > first - 1:
                    break
            win = list(cte.find_all(exp.Window))
            wnote = (" Window functions: " + ", ".join(my(w) for w in win)[:160] + ".") if win else ""
            steps.append({"stage": "WITH", "name": cte.alias, "window": bool(win), "lines": list(range(first, last + 1)), "cols": cols,
                          "rows": rows, "note": f"The CTE {cte.alias} is computed first: {len(rows)} rows.{wnote}"})
            main_start = last
    sel = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    from_ = sel.args.get("from_") or sel.args.get("from")
    joins = sel.args.get("joins") or []
    where = sel.args.get("where")
    group = sel.args.get("group")
    having = sel.args.get("having")
    order = sel.args.get("order")
    limit = sel.args.get("limit")
    distinct = sel.args.get("distinct")

    # scalar / IN subqueries that don't depend on the outer row: show their value first
    for sub in (where.find_all(exp.Subquery) if where else []):
        try:
            cols, rows = run(con, cte_sql + sqlite(sub.this))
        except sqlite3.Error:
            continue
        ln = find_line(qlines, r"\(\s*SELECT", main_start) or find_line(qlines, r"SELECT", main_start + 1)
        steps.append({"stage": "SUBQUERY", "lines": [ln] if ln else [], "cols": cols, "rows": rows,
                      "sql": sqlite(sub.this),
                      "note": "The inner query runs first: " + ", ".join(str(r[0]) if len(r) == 1 else str(tuple(r))
                                                                         for r in rows[:6])})

    # FROM + JOIN: every source's columns, prefixed with its alias
    src_sql = sqlite(from_.this) if from_ else ""
    src_full = "FROM " + src_sql + "".join(" " + sqlite(j) for j in joins)
    sources = [from_.this] + [j.this for j in joins]
    select_cols, col_names = [], []
    for s in sources:
        alias = s.alias_or_name
        try:
            cols, _ = run(con, cte_sql + f"SELECT {alias}.* {src_full} LIMIT 0")
        except sqlite3.Error:
            cols = []
        for c in cols:
            select_cols.append(f'{alias}."{c}" AS "{alias}.{c}"' if joins or alias != s.name else f'"{c}"')
            col_names.append(f"{alias}.{c}" if joins or alias != s.name else c)
    base = cte_sql + "SELECT " + ", ".join(select_cols) + " " + src_full
    cols, rows = run(con, base)
    cols = col_names
    from_line = find_line(qlines, r"^\s*FROM\b", main_start) or 1
    join_lines = [find_line(qlines, r"\bJOIN\b", main_start)] if joins else []
    if joins:
        kinds = ", ".join((j.args.get("side") or j.args.get("kind") or "INNER").upper() + " JOIN" for j in joins)
        note = (f"FROM + {kinds}: every {sources[0].alias_or_name} row is matched with "
                f"{sources[1].alias_or_name} rows where {my(joins[0].args.get('on'))}. {len(rows)} rows.")
        if any((j.args.get("side") or "").upper() == "LEFT" for j in joins):
            note += " Rows with no match keep NULLs on the right."
    else:
        note = f"FROM {src_sql}: start with all {len(rows)} rows."
    steps.append({"stage": "FROM", "lines": [from_line] + [l for l in join_lines if l], "cols": cols, "rows": rows,
                  "note": note})

    if where:
        cond = sqlite(where.this)
        _, both = run(con, cte_sql + "SELECT " + ", ".join(select_cols)
                      + f", CASE WHEN ({cond}) THEN 1 ELSE 0 END " + src_full)
        rows = [r[:-1] for r in both]                 # same query -> same row order as the flags
        keep = [bool(r[-1]) for r in both]
        steps.append({"stage": "WHERE", "lines": [find_line(qlines, r"^\s*WHERE\b", main_start)],
                      "cols": cols, "rows": rows, "keep": keep,
                      "note": f"WHERE {my(where.this)}: keeps {sum(keep)} of {len(keep)} rows."})
        rows = [r for r, k in zip(rows, keep) if k]
        where_sql = " WHERE " + cond
    else:
        where_sql = ""

    if group:
        gexprs = [sqlite(g) for g in group.expressions]
        gsql = ", ".join(gexprs)
        _, both = run(con, cte_sql + "SELECT " + ", ".join(select_cols)
                      + f", DENSE_RANK() OVER (ORDER BY {gsql}) - 1 " + src_full + where_sql)
        both.sort(key=lambda r: r[-1])
        steps.append({"stage": "GROUP BY", "lines": [find_line(qlines, r"^\s*GROUP\s+BY\b", main_start)],
                      "cols": cols, "rows": [r[:-1] for r in both], "groups": [r[-1] for r in both],
                      "note": f"GROUP BY {my(group).replace('GROUP BY ', '')}: {len({r[-1] for r in both})} groups."})
        aggs = list(dict.fromkeys(sqlite(a) for a in sel.find_all(exp.AggFunc)))
        gcols = gexprs + aggs
        if having:
            hcond = sqlite(having.this)
            _, gr = run(con, cte_sql + f"SELECT {', '.join(gcols)}, CASE WHEN ({hcond}) THEN 1 ELSE 0 END "
                                       f"{src_full}{where_sql} GROUP BY {gsql}")
            steps.append({"stage": "HAVING", "lines": [find_line(qlines, r"^\s*HAVING\b", main_start)],
                          "cols": gcols, "rows": [r[:-1] for r in gr], "keep": [bool(r[-1]) for r in gr],
                          "note": f"HAVING {my(having.this)}: keeps {sum(bool(r[-1]) for r in gr)} of {len(gr)} groups."})
        else:
            _, gr = run(con, cte_sql + f"SELECT {', '.join(gcols)} {src_full}{where_sql} GROUP BY {gsql}")
            steps.append({"stage": "AGGREGATE", "lines": [find_line(qlines, r"^\s*GROUP\s+BY\b", main_start)],
                          "cols": gcols, "rows": gr, "note": "One row per group with its aggregates."})

    # SELECT (projection, aggregates without GROUP BY, window functions) before DISTINCT / ORDER / LIMIT
    proj = sel.copy()
    for k in ("order", "limit", "offset", "distinct"):
        proj.set(k, None)
    if with_:
        proj.set(WITH_KEY, None)
    pc, pr = run(con, cte_sql + sqlite(proj))
    has_window = any(list(e.find_all(exp.Window)) for e in sel.expressions)
    sel_line = find_line(qlines, r"^\s*SELECT\b", main_start) or 1
    steps.append({"stage": "SELECT", "lines": [sel_line], "cols": pc, "rows": pr,
                  "note": f"SELECT {', '.join(my(e) for e in sel.expressions)[:140]}"
                          + (" (window functions see the rows above)" if has_window else "")})
    nowith = sel.copy()
    nowith.set(WITH_KEY, None)
    final_cols, final_rows = run(con, cte_sql + sqlite(nowith))
    if distinct:
        steps.append({"stage": "DISTINCT", "lines": [sel_line], "cols": final_cols, "rows": final_rows,
                      "note": f"DISTINCT removes duplicate rows: {len(pr)} -> {len(final_rows)}."})
    if order or limit:
        ln = find_line(qlines, r"^\s*ORDER\s+BY\b", main_start) or find_line(qlines, r"^\s*LIMIT\b", main_start)
        steps.append({"stage": "ORDER BY" if order else "LIMIT", "lines": [ln] if ln else [], "cols": final_cols,
                      "rows": final_rows,
                      "note": (f"ORDER BY {sqlite(order).replace('ORDER BY ', '')}" if order else "")
                              + (f" {sqlite(limit)}" if limit else "")})
    full_cols, full_rows = run(con, sqlglot.transpile(query, read=DIALECT_IN, write="sqlite")[0])
    steps.append({"stage": "RESULT", "lines": [], "cols": full_cols, "rows": full_rows,
                  "note": f"Result: {len(full_rows)} row{'s' if len(full_rows) != 1 else ''}."})
    for s in steps:
        s["lines"] = [l for l in s.get("lines", []) if l]
    return {"lang": "sql", "code": query, "setup": setup, "meta": meta, "steps": steps,
            "result": {"cols": full_cols, "rows": full_rows}, "error": None}


if __name__ == "__main__":
    import glob
    import sys
    for f in sorted(glob.glob(sys.argv[1] if len(sys.argv) > 1 else "*.sql")):
        tr = trace_sql(open(f, encoding="utf-8").read())
        print("==", f, tr["meta"].get("title"))
        for s in tr["steps"]:
            print(f"  {s['stage']:9} lines={s['lines']} rows={len(s['rows'])} keep={s.get('keep')} | {s['note'][:110]}")
        print("  result", tr["result"])
