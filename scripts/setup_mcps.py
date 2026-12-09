#!/usr/bin/env python3
"""Registra servidores MCP do FilmCraft e EffectCraft nas configs globais do Antigravity."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_TOOLS_ROOT = Path("E:/ferramentas")
DEFAULT_BACKUP_DIR = Path("E:/ferramentas/.cache_env/backups")
DEFAULT_TEMP_DIR = "E:/ferramentas/.cache_env/tmp"
DEFAULT_CONFIG_PATHS = [
    Path.home() / ".gemini" / "antigravity" / "mcp_config.json",
    Path.home() / ".gemini" / "config" / "mcp_config.json",
]


def normalize_posix(path: Path | str) -> str:
    """Converte caminho para barras normais compatíveis com configs JSON no Windows."""
    return str(path).replace("\\", "/")


def validate_port(port: int, label: str) -> int:
    """Valida se a porta TCP está no intervalo permitido (1..65535)."""
    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        raise ValueError(f"Porta inválida para {label}: {port!r}. Use inteiro entre 1 e 65535.")
    return port


def resolve_blender_binary(tools_root: Path) -> Path:
    """Resolve o binário portátil do rust-blender-mcp dentro de tools_root."""
    exe_name = "rust-blender-mcp.exe" if sys.platform.startswith("win") else "rust-blender-mcp"
    return tools_root / "rust-blender-mcp" / exe_name


def validate_binaries(tools_root: Path, require_binaries: bool = True) -> tuple[Path, Path]:
    """Verifica a existência dos executáveis CLI do FilmCraft e EffectCraft."""
    filmcraft_cli = tools_root / "filmcraft" / "filmcraft-cli.exe"
    effectcraft_cli = tools_root / "effectcraft" / "effectcraft-cli.exe"
    if require_binaries:
        missing = [str(p) for p in (filmcraft_cli, effectcraft_cli) if not p.is_file()]
        if missing:
            raise FileNotFoundError(
                "Binários CLI ausentes: " + ", ".join(missing)
            )
    return filmcraft_cli, effectcraft_cli


def build_mcp_entries(
    tools_root: Path,
    filmcraft_port: int = 9876,
    effectcraft_port: int = 9877,
    temp_dir: str = DEFAULT_TEMP_DIR,
    filmcraft_project: str = "E:/minidoc_ibf_20anos/06_timeline_filmcraft/ibf_20anos.fcproj",
    require_binaries: bool = True,
    include_blender: bool = True,
    require_blender: bool = False,
) -> dict[str, dict[str, Any]]:
    """Constrói os blocos MCP de bridge, headless e Blender (rust-blender-mcp)."""
    validate_port(filmcraft_port, "filmcraft-bridge")
    validate_port(effectcraft_port, "effectcraft-bridge")
    if filmcraft_port == effectcraft_port:
        raise ValueError(f"Portas conflitantes para bridges: {filmcraft_port}")

    filmcraft_cli, effectcraft_cli = validate_binaries(tools_root, require_binaries=require_binaries)
    fc_data = normalize_posix(tools_root / "filmcraft" / "data")
    ec_data = normalize_posix(tools_root / "effectcraft" / "data")
    temp_posix = normalize_posix(temp_dir)

    temp_env = {
        "TEMP": temp_posix,
        "TMP": temp_posix,
        "TMPDIR": temp_posix,
    }
    fc_env = {
        **temp_env,
        "FILMCRAFT_DATA_DIR": fc_data,
    }
    ec_env = {
        **temp_env,
        "EFFECTCRAFT_DATA_DIR": ec_data,
    }

    entries: dict[str, dict[str, Any]] = {
        "filmcraft-bridge": {
            "command": normalize_posix(filmcraft_cli),
            "args": ["mcp", "--bridge", f"127.0.0.1:{filmcraft_port}"],
            "env": dict(fc_env),
        },
        "filmcraft-headless": {
            "command": normalize_posix(filmcraft_cli),
            "args": ["mcp", "--project", normalize_posix(filmcraft_project)],
            "env": dict(fc_env),
        },
        "effectcraft-bridge": {
            "command": normalize_posix(effectcraft_cli),
            "args": ["mcp", "--bridge", str(effectcraft_port)],
            "env": dict(ec_env),
        },
        "effectcraft-headless": {
            "command": normalize_posix(effectcraft_cli),
            "args": ["mcp", "--autosave", "--empty"],
            "env": dict(ec_env),
        },
    }

    if include_blender:
        blender_bin = resolve_blender_binary(tools_root)
        if require_blender and not blender_bin.is_file():
            raise FileNotFoundError(f"Binário rust-blender-mcp ausente: {blender_bin}")
        if (not require_binaries) or blender_bin.is_file() or require_blender:
            entries["blender"] = {
                "command": normalize_posix(blender_bin),
                "args": [],
                "env": dict(temp_env),
            }

    return entries


def load_mcp_config(config_path: Path) -> dict[str, Any]:
    """Carrega um mcp_config.json existente ou inicializa estrutura limpa."""
    if not config_path.exists():
        return {"mcpServers": {}}

    raw = config_path.read_text(encoding="utf-8")
    if not raw.strip():
        return {"mcpServers": {}}

    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Config MCP inválida (raiz não é objeto JSON): {config_path}")
    servers = data.get("mcpServers")
    if servers is None:
        data["mcpServers"] = {}
    elif not isinstance(servers, dict):
        raise ValueError(f"Campo 'mcpServers' inválido em {config_path}")
    return data


def merge_mcp_config(
    existing: dict[str, Any],
    entries: dict[str, dict[str, Any]],
    preserve_existing_filmcraft: bool = True,
) -> dict[str, Any]:
    """Mescla entradas MCP preservando servidores existentes e ordem original."""
    merged = json.loads(json.dumps(existing))
    servers = merged.setdefault("mcpServers", {})
    for name, spec in entries.items():
        if preserve_existing_filmcraft and name.startswith("filmcraft-") and name in servers:
            continue
        servers[name] = spec
    return merged


def write_json_atomic(target: Path, payload: dict[str, Any]) -> None:
    """Grava JSON UTF-8 de forma atômica via arquivo temporário no mesmo diretório."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_path, target)


def backup_file(source: Path, backup_dir: Path) -> Path | None:
    """Cria backup com timestamp antes de sobrescrever arquivo existente."""
    if not source.exists():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    parent_tag = source.parent.name or "root"
    dest = backup_dir / f"{parent_tag}_{source.name}.{stamp}.bak"
    shutil.copy2(source, dest)
    return dest


def apply_to_configs(
    config_paths: list[Path],
    entries: dict[str, dict[str, Any]],
    backup_dir: Path,
    apply: bool = False,
    preserve_existing_filmcraft: bool = True,
) -> list[dict[str, Any]]:
    """Executa dry-run ou aplicação real sobre os arquivos mcp_config.json."""
    results: list[dict[str, Any]] = []
    for path in config_paths:
        current = load_mcp_config(path)
        updated = merge_mcp_config(
            current,
            entries,
            preserve_existing_filmcraft=preserve_existing_filmcraft,
        )
        changed = current != updated
        backup_path: Path | None = None
        if apply and changed:
            backup_path = backup_file(path, backup_dir)
            write_json_atomic(path, updated)
        results.append(
            {
                "path": str(path),
                "changed": changed,
                "applied": bool(apply and changed),
                "backup": str(backup_path) if backup_path else None,
                "servers": list(updated.get("mcpServers", {}).keys()),
            }
        )
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Registra MCPs do FilmCraft e EffectCraft nas configs globais do Antigravity."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Mostra mudanças sem alterar arquivos (padrão).")
    mode.add_argument("--apply", action="store_true", help="Aplica mudanças com backup automático.")
    parser.add_argument("--tools-root", type=Path, default=DEFAULT_TOOLS_ROOT, help="Raiz das ferramentas em E:/ferramentas.")
    parser.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR, help="Diretório para backups.")
    parser.add_argument("--filmcraft-port", type=int, default=9876, help="Porta bridge do FilmCraft.")
    parser.add_argument("--effectcraft-port", type=int, default=9877, help="Porta bridge do EffectCraft.")
    parser.add_argument(
        "--config",
        action="append",
        dest="configs",
        type=Path,
        help="Arquivo mcp_config.json alvo (repetível). Padrão: antigravity e config.",
    )
    parser.add_argument(
        "--skip-binary-check",
        action="store_true",
        help="Pula verificação de executáveis no disco (útil para CI/testes).",
    )
    parser.add_argument(
        "--no-blender",
        action="store_true",
        help="Não inclui entrada MCP 'blender' (rust-blender-mcp).",
    )
    parser.add_argument(
        "--require-blender",
        action="store_true",
        help="Exige binário rust-blender-mcp presente no disco ao registrar.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config_paths = args.configs if args.configs else DEFAULT_CONFIG_PATHS
    entries = build_mcp_entries(
        tools_root=args.tools_root,
        filmcraft_port=args.filmcraft_port,
        effectcraft_port=args.effectcraft_port,
        require_binaries=not args.skip_binary_check,
        include_blender=not args.no_blender,
        require_blender=args.require_blender,
    )
    results = apply_to_configs(
        config_paths=config_paths,
        entries=entries,
        backup_dir=args.backup_dir,
        apply=args.apply,
    )
    print(json.dumps({"mode": "apply" if args.apply else "dry-run", "results": results}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
