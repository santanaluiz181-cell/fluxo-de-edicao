#!/usr/bin/env python3
"""Orquestrador honesto para LPengYang/MotionClone (Trilha A) com validação estrita de CUDA/pesos."""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_MOTIONCLONE_DIR = Path("E:/ferramentas/MotionClone")

MODE_SPECS: dict[str, dict[str, Any]] = {
    "t2v_camera": {
        "script": "t2v_video_sample.py",
        "config": "configs/t2v_camera.yaml",
        "requires_condition_image": False,
        "requires_sparsectrl": False,
    },
    "t2v_object": {
        "script": "t2v_video_sample.py",
        "config": "configs/t2v_object.yaml",
        "requires_condition_image": False,
        "requires_sparsectrl": False,
    },
    "i2v_rgb": {
        "script": "i2v_video_sample.py",
        "config": "configs/i2v_rgb.yaml",
        "requires_condition_image": True,
        "requires_sparsectrl": True,
    },
    "i2v_sketch": {
        "script": "i2v_video_sample.py",
        "config": "configs/i2v_sketch.yaml",
        "requires_condition_image": True,
        "requires_sparsectrl": True,
    },
}


def validate_mode(mode: str) -> dict[str, Any]:
    """Valida modo de inferência suportado pelo LPengYang/MotionClone."""
    if mode not in MODE_SPECS:
        valid = ", ".join(sorted(MODE_SPECS))
        raise ValueError(f"Modo MotionClone inválido: {mode!r}. Use um de: {valid}.")
    return MODE_SPECS[mode]


def check_environment(
    motionclone_dir: Path = DEFAULT_MOTIONCLONE_DIR,
    requires_sparsectrl: bool = False,
) -> dict[str, Any]:
    """Verifica honestamente se repo, PyTorch, NVIDIA CUDA e checkpoints existem localmente."""
    repo_present = (
        (motionclone_dir / "t2v_video_sample.py").is_file()
        and (motionclone_dir / "i2v_video_sample.py").is_file()
        and (motionclone_dir / "configs" / "t2v_camera.yaml").is_file()
    )

    torch_spec = importlib.util.find_spec("torch")
    torch_installed = torch_spec is not None
    cuda_available = False
    gpu_name = "unknown"

    if torch_installed:
        import torch  # type: ignore

        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            gpu_name = str(torch.cuda.get_device_name(0))

    if gpu_name == "unknown":
        try:
            probe = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join '; '",
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if probe.returncode == 0 and probe.stdout.strip():
                gpu_name = probe.stdout.strip()
        except Exception:
            pass

    required_dirs = ["models/StableDiffusion", "models/Motion_Module"]
    if requires_sparsectrl:
        required_dirs.append("models/SparseCtrl")

    weight_exts = {".safetensors", ".ckpt", ".bin", ".pt", ".pth"}
    missing_checkpoints: list[str] = []
    for rel in required_dirs:
        p = motionclone_dir / rel
        has_weights = p.is_dir() and any(
            item.is_file() and item.stat().st_size > 0 and item.suffix.lower() in weight_exts
            for item in p.rglob("*")
        )
        if not has_weights:
            missing_checkpoints.append(rel)

    ready = bool(repo_present and torch_installed and cuda_available and not missing_checkpoints)
    return {
        "motionclone_dir": str(motionclone_dir),
        "repo_present": repo_present,
        "torch_installed": torch_installed,
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "missing_checkpoints": missing_checkpoints,
        "ready_for_local_inference": ready,
    }


def prepare_job(
    mode: str,
    video_path: Path,
    new_prompt: str,
    out_jsonl: Path,
    seed: int = 42,
    condition_image: Path | None = None,
    motionclone_dir: Path = DEFAULT_MOTIONCLONE_DIR,
) -> dict[str, Any]:
    """Valida parâmetros e grava arquivo .jsonl pronto para LPengYang/MotionClone."""
    spec = validate_mode(mode)
    if not isinstance(new_prompt, str) or not new_prompt.strip():
        raise ValueError("new_prompt não pode ser vazio.")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"seed inválido: {seed!r}. Deve ser inteiro.")
    if not video_path.is_file():
        raise FileNotFoundError(f"Vídeo de referência não encontrado: {video_path}")

    entry: dict[str, Any] = {
        "video_path": str(video_path).replace("\\", "/"),
        "new_prompt": new_prompt.strip(),
        "seed": seed,
    }

    if spec["requires_condition_image"]:
        if condition_image is None or not str(condition_image).strip():
            raise ValueError(f"Modo {mode} exige --condition-image.")
        if not condition_image.is_file():
            raise FileNotFoundError(f"Imagem condicionante não encontrada: {condition_image}")
        entry["condition_image_paths"] = [str(condition_image).replace("\\", "/")]

    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    out_jsonl.write_text(json.dumps(entry, ensure_ascii=False) + "\n", encoding="utf-8")

    env_report = check_environment(
        motionclone_dir=motionclone_dir,
        requires_sparsectrl=bool(spec["requires_sparsectrl"]),
    )
    command = [
        "python",
        spec["script"],
        "--inference_config",
        spec["config"],
        "--examples",
        str(out_jsonl).replace("\\", "/"),
    ]
    return {
        "schema": "fluxo-de-edicao/motionclone-job/v1",
        "mode": mode,
        "job_jsonl": str(out_jsonl),
        "entry": entry,
        "command": " ".join(command),
        "environment": env_report,
    }


def execute_job(job_report: dict[str, Any]) -> dict[str, Any]:
    """Executa inferência local apenas se CUDA e checkpoints estiverem validados; caso contrário falha rápido."""
    env = job_report["environment"]
    if not env["ready_for_local_inference"]:
        reasons: list[str] = []
        if not env["repo_present"]:
            reasons.append("repositório MotionClone ausente")
        if not env["torch_installed"] or not env["cuda_available"]:
            reasons.append(f"PyTorch/CUDA NVIDIA indisponível (GPU detectada: {env['gpu_name']})")
        if env["missing_checkpoints"]:
            reasons.append("checkpoints ausentes: " + ", ".join(env["missing_checkpoints"]))
        raise RuntimeError(
            "Inferência local LPengYang/MotionClone bloqueada ("
            + "; ".join(reasons)
            + "). Rode o JSONL gerado em uma máquina NVIDIA CUDA / Colab GPU ou use a Trilha B (/reanimate + EffectCraft/Motlab)."
        )

    motionclone_dir = Path(env["motionclone_dir"])
    cmd = job_report["command"].split(" ")
    proc = subprocess.run(cmd, cwd=str(motionclone_dir), check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"MotionClone falhou com código {proc.returncode}")
    return {"executed": True, "returncode": proc.returncode}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Orquestrador Dual-Track para LPengYang/MotionClone com checagem honesta de CUDA."
    )
    parser.add_argument("--check-env", action="store_true", help="Somente diagnostica repo, CUDA e pesos.")
    parser.add_argument("--mode", choices=sorted(MODE_SPECS), default="t2v_camera", help="Modo do MotionClone.")
    parser.add_argument("--video", type=Path, help="Vídeo de referência para extrair movimento.")
    parser.add_argument("--prompt", help="Novo prompt de cena/sujeito.")
    parser.add_argument("--condition-image", type=Path, help="Imagem inicial ou sketch (para i2v_rgb / i2v_sketch).")
    parser.add_argument("--seed", type=int, default=42, help="Semente aleatória (padrão: 42).")
    parser.add_argument(
        "--out-jsonl",
        type=Path,
        default=Path("motionclone_job.jsonl"),
        help="Arquivo .jsonl de saída.",
    )
    parser.add_argument(
        "--motionclone-dir",
        type=Path,
        default=DEFAULT_MOTIONCLONE_DIR,
        help="Caminho local do clone LPengYang/MotionClone.",
    )
    parser.add_argument("--execute", action="store_true", help="Tenta rodar inferência local (exige NVIDIA CUDA).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.check_env:
        spec = validate_mode(args.mode)
        print(
            json.dumps(
                check_environment(
                    motionclone_dir=args.motionclone_dir,
                    requires_sparsectrl=bool(spec["requires_sparsectrl"]),
                ),
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    if args.video is None or args.prompt is None:
        raise ValueError("Informe --video e --prompt (ou use --check-env).")

    report = prepare_job(
        mode=args.mode,
        video_path=args.video,
        new_prompt=args.prompt,
        out_jsonl=args.out_jsonl,
        seed=args.seed,
        condition_image=args.condition_image,
        motionclone_dir=args.motionclone_dir,
    )
    if args.execute:
        report["execution"] = execute_job(report)

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
