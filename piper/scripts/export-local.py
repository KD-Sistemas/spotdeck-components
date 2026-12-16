import hashlib
import json
import pathlib
import sys
import zipfile

repo = pathlib.Path(sys.argv[1]).expanduser().resolve()
out = pathlib.Path(sys.argv[2]).expanduser().resolve()
out.mkdir(parents=True, exist_ok=True)
entries = [
    ("runtime/piper/1.9.0-spotdeck.1/macos-arm64", "piper", "1.9.0-spotdeck.1", "runtime", "piper-1.9.0-spotdeck.1-darwin-arm64"),
    ("voices/pt_BR-faber-medium/2026.11.12-75e913eb", "pt_BR-faber-medium", "2026.11.12-75e913eb", "voice", "pt_BR-faber-medium-2026.11.12-75e913eb"),
    ("voices/pt_BR-cadu-medium/2026.11.09-d5a662e3", "pt_BR-cadu-medium", "2026.11.09-d5a662e3", "voice", "pt_BR-cadu-medium-2026.11.09-d5a662e3"),
]
def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

for relative, ident, version, kind, name in entries:
    base = repo / relative
    mp = base / "spotdeck-component.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    if (m["schema"], m["id"], m["version"], m["type"], m["engine"]) != (1, ident, version, kind, "piper"):
        raise RuntimeError(f"Identidade divergente: {mp}")
    if kind == "runtime" and (m["platform"], m["arch"], m["espeak_ng_commit"]) != ("darwin", "arm64", "724808c5a83f9ef95fdd0db886ba7ba537ff224a"):
        raise RuntimeError("Runtime não corresponde ao homologado")
    seen = set()
    paths = []
    for f in m["files"]:
        rel = pathlib.PurePosixPath(f["path"])
        if rel.is_absolute() or ".." in rel.parts or "\\" in f["path"] or ":" in f["path"] or f["path"].lower() in seen or f["path"] == "spotdeck-component.json":
            raise RuntimeError(f"Caminho inválido: {rel}")
        seen.add(f["path"].lower())
        p = base / rel
        if not p.resolve().is_relative_to(base.resolve()) or p.is_symlink() or not p.is_file() or p.stat().st_size != f["size"] or sha(p) != f["sha256"]:
            raise RuntimeError(f"Arquivo divergente: {p}")
        paths.append(p)
    output = out / (name + ".zip")
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.write(mp, mp.name)
        for p in paths:
            archive.write(p, p.relative_to(base).as_posix())
    (out / (output.name + ".sha256")).write_text(f"{sha(output)}  {output.name}\n", encoding="utf-8")
    print(f"{output.name}: {len(paths)} arquivos verificados")
print("Pacotes locais preparados. Nenhum arquivo enviado ou publicado.")
