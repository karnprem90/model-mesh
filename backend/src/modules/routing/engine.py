"""
Routing Module — Engine
========================

WHY THIS EXISTS:
    The routing engine is the coordinator that:
    1. Receives a routing request (model identifier + strategy preference)
    2. Selects the right RoutingStrategy
    3. Fetches available models from the registry
    4. Calls the strategy to resolve the route
    5. Returns the ResolvedRoute

    It's the "controller" for routing — it knows WHICH strategy to use
    but delegates the HOW to the strategy itself.
"""

from src.core.logging import get_logger
from src.modules.model_registry.models import Model
from src.modules.routing.strategies.base import ResolvedRoute, RoutingStrategy
from src.modules.routing.strategies.implementations import (
    CheapestStrategy,
    ExplicitStrategy,
    FallbackStrategy,
    FastestStrategy,
    QualityStrategy,
)

logger = get_logger(__name__)


class RoutingEngine:
    """
    Central routing coordinator.

    Maintains a registry of strategies and delegates route resolution
    to the appropriate strategy based on the request.
    """

    def __init__(self) -> None:
        self._strategies: dict[str, RoutingStrategy] = {}
        self._register_default_strategies()

    def _register_default_strategies(self) -> None:
        """Register all built-in routing strategies."""
        for strategy in [
            ExplicitStrategy(),
            CheapestStrategy(),
            QualityStrategy(),
            FastestStrategy(),
            FallbackStrategy(),
        ]:
            self._strategies[strategy.name] = strategy

    def register_strategy(self, strategy: RoutingStrategy) -> None:
        """Register a custom routing strategy."""
        self._strategies[strategy.name] = strategy

    async def resolve(
        self,
        models: list[Model],
        requested_model: str | None = None,
        strategy_name: str | None = None,
        preferences: dict | None = None,
    ) -> ResolvedRoute:
        """
        Resolve the best route for a request.

        Strategy selection logic:
        1. If strategy_name is provided → use that strategy
        2. If fallback_models in preferences → use fallback strategy
        3. If model is specified → use explicit strategy
        4. Otherwise → default to quality strategy
        """
        preferences = preferences or {}

        # Determine which strategy to use
        if strategy_name and strategy_name in self._strategies:
            selected = strategy_name
        elif preferences.get("fallback_models"):
            selected = "fallback"
        elif requested_model:
            selected = "explicit"
        else:
            selected = "quality"

        strategy = self._strategies[selected]

        logger.info(
            "route_resolving",
            strategy=selected,
            requested_model=requested_model,
            available_models=len(models),
        )

        route = await strategy.resolve(
            models=models,
            requested_model=requested_model,
            preferences=preferences,
        )

        logger.info(
            "route_resolved",
            strategy=route.strategy_name,
            primary=f"{route.primary_model.provider}/{route.primary_model.model_id}",
            fallback_count=len(route.fallback_models),
        )

        return route

    def list_strategies(self) -> list[str]:
        """List available strategy names."""
        return list(self._strategies.keys())
