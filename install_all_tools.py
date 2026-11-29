#!/usr/bin/env python3
"""Universal Colab toolkit installer.

Installs the tools most people need in a Google Colab runtime, grouped by
category. One failing tool never aborts the rest: every step is recorded and a
summary is printed at the end.

Usage in Colab:
    !git clone https://github.com/npx-official/Colab-setup.git
    %cd Colab-setup
    %run install_all_tools.py

Actions (shell):
    python3 install_all_tools.py install   # default: install everything enabled
    python3 install_all_tools.py check     # verify what is available
    python3 install_all_tools.py list      # list configured categories

Category switches (env vars, 1 = install, 0 = skip):
    INSTALL_APT, INSTALL_PYTHON, INSTALL_NODE, INSTALL_GO, INSTALL_RUST,
    INSTALL_CLOUD, INSTALL_AI, INSTALL_TUNNELS

No tokens, passwords or flags are stored in this file.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
LOG_DIR = BASE / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
# Separate venv for the generic tools, so it does not clash with the AI
# stack's .venv used by setup_environment.py.
TOOLS_VENV = BASE / ".tools-venv"
PY = TOOLS_VENV / "bin" / "python"
PIP = TOOLS_VENV / "bin" / "pip"
os.environ["PATH"] = str(TOOLS_VENV / "bin") + os.pathsep + os.environ.get("PATH", "")
SEP = "=" * 74

RESULTS: list[tuple[str, bool, str]] = []


def flag(name: str, default: int = 1) -> bool:
    return os.getenv(name, str(default)).strip() != "0"


CATEGORIES = {
    "apt": flag("INSTALL_APT"),
    "python": flag("INSTALL_PYTHON"),
    "node": flag("INSTALL_NODE"),
    "go": flag("INSTALL_GO"),
    "rust": flag("INSTALL_RUST"),
    "cloud": flag("INSTALL_CLOUD"),
    "ai": flag("INSTALL_AI"),
    "tunnels": flag("INSTALL_TUNNELS"),
}

HELP = """Universal Colab toolkit installer

Usage:
    python3 install_all_tools.py install   full install (default)
    python3 install_all_tools.py check     report available tools
    python3 install_all_tools.py list      show categories and switches
    python3 install_all_tools.py -h        this help

Designed for Google Colab (root + internet). Running locally as a normal user
will skip apt automatically. Python packages go into .tools-venv, so PEP 668
does not block them.

Skip categories with env vars, e.g.:
    INSTALL_CLOUD=0 INSTALL_RUST=0 python3 install_all_tools.py
"""


def print_help() -> None:
    print(HELP)


# --------------------------------------------------------------------------- #
# Core helpers
# --------------------------------------------------------------------------- #
def run(cmd: str, desc: str, tail: int = 6) -> None:
    """Run a shell command; raise on failure so `attempt` can record it."""
    print(f"  [+] {desc}", flush=True)
    # pipefail: otherwise `curl ... | sh` reports success even when curl fails.
    proc = subprocess.run(
        ["bash", "-o", "pipefail", "-c", cmd], cwd=str(BASE), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    out = (proc.stdout or "").strip().splitlines()
    if out:
        print("\n".join("      " + line for line in out[-tail:]), flush=True)
    if proc.returncode != 0:
        raise RuntimeError(f"exit {proc.returncode}")
    print(f"  [OK] {desc}", flush=True)


def attempt(name: str, fn) -> None:
    """Run one installer step and record the outcome without aborting."""
    print(f"\n>>> {name}", flush=True)
    started = time.time()
    try:
        fn()
        RESULTS.append((name, True, f"{time.time() - started:.1f}s"))
    except Exception as exc:
        msg = str(exc).replace("\n", " ")[:140]
        RESULTS.append((name, False, msg))
        print(f"  [FAILED] {name}: {msg}", flush=True)


def have(cmd: str) -> bool:
    return subprocess.run(
        ["bash", "-lc", f"command -v {cmd} >/dev/null 2>&1"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def download(url: str, dest: str, desc: str, attempts: int = 2) -> None:
    for i in range(attempts):
        proc = subprocess.run(
            ["curl", "-fsSL", "--connect-timeout", "10", "--max-time", "90",
             "-o", dest, url],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if proc.returncode == 0:
            print(f"      downloaded {desc}", flush=True)
            return
        if i == attempts - 1:
            raise RuntimeError(f"download failed: {desc}")
        time.sleep(2)


# --------------------------------------------------------------------------- #
# 1. APT / system utilities
# --------------------------------------------------------------------------- #
def apt_core() -> None:
    run(
        "apt-get update -qq && apt-get install -y -qq "
        "build-essential cmake ninja-build pkg-config make clang llvm "
        "python3-dev python3-pip python3-venv "
        "libffi-dev libssl-dev libbz2-dev libreadline-dev libsqlite3-dev "
        "liblzma-dev zlib1g-dev",
        "compilers, build tools and dev headers",
    )


def apt_shell() -> None:
    run(
        "apt-get install -y -qq "
        "ca-certificates gnupg lsb-release apt-transport-https "
        "software-properties-common bash-completion "
        "jq fzf tmux htop tree bat ripgrep fd-find pv moreutils "
        "screen vim nano ncdu glances watch",
        "shell utilities",
    )


def apt_archive_net() -> None:
    run(
        "apt-get install -y -qq "
        "curl wget git rsync unzip zip p7zip-full tar gzip zstd xz-utils pigz lz4 "
        "net-tools iproute2 dnsutils iputils-ping traceroute lsof "
        "psmisc procps openssh-client socat",
        "archive, network and process tools",
    )


def apt_media_db() -> None:
    run(
        "apt-get install -y -qq "
        "ffmpeg imagemagick poppler-utils pandoc graphviz "
        "sqlite3 postgresql-client redis-tools",
        "media and database clients",
    )


# --------------------------------------------------------------------------- #
# 2. Python ecosystem
# --------------------------------------------------------------------------- #
def python_packagers() -> None:
    # Use a dedicated venv: PEP 668 blocks writing into the system Python on
    # Debian/Kali, and Colab's Python is also managed. The venv works on both.
    run(f"{sys.executable} -m venv {TOOLS_VENV} && "
        f"{PIP} install -q --upgrade pip setuptools wheel uv pipx poetry",
        "creating tools venv + pip, uv, pipx, poetry")


def python_everyday() -> None:
    run(
        f"{PY} -m pip install -q "
        "requests httpx aiohttp beautifulsoup4 lxml pyyaml python-dotenv "
        "tqdm rich typer click tenacity loguru yq",
        "HTTP, parsing and CLI libraries",
    )


def python_data() -> None:
    run(
        f"{PY} -m pip install -q "
        "numpy pandas polars duckdb scipy scikit-learn statsmodels "
        "matplotlib seaborn plotly pillow opencv-python-headless",
        "data and plotting libraries",
    )


def python_notebooks() -> None:
    run(
        f"{PY} -m pip install -q "
        "jupyterlab ipykernel nbconvert nbformat papermill jupyterhub",
        "Jupyter tooling",
    )


def python_ml() -> None:
    run(
        f"{PY} -m pip install -q "
        "transformers datasets huggingface_hub accelerate sentencepiece "
        "tokenizers safetensors librosa soundfile",
        "Hugging Face and audio libraries",
    )


def python_security_dev() -> None:
    run(
        f"{PY} -m pip install -q "
        "cryptography pyjwt paramiko pycryptodome sqlparse "
        "fastapi uvicorn pydantic sqlalchemy alembic",
        "crypto, SSH and API libraries",
    )


# --------------------------------------------------------------------------- #
# 3. Node.js
# --------------------------------------------------------------------------- #
def node_toolchain() -> None:
    run("curl -fsSL https://deb.nodesource.com/setup_22.x | bash - "
        "&& apt-get install -y -qq nodejs", "Node.js 22 + npm")
    run("npm install -g --silent typescript ts-node pm2 http-server "
        "localtunnel yarn pnpm nodemon prettier eslint serve",
        "global npm tools")


# --------------------------------------------------------------------------- #
# 4. Go
# --------------------------------------------------------------------------- #
def go_toolchain() -> None:
    proc = subprocess.run(
        ["curl", "-fsSL", "https://go.dev/dl/?mode=json"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        raise RuntimeError("could not query go.dev releases")
    import json
    version = json.loads(proc.stdout)[0]["version"]
    download(f"https://go.dev/dl/{version}.linux-amd64.tar.gz", "/tmp/go.tar.gz", "Go")
    run("rm -rf /usr/local/go && tar -C /usr/local -xzf /tmp/go.tar.gz "
        "&& rm -f /tmp/go.tar.gz", f"installing {version}")
    Path("/etc/profile.d/go.sh").write_text(
        "export PATH=$PATH:/usr/local/go/bin:$HOME/go/bin\n"
    )
    os.environ["PATH"] += ":/usr/local/go/bin:" + str(Path.home() / "go" / "bin")
    run("/usr/local/go/bin/go version", "verifying Go")


# --------------------------------------------------------------------------- #
# 5. Rust
# --------------------------------------------------------------------------- #
def rust_toolchain() -> None:
    run("curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal "
        "--default-toolchain stable", "Rust (rustup, minimal profile)")
    cargo_bin = Path.home() / ".cargo" / "bin"
    os.environ["PATH"] = str(cargo_bin) + os.pathsep + os.environ.get("PATH", "")
    run(f"{cargo_bin / 'rustc'} --version && {cargo_bin / 'cargo'} --version",
        "verifying Rust")


# --------------------------------------------------------------------------- #
# 6. Cloud / infra CLIs
# --------------------------------------------------------------------------- #
def aws_cli() -> None:
    download("https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip",
             "/tmp/awscliv2.zip", "AWS CLI v2")
    run("unzip -q -o /tmp/awscliv2.zip -d /tmp/awscli-install && "
        "/tmp/awscli-install/aws/install --update && rm -rf /tmp/awscliv2.zip /tmp/awscli-install",
        "installing AWS CLI v2")


def kubectl_cli() -> None:
    proc = subprocess.run(
        ["curl", "-fsSL", "https://dl.k8s.io/release/stable.txt"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        raise RuntimeError("could not read stable kubectl version")
    version = proc.stdout.strip()
    download(f"https://dl.k8s.io/release/{version}/bin/linux/amd64/kubectl",
             "/usr/local/bin/kubectl", "kubectl")
    run("chmod +x /usr/local/bin/kubectl && kubectl version --client",
        "verifying kubectl")


def helm_cli() -> None:
    run("curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash",
        "Helm 3")


def gh_cli() -> None:
    run("mkdir -p /etc/apt/keyrings && "
        "curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg "
        "-o /etc/apt/keyrings/githubcli-archive-keyring.gpg && "
        'echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" '
        "> /etc/apt/sources.list.d/github-cli.list && "
        "apt-get update -qq && apt-get install -y -qq gh", "GitHub CLI")


def gcloud_cli() -> None:
    run("mkdir -p /etc/apt/keyrings && "
        "curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg "
        "| gpg --dearmor -o /etc/apt/keyrings/cloud.google.gpg && "
        'echo "deb [signed-by=/etc/apt/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" '
        "> /etc/apt/sources.list.d/google-cloud-sdk.list && "
        "apt-get update -qq && apt-get install -y -qq google-cloud-cli", "Google Cloud CLI")


def azure_cli() -> None:
    run("curl -fsSL https://aka.ms/InstallAzureCLIDeb | bash", "Azure CLI")


def terraform_cli() -> None:
    run("curl -fsSL https://apt.releases.hashicorp.com/gpg "
        "| gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg && "
        'echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" '
        "> /etc/apt/sources.list.d/hashicorp.list && "
        "apt-get update -qq && apt-get install -y -qq terraform", "Terraform")


def docker_cli() -> None:
    run("install -m 0755 -d /etc/apt/keyrings && "
        "curl -fsSL https://download.docker.com/linux/ubuntu/gpg "
        "-o /etc/apt/keyrings/docker.asc && "
        'echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" '
        "> /etc/apt/sources.list.d/docker.list && "
        "apt-get update -qq && apt-get install -y -qq docker-ce-cli", "Docker CLI")


# --------------------------------------------------------------------------- #
# 7. AI stack (delegates to setup_environment.py)
# --------------------------------------------------------------------------- #
def ai_stack() -> None:
    try:
        import setup_environment as setup  # type: ignore
    except ImportError as exc:
        raise RuntimeError("setup_environment.py not found next to this script") from exc
    models_dir, data_dir = setup.mount_drive()
    setup.install_ollama(models_dir)
    setup.pull_model()
    setup.install_open_webui(data_dir)
    setup.install_opencode()


# --------------------------------------------------------------------------- #
# 8. Tunnels (delegates to setup_environment.py)
# --------------------------------------------------------------------------- #
def tunnels() -> None:
    try:
        import setup_environment as setup  # type: ignore
    except ImportError as exc:
        raise RuntimeError("setup_environment.py not found next to this script") from exc
    setup.install_ngrok()
    setup.install_cloudflared()


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def install_all() -> None:
    print(SEP)
    print("  Universal Colab toolkit installer")
    print(SEP)
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        print("  [!] not root — apt steps will be skipped (Colab runs as root).", flush=True)
        if CATEGORIES["apt"] and os.getenv("FORCE_APT", "0") == "0":
            CATEGORIES["apt"] = False
    for name, enabled in CATEGORIES.items():
        print(f"  {name:10} {'ON' if enabled else 'off'}")

    if CATEGORIES["apt"]:
        attempt("apt: compilers + dev headers", apt_core)
        attempt("apt: shell utilities", apt_shell)
        attempt("apt: archive + network", apt_archive_net)
        attempt("apt: media + db clients", apt_media_db)
    if CATEGORIES["python"]:
        attempt("python: packagers", python_packagers)
        attempt("python: everyday libs", python_everyday)
        attempt("python: data + plotting", python_data)
        attempt("python: notebooks", python_notebooks)
        attempt("python: ML + audio", python_ml)
        attempt("python: crypto + API", python_security_dev)
    if CATEGORIES["node"]:
        attempt("node: toolchain + globals", node_toolchain)
    if CATEGORIES["go"]:
        attempt("go: toolchain", go_toolchain)
    if CATEGORIES["rust"]:
        attempt("rust: toolchain", rust_toolchain)
    if CATEGORIES["cloud"]:
        attempt("cloud: AWS CLI", aws_cli)
        attempt("cloud: kubectl", kubectl_cli)
        attempt("cloud: Helm", helm_cli)
        attempt("cloud: GitHub CLI", gh_cli)
        attempt("cloud: Google Cloud CLI", gcloud_cli)
        attempt("cloud: Azure CLI", azure_cli)
        attempt("cloud: Terraform", terraform_cli)
        attempt("cloud: Docker CLI", docker_cli)
    if CATEGORIES["ai"]:
        attempt("ai: Ollama + WebUI + OpenCode", ai_stack)
    if CATEGORIES["tunnels"]:
        attempt("tunnels: ngrok + cloudflared", tunnels)

    summary()


CHECK_TOOLS = [
    "git", "curl", "jq", "fzf", "tmux", "htop", "rg", "bat", "tree",
    "node", "npm", "go", "rustc", "cargo", "uv", "pipx", "poetry",
    "aws", "kubectl", "helm", "gh", "gcloud", "az", "terraform", "docker",
    "ollama", "open-webui", "opencode", "ngrok", "cloudflared",
    "ffmpeg", "sqlite3", "psql", "redis-cli", "jupyter",
]


def check() -> None:
    print(SEP)
    print("  Available tools")
    print(SEP)
    ok = 0
    for tool in CHECK_TOOLS:
        state = "OK     " if have(tool) else "MISSING"
        if have(tool):
            ok += 1
        print(f"  {tool:14} {state}")
    print(SEP)
    print(f"  {ok}/{len(CHECK_TOOLS)} available")
    print(SEP)


def list_categories() -> None:
    print(SEP)
    print("  Categories")
    print(SEP)
    for name, enabled in CATEGORIES.items():
        var = f"INSTALL_{name.upper()}"
        print(f"  {name:10} {'ON' if enabled else 'off':3}  ({var}=0 to skip)")
    print(SEP)


def summary() -> None:
    good = [r for r in RESULTS if r[1]]
    bad = [r for r in RESULTS if not r[1]]
    print("\n" + SEP)
    print(f"  Summary: {len(good)} OK / {len(bad)} failed / {len(RESULTS)} total")
    print(SEP)
    for name, ok, detail in RESULTS:
        print(f"  [{'OK' if ok else 'FAIL'}] {name:38} {detail}")
    if bad:
        print("\n  Failed steps can be retried individually by re-running with")
        print("  the relevant INSTALL_* category enabled.")
    print(f"\n  Logs: {LOG_DIR}")
    print(SEP)


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg in {"-h", "--help", "help"}:
        print_help()
        return
    action = arg if arg in {"install", "check", "list"} else "install"
    if action == "check":
        check()
    elif action == "list":
        list_categories()
    else:
        install_all()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[X] aborted: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
