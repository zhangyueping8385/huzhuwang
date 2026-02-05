# GUI 原型代码结构

```text
互助网/
├─ docs/
│  ├─ 运行说明-最终用户.md        # 最终用户使用说明
│  ├─ GUI原型结构.md             # 本文件
│  ├─ 第二版.md                  # 任务说明/需求
│  └─ html_snapshots/            # 页面快照（供定位元素参考）
├─ runtime/
│  ├─ bilibili_qr_latest.png     # 最新二维码（自动生成）
│  └─ bilibili_qr_src_latest.txt # 最新二维码 src（自动生成）
├─ run_gui.py                     # GUI 启动入口
├─ 第二版.py                      # 命令行入口（调用模块）
├─ requirements_gui.txt           # GUI/打包依赖
├─ scripts/
│  ├─ package_mac.sh              # macOS 一键打包
│  └─ package_win.bat             # Windows 一键打包
├─ config/
│  ├─ app_config.json             # GUI 持久化配置（自动生成）
│  ├─ selector_rules.json         # 选择器规则（网页变动时优先修改）
│  └─ browser_profile/            # 浏览器会话（自动生成）
└─ huzhu_app/
   ├─ __init__.py
   ├─ config.py                   # 配置模型与读写
   ├─ license.py                  # 授权密钥生成/校验
   ├─ engine.py                   # 自动化核心（可供 GUI/CLI 调用）
   └─ gui.py                      # PySide6 GUI 原型
```

## 模块职责
- `huzhu_app.engine.AutomationEngine`
  - 统一执行四类任务（观看/点赞/投币/关注）
  - 处理登录、弹窗、标题校验、跳过逻辑
  - 随机休息与中断控制
  - 会话复用（固定 `browser_profile`）
- `huzhu_app.gui.MainWindow`
  - 参数输入、启动/停止、日志显示
  - 二维码预览自动刷新
- `huzhu_app.config`
  - 配置持久化（JSON）
