#!/usr/bin/env python3
"""Local CI: replay the ``run:`` steps of ``.github/workflows/ci.yml`` on a commit.

GitHub Actions is not used (decided 2026-12-27), so this file is the CI of the
repository. The workflow stays the single description of what CI runs; this
script plays it on this machine:

* each pushed commit is checked out in a detached worktree, so the work other
  sessions leave in the working tree is never what gets judged;
* a job named in ``fresh_env_jobs`` (``floor`` by default) runs in a throwaway
  ``uv`` virtualenv on the Python its ``setup-python`` step names, install
  steps included: it is the check that a plain ``pip install .`` works;
* every other job runs on this machine's Python, with ``PYTHONPATH`` on the
  worktree and its install steps skipped, since they would repoint the
  editable installs of the shared environment at a temporary directory.

Optional ``.githooks/ci-local.yaml``::

    copy: [assets/]            # ignored paths the tests read, copied in
    siblings: [sprezzature-x]  # repos checked out at their HEAD beside it
    fresh_env_jobs: [floor]

The same file is copied verbatim into every repository of the suite; the hub
test ``test_every_repository_runs_the_same_local_ci`` keeps the copies equal.

Usage: as the pre-push hook (reads git's refs on stdin), or by hand,
``python .githooks/local_ci.py [REV]``.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

WORKFLOW = Path(".github/workflows/ci.yml")
CONFIG = Path(".githooks/ci-local.yaml")
ZERO_SHA = re.compile(r"^0+$")
INSTALL_LINE = re.compile(r"^(sudo\s+)?(python\d*(\.\d+)?\s+-m\s+)?(pip|uv\s+pip|apt-get)\b")


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def is_install(script: str) -> bool:
    """True when every command line of a step installs something."""
    lines = [ln.strip() for ln in script.splitlines()]
    lines = [ln for ln in lines if ln and not ln.startswith("#")]
    return bool(lines) and all(INSTALL_LINE.match(ln) for ln in lines)


def python_version_of(job: dict) -> str:
    for step in job.get("steps", []):
        if "setup-python" in str(step.get("uses", "")):
            version = str(step.get("with", {}).get("python-version", "3.12"))
            return "3.12" if "${{" in version else version
    return "3.12"


def load_config(root: Path) -> dict:
    path = root / CONFIG
    config = yaml.safe_load(path.read_text()) if path.exists() else {}
    return {"copy": [], "siblings": [], "fresh_env_jobs": ["floor"], **(config or {})}


def copy_ignored(root: Path, wt: Path, paths: list[str]) -> None:
    for rel in paths:
        src = root / rel
        if src.is_dir():
            shutil.copytree(src, wt / rel, dirs_exist_ok=True, symlinks=True)
        elif src.exists():
            (wt / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, wt / rel)


def run_step(name: str, script: str, cwd: Path, env: dict[str, str]) -> bool:
    print(f"[local-ci] {name}", flush=True)
    started = time.monotonic()
    rc = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=cwd, env=env).returncode
    print(
        f"[local-ci]   -> {'ok' if rc == 0 else f'FAILED (exit {rc})'} in {time.monotonic() - started:.0f}s",
        flush=True,
    )
    return rc == 0


def fresh_env(base: Path, job_name: str, version: str, env: dict[str, str]) -> dict[str, str]:
    venv = base / f"venv-{job_name}"
    subprocess.run(["uv", "venv", "--quiet", "--seed", "--python", version, str(venv)], check=True)
    clean = {k: v for k, v in env.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV", "CONDA_PREFIX")}
    return {
        **clean,
        "VIRTUAL_ENV": str(venv),
        "PATH": f"{venv / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin",
    }


def run_job(
    job_name: str, job: dict, wt: Path, base: Path, env: dict[str, str], fresh: bool
) -> bool:
    job_env = fresh_env(base, job_name, python_version_of(job), env) if fresh else env
    where = (
        f"fresh Python {python_version_of(job)}"
        if fresh
        else f"this machine's Python {sys.version.split()[0]}"
    )
    print(f"[local-ci] job {job_name} ({where})", flush=True)
    for i, step in enumerate(job.get("steps", []), 1):
        script = step.get("run")
        if script is None:
            continue
        name = f"{job_name} / {step.get('name') or script.strip().splitlines()[0][:60]}"
        if not fresh and is_install(script):
            print(f"[local-ci] {name}: install step, skipped (shared environment)")
            continue
        if not run_step(
            name, script, wt, {**job_env, "GITHUB_OUTPUT": str(base / f"out-{job_name}-{i}")}
        ):
            return False
    return True


def package_dir_shims(checkout: Path, shims: Path) -> None:
    """Expose the remapped packages of *checkout* under *shims*, by symlink.

    ``[tool.setuptools.package-dir]`` names a package after a folder that does
    not carry its name (``sprezzature_publish_scripts = "scripts"``). With
    ``PYTHONPATH`` on the worktree alone, that name is answered by the editable
    install of the main checkout, so the tests read the scripts another session
    is editing instead of the pushed ones. A link named after the package,
    pointing into the worktree, puts the pushed folder first on the path.
    """
    try:
        import tomllib
    except ImportError:  # Python 3.10: no remapping read, nothing shadowed
        return
    pyproject = checkout / "pyproject.toml"
    if not pyproject.exists():
        return
    data = tomllib.loads(pyproject.read_text())
    mapping = data.get("tool", {}).get("setuptools", {}).get("package-dir", {})
    for name, folder in mapping.items():
        link = shims / name
        if name and name.replace(".", "/") != folder and (checkout / folder).is_dir():
            if link.is_symlink():  # two checkouts claim one name: the first wins
                continue
            shims.mkdir(parents=True, exist_ok=True)
            link.symlink_to(checkout / folder, target_is_directory=True)


def run_ci(root: Path, sha: str) -> bool:
    config = load_config(root)
    base = Path(tempfile.mkdtemp(prefix=f"ci-{root.name}-{sha[:8]}-"))
    wt = base / root.name
    worktrees = [(root, wt)]
    try:
        git("worktree", "add", "--detach", str(wt), sha, cwd=root)
        copy_ignored(root, wt, config["copy"])
        paths = [str(wt)]
        for name in config["siblings"]:
            sib = root.parent / name
            if (sib / ".git").exists():
                git("worktree", "add", "--detach", str(base / name), "HEAD", cwd=sib)
                worktrees.append((sib, base / name))
                paths.append(str(base / name))
        shims = base / "package-dir"
        for _, checkout in worktrees:
            package_dir_shims(checkout, shims)
        if shims.exists():
            paths.insert(0, str(shims))
        exe_dir = str(Path(sys.executable).parent)
        env = {
            **os.environ,
            "CI": "true",
            "PYTHONPATH": os.pathsep.join(paths),
            "PATH": f"{exe_dir}:{os.environ.get('PATH', '')}",
        }
        workflow = yaml.safe_load((wt / WORKFLOW).read_text())
        print(f"[local-ci] {root.name} at {sha[:8]}, worktree {wt}", flush=True)
        for job_name, job in workflow["jobs"].items():
            if not run_job(job_name, job, wt, base, env, job_name in config["fresh_env_jobs"]):
                print(f"[local-ci] RED: {root.name} {sha[:8]}, job {job_name}")
                return False
        print(f"[local-ci] GREEN: {root.name} {sha[:8]}, {len(workflow['jobs'])} job(s)")
        return True
    finally:
        for repo, path in worktrees:
            subprocess.run(
                ["git", "worktree", "remove", "--force", str(path)], cwd=repo, capture_output=True
            )
        shutil.rmtree(base, ignore_errors=True)


def main(argv: list[str]) -> int:
    root = Path(git("rev-parse", "--show-toplevel", cwd=Path.cwd()))
    if argv:
        shas = [git("rev-parse", argv[0], cwd=root)]
    else:
        shas = [line.split()[1] for line in sys.stdin if len(line.split()) == 4]
        shas = [s for s in shas if not ZERO_SHA.match(s)]
    for sha in shas:
        if not run_ci(root, sha):
            print("[local-ci] push refused.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
