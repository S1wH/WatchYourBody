#!/usr/bin/env python3
"""Single entry point for building and running WatchYourBody.

Examples
--------
    python run.py setup          # install backend + frontend dependencies
    python run.py dev            # build frontend, run API and Celery worker
    python run.py dev --no-build # just run the processes
    python run.py start          # production-style run (no reload)
    python run.py worker         # Celery worker only
    python run.py test           # frontend build + backend tests
    python run.py check          # build, tests, dependency audits
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
IS_WINDOWS = os.name == "nt"


def npm_command(*args: str) -> list[str]:
    npm = shutil.which("npm") or "npm"
    if IS_WINDOWS and npm.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c", npm, *args]
    return [npm, *args]


def run(
    command: list[str],
    cwd: Path = ROOT,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess:
    print(f"$ {' '.join(command)}")
    return subprocess.run(command, cwd=cwd, env=env, check=check)


def build_frontend() -> None:
    if not (FRONTEND / "node_modules").is_dir():
        run(npm_command("install"), cwd=FRONTEND)
    run(npm_command("run", "build"), cwd=FRONTEND)


def setup() -> None:
    run([sys.executable, "-m", "pip", "install", "-r", str(BACKEND / "requirements-dev.txt")])
    run(npm_command("install"), cwd=FRONTEND)


def redis_version() -> tuple[int, ...] | None:
    url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 6379
    try:
        with socket.create_connection((host, port), timeout=0.7) as connection:
            connection.sendall(b"INFO server\r\n")
            data = connection.recv(8192).decode("latin-1", "replace")
    except OSError:
        return None
    match = re.search(r"redis_version:([0-9]+)\.([0-9]+)", data)
    return (int(match.group(1)), int(match.group(2))) if match else None


def redis_available() -> bool:
    return redis_version() is not None


def terminate(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if IS_WINDOWS:
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            check=False,
        )
    else:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


def run_stack(host: str, port: int, reload: bool, build: bool, worker: bool) -> int:
    if build:
        build_frontend()

    env = os.environ.copy()
    version = redis_version()
    has_redis = version is not None
    if has_redis and version < (6, 0):
        has_redis = False
        print(
            f"Redis {'.'.join(map(str, version))} слишком старый для Celery/kombu. "
            "Нужен Redis 6+ (лучше 7)."
        )
    if not has_redis:
        env["CELERY_TASK_ALWAYS_EAGER"] = "true"
        print(
            "Redis недоступен или несовместим: PDF будет обрабатываться синхронно "
            "(CELERY_TASK_ALWAYS_EAGER=true)."
        )

    processes: list[subprocess.Popen] = []
    try:
        if worker and has_redis:
            worker_cmd = [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "app.celery_app.celery",
                "worker",
                "--loglevel=info",
            ]
            worker_cmd += ["--pool=solo"] if IS_WINDOWS else ["--concurrency=1"]
            processes.append(subprocess.Popen(worker_cmd, cwd=BACKEND, env=env))

        web_cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            host,
            "--port",
            str(port),
        ]
        if reload:
            web_cmd.append("--reload")
        processes.append(subprocess.Popen(web_cmd, cwd=BACKEND, env=env))

        print(f"\nWatchYourBody: http://{host}:{port}\n")
        web = processes[-1]
        while True:
            code = web.poll()
            if code is not None:
                return code
            for process in list(processes[:-1]):
                if process.poll() is not None:
                    print(
                        "Фоновый воркер завершился. Веб-приложение продолжает "
                        "работать; для загрузки PDF включите "
                        "CELERY_TASK_ALWAYS_EAGER=true или исправьте Redis."
                    )
                    processes.remove(process)
            time.sleep(0.5)
    except KeyboardInterrupt:
        return 0
    finally:
        for process in processes:
            terminate(process)


def run_worker(pool: str | None) -> int:
    command = [
        sys.executable,
        "-m",
        "celery",
        "-A",
        "app.celery_app.celery",
        "worker",
        "--loglevel=info",
    ]
    if pool:
        command += ["--pool", pool]
    elif IS_WINDOWS:
        command += ["--pool=solo"]
    return run(command, cwd=BACKEND).returncode


def run_tests() -> int:
    build_frontend()
    return run([sys.executable, "-m", "pytest", "-q"], cwd=BACKEND).returncode


def run_checks() -> int:
    code = run_tests()
    if code:
        return code
    if _module_available("ruff"):
        run([sys.executable, "-m", "ruff", "check", "backend", "run.py"], check=False)
    run([sys.executable, "-m", "compileall", "-q", str(BACKEND / "app")], check=False)
    if shutil.which("pip-audit") or _module_available("pip_audit"):
        run(
            [sys.executable, "-m", "pip_audit", "-r", "backend/requirements.txt", "--progress-spinner", "off"],
            check=False,
        )
    run(npm_command("audit", "--audit-level=low"), cwd=FRONTEND, check=False)
    return 0


def _module_available(name: str) -> bool:
    return subprocess.run(
        [sys.executable, "-c", f"import {name}"],
        capture_output=True,
    ).returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build and run WatchYourBody from one place",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("setup", help="install backend and frontend dependencies")
    sub.add_parser("build", help="build the TypeScript frontend")

    for name, reload in (("dev", True), ("start", False)):
        command = sub.add_parser(name, help=f"run the app ({'reload' if reload else 'no reload'})")
        command.add_argument("--host", default="127.0.0.1")
        command.add_argument("--port", type=int, default=8000)
        command.add_argument("--no-build", action="store_true")
        command.add_argument("--no-worker", action="store_true")

    worker = sub.add_parser("worker", help="run only the Celery worker")
    worker.add_argument("--pool", default=None)

    sub.add_parser("test", help="build frontend and run backend tests")
    sub.add_parser("check", help="tests + dependency audits")

    args = parser.parse_args()

    if args.command == "setup":
        setup()
        return 0
    if args.command == "build":
        build_frontend()
        return 0
    if args.command in {"dev", "start"}:
        return run_stack(
            host=args.host,
            port=args.port,
            reload=args.command == "dev",
            build=not args.no_build,
            worker=not args.no_worker,
        )
    if args.command == "worker":
        return run_worker(args.pool)
    if args.command == "test":
        return run_tests()
    if args.command == "check":
        return run_checks()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
