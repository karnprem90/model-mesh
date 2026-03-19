"""
Routing Module — Strategy Base Class
======================================

WHY THIS EXISTS:
    The routing engine needs to pick the best model for each request.
    Different strategies have different logic:
    - "explicit" → use exactly the model the user requested
    - "cheapest" → find the cheapest active model
    - "quality" → find the highest quality model
    - "fastest" → find the lowest latency model
    - "fallback" → try a chain of models in order

    The STRATEGY PATTERN makes these interchangeable at runtime.
    The routing engine doesn't know or care which strategy is running —
    it just calls strategy.resolve() and gets back a route.

WHY NOT a big if/elif in the routing engine:
    1. Violates Open-Closed Principle (edit the engine for every new strategy)
    2. Become a merge conflict magnet (everyone touches the same function)
    3. Makes testing hard (can't test one strategy in isolation)
    4. Grows linearly with strategy count (50-line function → 500-line function)

WHAT ResolvedRoute CONTAINS:
    The strategy returns a "resolved route" — the primary model to try
    plus a fallback chain. The orchestrator uses this to:
    1. Call the primary model
    2. If it fails, try fallbacks in order
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from src.modules.model_registry.models import Model


@dataclass
class ResolvedRoute:
    """
    The output of a routing strategy.

    primary_model: The model to try first
    fallback_models: Ordered list of fallback models (try in order if primary fails)
    strategy_name: Which strategy resolved this (for logging/tracking)
    metadata: Extra context (e.g., "selected cheapest by input_price_per_1k")
    """

    primary_model: Model
    fallback_models: list[Model] = field(default_factory=list)
    strategy_name: str = ""
    metadata: dict = field(default_factory=dict)


class RoutingStrategy(ABC):
    """
    Abstract base for routing strategies.

    Each strategy implements resolve() which takes the available models
    and returns a ResolvedRoute.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this strategy (e.g., 'cheapest', 'quality')."""
        ...

    @abstractmethod
    async def resolve(
        self,
        models: list[Model],
        requested_model: str | None = None,
        preferences: dict | None = None,
    ) -> ResolvedRoute:
        """
        Resolve the best model(s) for the given request.

        Args:
            models: All active models in the registry
            requested_model: The model the user requested (if any)
            preferences: Additional routing preferences from the request

        Returns:
            ResolvedRoute with primary and fallback models

        Raises:
            NoRouteFoundError if no suitable model can be found
        """
        ...
