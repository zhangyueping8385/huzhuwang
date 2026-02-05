# 点点网自动化助手

面向 `https://idiandian.xyz` 的自动化助手，支持 **观看 / 点赞 / 投币 / 关注** 任务，提供 GUI 与命令行两种入口。

## 功能特性
- 多任务：观看 / 点赞 / 投币 / 关注，可多选执行
- B站登录：
  - 自动保存最新二维码（用于扫码登录）
  - 账号密码登录（验证码需人工处理）
- 随机休息：每运行 20-30 分钟，随机休息 1-3 分钟
- 会话复用：默认使用 `config/browser_profile` 保存会话，减少重复登录
- 任务统计：总计 + 分任务成功率
- 日志导出：一键导出运行日志
- GUI 置顶：始终位于浏览器上方
- 授权密钥：需要有效密钥才能启动任务（可设过期时间）
- 在线校验：可选配置校验 URL（无服务端时可留空）

## 目录结构
```text
互助网/
├─ docs/
│  ├─ 运行说明-最终用户.md
│  ├─ GUI原型结构.md
│  ├─ 第二版.md
│  └─ html_snapshots/            # 页面快照（元素定位参考）
├─ runtime/                      # 运行时产物（自动生成）
│  ├─ bilibili_qr_latest.png
│  └─ bilibili_qr_src_latest.txt
├─ config/
│  ├─ app_config.json
│  ├─ selector_rules.json        # 选择器规则（网页变动时优先修改）
│  └─ browser_profile/
├─ huzhu_app/                    # 核心模块
├─ scripts/                      # 打包脚本
├─ run_gui.py                    # GUI 入口
├─ 第二版.py                      # CLI 入口
├─ requirements_gui.txt
└─ README.md
```

## 快速开始（GUI 推荐）
1. 安装依赖：
   ```bash
   python -m pip install -r requirements_gui.txt
   ```
2. 启动 GUI：
   ```bash
   python run_gui.py
   ```
3. 在界面填写账号、勾选任务后点击“启动”。

## 授权密钥（必须）
1. 生成授权密钥（开发者执行）：
   ```bash
   # 请在项目根目录执行
   python scripts/gen_license.py --days 30
   ```
   或指定过期时间：
   ```bash
   # 请在项目根目录执行
   python scripts/gen_license.py --exp "2026-12-31 23:59:59"
   ```
2. 在 GUI 的“授权密钥”输入框中填写该密钥后再启动。

> 注意：发版前请在 `huzhu_app/license.py` 中修改 `DEFAULT_SECRET` 为你自己的随机字符串，生成密钥必须与校验使用同一 secret。

## 在线校验（可选）
- 在 GUI 中填写“在线校验URL”即可启用在线校验。
- 返回格式示例（JSON）：
  ```json
  {"ok": true, "exp": 1767225599, "reason": ""}
  ```
- 不需要在线校验时留空即可，仅使用本地校验。

## 命令行用法（可选）
```bash
python 第二版.py --all-modes
```
常用参数：
- `--watch-seconds`：观看等待（默认 29 秒）
- `--manual-verify-wait`：验证码等待（默认 60 秒）
- `--profile-dir`：会话目录（默认 `config/browser_profile`）

## 二维码与登录说明
- 最新二维码输出到：
  - `runtime/bilibili_qr_latest.png`
  - `runtime/bilibili_qr_src_latest.txt`
- GUI 中会提示二维码更新时间与已等待秒数。
- 账号密码登录遇到验证码时，需要人工完成。

## 规则配置化说明
- 页面选择器已集中到 `config/selector_rules.json`。
- 当网页结构变化时，优先修改该文件，无需改代码即可适配。

## 打包（macOS / Windows）
- macOS：
  ```bash
  bash scripts/package_mac.sh
  ```
- Windows：
  ```bat
  scripts\package_win.bat
  ```

## 备注
- 请遵守目标网站与 B 站的使用规则。
- 若页面结构变化导致元素定位失败，可参考 `docs/html_snapshots/` 进行更新。
