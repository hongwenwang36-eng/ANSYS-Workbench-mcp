"""Regression cases for source locations and publishing a new Chroma generation."""

import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ansys_mcp.rag import store
from ansys_mcp.rag.documents import Source, excerpts


class HybridRetrievalTests(unittest.TestCase):
    def test_help_sections_cite_xml_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "help.xml"
            path.write_text(
                '<book>\n<sect id="hot">\n<p\n attr="x">temperature</p>\n'
                '</sect>\n<sect id="cold">pressure</sect>\n</book>'
            )
            rows = list(excerpts(path, Source(path=str(path), xml_sections=["hot"])))
            self.assertEqual(len(rows), 1)
            _, first, _, section, text = rows[0]
            self.assertEqual(section, "hot")
            self.assertEqual(first + text[: text.index("temperature")].count("\n"), 4)
            self.assertNotIn("pressure", text)

    @unittest.skipUnless(find_spec("chromadb"), "requires requirements-rag.txt")
    def test_filtered_chroma_rebuild_and_cited_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "index.sqlite"
            sources = []
            for release in ["251", "241"]:
                path = root / (release + ".md")
                path.write_text(
                    f"# Setup\nInitial setup\n## Outcome\nOutlet pressure {release}"
                )
                sources.append(
                    Source(
                        path=str(path),
                        software="Fluent",
                        kind="example",
                        version=release,
                    )
                )
            with (
                patch.object(store, "default_sources", return_value=[]),
                patch.object(
                    store.qwen,
                    "embed",
                    return_value=np.array([1.0, 0.0], dtype="float32"),
                ) as embed,
                patch.object(
                    store.qwen,
                    "rerank",
                    side_effect=lambda _, q, docs: [int("Outlet" in d) for d in docs],
                ),
            ):
                first = store.update(db, root, sources, qwen_root="test-models")
                result = store.search(
                    db,
                    root,
                    "outlet",
                    kind="example",
                    software="fluent",
                    version="v251",
                )
                self.assertEqual(result["backend"], "qwen3-chroma")
                self.assertTrue(all(h["version"] == "2025 R1" for h in result["hits"]))
                hit = result["hits"][0]
                self.assertEqual(hit["section"], "Outcome")
                doc = store.get_document(
                    db,
                    root,
                    hit["document_id"],
                    hit["chunk_offset"],
                    1,
                    first["generation"],
                )
                self.assertEqual(doc["chunks"][0]["text"], hit["text"])
                self.assertFalse(
                    store.search(db, root, "outlet", version="2022 R2")["hits"]
                )
                embed.reset_mock()
                second = store.update(db, root)
                embed.assert_not_called()
                with self.assertRaisesRegex(ValueError, "rebuilt"):
                    store.get_document(
                        db, root, hit["document_id"], generation=first["generation"]
                    )
                Path(sources[0].path).unlink()
                with self.assertRaises(FileNotFoundError):
                    store.update(db, root)
                self.assertEqual(
                    store.search(db, root, "outlet")["generation"], second["generation"]
                )
