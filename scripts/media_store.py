"""记录 bili-transcript 提取出的 MP4 媒体当前放在哪台机器、哪个路径。

仓库只跟踪这份位置台账，不提交 MP4 本身。典型流程：

1. 下载/提取完成后脚本自动调用 register_media()，记录本机路径；
2. 华为每日提交前运行：
       python scripts/media_store.py move-to-e
   把登记的本地 MP4 移到 E:\\bili-transcript-media\\ 并更新台账；
3. 回到台式后把 E 盘文件移到台式目录，再运行：
       python scripts/media_store.py adopt "D:\\某处\\xxx.mp4" --note "从E盘移到台式"
   台账会更新为台式路径，并保留从 E 盘迁来的历史记录；
4. 随时运行 `python scripts/media_store.py status` 查看当前所在位置。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"
MANIFEST_JSON = OUTPUT_DIR / "media_locations.json"
MANIFEST_MD = OUTPUT_DIR / "media_locations.md"
DEFAULT_E_ROOT = Path(r"E:\bili-transcript-media")


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def machine_name() -> str:
    return os.environ.get("BILI_MACHINE") or os.environ.get("COMPUTERNAME") or socket.gethostname()


def human_size(size_bytes: int) -> str:
    """体积最小用 KB；达到 1 MB 自动换 MB，达到 1 GB 自动换 GB。"""
    if size_bytes >= 1024**3:
        return f"{size_bytes / 1024**3:.1f} GB"
    if size_bytes >= 1024**2:
        return f"{size_bytes / 1024**2:.1f} MB"
    return f"{size_bytes / 1024:.1f} KB"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def storage_label(location: str) -> str:
    drive = Path(location).drive.upper()
    if drive.startswith("E:"):
        return "E盘"
    return "本机"


def guess_title(filename: str) -> str:
    stem = Path(filename).stem
    parts = stem.rsplit("_", 1)
    if len(parts) == 2 and parts[1].isdigit() and len(parts[1]) >= 12:
        stem = parts[0]
    return stem.strip() or Path(filename).name


def load_manifest() -> dict[str, Any]:
    if MANIFEST_JSON.is_file():
        return json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))
    return {"schema": 1, "updated_at": None, "entries": []}


def _find_entry(manifest: dict[str, Any], filename: str) -> dict[str, Any] | None:
    for entry in manifest.get("entries", []):
        if entry.get("filename") == filename:
            return entry
    return None


def _append_history(entry: dict[str, Any], action: str, machine: str, from_path: str | None,
                    to_path: str | None, note: str) -> None:
    entry.setdefault("history", []).append({
        "at": now_text(),
        "action": action,
        "machine": machine,
        "from": from_path,
        "to": to_path,
        "note": note,
    })


def register_media(path: Path | str, title: str | None = None, bvid: str | None = None,
                   note: str = "提取完成，记录本地路径", machine: str | None = None,
                   action: str = "extracted") -> dict[str, Any]:
    """登记一个本地 MP4 的当前位置（供下载脚本自动调用或命令行使用）。"""
    file_path = Path(path).resolve()
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    machine = machine or machine_name()
    manifest = load_manifest()
    filename = file_path.name
    entry = _find_entry(manifest, filename)
    stat = file_path.stat()
    digest = sha256_file(file_path)
    if entry is None:
        entry = {
            "filename": filename,
            "title": title or guess_title(filename),
            "bvid": bvid,
            "size_bytes": stat.st_size,
            "sha256": digest,
            "extracted_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "extracted_machine": machine,
            "current": {},
            "history": [],
        }
        manifest.setdefault("entries", []).append(entry)
    else:
        entry["size_bytes"] = stat.st_size
        entry["sha256"] = digest
        if title:
            entry["title"] = title
        if bvid:
            entry["bvid"] = bvid
    old_location = (entry.get("current") or {}).get("location")
    old_machine = (entry.get("current") or {}).get("machine")
    entry["current"] = {
        "machine": machine,
        "location": str(file_path),
        "storage": storage_label(str(file_path)),
        "updated_at": now_text(),
    }
    if old_location != str(file_path) or old_machine != machine:
        _append_history(entry, action, machine, old_location, str(file_path), note)
    save_manifest(manifest)
    return entry


def move_to_e(e_root: Path | str = DEFAULT_E_ROOT) -> list[dict[str, Any]]:
    """把 output/ 下的 MP4 及台账里仍在本地存在的 MP4 移到 E 盘并更新位置。"""
    e_root = Path(e_root)
    if not e_root.drive:
        raise ValueError(f"E 盘目录必须是绝对路径：{e_root}")
    e_root.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    # 先收编 output/ 中还没登记的 MP4
    if OUTPUT_DIR.is_dir():
        for file_path in sorted(OUTPUT_DIR.rglob("*.mp4")):
            if _find_entry(manifest, file_path.name) is None:
                machine = machine_name()
                stat = file_path.stat()
                manifest.setdefault("entries", []).append({
                    "filename": file_path.name,
                    "title": guess_title(file_path.name),
                    "bvid": None,
                    "size_bytes": stat.st_size,
                    "sha256": sha256_file(file_path),
                    "extracted_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    "extracted_machine": machine,
                    "current": {
                        "machine": machine,
                        "location": str(file_path.resolve()),
                        "storage": "本机",
                        "updated_at": now_text(),
                    },
                    "history": [{
                        "at": now_text(), "action": "extracted", "machine": machine,
                        "from": None, "to": str(file_path.resolve()),
                        "note": "发现本地 output 视频，补登记",
                    }],
                })
    moved: list[dict[str, Any]] = []
    for entry in manifest.get("entries", []):
        current = entry.get("current") or {}
        src = Path(current.get("location") or "")
        if not src.is_file():
            continue
        if src.resolve().parent == e_root.resolve():
            continue
        target = e_root / entry["filename"]
        if target.exists():
            if target.stat().st_size == src.stat().st_size and sha256_file(target) == entry.get("sha256"):
                src.unlink()
                moved_entry = entry
            else:
                raise FileExistsError(f"E 盘已有同名但内容不同的文件：{target}")
        else:
            shutil.move(str(src), str(target))
            moved_entry = entry
        old_location = str(src)
        machine = machine_name()
        moved_entry["size_bytes"] = target.stat().st_size
        moved_entry["current"] = {
            "machine": machine,
            "location": str(target.resolve()),
            "storage": "E盘",
            "updated_at": now_text(),
        }
        _append_history(moved_entry, "moved_to_e", machine, old_location, str(target),
                        "每日提交迁移到E盘")
        moved.append(moved_entry)
    save_manifest(manifest)
    return moved


def adopt(path: Path | str, note: str = "本机接管该媒体") -> dict[str, Any]:
    """在另一台电脑接管已移到本机的文件，更新当前机器/路径并保留迁移历史。"""
    file_path = Path(path).resolve()
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    machine = machine_name()
    manifest = load_manifest()
    entry = _find_entry(manifest, file_path.name)
    if entry is None:
        return register_media(file_path, note=note, machine=machine, action="extracted")
    old_location = (entry.get("current") or {}).get("location")
    entry["size_bytes"] = file_path.stat().st_size
    entry["current"] = {
        "machine": machine,
        "location": str(file_path),
        "storage": storage_label(str(file_path)),
        "updated_at": now_text(),
    }
    if old_location != str(file_path):
        _append_history(entry, "relocated", machine, old_location, str(file_path), note)
    save_manifest(manifest)
    return entry


def render_markdown(manifest: dict[str, Any]) -> str:
    lines = [
        "# 提取媒体当前位置",
        "",
        f"> 自动生成，最后更新：{manifest.get('updated_at') or '-'}。体积最小用 KB，达到 1 MB 自动换 MB。",
        "",
        "| 文件 | 大小 | 当前机器 | 当前位置 | 最近变更 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for entry in manifest.get("entries", []):
        current = entry.get("current") or {}
        history = entry.get("history") or []
        note = history[-1].get("note", "") if history else ""
        size = human_size(int(entry.get("size_bytes") or 0))
        lines.append(
            f"| {entry.get('filename', '')} | {size} | {current.get('machine', '')} | "
            f"`{current.get('location', '')}` | {note} |"
        )
    if len(lines) == 5:
        lines.append("| （暂无记录） | - | - | - | - |")
    lines.append("")
    return "\n".join(lines)


def save_manifest(manifest: dict[str, Any]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest["updated_at"] = now_text()
    manifest["entries"] = sorted(manifest.get("entries", []), key=lambda e: e.get("filename", ""))
    MANIFEST_JSON.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    MANIFEST_MD.write_text(render_markdown(manifest), encoding="utf-8")


def cmd_status() -> None:
    manifest = load_manifest()
    entries = manifest.get("entries", [])
    if not entries:
        print("暂无媒体位置记录。")
        return
    for entry in entries:
        current = entry.get("current") or {}
        size = human_size(int(entry.get("size_bytes") or 0))
        print(f"{entry.get('filename')} | {size} | {current.get('machine')} | {current.get('location')}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="记录提取出的 MP4 当前所在机器与路径")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_reg = sub.add_parser("register", help="登记一个已有本地 MP4 的位置")
    p_reg.add_argument("path")
    p_reg.add_argument("--title")
    p_reg.add_argument("--bvid")
    p_reg.add_argument("--note", default="提取完成，记录本地路径")

    p_e = sub.add_parser("move-to-e", help="把登记的本地 MP4 移到 E 盘并更新台账")
    p_e.add_argument("--e-root", default=str(DEFAULT_E_ROOT))

    p_adopt = sub.add_parser("adopt", help="在另一台电脑接管文件并更新当前位置")
    p_adopt.add_argument("path")
    p_adopt.add_argument("--note", default="本机接管该媒体")

    sub.add_parser("status", help="打印所有媒体的当前机器与位置")
    args = parser.parse_args()

    if args.cmd == "register":
        entry = register_media(args.path, title=args.title, bvid=args.bvid, note=args.note)
        print(f"已登记：{entry['filename']} -> {entry['current']['location']}")
    elif args.cmd == "move-to-e":
        moved = move_to_e(args.e_root)
        if not moved:
            print("没有需要迁移到 E 盘的本地 MP4。")
        for entry in moved:
            print(f"已迁移：{entry['filename']} -> {entry['current']['location']}")
    elif args.cmd == "adopt":
        entry = adopt(args.path, note=args.note)
        print(f"已更新位置：{entry['filename']} -> {entry['current']['location']} ({entry['current']['machine']})")
    elif args.cmd == "status":
        cmd_status()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
