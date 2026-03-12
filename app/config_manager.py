# config_manager.py
import json, os
from dotenv import dotenv_values

CONFIG_PATH = os.getenv("CONFIG_PATH", "/config/config.json")  # ← .json
ENV_PATH    = os.getenv("ENV_PATH",    "/config/.env")

DEFAULT_CONFIG = {"jobs": []}

def load_config() -> dict:
    if not os.path.exists(CONFIG_PATH):
        save_config(DEFAULT_CONFIG)
        return dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH) as f:
            content = f.read().strip()
        if not content:
            save_config(DEFAULT_CONFIG)
            return dict(DEFAULT_CONFIG)
        return json.loads(content)
    except (json.JSONDecodeError, ValueError):
        # Arquivo corrompido — recria com padrão
        save_config(DEFAULT_CONFIG)
        return dict(DEFAULT_CONFIG)

def save_config(config: dict):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

def load_env() -> dict:
    return dotenv_values(ENV_PATH) if os.path.exists(ENV_PATH) else {}

def save_env(env: dict):
    os.makedirs(os.path.dirname(ENV_PATH), exist_ok=True)
    with open(ENV_PATH, "w") as f:
        for k, v in env.items():
            f.write(f'{k}="{v}"\n')

def export_config() -> str:
    with open(CONFIG_PATH) as f:
        return f.read()

def export_env() -> str:
    with open(ENV_PATH) as f:
        return f.read()
