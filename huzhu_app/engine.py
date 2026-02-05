from __future__ import annotations

import base64
import json
import os
import random
import shutil
import time
import sys
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any, Callable, Iterable, Optional
from urllib.request import urlopen

from DrissionPage import ChromiumOptions, ChromiumPage
from DrissionPage.errors import NoRectError

from huzhu_app.rules import load_rules
from huzhu_app.license import verify_license, verify_license_online

LogCallback = Callable[[str], None]
StatsCallback = Callable[[dict], None]


@dataclass
class EngineOptions:
    site_username: str
    site_password: str
    bili_username: str
    bili_password: str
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


class AutomationEngine:
    BASE_URL = "https://idiandian.xyz"
    TIMEOUT = 15

    def __init__(
        self,
        options: EngineOptions,
        stop_event: Optional[Event] = None,
        logger: Optional[LogCallback] = None,
        stats_callback: Optional[StatsCallback] = None,
        qr_src_file: Path = Path("runtime/bilibili_qr_src_latest.txt"),
        qr_image_file: Path = Path("runtime/bilibili_qr_latest.png"),
    ) -> None:
        self.options = options
        self.stop_event = stop_event or Event()
        self.logger = logger or (lambda msg: None)
        self.stats_callback = stats_callback or (lambda _: None)
        self.qr_src_file = qr_src_file
        self.qr_image_file = qr_image_file
        self.page: Optional[ChromiumPage] = None
        self.rules = load_rules()

        self._work_start = time.monotonic()
        self._next_rest_after = random.randint(20, 30) * 60
        self.stats = self._new_stats()

    def log(self, msg: str) -> None:
        self.logger(msg)

    def _new_stats(self) -> dict:
        return {
            "total": {"success": 0, "skip": 0, "failure": 0},
            "tasks": {
                "views": {"success": 0, "skip": 0, "failure": 0},
                "likes": {"success": 0, "skip": 0, "failure": 0},
                "coins": {"success": 0, "skip": 0, "failure": 0},
                "follows": {"success": 0, "skip": 0, "failure": 0},
            },
        }

    def _emit_stats(self) -> None:
        payload = {
            "total": dict(self.stats["total"]),
            "tasks": {k: dict(v) for k, v in self.stats["tasks"].items()},
        }
        self.stats_callback(payload)

    def _rule(self, *keys: str, default: Any = None) -> Any:
        node: Any = self.rules
        for key in keys:
            if isinstance(node, dict) and key in node:
                node = node[key]
            else:
                return default
        return node if node is not None else default

    def _rule_str(self, *keys: str, default: str = "") -> str:
        value = self._rule(*keys, default=default)
        if isinstance(value, (list, tuple)):
            return value[0] if value else default
        return str(value) if value is not None else default

    def _rule_list(self, *keys: str, default: Optional[Iterable[str]] = None) -> list[str]:
        value = self._rule(*keys, default=default)
        if value is None:
            return []
        if isinstance(value, (list, tuple)):
            return [str(v) for v in value if v]
        return [str(value)]

    def _css_for_js(self, selector: str) -> str:
        if selector.startswith("css:"):
            return selector[4:]
        return selector

    def _ele_any(self, page, selectors: Iterable[str], timeout: int = TIMEOUT):
        for selector in selectors:
            if not selector:
                continue
            ele = page.ele(selector, timeout=timeout)
            if ele:
                return ele
        return None

    def _inc(self, task_key: str, field: str) -> None:
        self.stats["total"][field] += 1
        if task_key in self.stats["tasks"]:
            self.stats["tasks"][task_key][field] += 1
        self._emit_stats()

    def _inc_success(self, task_key: str) -> None:
        self._inc(task_key, "success")

    def _inc_skip(self, task_key: str) -> None:
        self._inc(task_key, "skip")

    def _inc_failure(self, task_key: str) -> None:
        self._inc(task_key, "failure")

    def stop(self) -> None:
        self.stop_event.set()

    def _check_stop(self) -> None:
        if self.stop_event.is_set():
            raise KeyboardInterrupt("Stopped by user")

    def _wait(self, seconds: float) -> None:
        remaining = max(0.0, seconds)
        while remaining > 0:
            self._check_stop()
            step = min(0.5, remaining)
            time.sleep(step)
            remaining -= step

    def _maybe_take_random_rest(self) -> None:
        if not self.options.enable_random_rest:
            return
        elapsed = time.monotonic() - self._work_start
        if elapsed < self._next_rest_after:
            return
        rest_seconds = random.randint(1, 3) * 60
        self.log(f"达到随机休息点，休息 {rest_seconds // 60} 分钟...")
        self._wait(rest_seconds)
        self._work_start = time.monotonic()
        self._next_rest_after = random.randint(20, 30) * 60
        self.log(f"休息结束，继续任务。下次约 {self._next_rest_after // 60} 分钟后休息。")

    def run(self) -> None:
        self.stats = self._new_stats()
        self._emit_stats()
        try:
            self._check_license()
            self.page = self._auto_login()
            if self.options.mode_views:
                self._enter_task_page("求观看区", "/earn-views")
                self._watch_view_tasks()
                self._go_home()
            if self.options.mode_likes:
                self._enter_task_page("求赞区", "/earn-points")
                self._like_tasks(task_label="点赞", task_key="likes", task_button_text="点赞视频", action_fn=self._click_bili_like)
                self._go_home()
            if self.options.mode_coins:
                self._enter_task_page("求币区", "/earn-points")
                self._like_tasks(task_label="投币", task_key="coins", task_button_text="投币视频", action_fn=self._click_bili_coin_one)
                self._go_home()
            if self.options.mode_follows:
                self._enter_task_page("求关注区", "/earn-points")
                self._like_tasks(task_label="关注", task_key="follows", task_button_text="关注频道", action_fn=self._click_bili_follow)
        finally:
            if self.page:
                self.page.quit()
                self.page = None

    def _check_license(self) -> None:
        ok, exp_ts, reason = verify_license(self.options.license_key)
        if not ok:
            raise RuntimeError(f"授权无效：{reason}")
        if self.options.license_check_url:
            ok_online, exp_online, reason_online = verify_license_online(
                self.options.license_key,
                self.options.license_check_url,
            )
            if not ok_online:
                raise RuntimeError(f"在线校验失败：{reason_online}")
            if exp_online > 0:
                exp_ts = exp_online
        expires_at = datetime.fromtimestamp(exp_ts).strftime("%Y-%m-%d %H:%M:%S")
        remaining_days = max(0, int((exp_ts - time.time()) // 86400))
        self.log(f"授权有效期至 {expires_at}，剩余约 {remaining_days} 天。")

    def _co(self) -> ChromiumOptions:
        co = ChromiumOptions()
        # Use default address (127.0.0.1:9222). auto_port may set empty address in some environments.
        profile_path = Path(self.options.profile_dir).resolve()
        profile_path.mkdir(parents=True, exist_ok=True)
        co.set_user_data_path(str(profile_path))
        browser_path = self._detect_chromium_path()
        if browser_path:
            co.set_browser_path(browser_path)
            self.log(f"已自动选择浏览器：{browser_path}")
        return co

    def _detect_chromium_path(self) -> str | None:
        candidates: list[str] = []
        # PATH 检测
        for name in ("chrome", "chrome.exe", "msedge", "msedge.exe", "chromium", "chromium.exe"):
            found = shutil.which(name)
            if found:
                candidates.append(found)
        # Windows 常见安装路径
        if os.name == "nt":
            program_files = os.environ.get("PROGRAMFILES", "")
            program_files_x86 = os.environ.get("PROGRAMFILES(X86)", "")
            local_appdata = os.environ.get("LOCALAPPDATA", "")
            candidates.extend(
                [
                    str(Path(program_files) / "Google/Chrome/Application/chrome.exe"),
                    str(Path(program_files_x86) / "Google/Chrome/Application/chrome.exe"),
                    str(Path(local_appdata) / "Google/Chrome/Application/chrome.exe"),
                    str(Path(program_files) / "Microsoft/Edge/Application/msedge.exe"),
                    str(Path(program_files_x86) / "Microsoft/Edge/Application/msedge.exe"),
                    str(Path(local_appdata) / "Microsoft/Edge/Application/msedge.exe"),
                    str(Path(program_files) / "Chromium/Application/chrome.exe"),
                    str(Path(program_files_x86) / "Chromium/Application/chrome.exe"),
                ]
            )
        # macOS 常见安装路径
        if sys.platform == "darwin":
            home_apps = Path.home() / "Applications"
            candidates.extend(
                [
                    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                    "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
                    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                    "/Applications/Microsoft Edge Canary.app/Contents/MacOS/Microsoft Edge Canary",
                    "/Applications/Chromium.app/Contents/MacOS/Chromium",
                    str(home_apps / "Google Chrome.app/Contents/MacOS/Google Chrome"),
                    str(home_apps / "Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary"),
                    str(home_apps / "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                    str(home_apps / "Microsoft Edge Canary.app/Contents/MacOS/Microsoft Edge Canary"),
                    str(home_apps / "Chromium.app/Contents/MacOS/Chromium"),
                ]
            )
        # 去重并确认存在
        seen = set()
        for path in candidates:
            if not path or path in seen:
                continue
            seen.add(path)
            if Path(path).exists():
                return path
        return None

    def _auto_login(self) -> ChromiumPage:
        page = ChromiumPage(self._co())
        self.log("打开首页...")
        page.get(self.BASE_URL)
        if "/home" in page.url.lower():
            self.log("检测到已登录，复用会话。")
            return page

        self.log("点击登录并填写站点账号密码...")
        login_btn = page.ele(self._rule_str("site", "login_button", default="css:a.login-btn"), timeout=self.TIMEOUT)
        if not login_btn:
            raise RuntimeError("未找到首页登录按钮。")
        login_btn.click()
        page.ele("#username", timeout=self.TIMEOUT).input(self.options.site_username, clear=True, by_js=True)
        page.ele("#password", timeout=self.TIMEOUT).input(self.options.site_password, clear=True, by_js=True)
        submit_btn = page.ele(self._rule_str("site", "login_submit", default="css:button.submit-btn"), timeout=self.TIMEOUT)
        if not submit_btn:
            raise RuntimeError("未找到登录提交按钮。")
        submit_btn.click()
        if not self._wait_login_success(page):
            raise RuntimeError("站点登录失败，请检查账号密码或人工验证。")
        self.log(f"站点登录成功：{page.url}")
        return page

    def _wait_login_success(self, page: ChromiumPage, timeout: int = TIMEOUT) -> bool:
        for _ in range(timeout * 2):
            self._check_stop()
            if "/home" in page.url.lower():
                return True
            if page.ele(self._rule_str("site", "logout_text", default="text:退出"), timeout=0.5):
                return True
            page.wait(0.5)
        return False

    def _wait_url_contains(self, page: ChromiumPage, part: str, timeout: int = TIMEOUT) -> bool:
        for _ in range(timeout * 2):
            self._check_stop()
            if part in page.url.lower():
                return True
            page.wait(0.5)
        return False

    def _close_swal_popup(self, page: ChromiumPage, timeout: int = 2) -> bool:
        ok_btn = page.ele(self._rule_str("site", "popup_ok_button", default="css:button.swal2-confirm"), timeout=timeout)
        if ok_btn:
            ok_btn.click()
            page.wait(0.3)
            return True
        return False

    def _enable_helper_switch(self, page: ChromiumPage) -> bool:
        selectors = self._rule_list(
            "site",
            "helper_switch",
            default=["css:input#helperSwitch", "css:input[name=\"close\"]"],
        )
        switch_input = self._ele_any(page, selectors, timeout=2)
        if not switch_input:
            self.log("未找到校验助手开关，跳过。")
            return False
        switch_js = self._rule_str("site", "helper_switch_js", default="#helperSwitch, input[name=\"close\"]")
        checked = page.run_js(
            f"const s=document.querySelector('{switch_js}');"
            "return !!(s && s.checked);"
        )
        if checked:
            return True
        switch_input.click(by_js=True)
        page.wait(1)
        checked = page.run_js(
            f"const s=document.querySelector('{switch_js}');"
            "return !!(s && s.checked);"
        )
        return bool(checked)

    def _enter_task_page(self, zone_text: str, target_url_part: str) -> None:
        assert self.page is not None
        page = self.page
        self.log(f"进入任务区：{zone_text}")
        browse_btn = page.ele(
            self._rule_str("site", "browse_button", default="text:浏览作品"),
            timeout=self.TIMEOUT,
        )
        if not browse_btn:
            raise RuntimeError("未找到“浏览作品”按钮。")
        browse_btn.click()
        self._close_swal_popup(page, timeout=3)

        zone_btn = None
        zone_buttons_sel = self._rule_str("site", "zone_buttons", default="css:button.zone-btn")
        for b in page.eles(zone_buttons_sel, timeout=self.TIMEOUT):
            if zone_text in b.text:
                zone_btn = b
                break
        if not zone_btn:
            zone_prefix = self._rule_str("site", "zone_fallback_prefix", default="text:")
            zone_btn = page.ele(f"{zone_prefix}{zone_text}", timeout=3)
        if not zone_btn:
            raise RuntimeError(f"未找到分区按钮：{zone_text}")
        zone_btn.click()
        page.wait(0.5)

        platform_card = None
        platform_cards_sel = self._rule_str("site", "platform_cards", default="css:div.platform-card")
        for c in page.eles(platform_cards_sel, timeout=self.TIMEOUT):
            if "bilibili.com" in c.text:
                platform_card = c
                break
        if not platform_card:
            platform_card = page.ele(self._rule_str("site", "platform_fallback", default="text:bilibili.com"), timeout=3)
        if not platform_card:
            raise RuntimeError("未找到频道 bilibili.com")
        platform_card.click()
        page.wait(0.5)

        submit_btn = self._ele_any(
            page,
            self._rule_list("site", "submit_button", default=["#submit-form", "text:确认提交"]),
            timeout=5,
        )
        if not submit_btn:
            raise RuntimeError("未找到确认提交按钮")
        submit_btn.click()
        if not self._wait_url_contains(page, target_url_part, timeout=self.TIMEOUT):
            raise RuntimeError(f"未进入目标页面：{target_url_part}")

        page.wait(2)
        self._close_swal_popup(page, timeout=5)
        page.wait(2)
        self._enable_helper_switch(page)
        self.log(f"已进入：{page.url}")

    def _move_popup_to_top_left(self, popup_tab_id: str) -> None:
        assert self.page is not None
        popup = self.page.get_tab(popup_tab_id)
        if not popup:
            return
        try:
            popup.set.window.normal()
        except Exception:
            pass
        try:
            popup.set.window.location(x=0, y=0)
        except Exception:
            pass

    def _close_extra_tabs(self, main_tab_id: str) -> None:
        assert self.page is not None
        for tab_id in list(self.page.tab_ids):
            if tab_id == main_tab_id:
                continue
            try:
                tab = self.page.get_tab(tab_id)
                if tab:
                    tab.close()
            except Exception:
                pass

    def _get_task_title(self) -> str:
        assert self.page is not None
        title_ele = self.page.ele(self._rule_str("site", "task_title", default="css:.mainfocusheader"), timeout=2)
        return title_ele.text.strip() if title_ele else ""

    def _watch_view_tasks(self) -> None:
        assert self.page is not None
        page = self.page
        main_tab_id = page.tab_id
        rounds = self.options.rounds
        i = 0
        while rounds <= 0 or i < rounds:
            self._check_stop()
            self._maybe_take_random_rest()
            i += 1
            page.activate_tab(main_tab_id)
            self._close_swal_popup(page, timeout=1)
            current_title = self._get_task_title()
            self.log(f"[观看第{i}轮] {current_title or '未知标题'}")

            watch_btn = self._ele_any(
                page,
                self._rule_list("site", "watch_button", default=["css:a.followbutton", "text:观看作品"]),
                timeout=self.TIMEOUT,
            )
            if not watch_btn:
                self._inc_failure("views")
                self._wait(3)
                continue

            before = len(page.tab_ids)
            watch_btn.click()
            self._wait(1)
            after = len(page.tab_ids)
            if after > before:
                popups = [x for x in page.tab_ids if x != main_tab_id]
                if popups:
                    self._move_popup_to_top_left(popups[0])
            else:
                self._inc_failure("views")
            self._wait(max(0, self.options.watch_seconds - 1))

            self._close_extra_tabs(main_tab_id)
            page.activate_tab(main_tab_id)
            self._close_swal_popup(page, timeout=2)

            next_title = ""
            for _ in range(16):
                self._check_stop()
                self._close_swal_popup(page, timeout=0.5)
                next_title = self._get_task_title()
                if next_title and next_title != current_title:
                    break
                page.wait(0.5)
            if next_title and next_title != current_title:
                self._inc_success("views")
                continue
            skip_btn = page.ele(self._rule_str("site", "skip_task", default="text:跳过这个任务"), timeout=5)
            if skip_btn:
                skip_btn.click()
                self._wait(2)
                self._close_swal_popup(page, timeout=2)
                self._inc("views", "skip")
            else:
                self._inc_failure("views")

    def _save_bili_qr_src(self, src: str) -> None:
        if not src:
            return
        self.qr_src_file.parent.mkdir(parents=True, exist_ok=True)
        self.qr_src_file.write_text(src, encoding="utf-8")
        if src.startswith("data:image"):
            data = src.split(",", 1)[1] if "," in src else ""
            if data:
                self.qr_image_file.write_bytes(base64.b64decode(data))
        elif src.startswith("http"):
            with urlopen(src, timeout=10) as response:
                self.qr_image_file.write_bytes(response.read())
        self.log("二维码已更新。")

    def _open_bili_login_modal(self, video_tab) -> None:
        for locator in self._rule_list(
            "bilibili",
            "login_entry",
            default=["css:.header-login-entry", "css:.go-login-btn", "text:登录"],
        ):
            btn = video_tab.ele(locator, timeout=2)
            if btn:
                try:
                    btn.click()
                except NoRectError:
                    try:
                        btn.click(by_js=True)
                    except Exception:
                        continue
                except Exception:
                    try:
                        btn.click(by_js=True)
                    except Exception:
                        continue
                video_tab.wait(2)
                break

    def _click_login_button_robust(self, video_tab) -> bool:
        selectors = self._rule_list(
            "bilibili",
            "login_button",
            default=["css:.bili-mini-mask .login-pwd-wp .btn_primary", "css:.bili-mini-mask .btn_primary"],
        )
        login_btn_js = self._rule_str(
            "bilibili",
            "login_button_js",
            default=".bili-mini-mask .login-pwd-wp .btn_primary, .bili-mini-mask .btn_primary",
        )
        for _ in range(12):
            for selector in selectors:
                btn = video_tab.ele(selector, timeout=0.5)
                if not btn:
                    continue
                cls = btn.attr("class") or ""
                if "disabled" not in cls:
                    try:
                        btn.click()
                        return True
                    except Exception:
                        pass
                    try:
                        btn.click(by_js=True)
                        return True
                    except Exception:
                        pass
                else:
                    # Try force-enable and click
                    try:
                        video_tab.run_js(
                            f"""
                            const btn = document.querySelector('{login_btn_js}');
                            if (btn) {{ btn.classList.remove('disabled'); btn.removeAttribute('disabled'); }}
                            """
                        )
                        btn.click(by_js=True)
                        return True
                    except Exception:
                        pass
            clicked = video_tab.run_js(
                f"""
                const target = document.querySelector('{login_btn_js}');
                if (!target) return false;
                target.classList.remove('disabled');
                target.removeAttribute('disabled');
                target.dispatchEvent(new MouseEvent('click', {{bubbles:true, cancelable:true}}));
                target.click();
                return true;
                """
            )
            if clicked:
                return True
            video_tab.wait(0.5)
        # Final fallback: press Enter in password input
        try:
            pwd_js = self._rule_str(
                "bilibili",
                "login_pwd_input_js",
                default=".bili-mini-mask input[placeholder='请输入密码']",
            )
            video_tab.run_js(
                f"""
                const p = document.querySelector("{pwd_js}");
                if (!p) return false;
                p.dispatchEvent(new KeyboardEvent('keydown', {{key:'Enter', code:'Enter', keyCode:13, which:13, bubbles:true}}));
                p.dispatchEvent(new KeyboardEvent('keyup', {{key:'Enter', code:'Enter', keyCode:13, which:13, bubbles:true}}));
                return true;
                """
            )
        except Exception:
            pass
        return False

    def _maybe_bili_login(self, video_tab) -> None:
        if self.options.skip_bili_login:
            return
        login_entry = self._ele_any(
            video_tab,
            self._rule_list(
                "bilibili",
                "login_entry",
                default=["css:.header-login-entry", "css:.go-login-btn", "text:登录"],
            ),
            timeout=2,
        )
        if not login_entry:
            return
        self._open_bili_login_modal(video_tab)
        mask = video_tab.ele(self._rule_str("bilibili", "login_mask", default="css:.bili-mini-mask"), timeout=4)
        if not mask:
            return
        qr_img = self._ele_any(
            video_tab,
            self._rule_list(
                "bilibili",
                "login_qr_image",
                default=["css:.bili-mini-mask img[alt='登录二维码']", "css:.bili-mini-mask .login-scan-box img"],
            ),
            timeout=2,
        )
        if qr_img:
            src = qr_img.attr("src") or ""
            if src:
                self._save_bili_qr_src(src)

        pwd_tab = video_tab.ele(self._rule_str("bilibili", "pwd_login_tab", default="text:密码登录"), timeout=2)
        if pwd_tab:
            pwd_tab.click()
            video_tab.wait(0.5)

        user_input_sel = self._rule_str(
            "bilibili",
            "user_input",
            default="css:.bili-mini-mask input[placeholder='请输入账号']",
        )
        pwd_input_sel = self._rule_str(
            "bilibili",
            "pwd_input",
            default="css:.bili-mini-mask input[placeholder='请输入密码']",
        )
        user_input = video_tab.ele(user_input_sel, timeout=2)
        pwd_input = video_tab.ele(pwd_input_sel, timeout=2)
        if user_input and pwd_input:
            user_input.input(self.options.bili_username, clear=True)
            pwd_input.input(self.options.bili_password, clear=True)
            try:
                user_val = json.dumps(self.options.bili_username)
                pwd_val = json.dumps(self.options.bili_password)
                user_js = self._css_for_js(user_input_sel)
                pwd_js = self._css_for_js(pwd_input_sel)
                video_tab.run_js(
                    f"""
                    const user = document.querySelector("{user_js}");
                    const pwd = document.querySelector("{pwd_js}");
                    if (user) {{
                      user.value = {user_val};
                      user.dispatchEvent(new Event('input', {{bubbles:true}}));
                      user.dispatchEvent(new Event('change', {{bubbles:true}}));
                      user.dispatchEvent(new Event('blur', {{bubbles:true}}));
                    }}
                    if (pwd) {{
                      pwd.value = {pwd_val};
                      pwd.dispatchEvent(new Event('input', {{bubbles:true}}));
                      pwd.dispatchEvent(new Event('change', {{bubbles:true}}));
                      pwd.dispatchEvent(new Event('blur', {{bubbles:true}}));
                    }}
                    """
                )
            except Exception:
                pass
            video_tab.wait(0.3)
            self._click_login_button_robust(video_tab)
            self.log("B站已提交账号密码，如有验证码请手动完成。")
            if self.options.manual_verify_wait > 0:
                self._wait(self.options.manual_verify_wait)

    def _click_bili_like(self, video_tab) -> bool:
        selectors = self._rule_list(
            "bilibili",
            "like_buttons",
            default=[
                "css:.video-like.video-toolbar-left-item",
                "css:.video-like",
                "css:.video-like-info",
                "css:[class*='like'][class*='toolbar']",
                "text:点赞",
            ],
        )
        for s in selectors:
            btn = video_tab.ele(s, timeout=1)
            if btn:
                btn.click()
                video_tab.wait(0.5)
                return True
        return False

    def _click_bili_coin_one(self, video_tab) -> bool:
        coin_btn = None
        for s in self._rule_list(
            "bilibili",
            "coin_buttons",
            default=["css:.video-coin.video-toolbar-left-item", "css:.video-coin", "css:[class*='coin'][class*='toolbar']"],
        ):
            coin_btn = video_tab.ele(s, timeout=1.5)
            if coin_btn:
                break
        if not coin_btn:
            return False
        coin_btn.click()
        video_tab.wait(0.6)
        chosen = False
        for s in self._rule_list(
            "bilibili",
            "coin_one_options",
            default=[
                "text:1个",
                "text:1 个",
                "text:1硬币",
                "text:1 硬币",
                "css:[class*='coin'][class*='item']",
                "css:[class*='coin'][class*='option']",
            ],
        ):
            opt = video_tab.ele(s, timeout=1)
            if opt:
                try:
                    opt.click()
                except Exception:
                    try:
                        opt.click(by_js=True)
                    except Exception:
                        continue
                chosen = True
                video_tab.wait(0.3)
                break
        for s in self._rule_list(
            "bilibili",
            "coin_confirm_buttons",
            default=["text:确定", "css:[class*='coin'] [class*='confirm']", "css:[class*='coin'] [class*='submit']"],
        ):
            confirm = video_tab.ele(s, timeout=1.2)
            if confirm:
                try:
                    confirm.click()
                except Exception:
                    try:
                        confirm.click(by_js=True)
                    except Exception:
                        continue
                video_tab.wait(0.5)
                return True
        return chosen

    def _click_bili_follow(self, video_tab) -> bool:
        for s in self._rule_list(
            "bilibili",
            "follow_buttons",
            default=[
                "css:.space-head-follow .follow-btn",
                "css:.space-head-follow .space-follow-btn",
                "css:.upinfo .space-head-follow [class*='follow-btn']",
            ],
        ):
            btn = video_tab.ele(s, timeout=1.5)
            if not btn:
                continue
            text = (btn.text or "").strip()
            if self._rule_str("bilibili", "followed_text", default="已关注") in text:
                return True
            if ("关注" in text) or ("回关" in text):
                try:
                    btn.click()
                except Exception:
                    try:
                        btn.click(by_js=True)
                    except Exception:
                        continue
                video_tab.wait(0.6)
                return True
        return False

    def _click_task_completed(self, page: ChromiumPage) -> None:
        for s in self._rule_list(
            "site",
            "completed_buttons",
            default=["text:已完成", "css:#btn", "text:申请重新校验"],
        ):
            btn = page.ele(s, timeout=1.5)
            if btn:
                try:
                    btn.click()
                except Exception:
                    try:
                        btn.click(by_js=True)
                    except Exception:
                        continue
                page.wait(1)
            self._close_swal_popup(page, timeout=1)
            return

    def _like_tasks(self, task_label: str, task_key: str, task_button_text: str, action_fn) -> None:
        assert self.page is not None
        page = self.page
        main_tab_id = page.tab_id
        rounds = self.options.rounds
        i = 0
        while rounds <= 0 or i < rounds:
            self._check_stop()
            self._maybe_take_random_rest()
            i += 1
            page.activate_tab(main_tab_id)
            self._close_swal_popup(page, timeout=1)
            current_title = self._get_task_title()
            self.log(f"[{task_label}第{i}轮] {current_title or '未知标题'}")

            task_btn = self._ele_any(
                page,
                self._rule_list("site", "task_entry", default=["css:#FBBox a"]),
                timeout=self.TIMEOUT,
            ) or page.ele(f"text:{task_button_text}", timeout=3)
            if not task_btn:
                self._inc_failure(task_key)
                self._wait(2)
                continue
            before = len(page.tab_ids)
            task_btn.click()
            self._wait(1)
            popups = [x for x in page.tab_ids if x != main_tab_id]
            if len(page.tab_ids) > before and popups:
                popup_id = popups[0]
                self._move_popup_to_top_left(popup_id)
                tab = page.get_tab(popup_id)
                if tab:
                    self._maybe_bili_login(tab)
                    action_ok = bool(action_fn(tab))
                    if not action_ok:
                        self._inc_failure(task_key)
                    self._wait(self.options.like_wait_seconds)
                    try:
                        tab.close()
                    except Exception:
                        pass
            else:
                self._inc_failure(task_key)
            self._close_extra_tabs(main_tab_id)
            page.activate_tab(main_tab_id)
            self._close_swal_popup(page, timeout=2)
            self._click_task_completed(page)

            next_title = ""
            for _ in range(16):
                self._check_stop()
                self._close_swal_popup(page, timeout=0.5)
                next_title = self._get_task_title()
                if next_title and next_title != current_title:
                    break
                page.wait(0.5)
            if next_title and next_title != current_title:
                self._inc_success(task_key)
                continue
            skip_btn = page.ele(self._rule_str("site", "skip_task", default="text:跳过这个任务"), timeout=5)
            if skip_btn:
                skip_btn.click()
                self._wait(2)
                self._close_swal_popup(page, timeout=2)
                self._inc(task_key, "skip")
            else:
                self._inc_failure(task_key)

    def _go_home(self) -> None:
        assert self.page is not None
        self.page.get(f"{self.BASE_URL}/home")
        self._wait(1)
