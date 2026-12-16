import hashlib
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import zipfile

root = pathlib.Path(__file__).resolve().parents[2]
versions = json.loads((root / "piper/versions.json").read_text(encoding="utf-8"))
target = sys.argv[1]
platform_id, arch = target.split("-", 1)
version = versions["version"]
repo = os.environ["GITHUB_REPOSITORY"]
tag = "piper-v1.9.0-spotdeck.1"
voices = {
    "pt_BR-faber-medium": "2026.11.12-75e913eb",
    "pt_BR-cadu-medium": "2026.11.09-d5a662e3",
}
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def fetch(name, folder):
    subprocess.run(["gh", "release", "download", tag, "--repo", repo, "--pattern", name, "--pattern", name + ".sha256", "--dir", str(folder)], check=True)
    path = folder / name
    if (folder / (name + ".sha256")).read_text(encoding="utf-8").split() != [sha(path), name]:
        raise RuntimeError(f"SHA-256 divergente: {name}")
    return path

def unpack(path, destination, kind, ident, ver):
    destination.mkdir()
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        for name in names:
            rel = pathlib.PurePosixPath(name)
            if rel.is_absolute() or ".." in rel.parts or "\\" in name or ":" in name or str(rel) != name:
                raise RuntimeError(f"Caminho inválido: {name}")
        if len(names) != len({name.lower() for name in names}):
            raise RuntimeError("Entradas duplicadas")
        m = json.loads(archive.read("spotdeck-component.json"))
        if tuple(m[key] for key in ("schema", "type", "id", "version", "engine")) != (1, kind, ident, ver, "piper"):
            raise RuntimeError(f"Manifesto divergente: {ident}")
        entries = m["files"]
        declared = {f["path"] for f in entries}
        if set(names) != declared | {"spotdeck-component.json"} or len(declared) != len(entries) or "spotdeck-component.json" in declared:
            raise RuntimeError("Conteúdo divergente")
        for f in entries:
            dest = destination / f["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(f["path"]) as inp, dest.open("xb") as out:
                import shutil
                shutil.copyfileobj(inp, out)
            if dest.stat().st_size != f["size"] or sha(dest) != f["sha256"]:
                raise RuntimeError(f"Arquivo divergente: {dest}")
            if f.get("executable"):
                dest.chmod(0o755)
        return m

def wav_info(path):
    data = path.read_bytes()
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise RuntimeError("WAV inválido")
    if struct.unpack_from("<I", data, 4)[0] + 8 != len(data):
        raise RuntimeError("RIFF truncado")
    pos, fmt, audio = 12, None, None
    while pos + 8 <= len(data):
        key, size = struct.unpack_from("<4sI", data, pos)
        pos += 8
        if pos + size > len(data):
            raise RuntimeError("Chunk WAV truncado")
        if key == b"fmt ":
            fmt = struct.unpack_from("<HHIIHH", data, pos)
        elif key == b"data":
            audio = data[pos:pos+size]
        pos += size + (size % 2)
    if fmt is None or audio is None:
        raise RuntimeError("WAV sem dados")
    code, channels, rate, byte_rate, align, bits = fmt
    if code not in (1, 3) or channels != 1 or rate != 22050 or align == 0 or not audio or len(audio) % align or not any(audio):
        raise RuntimeError(f"Áudio inválido: {fmt}")
    return len(audio) / (rate * align)

with tempfile.TemporaryDirectory() as tmp:
    folder = pathlib.Path(tmp)
    suffix = "" if target == "darwin-arm64" else "-candidate"
    path = fetch(f"piper-{version}-{target}{suffix}.zip", folder)
    runtime = folder / "runtime"
    m = unpack(path, runtime, "runtime", "piper", version)
    if (m["platform"], m["arch"], m["espeak_ng_commit"]) != (platform_id, arch, versions["espeak"]["commit"]):
        raise RuntimeError("Arquitetura ou eSpeak divergente")
    exe = runtime / m["executable"]
    exe.chmod(0o755)
    env = os.environ.copy()
    for key in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "PYTHONPATH"):
        env.pop(key, None)
    for ident, ver in voices.items():
        voice = folder / ident
        unpack(fetch(f"{ident}-{ver}.zip", folder), voice, "voice", ident, ver)
        models = list(voice.rglob("*.onnx"))
        if len(models) != 1:
            raise RuntimeError(f"Modelo ambíguo: {ident}")
        model = models[0]
        config = model.with_name(model.name + ".json")
        inference = json.loads(config.read_text(encoding="utf-8"))["inference"]
        output = folder / (ident + ".wav")
        args = [str(exe), "-m", str(model), "-c", str(config), "--noise-scale", str(inference["noise_scale"]), "--noise-w", str(inference["noise_w"]), "--length-scale", str(inference["length_scale"]), "-f", str(output)]
        subprocess.run(args, input="Olá! Esta é a previsão do tempo da SpotDeck para Curitiba.\n".encode("utf-8"), cwd=runtime, env=env, timeout=120, check=True)
        print(f"{target} / {ident}: WAV válido, {wav_info(output):.2f} segundos", flush=True)
print("Síntese concluída com as duas vozes. Não é uma aprovação de licenciamento nem de compatibilidade com todas as versões do sistema.")
