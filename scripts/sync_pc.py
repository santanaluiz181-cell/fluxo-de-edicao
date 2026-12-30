#!/usr/bin/env python3
"""Sincronização e auditoria local em 1 comando para o ecossistema Fluxo de Edição."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import setup_mcps  # type: ignore[import-not-found]
except Exception:  # noqa: BLE001
    setup_mcps = None  # type: ignore[assignment]

MANAGED_SKILLS = ("fluxo-de-edicao", "editar-video", "tratar-fala", "roteiro", "motionclone")
DEFAULT_E_ROOT = Path("E:/fluxo-de-edicao")
DEFAULT_SKILLS_DIR = Path.home() / ".gemini" / "config" / "skills"
TEXT_EXTENSIONS = {".md", ".py", ".mjs", ".js", ".html", ".json", ".ps1", ".txt", ".yml", ".yaml", ".css"}
IGNORED_DIRS = {"__pycache__"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}


def _file_digest(path: Path) -> str:
    """Hash SHA256 normalizando CRLF/LF em arquivos de texto."""
    raw = path.read_bytes()
    if path.suffix.lower() in TEXT_EXTENSIONS:
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _iter_skill_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    if not root.is_dir():
        return files
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        for fname in filenames:
            p = Path(dirpath) / fname
            if p.suffix.lower() in IGNORED_SUFFIXES:
                continue
            rel = p.relative_to(root).as_posix()
            files[rel] = p
    return files


def compare_skill_dirs(src_dir: Path, dst_dir: Path) -> dict[str, Any]:
    """Compara dois diretórios de skill ignorando __pycache__/.pyc e diferenças CRLF/LF."""
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Diretório de origem da skill não encontrado: {src_dir}")

    src_map = _iter_skill_files(src_dir)
    dst_map = _iter_skill_files(dst_dir)

    missing_in_dst = sorted(set(src_map) - set(dst_map))
    extra_in_dst = sorted(set(dst_map) - set(src_map))
    modified = sorted(
        rel
        for rel in (set(src_map) & set(dst_map))
        if _file_digest(src_map[rel]) != _file_digest(dst_map[rel])
    )
    in_sync = not missing_in_dst and not extra_in_dst and not modified
    return {
        "src": str(src_dir),
        "dst": str(dst_dir),
        "dst_exists": dst_dir.is_dir(),
        "in_sync": in_sync,
        "missing_in_dst": missing_in_dst,
        "extra_in_dst": extra_in_dst,
        "modified": modified,
    }


def _copy_skill_tree(src_dir: Path, dst_dir: Path) -> dict[str, Any]:
    """Espelha src_dir em dst_dir ignorando __pycache__/.pyc e removendo arquivos obsoletos."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    src_map = _iter_skill_files(src_dir)
    dst_map = _iter_skill_files(dst_dir)

    copied: list[str] = []
    removed: list[str] = []

    for rel in sorted(set(dst_map) - set(src_map)):
        dst_map[rel].unlink(missing_ok=True)
        removed.append(rel)

    # Limpa subdiretórios vazios órfãos em dst
    for dirpath, dirnames, filenames in os.walk(dst_dir, topdown=False):
        dp = Path(dirpath)
        if dp == dst_dir or dp.name in IGNORED_DIRS:
            continue
        if not any(dp.iterdir()):
            dp.rmdir()

    for rel, src_file in sorted(src_map.items()):
        dst_file = dst_dir / rel
        if not dst_file.exists() or _file_digest(src_file) != _file_digest(dst_file):
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst_file)
            copied.append(rel)

    return {"copied": copied, "removed": removed}


def sync_skills(
    repo_skills_dir: Path,
    target_skills_dir: Path,
    *,
    skills: tuple[str, ...] = MANAGED_SKILLS,
    apply: bool = False,
) -> dict[str, Any]:
    """Compara (ou aplica espelhamento) das skills gerenciadas."""
    if not repo_skills_dir.is_dir():
        raise FileNotFoundError(f"Diretório de skills do repo não encontrado: {repo_skills_dir}")

    results: dict[str, Any] = {}
    all_in_sync = True

    for name in skills:
        src = repo_skills_dir / name
        dst = target_skills_dir / name
        if not src.is_dir():
            raise FileNotFoundError(f"Skill obrigatória ausente no repo: {src}")
        diff = compare_skill_dirs(src, dst)
        if apply and not diff["in_sync"]:
            ops = _copy_skill_tree(src, dst)
            diff_after = compare_skill_dirs(src, dst)
            results[name] = {**diff_after, "applied": True, "ops": ops}
            all_in_sync = all_in_sync and bool(diff_after["in_sync"])
        else:
            results[name] = {**diff, "applied": False}
            all_in_sync = all_in_sync and bool(diff["in_sync"])

    return {
        "mode": "apply" if apply else "check",
        "all_in_sync": all_in_sync,
        "skills": results,
    }


def _git_info(repo_dir: Path) -> dict[str, Any]:
    if not (repo_dir / ".git").exists():
        return {"exists": repo_dir.is_dir(), "is_git": False}

    def run_git(*args: str) -> str:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""

    head = run_git("rev-parse", "--short", "HEAD")
    branch = run_git("rev-parse", "--abbrev-ref", "HEAD")
    dirty_raw = run_git("status", "--short")
    return {
        "exists": True,
        "is_git": True,
        "path": str(repo_dir),
        "branch": branch,
        "head": head,
        "clean": len(dirty_raw) == 0,
    }


def pull_e_repo(e_root: Path) -> dict[str, Any]:
    """Atualiza E:/fluxo-de-edicao via fast-forward se o repositório estiver limpo."""
    info = _git_info(e_root)
    if not info.get("is_git"):
        return {"updated": False, "reason": "not_a_git_repo", "info": info}
    if not info.get("clean"):
        return {"updated": False, "reason": "dirty_working_tree", "info": info}

    fetch = subprocess.run(["git", "-C", str(e_root), "fetch", "--all", "--prune"], capture_output=True, text=True, check=False)
    if fetch.returncode != 0:
        raise RuntimeError(f"git fetch falhou em {e_root}: {fetch.stderr.strip()}")
    pull = subprocess.run(["git", "-C", str(e_root), "pull", "--ff-only", "origin", "main"], capture_output=True, text=True, check=False)
    if pull.returncode != 0:
        raise RuntimeError(f"git pull --ff-only falhou em {e_root}: {pull.stderr.strip()}")
    return {"updated": True, "stdout": pull.stdout.strip(), "info": _git_info(e_root)}


def _check_mcp_status() -> dict[str, Any]:
    if setup_mcps is None:
        return {"available": False}
    try:
        entries = setup_mcps.build_mcp_entries(
            tools_root=setup_mcps.DEFAULT_TOOLS_ROOT,
            require_binaries=False,
        )
        res = setup_mcps.apply_to_configs(
            config_paths=setup_mcps.DEFAULT_CONFIG_PATHS,
            entries=entries,
            backup_dir=setup_mcps.DEFAULT_BACKUP_DIR,
            apply=False,
        )
        return {"available": True, "in_sync": all(not r["changed"] for r in res), "configs": res}
    except Exception as exc:  # noqa: BLE001
        return {"available": True, "in_sync": False, "error": str(exc)}


def _check_binaries() -> dict[str, str | None]:
    names = ("python", "ffmpeg", "ffprobe", "node", "cargo", "nakkash")
    found = {name: shutil.which(name) for name in names}
    if not found["nakkash"]:
        alt = Path("E:/ferramentas/nakkash/bin") / ("nakkash.exe" if sys.platform.startswith("win") else "nakkash")
        if alt.is_file():
            found["nakkash"] = str(alt)
    return found


def audit_pc(
    repo_root: Path,
    canonical_e_root: Path,
    target_skills_dir: Path,
    *,
    apply: bool = False,
    pull_e: bool = False,
) -> dict[str, Any]:
    e_pull_result = pull_e_repo(canonical_e_root) if pull_e else None
    skills_report = sync_skills(repo_root / "skills", target_skills_dir, apply=apply)
    return {
        "mode": "apply" if apply else "check",
        "workspace_repo": _git_info(repo_root),
        "canonical_e_repo": _git_info(canonical_e_root),
        "e_pull": e_pull_result,
        "skills": skills_report,
        "mcps": _check_mcp_status(),
        "binaries": _check_binaries(),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audita e sincroniza skills/repo do Fluxo de Edição neste PC.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Somente audita (padrão).")
    mode.add_argument("--apply", action="store_true", help="Espelha as 5 skills em ~/.gemini/config/skills/.")
    parser.add_argument("--pull-e", action="store_true", help="Faz git pull --ff-only em E:/fluxo-de-edicao se limpo.")
    parser.add_argument("--repo-root", type=Path, default=SCRIPTS_DIR.parent, help="Raiz do repo fonte.")
    parser.add_argument("--e-root", type=Path, default=DEFAULT_E_ROOT, help="Clone canônico em E:/fluxo-de-edicao.")
    parser.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS_DIR, help="Diretório global de skills.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = audit_pc(
        args.repo_root,
        args.e_root,
        args.skills_dir,
        apply=args.apply,
        pull_e=args.pull_e,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not args.apply and not report["skills"]["all_in_sync"]:
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
