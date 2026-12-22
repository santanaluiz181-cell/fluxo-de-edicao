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


def calcular_geometria_legenda(w: int, h: int, cfg: dict) -> dict:
    """Calcula dimensões de legenda proporcionais tanto para 9:16 quanto para 16:9."""
    is_vertical = h > w
    tamanho_padrao = round(w * 0.061) if is_vertical else round(h * 0.052)
    margem_padrao = round(h * 0.12) if is_vertical else round(h * 0.08)
    margem_lateral = round(w / 16) if is_vertical else round(w / 10)
    contorno_padrao = max(1.0, round(min(w, h) / 270.0, 2))
    return {
        "tamanho": int(cfg.get("tamanho", tamanho_padrao)),
        "margem": int(cfg.get("margem", margem_padrao)),
        "margem_lateral": int(cfg.get("margemLateral", margem_lateral)),
        "contorno": float(cfg.get("contorno", contorno_padrao)),
    }


def coletar_janelas_ocultas(camadas: list[dict], legenda_cfg: dict | bool) -> list[tuple[float, float]]:
    """Reúne e mescla janelas de tempo onde a legenda ASS deve ser suprimida (anti-duplicação)."""
    if legenda_cfg is False:
        return []
    ocultar_global = isinstance(legenda_cfg, dict) and bool(legenda_cfg.get("ocultarComCamadas", False))
    brutas: list[tuple[float, float]] = []
    for camada in camadas:
        if ocultar_global or camada.get("suprimirLegenda", False):
            brutas.append((float(camada["inicio"]), float(camada["fim"])))
    if not brutas:
        return []
    brutas.sort()
    mescladas: list[tuple[float, float]] = [brutas[0]]
    for ini, fim in brutas[1:]:
        prev_ini, prev_fim = mescladas[-1]
        if ini <= prev_fim:
            mescladas[-1] = (prev_ini, max(prev_fim, fim))
        else:
            mescladas.append((ini, fim))
    return mescladas


def filtrar_palavras_ocultas(palavras: list[dict], janelas_ocultas: list[tuple[float, float]]) -> list[dict]:
    """Remove palavras cujo núcleo cai dentro de uma janela suprimida por overlay de texto."""
    if not janelas_ocultas:
        return list(palavras)
    filtradas: list[dict] = []
    for p in palavras:
        p_ini, p_fim = float(p["ini"]), float(p["fim"])
        meio = (p_ini + p_fim) / 2.0
        p_dur = max(1e-6, p_fim - p_ini)
        oculta = False
        for w_ini, w_fim in janelas_ocultas:
            sobreposicao = max(0.0, min(p_fim, w_fim) - max(p_ini, w_ini))
            if (w_ini <= meio <= w_fim) or (sobreposicao / p_dur >= 0.5):
                oculta = True
                break
        if not oculta:
            filtradas.append(p)
    return filtradas


def validar_sfx(sfx_list: list[dict], dur: float) -> list[dict]:
    """Valida tempos e impede repetição consecutiva do mesmo arquivo ou tag de SFX."""
    if not sfx_list:
        return []
    normalizados: list[dict] = []
    for item in sfx_list:
        tempo = float(item["tempo"])
        if not math.isfinite(tempo) or tempo < 0 or tempo > dur + 0.04:
            raise ValueError(f"Tempo de SFX fora da duração ({dur:.2f}s): {item}")
        ganho = float(item.get("ganhoDb", -6.0))
        if not math.isfinite(ganho):
            raise ValueError(f"ganhoDb inválido no SFX: {item}")
        arquivo = str(item["arquivo"]).strip()
        if not arquivo:
            raise ValueError(f"SFX sem arquivo válido: {item}")
        tag = str(item.get("tag", "")).strip().lower()
        normalizados.append(
            {
                "arquivo": arquivo,
                "tempo": tempo,
                "ganhoDb": ganho,
                "tag": tag,
                "permitirRepetir": bool(item.get("permitirRepetir", False)),
            }
        )

    normalizados.sort(key=lambda entry: entry["tempo"])
    for idx in range(1, len(normalizados)):
        prev = normalizados[idx - 1]
        cur = normalizados[idx]
        if cur["permitirRepetir"]:
            continue
        same_file = cur["arquivo"].replace("\\", "/").lower() == prev["arquivo"].replace("\\", "/").lower()
        same_tag = bool(cur["tag"]) and cur["tag"] == prev["tag"]
        if same_file or same_tag:
            motivo = f"tag '{cur['tag']}'" if same_tag else f"arquivo '{cur['arquivo']}'"
            raise ValueError(
                f"SFX repetido consecutivamente ({motivo} em {prev['tempo']:.2f}s e {cur['tempo']:.2f}s). "
                "Varie o impacto ou defina 'permitirRepetir': true."
            )
    return normalizados


def montar_expressao_volume_tramos(ganho_base_db: float, tramos: list[dict], dur: float) -> str:
    """Constrói expressão FFmpeg de volume com crossfades suaves para música por tramos dramáticos."""
    base_lin = 10 ** (ganho_base_db / 20.0)
    if not tramos:
        return f"{base_lin:.6f}"

    expr = f"{base_lin:.6f}"
    # Ordena do último para o primeiro para que trechos iniciais fiquem externos e claros na árvore if()
    for tramo in sorted(tramos, key=lambda t: float(t["inicio"]), reverse=True):
        ini = max(0.0, float(tramo["inicio"]))
        fim = min(dur + 0.05, float(tramo["fim"]))
        if fim <= ini:
            raise ValueError(f"Tramo musical inválido (fim <= inicio): {tramo}")
        modo = str(tramo.get("modo", "normal")).lower()
        if "ganhoDb" in tramo and tramo["ganhoDb"] is not None:
            target_lin = 10 ** (float(tramo["ganhoDb"]) / 20.0)
        elif modo == "silencio":
            target_lin = 0.0001
        elif modo == "pulso":
            target_lin = 10 ** ((ganho_base_db - 10.0) / 20.0)
        elif modo == "tema":
            target_lin = 10 ** ((ganho_base_db + 4.0) / 20.0)
        else:
            target_lin = base_lin

        fade = min(float(tramo.get("fadeSeg", 0.15)), (fim - ini) / 2.0)
        if fade > 0.005:
            diff = target_lin - base_lin
            ramp_in = f"({base_lin:.6f}+{diff:.6f}*((t-{ini:.3f})/{fade:.3f}))"
            ramp_out = f"({target_lin:.6f}-{diff:.6f}*((t-{(fim - fade):.3f})/{fade:.3f}))"
            inner = f"if(lt(t,{ini + fade:.3f}),{ramp_in},if(gt(t,{fim - fade:.3f}),{ramp_out},{target_lin:.6f}))"
        else:
            inner = f"{target_lin:.6f}"
        expr = f"if(between(t,{ini:.3f},{fim:.3f}),{inner},{expr})"
    return expr


def planejar_chunks(dur: float, chunk_seg: float) -> list[tuple[float, float]]:
    """Divide a duração total em intervalos contíguos [t0, t1] para render escalável em long-form."""
    if chunk_seg <= 0 or dur <= 0:
        raise ValueError("dur e chunk_seg devem ser positivos.")
    chunks: list[tuple[float, float]] = []
    atual = 0.0
    while atual < dur - 1e-6:
        prox = min(dur, atual + chunk_seg)
        if dur - prox < 0.25 and chunks:
            chunks.append((atual, dur))
            break
        chunks.append((atual, prox))
        atual = prox
    return chunks


def legendas(
    arquivo: Path,
    palavras: list[dict],
    cfg: dict,
    w: int,
    h: int,
    dur: float,
    *,
    offset: float = 0.0,
    janelas_ocultas: list[tuple[float, float]] | None = None,
) -> None:
    fonte = cfg.get("fonte", "Arial")
    if any(c in fonte for c in ",\n\r"):
        raise ValueError("Nome da fonte inválido.")
    pos = {"baixo": 2, "centro": 5, "alto": 8}[cfg.get("posicao", "baixo")]
    grupo_max = int(cfg.get("palavrasPorVez", 4))
    if grupo_max < 1:
        raise ValueError("palavrasPorVez precisa ser positivo.")
    geo = calcular_geometria_legenda(w, h, cfg)
    margem = geo["margem"]
    margem_l = geo["margem_lateral"]
    tamanho = geo["tamanho"]
    espessura = geo["contorno"]
    frente = cor_ass(cfg.get("cor", "#FFFFFF"))
    borda = cor_ass(cfg.get("corContorno", "#121212"))
    destaque = cfg.get("destaque")
    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Fala,{fonte},{tamanho},{frente},{frente},{borda},&H00000000,0,0,0,0,100,100,0,0,1,{espessura},0,{pos},{margem_l},{margem_l},{margem},1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    visiveis = filtrar_palavras_ocultas(palavras, janelas_ocultas or [])
    falas: list[str] = []
    grupo: list[dict] = []

    def adicionar(palavras_do_grupo: list[dict]) -> None:
        if not palavras_do_grupo:
            return
        ini = palavras_do_grupo[0]["ini"]
        fim = min(offset + dur, palavras_do_grupo[-1]["fim"])
        textos = [texto_ass(p["txt"].strip()) for p in palavras_do_grupo]

        def evento(inicio: float, final: float, linha: str) -> None:
            rel_ini = max(0.0, inicio - offset)
            rel_fim = min(dur, final - offset)
            if rel_fim > rel_ini and tempo_ass(rel_fim) != tempo_ass(rel_ini):
                falas.append(f"Dialogue: 0,{tempo_ass(rel_ini)},{tempo_ass(rel_fim)},Fala,,0,0,0,,{linha}")

        if not destaque:
            evento(ini, fim, " ".join(textos))
            return
        tinta = cor_ass(destaque).replace("&H00", "&H") + "&"
        fonte_destaque = cfg.get("fonteDestaque")
        if fonte_destaque is not None:
            fonte_destaque = str(fonte_destaque).strip()
            if not fonte_destaque or any(c in fonte_destaque for c in ",\n\r{}"):
                raise ValueError("Nome de fonteDestaque inválido.")
        italico_destaque = bool(cfg.get("destaqueItalico", False))
        tag_destaque = r"\1c" + tinta
        if fonte_destaque:
            tag_destaque += r"\fn" + fonte_destaque
        if italico_destaque:
            tag_destaque += r"\i1"
        for i, palavra in enumerate(palavras_do_grupo):
            linha = textos.copy()
            linha[i] = "{" + tag_destaque + "}" + linha[i] + r"{\r}"
            proxima = palavras_do_grupo[i + 1]["ini"] if i + 1 < len(linha) else fim
            evento(palavra["ini"], min(proxima, fim), " ".join(linha))

    for p in visiveis:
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


def _fc_flag_ffmpeg() -> str:
    hlp = subprocess.run(["ffmpeg", "-hide_banner", "-h", "long"], capture_output=True, text=True).stdout
    return "-filter_complex_script" if "filter_complex_script" in hlp else "-/filter_complex"


def _validar_plano(projeto: Path, plano: dict) -> dict:
    """Valida parâmetros estruturais, arquivos, janelas e anti-repetição de SFX antes do render."""
    w, h, fps = int(plano["largura"]), int(plano["altura"]), int(plano.get("fps", 30))
    if min(w, h, fps) <= 0 or w % 2 or h % 2:
        raise ValueError("Use dimensões pares e positivas e FPS positivo.")
    voz = projeto / "fala/fala-tratada.wav"
    dados = ler_json(projeto / "fala/palavras.json")
    dur = duracao(voz)
    if abs(dados["duracao"] - dur) > 0.15:
        raise ValueError("A duração de palavras.json diverge do WAV. Use a mesma rodada de tratamento.")

    base = plano.get("base", "fala/fala-tratada.mp4")
    if base:
        video = projeto / base
        if not video.is_file():
            raise FileNotFoundError(f"Vídeo base ausente: {video}")
        if duracao(video) + max(0.04, 1 / fps) < dur:
            raise ValueError("A imagem de base termina antes da voz. Alinhe os planos à duração tratada.")

    camadas = plano.get("camadas", [])
    for camada in camadas:
        inicio, fim = float(camada["inicio"]), float(camada["fim"])
        if not 0 <= inicio < fim <= dur + 0.04:
            raise ValueError(f"Intervalo fora da fala: {camada['arquivo']}")
        arquivo = projeto / camada["arquivo"]
        if not arquivo.is_file():
            raise FileNotFoundError(f"Camada ausente: {arquivo}")
        if not camada.get("imagem", False) and duracao(arquivo) + 1 / fps < fim - inicio:
            raise ValueError(f"Animação curta para a janela: {arquivo.name}")

    musica = plano.get("musica")
    if musica:
        mpath = projeto / musica["arquivo"]
        if not mpath.is_file():
            raise FileNotFoundError(f"Trilha musical ausente: {mpath}")
        if musica.get("tramos"):
            montar_expressao_volume_tramos(float(musica.get("ganhoDb", -18.0)), musica["tramos"], dur)

    sfx_norm = validar_sfx(plano.get("sfx", []), dur)
    for item in sfx_norm:
        spath = projeto / item["arquivo"]
        if not spath.is_file():
            raise FileNotFoundError(f"SFX ausente: {spath}")

    legenda = plano.get("legenda", {})
    janelas_ocultas = coletar_janelas_ocultas(camadas, legenda)
    usar_chunks = (
        bool(plano.get("chunkSegundos"))
        or len(camadas) > 12
        or dur > 180.0
    )
    chunk_seg = float(plano.get("chunkSegundos") or 60.0) if usar_chunks else 0.0
    geo = calcular_geometria_legenda(w, h, legenda if isinstance(legenda, dict) else {})
    return {
        "w": w,
        "h": h,
        "fps": fps,
        "dur": dur,
        "voz": voz,
        "dados": dados,
        "base": base,
        "fundo": cor(plano.get("fundo", "#151515")),
        "camadas": camadas,
        "musica": musica,
        "sfx": sfx_norm,
        "legenda": legenda,
        "janelas_ocultas": janelas_ocultas,
        "geometria_legenda": geo,
        "usar_chunks": usar_chunks,
        "chunk_seg": chunk_seg,
    }


def _construir_entradas_e_filtros_audio(
    projeto: Path,
    voz_idx: int,
    first_extra_idx: int,
    musica: dict | None,
    sfx_norm: list[dict],
    dur: float,
    normalizar: bool,
) -> tuple[list[str], list[str], str]:
    """Constrói cadeia de áudio contínua (voz + sidechain/tramos + SFX + limiter + loudnorm)."""
    entradas: list[str] = []
    filtros: list[str] = []
    idx = first_extra_idx
    mix_labels: list[str] = []

    needs_mix = bool(musica) or bool(sfx_norm)
    if musica and musica.get("ducking", True):
        filtros.append(
            f"[{voz_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[voz_mix][voz_sc]"
        )
        mix_labels.append("[voz_mix]")
    elif needs_mix or normalizar:
        filtros.append(f"[{voz_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo[voz_mix]")
        mix_labels.append("[voz_mix]")
    else:
        return entradas, filtros, f"{voz_idx}:a:0"

    if musica:
        entradas.extend(["-stream_loop", "-1", "-i", str(projeto / musica["arquivo"])])
        ganho_db = float(musica.get("ganhoDb", -18.0))
        tramos = musica.get("tramos", [])
        vol_expr = montar_expressao_volume_tramos(ganho_db, tramos, dur)
        eval_mode = ":eval=frame" if tramos else ""
        filtros.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
            f"volume='{vol_expr}'{eval_mode}[trilha_raw]"
        )
        if musica.get("ducking", True):
            filtros.append(
                "[trilha_raw][voz_sc]sidechaincompress=threshold=0.03:ratio=4:attack=35:release=350[trilha]"
            )
        else:
            filtros.append("[trilha_raw]anull[trilha]")
        mix_labels.append("[trilha]")
        idx += 1

    for s_i, item in enumerate(sfx_norm):
        entradas.extend(["-i", str(projeto / item["arquivo"])])
        delay_ms = max(0, round(item["tempo"] * 1000))
        label = f"[sfx{s_i}]"
        filtros.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={item['ganhoDb']}dB,adelay={delay_ms}:all=1{label}"
        )
        mix_labels.append(label)
        idx += 1

    pos_chain = "alimiter=limit=0.95:latency=1"
    if normalizar:
        pos_chain += ",loudnorm=I=-14:TP=-1.5:LRA=7"

    if len(mix_labels) == 1:
        filtros.append(f"{mix_labels[0]}{pos_chain}[aout]")
    else:
        filtros.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
            f"{pos_chain}[aout]"
        )
    return entradas, filtros, "[aout]"


def _construir_grafo_video(
    projeto: Path,
    plano: dict,
    ctx: dict,
    t0: float,
    t1: float,
    *,
    video_input_offset: int,
    ass_filename: str | None,
) -> tuple[list[str], list[str], str]:
    """Constrói inputs e filtros de vídeo apenas para as camadas ativas na janela [t0, t1]."""
    w, h, fps = ctx["w"], ctx["h"], ctx["fps"]
    seg_dur = t1 - t0
    fundo = ctx["fundo"]
    entradas: list[str] = []

    if ctx["base"]:
        video = projeto / ctx["base"]
        if t0 > 0:
            entradas.extend(["-ss", f"{t0:.3f}"])
        entradas.extend(["-t", f"{seg_dur:.3f}", "-i", str(video)])
    else:
        entradas.extend(["-f", "lavfi", "-i", f"color=c=0x{fundo}:s={w}x{h}:r={fps}:d={seg_dur:.3f}"])

    if plano.get("enquadramento", "conter") == "preencher":
        ajustar = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    else:
        ajustar = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:0x{fundo}"

    filtros = [f"[0:v]setpts=PTS-STARTPTS,{ajustar},setsar=1,fps={fps}[base]"]
    atual = "base"

    ativas = [
        c for c in ctx["camadas"]
        if float(c["fim"]) > t0 + 1e-6 and float(c["inicio"]) < t1 - 1e-6
    ]
    for offset_idx, camada in enumerate(ativas):
        inp_idx = video_input_offset + offset_idx
        c_ini, c_fim = float(camada["inicio"]), float(camada["fim"])
        vis_ini = max(c_ini, t0)
        vis_fim = min(c_fim, t1)
        rel_ini = vis_ini - t0
        rel_fim = vis_fim - t0
        seek_in = max(0.0, vis_ini - c_ini)
        dur_in = vis_fim - vis_ini
        arquivo = projeto / camada["arquivo"]
        if camada.get("imagem", False):
            entradas.extend(["-loop", "1", "-framerate", str(fps)])
        elif seek_in > 0:
            entradas.extend(["-ss", f"{seek_in:.3f}"])
        entradas.extend(["-t", f"{dur_in:.3f}", "-i", str(arquivo)])
        largura = int(camada.get("largura", w))
        x, y = int(camada.get("x", 0)), int(camada.get("y", 0))
        filtros.append(
            f"[{inp_idx}:v]scale={largura}:-2,setsar=1,fps={fps},format=rgba,"
            f"setpts=PTS-STARTPTS+{rel_ini:.3f}/TB[c{inp_idx}]"
        )
        filtros.append(
            f"[{atual}][c{inp_idx}]overlay=x={x}:y={y}:eof_action=pass:repeatlast=0:"
            f"enable='gte(t,{rel_ini:.3f})*lt(t,{rel_fim:.3f})'[v{inp_idx}]"
        )
        atual = f"v{inp_idx}"

    if ass_filename:
        filtros.append(f"[{atual}]ass=filename={ass_filename}:fontsdir=fontes[comleg]")
        atual = "comleg"
    filtros.append(f"[{atual}]format=yuv420p[vout]")
    return entradas, filtros, "[vout]"


def _reservar_destino(pasta: Path) -> Path:
    versao = 1
    while True:
        destino = pasta / f"video-v{versao:02}.mp4"
        try:
            reserva = destino.open("xb")
        except FileExistsError:
            versao += 1
            continue
        reserva.close()
        return destino


def montar(projeto: Path, plano: dict, disp: str) -> Path:
    ctx = _validar_plano(projeto, plano)
    w, h, fps, dur = ctx["w"], ctx["h"], ctx["fps"], ctx["dur"]
    legenda = ctx["legenda"]
    normalizar = bool(plano.get("normalizar", False))
    fc_flag = _fc_flag_ffmpeg()
    codecs = encoder(disp)

    pasta = projeto / "edicao/final"
    pasta.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=pasta) as tmp:
        trabalho = Path(tmp)
        if legenda is not False:
            (trabalho / "fontes").mkdir()
            for arquivo in legenda.get("arquivosFonte", []):
                origem = projeto / arquivo
                shutil.copy2(origem, trabalho / "fontes" / origem.name)

        saida = trabalho / "video.mp4"
        if not ctx["usar_chunks"]:
            v_entradas, v_filtros, v_map = _construir_grafo_video(
                projeto,
                plano,
                ctx,
                0.0,
                dur,
                video_input_offset=2,
                ass_filename="legenda.ass" if legenda is not False else None,
            )
            if legenda is not False:
                legendas(
                    trabalho / "legenda.ass",
                    ctx["dados"]["palavras"],
                    legenda,
                    w,
                    h,
                    dur,
                    offset=0.0,
                    janelas_ocultas=ctx["janelas_ocultas"],
                )
            ativas_count = len(ctx["camadas"])
            a_entradas, a_filtros, a_map = _construir_entradas_e_filtros_audio(
                projeto,
                voz_idx=1,
                first_extra_idx=2 + ativas_count,
                musica=ctx["musica"],
                sfx_norm=ctx["sfx"],
                dur=dur,
                normalizar=normalizar,
            )
            # Reordena inputs: [0]=base, [1]=voz, [2..]=camadas, [2+N..]=musica/sfx
            entradas = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
            # Primeiro input da lista v_entradas é o vídeo base
            # Separa apenas o base do restante de v_entradas usando "-i"
            base_end = v_entradas.index("-i") + 2
            entradas.extend(v_entradas[:base_end])
            entradas.extend(["-i", str(ctx["voz"])])
            entradas.extend(v_entradas[base_end:])
            entradas.extend(a_entradas)

            filtros = v_filtros + a_filtros
            (trabalho / "filtros.txt").write_text(";\n".join(filtros), encoding="utf-8")
            cmd = entradas + [
                fc_flag, "filtros.txt", "-map", v_map, "-map", a_map,
                "-t", f"{dur:.3f}", *codecs, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-movflags", "+faststart", str(saida),
            ]
            subprocess.run(cmd, cwd=trabalho, check=True)
        else:
            # Caminho escalável para vídeos longos: chunks de vídeo + faixa de áudio contínua sem emendas
            chunks = planejar_chunks(dur, ctx["chunk_seg"])
            chunk_files: list[Path] = []
            for c_idx, (t0, t1) in enumerate(chunks):
                seg_dur = t1 - t0
                ass_name = f"leg_{c_idx:04d}.ass" if legenda is not False else None
                if ass_name is not None:
                    legendas(
                        trabalho / ass_name,
                        ctx["dados"]["palavras"],
                        legenda,
                        w,
                        h,
                        seg_dur,
                        offset=t0,
                        janelas_ocultas=ctx["janelas_ocultas"],
                    )
                v_entradas, v_filtros, v_map = _construir_grafo_video(
                    projeto,
                    plano,
                    ctx,
                    t0,
                    t1,
                    video_input_offset=1,
                    ass_filename=ass_name,
                )
                fc_name = f"filtros_{c_idx:04d}.txt"
                (trabalho / fc_name).write_text(";\n".join(v_filtros), encoding="utf-8")
                chunk_mp4 = trabalho / f"chunk_{c_idx:04d}.mp4"
                cmd_chunk = [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    *v_entradas,
                    fc_flag, fc_name, "-map", v_map, "-an",
                    "-t", f"{seg_dur:.3f}", *codecs, str(chunk_mp4),
                ]
                subprocess.run(cmd_chunk, cwd=trabalho, check=True)
                chunk_files.append(chunk_mp4)

            concat_txt = trabalho / "chunks.txt"
            concat_txt.write_text(
                "\n".join(f"file '{cf.name}'" for cf in chunk_files) + "\n",
                encoding="utf-8",
            )
            audio_m4a = trabalho / "audio_master.m4a"
            a_entradas, a_filtros, a_map = _construir_entradas_e_filtros_audio(
                projeto,
                voz_idx=0,
                first_extra_idx=1,
                musica=ctx["musica"],
                sfx_norm=ctx["sfx"],
                dur=dur,
                normalizar=normalizar,
            )
            if a_filtros:
                (trabalho / "filtros_audio.txt").write_text(";\n".join(a_filtros), encoding="utf-8")
                cmd_audio = [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-i", str(ctx["voz"]), *a_entradas,
                    fc_flag, "filtros_audio.txt", "-map", a_map,
                    "-t", f"{dur:.3f}", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(audio_m4a),
                ]
            else:
                cmd_audio = [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-i", str(ctx["voz"]),
                    "-t", f"{dur:.3f}", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(audio_m4a),
                ]
            subprocess.run(cmd_audio, cwd=trabalho, check=True)

            cmd_mux = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-f", "concat", "-safe", "0", "-i", concat_txt.name,
                "-i", audio_m4a.name,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "copy",
                "-movflags", "+faststart", str(saida),
            ]
            subprocess.run(cmd_mux, cwd=trabalho, check=True)

        if abs(duracao(saida) - dur) > max(0.15, 3 / fps):
            raise ValueError("Duração final fora do esperado.")
        destino = _reservar_destino(pasta)
        try:
            saida.replace(destino)
        except OSError:
            destino.unlink(missing_ok=True)
            raise
        modo_str = "chunks" if ctx["usar_chunks"] else "single-pass"
        print(f"{destino} | {dur:.2f} s | {codecs[1]} | {modo_str}")
        return destino


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("projeto", type=Path)
    cli.add_argument("--plano", default="edicao/montagem.json")
    cli.add_argument("--encoder", choices=["auto", "cpu"], default="auto")
    cli.add_argument("--validar", action="store_true", help="Valida o plano e regras anti-repetição sem renderizar.")
    args = cli.parse_args()
    raiz = args.projeto.resolve()
    plano_carregado = ler_json(raiz / args.plano)
    if args.validar:
        info = _validar_plano(raiz, plano_carregado)
        print(
            json.dumps(
                {
                    "ok": True,
                    "resolucao": f"{info['w']}x{info['h']}",
                    "fps": info["fps"],
                    "duracao": round(info["dur"], 3),
                    "camadas": len(info["camadas"]),
                    "sfx": len(info["sfx"]),
                    "janelas_legenda_suprimidas": len(info["janelas_ocultas"]),
                    "geometria_legenda": info["geometria_legenda"],
                    "modo_render": "chunks" if info["usar_chunks"] else "single-pass",
                    "chunk_seg": info["chunk_seg"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        montar(raiz, plano_carregado, args.encoder)
