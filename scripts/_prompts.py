"""
_prompts — load prompts from YAML files alongside each script.

Each YAML file declares ``role``, ``task``, ``rules``, ``output_contract``
and a ``template`` Python format-string. ``load_prompt(name)`` returns
the assembled template with the meta-fields pre-substituted; the caller
supplies the runtime fields (e.g. ``latex_src``).

YAML is parsed with ``yaml.safe_load``; PyYAML is a base dependency.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Default lookup directory — used when callers do not pass an explicit
# ``prompts_dir`` argument. Resolves to the prompts/ folder next to this
# file. When the same helper is imported by scripts in different skills,
# callers should pass ``prompts_dir=Path(__file__).parent / "prompts"``
# explicitly so each script finds its own YAML files.
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def _load_yaml(text: str) -> dict[str, Any]:
    """Parse one prompt file with ``yaml.safe_load``."""
    return yaml.safe_load(text)


# Cache of the shared writing-standards block, keyed by the directory it was
# found in. Loaded lazily, only when a prompt references ``{writing_rules}``.
_WRITING_RULES_CACHE: dict[Path, str] = {}


def writing_rules_block(prompts_dir: Path | None = None) -> str:
    """Return the shared writing-standards text from ``writing_rules.yaml``.

    This is the distilled, language-neutral core of the project writing charter
    (``scripts/charters/<lang>.md``). Every prompt that authors human-readable
    text embeds it via the ``{writing_rules}`` field, so the charter travels
    with the prompt. Returns an empty string if the file is absent, which keeps
    a prompt that references the field from crashing when the block is missing.
    """
    base_dir = prompts_dir if prompts_dir is not None else PROMPTS_DIR
    if base_dir not in _WRITING_RULES_CACHE:
        path = base_dir / "writing_rules.yaml"
        try:
            data = _load_yaml(path.read_text(encoding="utf-8"))
            _WRITING_RULES_CACHE[base_dir] = (data.get("rules_text") or "").rstrip()
        except FileNotFoundError:
            _WRITING_RULES_CACHE[base_dir] = ""
    return _WRITING_RULES_CACHE[base_dir]


def load_prompt(name: str, prompts_dir: Path | None = None) -> dict[str, Any]:
    """
    Load a prompt YAML by name (without extension) and return the dict.

    The returned dict contains the original keys plus ``rules_numbered``
    (rules pre-formatted as ``1. …\\n2. …``) and ``writing_rules`` (the shared
    writing-standards block) for direct use in the ``template`` string.
    ``prompts_dir`` overrides the default lookup directory — pass it when this
    helper is imported by scripts that live outside this skill so each script
    finds its own YAML files.
    """
    base_dir = prompts_dir if prompts_dir is not None else PROMPTS_DIR
    path = base_dir / f"{name}.yaml"
    data = _load_yaml(path.read_text(encoding="utf-8"))
    rules = data.get("rules", [])
    if isinstance(rules, list):
        data["rules_numbered"] = "\n".join(f"{i + 1}. {r}" for i, r in enumerate(rules))
    else:
        data["rules_numbered"] = ""
    # Expose the shared writing-standards block unless the prompt overrides it.
    # ``setdefault`` lets a prompt YAML ship its own ``writing_rules`` if needed.
    data.setdefault("writing_rules", writing_rules_block(base_dir))
    return data


def render(name: str, prompts_dir: Path | None = None, **runtime: Any) -> str:
    """Load ``name``, substitute the runtime fields, return the prompt string."""
    data = load_prompt(name, prompts_dir=prompts_dir)
    template = data["template"]
    # Pre-substitute the meta-fields first.
    meta = {k: v for k, v in data.items() if k != "template"}
    base = template.format(**meta, **runtime)
    return base
