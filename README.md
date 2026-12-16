# 预处帮 · YuChuBang

Windows 桌面端的文件预处理工作台。批量改名、批量导出、批量合并、RINEX 切分合并四块已经可用，界面用纯 tkinter 手绘（无第三方 UI 库），打包成单个 exe，双击即用。

当前版本 **v7.8.1** ｜ 适用 Windows 10 / 11 ｜ 全离线运行，数据不出本机

---

## 一、它是做什么的

测绘本职工作里那些"重复点鼠标"的活：几百个质检报告 html 要按编号表改名、成批文件要复制到汇总目录、几十期观测的表格要拼成一张总表、GNSS 静态观测数据要按小时切分再合并。这些原本靠 Python / PowerShell 脚本加手工操作，现在都收进一个界面里。

**核心原则：源文件只读。** 除"直接改名"外，所有操作都是复制副本，跑错了也不会破坏原始数据。

## 二、功能

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| 批量改名 · 自定义改名 | 可用 | 五种规则任选其一：查找替换、加前缀/后缀、截取几位、重新编号、按文件夹模板。表里直接看原文件名 + 一级/二级/三级文件夹 + 新文件名，可手改 |
| 批量改名 · 编号表匹配 | 可用 | 导入 Excel/CSV 编号表，按旧编码匹配后套模板生成新名（`{水库名称}{解算点标号}质检报告`），支持模糊匹配与手工指定行 |
| 批量导出 | 可用 | 按扩展名批量复制副本，可选保留目录层级，带文件清单、进度条、暂停/继续/停止 |
| 批量合并 | 可用 | 同名表格纵向拼成一张（按文件名 / 按文件夹 / 按格式 / 全部一张），自动认表头、按列名对齐、序号重排、加来源列、去重，输出 CSV 或 xlsx；每组前面有 ☑ 可只合并选中的那几组，合并前能预览前 200 行 |
| RINEX 切分合并 | 可用 | 封装 GFZRNX：按小时切分 → 对半合并（按文件名末位分组）/ 全部合并 / 只切分，带运行日志与中止 |
| 格式转换 / 图片处理 / 文件查重 / 批量压缩 | 规划中 | 入口已预留 |

其他：三套界面风格（企业简洁 / Apple / Linear 暗色）、改名整体撤销、操作记录留痕。

## 三、界面

![自定义改名 · 企业简洁风](docs/screenshots/rename_corporate.png)

![批量导出](docs/screenshots/export_corporate.png)

![批量合并](docs/screenshots/merge_corporate.png)

![RINEX 切分合并](docs/screenshots/rinex_corporate.png)

![Linear 暗色风格](docs/screenshots/rename_linear.png)

## 四、使用

### 方式一：直接跑 exe（日常使用）

从 [Releases](../../releases) 下载 `YuChuBang-v7.x.exe`（就是预处帮本体），放到任意目录双击运行。免安装、免 Python 环境。放好后可以把文件名改回 `预处帮.exe`，不影响使用。

配置和操作记录写在 `%APPDATA%\预处帮\`：

- `config.json` —— 上次的目录、扩展名、主题、GFZRNX 路径等
- `操作记录.csv` —— 每次改名/导出的流水，出问题可据此回查

### 方式二：从源码运行

需要 Python 3.10+（自带 tkinter）：

```powershell
cd src
python app.py
```

## 五、目录结构

```
预处帮/
├── src/                     # 全部源码
│   ├── app.py               # 主程序入口：窗口骨架、左侧导航、工作区、主题切换
│   ├── ui_theme.py          # 自绘组件库：按钮、卡片、表格、进度条、弹层
│   ├── themes.py            # 三套风格的主题数据（配色、圆角、行高、字体）
│   ├── ui_module_rename.py  # 批量改名（自定义规则 + 编号表匹配）
│   ├── ui_module_export.py  # 批量导出
│   ├── ui_module_merge.py   # 批量合并
│   ├── ui_module_rinex.py   # RINEX 切分合并
│   ├── ui_module_blank.py   # 规划中功能的占位页
│   ├── core_ops.py          # 扫描、改名、导出、撤销、配置读写
│   ├── core_base.py         # 编号表解析与匹配
│   ├── core_match_fast.py   # 匹配的加速实现（结果与 core_base 一致）
│   ├── core_merge.py        # 表格合并：编码识别、表头判定、列名对齐、xlsx 手写
│   ├── core_rinex.py        # GFZRNX 调用的封装
│   ├── icon.ico             # 程序图标（16~256 全套）
│   └── icon_1024.png        # 图标源文件
├── docs/screenshots/        # 界面截图
├── 使用说明.md               # 面向使用者的完整手册
├── CHANGELOG.md             # 版本记录
├── build.ps1                # 一键打包
└── requirements-build.txt   # 打包依赖（程序本身只用标准库）
```

## 六、打包

一条命令：

```powershell
.\build.ps1
```

脚本会自动找 Python、检查 PyInstaller、读取 `src\app.py` 里的 `VERSION`，在根目录产出 `预处帮.exe`。首次使用先装依赖：

```powershell
python -m pip install -r requirements-build.txt
```

GFZRNX 是第三方程序，不随仓库分发。在 RINEX 页点「选择…」指向本机的 `gfzrnx*.exe`，路径会记进配置。

## 七、版本

见 [CHANGELOG.md](CHANGELOG.md)。版本号只在 `src/app.py` 的 `VERSION` 常量里维护，打包出的 exe 标题栏显示同一个号。

## 八、许可

内部工具，未附开源许可。如需对外发布，请先补充 LICENSE。
