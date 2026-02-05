from __future__ import annotations

import sys
import time
import time
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from huzhu_app.config import AppConfig, load_config, save_config
from huzhu_app.engine import AutomationEngine, EngineOptions
from huzhu_app.license import verify_license, verify_license_online


CONFIG_PATH = Path("config/app_config.json")
QR_IMAGE_PATH = Path("runtime/bilibili_qr_latest.png")


class WorkerThread(QThread):
    log_signal = Signal(str)
    stats_signal = Signal(dict)
    finished_signal = Signal(str)

    def __init__(self, options: EngineOptions, stop_event: Event) -> None:
        super().__init__()
        self.options = options
        self.stop_event = stop_event

    def run(self) -> None:
        try:
            engine = AutomationEngine(
                self.options,
                stop_event=self.stop_event,
                logger=self.log_signal.emit,
                stats_callback=self.stats_signal.emit,
            )
            engine.run()
            self.finished_signal.emit("任务执行完成。")
        except KeyboardInterrupt:
            self.finished_signal.emit("任务已手动停止。")
        except Exception as exc:
            import traceback

            self.log_signal.emit("任务异常，详细堆栈：")
            self.log_signal.emit(traceback.format_exc())
            self.finished_signal.emit(f"任务异常：{exc}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("点点网自动化助手")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(650, 650)
        self.worker: WorkerThread | None = None
        self.stop_event = Event()
        self.cfg = load_config(CONFIG_PATH)
        self._qr_last_mtime: float | None = None
        self._qr_last_update_ts: float | None = None

        self._build_ui()
        self._load_from_config(self.cfg)

        self.qr_timer = QTimer(self)
        self.qr_timer.timeout.connect(self._refresh_qr_preview)
        self.qr_timer.start(3000)
        self.qr_status_timer = QTimer(self)
        self.qr_status_timer.timeout.connect(self._update_qr_status)
        self.qr_status_timer.start(1000)
        self._refresh_qr_preview()
        self._update_qr_status()

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(root)
        self.setCentralWidget(scroll)

        account_box = QGroupBox("账号设置")
        account_form = QFormLayout(account_box)
        self.site_user = QLineEdit()
        self.site_pwd = QLineEdit()
        self.site_pwd.setEchoMode(QLineEdit.Password)
        self.bili_user = QLineEdit()
        self.bili_pwd = QLineEdit()
        self.bili_pwd.setEchoMode(QLineEdit.Password)
        self.license_key = QLineEdit()
        self.license_key.setEchoMode(QLineEdit.Password)
        self.license_show = QCheckBox("显示")
        self.license_check_url = QLineEdit()
        license_row = QWidget()
        license_row_layout = QHBoxLayout(license_row)
        license_row_layout.setContentsMargins(0, 0, 0, 0)
        license_row_layout.addWidget(self.license_key, 1)
        license_row_layout.addWidget(self.license_show)
        account_form.addRow("点点网账号", self.site_user)
        account_form.addRow("点点网密码", self.site_pwd)
        account_form.addRow("B站账号", self.bili_user)
        account_form.addRow("B站密码", self.bili_pwd)
        account_form.addRow("授权密钥", license_row)
        account_form.addRow("在线校验URL", self.license_check_url)
        self.license_status = QLabel("授权状态：未校验")
        self.license_status.setWordWrap(True)
        account_form.addRow("授权状态", self.license_status)

        mode_box = QGroupBox("任务与参数")
        mode_grid = QGridLayout(mode_box)
        self.mode_views = QCheckBox("观看")
        self.mode_likes = QCheckBox("点赞")
        self.mode_coins = QCheckBox("投币")
        self.mode_follows = QCheckBox("关注")
        self.rounds = QSpinBox()
        self.rounds.setRange(0, 999999)
        self.rounds.setToolTip("0 表示无限循环")
        self.watch_seconds = QSpinBox()
        self.watch_seconds.setRange(1, 3600)
        self.like_wait_seconds = QSpinBox()
        self.like_wait_seconds.setRange(0, 120)
        self.manual_verify_wait = QSpinBox()
        self.manual_verify_wait.setRange(0, 600)
        self.enable_random_rest = QCheckBox("启用随机休息（20-30 分钟休息 1-3 分钟）")
        self.skip_bili_login = QCheckBox("跳过B站登录（调试）")

        mode_grid.addWidget(self.mode_views, 0, 0)
        mode_grid.addWidget(self.mode_likes, 0, 1)
        mode_grid.addWidget(self.mode_coins, 0, 2)
        mode_grid.addWidget(self.mode_follows, 0, 3)
        mode_grid.addWidget(QLabel("循环轮数"), 1, 0)
        mode_grid.addWidget(self.rounds, 1, 1)
        mode_grid.addWidget(QLabel("观看等待(秒)"), 1, 2)
        mode_grid.addWidget(self.watch_seconds, 1, 3)
        mode_grid.addWidget(QLabel("互动后等待(秒)"), 2, 0)
        mode_grid.addWidget(self.like_wait_seconds, 2, 1)
        mode_grid.addWidget(QLabel("验证码等待(秒)"), 2, 2)
        mode_grid.addWidget(self.manual_verify_wait, 2, 3)
        mode_grid.addWidget(self.enable_random_rest, 3, 0, 1, 3)
        mode_grid.addWidget(self.skip_bili_login, 3, 3)

        action_layout = QHBoxLayout()
        self.btn_start = QPushButton("启动")
        self.btn_stop = QPushButton("停止")
        self.btn_save = QPushButton("保存配置")
        self.btn_export_log = QPushButton("导出日志")
        self.btn_stop.setEnabled(False)
        action_layout.addWidget(self.btn_start)
        action_layout.addWidget(self.btn_stop)
        action_layout.addWidget(self.btn_save)
        action_layout.addWidget(self.btn_export_log)
        action_layout.addStretch()

        qr_box = QGroupBox("最新B站二维码")
        qr_layout = QVBoxLayout(qr_box)
        self.qr_label = QLabel("暂无二维码")
        self.qr_label.setFixedSize(170, 170)
        self.qr_label.setStyleSheet("border:1px solid #999;")
        self.qr_label.setAlignment(Qt.AlignCenter)
        qr_layout.addWidget(self.qr_label)
        self.qr_status = QLabel("二维码状态：未检测")
        self.qr_status.setAlignment(Qt.AlignCenter)
        self.qr_status.setWordWrap(True)
        qr_layout.addWidget(self.qr_status)

        top_layout = QHBoxLayout()
        top_layout.addWidget(account_box, 3)
        top_layout.addWidget(qr_box, 1)

        stats_box = QGroupBox("任务统计")
        stats_grid = QGridLayout(stats_box)
        self.success_label = QLabel("0")
        self.skip_label = QLabel("0")
        self.failure_label = QLabel("0")
        self.total_rate_label = QLabel("0.00%")
        stats_grid.addWidget(QLabel("成功"), 0, 0)
        stats_grid.addWidget(self.success_label, 0, 1)
        stats_grid.addWidget(QLabel("跳过"), 1, 0)
        stats_grid.addWidget(self.skip_label, 1, 1)
        stats_grid.addWidget(QLabel("失败"), 2, 0)
        stats_grid.addWidget(self.failure_label, 2, 1)
        stats_grid.addWidget(QLabel("总成功率"), 3, 0)
        stats_grid.addWidget(self.total_rate_label, 3, 1)

        task_stats_box = QGroupBox("分任务统计")
        task_grid = QGridLayout(task_stats_box)
        task_grid.addWidget(QLabel("任务"), 0, 0)
        task_grid.addWidget(QLabel("成功"), 0, 1)
        task_grid.addWidget(QLabel("跳过"), 0, 2)
        task_grid.addWidget(QLabel("失败"), 0, 3)
        task_grid.addWidget(QLabel("成功率"), 0, 4)
        self.task_rows: dict[str, dict[str, QLabel]] = {}
        names = [("views", "观看"), ("likes", "点赞"), ("coins", "投币"), ("follows", "关注")]
        for idx, (key, text) in enumerate(names, start=1):
            task_grid.addWidget(QLabel(text), idx, 0)
            s = QLabel("0")
            sk = QLabel("0")
            f = QLabel("0")
            r = QLabel("0.00%")
            task_grid.addWidget(s, idx, 1)
            task_grid.addWidget(sk, idx, 2)
            task_grid.addWidget(f, idx, 3)
            task_grid.addWidget(r, idx, 4)
            self.task_rows[key] = {"success": s, "skip": sk, "failure": f, "rate": r}

        layout.addLayout(top_layout)
        layout.addWidget(mode_box)
        layout.addLayout(action_layout)
        layout.addWidget(stats_box)
        layout.addWidget(task_stats_box)
        log_box = QGroupBox("运行日志")
        log_layout = QVBoxLayout(log_box)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        log_layout.addWidget(self.log_view)
        layout.addWidget(log_box)

        self.btn_start.clicked.connect(self.start_worker)
        self.btn_stop.clicked.connect(self.stop_worker)
        self.btn_save.clicked.connect(self.save_current_config)
        self.btn_export_log.clicked.connect(self.export_logs)
        self.license_show.toggled.connect(self._toggle_license_echo)
        self.license_key.textChanged.connect(self._update_license_status)
        self.license_key.editingFinished.connect(self._save_config_quiet)
        self.license_check_url.editingFinished.connect(self._save_config_quiet)

    def _load_from_config(self, cfg: AppConfig) -> None:
        self.site_user.setText(cfg.site_username)
        self.site_pwd.setText(cfg.site_password)
        self.bili_user.setText(cfg.bili_username)
        self.bili_pwd.setText(cfg.bili_password)
        self.license_key.setText(cfg.license_key)
        self.license_check_url.setText(cfg.license_check_url)
        self._update_license_status()
        self.mode_views.setChecked(cfg.mode_views)
        self.mode_likes.setChecked(cfg.mode_likes)
        self.mode_coins.setChecked(cfg.mode_coins)
        self.mode_follows.setChecked(cfg.mode_follows)
        self.rounds.setValue(cfg.rounds)
        self.watch_seconds.setValue(cfg.watch_seconds)
        self.like_wait_seconds.setValue(cfg.like_wait_seconds)
        self.manual_verify_wait.setValue(cfg.manual_verify_wait)
        self.enable_random_rest.setChecked(cfg.enable_random_rest)
        self.skip_bili_login.setChecked(cfg.skip_bili_login)

    def _to_config(self) -> AppConfig:
        return AppConfig(
            site_username=self.site_user.text().strip(),
            site_password=self.site_pwd.text().strip(),
            bili_username=self.bili_user.text().strip(),
            bili_password=self.bili_pwd.text().strip(),
            license_key=self.license_key.text().strip(),
            license_check_url=self.license_check_url.text().strip(),
            mode_views=self.mode_views.isChecked(),
            mode_likes=self.mode_likes.isChecked(),
            mode_coins=self.mode_coins.isChecked(),
            mode_follows=self.mode_follows.isChecked(),
            rounds=self.rounds.value(),
            watch_seconds=self.watch_seconds.value(),
            like_wait_seconds=self.like_wait_seconds.value(),
            manual_verify_wait=self.manual_verify_wait.value(),
            enable_random_rest=self.enable_random_rest.isChecked(),
            skip_bili_login=self.skip_bili_login.isChecked(),
        )

    def _append_log(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{ts}] {text}")

    def _save_config_quiet(self) -> None:
        cfg = self._to_config()
        save_config(CONFIG_PATH, cfg)

    def _toggle_license_echo(self, checked: bool) -> None:
        self.license_key.setEchoMode(QLineEdit.Normal if checked else QLineEdit.Password)

    def _update_license_status(self, *_args, exp_ts: int | None = None) -> None:
        key = self.license_key.text().strip()
        if not key:
            self.license_status.setText("授权状态：未填写")
            return
        if exp_ts is None:
            ok, exp_ts, reason = verify_license(key)
        else:
            ok, _, reason = True, exp_ts, ""
        if not ok:
            self.license_status.setText(f"授权状态：无效（{reason}）")
            return
        remaining_days = max(0, int((exp_ts - time.time()) // 86400))
        expires_at = datetime.fromtimestamp(exp_ts).strftime("%Y-%m-%d %H:%M:%S")
        self.license_status.setText(f"授权状态：有效，剩余 {remaining_days} 天（到期 {expires_at}）")

    def _update_stats(self, stats: dict) -> None:
        total = stats.get("total", {})
        success = int(total.get("success", 0))
        skip = int(total.get("skip", 0))
        failure = int(total.get("failure", 0))
        total_n = success + skip + failure
        total_rate = (success / total_n * 100) if total_n else 0.0

        self.success_label.setText(str(success))
        self.skip_label.setText(str(skip))
        self.failure_label.setText(str(failure))
        self.total_rate_label.setText(f"{total_rate:.2f}%")

        task_stats = stats.get("tasks", {})
        for key, labels in self.task_rows.items():
            part = task_stats.get(key, {})
            s = int(part.get("success", 0))
            sk = int(part.get("skip", 0))
            f = int(part.get("failure", 0))
            n = s + sk + f
            rate = (s / n * 100) if n else 0.0
            labels["success"].setText(str(s))
            labels["skip"].setText(str(sk))
            labels["failure"].setText(str(f))
            labels["rate"].setText(f"{rate:.2f}%")

    def _refresh_qr_preview(self) -> None:
        if not QR_IMAGE_PATH.exists():
            self._qr_last_mtime = None
            self._qr_last_update_ts = None
            self.qr_label.setText("暂无二维码")
            self._update_qr_status()
            return
        try:
            mtime = QR_IMAGE_PATH.stat().st_mtime
        except OSError:
            return
        if self._qr_last_mtime is None or mtime > self._qr_last_mtime:
            self._qr_last_mtime = mtime
            self._qr_last_update_ts = time.time()
            self._append_log("二维码已更新，请扫码。")
        pixmap = QPixmap(str(QR_IMAGE_PATH))
        if pixmap.isNull():
            return
        size = self.qr_label.size()
        self.qr_label.setPixmap(pixmap.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self._update_qr_status()

    def _update_qr_status(self) -> None:
        if not QR_IMAGE_PATH.exists():
            self.qr_status.setText("二维码状态：未生成")
            return
        if not self._qr_last_update_ts:
            self.qr_status.setText("二维码状态：检测中")
            return
        waited = int(max(0.0, time.time() - self._qr_last_update_ts))
        updated_at = datetime.fromtimestamp(self._qr_last_update_ts).strftime("%H:%M:%S")
        self.qr_status.setText(f"二维码更新时间：{updated_at} | 已等待：{waited} 秒")

    def save_current_config(self) -> None:
        cfg = self._to_config()
        save_config(CONFIG_PATH, cfg)
        self._append_log("配置已保存。")

    def export_logs(self) -> None:
        default_name = f"运行日志_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        result = QFileDialog.getSaveFileName(
            self,
            "导出运行日志",
            str(Path(default_name).resolve()),
            "Log Files (*.log);;Text Files (*.txt)",
        )
        if isinstance(result, (list, tuple)):
            file_path = result[0] if result else ""
        else:
            file_path = str(result or "")
        if not file_path:
            return
        Path(file_path).write_text(self.log_view.toPlainText(), encoding="utf-8")
        self._append_log(f"日志已导出：{file_path}")

    def start_worker(self) -> None:
        cfg = self._to_config()
        if not (cfg.mode_views or cfg.mode_likes or cfg.mode_coins or cfg.mode_follows):
            QMessageBox.warning(self, "提示", "请至少勾选一个任务类型。")
            return
        ok, exp_ts, reason = verify_license(cfg.license_key)
        if not ok:
            QMessageBox.warning(self, "授权无效", f"授权密钥无效或过期：{reason}")
            return
        if cfg.license_check_url:
            ok_online, exp_online, reason_online = verify_license_online(cfg.license_key, cfg.license_check_url)
            if not ok_online:
                QMessageBox.warning(self, "授权无效", f"在线校验失败：{reason_online}")
                return
            if exp_online > 0:
                exp_ts = exp_online
        self._update_license_status(exp_ts=exp_ts)
        save_config(CONFIG_PATH, cfg)
        options = EngineOptions(
            site_username=cfg.site_username,
            site_password=cfg.site_password,
            bili_username=cfg.bili_username,
            bili_password=cfg.bili_password,
            license_key=cfg.license_key,
            license_check_url=cfg.license_check_url,
            mode_views=cfg.mode_views,
            mode_likes=cfg.mode_likes,
            mode_coins=cfg.mode_coins,
            mode_follows=cfg.mode_follows,
            rounds=cfg.rounds,
            watch_seconds=cfg.watch_seconds,
            like_wait_seconds=cfg.like_wait_seconds,
            manual_verify_wait=cfg.manual_verify_wait,
            enable_random_rest=cfg.enable_random_rest,
            profile_dir=cfg.profile_dir,
            skip_bili_login=cfg.skip_bili_login,
        )
        self.stop_event = Event()
        self.worker = WorkerThread(options, self.stop_event)
        self.worker.log_signal.connect(self._append_log)
        self.worker.stats_signal.connect(self._update_stats)
        self.worker.finished_signal.connect(self._on_worker_finished)
        self.worker.start()
        self._update_stats(
            {
                "total": {"success": 0, "skip": 0, "failure": 0},
                "tasks": {
                    "views": {"success": 0, "skip": 0, "failure": 0},
                    "likes": {"success": 0, "skip": 0, "failure": 0},
                    "coins": {"success": 0, "skip": 0, "failure": 0},
                    "follows": {"success": 0, "skip": 0, "failure": 0},
                },
            }
        )
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self._append_log("任务启动。")

    def stop_worker(self) -> None:
        if self.worker and self.worker.isRunning():
            self.stop_event.set()
            self._append_log("正在停止，请稍候...")

    def _on_worker_finished(self, message: str) -> None:
        self._append_log(message)
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.worker = None


def run_gui() -> None:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
