#!/usr/bin/env python3
"""Instalador portável do EL4CTEO/rust-blender-mcp no ecossistema fluxo-de-edicao."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

REPO_URL = "https://github.com/EL4CTEO/rust-blender-mcp"
DEFAULT_TOOLS_ROOT = Path("E:/ferramentas")


def select_release_asset(system_name: str, machine_name: str) -> str:
    """Seleciona o artefato oficial do rust-blender-mcp para o SO e arquitetura informados."""
    sys_norm = (system_name or "").strip().lower()
    arch_norm = (machine_name or "").strip().lower()

    if sys_norm == "windows" and arch_norm in {"amd64", "x86_64", "x64"}:
        return "rust-blender-mcp-x86_64-pc-windows-msvc.zip"
    if sys_norm == "linux" and arch_norm in {"x86_64", "amd64", "x64"}:
        return "rust-blender-mcp-x86_64-unknown-linux-gnu.tar.gz"
    if sys_norm == "linux" and arch_norm in {"aarch64", "arm64"}:
        return "rust-blender-mcp-aarch64-unknown-linux-gnu.tar.gz"
    if sys_norm == "darwin" and arch_norm in {"x86_64", "amd64", "x64"}:
        return "rust-blender-mcp-x86_64-apple-darwin.tar.gz"

    raise ValueError(f"Plataforma ou arquitetura sem release oficial suportada: {system_name}/{machine_name}")


def _blender_version_key(path: Path) -> tuple[int, ...]:
    nums = [int(n) for n in re.findall(r"\d+", path.parent.name)]
    return tuple(nums) if nums else (0,)


def detect_blender_executables(extra_paths: list[Path] | None = None) -> list[Path]:
    """Detecta instalações locais do Blender ordenadas da versão mais recente para a mais antiga."""
    candidates: list[Path] = []
    if extra_paths:
        candidates.extend(extra_paths)

    which_blender = shutil.which("blender")
    if which_blender:
        candidates.append(Path(which_blender))

    win_base = Path("C:/Program Files/Blender Foundation")
    if win_base.is_dir():
        candidates.extend(win_base.glob("Blender */blender.exe"))

    unique: dict[str, Path] = {}
    for cand in candidates:
        if cand.is_file():
            unique[str(cand.resolve()).lower()] = cand.resolve()

    return sorted(unique.values(), key=_blender_version_key, reverse=True)


def build_download_url(asset_name: str, version: str = "latest") -> str:
    """Monta URL de download da release oficial no GitHub."""
    clean_ver = (version or "latest").strip()
    if clean_ver.lower() == "latest":
        return f"{REPO_URL}/releases/latest/download/{asset_name}"
    tag = clean_ver if clean_ver.startswith("v") else f"v{clean_ver}"
    return f"{REPO_URL}/releases/download/{tag}/{asset_name}"


def _extract_binary(archive_path: Path, target_dir: Path, binary_name: str) -> Path:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    if archive_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(target_dir)
    else:
        with tarfile.open(archive_path, "r:gz") as tf:
            tf.extractall(target_dir)

    direct = target_dir / binary_name
    if direct.is_file():
        return direct

    for match in target_dir.rglob(binary_name):
        shutil.copy2(match, direct)
        return direct

    raise FileNotFoundError(f"Binário {binary_name} não encontrado após extrair {archive_path.name}")


def install_rust_blender_mcp(
    tools_root: Path = DEFAULT_TOOLS_ROOT,
    version: str = "latest",
    blender_path: Path | None = None,
    skip_addon: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Baixa, extrai e instala o extension bridge do rust-blender-mcp no tools_root."""
    sys_name = platform.system()
    arch_name = platform.machine()
    asset_name = select_release_asset(sys_name, arch_name)
    download_url = build_download_url(asset_name, version=version)

    install_dir = tools_root / "rust-blender-mcp"
    binary_name = "rust-blender-mcp.exe" if sys_name.lower() == "windows" else "rust-blender-mcp"
    binary_path = install_dir / binary_name
    detected_blenders = detect_blender_executables([blender_path] if blender_path else None)
    selected_blender = blender_path.resolve() if blender_path else (detected_blenders[0] if detected_blenders else None)

    plan: dict[str, Any] = {
        "system": sys_name,
        "machine": arch_name,
        "asset": asset_name,
        "url": download_url,
        "install_dir": str(install_dir),
        "binary_path": str(binary_path),
        "blender_executable": str(selected_blender) if selected_blender else None,
        "skip_addon": bool(skip_addon),
        "dry_run": bool(dry_run),
    }
    if dry_run:
        return plan

    tmp_dir = tools_root / ".cache_env" / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    archive_path = tmp_dir / asset_name
    env = os.environ.copy()
    env["TEMP"] = str(tmp_dir)
    env["TMP"] = str(tmp_dir)
    env["TMPDIR"] = str(tmp_dir)

    urllib.request.urlretrieve(download_url, archive_path)
    try:
        binary_path = _extract_binary(archive_path, install_dir, binary_name)
    finally:
        archive_path.unlink(missing_ok=True)

    ver_res = subprocess.run([str(binary_path), "--version"], capture_output=True, text=True, env=env, check=True)
    plan["installed_version"] = (ver_res.stdout or "").strip()

    if not skip_addon and selected_blender is not None:
        inst_res = subprocess.run(
            [str(binary_path), "install", "--blender", str(selected_blender)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        doc_res = subprocess.run(
            [str(binary_path), "doctor", "--blender", str(selected_blender)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        plan["addon_install_rc"] = inst_res.returncode
        plan["addon_install_output"] = ((inst_res.stdout or "") + "\n" + (inst_res.stderr or "")).strip()
        plan["doctor_rc"] = doc_res.returncode
        plan["doctor_output"] = ((doc_res.stdout or "") + "\n" + (doc_res.stderr or "")).strip()

    return plan


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Instala EL4CTEO/rust-blender-mcp no diretório portátil de ferramentas (E:/ferramentas)."
    )
    parser.add_argument("--tools-root", type=Path, default=DEFAULT_TOOLS_ROOT, help="Diretório raiz das ferramentas.")
    parser.add_argument("--version", type=str, default="latest", help="Tag da release (ex: v0.5.5) ou latest.")
    parser.add_argument("--blender-path", type=Path, default=None, help="Caminho explícito para o executável do Blender.")
    parser.add_argument("--skip-addon", action="store_true", help="Baixa apenas o servidor MCP sem instalar o addon no Blender.")
    parser.add_argument("--dry-run", action="store_true", help="Exibe plano JSON sem baixar arquivos.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = install_rust_blender_mcp(
        tools_root=args.tools_root,
        version=args.version,
        blender_path=args.blender_path,
        skip_addon=args.skip_addon,
        dry_run=args.dry_run,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
