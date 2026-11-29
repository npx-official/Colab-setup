#!/usr/bin/env python3
"""Complete Colab setup: Ollama + Open WebUI + OpenCode + ngrok/cloudflared.

Run in a Colab cell:
    %run setup_environment.py

Actions (from a normal shell, or by calling the functions from a cell):
    python3 setup_environment.py install   # full setup (default)
    python3 setup_environment.py status    # health + URLs + GPU
    python3 setup_environment.py models    # list / pull models
    python3 setup_environment.py tunnel    # start selected tunnel only
    python3 setup_environment.py mount     # mount Google Drive only
    python3 setup_environment.py stop      # stop all background services

Environment variables (all optional; no secret is stored in this file):
    OLLAMA_MODEL      model to pull (default: llama3.2:1b; "none" skips)
    START_TUNNEL      "ngrok" or "cloudflared" (default: none = local only)
    NGROK_AUTHTOKEN   ngrok token, needed only for the ngrok tunnel
    PERSIST_DRIVE     "0" disables Google Drive persistence (default: "1")
    WEBUI_AUTH        "0" disables WebUI login, ONLY safe for local use
    WEBUI_PORT        default 8080
"""

import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
VENV = BASE / ".venv"
LOG_DIR = BASE / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

IN_COLAB = False
try:
    import google.colab  # noqa: F401
    IN_COLAB = True
except ImportError:
    pass

MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:1b").strip()
NGROK_TOKEN = os.getenv("NGROK_AUTHTOKEN", "").strip()
TUNNEL = os.getenv("START_TUNNEL", "").strip().lower()
PERSIST = os.getenv("PERSIST_DRIVE", "1").strip() != "0"
WEBUI_AUTH = os.getenv("WEBUI_AUTH", "1").strip() != "0"
WEBUI_PORT = int(os.getenv("WEBUI_PORT", "8080"))

OLLAMA_URL = "http://127.0.0.1:11434"
WEBUI_URL = f"http://127.0.0.1:{WEBUI_PORT}"
DRIVE_ROOT = Path("/content/drive/MyDrive/npx-colab")

SEP = "=" * 70


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def sh(cmd: str, desc: str, check: bool = True, tail: int = 10) -> bool:
    """Run a shell command, print a short tail of its output."""
    print(f"\n[+] {desc} ...", flush=True)
    proc = subprocess.run(
        cmd, shell=True, cwd=str(BASE), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    out = (proc.stdout or "").strip().splitlines()
    if out:
        print("\n".join(out[-tail:]), flush=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"[X] {desc} failed (exit {proc.returncode})")
    print(f"[OK] {desc}", flush=True)
    return proc.returncode == 0


def wait_http(url: str, name: str, attempts: int = 45) -> None:
    """Wait until an HTTP endpoint answers, without hammering it."""
    print(f"\n[+] waiting for {name} at {url} ...", flush=True)
    for i in range(attempts):
        if subprocess.run(
            ["curl", "-sf", "-m", "2", url],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ).returncode == 0:
            print(f"[OK] {name} is up", flush=True)
            return
        if i == attempts - 1:
            raise RuntimeError(f"[X] {name} did not become ready")
        time.sleep(1)


def start_bg(argv: list[str], name: str, env: dict | None = None) -> subprocess.Popen:
    """Start a detached process; record its PID and log file."""
    log_path = LOG_DIR / f"{name}.log"
    pid_path = LOG_DIR / f"{name}.pid"
    handle = log_path.open("wb")
    proc = subprocess.Popen(
        argv, cwd=str(BASE), env=env, stdout=handle, stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL, start_new_session=True,
    )
    pid_path.write_text(str(proc.pid))
    print(f"    pid={proc.pid} log={log_path}", flush=True)
    return proc


def alive(name: str) -> bool:
    """Check whether a recorded PID is still running."""
    pid_path = LOG_DIR / f"{name}.pid"
    if not pid_path.exists():
        return False
    try:
        pid = int(pid_path.read_text().strip())
        return subprocess.run(
            ["kill", "-0", str(pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ).returncode == 0
    except (ValueError, OSError):
        return False


def download(url: str, dest: str, desc: str, attempts: int = 3) -> None:
    """Download with a few retries; network in Colab can be flaky."""
    for i in range(attempts):
        if sh(f"curl -fsSL --retry 2 -o {dest} '{url}'", desc, check=False, tail=4):
            return
        if i == attempts - 1:
            raise RuntimeError(f"[X] download failed: {desc}")
        print(f"    retry {i + 1}/{attempts - 1} ...", flush=True)
        time.sleep(2)


def env_with(*pairs: tuple[str, str]) -> dict:
    env = os.environ.copy()
    for key, value in pairs:
        env[key] = value
    return env


# --------------------------------------------------------------------------- #
# Environment / persistence
# --------------------------------------------------------------------------- #
def show_gpu() -> None:
    print("\n[+] checking runtime ...", flush=True)
    print(f"    colab={IN_COLAB} python={sys.version.split()[0]}", flush=True)
    gpu = subprocess.run(
        ["bash", "-lc", "command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi --query-gpu=name,memory.total --format=csv,noheader"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    if gpu.returncode == 0 and gpu.stdout.strip():
        print(f"    gpu={gpu.stdout.strip()}", flush=True)
        print("    [i] Ollama will use the GPU automatically when CUDA is visible.", flush=True)
    else:
        print("    [i] no GPU detected — CPU inference only. Select T4 in Runtime.", flush=True)


def mount_drive() -> tuple[str, str]:
    """Return (OLLAMA_MODELS, WEBUI_DATA_DIR). Falls back to local paths."""
    models_dir = str(BASE / "ollama-models")
    data_dir = str(BASE / "webui-data")
    if not PERSIST:
        print("\n[i] PERSIST_DRIVE=0 — using local dirs (lost when VM resets).", flush=True)
        os.environ["OLLAMA_MODELS"] = models_dir
        return models_dir, data_dir
    if not IN_COLAB:
        print("\n[i] not in Colab — using local dirs.", flush=True)
        os.environ["OLLAMA_MODELS"] = models_dir
        return models_dir, data_dir
    try:
        from google.colab import drive  # type: ignore
        print("\n[+] mounting Google Drive ...", flush=True)
        drive.mount("/content/drive", force_remount=False)
        models_dir = str(DRIVE_ROOT / "ollama-models")
        data_dir = str(DRIVE_ROOT / "webui-data")
        Path(models_dir).mkdir(parents=True, exist_ok=True)
        Path(data_dir).mkdir(parents=True, exist_ok=True)
        os.environ["OLLAMA_MODELS"] = models_dir
        print(f"[OK] Drive mounted — models={models_dir} data={data_dir}", flush=True)
    except Exception as exc:
        print(f"\n[!] Drive mount failed ({exc}) — using local dirs.", flush=True)
        os.environ["OLLAMA_MODELS"] = models_dir
    return models_dir, data_dir


# --------------------------------------------------------------------------- #
# Install steps
# --------------------------------------------------------------------------- #
def install_system_deps() -> None:
    sh(
        "apt-get update -qq && apt-get install -y -qq "
        "psmisc zstd wget curl git ca-certificates gnupg "
        "jq fzf tmux htop unzip tree",
        "installing system dependencies and utilities", tail=8,
    )


def install_python_stack() -> None:
    sh(f"{sys.executable} -m pip install -q --upgrade uv", "installing uv")
    sh(f"uv venv --python 3.12 {VENV}", "creating Python 3.12 virtual environment")
    sh(f"uv pip install --python {VENV}/bin/python open-webui", "installing Open WebUI")


def install_ollama(models_dir: str) -> None:
    sh("curl -fsSL https://ollama.com/install.sh | sh", "installing Ollama")
    # Export it globally too, so `ollama pull` and `ollama list` use the same
    # persistent path as the daemon (otherwise they hit ~/.ollama/models).
    os.environ["OLLAMA_MODELS"] = models_dir
    start_bg(["ollama", "serve"], "ollama", env_with(("OLLAMA_MODELS", models_dir)))
    wait_http(f"{OLLAMA_URL}/api/version", "Ollama")


def pull_model() -> None:
    if MODEL.lower() in {"", "none", "skip"}:
        print("\n[i] model pull skipped — run `ollama pull <model>` when ready.", flush=True)
        return
    sh(f"ollama pull {MODEL}", f"pulling model {MODEL}", tail=10)


def install_open_webui(data_dir: str) -> None:
    env = env_with(
        ("OLLAMA_BASE_URL", OLLAMA_URL),
        ("DATA_DIR", data_dir),
        ("WEBUI_AUTH", "true" if WEBUI_AUTH else "false"),
    )
    start_bg(
        [str(VENV / "bin" / "open-webui"), "serve", "--host", "0.0.0.0", "--port", str(WEBUI_PORT)],
        "open-webui", env=env,
    )
    wait_http(f"{WEBUI_URL}/", "Open WebUI")
    if not WEBUI_AUTH:
        print("    [!] WEBUI_AUTH=0 — anyone reaching this port has full access.", flush=True)


def install_opencode() -> None:
    sh("curl -fsSL https://opencode.ai/install | bash", "installing OpenCode CLI", tail=10)
    bin_dir = str(Path.home() / ".opencode" / "bin")
    os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
    sh("command -v opencode >/dev/null && opencode --version", "verifying OpenCode CLI", tail=5)


def install_ngrok() -> None:
    download(
        "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz",
        "/tmp/ngrok.tgz", "downloading ngrok v3",
    )
    sh("tar -xzf /tmp/ngrok.tgz -C /usr/local/bin ngrok && rm -f /tmp/ngrok.tgz && ngrok --version",
       "installing ngrok v3", tail=5)


def install_cloudflared() -> None:
    download(
        "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
        "/usr/local/bin/cloudflared", "downloading cloudflared",
    )
    sh("chmod +x /usr/local/bin/cloudflared && cloudflared --version", "installing cloudflared", tail=5)


# --------------------------------------------------------------------------- #
# Tunnels (opt-in)
# --------------------------------------------------------------------------- #
def start_ngrok_tunnel(port: int = WEBUI_PORT) -> None:
    if not NGROK_TOKEN:
        print("\n[!] START_TUNNEL=ngrok but NGROK_AUTHTOKEN is not set — skipping.\n"
              '    Set it first: os.environ["NGROK_AUTHTOKEN"] = "<token>"', flush=True)
        return
    sh(f"ngrok config add-authtoken {NGROK_TOKEN}", "configuring ngrok", tail=4)
    start_bg(["ngrok", "http", str(port)], "ngrok")
    for _ in range(20):
        probe = subprocess.run(
            ["curl", "-sf", "-m", "2", "http://127.0.0.1:4040/api/tunnels"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        if probe.returncode == 0:
            print(f"\n[OK] ngrok tunnels API: {probe.stdout.strip()[:400]}", flush=True)
            break
        time.sleep(1)
    else:
        print("\n[!] ngrok started; see logs/ngrok.log for the public URL.", flush=True)


def start_cloudflared_tunnel(port: int = WEBUI_PORT) -> None:
    start_bg(
        ["cloudflared", "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
        "cloudflared",
    )
    print("\n[+] cloudflared quick tunnel starting — URL in logs/cloudflared.log", flush=True)
    log = LOG_DIR / "cloudflared.log"
    for _ in range(20):
        if log.exists():
            for line in log.read_text(errors="replace").splitlines():
                if "https://" in line and "trycloudflare.com" in line:
                    print(f"[OK] public URL: {line.strip()}", flush=True)
                    return
        time.sleep(1)


def maybe_start_tunnel() -> None:
    if TUNNEL == "ngrok":
        start_ngrok_tunnel()
    elif TUNNEL == "cloudflared":
        start_cloudflared_tunnel()
    elif TUNNEL:
        print(f"\n[!] Unknown START_TUNNEL={TUNNEL!r}; use 'ngrok' or 'cloudflared'.", flush=True)
    else:
        print("\n[i] START_TUNNEL not set — no public tunnel (services stay local).", flush=True)


# --------------------------------------------------------------------------- #
# Status / control
# --------------------------------------------------------------------------- #
def show_status() -> None:
    print("\n" + SEP)
    print("  Status")
    print(SEP)
    for name, url in [
        ("Ollama", f"{OLLAMA_URL}/api/version"),
        ("Open WebUI", f"{WEBUI_URL}/"),
    ]:
        state = "UP" if subprocess.run(
            ["curl", "-sf", "-m", "2", url],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ).returncode == 0 else "DOWN"
        print(f"  {name:12} {state:4} {url}")
    for name in ("ollama", "open-webui", "ngrok", "cloudflared"):
        print(f"  {name:12} {'RUNNING' if alive(name) else 'stopped'}")
    models = subprocess.run(["ollama", "list"], text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    if models.returncode == 0:
        print("\n  Models:")
        print("    " + (models.stdout.strip().replace("\n", "\n    ") or "(none)"))
    print(f"\n  Logs: {LOG_DIR}")
    print(f"  Persistence: {'Google Drive' if PERSIST and IN_COLAB else 'local'}")
    print(SEP)


def stop_all() -> None:
    print("\n[+] stopping background services ...", flush=True)
    for name in ("ngrok", "cloudflared", "open-webui", "ollama"):
        pid_path = LOG_DIR / f"{name}.pid"
        if pid_path.exists():
            try:
                subprocess.run(["kill", pid_path.read_text().strip()],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print(f"    stopped {name}", flush=True)
            except OSError:
                pass
            pid_path.unlink(missing_ok=True)
    print("[OK] done", flush=True)


def display_webui() -> None:
    """Call from a Colab cell to embed WebUI inline."""
    try:
        from IPython.display import IFrame, display  # type: ignore
        display(IFrame(WEBUI_URL, width="100%", height=720))
    except ImportError:
        print(f"Open WebUI: {WEBUI_URL}")


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
ACTIONS = {"install", "status", "models", "tunnel", "mount", "stop", "display"}


def main() -> None:
    action = "install"
    if len(sys.argv) > 1 and sys.argv[1] in ACTIONS:
        action = sys.argv[1]

    if action == "stop":
        stop_all()
        return
    if action == "status":
        show_status()
        return
    if action == "mount":
        mount_drive()
        return
    if action == "models":
        pull_model()
        show_status()
        return
    if action == "tunnel":
        maybe_start_tunnel()
        return
    if action == "display":
        display_webui()
        return

    # full install
    print(SEP)
    print("  Complete Colab setup — Ollama + Open WebUI + OpenCode + tunnels")
    print(SEP)
    show_gpu()
    models_dir, data_dir = mount_drive()
    install_system_deps()
    install_python_stack()
    install_ollama(models_dir)
    pull_model()
    install_open_webui(data_dir)
    install_opencode()
    install_ngrok()
    install_cloudflared()
    maybe_start_tunnel()
    show_status()

    print("\n" + SEP)
    print("  Setup complete")
    print(SEP)
    print(f"  Ollama       {OLLAMA_URL}")
    print(f"  Open WebUI   {WEBUI_URL}")
    print("  OpenCode     CLI in ~/.opencode/bin")
    print("  ngrok        /usr/local/bin/ngrok")
    print("  cloudflared  /usr/local/bin/cloudflared")
    print(f"  Logs         {LOG_DIR}")
    print("  Colab resets the VM — rerun this cell next session.")
    print(SEP)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[X] setup aborted: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
