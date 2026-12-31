"""Guards against what was planted in this repository before. Reads files, runs none."""

import ast
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKIPPED = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
KNOWN_BAD_SHA256 = {
    "70d455ff8fdecf2265c4251f7ccc50b46d6387c5547eb16cdd1e36a70275d12d",  # utils/session.py
    "6a64df47c1b6dffdf7f4239dfc961d100c0393f7890343bde57c7b317264fe00",  # .vscode/inq
    "4f827dd29aa477fdaafdd0367959e52c8a20d633b3595844a12e929088b47c8d",  # .vscode/tasks.json
    "a71c748e12a9243599be57cbec2b69d4570cd94b4e364f19eccd9cd676ba1ba6",  # .vscode/settings.json
}
# Split so that this file does not match itself.
INDICATORS = [
    b"ethpl" + b"orer",
    b"public" + b"node",
    b"folder" + b"Open",
    b"allowAutomatic" + b"Tasks",
    b"child_" + b"process",
    b"fromChar" + b"Code",
]
CODE = {
    ".py",
    ".js",
    ".cjs",
    ".mjs",
    ".ts",
    ".json",
    ".bat",
    ".cmd",
    ".ps1",
    ".sh",
    ".yml",
    ".html",
}
APP = sorted(
    path
    for path in [*(ROOT / "fup_consult").rglob("*.py"), *(ROOT / "osce_fup_portal").rglob("*.py")]
    if "tests" not in path.parts
) + [ROOT / "manage.py"]
FORBIDDEN_IMPORTS = {"subprocess", "urllib.request", "socket", "ctypes", "marshal", "pickle"}
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__"}


def project_files() -> list[Path]:
    found = []
    for folder, names, files in os.walk(ROOT):
        names[:] = [name for name in names if name not in SKIPPED]
        found += [Path(folder) / name for name in files]
    return found


def test_no_editor_tasks_or_loader_packages() -> None:
    for name in (".vscode", ".cursor", "utils", "osce_fup_portal/utils"):
        assert not (ROOT / name).exists(), f"{name} must not exist"
    assert not list(ROOT.glob("*.code-workspace"))


def test_no_known_payloads_or_indicators() -> None:
    for path in project_files():
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() not in KNOWN_BAD_SHA256, path
        if path.suffix.lower() in CODE:
            for indicator in INDICATORS:
                assert indicator not in data, f"{path}: {indicator!r}"
        assert path.name.lower() not in {"config.bat", "temp_auto_push.bat", "inq", "ink"}, path


def test_no_hidden_lines() -> None:
    for path in project_files():
        if path.suffix.lower() not in CODE:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            assert len(line) < 1000 and " " * 120 not in line, f"{path}:{number}"


@pytest.mark.parametrize("path", APP, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_application_cannot_download_and_execute(path: Path) -> None:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        else:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in FORBIDDEN_CALLS, f"{path}:{node.lineno}"
            continue
        for module in modules:
            assert module not in FORBIDDEN_IMPORTS and module.split(".")[0] != "utils", path


def test_gitignore_does_not_hide_scripts_or_editor_folders() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for rule in (r.strip() for r in lines if r.strip() and not r.startswith(("#", "!"))):
        assert not rule.endswith((".bat", ".cmd", ".ps1", ".sh", ".js")), rule
        assert rule.strip("/") not in {".vscode", ".cursor", ".gitignore"}, rule


PROBE = """
import os, socket, subprocess, secrets
def refuse(*args, **kwargs):
    raise SystemExit("start-up tried to use the network or start a process")
socket.socket.connect = refuse
socket.getaddrinfo = refuse
subprocess.Popen.__init__ = refuse
os.system = refuse
os.environ["DJANGO_SECRET_KEY"] = secrets.token_urlsafe(50)
os.environ["DJANGO_SETTINGS_MODULE"] = "osce_fup_portal.settings"
import manage, osce_fup_portal.asgi, osce_fup_portal.wsgi
from django.core.management import call_command
call_command("check")
print("clean")
"""


def test_startup_uses_no_network_and_starts_no_process() -> None:
    done = subprocess.run(
        [sys.executable, "-c", PROBE], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0 and "clean" in done.stdout, done.stderr


@pytest.mark.parametrize("key", ["", "short", "django-insecure-" + "x" * 40])
def test_startup_refuses_a_missing_or_placeholder_secret(key: str) -> None:
    env = os.environ | {"DJANGO_SECRET_KEY": key}
    done = subprocess.run(
        [sys.executable, "-c", "import osce_fup_portal.settings"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode != 0 and "DJANGO_SECRET_KEY" in done.stderr
