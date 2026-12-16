import hashlib
import json
import os
import pathlib
import platform
import shutil
import subprocess
import struct
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
V = json.loads((ROOT / "piper/versions.json").read_text(encoding="utf-8"))
TARGETS = {"linux-x64": ("Linux", "x86_64", "linux", "5.15.0", "linux-x64"),
           "darwin-x64": ("Darwin", "x86_64", "darwin", "22.4.0", "osx-x86_64"),
           "win32-x64": ("Windows", "AMD64", "win32", "10.0.0", "win-x64"),
           "win32-ia32": ("Windows", "AMD64", "win32", "10.0.0", "win-x86")}
target = sys.argv[1]
system, machine, os_id, min_os, ort_dir = TARGETS[target]
if platform.system() != system or platform.machine().lower() != machine.lower():
    raise RuntimeError(f"Runner incompatível: {platform.system()} {platform.machine()}")
work = ROOT / "work"
dist = ROOT / "dist"
work.mkdir(exist_ok=True)
dist.mkdir(exist_ok=True)
if any(dist.iterdir()):
    raise RuntimeError("dist deve estar vazio")
src, build, install, bundle = (work / name for name in ("piper", "build", "install", "bundle"))
for p in (src, build, install, bundle):
    if p.exists():
        raise RuntimeError(f"Use diretório de trabalho limpo: {p}")
log = work / "build.log"

def run(*args, cwd=ROOT):
    args = [str(arg) for arg in args]
    print(" ".join(args), flush=True)
    with log.open("a", encoding="utf-8") as out:
        out.write("\n" + " ".join(args) + "\n")
        process = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        for line in process.stdout:
            print(line, end="", flush=True)
            out.write(line)
        if process.wait():
            raise RuntimeError(f"Falha: {args[0]}")

def capture(*args, cwd=ROOT):
    return subprocess.check_output([str(x) for x in args], cwd=cwd).decode("utf-8", errors="replace").strip()

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

def write(p, text):
    p.write_text(text, encoding="utf-8")

patch = ROOT / "piper/patches/0001-libpiper-espeak-ng-724808c5.patch"
patch_hash = sha(patch)
if patch_hash != V["patch_sha256"]:
    raise RuntimeError(f"Patch divergente: esperado {V['patch_sha256']}; recebido {patch_hash}. Confira .gitattributes e as quebras de linha LF.")
print(f"Patch SHA-256 validado: {patch_hash}", flush=True)
run("git", "init", src)
run("git", "-C", src, "config", "core.autocrlf", "false")
run("git", "-C", src, "remote", "add", "origin", V["piper"]["url"])
run("git", "-C", src, "fetch", "--depth=1", "origin", V["piper"]["commit"])
run("git", "-C", src, "checkout", "--detach", "FETCH_HEAD")
if capture("git", "-C", src, "rev-parse", "HEAD") != V["piper"]["commit"]:
    raise RuntimeError("Commit Piper divergente")
run("git", "-C", src, "apply", "--check", patch)
run("git", "-C", src, "apply", patch)
if target == "win32-ia32":
    cmake_path = src / "libpiper/CMakeLists.txt"
    cmake_text = cmake_path.read_text(encoding="utf-8")
    anchor = 'set(ONNXRUNTIME_PREFIX "onnxruntime-win-x64-${ONNXRUNTIME_VERSION}")\n        set(ONNXRUNTIME_RID "win-x64")'
    replacement = 'if(NOT CMAKE_SIZEOF_VOID_P EQUAL 4)\n            message(FATAL_ERROR "SpotDeck ia32 requires a 32-bit compiler target")\n        endif()\n        set(ONNXRUNTIME_PREFIX "onnxruntime-win-x86-${ONNXRUNTIME_VERSION}")\n        set(ONNXRUNTIME_RID "win-x86")'
    if cmake_text.count(anchor) != 1:
        raise RuntimeError("Seleção ONNX Windows divergente do código-fonte fixado")
    cmake_path.write_text(cmake_text.replace(anchor, replacement, 1), encoding="utf-8", newline="\n")
args = ["cmake", "-S", src / "libpiper", "-B", build, "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_INSTALL_PREFIX={install}", "-DCMAKE_INSTALL_LIBDIR=lib", "-DCMAKE_POLICY_VERSION_MINIMUM=3.5", "-DPIPER_BUILD_TESTS=OFF", "-DONNXRUNTIME_VERSION=1.22.0", f"-DONNXRUNTIME_SHA256={V['onnxruntime']['sha256']}"]
if system == "Windows":
    args += ["-G", "Visual Studio 17 2022", "-A", "Win32" if target == "win32-ia32" else "x64"]
elif system == "Darwin":
    args += ["-G", "Ninja", "-DCMAKE_OSX_ARCHITECTURES=x86_64", "-DCMAKE_OSX_DEPLOYMENT_TARGET=13.3", "-DCMAKE_INSTALL_RPATH=@loader_path"]
    os.environ["MACOSX_DEPLOYMENT_TARGET"] = "13.3"
else:
    args += ["-G", "Ninja", "-DCMAKE_INSTALL_RPATH=$ORIGIN"]
run(*args)
run("cmake", "--build", build, "--config", "Release", "--parallel", "2")
run("cmake", "--install", build, "--config", "Release")
espeak = build / "espeak_ng/src/espeak_ng_external"
jtalk = build / "open_jtalk/src/openjtalk_external"
for key, path in (("espeak", espeak), ("open_jtalk", jtalk)):
    if capture("git", "-C", path, "rev-parse", "HEAD") != V[key]["commit"]:
        raise RuntimeError(f"Commit divergente: {key}")
ort = src / "libpiper/lib" / f"onnxruntime-{ort_dir}-1.22.0"
nuget = src / "libpiper/download/microsoft.ml.onnxruntime.1.22.0.nupkg"
if sha(nuget) != V["onnxruntime"]["sha256"]:
    raise RuntimeError("NuGet divergente")
bundle.mkdir()
exe = "piper_exe.exe" if system == "Windows" else "piper_exe"
copy(install / "bin" / exe, bundle / exe)
if system == "Windows":
    for f in (install / "bin").glob("*.dll"):
        copy(f, bundle / f.name)
    for name in ("piper.dll", "onnxruntime.dll", "onnxruntime_providers_shared.dll") if target == "win32-ia32" else ("piper.dll", "onnxruntime.dll"):
        if not (bundle / name).is_file():
            raise RuntimeError(f"DLL ausente: {name}")
    if target == "win32-ia32":
        for binary in [bundle / exe, *sorted(bundle.glob("*.dll"))]:
            with binary.open("rb") as stream:
                if stream.read(2) != b"MZ":
                    raise RuntimeError(f"Executável PE inválido: {binary}")
                stream.seek(0x3c)
                offset = struct.unpack("<I", stream.read(4))[0]
                stream.seek(offset)
                header = stream.read(6)
            if len(header) != 6 or header[:4] != b"PE\x00\x00":
                raise RuntimeError(f"Cabeçalho PE inválido: {binary}; bytes={header.hex()}")
            pe_machine = struct.unpack("<H", header[4:6])[0]
            if pe_machine != 0x014c:
                raise RuntimeError(f"Binário não é Windows x86: {binary}; machine=0x{pe_machine:04x}; esperado=0x014c")
            print(f"PE x86 validado: {binary.name}; machine=0x{pe_machine:04x}")
elif system == "Darwin":
    for name in ("libpiper.dylib", "libonnxruntime.1.22.0.dylib"):
        copy(install / "lib" / name, bundle / name)
    for name in (exe, "libpiper.dylib"):
        run("codesign", "--force", "--sign", "-", bundle / name)
else:
    copy(install / "lib/libpiper.so", bundle / "libpiper.so")
    copy(install / "lib/libonnxruntime.so.1", bundle / "libonnxruntime.so.1")
    copy(install / "lib/libonnxruntime_providers_shared.so", bundle / "libonnxruntime_providers_shared.so")
shutil.copytree(install / "share/espeak-ng-data", bundle / "espeak-ng-data")
copy(src / "COPYING", bundle / "COPYING")
for directory, base, names in (
    ("piper1-gpl", src, ["COPYING", "licenses/LICENSE.g2pW-Apache-2.0"]),
    ("espeak-ng", espeak, ["COPYING", "COPYING.BSD2", "COPYING.APACHE", "COPYING.UCD"]),
    ("ucd-tools", espeak / "src/ucd-tools", ["COPYING", "COPYING.UCD"]),
    ("open_jtalk", jtalk / "src", ["COPYING"]),
    ("mecab", jtalk / "src/mecab", ["COPYING"]),
    ("onnxruntime", ort, ["LICENSE", "ThirdPartyNotices.txt"]),
):
    for name in names:
        copy(base / name, bundle / "licenses" / directory / pathlib.Path(name).name)
for filename, folder in (("json.hpp", "nlohmann-json"), ("uni_algo.h", "uni-algo")):
    copy(src / "libpiper/include" / filename, bundle / "licenses" / folder / filename)
write(bundle / "NOTICE", "Piper 1.9.0 modificado pela SpotDeck: patch de eSpeak NG conforme SOURCE.md. GPL-3.0-or-later. Bibliotecas conservam seus avisos. Candidato para revisão; não publicar antes da conferência de fontes e dependências.\n")
write(bundle / "SOURCE.md", "Piper: " + V["piper"]["commit"] + "\neSpeak NG: " + V["espeak"]["commit"] + "\nOpen JTalk: " + V["open_jtalk"]["commit"] + "\nONNX Runtime: " + V["onnxruntime"]["commit"] + "\nFonte ONNX em recuperação: https://archive.softwareheritage.org/browse/directory/" + V["onnxruntime"]["swh_directory"] + "/\nVer arquivo de fontes de compilação correspondente ao candidato. Fonte completa do ONNX e condições de redistribuição ainda em revisão.\n")
if system == "Linux":
    for f in (bundle / exe, bundle / "libpiper.so", bundle / "libonnxruntime.so.1"):
        report = capture("ldd", f)
        print(report)
        if "not found" in report:
            raise RuntimeError("Dependência dinâmica ausente")
elif system == "Darwin":
    for f in (bundle / exe, bundle / "libpiper.dylib"):
        run("otool", "-L", f)
        run("otool", "-l", f)
run(bundle / exe, "--help", cwd=bundle)
files = []
for f in sorted(bundle.rglob("*")):
    if f.is_symlink():
        raise RuntimeError(f"Link simbólico não suportado no pacote: {f}")
    if f.is_file():
        if not 0 < f.stat().st_size <= 512 * 1024 * 1024:
            raise RuntimeError(f"Tamanho incompatível: {f}")
        files.append({"path": f.relative_to(bundle).as_posix(), "size": f.stat().st_size, "sha256": sha(f), "executable": f.name == exe})
if len({f["path"].lower() for f in files}) != len(files) or len(files) > 4096:
    raise RuntimeError("Manifesto incompatível com Player")
manifest = {"schema": 1, "type": "runtime", "id": "piper", "version": V["version"], "engine": "piper", "platform": os_id, "arch": "ia32" if target == "win32-ia32" else "x64", "min_os_release": min_os, "piper_version": "1.9.0", "espeak_ng_commit": V["espeak"]["commit"], "phoneme_types": ["espeak"], "executable": exe, "espeak_data_dir": "espeak-ng-data", "license": "GPL-3.0-or-later (agregado); ver NOTICE e licenses/", "notices": [f["path"] for f in files if f["path"] in ("COPYING", "NOTICE", "SOURCE.md") or f["path"].startswith("licenses/")], "source_reference": "SOURCE.md", "files": files}
write(bundle / "spotdeck-component.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
archive = dist / f"piper-{V['version']}-{target}-candidate.zip"
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
    for f in sorted(bundle.rglob("*")):
        if f.is_file():
            output.write(f, f.relative_to(bundle).as_posix())
write(dist / (archive.name + ".sha256"), f"{sha(archive)}  {archive.name}\n")
source_dir = work / "source-bundle"
source_dir.mkdir()
for key, repo in (("piper", src), ("espeak", espeak), ("open_jtalk", jtalk)):
    run("git", "-C", repo, "archive", "--format=tar.gz", f"--prefix={key}/", f"--output={source_dir / (key + '.tar.gz')}", "HEAD")
    write(source_dir / (key + "-changes.patch"), capture("git", "-C", repo, "diff", "--binary", "HEAD") + "\n")
copy(patch, source_dir / patch.name)
copy(ROOT / "piper/versions.json", source_dir / "versions.json")
copy(ROOT / "piper/scripts/build.py", source_dir / "build.py")
copy(ROOT / ".github/workflows/build-piper.yml", source_dir / "build-piper.yml")
copy(log, source_dir / "build.log")
write(source_dir / "SOURCE-STATUS.md", "Fontes dos três repositórios e diferenças aplicadas. Não é ainda o conjunto completo para distribuição GPL: falta fechar fonte correspondente ONNX Runtime, dependências de construção e revisão das licenças.\n")
source_archive = pathlib.Path(shutil.make_archive(str(dist / f"piper-{V['version']}-{target}-build-sources"), "gztar", source_dir))
write(dist / (source_archive.name + ".sha256"), f"{sha(source_archive)}  {source_archive.name}\n")
print("Candidato gerado. Síntese com as vozes homologadas, redistribuição de runtimes e fontes completas ainda precisam de aprovação.")
