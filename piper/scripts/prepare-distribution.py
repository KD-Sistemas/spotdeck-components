import hashlib
import pathlib
import shutil
import sys
import tarfile

home = pathlib.Path(sys.argv[1]).expanduser().resolve()
local = pathlib.Path("dist/homologados").resolve()
out = pathlib.Path("dist/release-local").resolve()
source = home / "02.0-piper-runtime"
names = (
    "piper-1.9.0-spotdeck.1-darwin-arm64.zip",
    "pt_BR-faber-medium-2026.11.12-75e913eb.zip",
    "pt_BR-cadu-medium-2026.11.09-d5a662e3.zip",
)
pinned = {
    "piper1-gpl-6383ff2c30fc.tar.gz": "41808b73fc9f928b38afbdca104bd0ac902e22aa79dfe792537422a5cd5b4fa5",
    "espeak-ng-724808c5a83f.tar.gz": "ff1f93d668580125b1a12fc8712ab55cdf791d9506da72a93cac500cf84f77e4",
    "open_jtalk-4a1ef7089768.tar.gz": "d94e6f4869691fd2abb958091192397160dbfe999730cdbe2005e2ce6fc000c4",
    "0001-libpiper-espeak-ng-724808c5.patch": "56fa5b0e00aceb95ed0b923b5bf4f53e41412a68c2068ed79974e34be03a2c59",
    "piper-runtime-1.9.0-spotdeck.1-build-scripts.tar.gz": "f3b17519f718fd4b183541f827efa329b7aad66cdacb8a844ba6dfc4a0ee6646",
}

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

for name in names:
    path = local / name
    if (local / (name + ".sha256")).read_text(encoding="utf-8").split() != [sha(path), name]:
        raise RuntimeError(f"SHA-256 divergente: {name}")
for name, expected in pinned.items():
    if sha(source / "source" / name) != expected:
        raise RuntimeError(f"Fonte divergente: {name}")
if out.exists():
    raise RuntimeError(f"Diretório de saída já existe: {out}; preserve ou renomeie antes de repetir")
out.mkdir(parents=True)
for name in names:
    for n in (name, name + ".sha256"):
        shutil.copyfile(local / n, out / n)
archive = out / "piper-1.9.0-spotdeck.1-darwin-arm64-build-sources.tar.gz"
with tarfile.open(archive, "w:gz") as tar:
    for name in pinned:
        tar.add(source / "source" / name, arcname=name, recursive=False)
    for name in ("espeak-ng-724808c5-build-patch.diff", "src-c-vs-orig.diff", "onnxruntime-1.22.0-swh-verify.txt", "onnxruntime-1.22.0-deps.txt"):
        tar.add(source / "logs" / name, arcname="evidence/" + name, recursive=False)
(out / (archive.name + ".sha256")).write_text(f"{sha(archive)}  {archive.name}\n", encoding="utf-8")
print("Oito arquivos preparados em", out)
print("Fontes ONNX completas e revisão das licenças continuam pendentes.")
print("Nenhum arquivo enviado, publicado ou compilado.")
