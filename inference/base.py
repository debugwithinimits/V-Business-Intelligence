"""Common inference backend interface for V Business Intelligence."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class InferenceBackend(ABC):
    """Abstract interface for local inference backends (Ollama default, AirLLM optional)."""

    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the backend runtime/dependencies are available locally."""

    @abstractmethod
    def check_model_compatibility(self, model: str) -> tuple[bool, str]:
        """Validate whether `model` is supported on the current OS/hardware/offline state."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Generate a completion synchronously."""

    @abstractmethod
    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Generate a chat response synchronously."""
