"""Portable desktop entrypoint for Free Documentary Studio."""

from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _configure_storage() -> Path:
    if getattr(sys, "frozen", False):
        default_data = Path.home() / "Documents" / "FreeDocumentaryStudio" / "storage"
    else:
        default_data = Path(__file__).resolve().parent / "data"
    data_dir = Path(os.environ.get("MPT_HOME") or default_data).expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["STORAGE_DIR"] = str(data_dir)
    os.environ["DATABASE_URL"] = f"sqlite:///{data_dir / 'studio.db'}"
    os.environ.setdefault("STEPFUN_PROFILE_DIR", str(data_dir / "stepfun-profile"))
    os.environ.setdefault("YOUTUBE_TOKEN_FILE", str(data_dir / "youtube-token.json"))
    os.environ["MPT_DESKTOP"] = "1"
    return data_dir


def _bundled_tool(name: str) -> Path | None:
    if getattr(sys, "frozen", False):
        bundle_root = Path(sys.executable).resolve().parent
        internal_root = Path(getattr(sys, "_MEIPASS", bundle_root))
        candidates = [
            bundle_root / "tools" / f"{name}.exe",
            internal_root / "tools" / f"{name}.exe",
            bundle_root / f"{name}.exe",
        ]
    else:
        root = Path(__file__).resolve().parent
        candidates = [root / "tools" / f"{name}.exe", root / f"{name}.exe"]
    return next((path for path in candidates if path.is_file()), None)


def _configure_media_tools() -> None:
    ffmpeg = _bundled_tool("ffmpeg")
    ffprobe = _bundled_tool("ffprobe")
    if ffmpeg:
        os.environ["FFMPEG_PATH"] = str(ffmpeg)
    if ffprobe:
        os.environ["FFPROBE_PATH"] = str(ffprobe)
    tools_dir = ffmpeg.parent if ffmpeg else None
    if tools_dir:
        os.environ["PATH"] = str(tools_dir) + os.pathsep + os.environ.get("PATH", "")


def _reserve_port() -> tuple[socket.socket, int]:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    return listener, listener.getsockname()[1]


def _configure_logging(data_dir: Path) -> None:
    """Configure desktop logging without relying on sys.stdout or sys.stderr."""
    root = logging.getLogger()
    for handler in root.handlers[:]:
        root.removeHandler(handler)
    try:
        handler = logging.FileHandler(data_dir / "desktop.log", encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.addHandler(logging.NullHandler())
        logger.propagate = True


def _uvicorn_config(app, port: int):
    import uvicorn

    return uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        access_log=False,
        log_config=None,
        log_level="info",
    )


def run(ready_file: Path | None = None, smoke_test: bool = False) -> None:
    data_dir = _configure_storage()
    _configure_media_tools()
    _configure_logging(data_dir)

    import uvicorn

    from app.main import app

    listener, port = _reserve_port()
    server = uvicorn.Server(_uvicorn_config(app, port))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/"
    if ready_file:
        ready_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = ready_file.with_suffix(".tmp")
        temporary.write_text(str(port), encoding="ascii")
        temporary.replace(ready_file)

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if server.started:
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("Local desktop server failed to start")

    if smoke_test:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
        return

    try:
        import webview

        webview.create_window(
            "Free Documentary Studio",
            url,
            width=1360,
            height=930,
            min_size=(920, 660),
            resizable=True,
        )
        webview.start(gui="edgechromium")
    except Exception as exc:  # noqa: BLE001 - desktop window fallback is intentional
        print(f"Desktop window unavailable ({exc}); opening the local app in your browser.")
        webbrowser.open(url)
        while thread.is_alive():
            time.sleep(0.5)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Free Documentary Studio desktop launcher")
    parser.add_argument("ready_file", nargs="?", type=Path)
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--check-tools", action="store_true")
    parser.add_argument("--no-console-test", action="store_true")
    args = parser.parse_args()
    if args.check_tools:
        data_dir = _configure_storage()
        _configure_media_tools()
        from app.config import settings

        report = {
            "ffmpeg": settings.ffmpeg_path,
            "ffprobe": settings.ffprobe_path,
            "ffmpeg_exists": Path(settings.ffmpeg_path).is_file(),
            "ffprobe_exists": Path(settings.ffprobe_path).is_file(),
        }
        (data_dir / "tool-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        if not report["ffmpeg_exists"] or not report["ffprobe_exists"]:
            raise RuntimeError("Embedded FFmpeg or ffprobe is missing")
        print(json.dumps(report, indent=2))
        return
    if args.smoke_test:
        data_dir = _configure_storage()
        _configure_media_tools()
        _configure_logging(data_dir)
        import uvicorn

        from app.main import app

        listener, port = _reserve_port()
        server = uvicorn.Server(_uvicorn_config(app, port))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if server.started:
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("Local desktop server failed to start")
        (data_dir / "smoke-test.json").write_text(
            json.dumps({"status": "ok", "port": port, "url": f"http://127.0.0.1:{port}/"}, indent=2),
            encoding="utf-8",
        )
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
        return
    if args.no_console_test:
        data_dir = _configure_storage()
        _configure_media_tools()
        _configure_logging(data_dir)
        sys.stdout = None
        sys.stderr = None
        import uvicorn

        from app.main import app

        listener, port = _reserve_port()
        server = uvicorn.Server(_uvicorn_config(app, port))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if server.started:
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("Local desktop server failed to start without console streams")
        (data_dir / "no-console-test.json").write_text(
            json.dumps({"status": "ok", "port": port, "stdout": None, "stderr": None}, indent=2),
            encoding="utf-8",
        )
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
        return
    run(args.ready_file, args.smoke_test)


if __name__ == "__main__":
    main()
