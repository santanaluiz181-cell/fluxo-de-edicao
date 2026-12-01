// Captura página local que expõe window.quadro(segundos) para MOV qtrle com canal alfa.
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import { dirname, join, resolve } from "node:path";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { constants, copyFileSync, existsSync, mkdtempSync, rmSync } from "node:fs";

const [html, destino, largura, altura, duracao, fps = "30"] = process.argv.slice(2);
if (!html || !destino || ![largura, altura, duracao, fps].every(v => Number(v) > 0 && Number.isFinite(Number(v)))) {
  throw new Error("Uso: node animar.mjs cena.html arquivo.mov largura altura segundos [fps]");
}
if (existsSync(destino)) throw new Error("Escolha um novo nome para o vídeo da animação.");

function loadChromium() {
  const candidates = [
    resolve("package.json"),
    "E:/ferramentas/motlab/package.json",
  ];
  for (const pkgPath of candidates) {
    if (!existsSync(pkgPath)) continue;
    try {
      const req = createRequire(pkgPath);
      const pw = req("playwright");
      if (pw?.chromium) return pw.chromium;
    } catch {
      // Tenta próximo candidato
    }
  }
  throw new Error("Playwright não encontrado (verificado diretório atual e E:/ferramentas/motlab).");
}

const chromium = loadChromium();
const browser = await chromium.launch({ headless: true });
let codificador;
let pastaTemporaria;
try {
  pastaTemporaria = mkdtempSync(join(dirname(resolve(destino)), "cena-"));
  const temporario = join(pastaTemporaria, "cena.mov");
  const pagina = await browser.newPage({
    viewport: { width: Number(largura), height: Number(altura) },
    deviceScaleFactor: 1,
  });
  await pagina.goto(pathToFileURL(resolve(html)).href);
  await pagina.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].map(img => img.decode()));
    if (typeof window.quadro !== "function") throw new Error("Defina window.quadro(segundos) na página.");
  });
  codificador = spawn(
    "ffmpeg",
    ["-loglevel", "error", "-n", "-f", "image2pipe", "-framerate", fps, "-i", "pipe:0", "-an", "-c:v", "qtrle", "-pix_fmt", "argb", temporario],
    { stdio: ["pipe", "ignore", "inherit"] }
  );
  const concluido = once(codificador, "close");
  concluido.catch(() => {});
  let erroDeEntrada;
  codificador.stdin.on("error", e => { erroDeEntrada = e; });
  for (let i = 0; i < Math.ceil(Number(duracao) * Number(fps)); i++) {
    await pagina.evaluate(tempo => window.quadro(tempo), i / Number(fps));
    const png = await pagina.screenshot({ omitBackground: true });
    if (erroDeEntrada || codificador.exitCode !== null) {
      throw erroDeEntrada ?? new Error("FFmpeg encerrou durante a captura.");
    }
    await new Promise((aceitar, rejeitar) => codificador.stdin.write(png, erro => (erro ? rejeitar(erro) : aceitar())));
  }
  codificador.stdin.end();
  const [codigo] = await concluido;
  if (codigo !== 0) throw new Error("Falha ao codificar a animação.");
  copyFileSync(temporario, destino, constants.COPYFILE_EXCL);
  console.log(resolve(destino));
} catch (erro) {
  if (codificador?.pid && codificador.exitCode === null && !codificador.killed) {
    const fechado = once(codificador, "close").catch(() => {});
    codificador.kill();
    await fechado;
  }
  throw erro;
} finally {
  await browser.close();
  if (pastaTemporaria) rmSync(pastaTemporaria, { recursive: true, force: true });
}
