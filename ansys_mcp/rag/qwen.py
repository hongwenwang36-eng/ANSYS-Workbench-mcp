"""CPU inference for the pinned Qwen3 0.6B ONNX exports."""

import os
from functools import lru_cache
from pathlib import Path

import numpy as np

INSTRUCTION = "Find the ANSYS engineering reference or script that answers the query."
# ONNX Community exports of the two independent Qwen models.
MODELS = {
    "Embedding": (
        "c25a394dd583836952667c12f008335071b3f43d",
        "def76fb086971c7867b829c23a26261e38d9d74e02139253b38aeb9df8b4b50a",
        "8be554b37368134c3f38613c6f6ad0b7bb5f3a6465ab87574dbc0dcf24daa428",
    ),
    "Reranker": (
        "9995c50e2310679108a55f5ccd16ba8be9f17c20",
        "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
        "787193952a9aa58374381ec7647b160ac6c200a386dbfc3bc998a3c458081330",
    ),
}


@lru_cache(maxsize=2)
def session(root, role):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    path = Path(root) / role
    if not all((path / name).is_file() for name in ("model_q4.onnx", "tokenizer.json")):
        raise FileNotFoundError(
            f"Missing {role} files in {path}. Run setup.cmd -QwenRag to restore them."
        )
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(6, os.cpu_count() or 1)
    model = ort.InferenceSession(
        str(path / "model_q4.onnx"), options, providers=["CPUExecutionProvider"]
    )
    return model, Tokenizer.from_file(str(path / "tokenizer.json"))


def forward(model, ids):
    tokens = np.asarray([ids], dtype=np.int64)
    inputs = {
        "input_ids": tokens,
        "attention_mask": np.ones_like(tokens),
        "position_ids": np.arange(len(ids), dtype=np.int64)[None, :],
    }
    for item in model.get_inputs():
        if item.name.startswith("past_key_values."):
            inputs[item.name] = np.empty((1, 8, 0, 128), dtype=np.float32)
    return model.run(
        [model.get_outputs()[0].name],
        {i.name: inputs[i.name] for i in model.get_inputs()},
    )[0][0, -1]


def embed(root, text, query=False):
    model, tokenizer = session(root, "Embedding")
    if query:
        text = f"Instruct: {INSTRUCTION}\nQuery: {text}"
    ids = tokenizer.encode(text, add_special_tokens=False).ids[:1024]
    vector = forward(model, ids)
    return vector / max(np.linalg.norm(vector), 1e-12)


def rerank(root, query, passages):
    model, tokenizer = session(root, "Reranker")

    def encode(text):
        return tokenizer.encode(text, add_special_tokens=False).ids

    prefix = encode(
        "<|im_start|>system\nJudge whether the Document meets the requirements "
        "based on the Query and the Instruct provided. Note that the answer can "
        'only be "yes" or "no".<|im_end|>\n<|im_start|>user\n'
        f"<Instruct>: {INSTRUCTION}\n<Query>: "
    )
    prefix += encode(query)[:160] + encode("\n<Document>: ")
    suffix = encode("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
    yes, no = tokenizer.token_to_id("yes"), tokenizer.token_to_id("no")
    scores = []
    for passage in passages:
        ids = prefix + encode(passage)[: 768 - len(prefix) - len(suffix)] + suffix
        logits = forward(model, ids)
        # Log odds gives exactly the same order as a two-token softmax.
        scores.append(float(logits[yes] - logits[no]))
    return scores
