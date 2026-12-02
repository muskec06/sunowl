import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gate_faz0.py"


def _gate() -> Any:
    spec = importlib.util.spec_from_file_location("gate_faz0", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gate_faz0"] = mod
    spec.loader.exec_module(mod)
    return mod


async def test_gate_small_fleet() -> None:
    res = await _gate().run(2, 5, 1)
    assert res["passed"], res["failures"]
    assert res["devices"] == 10 and res["values_compared"] >= 10 * 15


@pytest.mark.slow
async def test_gate_full_fleet() -> None:
    res = await _gate().run(10, 35, 40)
    assert res["passed"], res["failures"]
    assert res["devices"] == 350
