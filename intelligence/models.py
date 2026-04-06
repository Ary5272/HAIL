"""
Model Registry & Management

Knows which models exist, their requirements, and how to load them
at different quantization levels. Auto-selects the best model for
the current hardware.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from hail.core.hardware import ComputeTier, HardwareProfile


@dataclass
class ModelSpec:
    """Specification for a model that HAIL can use."""
    name: str
    hf_repo: str                   # HuggingFace repo ID
    params_millions: int           # Parameter count in millions
    min_ram_mb: int                # Minimum RAM to load (4-bit quantized)
    min_vram_mb: int = 0           # Minimum VRAM (0 = CPU-capable)
    supports_4bit: bool = True
    supports_8bit: bool = True
    context_length: int = 2048
    model_type: str = "causal_lm"  # causal_lm | seq2seq | embedding
    tags: list[str] = field(default_factory=list)
    quality_score: float = 0.5     # 0-1 estimated quality


# Built-in model registry — ordered from smallest to largest
MODEL_REGISTRY: list[ModelSpec] = [
    ModelSpec(
        name="tinyllama-1.1b",
        hf_repo="TinyLlama/TinyLlama-1.1B-Chat-v1.0",
        params_millions=1100,
        min_ram_mb=1024,
        context_length=2048,
        tags=["chat", "general", "tiny"],
        quality_score=0.3,
    ),
    ModelSpec(
        name="phi-2",
        hf_repo="microsoft/phi-2",
        params_millions=2700,
        min_ram_mb=2048,
        context_length=2048,
        tags=["chat", "code", "reasoning"],
        quality_score=0.5,
    ),
    ModelSpec(
        name="phi-3-mini",
        hf_repo="microsoft/Phi-3-mini-4k-instruct",
        params_millions=3800,
        min_ram_mb=3072,
        context_length=4096,
        tags=["chat", "code", "reasoning", "instruct"],
        quality_score=0.65,
    ),
    ModelSpec(
        name="mistral-7b",
        hf_repo="mistralai/Mistral-7B-Instruct-v0.3",
        params_millions=7000,
        min_ram_mb=5120,
        min_vram_mb=4096,
        context_length=8192,
        tags=["chat", "general", "code"],
        quality_score=0.75,
    ),
    ModelSpec(
        name="codellama-7b",
        hf_repo="codellama/CodeLlama-7b-Instruct-hf",
        params_millions=7000,
        min_ram_mb=5120,
        min_vram_mb=4096,
        context_length=4096,
        tags=["code", "instruct"],
        quality_score=0.7,
    ),
    ModelSpec(
        name="llama-3-8b",
        hf_repo="meta-llama/Meta-Llama-3-8B-Instruct",
        params_millions=8000,
        min_ram_mb=6144,
        min_vram_mb=5120,
        context_length=8192,
        tags=["chat", "general", "code", "reasoning"],
        quality_score=0.8,
    ),
    ModelSpec(
        name="deepseek-coder-6.7b",
        hf_repo="deepseek-ai/deepseek-coder-6.7b-instruct",
        params_millions=6700,
        min_ram_mb=5120,
        min_vram_mb=4096,
        context_length=4096,
        tags=["code", "instruct"],
        quality_score=0.75,
    ),
    ModelSpec(
        name="mixtral-8x7b",
        hf_repo="mistralai/Mixtral-8x7B-Instruct-v0.1",
        params_millions=46700,
        min_ram_mb=32768,
        min_vram_mb=24576,
        context_length=32768,
        tags=["chat", "general", "code", "reasoning"],
        quality_score=0.9,
    ),
]

# Embedding models (for vector memory)
EMBEDDING_REGISTRY: list[ModelSpec] = [
    ModelSpec(
        name="all-minilm-l6",
        hf_repo="sentence-transformers/all-MiniLM-L6-v2",
        params_millions=22,
        min_ram_mb=128,
        model_type="embedding",
        tags=["embedding", "tiny"],
        quality_score=0.6,
    ),
    ModelSpec(
        name="bge-small",
        hf_repo="BAAI/bge-small-en-v1.5",
        params_millions=33,
        min_ram_mb=256,
        model_type="embedding",
        tags=["embedding", "small"],
        quality_score=0.7,
    ),
]


def select_best_model(
    profile: HardwareProfile,
    task_tags: list[str] = None,
    prefer_quality: bool = False,
) -> Optional[ModelSpec]:
    """
    Select the best model that fits in available resources.

    Strategy:
      1. Filter models that fit in available memory
      2. Among those, pick the highest quality one
      3. If task_tags given, prefer models matching those tags
    """
    task_tags = task_tags or []
    available_ram = profile.ram_available_mb
    available_vram = sum(g.vram_free_mb for g in profile.gpus) if profile.gpus else 0

    candidates = []
    for model in MODEL_REGISTRY:
        # Check if it fits
        if profile.gpu_available and available_vram >= model.min_vram_mb:
            fits = True
        elif available_ram >= model.min_ram_mb:
            fits = True
        else:
            fits = False

        if not fits:
            continue

        # Score: quality + tag overlap
        tag_bonus = sum(0.1 for t in task_tags if t in model.tags)
        score = model.quality_score + tag_bonus

        candidates.append((score, model))

    if not candidates:
        return None

    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def select_embedding_model(profile: HardwareProfile) -> Optional[ModelSpec]:
    """Select an embedding model that fits."""
    for model in EMBEDDING_REGISTRY:
        if profile.ram_available_mb >= model.min_ram_mb:
            return model
    return None
