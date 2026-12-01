"""Monta voz, imagem, animações alfa e legendas ASS karaokê com FFmpeg (GPU AMF/NVENC/QSV -> CPU). Python 3.10+."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def ler_json(arquivo: Path) -> dict:
    return json.loads(arquivo.read_text(encoding="utf-8-sig"))


def duracao(arquivo: Path) -> float:
    dados = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(arquivo)],
        text=True,
    )
    return float(dados.strip())


def cor(hexadecimal: str) -> str:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", hexadecimal):
        raise ValueError(f"Cor inválida: {hexadecimal}. Use #RRGGBB.")
    return hexadecimal[1:]


def cor_ass(hexadecimal: str) -> str:
    rgb = cor(hexadecimal)
    return "&H00" + rgb[4:6] + rgb[2:4] + rgb[:2]


def tempo_ass(segundos: float) -> str:
    total = round(segundos * 100)
    return f"{total // 360000}:{total // 6000 % 60:02}:{total // 100 % 60:02}.{total % 100:02}"


def texto_ass(string: str) -> str:
    return string.replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", r"\N")


def legendas(arquivo: Path, palavras: list[dict], cfg: dict, w: int, h: int, dur: float) -> None:
    fonte = cfg.get("fonte", "Arial")
    if any(c in fonte for c in ",\n\r"):
        raise ValueError("Nome da fonte inválido.")
    pos = {"baixo": 2, "centro": 5, "alto": 8}[cfg.get("posicao", "baixo")]
    grupo_max = int(cfg.get("palavrasPorVez", 4))
    if grupo_max < 1:
        raise ValueError("palavrasPorVez precisa ser positivo.")
    margem = int(cfg.get("margem", h * 0.12))
    tamanho = int(cfg.get("tamanho", w * 0.061))
    frente = cor_ass(cfg.get("cor", "#FFFFFF"))
    borda = cor_ass(cfg.get("corContorno", "#121212"))
    destaque = cfg.get("destaque")
    espessura = float(cfg.get("contorno", max(1, w / 400)))
    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Fala,{fonte},{tamanho},{frente},{frente},{borda},&H00000000,0,0,0,0,100,100,0,0,1,{espessura},0,{pos},{w // 16},{w // 16},{margem},1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    falas: list[str] = []
    grupo: list[dict] = []

    def adicionar(palavras_do_grupo: list[dict]) -> None:
        if not palavras_do_grupo:
            return
        ini = palavras_do_grupo[0]["ini"]
        fim = min(dur, palavras_do_grupo[-1]["fim"])
        textos = [texto_ass(p["txt"].strip()) for p in palavras_do_grupo]

        def evento(inicio: float, final: float, linha: str) -> None:
            if tempo_ass(final) != tempo_ass(inicio) and final > inicio:
                falas.append(f"Dialogue: 0,{tempo_ass(inicio)},{tempo_ass(final)},Fala,,0,0,0,,{linha}")

        if not destaque:
            evento(ini, fim, " ".join(textos))
            return
        tinta = cor_ass(destaque).replace("&H00", "&H") + "&"
        for i, palavra in enumerate(palavras_do_grupo):
            linha = textos.copy()
            linha[i] = r"{\1c" + tinta + "}" + linha[i] + r"{\r}"
            proxima = palavras_do_grupo[i + 1]["ini"] if i + 1 < len(linha) else fim
            evento(palavra["ini"], min(proxima, fim), " ".join(linha))

    for p in palavras:
        if not math.isfinite(p["ini"]) or not math.isfinite(p["fim"]) or p["fim"] < p["ini"] or p["ini"] < 0:
            raise ValueError(f"Tempo inválido em {p['txt']}")
        if grupo and (len(grupo) >= grupo_max or p.get("frase") != grupo[-1].get("frase") or p["ini"] - grupo[-1]["fim"] > 0.35):
            adicionar(grupo)
            grupo = []
        grupo.append(p)
    adicionar(grupo)
    arquivo.write_text(cabecalho + "\n".join(falas) + "\n", encoding="utf-8-sig")


def encoder(dispositivo: str) -> list[str]:
    """Testa encoders H.264 reais em hardware (AMD AMF -> NVIDIA NVENC -> Intel QSV -> CPU libx264)."""
    if dispositivo != "cpu":
        candidates = [
            ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "19", "-qp_p", "20"],
            ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0"],
            ["-c:v", "h264_qsv", "-global_quality", "20"],
        ]
        for enc in candidates:
            teste = subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=256x256", "-frames:v", "1", *enc, "-f", "null", "-"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if teste.returncode == 0:
                return enc
    return ["-c:v", "libx264", "-preset", "medium", "-crf", "19"]


def montar(projeto: Path, plano: dict, disp: str) -> Path:
    w, h, fps = int(plano["largura"]), int(plano["altura"]), int(plano.get("fps", 30))
    if min(w, h, fps) <= 0 or w % 2 or h % 2:
        raise ValueError("Use dimensões pares e positivas e FPS positivo.")
    voz = projeto / "fala/fala-tratada.wav"
    dados = ler_json(projeto / "fala/palavras.json")
    dur = duracao(voz)
    if abs(dados["duracao"] - dur) > 0.15:
        raise ValueError("A duração de palavras.json diverge do WAV. Use a mesma rodada de tratamento.")

    base = plano.get("base", "fala/fala-tratada.mp4")
    fundo = cor(plano.get("fundo", "#151515"))
    entradas: list[str] = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if base:
        video = projeto / base
        if duracao(video) + max(0.04, 1 / fps) < dur:
            raise ValueError("A imagem de base termina antes da voz. Alinhe os planos à duração tratada.")
        entradas.extend(["-i", str(video)])
    else:
        entradas.extend(["-f", "lavfi", "-i", f"color=c=0x{fundo}:s={w}x{h}:r={fps}:d={dur}"])
    entradas.extend(["-i", str(voz)])

    if plano.get("enquadramento", "conter") == "preencher":
        ajustar = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    else:
        ajustar = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:0x{fundo}"

    filtros = [f"[0:v]setpts=PTS-STARTPTS,{ajustar},setsar=1,fps={fps}[base]"]
    atual = "base"
    camadas = plano.get("camadas", [])
    for i, camada in enumerate(camadas, 2):
        inicio, fim = float(camada["inicio"]), float(camada["fim"])
        if not 0 <= inicio < fim <= dur + 0.04:
            raise ValueError(f"Intervalo fora da fala: {camada['arquivo']}")
        arquivo = projeto / camada["arquivo"]
        if camada.get("imagem", False):
            entradas.extend(["-loop", "1", "-framerate", str(fps)])
        elif duracao(arquivo) + 1 / fps < fim - inicio:
            raise ValueError(f"Animação curta para a janela: {arquivo.name}")
        entradas.extend(["-t", str(fim - inicio), "-i", str(arquivo)])
        largura = int(camada.get("largura", w))
        x, y = int(camada.get("x", 0)), int(camada.get("y", 0))
        filtros.append(f"[{i}:v]scale={largura}:-2,setsar=1,fps={fps},format=rgba,setpts=PTS-STARTPTS+{inicio}/TB[c{i}]")
        filtros.append(
            f"[{atual}][c{i}]overlay=x={x}:y={y}:eof_action=pass:repeatlast=0:enable='gte(t,{inicio})*lt(t,{fim})'[v{i}]"
        )
        atual = f"v{i}"

    pasta = projeto / "edicao/final"
    pasta.mkdir(parents=True, exist_ok=True)
    legenda = plano.get("legenda", {})
    if legenda is not False:
        filtros.append(f"[{atual}]ass=filename=legenda.ass:fontsdir=fontes[comleg]")
        atual = "comleg"
    filtros.append(f"[{atual}]format=yuv420p[vout]")

    som = "1:a:0"
    musica = plano.get("musica")
    if musica:
        entradas.extend(["-stream_loop", "-1", "-i", str(projeto / musica["arquivo"])])
        m = len(camadas) + 2
        ganho = float(musica["ganhoDb"])
        filtros.append(f"[{m}:a]volume={ganho}dB[trilha]")
        filtros.append("[1:a][trilha]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:latency=1[aout]")
        som = "[aout]"

    with tempfile.TemporaryDirectory(dir=pasta) as tmp:
        trabalho = Path(tmp)
        if legenda is not False:
            (trabalho / "fontes").mkdir()
            for arquivo in legenda.get("arquivosFonte", []):
                origem = projeto / arquivo
                shutil.copy2(origem, trabalho / "fontes" / origem.name)
            legendas(trabalho / "legenda.ass", dados["palavras"], legenda, w, h, dur)
        (trabalho / "filtros.txt").write_text(";\n".join(filtros), encoding="utf-8")
        saida = trabalho / "video.mp4"
        codecs = encoder(disp)
        hlp = subprocess.run(["ffmpeg", "-hide_banner", "-h", "long"], capture_output=True, text=True).stdout
        fc_flag = "-filter_complex_script" if "filter_complex_script" in hlp else "-/filter_complex"
        cmd = entradas + [
            fc_flag, "filtros.txt", "-map", "[vout]", "-map", som,
            "-t", str(dur), *codecs, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", str(saida),
        ]
        subprocess.run(cmd, cwd=trabalho, check=True)
        if abs(duracao(saida) - dur) > max(0.1, 2 / fps):
            raise ValueError("Duração final fora do esperado.")
        versao = 1
        while True:
            destino = pasta / f"video-v{versao:02}.mp4"
            try:
                reserva = destino.open("xb")
            except FileExistsError:
                versao += 1
                continue
            reserva.close()
            try:
                saida.replace(destino)
            except OSError:
                destino.unlink(missing_ok=True)
                raise
            break
        print(f"{destino} | {dur:.2f} s | {codecs[1]}")
        return destino


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("projeto", type=Path)
    cli.add_argument("--plano", default="edicao/montagem.json")
    cli.add_argument("--encoder", choices=["auto", "cpu"], default="auto")
    args = cli.parse_args()
    raiz = args.projeto.resolve()
    montar(raiz, ler_json(raiz / args.plano), args.encoder)
