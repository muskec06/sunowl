"""The Docker image has only the runtime dependencies: a package from the dev group must not be imported by sunowl
(httpx was, and the notify, reports and api services crashed there while every test passed)."""

import ast
import os
import re
import signal
import subprocess
import sys
import time
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _name(requirement: str) -> str:
    return re.split(r"[\s\[<>=!~;]", requirement, maxsplit=1)[0].lower().replace("_", "-")


def test_every_import_is_a_declared_runtime_dependency() -> None:
    declared = {_name(r) for r in tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]}
    dists = packages_distributions()
    missing: dict[str, str] = {}
    for path in (ROOT / "sunowl").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for top in {n.split(".")[0] for n in names}:
                if top in sys.stdlib_module_names or top == "sunowl":
                    continue
                if not {d.lower().replace("_", "-") for d in dists.get(top, [top])} & declared:
                    missing[top] = str(path.relative_to(ROOT))
    assert not missing, f"not in [project].dependencies: {missing}"


def test_reports_service_waits_without_smtp(tmp_path: Path) -> None:
    """It used to exit at once, so Docker restarted it forever."""
    demo = [sys.executable, "-m", "sunowl.cli", "config", "demo", "--sites", "1", "--inverters", "1"]
    cfg = tmp_path / "fleet.yaml"
    cfg.write_text(subprocess.run([*demo, "--org", "demo"], capture_output=True, text=True, check=True).stdout)
    env = {k: v for k, v in os.environ.items() if not k.startswith("SUNOWL_")}
    env["SUNOWL_DATABASE_URL"] = "postgresql+asyncpg://x:x@127.0.0.1:1/x"  # not needed while it waits
    cmd = [sys.executable, "-m", "sunowl.cli", "reports", "--watch", "--config", str(cfg)]
    proc = subprocess.Popen(cmd, cwd=tmp_path, env=env, stderr=subprocess.PIPE, text=True)
    try:
        time.sleep(4)
        assert proc.poll() is None
    finally:
        proc.send_signal(signal.SIGTERM)
        _, err = proc.communicate(timeout=10)
    assert proc.returncode == 0 and "SMTP" in err
