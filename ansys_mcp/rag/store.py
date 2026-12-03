"""Transactional local hybrid index. All readers see a single corpus generation."""

import hashlib
import io
import json
import os
import sqlite3
import uuid
from collections import Counter
from contextlib import contextmanager, nullcontext
from functools import lru_cache
from pathlib import Path

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from threadpoolctl import threadpool_limits

from . import dense, qwen
from .documents import (
    ALIASES,
    QUERY_TERMS,
    Source,
    default_sources,
    excerpts,
    files,
    metadata,
    release_name,
    tokens,
)


@contextmanager
def connection(db, write=False):
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db, timeout=120)
    conn.row_factory = sqlite3.Row
    try:
        if write:
            conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    finally:
        conn.close()


def pack(matrix):

    buffer = io.BytesIO()
    np.savez_compressed(buffer, data=matrix)
    return buffer.getvalue()


def unpack(blob):

    with np.load(io.BytesIO(blob), allow_pickle=False) as data:
        return data["data"]


@lru_cache(maxsize=2)
def local_model(path, rerank=False):
    from sentence_transformers import CrossEncoder, SentenceTransformer

    cls = CrossEncoder if rerank else SentenceTransformer
    return cls(str(Path(path).resolve(strict=True)), local_files_only=True)


def embeddings(texts, raw):

    encoder = os.environ.get("ANSYS_RAG_EMBEDDING_MODEL")
    if encoder:
        vectors = local_model(encoder).encode(raw, normalize_embeddings=True)
        return {"encoder": str(Path(encoder).resolve())}, np.empty((0, 0)), vectors
    vectorizer = TfidfVectorizer(
        tokenizer=str.split, token_pattern=None, lowercase=False
    )
    sparse = vectorizer.fit_transform(texts)
    meta = {"vocab": vectorizer.vocabulary_, "idf": vectorizer.idf_.tolist()}
    if min(sparse.shape) < 2:
        return meta, np.empty((0, 0)), sparse.toarray()
    with threadpool_limits(limits=1):
        svd = TruncatedSVD(n_components=min(96, min(sparse.shape) - 1), random_state=42)
        vectors = svd.fit_transform(sparse)
    return meta, svd.components_.astype("float32"), vectors


def update(
    db,
    root,
    sources=None,
    replace_sources=False,
    only_if_missing=False,
    qwen_root=None,
    progress=None,
):

    with connection(db, True) as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value BLOB)"
        )
        if (
            only_if_missing
            and c.execute(
                "SELECT name FROM pragma_table_info('chunks') WHERE name='software'"
            ).fetchone()
        ):
            return
        previous = c.execute("SELECT value FROM config WHERE key='sources'").fetchone()
        current = dict(
            c.execute(
                "SELECT key,value FROM config WHERE key IN ('qwen_root','generation')"
            )
        )
        qwen_root = qwen_root or current.get("qwen_root")
        catalog = {} if replace_sources or not previous else json.loads(previous[0])
        for source in sources or []:
            path = str(Path(source.path).expanduser().resolve(strict=True))
            catalog[path] = {**source.model_dump(), "path": path}
        selected = {}
        for src in default_sources(root) + [
            Source(**spec) for spec in catalog.values()
        ]:
            for path in files(src):
                selected[path] = src
        c.execute("DROP TABLE IF EXISTS chunks")
        c.execute("DROP TABLE IF EXISTS terms")
        c.execute("""CREATE TABLE chunks(id INTEGER PRIMARY KEY, document TEXT, path TEXT,
                    module TEXT, version TEXT, kinds TEXT, page INTEGER, first INTEGER, last INTEGER, body TEXT,
                    software TEXT, command_type TEXT, section TEXT, source_name TEXT)""")
        c.execute("CREATE INDEX document_idx ON chunks(document,id)")
        c.execute("CREATE VIRTUAL TABLE terms USING fts5(text)")
        texts, raw, skipped = [], [], []
        rid = 0
        for path, src in selected.items():
            doc = hashlib.sha256(str(path).encode()).hexdigest()[:24]
            module, version, kinds, software, command_type = metadata(path, src)
            count = 0
            for page, first, last, section, excerpt in excerpts(path, src):
                terms = " ".join(
                    tokens(
                        " ".join(
                            (
                                path.stem,
                                section,
                                software,
                                module,
                                ALIASES.get(module, ""),
                                excerpt,
                            )
                        )
                    )
                )
                rid += 1
                if not qwen_root:
                    texts.append(terms)
                    raw.append(excerpt)
                c.execute(
                    "INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        rid,
                        doc,
                        str(path),
                        module,
                        version,
                        ",".join(kinds),
                        page,
                        first,
                        last,
                        excerpt,
                        software,
                        command_type,
                        section,
                        src.source_name
                        or (
                            "ANSYS Workbench MCP"
                            if path.is_relative_to(root)
                            else path.name
                        ),
                    ),
                )
                c.execute("INSERT INTO terms(rowid,text) VALUES (?,?)", (rid, terms))
                count += 1
            if not count:
                skipped.append(str(path))
        if not rid:
            raise ValueError("No extractable text")
        generation = uuid.uuid4().hex
        config = {
            "sources": json.dumps(catalog),
            "generation": generation,
        }
        if qwen_root:
            dense.stage(c, qwen_root, generation, progress)
            dense.publish(db, c, generation, current.get("generation", ""))
            embedding = "Qwen3-Embedding-0.6B"
            config["qwen_root"] = qwen_root
            c.execute("DELETE FROM config WHERE key IN ('model','basis','vectors')")
        else:
            meta, basis, vectors = embeddings(texts, raw)
            vectors = np.asarray(vectors, dtype="float32")
            vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
            embedding = meta.get("encoder", "local-lsa")
            config.update(
                vectors=pack(vectors), basis=pack(basis), model=json.dumps(meta)
            )
        c.executemany("INSERT OR REPLACE INTO config VALUES (?,?)", config.items())
        return {
            "generation": generation,
            "documents": len(selected) - len(skipped),
            "chunks": rid,
            "empty_sources": skipped,
            "external_sources": list(catalog),
            "embedding": embedding,
        }


def ensure(db, root):
    if db.exists():
        with connection(db) as c:
            if c.execute(
                "SELECT name FROM pragma_table_info('chunks') WHERE name='software'"
            ).fetchone():
                return
    update(db, root, only_if_missing=True)


def get_document(db, root, document_id, offset=0, limit=8, generation=""):
    if offset < 0 or not 1 <= limit <= 50:
        raise ValueError("Use offset >= 0 and limit 1..50")
    ensure(db, root)
    with connection(db) as c:
        active = c.execute(
            "SELECT value FROM config WHERE key='generation'"
        ).fetchone()[0]
        if generation and active != generation:
            raise ValueError(
                "The index was rebuilt. Search again for current source offsets."
            )
        count = c.execute(
            "SELECT count(*) FROM chunks WHERE document=?", (document_id,)
        ).fetchone()[0]
        if not count:
            raise ValueError("Unknown document_id")
        rows = c.execute(
            "SELECT * FROM chunks WHERE document=? ORDER BY id LIMIT ? OFFSET ?",
            (document_id, limit, offset),
        )
        return {
            "document_id": document_id,
            "generation": active,
            "total_chunks": count,
            "offset": offset,
            "chunks": [
                dict(citation(row), chunk_offset=offset + i)
                for i, row in enumerate(rows)
            ],
        }


def citation(row):
    columns = row.keys()
    return {
        "document_id": row["document"],
        "path": row["path"],
        "module": row["module"],
        "version": row["version"],
        "software": row["software"],
        "command_type": row["command_type"],
        "kinds": row["kinds"].split(","),
        "page": row["page"] or None,
        "lines": [row["first"], row["last"]],
        "text": row["body"],
        "section": row["section"] if "section" in columns else "",
        "source_name": row["source_name"] if "source_name" in columns else "",
    }


def _local_similarities(c, conf, expanded, query, where, params):
    meta = json.loads(conf["model"])
    if "encoder" in meta:
        vec = local_model(meta["encoder"]).encode([query], normalize_embeddings=True)[0]
    else:
        vocab = meta["vocab"]
        vec = np.zeros(len(vocab), dtype="float32")
        for word, n in Counter(tokens(expanded)).items():
            if word in vocab:
                pos = vocab[word]
                vec[pos] = n * meta["idf"][pos]
        basis = unpack(conf["basis"])
        if basis.size:
            vec = basis @ vec
    sims = unpack(conf["vectors"]) @ (vec / max(np.linalg.norm(vec), 1e-12))
    return {
        row[0]: float(sims[row[0] - 1])
        for row in c.execute(f"SELECT id FROM chunks WHERE {where}", params)
    }


def search(
    db,
    root,
    query,
    kind="",
    module="",
    version="",
    limit=5,
    software="",
    command_type="",
):
    expanded = query + " " + " ".join(v for k, v in QUERY_TERMS.items() if k in query)
    words = list(dict.fromkeys(tokens(expanded)))
    if not words or not 1 <= limit <= 30:
        raise ValueError("Supply a searchable query and limit 1..30")
    if version.casefold() == "installed":
        from ansys_mcp.installation import resolve_installation

        _, version, discovery, _ = resolve_installation()
        if discovery == "not detected" or not version:
            raise ValueError(
                "Installed Ansys release unknown. Supply an explicit version."
            )
    filters = {
        "kind": kind,
        "module": module,
        "version": release_name(version),
        "software": software,
        "command_type": command_type,
    }
    clauses, params = [], []
    for key, value in filters.items():
        if value:
            if key == "kind":
                clauses.append("instr(','||kinds||',', ','||?||',')>0")
            elif key == "version":
                clauses.append("release_name(version)=? COLLATE NOCASE")
            else:
                clauses.append(f"{key}=? COLLATE NOCASE")
            params.append(value)
    where = " AND ".join(clauses) or "1"
    ensure(db, root)
    with (
        dense.lock(db) if dense.directory(db).exists() else nullcontext(),
        connection(db) as c,
    ):
        c.create_function("release_name", 1, release_name)
        conf = dict(c.execute("SELECT key,value FROM config"))
        enhanced = conf.get("qwen_root")
        result = {
            "generation": conf["generation"],
            "version": filters["version"],
            "backend": "qwen3-chroma" if enhanced else "sqlite-hybrid",
            "hits": [],
        }
        if not c.execute(
            f"SELECT 1 FROM chunks WHERE {where} LIMIT 1", params
        ).fetchone():
            result["message"] = "No indexed sources match the requested filters."
            return result
        pool = max(20, limit * 3)
        expr = " OR ".join('"' + word + '"' for word in words[:100])
        lexical = [
            r[0]
            for r in c.execute(
                f"SELECT chunks.id FROM terms JOIN chunks ON chunks.id=terms.rowid "
                f"WHERE terms MATCH ? AND {where} ORDER BY rank LIMIT ?",
                [expr, *params, pool],
            )
        ]
        if enhanced:
            vec = qwen.embed(enhanced, query, query=True)
            sims = dense.nearest(db, conf["generation"], vec, filters, pool)
        else:
            sims = _local_similarities(c, conf, expanded, query, where, params)
        order = sorted(
            (i for i, sim in sims.items() if sim > 0.10), key=sims.get, reverse=True
        )
        scores = Counter()
        for weight, ranking in ((1.2, lexical), (1.0, order)):
            for rank, i in enumerate(ranking[:pool]):
                scores[i] += weight / (20 + rank)
        candidates = [
            i for i, _ in scores.most_common(max(8, limit * 2) if enhanced else pool)
        ]
        if not candidates:
            return result
        marks = ",".join("?" for _ in candidates)
        rows = {
            r["id"]: r
            for r in c.execute(
                f"SELECT *, id-(SELECT min(d.id) FROM chunks d "
                f"WHERE d.document=chunks.document) AS chunk_offset "
                f"FROM chunks WHERE id IN ({marks})",
                candidates,
            )
        }
        related = {}
        if kind == "example":
            example_root = root / "examples"
            for row in rows.values():
                path = Path(row["path"])
                if (
                    path.is_relative_to(example_root)
                    and len(path.relative_to(example_root).parts) > 1
                ):
                    folder = example_root / path.relative_to(example_root).parts[0]
                    if folder not in related:
                        prefix = str(folder) + os.sep
                        related[folder] = [
                            {
                                "path": r["path"],
                                "document_id": r["document"],
                                "version": r["version"],
                            }
                            for r in c.execute(
                                "SELECT DISTINCT path,document,version FROM chunks "
                                "WHERE substr(path,1,?)=? AND "
                                "(?='' OR release_name(version)=?) ORDER BY path",
                                (
                                    len(prefix),
                                    prefix,
                                    filters["version"],
                                    filters["version"],
                                ),
                            )
                        ]
    if enhanced:
        values = qwen.rerank(
            enhanced, query, [dense.passage(rows[i]) for i in candidates]
        )
        candidates = [
            i for _, i in sorted(zip(values, candidates), key=lambda pair: -pair[0])
        ]
    elif reranker := os.environ.get("ANSYS_RAG_RERANK_MODEL"):
        values = local_model(reranker, True).predict(
            [(query, rows[i]["body"]) for i in candidates]
        )
        candidates = [i for _, i in sorted(zip(values, candidates), reverse=True)]
    else:
        for i in candidates:
            title_words = set(tokens(Path(rows[i]["path"]).stem))
            body = rows[i]["body"].casefold()
            scores[i] += (
                0.08 * len(title_words.intersection(words)) / max(1, len(title_words))
            )
            scores[i] += 0.035 * len(set(tokens(body)).intersection(words)) / len(words)
            if query.casefold() in body:
                scores[i] += 0.035
        candidates.sort(key=lambda i: -scores[i])
    hits = result["hits"]
    for i in candidates:
        row = rows[i]
        if any(
            h["document_id"] == row["document"]
            and h["page"] == (row["page"] or None)
            and h["lines"][0] <= row["last"]
            and row["first"] <= h["lines"][1]
            for h in hits
        ):
            continue
        hit = citation(row)
        hit["chunk_offset"] = row["chunk_offset"]
        hit["vector_similarity"] = round(sims[i], 4) if i in sims else None
        hits.append(hit)
        if len(hits) == limit:
            break
    if related:
        result["example_directories"] = {
            str(folder): docs
            for folder, docs in related.items()
            if any(Path(h["path"]).is_relative_to(folder) for h in hits)
        }
    return result
