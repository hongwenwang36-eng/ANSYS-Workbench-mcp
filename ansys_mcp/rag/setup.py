"""Install and verify the optional CPU models, then publish a complete Qwen index."""

import argparse
import hashlib
import os
import time
from pathlib import Path

import requests
from filelock import FileLock

from . import qwen, store
from .documents import installed_sources


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(url, target, expected):
    if target.is_file() and digest(target) == expected:
        return
    part = target.with_suffix(target.suffix + ".partial")
    # Bounded range requests allow a large model download to resume after interruption.
    while True:
        offset = part.stat().st_size if part.exists() else 0
        headers = {"Range": f"bytes={offset}-{offset + 16 * 1024**2 - 1}"}
        for attempt in range(3):
            try:
                with requests.get(
                    url,
                    params={"offset": offset},
                    headers=headers,
                    stream=True,
                    timeout=(20, 120),
                ) as response:
                    if response.status_code == 416 and part.exists():
                        done = True
                        break
                    response.raise_for_status()
                    partial = response.status_code == 206
                    if partial:
                        position, total = response.headers["Content-Range"].split("/")
                        if int(position.split()[1].split("-")[0]) != offset:
                            raise ValueError("Unexpected download offset")
                    with part.open("ab" if partial else "wb") as output:
                        for block in response.iter_content(1024**2):
                            output.write(block)
                    done = not partial or part.stat().st_size == int(total)
                break
            except requests.RequestException:
                if attempt == 2:
                    raise
                offset = part.stat().st_size if part.exists() else 0
                headers = {"Range": f"bytes={offset}-{offset + 16 * 1024**2 - 1}"}
                time.sleep(2)
        if done:
            break
    if digest(part) != expected:
        part.unlink()
        raise ValueError(f"Checksum mismatch for {target.name}. Run setup again.")
    part.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--models",
        type=Path,
        default=Path(os.getenv("LOCALAPPDATA", Path.home() / ".cache"))
        / "ansys-workbench-mcp/models",
    )
    parser.add_argument(
        "--endpoint", default=os.getenv("HF_ENDPOINT", "https://huggingface.co")
    )
    args = parser.parse_args()
    models = args.models.expanduser().resolve()
    models.mkdir(parents=True, exist_ok=True)
    with FileLock(str(models / "download.lock")):
        for role, (revision, tok_hash, model_hash) in qwen.MODELS.items():
            folder = models / role
            folder.mkdir(exist_ok=True)
            base = (
                f"{args.endpoint.rstrip('/')}/onnx-community/Qwen3-{role}-0.6B-ONNX"
                f"/resolve/{revision}"
            )
            for file, checksum in [
                ("tokenizer.json", tok_hash),
                ("onnx/model_q4.onnx", model_hash),
            ]:
                print(f"Checking {role}/{file}", flush=True)
                download(f"{base}/{file}", folder / Path(file).name, checksum)
    # Exercise both graphs before replacing the active index.
    qwen.embed(str(models), "MAPDL temperature", query=True)
    qwen.rerank(
        str(models), "temperature", ["Define a temperature boundary condition."]
    )
    from ansys_mcp.api import index

    print("Building the ANSYS knowledge index...", flush=True)
    db, root = index()
    print(
        store.update(
            db,
            root,
            sources=installed_sources(db.parent / "sources"),
            qwen_root=str(models),
            progress=lambda message: print(message, flush=True),
        )
    )


if __name__ == "__main__":
    main()
