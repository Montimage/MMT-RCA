from abc import ABC, abstractmethod
from typing import Callable

from app.feature_map.extractor import FeatureExtractor


class BaseAdapter(ABC):
    """
    Abstract base class for all input adapters (MQTT, Kafka, HTTP, …).

    Subclasses must implement :meth:`start` and :meth:`stop`.

    Args:
        config:         Adapter-specific configuration dict from the YAML file.
        extractor:      Pre-built :class:`FeatureExtractor` for this input.
        on_observation: Async callable invoked for each extracted observation.
                        Signature: ``async (source_id: str,
                                           attributes: dict[str, float],
                                           project_id: str) -> None``
    """

    def __init__(
        self,
        config: dict,
        extractor: FeatureExtractor,
        on_observation: Callable,
    ) -> None:
        self.config = config
        self.extractor = extractor
        self.on_observation = on_observation

    @abstractmethod
    async def start(self) -> None:
        """Connect to the data source and begin consuming messages."""

    @abstractmethod
    async def stop(self) -> None:
        """Gracefully disconnect from the data source."""
