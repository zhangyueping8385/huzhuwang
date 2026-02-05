from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppConfig:
    site_username: str = "1398318385@qq.com"
    site_password: str = "zyp430121"
    bili_username: str = "15874877137"
    bili_password: str = "zyp430121"
    license_key: str = ""
    license_check_url: str = ""
    mode_views: bool = True
    mode_likes: bool = True
    mode_coins: bool = True
    mode_follows: bool = True
    rounds: int = 0
    watch_seconds: int = 29
    like_wait_seconds: int = 1
    manual_verify_wait: int = 60
    enable_random_rest: bool = True
    profile_dir: str = "config/browser_profile"
    skip_bili_login: bool = False


def load_config(path: Path) -> AppConfig:
    if not path.exists():
        return AppConfig()
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("watch_seconds") == 26:
        data["watch_seconds"] = AppConfig().watch_seconds
    cfg = AppConfig()
    for key, value in data.items():
        if hasattr(cfg, key):
            setattr(cfg, key, value)
    return cfg


def save_config(path: Path, cfg: AppConfig) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")
