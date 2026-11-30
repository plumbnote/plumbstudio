"""Workspace backup and restore (.zip export/import with SHA-256 manifest validation)."""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

BACKUP_MANIFEST_NAME = "manifest.json"
BACKUP_ALLOWED_FILES = (
    "workspace.json",
    "schedules.json",
    "briefs.json",
    "brand.json",
    "presets.json",
    "checklist.json",
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _resolve_paths(
    workspace_dir: Path, file_map: Optional[Mapping[str, str | Path]]
) -> Dict[str, Path]:
    """Map each allowlisted archive name to its file on disk.

    ``file_map`` overrides individual entries, e.g. a workspace saved as
    ``campaign.json`` is stored in the archive as ``workspace.json``.
    """
    paths = {name: workspace_dir / name for name in BACKUP_ALLOWED_FILES}
    for name, path in (file_map or {}).items():
        if name not in BACKUP_ALLOWED_FILES:
            raise ValueError(f"Not a backup file name: {name}")
        paths[name] = Path(path)
    return paths


def export_workspace_backup(
    workspace_dir: str | Path,
    zip_path: str | Path,
    file_map: Optional[Mapping[str, str | Path]] = None,
) -> Dict[str, Any]:
    """Export allowlisted workspace JSON files and a SHA-256 manifest into a .zip archive."""
    src_paths = _resolve_paths(Path(workspace_dir), file_map)
    dest_zip = Path(zip_path)
    dest_zip.parent.mkdir(parents=True, exist_ok=True)

    file_hashes: Dict[str, str] = {}
    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in BACKUP_ALLOWED_FILES:
            candidate = src_paths[name]
            if candidate.is_file():
                raw = candidate.read_bytes()
                file_hashes[name] = _sha256_bytes(raw)
                zf.writestr(name, raw)

        manifest: Dict[str, Any] = {
            "app": "PlumbStudio",
            "format_version": 1,
            "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "files": file_hashes,
        }
        zf.writestr(BACKUP_MANIFEST_NAME, json.dumps(manifest, indent=2) + "\n")

    return manifest


def validate_backup_archive(zip_path: str | Path) -> Dict[str, Any]:
    """Validate backup .zip structure, manifest schema, path safety, and SHA-256 checksums."""
    archive = Path(zip_path)
    if not archive.is_file():
        raise ValueError(f"Backup archive not found: {archive}")

    try:
        zf = zipfile.ZipFile(archive, "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Invalid zip archive: {exc}") from exc

    with zf:
        names = zf.namelist()
        for member in names:
            if member.startswith("/") or member.startswith("\\") or ".." in Path(member).parts:
                raise ValueError(f"Unsafe path in backup archive: {member}")

        if BACKUP_MANIFEST_NAME not in names:
            raise ValueError("Backup archive is missing manifest.json")

        try:
            manifest = json.loads(zf.read(BACKUP_MANIFEST_NAME).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Corrupt manifest.json: {exc}") from exc

        if not isinstance(manifest, dict) or manifest.get("format_version") != 1:
            raise ValueError("Unsupported or invalid backup manifest format_version")

        files_map = manifest.get("files")
        if not isinstance(files_map, dict):
            raise ValueError("Backup manifest 'files' field must be an object")

        for fname, expected_hash in files_map.items():
            if fname not in BACKUP_ALLOWED_FILES:
                raise ValueError(f"Disallowed file in backup manifest: {fname}")
            if fname not in names:
                raise ValueError(f"Manifest references missing file: {fname}")
            actual_hash = _sha256_bytes(zf.read(fname))
            if actual_hash != expected_hash:
                raise ValueError(
                    f"Checksum mismatch for {fname} (expected {expected_hash[:12]}, got {actual_hash[:12]})"
                )

    return manifest


def restore_workspace_backup(
    zip_path: str | Path,
    target_workspace_dir: str | Path,
    file_map: Optional[Mapping[str, str | Path]] = None,
) -> List[str]:
    """Validate and restore workspace JSON files from a .zip backup archive.

    Every file is written to a temporary sibling first and only swapped into
    place once all of them were written, so a failed restore never leaves a
    half-restored workspace behind.
    """
    manifest = validate_backup_archive(zip_path)
    dest_paths = _resolve_paths(Path(target_workspace_dir), file_map)

    staged: List[tuple[Path, Path]] = []
    restored: List[str] = []
    try:
        with zipfile.ZipFile(Path(zip_path), "r") as zf:
            for fname in manifest.get("files", {}).keys():
                dest = dest_paths[fname]
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(dest.name + ".restore-tmp")
                tmp.write_bytes(zf.read(fname))
                staged.append((tmp, dest))
                restored.append(fname)
        for tmp, dest in staged:
            tmp.replace(dest)
    finally:
        for tmp, _dest in staged:
            if tmp.exists():
                tmp.unlink()

    return restored
