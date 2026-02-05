from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any


DEFAULT_RULES: dict[str, Any] = {
    "_comment": "页面选择器规则。网页结构变化时优先改这里，无需改代码。",
    "_version": 1,
    "site": {
        "_comment": "点点网相关选择器",
        "login_button": "css:a.login-btn",
        "login_submit": "css:button.submit-btn",
        "logout_text": "text:退出",
        "popup_ok_button": "css:button.swal2-confirm",
        "helper_switch": ["css:input#helperSwitch", "css:input[name=\"close\"]"],
        "helper_switch_js": "#helperSwitch, input[name=\"close\"]",
        "browse_button": "text:浏览作品",
        "zone_buttons": "css:button.zone-btn",
        "zone_fallback_prefix": "text:",
        "platform_cards": "css:div.platform-card",
        "platform_fallback": "text:bilibili.com",
        "submit_button": ["#submit-form", "text:确认提交"],
        "task_title": "css:.mainfocusheader",
        "watch_button": ["css:a.followbutton", "text:观看作品"],
        "skip_task": "text:跳过这个任务",
        "completed_buttons": ["text:已完成", "css:#btn", "text:申请重新校验"],
        "task_entry": ["css:#FBBox a"],
    },
    "bilibili": {
        "_comment": "B站相关选择器",
        "login_entry": ["css:.header-login-entry", "css:.go-login-btn", "text:登录"],
        "login_mask": "css:.bili-mini-mask",
        "login_qr_image": [
            "css:.bili-mini-mask img[alt='登录二维码']",
            "css:.bili-mini-mask .login-scan-box img",
        ],
        "pwd_login_tab": "text:密码登录",
        "user_input": "css:.bili-mini-mask input[placeholder='请输入账号']",
        "pwd_input": "css:.bili-mini-mask input[placeholder='请输入密码']",
        "login_button": ["css:.bili-mini-mask .login-pwd-wp .btn_primary", "css:.bili-mini-mask .btn_primary"],
        "login_button_js": ".bili-mini-mask .login-pwd-wp .btn_primary, .bili-mini-mask .btn_primary",
        "login_pwd_input_js": ".bili-mini-mask input[placeholder='请输入密码']",
        "like_buttons": [
            "css:.video-like.video-toolbar-left-item",
            "css:.video-like",
            "css:.video-like-info",
            "css:[class*='like'][class*='toolbar']",
            "text:点赞",
        ],
        "coin_buttons": [
            "css:.video-coin.video-toolbar-left-item",
            "css:.video-coin",
            "css:[class*='coin'][class*='toolbar']",
        ],
        "coin_one_options": [
            "text:1个",
            "text:1 个",
            "text:1硬币",
            "text:1 硬币",
            "css:[class*='coin'][class*='item']",
            "css:[class*='coin'][class*='option']",
        ],
        "coin_confirm_buttons": [
            "text:确定",
            "css:[class*='coin'] [class*='confirm']",
            "css:[class*='coin'] [class*='submit']",
        ],
        "follow_buttons": [
            "css:.space-head-follow .follow-btn",
            "css:.space-head-follow .space-follow-btn",
            "css:.upinfo .space-head-follow [class*='follow-btn']",
        ],
        "followed_text": "已关注",
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_rules(path: Path = Path("config/selector_rules.json")) -> dict[str, Any]:
    rules = deepcopy(DEFAULT_RULES)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_RULES, ensure_ascii=False, indent=2), encoding="utf-8")
        return rules
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return rules
    if isinstance(data, dict):
        _deep_merge(rules, data)
    return rules
