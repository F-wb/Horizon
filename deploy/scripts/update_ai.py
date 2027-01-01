import json
import shutil
from pathlib import Path

conf_dir = Path("/opt/horizon/conf")
cfg_path = conf_dir / "config.json"
env_path = conf_dir / ".env"

# backups (root only, 600)
for p in (cfg_path, env_path):
    bak = p.with_name(p.name + ".bak-20261230-delopenai")
    if not bak.exists():
        shutil.copy2(p, bak)
        bak.chmod(0o600)

cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
models = [
    {"provider": "openai", "model": "${AMD_MODEL}", "base_url": "${AMD_BASE_URL}", "api_key_env": "AMD_API_KEY"},
    {"provider": "openai", "model": "Qwen4-35B-A3B", "base_url": "${AMD_BASE_URL}", "api_key_env": "AMD_API_KEY"},
    {"provider": "openai", "model": "GLM-5.3-Flash", "base_url": "${AMD_BASE_URL}", "api_key_env": "AMD_API_KEY"},
    {"provider": "openai", "model": "Qwen3.8-27B", "base_url": "${AMD_BASE_URL}", "api_key_env": "AMD_API_KEY"},
    {"provider": "openai", "model": "DeepSeek-V4-Flash", "base_url": "${AMD_BASE_URL}", "api_key_env": "AMD_API_KEY"},
    {"provider": "openai", "model": "MiMo-V2.6-Flash", "base_url": "${AMD_BASE_URL}", "api_key_env": "AMD_API_KEY"},
]
cfg["ai"]["models"] = models
cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

drop_prefixes = (
    "OPENAI_BASE_URL=",
    "OPENAI_MODEL=",
    "OPENAI_API_KEY=",
    "OPENAI_API_MODE=",
    "OPENAI_RESPONSES_HOSTS=",
)
lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True)
kept = [line for line in lines if not line.startswith(drop_prefixes)]
env_path.write_text("".join(kept), encoding="utf-8")

print("models:", [m["model"] for m in models])
print("env keys:", [l.split("=", 1)[0] for l in kept if "=" in l and not l.startswith("#")])
