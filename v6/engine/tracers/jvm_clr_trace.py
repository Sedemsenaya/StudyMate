"""
StudyMate v5 - trace Java and C# programs by really compiling and running them.

    trace = trace_java(source)        # needs a JDK (javac, java) on PATH or JAVA_HOME
    trace = trace_csharp(source)      # needs the .NET SDK (dotnet) on PATH

The source is a normal program with a main / Main that calls the solution on an
example (see library/leetcode/java and csharp). The instrumenter adds trace calls
on the same lines, so the trace's line numbers match the original file.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

try:
    from .instrument import instrument
except ImportError:
    from instrument import instrument

HERE = Path(__file__).resolve().parent
CS_PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net{ver}</TargetFramework>
    <Nullable>disable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
    <TreatWarningsAsErrors>false</TreatWarningsAsErrors>
    <NoWarn>CS0162;CS0168;CS0219;CS8600;CS8602;CS8603;CS8604;CS8618;CS8625</NoWarn>
    <InvariantGlobalization>true</InvariantGlobalization>
  </PropertyGroup>
</Project>
"""


def _tool(name, env_home=None):
    exe = name + (".exe" if os.name == "nt" else "")
    if env_home and os.environ.get(env_home):
        p = Path(os.environ[env_home]) / "bin" / exe
        if p.exists():
            return str(p)
    p = shutil.which(name)
    if p:
        return p
    # IntelliJ / Rider install SDKs here without touching PATH
    home = Path.home()
    cands = []
    if name in ("javac", "java"):
        cands = sorted(home.glob(f".jdks/*/bin/{exe}"), reverse=True) + \
            sorted(Path("C:/Program Files/Java").glob(f"*/bin/{exe}"), reverse=True) + \
            sorted(Path("C:/Program Files/Eclipse Adoptium").glob(f"*/bin/{exe}"), reverse=True)
    elif name == "dotnet":
        cands = [home / ".dotnet" / exe, Path("C:/Program Files/dotnet") / exe]
    for c in cands:
        if c.exists():
            return str(c)
    raise RuntimeError(f"{name} not found (install it or put it on PATH; Java: set JAVA_HOME)")


def _finish(lang, source, steps, stdout, stderr, code):
    result = None
    for s in reversed(steps):
        if s.get("event") == "return" and s.get("depth") == 1:
            result = s.get("ret")
            break
    err = None
    if code != 0:
        err = (stderr or "").strip().splitlines()[-1:] or ["exit code %d" % code]
        err = err[0][:300]
    return {"lang": lang, "code": source, "call": "main", "steps": steps, "stdout": stdout[-2000:],
            "result": result, "error": err}


def trace_java(source, timeout=60, workdir=None):
    m = re.search(r"public\s+(?:final\s+)?class\s+(\w+)", source) or re.search(r"\bclass\s+(\w+)", source)
    main_cls = None
    for cm in re.finditer(r"class\s+(\w+)[^{]*\{", source):
        # the class that holds main
        body_start = cm.end()
        nxt = re.search(r"\bclass\s+\w+", source[body_start:])
        chunk = source[body_start: body_start + (nxt.start() if nxt else len(source))]
        if re.search(r"static\s+void\s+main\s*\(", chunk):
            main_cls = cm.group(1)
    main_cls = main_cls or (m.group(1) if m else "Main")
    d = Path(workdir or tempfile.mkdtemp(prefix="sm5_java_"))
    d.mkdir(parents=True, exist_ok=True)
    fname = (m.group(1) if m and "public" in m.group(0) else main_cls) + ".java"
    (d / fname).write_text(instrument(source, "java"), encoding="utf-8")
    shutil.copy(HERE / "T.java", d / "T.java")
    javac, java = _tool("javac", "JAVA_HOME"), _tool("java", "JAVA_HOME")
    c = subprocess.run([javac, "-encoding", "UTF-8", "-nowarn", "-d", str(d / "out"), str(d / fname), str(d / "T.java")],
                       capture_output=True, text=True, timeout=timeout, encoding="utf-8")
    if c.returncode != 0:
        raise RuntimeError("javac failed:\n" + c.stderr[-1500:])
    tf = d / "trace.json"
    r = subprocess.run([java, "-Dstudymate.trace=" + str(tf), "-Dfile.encoding=UTF-8", "-cp", str(d / "out"), main_cls],
                       capture_output=True, text=True, timeout=timeout, encoding="utf-8")
    steps = json.loads(tf.read_text(encoding="utf-8")) if tf.exists() else []
    return _finish("java", source, steps, r.stdout, r.stderr, r.returncode)


_CS_DIR = None


def trace_csharp(source, timeout=180, workdir=None):
    """Builds in one reusable project folder (incremental builds are much faster)."""
    global _CS_DIR
    dotnet = _tool("dotnet")
    d = Path(workdir) if workdir else (_CS_DIR or Path(tempfile.gettempdir()) / f"sm5_cs_{os.getpid()}")
    _CS_DIR = d
    d.mkdir(parents=True, exist_ok=True)
    if not (d / "sm5.csproj").exists():
        ver = subprocess.run([dotnet, "--version"], capture_output=True, text=True).stdout.strip().split(".")[0] or "8"
        (d / "sm5.csproj").write_text(CS_PROJECT.format(ver=ver + ".0"), encoding="utf-8")
        # no packages are needed: an empty package source list makes the build work offline
        (d / "nuget.config").write_text('<?xml version="1.0" encoding="utf-8"?>\n<configuration><packageSources>'
                                        '<clear /></packageSources></configuration>\n', encoding="utf-8")
    (d / "Program.cs").write_text(instrument(source, "csharp"), encoding="utf-8")
    shutil.copy(HERE / "T.cs", d / "T.cs")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1", DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1")
    b = subprocess.run([dotnet, "build", str(d), "-c", "Release", "-v", "q", "-nologo", "-clp:ErrorsOnly"],
                       capture_output=True, text=True, timeout=timeout, env=env, encoding="utf-8")
    if b.returncode != 0:
        raise RuntimeError("dotnet build failed:\n" + (b.stdout + b.stderr)[-1500:])
    dll = next((d / "bin" / "Release").rglob("sm5.dll"))
    tf = d / "trace.json"
    if tf.exists():
        tf.unlink()
    env["STUDYMATE_TRACE"] = str(tf)
    r = subprocess.run([dotnet, str(dll)], capture_output=True, text=True, timeout=timeout, env=env, encoding="utf-8")
    steps = json.loads(tf.read_text(encoding="utf-8")) if tf.exists() else []
    return _finish("csharp", source, steps, r.stdout, r.stderr, r.returncode)
