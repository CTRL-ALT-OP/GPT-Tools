import importlib.util
import inspect
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple


TOOLS_DIR = Path(__file__).parent


@dataclass
class LoadedTool:
    """Represents a tool the model can call."""

    name: str
    spec: Dict[str, Any]
    runner: Callable[[Dict[str, Any]], Any]


def _load_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not create spec for {path.name}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def _validate_tool(module, path: Path) -> LoadedTool:
    if not hasattr(module, "TOOL_SPEC"):
        raise ValueError(f"{path.name} missing TOOL_SPEC")
    if not hasattr(module, "run"):
        raise ValueError(f"{path.name} missing run(**kwargs)")

    spec = getattr(module, "TOOL_SPEC")
    if not isinstance(spec, dict):
        raise TypeError(f"{path.name} TOOL_SPEC must be a dict")

    runner = getattr(module, "run")
    if not inspect.isfunction(runner):
        raise TypeError(f"{path.name} run must be a function")

    name = spec.get("function", {}).get("name")
    if not name:
        raise ValueError(f"{path.name} TOOL_SPEC.function.name is required")

    return LoadedTool(name=name, spec=spec, runner=runner)


def load_tools() -> (
    Tuple[List[Dict[str, Any]], Dict[str, Callable[[Dict[str, Any]], Any]]]
):
    """
    Dynamically load tools from the tools directory.

    Returns:
        specs: List of tool specs consumable by OpenAI's tool interface.
        runners: Mapping of tool name to callable that executes the tool.
    """
    specs: List[Dict[str, Any]] = []
    runners: Dict[str, Callable[[Dict[str, Any]], Any]] = {}

    for path in sorted(TOOLS_DIR.glob("*.py")):
        if path.name.startswith("__") or path.name == "loader.py":
            continue

        module = _load_module(path)
        tool = _validate_tool(module, path)

        # Defensive copy to avoid mutations by the model loop.
        specs.append(json.loads(json.dumps(tool.spec)))
        runners[tool.name] = tool.runner

    return specs, runners
