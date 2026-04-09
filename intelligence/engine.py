"""
Intelligence Engine — Adaptive Inference

The brain of HAIL. Dynamically loads/unloads models based on
hardware state. Falls back to rules when no model fits.

Key design: the engine presents a uniform interface regardless of
whether it's running a 1B model on CPU or a 46B MoE on multi-GPU.
"""

from __future__ import annotations

import logging
import time
import threading
from typing import Optional, Generator

from hail.core.config import HAILConfig
from hail.core.hardware import HardwareMonitor, ComputeTier
from hail.intelligence.models import (
    ModelSpec, MODEL_REGISTRY, select_best_model, select_embedding_model,
)
from hail.intelligence.fallback import RuleEngine

logger = logging.getLogger(__name__)


class IntelligenceEngine:
    """
    Adaptive inference engine.

    Tiers of operation:
      MINIMAL → rule engine only
      LOW     → TinyLlama/Phi-2 (4-bit, CPU)
      MEDIUM  → Phi-3/Mistral-7B (8-bit)
      HIGH    → Llama-3-8B+ (fp16, GPU)
      CLUSTER → Mixtral or distributed inference
    """

    def __init__(self, config: HAILConfig, hw_monitor: HardwareMonitor):
        self._config = config
        self._hw = hw_monitor
        self._rule_engine = RuleEngine()
        self._current_model_spec: Optional[ModelSpec] = None
        self._model = None
        self._tokenizer = None
        self._lock = threading.Lock()
        self._loaded = False

    @property
    def is_model_loaded(self) -> bool:
        return self._loaded and self._model is not None

    @property
    def current_model(self) -> Optional[str]:
        return self._current_model_spec.name if self._current_model_spec else None

    @property
    def mode(self) -> str:
        if self._loaded:
            return f"neural:{self._current_model_spec.name}"
        return "rule-based"

    def load_model(self, model_spec: Optional[ModelSpec] = None, force: bool = False):
        """Load a model (or auto-select one). Thread-safe."""
        with self._lock:
            if self._loaded and not force:
                return

            profile = self._hw.profile

            if model_spec is None:
                # Auto-select
                if self._config.inference.preferred_model:
                    # Try preferred first
                    for m in MODEL_REGISTRY:
                        if m.name == self._config.inference.preferred_model:
                            model_spec = m
                            break
                if model_spec is None:
                    model_spec = select_best_model(profile)

            if model_spec is None:
                logger.warning("No model fits available resources. Using rule-based fallback.")
                return

            logger.info(f"Loading model: {model_spec.name} ({model_spec.params_millions}M params)")
            self._unload_model()

            try:
                self._load_transformers_model(model_spec, profile)
                self._current_model_spec = model_spec
                self._loaded = True
                logger.info(f"Model loaded: {model_spec.name}")
            except Exception as e:
                logger.error(f"Failed to load {model_spec.name}: {e}")
                # Try a smaller model
                smaller = self._find_smaller(model_spec, profile)
                if smaller:
                    logger.info(f"Falling back to smaller model: {smaller.name}")
                    try:
                        self._load_transformers_model(smaller, profile)
                        self._current_model_spec = smaller
                        self._loaded = True
                    except Exception as e2:
                        logger.error(f"Fallback also failed: {e2}")
                else:
                    logger.warning("No suitable model found. Running in rule-based mode.")

    def _load_transformers_model(self, spec: ModelSpec, profile):
        """Actually load the model using transformers + optional quantization."""
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        quant = self._config.inference.quantization
        if quant == "auto":
            quant = profile.recommended_quantization()

        load_kwargs = {
            "trust_remote_code": True,
            "low_cpu_mem_usage": True,
        }

        if quant == "4bit":
            try:
                from transformers import BitsAndBytesConfig
                load_kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_compute_dtype=torch.float16,
                    bnb_4bit_quant_type="nf4",
                )
            except ImportError:
                logger.warning("bitsandbytes not available, loading in fp32")
        elif quant == "8bit":
            try:
                from transformers import BitsAndBytesConfig
                load_kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_8bit=True,
                )
            except ImportError:
                pass
        elif quant == "fp16":
            load_kwargs["torch_dtype"] = torch.float16

        if profile.gpu_available:
            load_kwargs["device_map"] = "auto"
        else:
            # CPU-only: don't use device_map (requires accelerate)
            # Just let it load to CPU naturally
            try:
                import accelerate  # noqa: F401
                load_kwargs["device_map"] = "cpu"
            except ImportError:
                # No accelerate -- skip device_map entirely, model loads to CPU by default
                pass

            if quant in ("4bit", "8bit"):
                # bitsandbytes requires GPU for quantized loading
                # Fall back to fp32 on CPU
                load_kwargs.pop("quantization_config", None)
                logger.info("CPU-only: loading in fp32 (quantized loading requires GPU)")

        cache_dir = str(self._config.home_path / "models")

        self._tokenizer = AutoTokenizer.from_pretrained(
            spec.hf_repo, cache_dir=cache_dir, trust_remote_code=True
        )
        self._model = AutoModelForCausalLM.from_pretrained(
            spec.hf_repo, cache_dir=cache_dir, **load_kwargs
        )

    def _find_smaller(self, current: ModelSpec, profile) -> Optional[ModelSpec]:
        candidates = [
            m for m in MODEL_REGISTRY
            if m.params_millions < current.params_millions
               and profile.ram_available_mb >= m.min_ram_mb
        ]
        if candidates:
            return max(candidates, key=lambda m: m.quality_score)
        return None

    def _unload_model(self):
        if self._model is not None:
            del self._model
            self._model = None
        if self._tokenizer is not None:
            del self._tokenizer
            self._tokenizer = None
        self._loaded = False
        self._current_model_spec = None
        # Try to free memory
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass
        import gc
        gc.collect()

    def generate(
        self,
        prompt: str,
        max_new_tokens: int = 512,
        temperature: float = 0.7,
        top_p: float = 0.9,
        stop_sequences: list[str] = None,
    ) -> str:
        """
        Generate text from a prompt.
        Uses neural model if loaded, else falls back to rules.
        """
        # Try rule engine first for simple tasks
        if self._config.inference.fallback_to_rules:
            rule_result = self._rule_engine.try_match(prompt)
            if rule_result is not None:
                return rule_result

        if not self.is_model_loaded:
            # Try to load a model
            self.load_model()
            if not self.is_model_loaded:
                return self._rule_engine.try_match(prompt) or (
                    "No AI model available and no rule matched. "
                    "Run `hail model load` to download a model, "
                    "or use simpler commands."
                )

        return self._neural_generate(prompt, max_new_tokens, temperature, top_p, stop_sequences)

    def _neural_generate(
        self, prompt: str, max_new_tokens: int, temperature: float, top_p: float,
        stop_sequences: list[str] = None,
    ) -> str:
        import torch

        inputs = self._tokenizer(prompt, return_tensors="pt", truncation=True)
        if hasattr(self._model, "device"):
            inputs = {k: v.to(self._model.device) for k, v in inputs.items()}

        with torch.no_grad():
            outputs = self._model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                temperature=max(temperature, 0.01),
                top_p=top_p,
                do_sample=temperature > 0,
                pad_token_id=self._tokenizer.eos_token_id,
            )

        # Decode only the new tokens
        new_tokens = outputs[0][inputs["input_ids"].shape[1]:]
        text = self._tokenizer.decode(new_tokens, skip_special_tokens=True)

        # Apply stop sequences
        if stop_sequences:
            for seq in stop_sequences:
                idx = text.find(seq)
                if idx != -1:
                    text = text[:idx]

        return text.strip()

    def generate_stream(
        self, prompt: str, max_new_tokens: int = 512, temperature: float = 0.7,
    ) -> Generator[str, None, None]:
        """Streaming generation — yields tokens one at a time."""
        if not self.is_model_loaded:
            self.load_model()
            if not self.is_model_loaded:
                yield self.generate(prompt)
                return

        import torch
        from transformers import TextIteratorStreamer

        inputs = self._tokenizer(prompt, return_tensors="pt", truncation=True)
        if hasattr(self._model, "device"):
            inputs = {k: v.to(self._model.device) for k, v in inputs.items()}

        streamer = TextIteratorStreamer(self._tokenizer, skip_special_tokens=True, skip_prompt=True)

        gen_kwargs = {
            **inputs,
            "max_new_tokens": max_new_tokens,
            "temperature": max(temperature, 0.01),
            "do_sample": temperature > 0,
            "streamer": streamer,
            "pad_token_id": self._tokenizer.eos_token_id,
        }

        thread = threading.Thread(target=lambda: self._model.generate(**gen_kwargs))
        thread.start()

        for text in streamer:
            yield text

        thread.join()

    def status(self) -> dict:
        return {
            "mode": self.mode,
            "model_loaded": self.is_model_loaded,
            "current_model": self.current_model,
            "rule_engine_rules": len(self._rule_engine._rules),
        }
