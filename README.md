<div align="center">

<img src="docs/images/logo.svg" width="96" height="96" alt="SplitPaste 标志">

# SplitPaste

**复制一行，按字段逐项填进多个输入框的 Windows 拆分粘贴工具**

[![最新版本](https://img.shields.io/github/v/release/SpacePandass/SplitPaste?sort=semver&label=%E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC&color=5545D9)](https://github.com/SpacePandass/SplitPaste/releases/latest)
[![下载量](https://img.shields.io/github/downloads/SpacePandass/SplitPaste/total?label=%E4%B8%8B%E8%BD%BD%E9%87%8F&color=08745D)](https://github.com/SpacePandass/SplitPaste/releases)
[![平台](https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-Windows%2010%20%2F%2011%20(x64)-0078D4)](#-系统要求)
[![UI](https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white)](requirements.txt)
[![许可证](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-GPL--3.0-5545D9.svg)](LICENSE)

[特性](#-特性) · [下载](#-下载) · [快捷键](#-快捷键) · [文档](#-文档) · [从源码构建](#-从源码构建)

</div>

<p align="center">
  <img src="docs/splitpaste-overview.png" alt="SplitPaste 主窗口界面示例，使用虚构数据">
</p>

SplitPaste 是一款面向 Windows 桌面的轻量级悬浮剪贴板拆分工具。复制一行包含多个字段的文本后，SplitPaste 自动将其拆分为独立卡片，点选或按快捷键即可依次粘贴进目标表单，并在每项粘贴后自动发送跳格键（默认 `Tab`）。无需安装或解压，直接运行单文件 EXE 即可使用。

## ✨ 特性

<table>
<tr>
<td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/features/split-paste-dark.svg"><img src="docs/images/features/split-paste-light.svg" width="390" alt="复制一行文本后拆成三张卡片，逐项粘贴到表单并自动发送 Tab 跳格"></picture><br><b>智能拆分与逐项粘贴</b>：按逗号、分号、空格、Tab 或换行自动拆成卡片，点击卡片或按 <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd> 依次录入表单并自动跳格（支持 <code>Tab</code> / <code>Enter</code> / <code>↓</code> / <code>→</code> / 无）。</td>
<td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/features/custom-delimiters-dark.svg"><img src="docs/images/features/custom-delimiters-light.svg" width="390" alt="启用自定义分隔符 || 和 -->，按完整匹配将文本拆分为多张卡片"></picture><br><b>自定义分隔符与快速预设</b>：支持多字符完整匹配（长分隔符优先）与逐字符批量添加，每个自定义分隔符拥有独立开关，内置键值对、逗号、Tab 快速预设。</td>
</tr>
<tr>
<td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/features/excel-grid-dark.svg"><img src="docs/images/features/excel-grid-light.svg" width="390" alt="在 SplitPaste 网格中选中单元格区域后，松开自动粘贴写入 Excel 工作表并保留前导零"></picture><br><b>Excel 选区网格写入</b>：自动识别桌面版 Excel 连续单元格，悬浮窗内选中单元格区域后直接自动粘贴写入工作表，保留前导零并拦截合并单元格误覆（亦可在设置中按需开启覆盖预览）。</td>
<td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/features/local-ocr-dark.svg"><img src="docs/images/features/local-ocr-light.svg" width="390" alt="截图进入剪贴板后，本机离线 OCR 自动识别并直接展开为多张可逐项粘贴的文本卡片"></picture><br><b>本地图片 OCR 与校改</b>：支持图片缩略图与文件组卡片，截图进入剪贴板后自动调用本地离线 OCR（Windows / RapidOCR）识别文字并直接拆卡，支持校改重拆，数据不上传云端。</td>
</tr>
<tr>
<td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/features/edge-dock-dark.svg"><img src="docs/images/features/edge-dock-light.svg" width="390" alt="SplitPaste 贴边隐藏在屏幕右侧，鼠标移至边缘影子时滑出，移出后自动收回"></picture><br><b>左右贴边隐藏</b>：一键贴靠显示器左侧或右侧，收起为极窄边缘影子不遮挡工作区；支持悬停展开或防误触点击展开，多显示器接缝不误触发。</td>
<td width="50%" valign="top"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/features/themes-dark.svg"><img src="docs/images/features/themes-light.svg" width="390" alt="在默认浅色、默认深色与粉黛速写背景模糊主题间即时切换预览"></picture><br><b>内置主题与自定义外观</b>：内置浅色、深色与 15 款插画风格预设，支持自定义背景图片、裁剪、不透明度、背景模糊、字体颜色与本地 JSON 主题导入导出。</td>
</tr>
</table>

<table>
<tr>
<td width="50%" valign="top"><b>大文本保护与原文分页</b><br>超长文本（默认超过 10,000 字符或 300 项）自动保留为单张原文卡片，避免界面卡顿，支持分页查看完整原文。</td>
<td width="50%" valign="top"><b>安全粘贴队列与空列保留</b><br>切换目标窗口、外部复制或控件变化时自动停止队列；取消「忽略空条目」时，空列仅发送跳格键以对齐字段。</td>
</tr>
<tr>
<td width="50%" valign="top"><b>常用条目置顶、临时编辑与查找</b><br>支持将高频卡片独立置顶持久保存；按住 <kbd>Alt</kbd> 单击卡片可临时修正当前会话文字而不改原文；支持在历史分组中快速查找定位。</td>
<td width="50%" valign="top"><b>系统托盘与全局热键</b><br>关闭按钮默认最小化到托盘，支持自定义全局快捷键、同步 Windows 剪贴板历史（<kbd>Win</kbd>+<kbd>V</kbd>），无遥测零联网依赖。</td>
</tr>
</table>

<sub>以上为矢量示意动画，深浅外观自动跟随 GitHub 主题切换。</sub>

## 📦 下载

前往 [GitHub Releases](https://github.com/SpacePandass/SplitPaste/releases/latest) 下载最新的 Windows x64 单文件版本 `SplitPaste.exe`，双击即可运行，无需安装或解压。

## 💻 系统要求

- **操作系统**：Windows 10 / Windows 11（64 位）
- **可选组件**：Excel 网格写入需要 Windows 桌面版 Microsoft Excel；高精度 OCR 可在设置内按需安装或离线导入 RapidOCR 资源包

## 🔑 快捷键

| 操作 | 按键 |
| --- | --- |
| 顺序粘贴当前组下一项并跳格 | <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd> |
| 读取剪贴板并唤出窗口 | <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>S</kbd> |
| 粘贴指定卡片并跳格 | 左键单击条目卡片 |
| 切换「已处理 / 未处理」标记 | 右键单击条目卡片 |
| 临时修改当前卡片文字（不改原文） | <kbd>Alt</kbd> + 左键单击卡片 |
| 折叠 / 展开历史分组 | 单击分组标题 |

可在「设置 → 粘贴与快捷键」中自由录制和修改全局组合键。

## 📚 文档

| 文档 | 内容概览 |
| --- | --- |
| [使用指南](docs/usage.md) | 30 秒上手、图片与 OCR、自定义拆分、Excel 网格、左右贴边与常见问题 |
| [隐私与安全](docs/privacy-and-security.md) | 剪贴板数据存储边界、本地离线 OCR 校验机制与权限说明 |
| [自定义主题](docs/custom-themes.md) | 背景图外观设置、JSON 主题格式与导入导出说明 |
| [开发说明](docs/development.md) | 源码运行环境、测试命令与 PyInstaller 发布打包流程 |

## 🔧 从源码构建

需要 Python 3.11+ 与 Windows 环境：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 源码运行
python main.py

# 打包发布版 EXE（生成至 .\release\SplitPaste.exe）
.\build.ps1 -OutputDir .\release
```

## 📄 许可证

SplitPaste 依据 [GNU General Public License v3.0](LICENSE) 发布。

<div align="center">
<br>
<sub>SplitPaste · Windows 拆分粘贴工具</sub>
</div>
