"""
Routing Strategies — Concrete Implementations
===============================================

Each strategy is a focused, single-purpose class.
Adding a new strategy = creating a new class. No existing code changes.
"""

from src.core.errors import ModelNotFoundError, NoRouteFoundError
from src.modules.model_registry.models import Model
from src.modules.routing.strategies.base import ResolvedRoute, RoutingStrategy


class ExplicitStrategy(RoutingStrategy):
    """
    Route to exactly the model the user requested.

    This is the simplest strategy. User says "openai/gpt-4o",
    we find that model in the registry and route to it.

    Used when: The request specifies a model and no routing_strategy.
    """

    @property
    def name(self) -> str:
        return "explicit"

    async def resolve(
        self,
        models: list[Model],
        requested_model: str | None = None,
        preferences: dict | None = None,
    ) -> ResolvedRoute:
        if not requested_model:
            raise NoRouteFoundError(
                message="Explicit strategy requires a model to be specified"
            )

        # Try exact match by provider/model_id
        for model in models:
            if f"{model.provider}/{model.model_id}" == requested_model:
                return ResolvedRoute(
                    primary_model=model,
                    strategy_name=self.name,
                )

        # Try by internal alias
        for model in models:
            if model.internal_alias == requested_model:
                return ResolvedRoute(
                    primary_model=model,
                    strategy_name=self.name,
                )

        # Try by model_id alone
        for model in models:
            if model.model_id == requested_model:
                return ResolvedRoute(
                    primary_model=model,
                    strategy_name=self.name,
                )

        raise ModelNotFoundError(
            message=f"Model '{requested_model}' not found in registry",
            details={"model": requested_model},
        )


class CheapestStrategy(RoutingStrategy):
    """
    Route to the cheapest active model by input token price.

    Useful for high-volume, cost-sensitive workloads where quality
    is less important than budget.

    The fallback chain is sorted by price ascending, so if the cheapest
    fails, we try the next cheapest.
    """

    @property
    def name(self) -> str:
        return "cheapest"

    async def resolve(
        self,
        models: list[Model],
        requested_model: str | None = None,
        preferences: dict | None = None,
    ) -> ResolvedRoute:
        active = [m for m in models if m.is_active]
        if not active:
            raise NoRouteFoundError(message="No active models available")

        sorted_by_price = sorted(active, key=lambda m: m.input_price_per_1k)

        return ResolvedRoute(
            primary_model=sorted_by_price[0],
            fallback_models=sorted_by_price[1:],
            strategy_name=self.name,
            metadata={"criteria": "input_price_per_1k ascending"},
        )


class QualityStrategy(RoutingStrategy):
    """
    Route to the highest quality model.

    Quality tier ordering: high > medium > low.
    Within the same tier, prefer the model with the larger context window
    (heuristic for "more capable").
    """

    TIER_ORDER = {"high": 0, "medium": 1, "low": 2}

    @property
    def name(self) -> str:
        return "quality"

    async def resolve(
        self,
        models: list[Model],
        requested_model: str | None = None,
        preferences: dict | None = None,
    ) -> ResolvedRoute:
        active = [m for m in models if m.is_active]
        if not active:
            raise NoRouteFoundError(message="No active models available")

        sorted_by_quality = sorted(
            active,
            key=lambda m: (
                self.TIER_ORDER.get(m.quality_tier, 99),
                -m.context_window,  # Larger context = more capable (tie-breaker)
            ),
        )

        return ResolvedRoute(
            primary_model=sorted_by_quality[0],
            fallback_models=sorted_by_quality[1:],
            strategy_name=self.name,
            metadata={"criteria": "quality_tier desc, context_window desc"},
        )


class FastestStrategy(RoutingStrategy):
    """
    Route to the fastest model (lowest latency tier).

    Latency tier ordering: fast > medium > slow.
    Within the same tier, prefer cheaper models (tie-breaker).
    """

    TIER_ORDER = {"fast": 0, "medium": 1, "slow": 2}

    @property
    def name(self) -> str:
        return "fastest"

    async def resolve(
        self,
        models: list[Model],
        requested_model: str | None = None,
        preferences: dict | None = None,
    ) -> ResolvedRoute:
        active = [m for m in models if m.is_active]
        if not active:
            raise NoRouteFoundError(message="No active models available")

        sorted_by_speed = sorted(
            active,
            key=lambda m: (
                self.TIER_ORDER.get(m.latency_tier, 99),
                m.input_price_per_1k,  # Cheaper is better as tie-breaker
            ),
        )

        return ResolvedRoute(
            primary_model=sorted_by_speed[0],
            fallback_models=sorted_by_speed[1:],
            strategy_name=self.name,
            metadata={"criteria": "latency_tier asc, input_price_per_1k asc"},
        )


class FallbackStrategy(RoutingStrategy):
    """
    Route through a user-specified fallback chain.

    The user provides a list of model identifiers in order of preference.
    The first one is primary, the rest are fallbacks.

    Used when: The request includes fallback_models.
    """

    @property
    def name(self) -> str:
        return "fallback"

    async def resolve(
        self,
        models: list[Model],
        requested_model: str | None = None,
        preferences: dict | None = None,
    ) -> ResolvedRoute:
        preferences = preferences or {}
        fallback_list: list[str] = preferences.get("fallback_models", [])

        if not fallback_list and not requested_model:
            raise NoRouteFoundError(
                message="Fallback strategy requires a model list"
            )

        # Build the chain: [requested_model] + fallback_list
        chain_identifiers = []
        if requested_model:
            chain_identifiers.append(requested_model)
        chain_identifiers.extend(fallback_list)

        # Resolve each identifier to a Model
        resolved_chain: list[Model] = []
        model_lookup = {}
        for m in models:
            model_lookup[f"{m.provider}/{m.model_id}"] = m
            if m.internal_alias:
                model_lookup[m.internal_alias] = m
            model_lookup[m.model_id] = m

        for identifier in chain_identifiers:
            model = model_lookup.get(identifier)
            if model and model.is_active and model not in resolved_chain:
                resolved_chain.append(model)

        if not resolved_chain:
            raise NoRouteFoundError(
                message="No models in the fallback chain could be resolved",
                details={"requested": chain_identifiers},
            )

        return ResolvedRoute(
            primary_model=resolved_chain[0],
            fallback_models=resolved_chain[1:],
            strategy_name=self.name,
            metadata={"chain": [f"{m.provider}/{m.model_id}" for m in resolved_chain]},
        )
