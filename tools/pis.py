"""Point d'entrée PIK-12. Exécuter avec python3.12 -I -B."""
import argparse
import csv
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
KERNEL = ROOT / "kernel"
TESTS = KERNEL / "crates/pis-kernel/tests"
PY = sys.executable
GROUPS = {
    "contracts/kernel/v1": "cases11.csv info.json",
    "contracts/fixtures/attestation/v1": "input.json plan.json access.json",
    "tests/contracts": "fixtures11.py guard11.py wheel11.py verify08.py native08.py",
}
LAB = {
    "experiments/reference_python": "reference11.py types11.py",
    "tests/contracts": "project11.py",
}


def require(ok, label):
    if not ok:
        raise SystemExit(f"STOP {label}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return path.read_text(encoding="utf-8")


def run(*args, cwd, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def doctor(strict):
    print(platform.python_implementation(), platform.python_version(),
          platform.system(), platform.machine(), sysconfig.get_config_var("SOABI"))
    missing = []
    for name in ("git", "cc", "rustup", "rustc", "cargo", "maturin"):
        path = shutil.which(name)
        print(name, path or "ABSENT")
        if not path:
            missing.append(name)
    for name in ("pip", "setuptools", "wheel", "packaging", "mypy", "maturin"):
        try:
            print("Distribution", name, metadata.version(name))
        except metadata.PackageNotFoundError:
            print("Distribution", name, "ABSENTE")
            missing.append(name)
    if not (Path(sysconfig.get_path("include")) / "Python.h").is_file():
        missing.append("Python.h")
    print("Cargo.lock", "présent" if (KERNEL / "Cargo.lock").is_file() else "absent")
    if strict:
        require(not missing, "outils manquants " + ", ".join(sorted(set(missing))))
    print("Inventaire uniquement. Versions et liaison restent à qualifier.")


def stage(dest, full):
    dest.mkdir()
    for groups in ([GROUPS, LAB] if full else [GROUPS]):
        for directory, names in groups.items():
            for name in names.split():
                shutil.copyfile(ROOT / directory / name, dest / name)
    if full:
        shutil.copyfile(KERNEL / "crates/pis-kernel/src/lib.rs", dest / "lib11.rs")
        shutil.copyfile(TESTS / "generated/vectors11.inc", dest / "vectors11.rs")
    else:
        shutil.copyfile(ROOT / "tests/contracts/smoke_runtime.py", dest / "smoke_runtime.py")


def check(tmp):
    run(PY, "-IO", "-B", ROOT / "tests/architecture/check_e1.py", cwd=tmp)
    for name in ("Cargo.toml", "pyproject.toml", "uv.lock"):
        require(not (ROOT / name).exists(), "racine " + name)
    lab = tmp / "bank"
    stage(lab, True)
    protocol = tomllib.loads(read(ROOT / "experiments/protocols/e1.toml"))
    hashes = protocol["sha256"]
    require(set(hashes) == {"cases11.csv", "input.json", "access.json", "plan.json",
                            "info.json", "vectors11.inc"}, "inventaire des contrats")
    for name, value in hashes.items():
        path = lab / ("vectors11.rs" if name == "vectors11.inc" else name)
        require(digest(path) == value, name)
    info = json.loads(read(lab / "info.json"))
    for name in ("contract", "profile", "policy", "rules"):
        require(protocol[name] == info[name], name)
    version = info["package_version"]
    require(protocol["version"] == version, "version")
    for folder in (ROOT / "python", KERNEL / "crates/pis-python"):
        project = tomllib.loads(read(folder / "pyproject.toml"))["project"]
        require(project["version"] == version and not project.get("dependencies"), "projet")
    workspace = tomllib.loads(read(KERNEL / "Cargo.toml"))["workspace"]
    require(workspace["package"]["version"] == version, "workspace")
    rows = list(csv.reader(read(lab / "cases11.csv").splitlines()))[1:]
    ids = [f"{letter}{i:02}" for letter, n in zip("DCAP", (12, 12, 24, 16))
           for i in range(1, n + 1)]
    require([row[0] for row in rows] == ids, "ordre ou identité des cas")
    require(list(csv.reader(read(TESTS / "days10.csv").splitlines()))[1:] == rows[:12], "D01-D12")
    require(read(TESTS / "vectors11.rs").strip() == 'include!("generated/vectors11.inc");',
            "include des vecteurs")
    for mode in ("-I", "-IO"):
        for args in (("project11.py", "python"), ("guard11.py",), ("verify08.py",),
                     ("wheel11.py", "dry")):
            run(PY, mode, "-B", *args, cwd=lab)
    run(PY, "-I", "-B", "project11.py", "generate", "fresh.rs", cwd=lab)
    require((lab / "fresh.rs").read_bytes() == (lab / "vectors11.rs").read_bytes(), "dérive")
    require(read(lab / "fresh.rs").count("#[test]") == 64, "nombre de tests")
    print("CHECK OK - 64 cas Python, 64 tests Rust générés. Aucun binaire testé.", flush=True)


def pip(*args, cwd, target=None):
    env = dict(os.environ, SOURCE_DATE_EPOCH="1797811200", PIP_CONFIG_FILE=os.devnull)
    base = [PY, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    if target:
        base.extend(["--python", str(target)])
    run(*base, *args, "--no-index", "--no-cache-dir", "--no-deps", cwd=cwd, env=env)


def collect(args, cwd, record):
    result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE)
    sys.stdout.buffer.write(result.stdout)
    sys.stdout.flush()
    result.check_returncode()
    record.write_bytes(result.stdout)


def runtime(tmp, output, native, expected):
    for pin in read(ROOT / "tools/requirements-build.txt").splitlines():
        name, version = pin.split("==")
        require(metadata.version(name) == version, "version requise " + pin)
    if native:
        require(native.is_file() and native.name.startswith("pis_native-")
                and native.suffix == ".whl" and digest(native) == expected, "roue native")
    src = tmp / "python"
    shutil.copytree(ROOT / "python", src, ignore=shutil.ignore_patterns(
        "build", "dist", "*.egg-info", "__pycache__", ".venv*"))
    wheels = tmp / "wheels"
    pip("wheel", "--no-build-isolation", "--wheel-dir", wheels, src, cwd=tmp)
    wheel, = wheels.glob("*.whl")
    require(wheel.name == "pis_runtime-0.1.0-py3-none-any.whl", "nom de roue")
    wanted = set("""pis_application/__init__.py pis_adapters/__init__.py
        pis_application/contracts/__init__.py pis_application/contracts/calendar.py
        pis_application/ports/__init__.py pis_application/ports/kernel.py
        pis_application/timeline/__init__.py pis_application/timeline/probe.py
        pis_adapters/kernel/__init__.py pis_adapters/kernel/native.py""".split())
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
        meta = {"pis_runtime-0.1.0.dist-info/" + key
                for key in ("METADATA", "WHEEL", "RECORD", "top_level.txt")}
        require(len(names) == len(set(names)) and set(names) == wanted | meta, "contenu roue")
        for path in wanted:
            require(z.read(path) == (src / path).read_bytes(), "source " + path)
    fingerprint = digest(wheel)
    outside = tmp / "outside"
    stage(outside, False)
    reports = tmp / "reports"
    reports.mkdir()
    for label in ("B", "C"):
        env = tmp / label
        run(PY, "-I", "-B", "-m", "venv", "--without-pip", env, cwd=tmp)
        exe = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        require(digest(wheel) == fingerprint, "dérive runtime")
        pip("install", wheel, cwd=outside, target=exe)
        inspector = [PY, "-I", "-B", "-m", "pip", "--isolated",
                     "--disable-pip-version-check", "--python", exe]
        run(*inspector, "check", cwd=outside)
        packages = ["pis-runtime"]
        for mode in ("-I", "-IO"):
            collect([exe, mode, "-B", "smoke_runtime.py", "absent"], outside,
                    reports / f"{label}{mode}-absent.txt")
        if native:
            require(digest(native) == expected, "dérive native")
            pip("install", native, cwd=outside, target=exe)
            run(*inspector, "check", cwd=outside)
            packages.append("pis-native")
            for mode in ("-I", "-IO"):
                for driver in ("smoke_runtime.py", "wheel11.py"):
                    collect([exe, mode, "-B", driver, "installed"], outside,
                            reports / f"{label}{mode}-{driver}.txt")
        show = subprocess.check_output([*inspector, "show", "-f", *packages], cwd=outside)
        (reports / f"{label}-packages.txt").write_bytes(show.replace(os.fsencode(env), b"<venv>"))
        print("Consommateur", label, "OK", flush=True)
    for first in reports.glob("B-I*.txt"):
        other = reports / ("C" + first.name[1:])
        require(first.read_bytes() == other.read_bytes(), "divergence B/C")
    if native:
        require(digest(native) == expected, "empreinte native finale")
    output.mkdir()
    shutil.copytree(reports, output / "reports")
    (output / "hashes.json").write_text(json.dumps({
        "pis-runtime": fingerprint, "pis-native": expected
    }, sort_keys=True) + "\n", encoding="utf-8")
    shutil.copyfile(wheel, output / wheel.name)
    require(digest(output / wheel.name) == fingerprint, "copie")
    print("RUNTIME SHA256", fingerprint)
    print("NATIVE SHA256 " + expected if native else "NATIVE NON TESTÉ")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("doctor").add_argument("--native", action="store_true")
    sub.add_parser("check")
    sub.add_parser("stage").add_argument("out", type=Path)
    pkg = sub.add_parser("runtime")
    pkg.add_argument("out", type=Path)
    pkg.add_argument("--native-wheel", type=Path)
    pkg.add_argument("--sha256")
    args = parser.parse_args()
    require(sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 12), "CPython 3.12")
    require(sys.flags.isolated and sys.dont_write_bytecode, "utiliser -I -B")
    if args.action == "doctor":
        return doctor(args.native)
    if args.action in {"stage", "runtime"}:
        require(not args.out.exists() and not args.out.is_symlink() and args.out.parent.is_dir(),
                "destination neuve requise dans un parent existant")
        require(not args.out.resolve().is_relative_to(ROOT), "destination hors dépôt")
    with TemporaryDirectory(prefix="pis-e1-") as work:
        tmp = Path(work).resolve()
        require(not tmp.is_relative_to(ROOT), "répertoire temporaire hors dépôt requis")
        check(tmp)
        if args.action == "stage":
            stage(args.out, True)
            print("STAGE OK", args.out)
        if args.action == "runtime":
            require(bool(args.native_wheel) == bool(args.sha256), "roue et empreinte indissociables")
            path = args.native_wheel.resolve() if args.native_wheel else None
            runtime(tmp, args.out, path, args.sha256)


if __name__ == "__main__":
    main()
