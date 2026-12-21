"""PIK-02, profil E1 partiel. Imports directs et manifestes, sans resolution Cargo."""
import ast
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import sys
import tomllib

GROUPS = {
    "pis_application.contracts": "VALUES",
    "pis_application.ports": "PORTS",
    "pis_application.timeline": "APP",
    "pis_adapters.kernel": "BRIDGE",
}
ROOTS = {"pis_application", "pis_adapters"}
PACKAGES = set(GROUPS) | ROOTS
ALLOWED = {
    "VALUES": set(),
    "PORTS": {"VALUES"},
    "APP": {"VALUES", "PORTS"},
    "BRIDGE": {"VALUES", "PORTS", "NATIVE"},
}


def cargo(kernel):
    def manifest(folder):
        return tomllib.loads((folder / "Cargo.toml").read_text(encoding="utf-8"))

    members = ["crates/pis-kernel", "crates/pis-python"]
    if sorted(manifest(kernel).get("workspace", {}).get("members", [])) != members:
        raise ValueError("Membres Cargo hors profil E1")
    for member in members:
        data = manifest(kernel / member)
        if data.get("package", {}).get("name") != Path(member).name:
            raise ValueError(f"{member}: nom Cargo inattendu")
        if data.keys() & {"target", "dev-dependencies", "build-dependencies"}:
            raise ValueError(f"{member}: table hors profil E1")
        deps = data.get("dependencies", {})
        if member == "crates/pis-kernel":
            if deps:
                raise ValueError("RUST: dependance directe hors profil E1")
            continue
        if deps.get("pis-kernel") != {"path": "../pis-kernel"}:
            raise ValueError("NATIVE: lien local vers RUST requis")
        expected = {"pyo3": "=0.30.1", "serde": "1", "serde_json": "1", "uuid": "1"}
        if deps != {**expected, "pis-kernel": {"path": "../pis-kernel"}}:
            raise ValueError("NATIVE: declarations hors profil E1")


def imports(tree, package):
    loaders = {"importlib.import_module"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name == "importlib":
                    loaders.add(f"{item.asname or item.name}.import_module")
                yield node.lineno, item.name
        elif isinstance(node, ast.ImportFrom):
            try:
                base = resolve_name("." * node.level + (node.module or ""), package)
            except ImportError as exc:
                raise ValueError(f"{package}:{node.lineno}: import relatif invalide") from exc
            yield node.lineno, base
            for item in node.names:
                if base == "importlib" and item.name == "import_module":
                    loaders.add(item.asname or item.name)
                if base in PACKAGES:
                    yield node.lineno, f"{base}.{item.name}"
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        loader = ast.unparse(call.func)
        if loader == "__import__":
            raise ValueError(f"{package}:{call.lineno}: chargeur hors profil")
        if loader in loaders:
            if not call.args or not isinstance(call.args[0], ast.Constant):
                raise ValueError(f"{package}:{call.lineno}: import dynamique non litteral")
            name = call.args[0].value
            if not isinstance(name, str) or name.partition(".")[0] != "pis_native":
                raise ValueError(f"{package}:{call.lineno}: import dynamique hors profil")
            yield call.lineno, name


def check(root: Path):
    try:
        cargo(root / "kernel")
    except OSError as exc:
        raise ValueError("Manifestes Cargo incomplets") from exc
    source = root / "python"
    trees, markers = {}, set()
    for path in sorted(source.rglob("*.py")):
        parts = path.parent.relative_to(source).parts
        if not all(p.isidentifier() for p in parts):
            raise ValueError(f"Chemin non classe: {path}")
        folder = ".".join(parts)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if path.name == "__init__.py" and folder in PACKAGES and not tree.body:
            markers.add(folder)
        elif folder in GROUPS and path.stem.isidentifier() and path.name != "__init__.py":
            trees[f"{folder}.{path.stem}"] = tree
        else:
            raise ValueError(f"Fichier non classe ou initialiseur non vide: {path}")
    if markers != PACKAGES or {m.rpartition(".")[0] for m in trees} != set(GROUPS):
        raise ValueError("Inventaire Python E1 incomplet")

    classes = {name: GROUPS[name.rpartition(".")[0]] for name in trees}
    graph = {name: set() for name in trees}
    for name, tree in trees.items():
        group = classes[name]
        for line, target in imports(tree, name.rpartition(".")[0]):
            top = target.partition(".")[0]
            if top in sys.stdlib_module_names or target in ROOTS:
                continue
            if target in trees:
                graph[name].add(target)
            dest = "NATIVE" if top == "pis_native" else classes.get(target, GROUPS.get(target))
            if dest == "NATIVE" and name != "pis_adapters.kernel.native":
                raise ValueError(f"{name}:{line}: seul native.py active le noyau")
            if not dest:
                raise ValueError(f"{name}:{line}: import non classe {target}")
            if dest != group and dest not in ALLOWED[group]:
                raise ValueError(f"{name}:{line} -> {target}: {group} -> {dest} interdit")
    tuple(TopologicalSorter(graph).static_order())


if __name__ == "__main__":
    check(Path(__file__).resolve().parents[2])
    print("OK E1 partiel: imports Python directs et declarations Cargo")
