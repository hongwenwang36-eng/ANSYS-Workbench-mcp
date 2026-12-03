"""Publish immutable Chroma collections alongside the SQLite corpus generation."""

import hashlib
from pathlib import Path

import numpy as np
from filelock import FileLock

from . import qwen


def directory(db):
    return db.with_suffix(".chroma")


def lock(db):
    return FileLock(str(db) + ".vectors.lock", timeout=120)


def client(db):
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(
        path=str(directory(db)), settings=Settings(anonymized_telemetry=False)
    )


def passage(row):
    return f"{Path(row['path']).name} | {row['software']} {row['version']} | {row['section']}\n{row['body']}"


def stage(c, root, generation, progress=None):
    c.execute("""CREATE TABLE IF NOT EXISTS vector_cache
                 (digest TEXT PRIMARY KEY, vector BLOB, generation TEXT)""")
    c.execute("CREATE TEMP TABLE staged(id INTEGER PRIMARY KEY, digest TEXT)")
    total = c.execute("SELECT count(*) FROM chunks").fetchone()[0]
    for row in c.execute("SELECT * FROM chunks ORDER BY id"):
        document = passage(row)
        fingerprint = hashlib.sha256(
            (qwen.MODELS["Embedding"][0] + "\0" + document).encode()
        ).hexdigest()
        cached = c.execute(
            "UPDATE vector_cache SET generation=? WHERE digest=?",
            (generation, fingerprint),
        ).rowcount
        if not cached:
            vector = np.asarray(qwen.embed(root, document), dtype="<f4")
            c.execute(
                "INSERT INTO vector_cache VALUES (?,?,?)",
                (fingerprint, vector.tobytes(), generation),
            )
        c.execute("INSERT INTO staged VALUES (?,?)", (row["id"], fingerprint))
        if progress and (row["id"] % 25 == 0 or row["id"] == total):
            progress(f"Embedded or reused {row['id']}/{total} passages")
    c.execute("DELETE FROM vector_cache WHERE generation<>?", (generation,))


def publish(db, c, generation, previous):
    # Only publication and lookup use this lock. Readers can use the old index
    # throughout extraction and CPU embedding. Keep its collection until the next build.
    with lock(db), client(db) as chroma:
        for collection in chroma.list_collections():
            if (
                collection.name.startswith("ansys-")
                and collection.name != "ansys-" + previous
            ):
                chroma.delete_collection(collection.name)
        collection = chroma.create_collection(
            "ansys-" + generation,
            embedding_function=None,
            metadata={"hnsw:space": "cosine"},
        )
        rows = c.execute("""SELECT chunks.*, vector_cache.vector FROM staged
                            JOIN chunks USING(id) JOIN vector_cache USING(digest) ORDER BY id""")
        while batch := rows.fetchmany(256):
            metadatas = []
            for row in batch:
                meta = {
                    key: row[key].casefold()
                    for key in ("module", "software", "command_type")
                }
                meta["version"] = row["version"].casefold()
                meta.update({"kind_" + kind: True for kind in row["kinds"].split(",")})
                metadatas.append(meta)
            collection.add(
                ids=[str(row["id"]) for row in batch],
                metadatas=metadatas,
                embeddings=np.stack(
                    [np.frombuffer(r["vector"], dtype="<f4") for r in batch]
                ),
            )


def nearest(db, generation, vector, filters, limit):
    with client(db) as chroma:
        collection = chroma.get_collection(
            "ansys-" + generation, embedding_function=None
        )
        conditions = [
            {key: value.casefold()}
            for key, value in filters.items()
            if key != "kind" and value
        ]
        if filters["kind"]:
            conditions.append({"kind_" + filters["kind"]: True})
        where = (
            {"$and": conditions}
            if len(conditions) > 1
            else next(iter(conditions), None)
        )
        result = collection.query(
            query_embeddings=[vector.tolist()],
            where=where,
            n_results=limit,
            include=["distances"],
        )
    return {int(i): 1 - d for i, d in zip(result["ids"][0], result["distances"][0])}
