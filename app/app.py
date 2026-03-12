# app.py
from flask import (Flask, render_template, request, redirect,
                   url_for, flash, Response, jsonify, send_file)
import json, os, subprocess, threading, tempfile, logging
from datetime import datetime
from dotenv import dotenv_values
from logging.handlers import RotatingFileHandler

import backup_runner
import scheduler as sched

app = Flask(__name__)

# ── Paths ─────────────────────────────────────────────────────────────
CONFIG_PATH = os.getenv("CONFIG_PATH", "/config/config.json")
ENV_PATH    = os.getenv("ENV_PATH",    "/config/.env")
LOG_FILE    = os.getenv("LOG_FILE",    "/logs/backup-vps.log")
RCLONE_CONF = os.getenv("RCLONE_CONF", "/config/rclone.conf")
SCRIPT_PATH = os.getenv("SCRIPT_PATH", "/backup/backup-vps.sh")

# ── Secret key estável (não muda a cada restart) ──────────────────────
# Gera uma vez e persiste no .env; evita logout forçado nos deploys
def _get_or_create_secret_key() -> str:
    env = dotenv_values(ENV_PATH) if os.path.exists(ENV_PATH) else {}
    if env.get("SECRET_KEY"):
        return env["SECRET_KEY"]
    key = os.urandom(32).hex()
    with open(ENV_PATH, "a") as f:
        f.write(f'\nSECRET_KEY="{key}"\n')
    return key

# ── Bootstrap dirs/files ──────────────────────────────────────────────
def ensure_dirs():
    for path in [CONFIG_PATH, ENV_PATH, LOG_FILE, RCLONE_CONF]:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "w") as f:
            json.dump({"jobs": []}, f, indent=2)
    for path in [ENV_PATH, LOG_FILE, RCLONE_CONF]:
        if not os.path.exists(path):
            open(path, "w").close()

ensure_dirs()
app.secret_key = _get_or_create_secret_key()

# ── Logger com rotação ────────────────────────────────────────────────
gui_logger = logging.getLogger("backup-vps-gui")
gui_logger.setLevel(logging.DEBUG)
if not gui_logger.handlers:
    _handler = RotatingFileHandler(LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3)
    _handler.setFormatter(logging.Formatter(
        "%(asctime)s [GUI] %(levelname)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))
    gui_logger.addHandler(_handler)

sched.start()

# ════════════════════════════════════════════════════════════════════
# HELPERS — Config / Env
# ════════════════════════════════════════════════════════════════════

def load_config() -> dict:
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f) or {"jobs": []}
    except Exception as e:
        gui_logger.error(f"Erro ao carregar config: {e}")
        return {"jobs": []}

def save_config(cfg: dict):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

def load_env() -> dict:
    try:
        return dotenv_values(ENV_PATH)
    except Exception:
        return {}

def save_env(env: dict):
    with open(ENV_PATH, "w") as f:
        for k, v in env.items():
            f.write(f'{k}="{v}"\n')

# ════════════════════════════════════════════════════════════════════
# HELPERS — Jobs
# ════════════════════════════════════════════════════════════════════

def _form_to_job(form) -> dict:
    mode = form.get("mode", "incremental")
    defaults = {"full": 30, "incremental": 7, "diferencial": 14}

    # Campo único — retention_days vem diretamente do form
    try:
        retention_days = int(form.get("retention_days") or defaults.get(mode, 7))
    except (ValueError, TypeError):
        retention_days = defaults.get(mode, 7)

    return {
        "name":          form.get("name", "").strip(),
        "source":        form.get("source", "").strip(),
        "remote":        form.get("remote", "").strip(),
        "mode":          mode,
        "excludes_file": form.get("excludes_file", "").strip(),
        "schedule":      form.get("schedule", "0 2 * * *").strip(),
        "retention": {
            "days": retention_days,
            "mode": mode,
        },
    }


def get_status(name: str) -> dict:
    return backup_runner.get_status(name)

def run_job_async(name: str, debug: bool = False):
    backup_runner.run_job_async(name, CONFIG_PATH, ENV_PATH, debug)

# ════════════════════════════════════════════════════════════════════
# HELPERS — Remotes
# ════════════════════════════════════════════════════════════════════

def list_remotes() -> list[str]:
    try:
        r = subprocess.run(
            ["rclone", "listremotes", "--config", RCLONE_CONF],
            capture_output=True, text=True, timeout=10
        )
        return [x.strip().rstrip(":") for x in r.stdout.splitlines() if x.strip()]
    except Exception as e:
        gui_logger.error(f"Erro ao listar remotes: {e}")
        return []

def test_remote_connection(name: str) -> tuple[bool, str]:
    try:
        r = subprocess.run(
            ["rclone", "lsf", f"{name}:", "--config", RCLONE_CONF, "--max-depth", "1"],
            capture_output=True, text=True, timeout=15
        )
        ok  = r.returncode == 0
        out = (r.stdout + r.stderr).strip()
        level = "info" if ok else "error"
        getattr(gui_logger, level)(f"Teste remote '{name}': {'OK' if ok else 'FALHOU — ' + out}")
        return ok, out
    except subprocess.TimeoutExpired:
        gui_logger.error(f"Teste remote '{name}': TIMEOUT")
        return False, "Timeout — servidor não respondeu em 15s"
    except Exception as e:
        gui_logger.error(f"Teste remote '{name}': EXCEÇÃO — {e}")
        return False, str(e)

def _build_rclone_cmd(base: list, provider_type: str, form, conf_path: str) -> list | None:
    """Monta o comando rclone config create para cada provider. Retorna None se desconhecido."""
    p = provider_type
    if p in ("aws_s3", "cloudflare_r2", "wasabi", "digitalocean", "minio"):
        pmap = {
            "aws_s3": "AWS", "cloudflare_r2": "Cloudflare",
            "wasabi": "Wasabi", "digitalocean": "DigitalOcean", "minio": "Minio"
        }
        cmd = base + ["s3",
            f"provider={pmap[p]}",
            f"access_key_id={form.get('access_key', '')}",
            f"secret_access_key={form.get('secret_key', '')}",
        ]
        if p == "cloudflare_r2":
            cmd += [f"endpoint=https://{form.get('account_id', '')}.r2.cloudflarestorage.com", "region=auto"]
        elif p == "minio":
            cmd += [f"endpoint={form.get('endpoint', '')}", "region=us-east-1"]
        elif p == "digitalocean":
            reg = form.get("region", "nyc3")
            cmd += [f"endpoint={reg}.digitaloceanspaces.com", f"region={reg}"]
        else:
            cmd += [f"region={form.get('region', 'us-east-1')}"]
        return cmd

    if p == "backblaze_b2":
        return base + ["b2",
            f"account={form.get('account_id', '')}",
            f"key={form.get('secret_key', '')}",
        ]

    if p == "google_gcs":
        return base + ["google cloud storage",
            f"project_number={form.get('project_number', '')}",
            f"service_account_file={form.get('service_account_file', '')}",
        ]

    if p in ("sftp", "smb", "ftp"):
        default_port = {"sftp": "22", "smb": "445", "ftp": "21"}
        default_user = {"sftp": "root", "smb": "guest", "ftp": "anonymous"}
        cmd = base + [p,
            f"host={form.get('host', '')}",
            f"user={form.get('user', default_user[p])}",
            f"port={form.get('port', default_port[p])}",
        ]
        if p == "smb":
            cmd += [f"domain={form.get('domain', 'WORKGROUP')}"]
        if p == "sftp" and form.get("key_file"):
            cmd += [f"key_file={form.get('key_file')}"]
        if form.get("password"):
            enc = subprocess.run(
                ["rclone", "obscure", form.get("password")],
                capture_output=True, text=True
            ).stdout.strip()
            cmd += [f"pass={enc}"]
        return cmd

    return None

def create_remote_to(name: str, provider_type: str, form, conf_path: str) -> dict:
    base = ["rclone", "config", "create", name, "--config", conf_path, "--non-interactive"]
    gui_logger.info(f"Criando remote '{name}' (tipo: {provider_type})")
    try:
        cmd = _build_rclone_cmd(base, provider_type, form, conf_path)
        if cmd is None:
            return {"ok": False, "error": f"Provider desconhecido: {provider_type}"}
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            gui_logger.info(f"Remote '{name}' criado com sucesso")
            return {"ok": True}
        gui_logger.error(f"Remote '{name}' falhou: {result.stderr}")
        return {"ok": False, "error": result.stderr or result.stdout}
    except Exception as e:
        gui_logger.error(f"Remote '{name}' exceção: {e}")
        return {"ok": False, "error": str(e)}

def create_remote(name: str, provider_type: str, form) -> dict:
    return create_remote_to(name, provider_type, form, RCLONE_CONF)

# ════════════════════════════════════════════════════════════════════
# ROUTES — Dashboard
# ════════════════════════════════════════════════════════════════════

@app.route("/")
def dashboard():
    cfg      = load_config()
    jobs     = cfg.get("jobs", [])
    remotes  = list_remotes()
    statuses = {j.get("name", ""): get_status(j.get("name", "")) for j in jobs}
    env      = load_env()
    return render_template("dashboard.html",
        jobs=jobs, statuses=statuses,
        remotes=remotes,
        remote_count=len(remotes),
        job_count=len(jobs),
        jobs_ok=sum(1 for s in statuses.values() if s["status"] == "ok"),
        jobs_err=sum(1 for s in statuses.values() if s["status"] == "error"),
        has_remotes=len(remotes) > 0,
        has_jobs=len(jobs) > 0,
        has_notifications=bool(env.get("TELEGRAM_TOKEN") or env.get("DISCORD_WEBHOOK")),
        has_running=any(s["status"] == "running" for s in statuses.values()),
    )

# ════════════════════════════════════════════════════════════════════
# ROUTES — Jobs
# ════════════════════════════════════════════════════════════════════

@app.route("/jobs")
def jobs_list():
    cfg      = load_config()
    jobs     = cfg.get("jobs", [])
    statuses = {j.get("name", ""): get_status(j.get("name", "")) for j in jobs}
    return render_template("jobs.html", jobs=jobs, statuses=statuses)

@app.route("/jobs/new", methods=["GET", "POST"])
def job_new():
    if request.method == "POST":
        cfg = load_config()
        job = _form_to_job(request.form)
        if not job["name"]:
            flash("Nome do job é obrigatório.", "danger")
            return render_template("job_form.html", job=None, remotes=list_remotes())
        if any(j["name"] == job["name"] for j in cfg["jobs"]):
            flash(f"Já existe um job com o nome '{job['name']}'.", "danger")
            return render_template("job_form.html", job=None, remotes=list_remotes())
        cfg["jobs"].append(job)
        save_config(cfg)
        sched.reload_jobs()
        gui_logger.info(f"Job '{job['name']}' criado")
        flash(f"Job '{job['name']}' criado!", "success")
        return redirect(url_for("jobs_list"))
    return render_template("job_form.html", job=None, remotes=list_remotes())

@app.route("/jobs/<name>/edit", methods=["GET", "POST"])
def job_edit(name):
    cfg = load_config()
    job = next((j for j in cfg["jobs"] if j.get("name") == name), None)
    if not job:
        flash("Job não encontrado.", "danger")
        return redirect(url_for("jobs_list"))
    if request.method == "POST":
        updated = _form_to_job(request.form)
        cfg["jobs"][cfg["jobs"].index(job)] = updated
        save_config(cfg)
        sched.reload_jobs()
        gui_logger.info(f"Job '{name}' atualizado")
        flash("Job atualizado!", "success")
        return redirect(url_for("jobs_list"))
    return render_template("job_form.html", job=job, remotes=list_remotes())

@app.route("/jobs/<name>/delete", methods=["POST"])
def job_delete(name):
    cfg = load_config()
    cfg["jobs"] = [j for j in cfg["jobs"] if j.get("name") != name]
    save_config(cfg)
    sched.reload_jobs()
    gui_logger.info(f"Job '{name}' removido")
    flash(f"Job '{name}' removido.", "warning")
    return redirect(url_for("jobs_list"))

@app.route("/jobs/<name>/run", methods=["POST"])
def job_run(name):
    run_job_async(name, debug=False)
    flash(f"Job '{name}' iniciado!", "info")
    return redirect(url_for("jobs_list"))

@app.route("/jobs/<name>/test", methods=["POST"])
def job_test(name):
    run_job_async(name, debug=True)
    flash(f"Dry-run para '{name}' iniciado!", "info")
    return redirect(url_for("jobs_list"))

@app.route("/jobs/<name>/status")
def job_status(name):
    return jsonify(get_status(name))

@app.route("/jobs/run-bulk", methods=["POST"])
def jobs_run_bulk():
    selected = request.form.getlist("selected_jobs")
    if not selected:
        flash("Nenhum job selecionado.", "warning")
        return redirect(url_for("jobs_list"))
    for name in selected:
        run_job_async(name, debug=False)
        gui_logger.info(f"Job '{name}' iniciado em massa")
    flash(f"{len(selected)} job(s) iniciado(s)!", "success")
    return redirect(url_for("jobs_list"))

# ════════════════════════════════════════════════════════════════════
# ROUTES — Remotes
# ════════════════════════════════════════════════════════════════════

@app.route("/remotes")
def remotes_list():
    return render_template("remotes.html", remotes=list_remotes())

@app.route("/remotes/new", methods=["GET", "POST"])
def remote_new():
    if request.method == "POST":
        name  = request.form.get("remote_name", "").strip().replace(" ", "_")
        ptype = request.form.get("provider_type", "")
        res   = create_remote(name, ptype, request.form)
        flash(f"Remote '{name}' configurado!" if res["ok"] else f"Erro: {res['error']}",
              "success" if res["ok"] else "danger")
        return redirect(url_for("remotes_list"))
    return render_template("remote_form.html", editing=None, current={})

@app.route("/remotes/<name>/edit", methods=["GET", "POST"])
def remote_edit(name):
    current = {}
    try:
        r = subprocess.run(
            ["rclone", "config", "show", name, "--config", RCLONE_CONF],
            capture_output=True, text=True, timeout=10
        )
        for line in r.stdout.splitlines():
            if "=" in line:
                k, _, v = line.partition("=")
                current[k.strip()] = v.strip()
    except Exception:
        pass

    if request.method == "POST":
        subprocess.run(
            ["rclone", "config", "delete", name, "--config", RCLONE_CONF],
            capture_output=True, timeout=10
        )
        new_name = request.form.get("remote_name", name).strip().replace(" ", "_")
        ptype    = request.form.get("provider_type", current.get("type", "s3"))
        res      = create_remote(new_name, ptype, request.form)
        flash(f"Remote '{new_name}' atualizado!" if res["ok"] else f"Erro: {res['error']}",
              "success" if res["ok"] else "danger")
        return redirect(url_for("remotes_list"))

    return render_template("remote_form.html", editing=name, current=current)

@app.route("/remotes/<name>/delete", methods=["POST"])
def remote_delete(name):
    subprocess.run(
        ["rclone", "config", "delete", name, "--config", RCLONE_CONF],
        capture_output=True, timeout=10
    )
    gui_logger.info(f"Remote '{name}' removido")
    flash(f"Remote '{name}' removido.", "warning")
    return redirect(url_for("remotes_list"))

@app.route("/remotes/<name>/test")
def remote_test(name):
    ok, out = test_remote_connection(name)
    return jsonify({"ok": ok, "output": out})

@app.route("/remotes/test-all")
def remotes_test_all():
    remotes = list_remotes()
    results, threads = {}, []

    def _test(r):
        ok, out = test_remote_connection(r)
        results[r] = {"ok": ok, "output": out}

    for r in remotes:
        t = threading.Thread(target=_test, args=(r,), daemon=True)
        threads.append(t)
        t.start()
    for t in threads:
        t.join(timeout=15)
    return jsonify(results)

@app.route("/remotes/test-preview", methods=["POST"])
def remote_test_preview():
    ptype     = request.form.get("provider_type", "")
    form_data = request.form.copy()
    result    = {}

    def _do_test():
        # mkstemp é seguro, ao contrário de mktemp
        fd, tmp_conf = tempfile.mkstemp(suffix=".conf")
        os.close(fd)
        try:
            import shutil
            if os.path.exists(RCLONE_CONF):
                shutil.copy(RCLONE_CONF, tmp_conf)
            name = "__preview_test__"
            res  = create_remote_to(name, ptype, form_data, tmp_conf)
            if not res["ok"]:
                result.update({"ok": False, "output": res["error"]})
                return
            r = subprocess.run(
                ["rclone", "lsf", f"{name}:", "--config", tmp_conf, "--max-depth", "1"],
                capture_output=True, text=True, timeout=15
            )
            ok = r.returncode == 0
            result.update({"ok": ok, "output": (r.stdout + r.stderr).strip() or ("OK!" if ok else "Falhou")})
        except Exception as e:
            result.update({"ok": False, "output": str(e)})
        finally:
            if os.path.exists(tmp_conf):
                os.remove(tmp_conf)

    t = threading.Thread(target=_do_test, daemon=True)
    t.start()
    t.join(timeout=20)
    return jsonify(result or {"ok": False, "output": "Timeout interno"})

# ════════════════════════════════════════════════════════════════════
# ROUTES — Notificações, Config, Logs, Restore
# ════════════════════════════════════════════════════════════════════

@app.route("/notifications", methods=["GET", "POST"])
def notifications():
    if request.method == "POST":
        save_env({k: v for k, v in request.form.items() if k != "submit" and v})
        flash("Notificações salvas!", "success")
        return redirect(url_for("notifications"))
    return render_template("notifications.html", env=load_env())

@app.route("/config")
def config_page():
    return render_template("config.html")

@app.route("/import", methods=["GET", "POST"])
def do_import():
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename:
            flash("Nenhum arquivo selecionado.", "danger")
            return redirect(url_for("config_page"))
        try:
            fname = f.filename.lower()
            if fname.endswith(".json"):
                content = json.load(f.stream)
                if not isinstance(content, dict):
                    raise ValueError("JSON inválido")
                save_config(content)
                sched.reload_jobs()
                flash("config.json importado!", "success")
            elif ".env" in fname:
                raw = f.read().decode("utf-8")
                env = {}
                for line in raw.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, _, v = line.partition("=")
                        env[k.strip()] = v.strip().strip('"').strip("'")
                save_env(env)
                flash(".env importado!", "success")
            else:
                flash("Formato não suportado. Use .json ou .env", "danger")
        except Exception as e:
            flash(f"Erro ao importar: {e}", "danger")
        return redirect(url_for("dashboard"))
    return redirect(url_for("config_page"))

@app.route("/export/config")
def export_config():
    try:
        content = open(CONFIG_PATH).read()
    except Exception:
        content = '{"jobs":[]}'
    return Response(content, mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=config.json"})

@app.route("/export/env")
def export_env():
    try:
        content = open(ENV_PATH).read()
    except Exception:
        content = ""
    return Response(content, mimetype="text/plain",
                    headers={"Content-Disposition": "attachment; filename=.env"})

@app.route("/export/log")
def export_log():
    try:
        content = open(LOG_FILE).read()
    except Exception:
        content = ""
    return Response(content, mimetype="text/plain",
                    headers={"Content-Disposition": "attachment; filename=backup-vps.log"})

@app.route("/logs")
def logs():
    try:
        with open(LOG_FILE) as f:
            lines = f.readlines()[-300:]
    except Exception:
        lines = []
    return render_template("logs.html", lines=lines)

@app.route("/restore")
def restore():
    remote = request.args.get("remote", "")
    path   = request.args.get("path", "")
    remotes, items, error = list_remotes(), [], None
    if remote:
        try:
            r = subprocess.run(
                ["rclone", "lsjson", f"{remote}:{path}",
                 "--config", RCLONE_CONF, "--no-modtime"],
                capture_output=True, text=True, timeout=20
            )
            if r.returncode == 0:
                items = json.loads(r.stdout or "[]")
            else:
                error = r.stderr or "Erro ao listar arquivos"
                gui_logger.error(f"Restore browse '{remote}:{path}': {error}")
        except Exception as e:
            error = str(e)
    parent_path = "/".join(path.rstrip("/").split("/")[:-1]) if "/" in path else ""
    return render_template("restore.html",
        remotes=remotes, remote=remote, path=path,
        items=items, error=error, parent_path=parent_path)

@app.route("/restore/download")
def restore_download():
    remote   = request.args.get("remote", "")
    path     = request.args.get("path", "")
    filename = path.split("/")[-1]

    # mkstemp garante nome único e sem race condition
    fd, tmp_path = tempfile.mkstemp(suffix=f"_{filename}")
    os.close(fd)
    try:
        r = subprocess.run(
            ["rclone", "copyto", f"{remote}:{path}", tmp_path, "--config", RCLONE_CONF],
            capture_output=True, text=True, timeout=300
        )
        if r.returncode != 0:
            flash(f"Erro ao baixar: {r.stderr}", "danger")
            return redirect(url_for("restore", remote=remote,
                                    path="/".join(path.split("/")[:-1])))
        gui_logger.info(f"Restore download: {remote}:{path}")
        return send_file(tmp_path, as_attachment=True, download_name=filename)
    except Exception as e:
        flash(f"Erro: {e}", "danger")
        return redirect(url_for("restore"))
    finally:
        # Garante limpeza do arquivo temporário após o envio
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

# ════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
