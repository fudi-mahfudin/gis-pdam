"""No ORM writes to `network` models in api/ (CODING_STANDARDS.md § api/ is thin).

Finds every model whose Meta has `managed = False` and flags, anywhere in the tree:
- `<Model>.objects...<write>(...)`, for the queryset writes below;
- `<Model>(...).save()` / `.delete()`, and `.save()` / `.delete()` on a name assigned from
  `<Model>(...)` or `<Model>.objects.<anything>(...)` in the same function.

Usage: check_orm_writes.py DIR...
"""

import ast
import sys
from pathlib import Path

QUERYSET_WRITES = {
    "create",
    "get_or_create",
    "update_or_create",
    "update",
    "delete",
    "bulk_create",
    "bulk_update",
}
INSTANCE_WRITES = {"save", "delete"}


def python_files(roots: list[Path]) -> list[Path]:
    return [p for root in roots for p in sorted(root.rglob("*.py")) if ".venv" not in p.parts]


def is_unmanaged(cls: ast.ClassDef) -> bool:
    for node in cls.body:
        if isinstance(node, ast.ClassDef) and node.name == "Meta":
            for stmt in node.body:
                if (
                    isinstance(stmt, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "managed" for t in stmt.targets)
                    and isinstance(stmt.value, ast.Constant)
                    and stmt.value.value is False
                ):
                    return True
    return False


def unmanaged_models(trees: dict[Path, ast.Module]) -> set[str]:
    return {
        node.name
        for tree in trees.values()
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef) and is_unmanaged(node)
    }


def root_model(node: ast.expr, models: set[str]) -> bool:
    """True if `node` is `Model(...)` or a chain starting at `Model.objects`."""
    while isinstance(node, ast.Call | ast.Attribute | ast.Subscript):
        node = node.func if isinstance(node, ast.Call) else node.value
    return isinstance(node, ast.Name) and node.id in models


def tainted_names(scope: ast.AST, models: set[str]) -> set[str]:
    return {
        target.id
        for node in ast.walk(scope)
        if isinstance(node, ast.Assign) and root_model(node.value, models)
        for target in node.targets
        if isinstance(target, ast.Name)
    }


def violations(path: Path, tree: ast.Module, models: set[str]) -> list[str]:
    tainted = tainted_names(tree, models)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        method, target = node.func.attr, node.func.value
        on_model = root_model(target, models)
        on_tainted = isinstance(target, ast.Name) and target.id in tainted
        if (method in QUERYSET_WRITES and on_model) or (method in INSTANCE_WRITES and on_tainted):
            found.append(f"{path}:{node.lineno}: ORM write .{method}() on a network model")
    return found


def main() -> int:
    trees = {
        p: ast.parse(p.read_text(encoding="utf-8"))
        for p in python_files([Path(arg) for arg in sys.argv[1:]])
    }
    models = unmanaged_models(trees)
    found = [v for path, tree in trees.items() for v in violations(path, tree, models)]
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
