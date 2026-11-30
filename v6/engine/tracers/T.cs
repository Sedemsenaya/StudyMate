// StudyMate v5 - trace recorder for C#. The instrumenter adds T.s(line, "name", value, ...) before each
// statement and T.r(line, value) at each return. Steps are written as JSON when the program ends.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;

public static class T
{
    static readonly StringBuilder Out = new StringBuilder();
    static int count = 0, baseDepth = -1;
    const int Max = 4000;
    static readonly Dictionary<object, string> Ids = new Dictionary<object, string>(ReferenceEqualityComparer.Instance);
    static readonly SortedDictionary<int, string[]> Frames = new SortedDictionary<int, string[]>();

    static T()
    {
        AppDomain.CurrentDomain.ProcessExit += (_, __) =>
        {
            var json = "[" + Out + "]";
            var path = Environment.GetEnvironmentVariable("STUDYMATE_TRACE");
            if (!string.IsNullOrEmpty(path)) System.IO.File.WriteAllText(path, json);
            else Console.Error.WriteLine("@@TRACE@@" + json);
        };
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    public static void s(int line, params object[] kv) => Step("line", line, null, false, kv);

    [MethodImpl(MethodImplOptions.NoInlining)]
    public static void r(int line, object value) => Step("return", line, value, true, new object[0]);

    [MethodImpl(MethodImplOptions.NoInlining)]
    static void Step(string ev, int line, object ret, bool isRet, object[] kv)
    {
        if (count >= Max) return;
        var st = new StackTrace(2, false);
        var fn = st.FrameCount > 0 ? (st.GetFrame(0)?.GetMethod()?.Name ?? "?") : "?";
        int raw = st.FrameCount;
        if (baseDepth < 0) baseDepth = raw - 1;
        int depth = Math.Max(1, raw - baseDepth);
        var roots = new List<object>();
        var vars = new StringBuilder("{");
        for (int i = 0; i + 1 < kv.Length; i += 2)
        {
            if (i > 0) vars.Append(",");
            vars.Append(Q(kv[i].ToString())).Append(":").Append(Enc(kv[i + 1], 0, roots));
        }
        vars.Append("}");
        foreach (var k in Frames.Keys.Where(k => k >= depth).ToList()) Frames.Remove(k);
        var frames = new StringBuilder("[");
        bool first = true;
        foreach (var e in Frames)
        {
            if (!first) frames.Append(",");
            first = false;
            frames.Append("{\"fn\":").Append(Q(e.Value[0])).Append(",\"line\":").Append(e.Value[2])
                  .Append(",\"vars\":").Append(e.Value[1]).Append("}");
        }
        frames.Append("]");
        if (!isRet) Frames[depth] = new[] { fn, vars.ToString(), line.ToString() };
        string retJson = isRet ? Enc(ret, 0, roots) : null;
        var heap = new StringBuilder("{");
        var done = new HashSet<object>(ReferenceEqualityComparer.Instance);
        bool hf = true;
        for (int i = 0; i < roots.Count && i < 200; i++)
        {
            var o = roots[i];
            if (!done.Add(o)) continue;
            if (!hf) heap.Append(",");
            hf = false;
            heap.Append(Q(Id(o))).Append(":{\"cls\":").Append(Q(o.GetType().Name));
            foreach (var f in o.GetType().GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic))
            {
                if (f.Name.Contains("k__BackingField")) continue;
                heap.Append(",").Append(Q(f.Name)).Append(":").Append(Enc(f.GetValue(o), 1, roots));
            }
            foreach (var p in o.GetType().GetProperties(BindingFlags.Instance | BindingFlags.Public))
            {
                if (p.GetIndexParameters().Length > 0) continue;
                heap.Append(",").Append(Q(p.Name)).Append(":").Append(Enc(p.GetValue(o), 1, roots));
            }
            heap.Append("}");
        }
        heap.Append("}");
        if (Out.Length > 0) Out.Append(",\n");
        Out.Append("{\"line\":").Append(line).Append(",\"event\":").Append(Q(ev)).Append(",\"fn\":").Append(Q(fn))
           .Append(",\"depth\":").Append(depth).Append(",\"vars\":").Append(vars).Append(",\"frames\":").Append(frames)
           .Append(",\"heap\":").Append(heap);
        if (isRet) Out.Append(",\"ret\":").Append(retJson);
        Out.Append("}");
        count++;
    }

    static string Id(object o)
    {
        if (!Ids.TryGetValue(o, out var id)) { id = "n" + (Ids.Count + 1); Ids[o] = id; }
        return id;
    }

    static string List(string tag, IEnumerable xs, int d, List<object> roots, string extra = "")
    {
        var b = new StringBuilder("{\"$t\":\"" + tag + "\"" + extra + ",\"v\":[");
        int n = 0;
        foreach (var x in xs)
        {
            if (n >= 60) break;
            if (n++ > 0) b.Append(",");
            b.Append(Enc(x, d + 1, roots));
        }
        return b.Append("]}").ToString();
    }

    static string Enc(object v, int d, List<object> roots)
    {
        if (v == null) return "null";
        if (d > 5) return "\"…\"";
        switch (v)
        {
            case bool b: return b ? "true" : "false";
            case int or long or short or byte or uint or ulong: return Convert.ToString(v, CultureInfo.InvariantCulture);
            case double or float or decimal:
                var x = Convert.ToDouble(v, CultureInfo.InvariantCulture);
                if (double.IsInfinity(x) || double.IsNaN(x)) return Q(x.ToString(CultureInfo.InvariantCulture));
                return x.ToString("R", CultureInfo.InvariantCulture);
            case char c: return Q(c.ToString());
            case string s: return Q(s);
        }
        var t = v.GetType();
        if (t.IsGenericType && t.FullName.StartsWith("System.ValueTuple"))
        {
            var items = t.GetFields().Select(f => f.GetValue(v));
            return List("tuple", items, d, roots);
        }
        if (v is Array arr)
        {
            if (arr.Rank == 2)
            {
                var rows = new List<object>();
                for (int i = 0; i < arr.GetLength(0); i++)
                {
                    var row = new List<object>();
                    for (int j = 0; j < arr.GetLength(1); j++) row.Add(arr.GetValue(i, j));
                    rows.Add(row);
                }
                return List("list", rows, d, roots);
            }
            return List("list", arr, d, roots);
        }
        var gname = t.IsGenericType ? t.GetGenericTypeDefinition().Name : t.Name;
        if (gname.StartsWith("PriorityQueue"))
        {
            var unordered = (IEnumerable)t.GetProperty("UnorderedItems").GetValue(v);
            var elems = new List<object>();
            foreach (var it in unordered) elems.Add(it.GetType().GetField("Item1").GetValue(it));
            return List("heap", elems, d, roots);
        }
        if (gname.StartsWith("Stack")) { var xs = ((IEnumerable)v).Cast<object>().Reverse().ToList(); return List("stack", xs, d, roots); }
        if (gname.StartsWith("Queue") || gname.StartsWith("LinkedList")) return List("deque", (IEnumerable)v, d, roots);
        if (v is IDictionary dict)
        {
            var k = new StringBuilder("["); var val = new StringBuilder("[");
            int n = 0;
            foreach (DictionaryEntry e in dict)
            {
                if (n >= 30) break;
                if (n++ > 0) { k.Append(","); val.Append(","); }
                k.Append(Enc(e.Key, d + 1, roots)); val.Append(Enc(e.Value, d + 1, roots));
            }
            return "{\"$t\":\"map\",\"k\":" + k + "],\"v\":" + val + "]}";
        }
        if (gname.StartsWith("HashSet") || gname.StartsWith("SortedSet"))
        {
            var xs = ((IEnumerable)v).Cast<object>().ToList();
            try { xs.Sort(); } catch { }
            return List("set", xs, d, roots);
        }
        if (v is IEnumerable en) return List("list", en, d, roots);
        if (t.Namespace != null && t.Namespace.StartsWith("System")) return Q(v.ToString());
        roots.Add(v);
        return "{\"$t\":\"ref\",\"id\":" + Q(Id(v)) + "}";
    }

    static string Q(string s)
    {
        var b = new StringBuilder("\"");
        foreach (var ch in s)
        {
            switch (ch)
            {
                case '"': b.Append("\\\""); break;
                case '\\': b.Append("\\\\"); break;
                case '\n': b.Append("\\n"); break;
                case '\r': b.Append("\\r"); break;
                case '\t': b.Append("\\t"); break;
                default: if (ch < 32) b.Append("\\u" + ((int)ch).ToString("x4")); else b.Append(ch); break;
            }
        }
        return b.Append("\"").ToString();
    }
}
