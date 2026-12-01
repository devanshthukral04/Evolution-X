import os
from pathlib import Path
import signal
from socket import socket
from subprocess import CREATE_NEW_PROCESS_GROUP, Popen, TimeoutExpired, run
import sys
from threading import Thread

import uvicorn


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    frontend = root / "frontend"
    cli = frontend / "node_modules/next/dist/bin/next"
    if not cli.is_file():
        sys.exit("Run scripts/setup.ps1 once before starting the web console.")
    frontend_port = int(os.environ.get("EVOLUTIONX_FRONTEND_PORT", "3000"))
    backend_port = int(os.environ.get("EVOLUTIONX_BACKEND_PORT", "8000"))
    if frontend_port == backend_port or not all(1024 <= port <= 65535 for port in (frontend_port, backend_port)):
        sys.exit("Choose two distinct local ports between 1024 and 65535.")
    for port in (frontend_port, backend_port):
        with socket() as listener:
            try:
                listener.bind(("127.0.0.1", port))
            except OSError:
                sys.exit(f"EvolutionX requires local port {port}. Stop the process using it and retry.")
    backend = uvicorn.Server(uvicorn.Config(
        "backend.app.main:app", host="127.0.0.1", port=backend_port,
        ws="websockets-sansio", timeout_graceful_shutdown=4,
    ))
    site = Popen(
        ["node", str(cli), "dev", "--hostname", "127.0.0.1", "--port", str(frontend_port)],
        cwd=frontend,
        creationflags=CREATE_NEW_PROCESS_GROUP,
        env={
            **os.environ, "NEXT_TELEMETRY_DISABLED": "1",
            "NEXT_PUBLIC_EVOLUTIONX_API": f"http://127.0.0.1:{backend_port}",
            **({"EVOLUTIONX_NEXT_DIST": f".next/port-{frontend_port}"} if frontend_port != 3000 else {}),
        },
    )

    def watch_frontend() -> None:
        site.wait()
        backend.should_exit = True

    Thread(target=watch_frontend, daemon=True).start()
    print(f"EvolutionX web console: http://127.0.0.1:{frontend_port}", flush=True)
    if sys.stdin.isatty():
        from msvcrt import getwch

        def watch_console() -> None:
            while getwch() not in ("\r", "\n", "\x03"):
                pass
            backend.should_exit = True

        print("Press Enter or Ctrl+C to stop both local services.", flush=True)
        Thread(target=watch_console, daemon=True).start()
    try:
        backend.run()
    except KeyboardInterrupt:
        pass
    finally:
        if site.poll() is None:
            try:
                site.send_signal(signal.CTRL_BREAK_EVENT)
                site.wait(timeout=4)
            except (OSError, TimeoutExpired):
                # Next dev owns a child process. Stop that tree if the
                # terminal cannot deliver the console control event.
                if site.poll() is None:
                    run(["taskkill", "/PID", str(site.pid), "/T", "/F"], capture_output=True, check=False)
                    site.wait(timeout=5)
    return 0 if backend.started else 1


if __name__ == "__main__":
    raise SystemExit(main())
