---
name: sync-huskarui
description: "将 PyHuskarUI 同步到 HuskarUI C++ 上游最新版本：默认使用本机 `./../HuskarUI`，用户明确要求时也可从 GitHub（https://github.com/mengps/HuskarUI）临时克隆同步；复制可直接兼容的 .agents、QML、资源、着色器、设计器与 Gallery 文件，把新增或变更的 src/cpp、gallery/cpp 代码按 PySide6 惯例移植，更新版本号，并运行 uv run format/init/gendocs 重新生成资源、类型存根和文档。只要用户提到同步/更新/升级 HuskarUI、拉取上游组件、对齐上游版本、把某个 C++ 组件移植到 PyHuskarUI，或处理 HuskarUI 新版本带来的变更，就必须使用本技能，即使用户没有明确说出“同步”二字。"
---

# 从 HuskarUI 同步到 PyHuskarUI

本仓库是上游 C++ 仓库的 PySide6 移植版。同步分两条线：

- **兼容资产**：QML、资源、着色器、设计器元数据、Gallery QML/图片/主题直接复制。
- **不兼容部分**：`src/cpp` 与 `gallery/cpp` 的 C++ 代码要按 PySide6 惯例移植。

顺序很重要：先复制、再移植、最后统一运行生成命令。`uv run init` 会把新文件登记进 qrc/qmldir 并重建类型信息；`uv run gendocs` 会重建文档。顺序颠倒会漏文件。

## 上游来源

- **默认（用户未明确指定来源）**：本机 `./../HuskarUI`（相对本仓库根目录）。
- **用户明确要求从 GitHub 上游同步**：把 `--upstream` 设为 `https://github.com/mengps/HuskarUI`。脚本会用 `git clone` 把上游默认分支克隆到系统临时目录，同步读取完成后自动清理；不会修改本机 `./../HuskarUI`。
- 用户给出其他本机路径或 Git URL 时以用户给出的为准；`--upstream` 同时接受本地路径和 HTTP(S)/SSH Git URL。
- 本仓库：当前工作目录（`./`）。所有命令都在本仓库根目录执行。
- 默认本机来源不会联网，也不会 `fetch`/`pull` 本机上游；只有用户明确要求 GitHub/URL 时才联网。用户所说的“最新代码”，本机来源指该目录当前内容，Git URL 来源指克隆时的默认分支 `HEAD`。
- 从 URL 同步需要本机有 `git` 且能访问网络。克隆失败时报告错误并停止，不要自动回退到本机 `./../HuskarUI`（两者版本可能不一致）。

## 1. 预览同步计划

```bash
# 默认：本机 ./../HuskarUI
python .agents/skills/sync-huskarui/scripts/sync_assets.py --dry-run

# 用户明确要求从 GitHub 同步时
python .agents/skills/sync-huskarui/scripts/sync_assets.py \
    --upstream https://github.com/mengps/HuskarUI --dry-run
```

上游或本仓库路径不同时，加 `--upstream <本地路径或 Git URL>` / `--repo <路径>`。覆盖文件较多时加 `--verbose` 可列出全部文件名。

`--upstream` 传 URL 时会在每次运行时临时克隆，并在脚本退出时清理；所以 dry-run 和 apply 要各自带上同一个 URL，不要把临时的克隆路径复用到下一条命令。

脚本会一次性给出：

- 上游与本地版本号、本地版本之后的所有 `changelogs/*.md`；
- 上次同步 tag 之后 `src/cpp`、`gallery/cpp` 等目录的 git 变更，以及上游删除/重命名的文件；
- 每个目录映射的新增、覆盖、本地独有文件；
- 缺失的 Python 实现、`extract_docs.py` 未登记的组件、`hustheme.py` 缺少的主题枚举、`husapp.py` 漏掉的 import。

先读这份输出，再读脚本列出的最新 changelog 文件（默认位于 `./../HuskarUI/changelogs/v<版本>-beta.md`；Git URL 来源位于临时克隆目录；更早的版本可能是 `-alpha`），列出新增组件、新主题 token、行为变更。若上游工作区有未提交改动，脚本会提示，git 变更列表可能不完整。

## 2. 复制兼容资产

确认计划无误后执行：

```bash
python .agents/skills/sync-huskarui/scripts/sync_assets.py --apply
```

如果步骤 1 用的是 GitHub URL，这里也要带同一个 `--upstream <URL>`。

映射表（脚本已内置，改动时两边同步）：

| 上游 HuskarUI | 本仓库 PyHuskarUI |
| --- | --- |
| `.agents/` | `.agents/` |
| `src/imports/` | `pyhuskarui/src/pyhuskarui/qml/HuskarUI/Basic/` |
| `src/resources/` | `pyhuskarui/src/pyhuskarui/resources/` |
| `src/shaders/` | `pyhuskarui/src/pyhuskarui/shaders/` |
| `src/designer/` | `pyhuskarui/src/pyhuskarui/qml/HuskarUI/Basic/designer/` |
| `gallery/ui/` | `gallery/qml/` |
| `gallery/images/` | `gallery/images/` |
| `gallery/shaders/` | `gallery/shaders/` |
| `gallery/theme/` | `gallery/theme/` |

`gallery/ui` 只映射一次（旧版同步规则里重复列了两次，是笔误）。从 HuskarUI 0.7.0.2 起 Gallery QML 位于 `gallery/ui`（旧版本是 `gallery/qml`），本仓库目标目录始终是 `gallery/qml`；如果上游是 0.7.0.2 之前的 checkout，把脚本里这条映射的源改成 `gallery/qml`。

复制语义：

- **覆盖 + 新增，绝不镜像删除。** 本仓库有上游没有的文件，例如 `qml/HuskarUI/Basic/HusRectangleInternal.qml`、生成的 `qmldir`、几个图标，以及本技能自身。脚本会列出“本地独有文件”，逐个判断保留还是删除。
- **上游删除的文件不会自动消失。** 脚本会打印“上游已删除”，确认后手动删除本地对应文件，否则旧页面/旧组件仍会被 `init` 打进 qrc。
- 上游 QML 的 MIT 许可证头不用手工处理：`uv run init` 的 `replace_license` 会把前 22 行替换成 PyHuskarUI 的 Apache 头。如果上游改了许可证头长度，`init` 后抽查一个文件确认头部完整。

复制 `.agents/` 时注意：

- `.agents/skills/huskarui/guide.metainfo.json` 会被上游（C++）版本覆盖，**必须**在最后运行 `uv run gendocs` 才会变回本仓库的 Python 元数据。
- `.agents/skills/huskarui/SKILL.md`、`qmlpreviewer/SKILL.md`、两个 README 和 `query_metainfo.py` 都会被上游版本覆盖。上游的 `qmlpreviewer` 已改用 Qt 6 `qml` 的 `preview_qml.py`；确认新流程可用后，删除本地遗留的 `capture_qmlscene_to_clipboard.ps1`。
- 仓库根 `README.md` / `README-zh_CN.md` 里关于预览流程的描述可能因此变旧，需要时一并更新。

## 3. 移植不兼容部分

先读 [references/conversion.md](references/conversion.md)，里面有逐文件映射、PySide6 绑定惯例和检查清单。要点：

- `src/cpp` 新增或变更的组件，移植到 `pyhuskarui/src/pyhuskarui` 对应目录；类名、QML 类型名、属性名、信号名、函数名保持与 C++ 一致。
- 新模块必须在 `pyhuskarui/src/pyhuskarui/husapp.py` 中 import，否则 `@QmlElement` 不会注册，QML 运行时才报 “is not a type”。
- 新组件要在 `utils/src/utils/extract_docs.py` 的 `sources_table` 增加一条，否则生成的文档没有源文件引用。当前还缺 `HusGroupBox`、`HusImagePreviewPanel`、`HusLiquidGlass`、`HusSegmented`、`HusSplitView`，本次同步顺手补齐；历史键 `HusGroup` 应改为指向 `HusGroupBox.qml` 或删除。
- 新增带主题的组件，除了主题 JSON 随 `src/resources` 自动复制，还要在 `pyhuskarui/src/pyhuskarui/theme/hustheme.py` 补 `Component` 枚举、`HusXxxChanged` 信号和对应 `@Property(dict, ...)`。
- `qquickabstractspinbox`、`qquickdoublespinbox`、`qqmlabstractcolumnmodel`、`qqmltreemodel`、`qqmltreerow` 是低版本 Qt 的兼容实现，**不移植**。如果上游提高了 Qt 最低版本，只更新 `pyhuskarui/pyproject.toml` 的 `pyside6>=`。
- `src_impl/` 的 `HusWindowAgent` **无法通过转换生成**：明确忽略，不复制、不移植，同步脚本的 git 变更列表也不包含 `src_impl/`。`controls/huswindowagent.py` 是本地手写实现，除非用户明确要求，不要因为同步去改它。
- 上游 `utils/`（文档流水线）与本地 `utils/` 不是一一对应，只把它的变更当作线索，用来发现文档生成逻辑是否需要同步；不要直接覆盖本地 `utils/`。
- `gallery/cpp` 的 `main.cpp`、`customtheme`、`themeswitchitem` 分别对应 `gallery/main.py`、`gallery/customtheme.py`、`gallery/themeswitchitem.py`；新增 QML 单例类要在 `gallery/main.py` 中 import。`creator`、`datagenerator` 本地尚未移植，保持现状，除非用户明确要求。注意 `main.cpp` 里的资源 URL 是按上游路径写的（例如 `qrc:/Gallery/ui/Gallery.qml`），本地对应 `qrc:/Gallery/qml/Gallery.qml`，不能照抄。
- 不要手改生成物：`*.pyi`、`*_rc.py`、`*.qrc`、`qmldir`、`metadata.json`、`plugins.qmltypes`、`docs/` 都由后面的命令重建。

### 仓库级资源（changelogs）

上游从 0.7.0.2 起新增了历史记录页 `gallery/ui/Home/HistoryPage.qml`，它通过 `HusApi.readFileToString` 读取：

- `:/changelogs/index.json`，格式为 `{"items": ["v0.1.7-alpha.md", "v0.7.0.2-beta.md", ...]}`，按文件名排序；
- `:/changelogs/<file>.md`。

本仓库的 `uv run init` 不会自动生成这两个资源。首次遇到时做一次性接入：

1. 复制上游 `changelogs/*.md` 到 `gallery/changelogs/`（只需首次；以后随版本增加）。
2. 在 `utils/src/utils/__init__.py` 的 `init()` 里，紧挨现有 `gen_qrc(...)` 调用，生成索引并把目录编入 qrc，使资源可从 `:/changelogs/...` 读取：
   ```python
   changelogs = gallery / "changelogs"
   if changelogs.is_dir():
       items = ", ".join(f'"{p.name}"' for p in sorted(changelogs.glob("*.md")))
       (changelogs / "index.json").write_text(f'{{"items": [{items}]}}', encoding="utf-8")
       gen_qrc(changelogs, "/")
   ```
   现有的 `update_qrcs(gallery)` 会顺带把 `gallery/changelogs.qrc` 编译成 `gallery/changelogs_rc.py`。注意 `gen_qrc` 的 `<file>` 是相对 `gallery/` 写的 `changelogs/index.json`，所以前缀必须传 `/`，最终资源路径才是 `:/changelogs/index.json`；传 `/changelogs` 会变成 `:/changelogs/changelogs/index.json`，历史页读不到。
3. 在 `gallery/main.py` 的 `import images_rc` / `import shaders_rc` 旁边加 `import changelogs_rc`，否则 qrc 不会注册。
4. 重新 `uv run init`，确认 `gallery/changelogs_rc.py` 生成、`gallery/changelogs.qrc` 的前缀为 `/` 且文件条目以 `changelogs/` 开头，历史页能列出条目并显示内容。

如果用户不需要历史页，可以跳过这一步并在汇报里说明；但不要只复制页面却留下空数据。

## 4. 更新版本号

把 `pyhuskarui/src/pyhuskarui/__init__.py` 的 `__version__` 改成上游四段版本号（`MAJOR.MINOR.PATCH.TWEAK`）。只有上游提高 Qt 要求时才改 `pyside6>=`。README 里的版本描述不是必改项；除非用户要求，否则不要顺手改文案。

## 5. 运行生成命令

在仓库根目录依次执行，**每一步都要读输出，不能只看进程是否结束**：

```bash
uv run format
uv run init
uv run gendocs
```

`utils/src/utils/__init__.py` 里的 `uv_run` 只打印错误、不抛异常，所以命令“跑完了”不等于成功。检查输出中的 `error` / `failed`，并确认关键步骤出现 `successfully:`：

- `init`：`pyside6-qsb`（着色器）、`pyside6-rcc`（qrc）、`pyside6-metaobjectdump` / `pyside6-qmltyperegistrar`（qmltypes）、`stubgen`（.pyi），以及 `replace_license`。
- `gendocs`：删除并重建 `docs/` 与 `.agents/skills/huskarui/guide.metainfo.json`。

任一步失败都要先修好再继续；例如 qsb 失败，运行时才会崩。

## 6. 验证与汇报

按顺序检查：

1. `git status --short` 与 `git diff --stat`：改动应集中在下面这些位置，没有意外文件。
2. 许可证：`grep -rl "MIT License" pyhuskarui/src/pyhuskarui/qml gallery/qml` 应无结果。
3. 组件覆盖：上游 `src/imports/*.qml` 的每个文件都在 `pyhuskarui/src/pyhuskarui/qml/HuskarUI/Basic` 有对应文件；上游删除的组件已处理。
4. 文档：新组件出现在 `docs/` 和 `.agents/skills/huskarui/guide.metainfo.json` 中。元数据用 `.agents/skills/huskarui/query_metainfo.py` 查询，不要整份读取。
5. 冒烟运行：`uv run ./gallery/main.py`，确认能启动、新页面能打开；同步到 0.7.0.2+ 时打开历史记录页，确认版本列表和内容不为空。必要时用 `qmlpreviewer` 技能截图检查布局。
6. 汇报模板：

```markdown
## 同步结果
- 版本：<上游版本> -> <本地版本>
- 复制：<N> 个文件（新增 A，覆盖 B）
- 移植：<组件清单 / 无>
- 生成：format、init、gendocs 均成功
- 待确认：<本地独有文件、上游删除文件、未移植项>
```

## 常见坑

- **不要把 `.agents` 镜像同步。** 这会删掉本技能和本地适配；脚本只做覆盖 + 新增。
- 默认上游是仓库兄弟目录 `./../HuskarUI`，不要写死本机绝对路径；需要 GitHub 来源时必须显式传 URL，脚本不会默认联网。
- 远端来源每次运行都会重新克隆并自动清理；脚本退出后临时路径失效，后续命令继续传 URL。
- `guide.metainfo.json` 复制后是上游版本，只有 `gendocs` 会把它变回 Python 版本；在此之前用脚本查询会得到 C++ 文档。
- `docs/` 是生成目录，改文档要改 `gallery/qml/Examples/**/Exp*.qml` 里的 `DocDescription` / `CodeBox`，再重新 `gendocs`。
- 新增 Gallery 页面不需要手工改 `gallery/qml.qrc`：`init` 会重建；但页面要在 `gallery/ui/Global.qml` 的 `galleryModel` 里登记（该文件随复制更新）。
- 新增 shader 必须让 `pyside6-qsb` 成功，且 `.qsb` 会被 `init` 生成到源文件旁边。
- 脚本的“移植项”检查只判断 Python 文件是否存在，不代表上游的代码变更已经移植；真正的变更范围以上面的 git diff 为准。
- 上游 `utils/` 的变更只会出现在 git 列表里作为线索，本地 `utils/` 是另一套实现，不要整目录覆盖。
- Windows 上路径分隔符混用没有关系，脚本统一用 `pathlib`；但命令请在仓库根目录执行。
