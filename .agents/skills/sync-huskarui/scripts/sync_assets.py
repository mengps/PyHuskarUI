#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 HuskarUI 上游同步可直接复制的资产，并报告需要人工移植的部分。

用法（在本仓库根目录执行）：

    # 默认：本机 ../HuskarUI
    python .agents/skills/sync-huskarui/scripts/sync_assets.py --dry-run
    python .agents/skills/sync-huskarui/scripts/sync_assets.py --apply

    # 用户明确要求从 GitHub 上游同步时
    python .agents/skills/sync-huskarui/scripts/sync_assets.py \
        --upstream https://github.com/mengps/HuskarUI --dry-run

`--upstream` 接受本地路径或 Git URL。传 Git URL 时会克隆到临时目录，
读取完成后自动清理；默认的本机路径不会联网，也不会更新本地 HuskarUI 仓库。

复制策略是“覆盖 + 新增”，从不删除本地文件：本仓库存在上游没有的适配文件。
脚本只负责机械复制与检查，C++ -> PySide6 的移植仍由执行技能的人完成。
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 默认使用本仓库的兄弟目录，即 ./../HuskarUI；不要写死机器相关的绝对路径。
DEFAULT_UPSTREAM = Path("../HuskarUI")

# 这些前缀视为需要 git clone 的远端来源；Windows 盘符路径（如 C:\...）不算。
REMOTE_URL_PREFIXES = ("http://", "https://", "ssh://", "git://", "git@")

# (上游相对路径, 本仓库相对路径)
MAPPINGS: list[tuple[Path, Path]] = [
    (Path(".agents"), Path(".agents")),
    (Path("src/imports"), Path("pyhuskarui/src/pyhuskarui/qml/HuskarUI/Basic")),
    (Path("src/resources"), Path("pyhuskarui/src/pyhuskarui/resources")),
    (Path("src/shaders"), Path("pyhuskarui/src/pyhuskarui/shaders")),
    (Path("src/designer"), Path("pyhuskarui/src/pyhuskarui/qml/HuskarUI/Basic/designer")),
    (Path("gallery/ui"), Path("gallery/qml")),
    (Path("gallery/images"), Path("gallery/images")),
    (Path("gallery/shaders"), Path("gallery/shaders")),
    (Path("gallery/theme"), Path("gallery/theme")),
]

IGNORED_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db"}
IGNORED_SUFFIXES = {".pyc", ".pyo", ".qsb"}

GENERATED_LOCAL_ONLY = {
    "pyhuskarui/src/pyhuskarui/qml/HuskarUI/Basic/qmldir": "由 uv run init 生成",
}

# src/cpp 中无需移植的内容
CPP_GLUE_STEMS = {"husglobal", "husdefinitions", "huskaruiplugin"}
CPP_COMPAT_PREFIXES = ("qquick", "qqml")

GALLERY_CPP_TARGETS = {
    "main": Path("gallery/main.py"),
    "customtheme": Path("gallery/customtheme.py"),
    "themeswitchitem": Path("gallery/themeswitchitem.py"),
}

# 已知尚未移植的 Gallery C++ 单例：保留现状，除非用户明确要求
GALLERY_CPP_KNOWN_UNPORTED = {
    "creator": "本地 Gallery 的 Creator 仍由上游 C++ 行为描述，未移植",
    "datagenerator": "本地 Gallery 未提供 DataGenerator 的 Python 单例",
}


@dataclass
class MappingResult:
    src: Path
    dst: Path
    new: list[Path] = field(default_factory=list)
    overwrite: list[Path] = field(default_factory=list)
    same: int = 0
    local_only: list[Path] = field(default_factory=list)
    missing_source: bool = False


def iter_files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_NAMES for part in path.parts):
            continue
        if path.suffix in IGNORED_SUFFIXES:
            continue
        yield path


def is_under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def collect_mapping(src_root: Path, dst_root: Path, all_dst_roots: list[Path]) -> MappingResult:
    result = MappingResult(src=src_root, dst=dst_root)
    if not src_root.is_dir():
        result.missing_source = True
        return result

    src_files = list(iter_files(src_root))
    for src in src_files:
        rel = src.relative_to(src_root)
        dst = dst_root / rel
        if not dst.exists():
            result.new.append(rel)
        elif dst.read_bytes() != src.read_bytes():
            result.overwrite.append(rel)
        else:
            result.same += 1

    if dst_root.is_dir():
        for dst in iter_files(dst_root):
            rel = dst.relative_to(dst_root)
            if any(is_under(dst, other) for other in all_dst_roots if other != dst_root):
                continue
            if not (src_root / rel).exists():
                result.local_only.append(rel)

    return result


def copy_mapping(result: MappingResult) -> None:
    for rel in result.new + result.overwrite:
        src = result.src / rel
        dst = result.dst / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def run_git(upstream: Path, *args: str) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(upstream), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return proc.stdout if proc.returncode == 0 else ""
    except FileNotFoundError:
        return ""


def is_remote_upstream(spec: str) -> bool:
    return spec.lower().startswith(REMOTE_URL_PREFIXES)


def clone_remote_upstream(url: str) -> tuple[Path, tempfile.TemporaryDirectory]:
    """把 Git URL 克隆到临时目录，返回上游根目录和负责清理的临时目录对象。"""
    if shutil.which("git") is None:
        raise RuntimeError("未找到 git，无法从 Git URL 同步上游。")

    temp_dir = tempfile.TemporaryDirectory(prefix="pyhuskarui-upstream-")
    target = Path(temp_dir.name) / "HuskarUI"
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"

    print(f"  正在克隆上游: {url}")
    try:
        completed = subprocess.run(
            ["git", "clone", "--quiet", "--", url, str(target)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except OSError as exc:
        temp_dir.cleanup()
        raise RuntimeError(f"无法运行 git clone: {exc}") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        temp_dir.cleanup()
        raise RuntimeError(f"克隆上游失败: {url}\n{detail}")

    return target.resolve(), temp_dir


def resolve_upstream(
    spec: str | None, repo: Path
) -> tuple[Path, str, tempfile.TemporaryDirectory | None]:
    """解析 --upstream：None 用本机默认路径，URL 临时克隆，其余按本地路径处理。"""
    if spec is None:
        candidate = (repo / DEFAULT_UPSTREAM).resolve()
        return candidate, f"本机默认（./../HuskarUI）: {candidate}", None

    if is_remote_upstream(spec):
        path, temp_dir = clone_remote_upstream(spec)
        head = run_git(path, "log", "-1", "--format=%h %s").strip()
        description = f"Git URL（临时克隆）: {spec}"
        if head:
            description += f"\n  HEAD: {head}"
        return path, description, temp_dir

    candidate = Path(spec).expanduser().resolve()
    return candidate, f"本机路径: {candidate}", None


def read_upstream_version(upstream: Path) -> str:
    cmake = upstream / "CMakeLists.txt"
    if not cmake.is_file():
        return "未知"
    text = cmake.read_text(encoding="utf-8", errors="replace")
    values = {}
    for key in ("MAJOR", "MINOR", "PATCH", "TWEAK"):
        match = re.search(rf"HUSKARUI_VERSION_{key}\s+(\d+)", text)
        values[key] = match.group(1) if match else "0"
    return ".".join(values[key] for key in ("MAJOR", "MINOR", "PATCH", "TWEAK"))


def read_local_version(repo: Path) -> str:
    init = repo / "pyhuskarui/src/pyhuskarui/__init__.py"
    if not init.is_file():
        return "未知"
    match = re.search(r'__version__\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8", errors="replace"))
    return match.group(1) if match else "未知"


def version_tuple(value: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", value.split("-")[0])
    return tuple(int(n) for n in numbers)


def padded(value: tuple[int, ...], size: int = 4) -> tuple[int, ...]:
    return value + (0,) * max(0, size - len(value))


def find_sync_tag(upstream: Path, version: str) -> str:
    tags = run_git(upstream, "tag", "--list", f"v{version}*").split()
    for candidate in (f"v{version}-beta", f"v{version}"):
        if candidate in tags:
            return candidate
    return tags[0] if tags else ""


def print_version_report(upstream: Path, repo: Path) -> str:
    upstream_version = read_upstream_version(upstream)
    local_version = read_local_version(repo)
    print("== 版本 ==")
    print(f"  上游 HuskarUI: {upstream_version}")
    print(f"  本地 PyHuskarUI: {local_version}")

    dirty = run_git(upstream, "status", "--porcelain").strip()
    if dirty:
        print("  [注意] 上游工作区有未提交改动，脚本按工作区文件复制；git 变更列表可能不完整。")

    changelog_dir = upstream / "changelogs"
    if changelog_dir.is_dir():
        local_tuple = padded(version_tuple(local_version))
        newer = []
        for path in changelog_dir.glob("v*.md"):
            if padded(version_tuple(path.stem)) > local_tuple:
                newer.append(path.name)
        newer.sort(key=lambda name: padded(version_tuple(name)), reverse=True)
        if newer:
            print("  本地版本之后的更新日志:")
            for name in newer:
                print(f"    - changelogs/{name}")

    return local_version


def print_git_change_report(upstream: Path, local_version: str) -> None:
    tag = find_sync_tag(upstream, local_version) if local_version != "未知" else ""
    print("\n== 上游变更（自上次同步标签）==")
    if not tag:
        print(f"  未找到与本地版本 {local_version} 对应的上游 tag，跳过精确 diff。")
        print("  可改用: git -C <上游> log --oneline -20 -- src/cpp gallery/cpp")
        return

    areas = [
        ".agents",
        "src/imports",
        "src/resources",
        "src/shaders",
        "src/designer",
        "src/cpp",
        "gallery/ui",
        "gallery/images",
        "gallery/shaders",
        "gallery/theme",
        "gallery/cpp",
        "changelogs",
        "utils",
    ]
    output = run_git(upstream, "diff", "--name-status", "--find-renames", f"{tag}..HEAD", "--", *areas)
    if not output.strip():
        print(f"  {tag}..HEAD 在这些目录没有变更。")
        return

    counts: dict[str, dict[str, int]] = {}
    deletions: list[str] = []
    renames: list[tuple[str, str]] = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status, paths = parts[0], parts[1:]
        area = next((a for a in areas if paths[0] == a or paths[0].startswith(a + "/")), "其他")
        key = status[0]
        counts.setdefault(area, {}).setdefault(key, 0)
        counts[area][key] += 1
        if key == "D":
            deletions.append(paths[0])
        elif key == "R" and len(paths) >= 2:
            renames.append((paths[0], paths[1]))

    for area in areas:
        if area not in counts:
            continue
        summary = ", ".join(f"{key}:{counts[area][key]}" for key in sorted(counts[area]))
        print(f"  {area}: {summary}")

    if renames:
        print("  重命名:")
        for old, new in renames:
            print(f"    {old} -> {new}")

    if deletions:
        print("  上游已删除（本地是增量复制，需要人工确认后删除对应文件）:")
        for path in deletions:
            local = map_upstream_path(Path(path))
            suffix = f" -> 本地 {local.as_posix()}" if local else ""
            print(f"    {path}{suffix}")


def map_upstream_path(rel: Path) -> Path | None:
    for src, dst in MAPPINGS:
        if rel == src or src in rel.parents:
            return dst / rel.relative_to(src)
    return None


def print_mapping_report(results: list[MappingResult], apply: bool, verbose: bool) -> None:
    title = "资产复制结果" if apply else "资产复制计划（dry-run，未写入）"
    print(f"\n== {title} ==")
    total_new = total_overwrite = 0
    for result in results:
        src_name = result.src.as_posix()
        dst_name = result.dst.as_posix()
        if result.missing_source:
            hint = ""
            if result.src.name == "ui":
                hint = "（脚本按 HuskarUI 0.7.0.2+ 的 gallery/ui 布局；旧版本请改用 gallery/qml）"
            print(f"  [缺失源] {src_name} 不存在，跳过{hint}")
            continue
        total_new += len(result.new)
        total_overwrite += len(result.overwrite)
        status = "已复制" if apply else "将复制"
        print(
            f"  {src_name} -> {dst_name}: "
            f"新增 {len(result.new)}，{status}覆盖 {len(result.overwrite)}，相同 {result.same}"
        )
        for rel in result.new:
            print(f"    [新增] {rel.as_posix()}")
        if result.overwrite and (len(result.overwrite) <= 30 or verbose):
            for rel in result.overwrite:
                print(f"    [覆盖] {rel.as_posix()}")
        elif result.overwrite:
            print(f"    [覆盖] {len(result.overwrite)} 个文件（略；加 --verbose 可全部列出，或用 git diff 查看）")
        commented = 0
        for rel in result.local_only:
            if result.dst.name == ".agents" and rel.parts[:2] == ("skills", "sync-huskarui"):
                continue
            local_path = (result.dst / rel).as_posix()
            note = GENERATED_LOCAL_ONLY.get(local_path)
            if note:
                continue
            print(
                f"    [本地独有] {local_path}"
                + (
                    "（独立映射目标）"
                    if any(is_under(result.dst / rel, other.dst) and other.dst != result.dst for other in results)
                    else ""
                )
            )
            commented += 1
        if commented:
            print("      上述文件上游不存在，默认保留；确认无用后再手动删除。")

    action = "已复制" if apply else "将复制"
    print(f"  合计: {action} {total_new + total_overwrite} 个文件（新增 {total_new}，覆盖 {total_overwrite}）")


def expected_python_for_cpp(rel: Path) -> tuple[Path | None, str]:
    stem = rel.stem
    if stem.endswith("_p"):
        return None, "私有头文件，跳过"
    if stem in CPP_GLUE_STEMS:
        return None, "构建胶水，跳过"
    if stem.startswith(CPP_COMPAT_PREFIXES):
        return None, "低版本 Qt 兼容实现，跳过"
    parts = rel.parts  # src/cpp/<sub>/<file> 或 src/cpp/<file>
    if len(parts) == 4:
        sub = parts[2]
        if sub == "models":
            return None, "Qt 模型兼容实现，跳过"
        return Path("pyhuskarui/src/pyhuskarui") / sub / f"{stem}.py", ""
    return Path("pyhuskarui/src/pyhuskarui") / f"{stem}.py", ""


def print_porting_report(upstream: Path, repo: Path) -> None:
    print("\n== 需要人工处理的移植项 ==")
    print("  注意: 下面的检查只验证“Python 对应文件是否存在”，不代表上游的代码变更已经移植。")
    print("       请结合上面的 git 变更列表逐个文件对照 C++ 与 Python 实现。")

    missing_python: list[str] = []
    for path in sorted((upstream / "src/cpp").rglob("*")):
        if path.suffix not in {".h", ".cpp"}:
            continue
        rel = path.relative_to(upstream)
        expected, reason = expected_python_for_cpp(rel)
        if expected is None:
            continue
        if not (repo / expected).is_file():
            missing_python.append(
                f"  [缺失 Python 实现] {rel.as_posix()} -> {expected.as_posix()}（{reason or '需要移植'}）"
            )
    if missing_python:
        print("  src/cpp:")
        print("\n".join(missing_python))
    else:
        print("  src/cpp: 现有 C++ 模块都有对应 Python 文件（新增组件时请再确认属性/信号是否完整）。")

    gallery_missing: list[str] = []
    for path in sorted((upstream / "gallery/cpp").glob("*")):
        if path.suffix not in {".h", ".cpp"}:
            continue
        stem = path.stem
        if stem.endswith("_p"):
            continue
        target = GALLERY_CPP_TARGETS.get(stem)
        if target is None:
            if stem in GALLERY_CPP_KNOWN_UNPORTED:
                continue
            gallery_missing.append(f"  [未知 Gallery C++ 文件] {path.name}，请判断是否需要移植")
            continue
        if not (repo / target).is_file():
            gallery_missing.append(f"  [缺失 Python 实现] gallery/cpp/{path.name} -> {target.as_posix()}")
    if gallery_missing:
        print("  gallery/cpp:")
        print("\n".join(sorted(set(gallery_missing))))
    else:
        print("  gallery/cpp: main/customtheme/themeswitchitem 的 Python 对应文件齐全。")

    qml_names = {path.stem for path in (upstream / "src/imports").glob("*.qml")}
    docs_file = repo / "utils/src/utils/extract_docs.py"
    if docs_file.is_file():
        docs_text = docs_file.read_text(encoding="utf-8", errors="replace")
        table_keys = set(re.findall(r'^\s{4}"(\w+)":', docs_text, re.M))
        missing_sources = sorted(name for name in qml_names if name not in table_keys)
        if missing_sources:
            print(f"  extract_docs.sources_table 缺少: {', '.join(missing_sources)}")
        else:
            print("  extract_docs.sources_table: 所有 QML 组件都已登记。")

    theme_dir = upstream / "src/resources/theme"
    theme_file = repo / "pyhuskarui/src/pyhuskarui/theme/hustheme.py"
    if theme_dir.is_dir() and theme_file.is_file():
        theme_names = {path.stem for path in theme_dir.glob("*.json")} - {"Index"}
        theme_text = theme_file.read_text(encoding="utf-8", errors="replace")
        enum_names = set(re.findall(r'^\s{4}(\w+) = "\1"', theme_text, re.M))
        missing_theme = sorted(theme_names - enum_names)
        if missing_theme:
            print(f"  hustheme.py 的 Component 枚举缺少: {', '.join(missing_theme)}")
        else:
            print("  hustheme.py: 主题 JSON 与 Component 枚举一致。")

    husapp_file = repo / "pyhuskarui/src/pyhuskarui/husapp.py"
    if husapp_file.is_file():
        husapp_text = husapp_file.read_text(encoding="utf-8", errors="replace")
        missing_imports = []
        for sub in ("controls", "items", "theme", "utils"):
            for path in sorted((repo / "pyhuskarui/src/pyhuskarui" / sub).glob("*.py")):
                if "@QmlElement" not in path.read_text(encoding="utf-8", errors="replace"):
                    continue
                if not re.search(rf"from \.{sub}\.{path.stem} import", husapp_text):
                    missing_imports.append(f"{sub}/{path.stem}.py")
        if missing_imports:
            print(f"  husapp.py 未 import（QmlElement 不会注册）: {', '.join(missing_imports)}")
        else:
            print("  husapp.py: 所有 QmlElement 模块都已 import。")

    history_page = repo / "gallery/qml/Home/HistoryPage.qml"
    if not history_page.is_file():
        history_page = upstream / "gallery/ui/Home/HistoryPage.qml"
    changelog_rc = list(repo.glob("gallery/changelogs_rc.py")) + list(repo.glob("*changelogs*_rc.py"))
    if history_page.is_file() and not changelog_rc:
        print("  [资源未接入] 检测到 HistoryPage.qml（本地或上游待复制），但 changelogs 资源尚未生成；")
        print(
            "               它读取 :/changelogs/index.json 与 :/changelogs/*.md，需要按 SKILL.md 的“仓库级资源”接入。"
        )

    print("  说明: src_impl/ 的 HusWindowAgent 无法通过转换生成，本技能明确忽略，不同步。")
    print("        （本地已有手写实现 controls/huswindowagent.py，不要因同步去改动它。）")


def validate_repo(repo: Path) -> bool:
    required = ["pyproject.toml", "pyhuskarui/src/pyhuskarui", "utils/src/utils/extract_docs.py"]
    missing = [item for item in required if not (repo / item).exists()]
    if missing:
        print(f"[错误] 当前目录不像 PyHuskarUI 仓库，缺少: {', '.join(missing)}")
        print("       请在仓库根目录执行，或用 --repo 指定仓库路径。")
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="从 HuskarUI 同步可兼容资产到 PyHuskarUI")
    parser.add_argument(
        "--upstream",
        default=None,
        help="HuskarUI 上游本地路径或 Git URL（默认 ../HuskarUI；Git URL 会临时克隆）",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="PyHuskarUI 仓库根目录（默认当前目录）")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="只显示计划，不写文件（默认）")
    group.add_argument("--apply", action="store_true", help="执行复制")
    parser.add_argument("--verbose", action="store_true", help="列出所有将被覆盖的文件名")
    args = parser.parse_args()

    repo = args.repo.resolve()

    if not validate_repo(repo):
        return 1

    apply = bool(args.apply)
    temp_dir: tempfile.TemporaryDirectory | None = None
    try:
        upstream, source_description, temp_dir = resolve_upstream(args.upstream, repo)
        print("== 上游来源 ==")
        print(f"  {source_description}")

        if not upstream.is_dir():
            print(f"[错误] 上游仓库不存在: {upstream}")
            if args.upstream is None:
                print("       默认路径是相对仓库根目录的 ./../HuskarUI，可用 --upstream 指定本机路径或 Git URL。")
            return 1

        local_version = print_version_report(upstream, repo)
        print_git_change_report(upstream, local_version)

        all_dst_roots = [repo / dst for _, dst in MAPPINGS]
        results = [collect_mapping(upstream / src, repo / dst, all_dst_roots) for src, dst in MAPPINGS]
        print_mapping_report(results, apply, args.verbose)
        if apply:
            for result in results:
                if not result.missing_source:
                    copy_mapping(result)

        print_porting_report(upstream, repo)

        print("\n== 下一步 ==")
        if apply:
            print("  1. 按 references/conversion.md 移植 C++/Gallery C++ 变更。")
            print("  2. 更新 pyhuskarui/src/pyhuskarui/__init__.py 的 __version__。")
            print("  3. 依次执行 uv run format、uv run init、uv run gendocs，并逐条检查输出。")
        else:
            print("  确认以上计划后，用 --apply 执行复制。")
        return 0
    except RuntimeError as exc:
        print(f"[错误] {exc}")
        return 1
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
