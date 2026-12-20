"""Optimized GuidAI IndicTrans2 Translation Service (CPU, dual-model RAM cache, batched inference)."""

from __future__ import annotations

import os
import re
import threading
from collections import OrderedDict

import torch
from fastapi import FastAPI, HTTPException
from IndicTransToolkit import IndicProcessor
from pydantic import BaseModel, Field
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

torch.set_num_threads(int(os.environ.get("INDICTRANS_CPU_THREADS", "8")))

app = FastAPI(title="GuidAI IndicTrans2 Translation Service", version="2.0.0")

MODELS = {
    "en-indic": "ai4bharat/indictrans2-en-indic-dist-200M",
    "indic-en": "ai4bharat/indictrans2-indic-en-dist-200M",
}

SUPPORTED_PAIRS = {
    ("eng_Latn", "tel_Telu"),
    ("eng_Latn", "hin_Deva"),
    ("tel_Telu", "eng_Latn"),
    ("hin_Deva", "eng_Latn"),
}

NUM_BEAMS = int(os.environ.get("INDICTRANS_NUM_BEAMS", "2"))
KEEP_BOTH_MODELS = os.environ.get("INDICTRANS_KEEP_BOTH", "true").lower() in {"1", "true", "yes"}
MAX_CACHE_ENTRIES = int(os.environ.get("INDICTRANS_CACHE_SIZE", "512"))

lock = threading.Lock()
model_cache: dict[str, tuple[object, object, object]] = {}
result_cache: OrderedDict[str, str] = OrderedDict()


class TranslationRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    source_language: str
    target_language: str


def load_model(model_id: str):
    if model_id in model_cache:
        return model_cache[model_id]
    if not KEEP_BOTH_MODELS:
        model_cache.clear()
    tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(model_id, trust_remote_code=True).to("cpu").eval()
    processor = IndicProcessor(inference=True)
    bundle = (tokenizer, model, processor)
    model_cache[model_id] = bundle
    return bundle


def translate_batch(texts: list[str], source: str, target: str, tokenizer, model, processor) -> list[str]:
    if not texts:
        return []
    # Split any overly long segment recursively before batching.
    expanded: list[str] = []
    mapping: list[tuple[int, int]] = []
    for text in texts:
        if len(text.split()) > 160:
            words = text.split()
            start = len(expanded)
            for i in range(0, len(words), 120):
                expanded.append(" ".join(words[i : i + 120]))
            mapping.append((start, len(expanded)))
        else:
            start = len(expanded)
            expanded.append(text)
            mapping.append((start, start + 1))

    batch = processor.preprocess_batch(expanded, src_lang=source, tgt_lang=target)
    inputs = tokenizer(batch, return_tensors="pt", padding=True, truncation=True, max_length=256)
    input_len = int(inputs["input_ids"].shape[1])
    max_new = min(256, max(64, int(input_len * 2.5)))

    with torch.inference_mode():
        # Keep use_cache=False for verified Transformers compatibility.
        generated = model.generate(
            **inputs,
            max_new_tokens=max_new,
            use_cache=False,
            num_beams=NUM_BEAMS,
        )

    decoded = tokenizer.batch_decode(generated, skip_special_tokens=True)
    results = processor.postprocess_batch(decoded, lang=target)

    out: list[str] = []
    for start, end in mapping:
        out.append(" ".join(r.strip() for r in results[start:end] if r.strip()))
    return out


@app.get("/health")
def health():
    loaded = list(model_cache.keys())
    return {
        "status": "ok",
        "device": "cpu",
        "engine": "indictrans2",
        "version": "2.0.0",
        "loaded_model": loaded[-1] if loaded else None,
        "loaded_models": loaded,
        "num_beams": NUM_BEAMS,
        "cache_entries": len(result_cache),
    }


@app.post("/translate")
def translate(request: TranslationRequest):
    source = request.source_language
    target = request.target_language

    if source == target:
        if source not in {"eng_Latn", "tel_Telu", "hin_Deva"}:
            raise HTTPException(400, "Unsupported language")
        return {"translated_text": request.text, "model": "identity"}

    if (source, target) not in SUPPORTED_PAIRS:
        raise HTTPException(400, "Unsupported language pair")

    direction = "en-indic" if source == "eng_Latn" else "indic-en"
    model_id = MODELS[direction]

    cache_key = f"{source}|{target}|{request.text}"
    with lock:
        cached = result_cache.get(cache_key)
        if cached is not None:
            result_cache.move_to_end(cache_key)
            return {"translated_text": cached, "model": model_id, "cached": True}

    try:
        with lock:
            tokenizer, model, processor = load_model(model_id)
            parts = re.split(r"(__KEEP_\d+__|\n+)", request.text)
            text_indices: list[int] = []
            text_segments: list[str] = []
            for idx, part in enumerate(parts):
                if not part:
                    continue
                if not re.fullmatch(r"__KEEP_\d+__|\n+", part) and part.strip():
                    text_indices.append(idx)
                    text_segments.append(part.strip())

            if text_segments:
                translated_segments = translate_batch(
                    text_segments, source, target, tokenizer, model, processor
                )
                for idx, val in zip(text_indices, translated_segments, strict=False):
                    parts[idx] = val

            translated = " ".join(p for p in parts if p).strip()
            result_cache[cache_key] = translated
            while len(result_cache) > MAX_CACHE_ENTRIES:
                result_cache.popitem(last=False)

        return {"translated_text": translated, "model": model_id, "cached": False}
    except Exception as exc:
        import traceback

        traceback.print_exc()
        raise HTTPException(status_code=503, detail="Translation inference failed. Check server logs.") from exc
