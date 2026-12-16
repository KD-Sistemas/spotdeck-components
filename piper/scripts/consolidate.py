import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

root = pathlib.Path(__file__).resolve().parents[2]
repo = os.environ["GITHUB_REPOSITORY"]
versions = json.loads((root / "piper/versions.json").read_text(encoding="utf-8"))
version = versions["version"]
output = pathlib.Path(sys.argv[1]).resolve()
output.mkdir(parents=True, exist_ok=False)

def gh(*args):
    return subprocess.check_output(["gh", *args], encoding="utf-8")

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def valid_path(name):
    path = pathlib.PurePosixPath(name)
    return bool(name) and not path.is_absolute() and ".." not in path.parts and "\\" not in name and ":" not in name and str(path) == name

def check_hash(path):
    digest = sha(path)
    if path.with_name(path.name + ".sha256").read_text(encoding="utf-8").split() != [digest, path.name]:
        raise RuntimeError(f"SHA-256 divergente: {path.name}")
    return digest

def verify_candidate(path, target, os_id, arch):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len({name.lower() for name in names}) or any(not valid_path(name) for name in names):
            raise RuntimeError(f"Caminhos inválidos: {target}")
        manifest = json.loads(archive.read("spotdeck-component.json"))
        expected = (1, "runtime", "piper", version, "piper", os_id, arch, versions["espeak"]["commit"])
        actual = tuple(manifest[key] for key in ("schema", "type", "id", "version", "engine", "platform", "arch", "espeak_ng_commit"))
        if actual != expected or manifest["piper_version"] != versions["piper"]["version"]:
            raise RuntimeError(f"Identidade divergente: {target}: {actual}")
        entries = manifest["files"]
        declared = {f["path"] for f in entries}
        if len(entries) != len(declared) or set(names) != declared | {"spotdeck-component.json"} or "spotdeck-component.json" in declared:
            raise RuntimeError(f"Conteúdo diferente do manifesto: {target}")
        if manifest["executable"] not in declared or not set(manifest["notices"]).issubset(declared) or manifest["source_reference"] not in declared:
            raise RuntimeError(f"Referências incompletas: {target}")
        for entry in entries:
            name = entry["path"]
            if archive.getinfo(name).file_size != entry["size"]:
                raise RuntimeError(f"Tamanho divergente: {target}/{name}")
            with archive.open(name) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != entry["sha256"]:
                raise RuntimeError(f"Arquivo divergente: {target}/{name}")
        if os_id == "win32":
            expected_machine = 0x014c if arch == "ia32" else 0x8664
            for name in declared:
                if not name.lower().endswith((".exe", ".dll")):
                    continue
                with archive.open(name) as stream:
                    header = stream.read(64)
                    if len(header) != 64 or header[:2] != b"MZ":
                        raise RuntimeError(f"Cabeçalho DOS inválido: {name}")
                    offset = int.from_bytes(header[60:64], "little")
                    if offset < 64 or offset > archive.getinfo(name).file_size - 6:
                        raise RuntimeError(f"Offset PE inválido: {name}")
                    stream.seek(offset)
                    pe = stream.read(6)
                    if pe[:4] != b"PE\x00\x00" or int.from_bytes(pe[4:6], "little") != expected_machine:
                        raise RuntimeError(f"Arquitetura PE divergente: {target}/{name}")
        print(f"{target}: manifesto e {len(entries)} arquivos conferidos")
        return manifest

def verify_sources(path, commit):
    with tarfile.open(path, "r:gz") as archive:
        members = {}
        for member in archive.getmembers():
            if not member.isfile():
                continue
            name = member.name.removeprefix("./")
            if name in members or not valid_path(name):
                raise RuntimeError(f"Entrada de fontes inválida: {name}")
            members[name] = member

        def read(name):
            return archive.extractfile(members[name]).read()

        if json.loads(read("versions.json")) != versions:
            raise RuntimeError("Versões de fontes divergentes")
        patch = "0001-libpiper-espeak-ng-724808c5.patch"
        if hashlib.sha256(read(patch)).hexdigest() != versions["patch_sha256"]:
            raise RuntimeError("Patch original divergente")
        for name, git_path in (("build.py", "piper/scripts/build.py"), ("build-piper.yml", ".github/workflows/build-piper.yml")):
            expected = subprocess.check_output(["git", "show", f"{commit}:{git_path}"], cwd=root)
            if read(name).replace(b"\r\n", b"\n") != expected.replace(b"\r\n", b"\n"):
                raise RuntimeError(f"Receita não corresponde ao commit: {name}")
        for name in ("piper", "espeak", "open_jtalk"):
            if members[name + ".tar.gz"].size <= 0:
                raise RuntimeError(f"Fonte ausente: {name}")
            read(name + "-changes.patch")
        read("SOURCE-STATUS.md")
        read("build.log")

pages = json.loads(gh("api", "--paginate", "--slurp", f"repos/{repo}/actions/workflows/build-piper.yml/runs?branch=main&event=workflow_dispatch&per_page=100"))
runs = [run for page in pages for run in page["workflow_runs"]]
targets = (
    ("linux-x64", "linux", "x64", "RUN_LINUX"),
    ("darwin-x64", "darwin", "x64", "RUN_MAC_INTEL"),
    ("win32-x64", "win32", "x64", "RUN_WIN_X64"),
    ("win32-ia32", "win32", "ia32", "RUN_WIN_IA32"),
)
provenance = []
seen_runs = set()
with tempfile.TemporaryDirectory() as temp:
    for target, os_id, arch, env in targets:
        number = os.environ[env]
        if not re.fullmatch(r"[1-9][0-9]*", number):
            raise RuntimeError(f"Número inválido: {number}")
        matches = [run for run in runs if run["run_number"] == int(number)]
        if len(matches) != 1:
            raise RuntimeError(f"Execução não encontrada: #{number}")
        run = matches[0]
        commit = run["head_sha"]
        if run["id"] in seen_runs or run["status"] != "completed" or run["conclusion"] != "success" or run["head_repository"]["full_name"] != repo or run["head_branch"] != "main" or run["event"] != "workflow_dispatch" or run["path"].split("@")[0] != ".github/workflows/build-piper.yml" or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise RuntimeError(f"Origem inválida: #{number}")
        seen_runs.add(run["id"])
        folder = pathlib.Path(temp) / target
        folder.mkdir()
        subprocess.run(["gh", "run", "download", str(run["id"]), "--repo", repo, "--name", f"piper-candidate-{target}", "--dir", str(folder)], check=True)
        binary = f"piper-{version}-{target}-candidate.zip"
        source = f"piper-{version}-{target}-build-sources.tar.gz"
        expected = {binary, source, binary + ".sha256", source + ".sha256"}
        if {path.name for path in folder.iterdir()} != expected:
            raise RuntimeError(f"Conteúdo inesperado do artefato: {target}")
        binary_hash = check_hash(folder / binary)
        source_hash = check_hash(folder / source)
        verify_candidate(folder / binary, target, os_id, arch)
        verify_sources(folder / source, commit)
        for name in sorted(expected):
            shutil.copyfile(folder / name, output / name)
        provenance.append({"target": target, "run_number": int(number), "run_id": run["id"], "commit": commit, "candidate": binary, "candidate_sha256": binary_hash, "build_sources": source, "build_sources_sha256": source_hash})
        print(f"{target}: execução #{number} ({run['id']}), commit {commit}")
(output / "piper-candidate-provenance.json").write_text(json.dumps({"version": version, "status": "candidate", "targets": provenance}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Quatro candidatos consolidados sem recompilar. Fontes completas e homologação funcional permanecem pendentes.")
