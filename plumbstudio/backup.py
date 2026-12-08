"""Workspace backup and restore (.zip export/import with SHA-256 manifest validation)."""

from __future__ import annotations

import hashlib
import json
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

BACKUP_MANIFEST_NAME = "manifest.json"
# Workspace files are small JSON; anything bigger is corrupt or a zip bomb.
MAX_MEMBER_BYTES = 50 * 1024 * 1024
# What a damaged or unusual zip can raise while being read.
_ZIP_READ_ERRORS = (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError)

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

        if "workspace.json" not in files_map:
            # Restoring removes files the backup lacks, so this archive would empty the workspace.
            raise ValueError("Backup does not contain workspace.json, so there is nothing to restore")

        for fname, expected_hash in files_map.items():
            if fname not in BACKUP_ALLOWED_FILES:
                raise ValueError(f"Disallowed file in backup manifest: {fname}")
            if fname not in names:
                raise ValueError(f"Manifest references missing file: {fname}")
            if not isinstance(expected_hash, str):
                raise ValueError(f"Invalid checksum for {fname} in backup manifest")
            if zf.getinfo(fname).file_size > MAX_MEMBER_BYTES:
                raise ValueError(f"{fname} in backup is too large to be a workspace file")
            try:
                actual_hash = _sha256_bytes(zf.read(fname))
            except _ZIP_READ_ERRORS as exc:
                raise ValueError(f"Backup archive is damaged ({fname}): {exc}") from exc
            if actual_hash != expected_hash:
                raise ValueError(
                    f"Checksum mismatch for {fname} (expected {expected_hash[:12]}, got {actual_hash[:12]})"
                )

    return manifest


def snapshot_workspace_files(
    workspace_dir: str | Path,
    file_map: Optional[Mapping[str, str | Path]] = None,
) -> Dict[Path, Optional[bytes]]:
    """Current bytes of every backup-managed file (None if it doesn't exist)."""
    return {
        path: (path.read_bytes() if path.is_file() else None)
        for path in _resolve_paths(Path(workspace_dir), file_map).values()
    }


def rollback_workspace_files(snapshot: Mapping[Path, Optional[bytes]]) -> None:
    """Put the files captured by snapshot_workspace_files back exactly as they were."""
    for path, data in snapshot.items():
        if data is None:
            if path.exists():
                path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def safety_backup_path(target_workspace_dir: str | Path) -> Path:
    """Where restore keeps the copy of the files it is about to replace."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return Path(target_workspace_dir) / f"plumbstudio-before-restore-{stamp}.zip"


def restore_workspace_backup(
    zip_path: str | Path,
    target_workspace_dir: str | Path,
    file_map: Optional[Mapping[str, str | Path]] = None,
    safety_backup: Optional[str | Path] = None,
) -> List[str]:
    """Validate and restore workspace JSON files from a .zip backup archive.

    The workspace ends up exactly as it was at backup time: files the backup
    doesn't contain are removed. The files being replaced are first saved to
    ``safety_backup`` (default: ``safety_backup_path``). Every file is staged
    first; if anything fails the previous files are put back, so a failed
    restore changes nothing.
    """
    manifest = validate_backup_archive(zip_path)
    dest_paths = _resolve_paths(Path(target_workspace_dir), file_map)
    snapshot = snapshot_workspace_files(target_workspace_dir, file_map)
    if any(data is not None for data in snapshot.values()):
        export_workspace_backup(
            target_workspace_dir, safety_backup or safety_backup_path(target_workspace_dir), file_map
        )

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
        try:
            for tmp, dest in staged:
                tmp.replace(dest)
            for fname, dest in dest_paths.items():
                if fname not in restored and dest.exists():
                    dest.unlink()
        except OSError:
            rollback_workspace_files(snapshot)
            raise
    except _ZIP_READ_ERRORS as exc:
        raise ValueError(f"Backup archive is damaged: {exc}") from exc
    finally:
        for tmp, _dest in staged:
            if tmp.exists():
                tmp.unlink()

    return restored
