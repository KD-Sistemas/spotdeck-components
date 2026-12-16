import hashlib
import json
import pathlib
import tempfile
import urllib.request
import zipfile

versions = json.loads((pathlib.Path(__file__).resolve().parents[1] / "versions.json").read_text(encoding="utf-8"))
ort = versions["onnxruntime"]
with tempfile.TemporaryDirectory() as tmp:
    archive = pathlib.Path(tmp) / "onnxruntime.nupkg"
    urllib.request.urlretrieve(ort["url"], archive)
    if hashlib.file_digest(archive.open("rb"), "sha256").hexdigest() != ort["sha256"]:
        raise RuntimeError("Hash NuGet incorreto")
    with zipfile.ZipFile(archive) as package:
        names = package.namelist()
        files = [name for name in names if name.startswith("runtimes/win-x86/native/")]
        print("\n".join(files) or "Não há runtime win-x86 neste pacote.")
        required = {"runtimes/win-x86/native/onnxruntime.dll", "runtimes/win-x86/native/onnxruntime.lib"}
        print("Arquivos básicos presentes:", required.issubset(names))
        print("A presença dos arquivos não comprova compatibilidade do Piper. Nenhum build foi executado.")
