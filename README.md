# Colab Setup — complete toolkit + local AI stack

Two scripts: a **universal toolkit installer** (`install_all_tools.py`) and a
focused **AI stack setup** (`setup_environment.py`). Both are Colab-aware.

## Universal installer (all tools)

Installs compilers, shell utilities, Python/Node/Go/Rust ecosystems, cloud CLIs
(AWS, gcloud, Azure, kubectl, Helm, Terraform, GitHub, Docker CLI), the AI stack
and both tunnel tools. Each step is isolated: a failure is recorded and the rest
keeps going.

```python
!git clone https://github.com/npx-official/Colab-setup.git
%cd Colab-setup
%run install_all_tools.py
```

```bash
python3 install_all_tools.py -h      # help (does not install anything)
python3 install_all_tools.py list    # categories and their switches
python3 install_all_tools.py check   # what is already available
```

It is built for **Colab** (root + internet). On a normal local user account the
apt steps are skipped automatically; Python packages go into `.tools-venv`
instead of the system Python, so PEP 668 "externally managed" errors do not
happen. A machine without DNS/internet cannot download anything.

Skip a category with an env var, e.g.:

```python
import os
os.environ["INSTALL_CLOUD"] = "0"    # skip AWS/gcloud/Azure/kubectl/...
os.environ["INSTALL_RUST"] = "0"
%run install_all_tools.py
```

Switches: `INSTALL_APT`, `INSTALL_PYTHON`, `INSTALL_NODE`, `INSTALL_GO`,
`INSTALL_RUST`, `INSTALL_CLOUD`, `INSTALL_AI`, `INSTALL_TUNNELS` (`0` = skip).

## AI stack setup (focused)

`setup_environment.py` prepares a Google Colab runtime for local AI tooling,
persists models/data on Google Drive, and can expose the UI through ngrok or
Cloudflare Tunnel.

## What it does

1. Detects the runtime and GPU (`nvidia-smi`).
2. Mounts Google Drive so Ollama models and Open WebUI data survive VM resets.
3. Installs system utilities: `psmisc`, `zstd`, `wget`, `curl`, `git`,
   `ca-certificates`, `gnupg`, `jq`, `fzf`, `tmux`, `htop`, `unzip`, `tree`.
4. Installs `uv` + Python 3.12 venv + Open WebUI.
5. Installs Ollama and starts `ollama serve` with persistent model storage.
6. Pulls a default model (`llama3.2:1b`).
7. Starts Open WebUI on `0.0.0.0:8080`, pointed at local Ollama.
8. Installs OpenCode **CLI** (not the desktop `.deb`) plus **ngrok v3** and **cloudflared**.
9. Prints a health/status summary. PIDs and logs go to `logs/`.

## Quick start in Colab

```python
!git clone https://github.com/npx-official/Colab-setup.git
%cd Colab-setup
%run setup_environment.py
```

Then open WebUI inline with:

```python
from setup_environment import display_webui
display_webui()
```

## Configuration (environment variables, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_MODEL` | `llama3.2:1b` | Model to pull. Use `none` to skip. |
| `START_TUNNEL` | empty | `ngrok` or `cloudflared`. Empty = local only. |
| `NGROK_AUTHTOKEN` | empty | Needed only for the ngrok tunnel. |
| `PERSIST_DRIVE` | `1` | `0` disables Google Drive persistence. |
| `WEBUI_AUTH` | `1` | `0` disables WebUI login — only safe locally. |
| `WEBUI_PORT` | `8080` | WebUI port. |

Example with a different model and a Cloudflare tunnel:

```python
import os
os.environ["OLLAMA_MODEL"] = "llama3.2"
os.environ["START_TUNNEL"] = "cloudflared"
%run setup_environment.py
```

## Tunnels (off by default)

A tunnel exposes Open WebUI to the internet. Nothing is exposed unless
`START_TUNNEL` is set. Keep `WEBUI_AUTH=1` whenever a tunnel is active.

- `cloudflared` — quick tunnel, no account/token; random `*.trycloudflare.com` URL in `logs/cloudflared.log`.
- `ngrok` — needs `NGROK_AUTHTOKEN`; public URL via `curl -s http://127.0.0.1:4040/api/tunnels`.

## Actions

Callable from a cell after `%run`, or from a shell:

```bash
python3 setup_environment.py status   # health, processes, models, URLs
python3 setup_environment.py models   # pull a model
python3 setup_environment.py tunnel   # start selected tunnel only
python3 setup_environment.py mount    # mount Google Drive only
python3 setup_environment.py display  # embed WebUI (Colab)
python3 setup_environment.py stop     # stop all background services
```

## Compliance with Colab's rules

These scripts are designed around the official **Google Colab FAQ** and
**Additional Terms of Service** (last modified 2026-08-13):

- https://research.google.com/colaboratory/faq.html
- https://research.google.com/colaboratory/tos_v6.html

Disallowed in **all** managed Colab runtimes: file hosting / media serving /
web services unrelated to interactive compute, torrents and P2P, connecting to
remote proxies, crypto mining, denial-of-service, password cracking, multiple
accounts to bypass limits, deepfakes, and containerization to evade anti-abuse.

Additionally disallowed in the **free of charge** tier (no positive compute
unit balance): remote control such as SSH shells or remote desktops, bypassing
the notebook UI to interact primarily via a web UI, chess training, and
distributed computing workers.

How this repo maps to those rules:

| Item in this repo | Status |
|---|---|
| apt, pip, Node, Go, Rust, cloud CLIs | allowed — interactive compute |
| `openssh-client` (client only, no `sshd`) | allowed |
| `docker-ce-cli` (no daemon, no containers) | allowed |
| `display_webui()` embedding WebUI in an iframe | **avoid on free tier** — web UI instead of notebook UI |
| ngrok / cloudflared tunnel | keep private + `WEBUI_AUTH=1`; a shared public URL becomes a web service |
| Tor, proxies, hashcat, john | not installed by this repo |

Recommendation: on the free tier, talk to Ollama from the notebook instead of
using the WebUI iframe:

```python
!curl -s http://127.0.0.1:11434/api/generate \
    -d '{"model":"llama3.2:1b","prompt":"hello"}'
```

Google does not publish exact resource limits: the free tier has a maximum VM
lifetime of about 12 hours, idle timeouts, fluctuating GPU availability, and
Google Drive mount quotas (avoid more than ~10,000 items in the Drive root).

## Files

- `install_all_tools.py` — universal toolkit installer (all categories)
- `setup_environment.py` — focused AI stack setup (Ollama, WebUI, OpenCode, tunnels)
- `logs/*.log` and `logs/*.pid` — created at runtime (git-ignored)

No tokens, passwords or flags are stored in this repository. Colab resets the
VM between sessions, but models and WebUI data are restored from Drive on the
next run.
