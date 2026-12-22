"""Deterministic offline Search planning over the RegionRegistry seam."""

from __future__ import annotations

from datetime import date
import hashlib
import json
from typing import Iterable

from .contracts import (
    SearchWindow,
    DiscoveryIntent,
    MonitoredCheckMonth,
    ProviderProfileEligibility,
    QueryFamilyConfig,
    RegionMode,
    SearchCoverageGap,
    SearchCoverageGapReason,
    SearchCoverageProjection,
    SearchPlan,
    SearchPlanItem,
    SearchProviderId,
)
from .monitored_standards import monitored_check_month, monitored_standards
from .region_registry import RegionRegistry


def plan_for_period(
    planner: "SearchPlanner",
    mode: RegionMode | str,
    period_start: date,
    period_end: date,
    intents: Iterable[DiscoveryIntent | str] | None = None,
) -> SearchPlan:
    """The Search plan one report of this period executes.

    RC-59: the period alone decides whether the plan carries the monthly
    monitored-standards check. Shared by the report and the health check
    (RC-96), so the probes come from the plan the run is about to execute.
    """

    return planner.plan(
        mode,
        intents=intents,
        window=SearchWindow(period_start, period_end),
        monitored_check=monitored_check_month(period_start, period_end),
    )


def _stable_digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


_MODE_GROUP = "urban_rail_terms"
# RC-60: catalogue items are not tied to a news market or language edition.
CATALOGUE_MARKET_ID = "standards_catalogue"
CATALOGUE_PROFILE_ID = "catalogue"
CATALOGUE_FAMILY_ID = "monitored_standard_catalogue"
CATALOGUE_LOCALE = "und"


def _encoding_key(item: SearchPlanItem) -> tuple[str, str, str]:
    encoding = item.provider_encoding
    return ("", "", "") if encoding is None else (encoding.hl, encoding.gl, encoding.ceid)
# RC-88 (section A.69): Google News reads only the first 200 characters of a
# query (code points of q; probe Runs 45645553592, 45727969072 and
# 45748861050: every query of up to 200 characters kept its trailing date
# operators and its last OR term, every longer one lost them, in en, de, fr,
# ja, ko and zh alike; the word count did not decide it). The date operators
# come first in GoogleNewsRssProvider.request_url (35 characters with their
# space), and 10 characters are kept as margin, so a planned query has at
# most 155 characters.
_GOOGLE_QUERY_CHARACTERS = 200
_DATE_OPERATOR_CHARACTERS = len("after:2026-01-01 before:2026-01-08 ")
_QUERY_CHARACTER_MARGIN = 10
_MAX_QUERY_CHARACTERS = _GOOGLE_QUERY_CHARACTERS - _DATE_OPERATOR_CHARACTERS - _QUERY_CHARACTER_MARGIN


def _fits(query: str) -> bool:
    return len(query) <= _MAX_QUERY_CHARACTERS


def _greedy(terms: tuple[str, ...], fits) -> list[tuple[str, ...]]:
    """Consecutive chunks of terms, each as long as still fits (order kept)."""

    chunks: list[tuple[str, ...]] = []
    chunk: list[str] = []
    for term in terms:
        if chunk and not fits(tuple(chunk + [term])):
            chunks.append(tuple(chunk))
            chunk = []
        chunk.append(term)
    if chunk:
        chunks.append(tuple(chunk))
    return chunks


def _packed_queries(
    render, mode_terms: tuple[str, ...], intent_terms: tuple[str, ...], uses_intent: bool, uses_mode: bool
) -> list[str]:
    """Pack governed terms into as few requests as fit the character bound.

    The mode group is kept whole when it fits with the longest single intent
    term; otherwise it is split into consecutive chunks that do (RC-88: a
    Czech, Finnish or Polish mode group alone is longer than the bound). Each
    mode chunk is then sent with the intent terms packed greedily. Every term
    is sent exactly as before, in configuration order; only the grouping into
    requests changes.
    """

    if not uses_intent:
        queries = [render(mode_terms, intent_terms)]
    else:
        longest = (max(intent_terms, key=lambda term: len(render(mode_terms[:1], (term,)))),)
        mode_chunks = (
            _greedy(mode_terms, lambda modes: _fits(render(modes, longest))) if uses_mode and mode_terms else [mode_terms]
        )
        queries = []
        for modes in mode_chunks:
            for chunk in _greedy(intent_terms, lambda terms: _fits(render(modes, terms))):
                queries.append(render(modes, chunk))
    if not all(_fits(query) for query in queries):
        raise ValueError("query family cannot fit the bounded query length")
    return queries


# RC-90 (section A.71, the compact packing; RC-88 option 3 of 2644de9): at
# most 30 planned words, the mode group kept whole, intent terms packed
# greedily. The date operators still come first, so they always apply; terms
# past character 200 of a long query are not searched (known and accepted for
# the families that use it, to keep the run within its time budget).
_GOOGLE_QUERY_WORDS = 32
_DATE_OPERATOR_WORDS = 2
_MAX_QUERY_WORDS = _GOOGLE_QUERY_WORDS - _DATE_OPERATOR_WORDS


def _query_words(query: str) -> int:
    return len(query.replace("(", " ").replace(")", " ").split())


def _word_packed_queries(render, mode_terms: tuple[str, ...], intent_terms: tuple[str, ...], uses_intent: bool) -> list[str]:
    """Pack intent terms into as few requests as fit 30 words (mode group whole)."""

    if not uses_intent:
        return [render(mode_terms, intent_terms)]
    queries: list[str] = []
    for chunk in _greedy(intent_terms, lambda terms: _query_words(render(mode_terms, terms)) <= _MAX_QUERY_WORDS):
        queries.append(render(mode_terms, chunk))
    if any(_query_words(query) > _MAX_QUERY_WORDS for query in queries):
        raise ValueError("query family cannot fit the bounded query length")
    return queries


def _or_group(terms: tuple[str, ...], *, prefix: str = "") -> str:
    """Render governed terms as one OR group; multi-word terms are quoted."""

    # A title operator binds only to the next word, so a multi-word term keeps
    # its quoted phrase without the prefix ("intitle:\"people mover\"" would
    # match any title containing "people").
    rendered = [f'"{term}"' if any(character.isspace() for character in term) else prefix + term for term in terms]
    return "(" + " OR ".join(rendered) + ")"


class SearchPlanner:
    """The only owner of deterministic discovery plan construction."""

    def __init__(self, registry: RegionRegistry) -> None:
        if not isinstance(registry, RegionRegistry):
            raise TypeError("SearchPlanner requires a RegionRegistry")
        self._registry = registry

    def plan(
        self,
        mode: RegionMode | str,
        intents: Iterable[DiscoveryIntent | str] | None = None,
        *,
        window: SearchWindow | None = None,
        monitored_check: MonitoredCheckMonth | None = None,
    ) -> SearchPlan:
        mode = RegionMode(mode)
        if window is not None and not isinstance(window, SearchWindow):
            raise TypeError("SearchPlanner window must be a SearchWindow")
        if monitored_check is not None and not isinstance(monitored_check, MonitoredCheckMonth):
            raise TypeError("SearchPlanner monitored_check must be a MonitoredCheckMonth")
        selected_intents = self._canonical_intents(intents, monitored_check is not None, self._registry.planned_intents)
        # RC-59 (section A.43): the monitored-standards lane exists only in the
        # monthly check, and searches that whole calendar month.
        monitored_window = (
            None if monitored_check is None else SearchWindow(monitored_check.start, monitored_check.end)
        )
        items: list[SearchPlanItem] = []
        configured_markets = self._registry.markets_for(mode)
        configured_market_ids = tuple(market.market_id for market in configured_markets)
        intent_item_counts = {intent: 0 for intent in selected_intents}
        coverage_gaps: list[SearchCoverageGap] = []
        for market in configured_markets:
            profiles = self._registry.profiles_for_market(market)
            market_has_supported_binding = False
            market_binding_count = 0
            for intent in selected_intents:
                for profile_id in profiles:
                    for family in self._registry.query_families:
                        if family.market_ids and market.market_id not in family.market_ids:
                            continue
                        if family.intents and intent.value not in family.intents:
                            continue
                        market_binding_count += 1
                        binding = self._registry.provider_profile_binding(
                            market.market_id, profile_id, family.provider_target
                        )
                        if binding.eligibility is ProviderProfileEligibility.UNSUPPORTED:
                            continue
                        market_has_supported_binding = True
                        encoding = binding.encoding
                        if encoding is None:
                            raise ValueError("supported provider profile binding has no encoding")
                        concrete = self._concrete_queries(market, profile_id, intent, family)
                        item_window = monitored_window if intent is DiscoveryIntent.MONITORED_STANDARDS else window
                        for query in concrete:
                            payload = {
                                "configuration_version": self._registry.configuration_version,
                                "region_mode": mode.value,
                                "market_id": market.market_id,
                                "intent": intent.value,
                                "language_profile": profile_id,
                                "query_family_id": family.family_id,
                                "provider_target": family.provider_target,
                                "query": query,
                                "locale": self._registry.profile(profile_id).locale,
                                "provider_encoding": {
                                    "hl": encoding.hl,
                                    "gl": encoding.gl,
                                    "ceid": encoding.ceid,
                                },
                            }
                            if item_window is not None:
                                payload["search_window"] = item_window.as_mapping()
                            items.append(
                                SearchPlanItem(
                                    plan_item_id=f"search_{_stable_digest(payload)}",
                                    market_id=market.market_id,
                                    region_mode=mode,
                                    intent=intent,
                                    language_profile=profile_id,
                                    query_family_id=family.family_id,
                                    provider_target=family.provider_target,
                                    query=query,
                                    locale=self._registry.profile(profile_id).locale,
                                    provider_encoding=encoding,
                                    search_window=item_window,
                                )
                            )
                            intent_item_counts[intent] += 1
                            if len(items) > self._registry.planning_limits.max_plan_items:
                                raise ValueError("Search plan exceeds bounded item limit")
            if market_binding_count == 0:
                raise ValueError("Search plan market has no required provider bindings")
            if not market_has_supported_binding:
                coverage_gaps.append(
                    SearchCoverageGap(
                        market.market_id,
                        SearchCoverageGapReason.KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY,
                    )
                )
        if monitored_window is not None and DiscoveryIntent.MONITORED_STANDARDS in intent_item_counts:
            # RC-60 (section A.44): in the monthly check, each monitored standard
            # with a configured official catalogue record is read once, bounded to
            # the check month. A parallel discovery provider; it decides nothing.
            for record in monitored_standards().catalogue_records:
                payload = {
                    "configuration_version": self._registry.configuration_version,
                    "region_mode": mode.value,
                    "market_id": CATALOGUE_MARKET_ID,
                    "intent": DiscoveryIntent.MONITORED_STANDARDS.value,
                    "language_profile": CATALOGUE_PROFILE_ID,
                    "query_family_id": CATALOGUE_FAMILY_ID,
                    "provider_target": SearchProviderId.STANDARDS_CATALOGUE.value,
                    "query": f"{record.source}:{record.locator}",
                    "locale": CATALOGUE_LOCALE,
                    "provider_encoding": None,
                    "search_window": monitored_window.as_mapping(),
                }
                items.append(
                    SearchPlanItem(
                        plan_item_id=f"search_{_stable_digest(payload)}",
                        market_id=CATALOGUE_MARKET_ID,
                        region_mode=mode,
                        intent=DiscoveryIntent.MONITORED_STANDARDS,
                        language_profile=CATALOGUE_PROFILE_ID,
                        query_family_id=CATALOGUE_FAMILY_ID,
                        provider_target=SearchProviderId.STANDARDS_CATALOGUE,
                        query=payload["query"],
                        locale=CATALOGUE_LOCALE,
                        provider_encoding=None,
                        search_window=monitored_window,
                    )
                )
                intent_item_counts[DiscoveryIntent.MONITORED_STANDARDS] += 1
        if any(count == 0 for count in intent_item_counts.values()):
            raise ValueError("Search plan has an enabled intent with no executable provider coverage")
        if not items:
            raise ValueError("Search plan has no executable provider coverage")

        # The loops consume ordered tuples from the registry. Sorting here is
        # an explicit final canonical order and cannot depend on hash iteration.
        items.sort(key=lambda item: (item.market_id, item.intent.value, item.language_profile,
                                     item.query_family_id, item.provider_target, item.query,
                                     *_encoding_key(item)))
        plan_payload = {
            "configuration_version": self._registry.configuration_version,
            "region_mode": mode.value,
            "coverage": SearchCoverageProjection(
                SearchCoverageProjection.VERSION,
                configured_market_ids,
                tuple(coverage_gaps),
            ).as_mapping(),
            "items": [
                {
                    "plan_item_id": item.plan_item_id,
                    "market_id": item.market_id,
                    "intent": item.intent.value,
                    "language_profile": item.language_profile,
                    "query_family_id": item.query_family_id,
                    "provider_target": item.provider_target,
                    "query": item.query,
                    "locale": item.locale,
                    "provider_encoding": None if item.provider_encoding is None else {
                        "hl": item.provider_encoding.hl,
                        "gl": item.provider_encoding.gl,
                        "ceid": item.provider_encoding.ceid,
                    },
                    **({"search_window": item.search_window.as_mapping()} if item.search_window else {}),
                }
                for item in items
            ],
        }
        coverage = SearchCoverageProjection(
            SearchCoverageProjection.VERSION,
            configured_market_ids,
            tuple(coverage_gaps),
        )
        return SearchPlan(
            configuration_version=self._registry.configuration_version,
            region_mode=mode,
            items=tuple(items),
            plan_id=f"plan_{_stable_digest(plan_payload)}",
            coverage=coverage,
        )

    @staticmethod
    def _canonical_intents(
        intents: Iterable[DiscoveryIntent | str] | None,
        monitored_check_due: bool = False,
        planned: tuple[DiscoveryIntent, ...] = tuple(DiscoveryIntent),
    ) -> tuple[DiscoveryIntent, ...]:
        # RC-90 (section A.71): only intents some query family plans exist in a
        # plan; asking for another one (operations) is a configuration error.
        if intents is None:
            return tuple(
                intent for intent in DiscoveryIntent
                if intent in planned and (monitored_check_due or intent is not DiscoveryIntent.MONITORED_STANDARDS)
            )
        values = tuple(DiscoveryIntent(intent) for intent in intents)
        if not values:
            raise ValueError("SearchPlanner requires at least one discovery intent")
        if len(values) != len(set(values)):
            raise ValueError("SearchPlanner intents must be unique")
        if any(intent not in planned for intent in values):
            raise ValueError("SearchPlanner intent is not planned by any query family")
        if DiscoveryIntent.MONITORED_STANDARDS in values and not monitored_check_due:
            raise ValueError("the monitored-standards intent runs only in a monthly check")
        return tuple(intent for intent in DiscoveryIntent if intent in values)

    def _concrete_queries(self, market, profile_id: str, intent: DiscoveryIntent, family: QueryFamilyConfig) -> tuple[str, ...]:
        profile = self._registry.profile(profile_id)
        intent_terms: list[str] = []
        for group_name in family.vocabulary_groups[intent.value]:
            intent_terms.extend(profile.intent_vocabulary[intent.value][group_name])
        if not intent_terms:
            raise ValueError("query family resolved no governed vocabulary terms")
        intent_terms = tuple(dict.fromkeys(intent_terms))
        if any("{intent_terms}" in template or "{mode_terms}" in template or "{" not in template for template in family.templates):
            # OR-group family: one request per market, language and intent,
            # written entirely in the profile's own governed vocabulary.
            mode_terms = tuple(dict.fromkeys(profile.intent_vocabulary[intent.value].get(_MODE_GROUP, ())))
            mode_group = _or_group(mode_terms, prefix="intitle:" if family.mode_terms_in_title else "")
            if "{mode_terms}" in "".join(family.templates) and not mode_terms:
                raise ValueError("query family resolved no governed mode terms")
            queries = []
            for template in family.templates:
                def render(modes: tuple[str, ...], chunk: tuple[str, ...]) -> str:
                    try:
                        query = template.format(
                            market=market.display_name,
                            mode_terms=_or_group(modes, prefix="intitle:" if family.mode_terms_in_title else ""),
                            intent_terms=_or_group(chunk),
                        )
                    except (KeyError, IndexError, ValueError) as exc:
                        raise ValueError("query family template has unsupported placeholders") from exc
                    if not query.strip():
                        raise ValueError("query family generated an empty query")
                    return " ".join(query.split())

                if family.query_packing == "words":
                    queries.extend(_word_packed_queries(render, mode_terms, intent_terms, "{intent_terms}" in template))
                else:
                    queries.extend(
                        _packed_queries(
                            render, mode_terms, intent_terms, "{intent_terms}" in template, "{mode_terms}" in template
                        )
                    )
            if len(queries) > self._registry.planning_limits.max_concrete_requests_per_family:
                raise ValueError("query family exceeds bounded concrete request limit")
            if len(queries) != len(set(queries)):
                raise ValueError("query family generated duplicate concrete queries")
            return tuple(queries)
        anchors = family.anchor_terms or ("",)
        combinations = len(family.templates) * len(anchors) * len(intent_terms)
        if combinations > self._registry.planning_limits.max_concrete_requests_per_family:
            raise ValueError("query family exceeds bounded concrete request limit")
        queries: list[str] = []
        for template in family.templates:
            for anchor in anchors:
                for intent_term in intent_terms:
                    try:
                        query = template.format(
                            market=market.display_name,
                            market_id=market.market_id,
                            profile=profile_id,
                            intent=intent.value,
                            intent_label=intent.display_label,
                            anchor=anchor,
                            intent_term=intent_term,
                        )
                    except (KeyError, IndexError, ValueError) as exc:
                        raise ValueError("query family template has unsupported placeholders") from exc
                    if not isinstance(query, str) or not query.strip():
                        raise ValueError("query family generated an empty query")
                    queries.append(query.strip())
        if len(queries) != len(set(queries)):
            raise ValueError("query family generated duplicate concrete queries")
        return tuple(queries)
