import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
V = json.loads((ROOT / "piper/versions.json").read_text(encoding="utf-8"))
ORT = V["onnxruntime"]
TAG = "piper-v1.9.0-spotdeck.1"
REPO = os.environ["GITHUB_REPOSITORY"]
WORK = ROOT / "work" / "ort-distribution"
OUT = ROOT / "dist" / "ort-distribution"
WORK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

def run(*args, cwd=ROOT, capture=False):
    return subprocess.run([str(x) for x in args], cwd=cwd, check=True,
                          stdout=subprocess.PIPE if capture else None,
                          text=capture, encoding="utf-8" if capture else None).stdout

def sha(path, algo="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algo).hexdigest()

def jsonwrite(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def release():
    data = json.loads(run("gh", "release", "view", TAG, "--repo", REPO,
                          "--json", "isDraft,tagName,assets", capture=True))
    if not data["isDraft"] or data["tagName"] != TAG:
        raise RuntimeError("A release deve permanecer em rascunho")
    return {a["name"]: a for a in data["assets"]}

def download_asset(name, dest):
    run("gh", "release", "download", TAG, "--repo", REPO, "--pattern", name,
        "--pattern", name + ".sha256", "--dir", dest)
    path = dest / name
    if (dest / (name + ".sha256")).read_text(encoding="utf-8").split() != [sha(path), name]:
        raise RuntimeError("SHA-256 divergente: " + name)
    return path

def inspect_candidates():
    records = []
    with tempfile.TemporaryDirectory() as temp:
        base = pathlib.Path(temp)
        for target in ("linux-x64", "darwin-x64", "darwin-arm64", "win32-x64", "win32-ia32",
                       "pt_BR-faber-medium", "pt_BR-cadu-medium"):
            voice = target.startswith("pt_BR")
            ver = {"pt_BR-faber-medium": "2026.11.12-75e913eb", "pt_BR-cadu-medium": "2026.11.09-d5a662e3"}.get(target, V["version"])
            name = f"{target}-{ver}.zip" if voice else f"piper-{ver}-{target}{'' if target == 'darwin-arm64' else '-candidate'}.zip"
            folder = base / target
            folder.mkdir()
            path = download_asset(name, folder)
            record = {"asset": name, "sha256": sha(path), "target": target, "notices": [], "windows_imports": {}}
            with zipfile.ZipFile(path) as archive:
                m = json.loads(archive.read("spotdeck-component.json"))
                if m["version"] != ver or m["id"] != (target if voice else "piper"):
                    raise RuntimeError("Manifesto divergente: " + target)
                if not voice and (m["platform"], m["arch"]) != tuple(target.split("-", 1)):
                    raise RuntimeError("Plataforma divergente: " + target)
                entries = m["files"]
                if set(archive.namelist()) != {f["path"] for f in entries} | {"spotdeck-component.json"}:
                    raise RuntimeError("Conteúdo divergente: " + target)
                for f in entries:
                    rel = pathlib.PurePosixPath(f["path"])
                    if rel.is_absolute() or ".." in rel.parts or "\\" in f["path"] or ":" in f["path"]:
                        raise RuntimeError("Caminho inválido")
                    data = archive.read(f["path"])
                    if len(data) != f["size"] or hashlib.sha256(data).hexdigest() != f["sha256"]:
                        raise RuntimeError("Arquivo divergente: " + f["path"])
                    if voice and rel.name.lower().endswith(".onnx"):
                        if not f["sha256"].startswith(ver.rsplit("-", 1)[1]):
                            raise RuntimeError("Hash do modelo não corresponde à versão: " + target)
                        record["model_sha256"] = f["sha256"]
                    if rel.name.upper() in ("MODEL_CARD", "ATTRIBUTION.MD", "NOTICE", "SOURCE.MD", "COPYING", "LICENSE", "THIRDPARTYNOTICES.TXT") or "licenses" in rel.parts:
                        record["notices"].append(f["path"])
                        if rel.name.upper() in ("MODEL_CARD", "ATTRIBUTION.MD"):
                            record[rel.name] = data.decode("utf-8")
                    if target.startswith("win32") and rel.suffix.lower() in (".exe", ".dll"):
                        binary = folder / rel.name
                        binary.write_bytes(data)
                        report = run("objdump", "-p", binary, capture=True)
                        record["windows_imports"][f["path"]] = sorted(set(re.findall(r"DLL Name:\s*([^\r\n]+)", report, re.I)))
                if voice and ("model_sha256" not in record or not any(pathlib.PurePosixPath(x).name == "MODEL_CARD" for x in record["notices"])):
                    raise RuntimeError("Modelo ou MODEL_CARD ausente")
            records.append(record)
    return records

def fetch(url, path, expected):
    if path.exists() and sha(path, "sha1") == expected:
        return
    partial = path.with_suffix(path.suffix + ".partial")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "SpotDeck-source-archive/1.0"}), timeout=90) as response, partial.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
            if sha(partial, "sha1") != expected:
                raise RuntimeError(f"SHA1 upstream divergente: {url}; esperado={expected}; recebido={sha(partial, 'sha1')}")
            partial.replace(path)
            return
        except Exception:
            partial.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

def collect_eigen(url, dest, digest):
    commit = "1d8b82b0740839c0de7f1242a3585e3390ff5f33"
    if url != f"https://gitlab.com/libeigen/eigen/-/archive/{commit}/eigen-{commit}.zip" or digest != "5ea4d05e62d7f954a46b3213f9b2535bdd866803":
        raise RuntimeError("Referência Eigen diferente da versão ONNX homologada")
    errors = []
    for remote in ("https://github.com/eigen-mirror/eigen.git", "https://gitlab.com/libeigen/eigen.git"):
        with tempfile.TemporaryDirectory(dir=WORK) as temp:
            checkout = pathlib.Path(temp)
            try:
                run("git", "init", checkout)
                run("git", "-C", checkout, "-c", "fetch.fsckObjects=true", "fetch", "--depth=1", remote, commit)
                actual = run("git", "-C", checkout, "rev-parse", "FETCH_HEAD", capture=True).strip()
                if actual != commit:
                    raise RuntimeError(f"Commit Eigen divergente: {actual}")
                tree = run("git", "-C", checkout, "rev-parse", f"{commit}^{{tree}}", capture=True).strip()
                run("git", "-C", checkout, "fsck", "--full", "--no-reflogs")
                entries = run("git", "-C", checkout, "ls-tree", "-r", commit, capture=True)
                if any(line.startswith("160000 ") for line in entries.splitlines()):
                    raise RuntimeError("Submódulo Eigen não previsto")
                partial = dest.with_suffix(".partial")
                run("git", "-C", checkout, "archive", "--format=zip", f"--prefix=eigen-{commit}/", f"--output={partial}", commit)
                with zipfile.ZipFile(partial) as archive:
                    if archive.testzip() is not None or archive.comment.decode("ascii").strip() != commit:
                        raise RuntimeError("Arquivo Eigen inválido")
                partial.replace(dest)
                return {"retrieval": "git archive de commit fixado", "git_url": remote,
                        "git_commit": actual, "git_tree": tree, "archive_sha1": sha(dest, "sha1"),
                        "original_archive_sha1_verified": sha(dest, "sha1") == digest}
            except (OSError, RuntimeError, subprocess.CalledProcessError, zipfile.BadZipFile, UnicodeError) as exc:
                dest.with_suffix(".partial").unlink(missing_ok=True)
                errors.append(f"{remote}: {exc}")
    raise RuntimeError("Não foi possível recuperar o commit Eigen: " + "; ".join(errors))

def collect_sources():
    src = WORK / "onnxruntime"
    if not (src / ".git").exists():
        run("git", "init", src)
        run("git", "-C", src, "remote", "add", "origin", "https://github.com/microsoft/onnxruntime.git")
    run("git", "-C", src, "fetch", "--depth=1", "origin", ORT["commit"])
    run("git", "-C", src, "checkout", "--detach", "FETCH_HEAD")
    if run("git", "-C", src, "rev-parse", "HEAD", capture=True).strip() != ORT["commit"]:
        raise RuntimeError("Commit ONNX divergente")
    tree = run("git", "-C", src, "rev-parse", "HEAD^{tree}", capture=True).strip()
    if tree != ORT["swh_directory"]:
        raise RuntimeError(f"Árvore ONNX divergente: {tree}")
    run("git", "-C", src, "submodule", "update", "--init", "--recursive", "--depth", "1", "--jobs", "4")
    modules = run("git", "-C", src, "submodule", "status", "--recursive", capture=True).splitlines()
    if any(not line.startswith(" ") for line in modules):
        raise RuntimeError("Submódulo ONNX divergente ou ausente")
    deps = WORK / "dependencies"
    deps.mkdir(exist_ok=True)
    inventory = []
    errors = []
    omitted_providers = {"onnx_tensorrt", "cutlass", "composable_kernel", "directx_headers", "cudnn_frontend", "dawn"}
    for line in (src / "cmake/deps.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, url, digest = line.split(";")
        if not re.fullmatch(r"[a-z0-9_]+", name) or not re.fullmatch(r"[a-f0-9]{40}", digest) or not url.startswith("https://"):
            raise RuntimeError("Dependência upstream fora do formato esperado: " + name)
        record = {"name": name, "url": url, "upstream_sha1": digest}
        if name.startswith("protoc_"):
            record["status"] = "Ferramenta binária de construção; fonte protobuf incluída"
        elif name in omitted_providers:
            record["status"] = "Provedor opcional fora do escopo CPU/CoreML; referência preservada, inclusão depende da revisão da configuração upstream"
        else:
            suffix = ".tar.gz" if url.endswith(".tar.gz") else ".zip" if url.endswith(".zip") else None
            if not suffix:
                raise RuntimeError("Formato de dependência não previsto: " + url)
            dest = deps / (name + suffix)
            print("Recuperando fonte:", name, flush=True)
            try:
                if name == "eigen":
                    record.update(collect_eigen(url, dest, digest))
                else:
                    fetch(url, dest, digest)
                    record["original_archive_sha1_verified"] = True
                record.update(status="Incluída", file=dest.name, sha256=sha(dest), size=dest.stat().st_size)
            except Exception as exc:
                record.update(status="Falha na recuperação", error=str(exc))
                errors.append(f"{name}: {exc}")
                print(f"Falha na recuperação de {name}: {exc}", flush=True)
        inventory.append(record)
    if errors:
        jsonwrite(OUT / "source-collection-errors.json", {"dependencies": inventory, "errors": errors})
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
                out.write("\n## Falhas de coleta\n\n" + "\n".join(f"- {e}" for e in errors) + "\n")
        raise RuntimeError("Dependências pendentes:\n" + "\n".join(errors))
    evidence = WORK / "evidence"
    evidence.mkdir(exist_ok=True)
    jsonwrite(evidence / "source-inventory.json", {"commit": ORT["commit"], "tree": tree,
                 "nuget_sha256": ORT["sha256"], "submodules": modules, "dependencies": inventory,
                 "status": "Coleta técnica; configuração de construção oficial e licenças requerem revisão"})
    (evidence / "README.md").write_text(
        "# ONNX Runtime 1.22.0 — fontes\n\n"
        "Árvore correspondente ao commit fixado no NuGet e submódulos recursivos, "
        "com dependências de construção do deps.txt no escopo CPU/CoreML. "
        "O inventário identifica dependências omitidas e seus hashes originais. "
        "As ferramentas de construção binárias protoc não são distribuídas aqui; a fonte protobuf está incluída.\n\n"
        "Os scripts originais de construção estão na árvore onnxruntime/. "
        "As fontes dos demais componentes e receitas SpotDeck estão nos arquivos build-sources de cada plataforma.\n\n"
        "Os arquivos em dependencies/ mantêm seus formatos originais. Confira o inventário e "
        "posicione os arquivos conforme as URLs em cmake/deps.txt para usar o mecanismo mirror do CMake. "
        "O Eigen foi recuperado do commit Git exato, não do ZIP mutável do GitLab. "
        "O inventário preserva o SHA1 original e registra o commit, a árvore e os hashes do novo arquivo. "
        "Em uma cópia de trabalho para reconstrução, use o arquivo Eigen recuperado e ajuste apenas "
        "o SHA1 do Eigen para archive_sha1 do inventário; a árvore ONNX arquivada permanece original. "
        "Não foi efetuada reconstrução do ONNX, nem demonstrada equivalência bit a bit com o NuGet. "
        "A configuração upstream exata e a necessidade de fontes adicionais devem ser revisadas antes da publicação.\n",
        encoding="utf-8")
    archive = OUT / "onnxruntime-1.22.0-source-review.tar.gz"
    def omit_git(info):
        return None if ".git" in pathlib.PurePosixPath(info.name).parts else info
    with tarfile.open(archive, "w:gz", compresslevel=3) as tar:
        tar.add(src, arcname="onnxruntime", filter=omit_git)
        for record in inventory:
            if record.get("file"):
                tar.add(deps / record["file"], arcname="dependencies/" + record["file"])
        tar.add(evidence, arcname="evidence")
    if archive.stat().st_size >= 2_000_000_000:
        raise RuntimeError("Arquivo de fontes excede limite conservador de asset; dividir antes de anexar")
    return archive

assets = release()
records = inspect_candidates()
report = OUT / "piper-distribution-review.json"
jsonwrite(report, {"status": "Revisão técnica, não autorização de publicação", "components": records})
summary = ["# Revisão de distribuição Piper", "", "Síntese: workflow anterior; não repetida.",
           "", "## Dependências Windows identificadas por tabela de importação PE", ""]
for r in records:
    if r["windows_imports"]:
        dlls = sorted({dll for values in r["windows_imports"].values() for dll in values}, key=str.lower)
        summary += [f"**{r['target']}**: " + ", ".join(f"`{d}`" for d in dlls), ""]
    if r["target"].startswith("pt_BR"):
        summary += [f"## {r['target']}", "", f"SHA-256 do modelo: `{r['model_sha256']}`", ""]
        for k in ("MODEL_CARD", "ATTRIBUTION.md"):
            if k in r:
                summary += [k, "", "```text", r[k], "```", ""]
summary += ["Não confirma dependências carregadas dinamicamente nem licença de redistribuição MSVC. "
            "Os avisos dos modelos e as condições de distribuição ainda requerem revisão."]
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with pathlib.Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as out:
        out.write("\n".join(summary) + "\n")
archive = collect_sources()
files = []
for path in (archive, report):
    sidecar = path.with_name(path.name + ".sha256")
    sidecar.write_text(f"{sha(path)}  {path.name}\n", encoding="utf-8")
    files.extend([path, sidecar])
existing = release()
if any(path.name in existing for path in files):
    raise RuntimeError("Arquivos de revisão já existem na release; não serão sobrescritos")
run("gh", "release", "upload", TAG, "--repo", REPO, *files)
after = release()
if not all(path.name in after for path in files):
    raise RuntimeError("Envio incompleto")
print("Quatro arquivos de revisão adicionados ao rascunho; nenhuma compilação ou publicação.")
