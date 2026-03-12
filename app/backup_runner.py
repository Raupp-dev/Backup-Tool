# backup_runner.py
import subprocess, os, threading
from datetime import datetime

LOG_FILE = os.getenv("LOG_FILE", "/var/log/backup-vps.log")
SCRIPT   = "/backup/backup-vps.sh"

_run_status: dict[str, dict] = {}
_lock = threading.Lock()  # protege o dicionário compartilhado

def get_status(name: str) -> dict:
    return _run_status.get(name, {"status": "idle", "output": "", "time": "—"})

def _run(name: str, config_path: str, env_path: str, debug: bool = False):
    with _lock:
        _run_status[name] = {
            "status": "running", "output": "Iniciando…",
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
    env = os.environ.copy()
    env["CONFIG_FILE"] = config_path
    env["LOG_FILE"]    = LOG_FILE
    env["DEBUG"]       = "true" if debug else "false"
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    env[k.strip()] = v.strip().strip('"')
    try:
        result = subprocess.run(
            ["bash", SCRIPT],
            capture_output=True, text=True, env=env, timeout=3600
        )
        status = "ok" if result.returncode == 0 else "error"
        output = (result.stdout + result.stderr)[-4000:]
    except subprocess.TimeoutExpired:
        status, output = "error", "Timeout após 1h"
    except Exception as e:
        status, output = "error", str(e)

    with _lock:
        _run_status[name] = {
            "status": status, "output": output,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

def run_job_async(name: str, config_path: str, env_path: str, debug=False):
    t = threading.Thread(target=_run, args=(name, config_path, env_path, debug), daemon=True)
    t.start()
