"""Contrôler la même confusion de rôles dans les deux langages."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re
import shutil
import subprocess
import sys

RUST = '''use pis_kernel::{AssertionId, EventId};
fn use_event(_: EventId) {}
fn main() {
    let event = EventId::try_from(1_u128).expect("fixture");
    let assertion = AssertionId::try_from(2_u128).expect("fixture");
    let _ = (event, assertion);
    use_event(event);
}
'''
PYTHON = '''from reference11 import EventId, AssertionId
def use_event(_: EventId) -> None:
    pass

event = EventId(1)
assertion = AssertionId(2)
use_event(event)
'''
HERE = Path(__file__).resolve().parent

def require(ok, reason):
    if not ok:
        raise SystemExit(reason)

def run_pair(folder, name, template, command, cwd):
    source = folder / name
    require(template.count("use_event(event)") == 1, "SITE_INVALIDE")
    negative = template.replace("use_event(event)", "use_event(assertion)")
    for body, expected in ((template, 0), (negative, 1)):
        source.write_text(body, encoding="utf-8")
        p = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=120)
        require(p.returncode == expected,
                f"STATUT_INATTENDU attendu {expected} obtenu {p.returncode}\n{p.stdout}{p.stderr}")
    line = negative[:negative.index("use_event(assertion)")].count("\n") + 1
    return p, line

def rust(folder, library):
    exe = shutil.which("rustc")
    require(exe, "NON_EXECUTE rustc absent")
    require(library.is_absolute() and library.is_file(), "NON_EXECUTE rlib invalide")
    src = folder / "probe11.rs"
    cmd = [exe, "--edition=2021", "--extern", f"pis_kernel={library}",
           "--error-format=json", "--emit=metadata", "--out-dir", str(folder), str(src)]
    p, line = run_pair(folder, src.name, RUST, cmd, Path.cwd())
    errors = [json.loads(row) for row in p.stderr.splitlines()]
    primary = [(e, s) for e in errors if e.get("level") == "error"
               for s in e.get("spans", []) if s["is_primary"]]
    require(len(primary) == 1, "RUST_DIAGNOSTICS")
    e, s = primary[0]
    require((e.get("code") or {}).get("code") == "E0308"
            and Path(s["file_name"]) == src and s["line_start"] == line
            and src.read_bytes()[s["byte_start"]:s["byte_end"]] == b"assertion",
            "RUST_MAUVAIS_SITE")
    print("Rust, témoin accepté et E0308 à la ligne", line)

def python(folder):
    require(find_spec("mypy") is not None, "NON_EXECUTE mypy absent")
    model = HERE / "reference11.py"
    require(model.is_file(), "NON_EXECUTE reference11.py absent")
    shutil.copyfile(model, folder / model.name)
    (folder / "mypy.ini").write_text("[mypy]\n", encoding="utf-8")
    cmd = [sys.executable, "-I", "-m", "mypy", "--strict", "--no-incremental",
           "--config-file", "mypy.ini", "--show-error-codes", "--no-pretty",
           "--no-color-output", model.name, "probe11.py"]
    p, line = run_pair(folder, "probe11.py", PYTHON, cmd, folder)
    errors = [s for s in (p.stdout + "\n" + p.stderr).splitlines() if ": error:" in s]
    require(len(errors) == 1 and re.fullmatch(
        rf"probe11\.py:{line}:(?:\d+:)? error: .*\[arg-type\]", errors[0]),
        "MYPY_DIAGNOSTIC")
    print("Python, témoin accepté et arg-type à la ligne", line)

if __name__ == "__main__":
    with TemporaryDirectory(dir=HERE) as tmp:
        if sys.argv[1:] == ["python"]:
            python(Path(tmp))
        elif len(sys.argv) == 3 and sys.argv[1] == "rust":
            rust(Path(tmp), Path(sys.argv[2]))
        else:
            raise SystemExit("USAGE types11.py python | rust /chemin/libpis_kernel.rlib")
