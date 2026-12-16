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


def ensure_frontend_dependencies() -> None:
    modules = FRONTEND / "node_modules"
    if not modules.is_dir():
        run(npm_command("install"), cwd=FRONTEND)
        return
    if IS_WINDOWS:
        return
    tsc = modules / ".bin" / "tsc"
    if (tsc.exists() or tsc.is_symlink()) and not os.access(tsc, os.X_OK):
        print(
            "frontend/node_modules установлен под другую ОС "
            "(tsc не исполняется). Переустанавливаю зависимости…"
        )
        shutil.rmtree(modules, ignore_errors=True)
        lock = FRONTEND / "package-lock.json"
        run(npm_command("ci") if lock.is_file() else npm_command("install"), cwd=FRONTEND)


def build_frontend() -> None:
    ensure_frontend_dependencies()
    try:
        run(npm_command("run", "build"), cwd=FRONTEND)
    except subprocess.CalledProcessError as exc:
        print(
            "\nСборка фронтенда упала. Если проект копировали с Windows на Linux, "
            "выполните:\n"
            "  cd frontend && rm -rf node_modules && npm ci && npm run build"
        )
        raise SystemExit(exc.returncode) from exc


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
                "app.worker.celery_app.celery",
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
        "app.worker.celery_app.celery",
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
        check=False,
    ).returncode == 0


def run_doctor() -> int:
    problems = 0

    def line(status: str, label: str, detail: str = "") -> None:
        nonlocal problems
        if status == "FAIL":
            problems += 1
        suffix = f": {detail}" if detail else ""
        print(f"[{status:4}] {label}{suffix}")

    line(
        "OK" if sys.version_info >= (3, 12) else "FAIL",
        "Python",
        sys.version.split()[0],
    )

    dist = FRONTEND / "dist" / "main.js"
    line(
        "OK" if dist.is_file() else "WARN",
        "Собранный фронтенд",
        str(dist)
        if dist.is_file()
        else "нет frontend/dist/main.js; выполните python run.py build",
    )

    node = shutil.which("node")
    npm = shutil.which("npm")
    line(
        "OK" if node else "WARN",
        "Node.js",
        node or "не найден (нужен только для сборки фронтенда)",
    )
    if node:
        version = subprocess.run(
            [node, "--version"], capture_output=True, text=True, check=False
        ).stdout.strip()
        line("OK", "Node version", version)
    line("OK" if npm else "WARN", "npm", npm or "не найден")

    modules = FRONTEND / "node_modules"
    if modules.is_dir() and not IS_WINDOWS:
        tsc = modules / ".bin" / "tsc"
        if (tsc.exists() or tsc.is_symlink()) and not os.access(tsc, os.X_OK):
            line(
                "WARN",
                "node_modules",
                "установлен под другую ОС; выполните: cd frontend && rm -rf node_modules && npm ci",
            )
        else:
            line("OK", "node_modules")
    elif not modules.is_dir():
        line("WARN", "node_modules", "нет; нужен только для сборки фронтенда")

    env_file = ROOT / ".env"
    line("OK" if env_file.is_file() else "WARN", ".env", str(env_file))

    version = redis_version()
    if version is None:
        line("WARN", "Redis", "недоступен; PDF будет обрабатываться синхронно")
    elif version < (6, 0):
        line(
            "WARN",
            "Redis",
            f"{'.'.join(map(str, version))} слишком старый; нужен Redis 6+ (лучше 7)",
        )
    else:
        line("OK", "Redis", ".".join(map(str, version)))

    clamav = os.getenv("CLAMAV_HOST", "")
    line(
        "OK" if clamav else "WARN",
        "ClamAV",
        clamav or "не задан; антивирусная проверка PDF будет пропущена",
    )

    db_path = Path(os.getenv("WYB_DB_PATH", str(BACKEND / "data" / "watchyourbody.db")))
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        writable = os.access(db_path.parent, os.W_OK)
    except OSError:
        writable = False
    line(
        "OK" if writable else "FAIL",
        "Каталог базы",
        str(db_path.parent) if writable else f"нет доступа на запись: {db_path.parent}",
    )

    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build and run WatchYourBody from one place",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("setup", help="install backend and frontend dependencies")
    sub.add_parser("build", help="build the TypeScript frontend")

    dev = sub.add_parser("dev", help="run the app with reload")
    dev.add_argument("--host", default="127.0.0.1")
    dev.add_argument("--port", type=int, default=8000)
    dev.add_argument("--no-build", action="store_true")
    dev.add_argument("--no-worker", action="store_true")

    start = sub.add_parser("start", help="run the app without reload")
    start.add_argument("--host", default="127.0.0.1")
    start.add_argument("--port", type=int, default=8000)
    start.add_argument(
        "--build",
        action="store_true",
        help="build the frontend first (uses the committed dist otherwise)",
    )
    start.add_argument("--no-worker", action="store_true")

    worker = sub.add_parser("worker", help="run only the Celery worker")
    worker.add_argument("--pool", default=None)

    sub.add_parser("doctor", help="check the local runtime and configuration")
    backup = sub.add_parser("backup", help="create a compressed SQLite backup")
    backup.add_argument("--keep", type=int, default=None)
    backup.add_argument("--dir", default=None)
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
        should_build = (
            not args.no_build if args.command == "dev" else args.build
        )
        return run_stack(
            host=args.host,
            port=args.port,
            reload=args.command == "dev",
            build=should_build,
            worker=not args.no_worker,
        )
    if args.command == "worker":
        return run_worker(args.pool)
    if args.command == "doctor":
        return run_doctor()
    if args.command == "backup":
        command = [sys.executable, "scripts/backup_db.py"]
        if args.keep is not None:
            command += ["--keep", str(args.keep)]
        if args.dir:
            command += ["--dir", args.dir]
        return run(command, cwd=BACKEND).returncode
    if args.command == "test":
        return run_tests()
    if args.command == "check":
        return run_checks()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
