// StudyMate v5 - trace recorder for Java. The instrumenter adds T.s(line, "name", value, ...) before each
// statement and T.r(line, value) at each return. Steps are written as JSON when the program ends.
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.util.*;

public final class T {
    private static final StringBuilder OUT = new StringBuilder();
    private static int count = 0, base = -1;
    private static final int MAX = 4000;
    private static final IdentityHashMap<Object, String> IDS = new IdentityHashMap<>();
    // latest locals seen at each call depth, to draw the call stack
    private static final TreeMap<Integer, String[]> FRAMES = new TreeMap<>();

    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            String path = System.getProperty("studymate.trace");
            String json = "[" + OUT + "]";
            try {
                if (path != null) java.nio.file.Files.writeString(java.nio.file.Path.of(path), json);
                else System.err.println("@@TRACE@@" + json);
            } catch (Exception e) { System.err.println("@@TRACE@@" + json); }
        }));
    }

    public static void s(int line, Object... kv) { step("line", line, null, false, kv); }
    public static void r(int line, Object value) { step("return", line, value, true, new Object[0]); }

    private static void step(String event, int line, Object ret, boolean isRet, Object[] kv) {
        if (count >= MAX) return;
        StackTraceElement[] st = Thread.currentThread().getStackTrace();
        // st[0]=getStackTrace st[1]=step st[2]=s/r st[3]=user method
        String fn = st.length > 3 ? st[3].getMethodName() : "?";
        int raw = st.length;
        if (base < 0) base = raw - 1;
        int depth = Math.max(1, raw - base);
        Map<Object, Boolean> seen = new IdentityHashMap<>();
        List<Object> roots = new ArrayList<>();
        StringBuilder vars = new StringBuilder("{");
        for (int i = 0; i + 1 < kv.length; i += 2) {
            if (i > 0) vars.append(",");
            vars.append(q(String.valueOf(kv[i]))).append(":").append(enc(kv[i + 1], 0, roots));
        }
        vars.append("}");
        FRAMES.tailMap(depth, false).clear();
        if (!isRet) FRAMES.put(depth, new String[]{fn, vars.toString(), String.valueOf(line)});
        StringBuilder frames = new StringBuilder("[");
        boolean first = true;
        for (Map.Entry<Integer, String[]> e : FRAMES.headMap(depth, false).entrySet()) {
            if (!first) frames.append(",");
            first = false;
            frames.append("{\"fn\":").append(q(e.getValue()[0])).append(",\"line\":").append(e.getValue()[2])
                  .append(",\"vars\":").append(e.getValue()[1]).append("}");
        }
        frames.append("]");
        String retJson = isRet ? enc(ret, 0, roots) : null;
        StringBuilder heap = new StringBuilder("{");
        Set<Object> done = Collections.newSetFromMap(new IdentityHashMap<>());
        boolean hf = true;
        for (int i = 0; i < roots.size() && i < 200; i++) {
            Object o = roots.get(i);
            if (!done.add(o)) continue;
            if (!hf) heap.append(",");
            hf = false;
            heap.append(q(id(o))).append(":{\"cls\":").append(q(o.getClass().getSimpleName()));
            for (Field f : fields(o.getClass())) {
                try {
                    f.setAccessible(true);
                    heap.append(",").append(q(f.getName())).append(":").append(enc(f.get(o), 1, roots));
                } catch (Exception ignored) { }
            }
            heap.append("}");
        }
        heap.append("}");
        if (OUT.length() > 0) OUT.append(",\n");
        OUT.append("{\"line\":").append(line).append(",\"event\":").append(q(event)).append(",\"fn\":").append(q(fn))
           .append(",\"depth\":").append(depth).append(",\"vars\":").append(vars).append(",\"frames\":").append(frames)
           .append(",\"heap\":").append(heap);
        if (isRet) OUT.append(",\"ret\":").append(retJson);
        OUT.append("}");
        count++;
    }

    private static List<Field> fields(Class<?> c) {
        List<Field> out = new ArrayList<>();
        for (Field f : c.getDeclaredFields()) if (!Modifier.isStatic(f.getModifiers())) out.add(f);
        return out;
    }

    private static String id(Object o) {
        return IDS.computeIfAbsent(o, k -> "n" + (IDS.size() + 1));
    }

    private static String list(String tag, Iterable<?> xs, int d, List<Object> roots) {
        StringBuilder b = new StringBuilder("{\"$t\":\"" + tag + "\",\"v\":[");
        int n = 0;
        for (Object x : xs) {
            if (n > 0) b.append(",");
            if (n++ >= 60) break;
            b.append(enc(x, d + 1, roots));
        }
        return b.append("]}").toString();
    }

    static String enc(Object v, int d, List<Object> roots) {
        if (v == null) return "null";
        if (d > 5) return "\"…\"";
        if (v instanceof Boolean) return v.toString();
        if (v instanceof Integer || v instanceof Long || v instanceof Short || v instanceof Byte) return v.toString();
        if (v instanceof Double || v instanceof Float) {
            double x = ((Number) v).doubleValue();
            if (Double.isInfinite(x) || Double.isNaN(x)) return q(String.valueOf(x));
            return String.valueOf(x);
        }
        if (v instanceof Character || v instanceof String) return q(v.toString());
        Class<?> c = v.getClass();
        if (c.isArray()) {
            List<Object> xs = new ArrayList<>();
            int n = java.lang.reflect.Array.getLength(v);
            for (int i = 0; i < n; i++) xs.add(java.lang.reflect.Array.get(v, i));
            return list("list", xs, d, roots);
        }
        if (v instanceof PriorityQueue) return list("heap", Arrays.asList(((PriorityQueue<?>) v).toArray()), d, roots);
        if (v instanceof Stack) return list("stack", (Stack<?>) v, d, roots);
        if (v instanceof ArrayDeque) {
            // used as a stack (push/pop) the head is the top; used as a queue (offer/poll) the head is the front.
            List<Object> xs = new ArrayList<>((ArrayDeque<?>) v);
            String l = list("list", xs, d, roots);
            return "{\"$t\":\"deque\",\"head\":\"first\",\"v\":" + l.substring(l.indexOf("\"v\":") + 4);
        }
        if (v instanceof LinkedList && d == 0) return list("deque", (LinkedList<?>) v, d, roots);
        if (v instanceof List) return list("list", (List<?>) v, d, roots);
        if (v instanceof Set) {
            List<Object> xs = new ArrayList<>((Set<?>) v);
            try { xs.sort(null); } catch (Exception ignored) { }
            return list("set", xs, d, roots);
        }
        if (v instanceof Queue) return list("deque", (Queue<?>) v, d, roots);
        if (v instanceof Map) {
            StringBuilder k = new StringBuilder("["), val = new StringBuilder("[");
            int n = 0;
            for (Map.Entry<?, ?> e : ((Map<?, ?>) v).entrySet()) {
                if (n >= 30) break;
                if (n++ > 0) { k.append(","); val.append(","); }
                k.append(enc(e.getKey(), d + 1, roots));
                val.append(enc(e.getValue(), d + 1, roots));
            }
            return "{\"$t\":\"map\",\"k\":" + k + "],\"v\":" + val + "]}";
        }
        if (c.getName().startsWith("java.")) return q(v.toString());
        roots.add(v);
        return "{\"$t\":\"ref\",\"id\":" + q(id(v)) + "}";
    }

    static String q(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (char ch : s.toCharArray()) {
            switch (ch) {
                case '"': b.append("\\\""); break;
                case '\\': b.append("\\\\"); break;
                case '\n': b.append("\\n"); break;
                case '\r': b.append("\\r"); break;
                case '\t': b.append("\\t"); break;
                default: if (ch < 32) b.append(String.format("\\u%04x", (int) ch)); else b.append(ch);
            }
        }
        return b.append("\"").toString();
    }
}
