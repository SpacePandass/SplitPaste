# SplitPaste 开发说明

## 项目结构

```text
SplitPaste/
├── main.py                       # 程序入口
├── requirements.txt              # Python 依赖声明
├── splitpaste/
│   ├── __init__.py               # 版本信息
│   ├── app.py                    # 主悬浮窗、系统托盘与动效交互
│   ├── config.py                 # 配置模型与 settings.json 持久化
│   ├── paste_queue.py            # 串行粘贴、延迟跳格与取消
│   ├── history.py                # 剪贴板历史模型与 history.json 持久化
│   ├── media.py                  # 图片快照、文件列表和剪贴板格式
│   ├── ocr.py                    # 图片预处理增强、RapidOCR 与 Windows WinRT OCR 双引擎
│   ├── ocr_pack.py               # 高精度识别资源包国内镜像下载、校验与本地导入
│   ├── ocr_trust.py              # 官方归档、解压器和逐文件 SHA-256 清单
│   ├── logging_setup.py          # 仅记录 ERROR 的轮转文件日志与源码控制台输出
│   ├── excel.py                  # Excel 网格与选区写入
│   ├── edge_dock.py              # 左右贴边隐藏与影子窗口
│   ├── appearance.py             # 自定义外观模型与校验
│   ├── appearance_editor.py      # 外观编辑器、裁剪对话框与预览
│   ├── background.py             # 背景图片渲染、缓存与导入
│   ├── settings_dialog.py        # 分组标签页设置窗口
│   ├── splitter.py               # 多分隔符与自定义分隔符拆分引擎
│   ├── icons.py                  # 窗口、托盘、工具栏图标及 ICO 生成
│   ├── storage.py                # 用户目录、旧数据迁移及原子写入
│   ├── themes.py                 # 内置主题、JSON 主题校验与加载
│   ├── styles.py                 # QSS 样式表渲染
│   └── win_input.py              # Win32 无焦点置顶、SendInput、全局热键与 WinRT 历史读取
└── tests/
    ├── test_config.py            # 配置持久化与热键解析测试
    ├── test_paste.py             # Qt 队列、设置及双进程启动测试
    ├── test_history.py           # 历史记录、去重与系统历史合并测试
    ├── test_storage_themes.py    # 数据迁移与主题导入、回退测试
    ├── test_appearance.py        # 自定义外观配置、渲染与编辑器测试
    ├── test_clipboard_privacy.py # 剪贴板隐私标记测试
    ├── test_ocr.py               # 图片预处理、资源包管理、OCR 与错误日志测试
    └── test_splitter.py          # 文本拆分引擎测试
```

---

## 主题与图标

打开「设置 → 外观与窗口 → 导入主题」即可在程序内查看下方开发指南。点击「打开主题文件夹」可直接管理本机主题。仓库附带 [青岸示例主题](../assets/jade-coast.json)。

在「设置 → 外观与窗口」选择主题，保存后应用到主窗口。标题栏从左到右依次为自动监听、置顶、设置、最小化和关闭。历史卡片用圆圈、箭头、时钟和对勾表示未处理、下一项、等待发送和已处理。

内置主题仅保留默认浅色和深色。旧配置若选用了已移除的主题，启动时会回退到默认浅色，其他有效设置继续保留。

### 自定义外观

进入设置的「自定义外观」，点击「启用自定义」，或在「外观与窗口」选择「自定义」。

- 默认开启「统一外观」，主悬浮窗和设置窗口共用图片、裁剪、不透明度、模糊和字体颜色。
- 关闭统一外观后，可通过「当前编辑」分别调整两个窗口。首次分开时复制统一外观作为起点，再次统一不会删除已保存的独立配置。
- 选择 PNG、JPEG、WebP 或 BMP 本地图片，在「裁剪与定位」中拖动选区、拖动右下角或使用滚轮改变截取范围，也可以输入截取宽高占图片的百分比。
- 「填满」保持比例并裁掉多余部分，「完整显示」保持整个选区可见。右侧预览按对应窗口比例显示背景效果。
- 图片不透明度为 0%～100%，背景模糊为 0～40 px。图片效果独立于窗口透明度，文字和按钮不会被模糊。
- 字体颜色可使用取色器或输入 `#RRGGBB`。控件底色根据字体颜色选择浅色或深色，以保持可读性。
- 点击「保存并应用」后生效，取消编辑保留原配置。图片会复制到用户数据目录下的 `backgrounds` 文件夹，移动原图后仍可使用。背景文件缺失时显示基础背景并提示重新选择。

交互参考 [Windows Terminal 外观设置](https://learn.microsoft.com/en-us/windows/terminal/customize-settings/profile-appearance)与 [JetBrains 背景图片设置](https://www.jetbrains.com/help/idea/setting-background-image.html)。

窗口、托盘与 EXE 使用同一图形。修改图标绘制代码后，在项目根目录运行 `python -m splitpaste.icons` 更新 `assets/SplitPaste.ico`，然后执行 `.\build.ps1` 重新打包。
