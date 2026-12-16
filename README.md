# SplitPaste

SplitPaste 是一款 Windows 剪贴板工具。复制一行或一段内容，它会把文本拆成可点击的卡片，方便逐项填写表单，不必反复切换窗口。

- **拆分与顺序粘贴**：支持逗号、Tab、换行和自定义分隔符。可以点击卡片，也可以用快捷键按当前批次逐项粘贴，并在每项后跳到下一格。
- **Excel 网格**：把复制的单元格显示成可选区域，写入前可预览目标工作表、覆盖范围和将清空的单元格。
- **图片与文件**：可保留并粘贴原图和文件，也可识别图片中的文字，校对后再拆分。
- **悬浮窗口**：支持左右贴边、悬停或点击展开，以及托盘唤出。
- **剪贴板控制**：自动监听可暂停，历史保存可选，支持自定义主题。

适用于 Windows 10 / 11 x64。[下载 Windows 版](https://github.com/SpacePandass/SplitPaste/releases/latest)

<!-- Built-in theme help: preserve the heading and section delimiter for the application.
## 自定义主题开发

### 从示例开始

1. 点击「另存示例…」，把青岸 JSON 保存到主题文件夹以外的位置。用文本编辑器打开，先修改 `id` 和 `name`，再调整色板。
2. 保存为 UTF-8 编码的 JSON，大小不超过 64 KB。点击「选择 JSON 文件…」导入并预览。点击「保存并应用」后主窗口生效，取消设置仍会保留已导入文件。
3. 需要修改已有主题时，点击「打开主题文件夹」，编辑其中的 `theme-主题ID.json`，再重新打开设置并保存应用。导入不会覆盖重名 ID。

### 文件结构

- **id** 是唯一标识。以小写英文字母开头，最多 48 个字符，只能用小写英文字母、数字、下划线和短横线。不能与内置或已导入主题重复。
- **name** 是下拉列表中的显示名，支持中文，长度为 1 到 48 个可打印字符。
- **variant** 可省略。默认 `standard` 使用标准布局，`islands` 使用一体化标题栏和圆角分组。
- **palette** 必须保留下表的全部 20 个字段，不能增删。颜色使用六位十六进制 `#RRGGBB`。不支持透明度、QSS 或脚本。

### 色板字段

| 字段 | 用途 |
| --- | --- |
| canvas / panel | 窗口底色、面板背景 |
| ink / muted | 正文、次要文字 |
| edge / scroll | 边框和网格线、滚动条 |
| accent / on | 主按钮背景、按钮上的文字和图标 |
| hover / strong / pressed | 普通悬停、主按钮悬停、按下状态 |
| tint / active / outline | 选中背景、高亮文字、描边 |
| mint / done | 已粘贴及 Excel 选区背景、完成标记和选区边框 |
| waiting / queued | 待粘贴背景、待粘贴文字 |
| rose / danger | 删除及关闭按钮的悬停背景、警示文字 |

### 完整示例

```json
{
  "id": "jade_coast",
  "name": "青岸",
  "variant": "islands",
  "palette": {
    "canvas": "#EDF4F3",
    "panel": "#FFFFFF",
    "ink": "#153437",
    "muted": "#4E696C",
    "edge": "#CCDEDC",
    "hover": "#DFEFEC",
    "accent": "#006E67",
    "strong": "#005D58",
    "pressed": "#004945",
    "on": "#FFFFFF",
    "tint": "#D8F1EB",
    "outline": "#56A99B",
    "active": "#005E58",
    "done": "#27643E",
    "mint": "#DEF3E5",
    "danger": "#B53249",
    "rose": "#FCE3E9",
    "scroll": "#A7C6C2",
    "queued": "#845418",
    "waiting": "#FFF1D7"
  }
}
```

### 调试与恢复

优先检查正文与面板、按钮文字与强调色之间的对比度，再核对选中、排队、完成三种卡片状态和 Excel 选区。主题只在本机加载，默认目录为 `%APPDATA%\SplitPaste\themes`。启动或重新打开设置会重新扫描。若主题文件损坏或缺失，程序会提示并回退到白色主题。

## End of built-in theme help
-->
