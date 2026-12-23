# Weekly-report V2 — Engineering Governance & Architecture Contract

本專案為「捷運技術週報 AI 自動產生系統」V2。

本專案目標為責任單一、可追蹤、可驗證、可重現、易維護。

本檔為完整且具拘束力的 Domain / Architecture Contract。

Root `AGENTS.md` 為精簡每日工程治理入口。

任何 Domain / architecture 修改不得違反本檔。

## A. Governance

1. 禁止挖東牆補西牆。
2. Root cause、authoritative owner、existing contract、minimum correct boundary 優先。
3. Tests passing 不是充分條件。
4. 一個 Domain Decision 只能有一個 authoritative owner。
5. Downstream 不得修改 upstream decision。
6. Reject 後不得 downstream rescue。
7. Test-specific production special case 原則禁止。

任何 bug、regression 或 implementation 偏差，必須先確認 earliest root cause、authoritative owner、existing contract 與 minimum correct modification boundary。不得以 fallback、rescue、backfill、duplicated logic、second source of truth 或 test-specific production special case 掩蓋上游 root cause。

Tests passing 是必要條件，不是完成的充分條件。若修改造成 owner 重複、source of truth 分散、duplicated decision logic、fallback 疊加、architecture complexity 無合理需求或偷偷改變既有正確 contract，即使 tests 全過仍判定 FAIL。不得為了讓 tests 通過而修改正確的 Golden / contract。

一個 Domain Decision 只能有一個 authoritative owner。Downstream consumer 不得重新推導 upstream decision、不得修改 upstream decision、不得在 upstream reject 後重新救回。Owner 名稱可調整，但責任不得重複。

### A.1 RC-3～RC-6 contract revision (2026-10-20, user-approved)

Phase A real-source acceptance showed four contract rules that systematically
rejected legitimate events or stopped the whole formal report. The user
formally approved this revision. It supersedes every conflicting earlier
clause; those clauses below are amended inline.

**RC-3 — `EXACT_TEXT_ALL_OCCURRENCES`.** One mechanical locator
(`src/weekly_report/exact_text.py`) serves Evidence metadata, the Evidence
Semantic Judge, Scope, Category, Taxonomy, Reportability and Validator. A
proposed exact quote or value is valid when it occurs at least once, unchanged,
in the named segment/content. Python records every occurrence (including
overlapping ones) in ascending order and selects none; first, last, nearest,
longest, fuzzy, normalized or cross-source selection remains forbidden. Zero
occurrences remain invalid. Exact occurrence never proves a semantic relation:
Scope endpoint labels must lie inside the relation quotation that establishes
them (same-context rule; RC-8 replaced separate endpoint quotations with
labels), and endpoint provenance records only occurrences inside that context. Metadata is validated per governed field: a
blank value, unknown segment or absent value invalidates only that field;
same-source distinct values for one field are a recorded conflict and that
field is invalidated without choosing a value; malformed response or
observation shapes still invalidate the whole proposal.

**RC-4 — deterministic country/region resolution.** EvidenceService remains
the sole owner of formal factual metadata. It resolves country/region only by
whole-value lookup of validated source values (country, transit-system name,
location) in the versioned declarative reference
`src/weekly_report/geographic_reference.json` (`geo-reference-v1`, ISO
3166-1 codes, curated urban-rail cities and systems), loaded by the pure module
`geographic_reference.py`, which decides nothing. The result is a
`RegionResolution` with basis `SOURCE_STATED` (a source value is a
country/region name), `REFERENCE_MAPPED` (a source city/system name maps to
exactly one region), `NOT_STATED` (no geographic metadata in the source) or
`UNRESOLVED` (invalid, unrecognized, ambiguous or conflicting values). The raw
source value and its spans are retained; names shared by more than one region
are ambiguous and never resolve. Search market, query, publisher, URL/TLD,
discovery title and model knowledge are never used. A transit-system name must
be a specific source-stated name: generic mode words and region or city names
are recorded as unresolved, never stored. Country/region and transit-system
name are no longer formal-run prerequisites; the report displays 「來源未載明」
for `NOT_STATED` and 「未能確認」 for `UNRESOLVED`, which are display strings,
never stored entities.

**RC-5 — event-level failure isolation.** Legal event-level data
insufficiency excludes only that event with a typed, disclosed reason. The only
current such reason is `CONFLICTING_COUNTRY` (event members establish different
regions). Invariant breaches (structural inconsistency, invalid canonical
member/date/source, identity mismatch, broken immutable contracts, cross-event
source mixing) still abort the formal run and are never disguised as data
insufficiency. Excluded events are never restored downstream.

**RC-6 — technical failure is not a content decision.** All MaiAgent tasks
(Writer and the eight Structured Helper tasks) share one transport policy
(`request_maiagent_proposal`): a call that produced no parseable response
because of timeout, connection failure, HTTP 429/500/502/503/504 or an
unparseable outer/inner JSON response is retried at most once with the
identical request, counted, within the run wall-clock budget, with no other
provider or model. HTTP 401/403/404 is a configuration/authentication failure
that stops the run without retry. Another non-200 status is a non-transient
technical failure without retry. A parseable response is never retried,
whatever its content or schema validity. A remaining technical failure is a
`TechnicalGap` execution disposition for that Candidate or EventGroup (stage,
subject, kind, failure class, attempts); it is not an Evidence, Scope,
Category, Taxonomy, Reportability or Validation state. Where an owner contract
has no fail-closed content outcome for an invalid parseable proposal
(Taxonomy, Reportability, Writer, Validator), that proposal-contract violation
is also an event-level `TechnicalGap`. Since RC-9 an invalid parseable Scope
proposal is a Candidate `TechnicalGap` as well, never `OUT_OF_SCOPE`. Evidence
and Category keep their existing fail-closed outcomes for invalid parseable
proposals. Other subjects
continue. A run with any technical gap is `SUCCESS_WITH_TECHNICAL_GAPS` (RunTrace
`EXECUTION_PARTIAL`, CLI exit code 2), never an unrestricted success, and the
formal artifact discloses technical gaps, data exclusions and Validation FAILs.

```text
EXACT_TEXT_RESOLUTION = EXACT_TEXT_ALL_OCCURRENCES
COUNTRY_RESOLUTION_OWNER = EvidenceService
GEOGRAPHIC_REFERENCE_VERSION = geo-reference-v1 (v2 since RC-19, section A.13)
FORMAL_METADATA_FAILURE_GRANULARITY = EVENT (data) / RUN (invariant)
MAIAGENT_MAX_ATTEMPTS = 2 (transient, no parseable response only)
MAIAGENT_HELPER_TIMEOUT_SECONDS = 30
MAIAGENT_WRITER_TIMEOUT_SECONDS = 45
TECHNICAL_GAP = EXECUTION_DISPOSITION (not a Domain state)
```

### A.2 RC-7 Validator-owned Writer segmentation (2026-10-20, user-approved)

Phase A live revalidation showed that asking the `validation_semantic_check`
helper to re-type an exact `writer_quote` partition of every Writer field made
otherwise assessable events technical gaps (dropped punctuation between units,
oversized or truncated responses). The user approved moving segmentation to the
Validator. The Validator deterministically splits each Writer field into
ordered units with stable `unit_id`s (§Q); the helper returns only a per-field
language assessment and a per-unit assessment with Evidence citations. Python
guarantees complete Writer-text coverage by construction and verifies that the
proposal assesses every supplied unit exactly once. A unit is the claim
granularity: it is `SUPPORTED` only when its whole text is supported. The
Validator remains the sole validation owner; no Domain decision moves.

```text
VALIDATION_SEGMENTATION_OWNER = Validator (deterministic Python)
VALIDATION_PROMPT_VERSION = validation-evidence-writer-v2
VALIDATION_SCHEMA_VERSION = validation-semantic-check-proposal-v2
```

### A.3 RC-8 Scope proposal stability (2026-10-20, user-approved)

Phase A live2/live3 used identical Evidence; 8 of 13 Scope decisions flipped.
Most flips were mechanical: the helper's semantic answer was the same, but one
of eight overlapping endpoint quotations was cut differently and failed a
containment or distinctness check. The user approved four changes, specified
in `docs/SCOPE_CONTRACT.md` §6.2 and §9:

* SC-1: action, target and system are short source labels, not quotations.
  The `action_target` quotation must contain the action and target labels, the
  `target_system` quotation must contain the target and system labels, and both
  lie inside the event-focus quotation. The action label differs from the
  target and system labels; the target and system labels may be identical when
  the action affects the eligible system itself. The target-to-system
  quotation may refer to the target by a same-event reference
  (`target_reference`, for example "the five lines"); the reference must occur
  in that quotation, inside the resolved event focus, so no quotation that
  repeats the target label has to be invented.
* SC-2: `noneligible_relation` concerns only the focus action's own target or
  system; other actions in the same document are not recorded there.
* D1: an event taking place on or in a station, platform, train, depot, track
  or other facility that belongs to an eligible system (`action_target`
  `LOCATED_AT`, plus eligible target-to-system membership) is `IN_SCOPE`.
  Proximity is never `LOCATED_AT`. Reportability alone decides its value.
* D2: commuter, suburban, regional or S-Bahn labels neither include nor exclude
  a system. An eligible family requires the source itself to describe the
  system as metro, light rail, tram or urban rapid transit.

ScopeClassifier remains the sole owner; no retry, vote, fallback or keyword
rule is added.

### A.4 RC-9 Sentence-ID citations and disclosed proposal violations (2026-10-21, user-approved)

Live acceptance showed one shared root cause behind Scope mis-rejections and
Validator citation gaps: helpers were asked to re-type source text, and they
dropped, inserted or translated characters ("Hitachi Rail will supply" for
"Hitachi will supply", "下一" for "다음"). The user authorized fixing the
common root cause.

* `src/weekly_report/evidence_sentences.py` deterministically segments
  authoritative Evidence text into ordered sentences `S1`, `S2`, … with exact
  offsets; every non-whitespace character belongs to exactly one sentence.
  It is purely mechanical and decides nothing.
* Scope and Validator helpers receive Evidence only as these sentences and cite
  Evidence only by sentence IDs. A citation is valid when its IDs exist and are
  not repeated; Python derives every coordinate. Labels (Scope) must occur in
  the cited sentences. Evidence, metadata, Category, Taxonomy and
  Reportability keep `EXACT_TEXT_ALL_OCCURRENCES` quotations (superseded for
  Category, Taxonomy and Reportability by RC-16, section A.10); they showed no
  citation failures in Phase A and move only with new evidence.
* A parseable Scope proposal that violates its contract (shape, citation,
  label containment, focus containment, field consistency) raises
  `ScopeProposalViolation` and becomes a disclosed Candidate `TechnicalGap`
  with the violated predicate as failure class. Only a well-formed proposal
  produces `IN_SCOPE` or `OUT_OF_SCOPE`, so a system defect is never reported
  as news that failed the Scope rule. A `PRESENT` noneligible relation needs a
  non-eligible or unknown mode, not specifically `NON_ELIGIBLE`.
* The Validator-directed correction (§Q) is wired in production: the Writer
  receives the unit IDs, assessments and texts that failed, and a technical
  failure during correction is an event-level gap, not a run abort.

```text
EVIDENCE_CITATION = SENTENCE_ID (Scope, Validator)
SCOPE_PROMPT_VERSION = scope-event-target-system-v8 (v9 since RC-20: exact label copies, endpoint sentences cited)
SCOPE_SCHEMA_VERSION = scope-semantic-proposal-v4
VALIDATION_PROMPT_VERSION = validation-evidence-writer-v3
VALIDATION_SCHEMA_VERSION = validation-semantic-check-proposal-v3
WRITER_PROMPT_VERSION = formal-report-writer-v2
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v2 (RC-10, section N)
SCOPE_INVALID_PROPOSAL = TECHNICAL_GAP (not OUT_OF_SCOPE)
```

### A.5 RC-11 Bounded discovery and Google News link resolution (2026-10-21, user-approved)

The first audit showed that a formal run could not produce a report: Google
News RSS items link to `news.google.com` redirect pages that Evidence
correctly rejects, the 449-request plan had no period bound, and non-English
editions received English words ("Japan urban rail 通信"). The user approved
fixing link resolution and search scale together.

* Search window: the formal report period is a `SearchWindow` on every
  `SearchPlanItem` and part of plan identity. The Google News provider adds the
  provider's own `after:`/`before:` operators. The window only scopes
  discovery; Temporal remains the sole owner of date validity.
* Query family `urban_rail_or_groups` (`search-discovery-v4`): one request per
  supported market edition and intent written only in that profile's governed
  vocabulary, `(mode terms OR …) (intent terms OR …)`. Intent terms are packed
  into as few requests as fit the 32-word provider bound. The selected plan
  shrinks from 449 to 207 requests; the legacy one-term-per-request form
  remains supported.
* Each discovery result keeps the provider-declared publisher origin (RSS
  `<source url>`) as discovery metadata only.
* EvidenceService resolves a Google News article link to the publisher URL it
  points to (`google_news_links.py`): an offline decode for older IDs, else
  Google News' own article endpoint. Only a non-Google http(s) publisher URL is
  accepted; when the provider declared a publisher origin, the resolved host
  must belong to it (`PUBLISHER_ORIGIN_MISMATCH` otherwise). The publisher page
  is then fetched and judged as any source; no Google page, title or snippet
  becomes Evidence. Failures are `LINK_RESOLUTION` rejections that record
  whether the cause was transport or an unresolvable link.

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v4
SEARCH_WINDOW = REPORT_PERIOD (discovery scoping only)
GOOGLE_NEWS_LINK_RESOLUTION_OWNER = EvidenceService
```

### A.6 RC-12 Discovery precision (2026-10-21, user-approved)

P1 (`acceptance/phase_a/REPORT.md` §14) measured the v4 plan: link resolution
succeeded for 102/102 samples, but 61% of results lay outside the period
(the provider's date operators are largely ignored) and 6,192 candidates were
produced, many unrelated ("Metro" newspapers, "metro area", municipal
"Città Metropolitana"). The user approved improving precision.

* Publication window: the Google News provider keeps only results whose own
  RSS publication time can fall inside the `SearchWindow` (one day of slack for
  time zones); a missing or unparseable timestamp is kept. This scopes
  discovery like the date operators do and never decides date validity.
* `urban_rail_or_groups` requires a governed mode term in the article title
  (`mode_terms_in_title`) and uses only the specific intent groups:
  technology/new-material terms, accident/technical-failure terms,
  opening/service terms, and award/tender terms. Broad policy, dispute, fare,
  disruption and generic method words are no longer discovery terms.
* `rail_trade_press` adds two requests on the UK English edition for the
  technology intent, restricted to specialist rail media. The query is
  deliberately broad: it carries the governed mode terms and the `site:` list
  and no intent vocabulary, so one specialist-media query reaches technology,
  procurement and opening news alike (user decision, 2026-11-19; an earlier
  wording here said the query carried the new-technology priority, which the
  template never did). A query family may now be limited to configured
  `market_ids` and `intents`.
* The selected plan is 122 requests (v4: 207; v3: 449).

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v5
DISCOVERY_PUBLICATION_WINDOW = PROVIDER_TIMESTAMP ±1 DAY (missing kept)
```

### A.7 RC-13 Principal-document detection on real news pages (2026-10-21, user-approved)

P1b showed that 46 of 80 relevant sampled articles were rejected by the
structural principal-document rules, mainly on Korean news CMS pages and AMP
pages. Three real pages confirmed the causes: `<article>` used for bylines,
share bars and related-headline widgets (with inline `<style>` text), header
blocks treated as competing units, and AMP canonicals. The fixes are
specified in `docs/EVIDENCE_STRUCTURAL_DOCUMENT.md` §6, §8, §9 and §19 and use
only structural and standards-based facts: no length, position, class-name or
phrase rule is introduced. Re-assessing the 18 archived Phase A pages changed
no principal status; only related links, tag links and share buttons left the
bodies.

```text
EVIDENCE_STRUCTURAL_REVISION = RC-13
```

### A.8 RC-14 Unambiguous English discovery terms (2026-10-21, user-approved)

P1c showed that bare English "metro" and "subway" match newspapers named
Metro, "metro area" stories, companies, sports conferences and restaurants,
and that Google's title operator also matches the publisher name appended to
RSS titles. The governed English discovery mode terms are therefore phrases
(`metro line`, `metro station`, `subway line`/`subway station`,
`metro system`) plus unambiguous single words (`tram`, `streetcar`, `LRT`,
`MRT`, `monorail`); see `docs/SEARCH_LANGUAGE_PROFILES.md`. Discovery terms
never decide Scope.

Cross-language duplicates of one story (for example one aggregator's Korean,
Japanese and French copies) remain separate Candidates until Event Identity,
the single dedup owner; P1c showed they are rejected structurally before any
MaiAgent call, so no pre-Evidence dedup stage is added.

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v6
```

### A.9 RC-15 Cross-source event grouping proposal (2026-10-21, user-approved)

The P2 production run formed 59 Events from 59 date-valid records: the
production EventIdentity had no semantic path, and exact equality of identity
facts cannot hold across publishers or languages. About 16 records duplicated
another Event (for example seven reports of one depot relocation), and every
duplicate repeated the Category, Taxonomy, Reportability, Writer and Validator
calls.

* EventIdentity remains the single owner of Candidate-to-Candidate Event
  Equivalence. A proposal-only Structured Helper task,
  `event_identity_semantic_proposal`, receives in one request the eligible
  records of the run: a short Python-assigned `record_id` (R1, R2, …; the
  helper never copies a candidate ID), the leading sentences of the
  authoritative Evidence (at most 6 sentences and 900 characters, RC-9
  sentence IDs) and the identity-only projection of `EventIdentityFacts`
  (§K). Titles, URLs, publishers, country, `transit_system_name` and
  `metadata_support` are never sent.
* The helper returns only proposed same-event groups of two or more members.
  Each member cites sentence IDs for `subject` (the system, asset or project),
  `occurrence` (what happened) and `lifecycle` (the step reached). Same event
  means one real-world occurrence at one time; other lifecycle steps,
  statements, meetings or incidents concerning the same project are different
  events. (Section A.33, user decision: a different announcer of the same
  occurrence does not make a different event; a statement is different only
  when it is itself the news; the Evidence decides.)
* Python validates the proposal. The response is invalid when its shape is
  wrong or a member names no supplied `record_id` (RC-21, section A.15: a
  record may be named in several groups; a record repeated inside one group
  invalidates that group). A group is invalid when a member citation does not resolve. (RC-42,
  section A.30: both defects now reject only the member concerned; the group's
  other members stand.) A group
  with fewer than two members proposes no merge and is only recorded as a
  diagnostic. A valid group contributes SAME_EVENT relations
  between its members (RC-22 and RC-23, sections A.16 and A.17: pairs across
  established regions are dropped and each remaining pair must be confirmed), as the former pairwise advisor's SAME_EVENT did; the
  existing complete-link grouping then forms the Events, and canonical-member
  and Event ID rules are unchanged.
  Pairs not proposed together stay UNCERTAIN (not merged). The helper never
  proposes DISTINCT_EVENT. (Section A.36: the pair order, the exact-source
  focus condition and the R3-R5 definition of the same occurrence.)
* (Superseded by RC-18, section A.12: payload is the only bound and leads
  shrink before a split.) One request covers at most 60 records and 66,000
  characters of record payload (sized so that the record limit binds first). Larger inputs are split into consecutive batches ordered by
  discovery publication time and `candidate_id`; pairs across batches stay
  UNCERTAIN.
* An invalid response, a transport failure after the shared retry (RC-6) or an
  invalid group is a disclosed `EventIdentity` TechnicalGap. Its records are
  not excluded: they continue as unmerged Events, and the report discloses
  that duplicate events may remain. HTTP 401/403/404 still stops the run.
* The pairwise semantic-advisor interface (left/right bodies, numeric offset
  spans) is removed; the deterministic exact-fact and exact-source paths are
  unchanged and take precedence.

```text
EVENT_IDENTITY_TASK = event_identity_semantic_proposal
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v1
EVENT_IDENTITY_SCHEMA_VERSION = event-identity-semantic-proposal-v1
EVENT_IDENTITY_CITATION = SENTENCE_ID
EVENT_IDENTITY_BATCH_LIMIT = 60 records / 66,000 characters
```

### A.10 RC-16 Source references and sentence IDs for event-level helpers (2026-10-22, user-approved)

The first complete Search-to-report run lost the week's most reported event
(twelve merged sources) at Category because the helper re-typed a quotation
from long Korean text, and another event because it mistyped a 69-character
candidate ID. These are the root causes RC-9 removed for Scope and Validator
and RC-15 removed for Event Identity. Category also mapped the invalid
proposal to the domain state `CATEGORY_UNRESOLVED`, so the loss was not
disclosed as a technical gap.

* Category, Taxonomy and Reportability requests present each EventGroup
  member as a Python-assigned `source_ref` (`M1`, `M2`, … in the owner's
  member order) with its authoritative content segmented into RC-9 sentences.
  Candidate IDs are not sent; the owner maps references back.
* Citations are `source_ref` plus `sentence_ids` of that source. A citation is
  valid when the reference names a supplied member and its IDs exist and are
  not repeated; Python derives one `[start, end)` span per cited sentence.
  Population fields use references too: Taxonomy insufficient provenance names
  `member_source_refs`, Reportability names `examined_source_refs`, and
  Category unresolved claims are attributed by reference.
* This supersedes the exact-quote and `candidate_id` citation clauses of
  sections L, M and N and the RC-9 note that these owners keep quotations.
  Every other rule of those sections (states, reasons, value paths,
  population checks, failure semantics) is unchanged.
* A Category proposal that violates its contract is a
  `ProposalContractViolation`: the EventGroup becomes a disclosed Category
  `TechnicalGap` (RC-6), never `CATEGORY_UNRESOLVED`. Domain unresolved
  reasons proposed with valid citations remain `CATEGORY_UNRESOLVED`.

```text
EVENT_HELPER_CITATION = SOURCE_REF + SENTENCE_ID (Category, Taxonomy, Reportability)
CATEGORY_SCHEMA_VERSION = category-proposal-v5
CATEGORY_PROMPT_VERSION = category-principal-action-v6
TAXONOMY_SCHEMA_VERSION = taxonomy-semantic-proposal-v2
TAXONOMY_PROMPT_VERSION = taxonomy-principal-body-v3
REPORTABILITY_SCHEMA_VERSION = reportability-semantic-proposal-v2
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v3
CATEGORY_INVALID_PROPOSAL = TECHNICAL_GAP (not CATEGORY_UNRESOLVED)
```

### A.11 RC-17 Scope endpoints anchored in the relation, bounded by the event focus (2026-10-22)

In the first complete run, 40 of 142 Scope proposals were disclosed technical
gaps. Offline replay of the recorded proposals showed one dominant cause: the
helper identified the right relation but cited a single sentence while its two
endpoints sit in adjacent sentences of the same Candidate event (the station in
one sentence, the system in the next). 18 of the 24 containment violations had
both endpoints inside the helper's own resolved event focus.

* When the event focus is `RESOLVED`, a relation's cited sentences must contain
  at least one of its endpoints (action or target; target reference or
  system), and every endpoint label must occur inside the event-focus range
  (from its first to its last cited sentence). Relation citations must still
  lie inside that range (`EVENT_FOCUS_CONTAINMENT`, checked first), so no
  endpoint is borrowed from another event in the same document.
* Without a resolved focus the RC-8 rule is unchanged: both endpoints lie
  inside the relation's own cited sentences.
* Labels remain exact source-surface text; a label absent from the content is
  still `ENDPOINT_LABEL`. The page headline is not citable Evidence.
* Endpoint provenance records the label inside the focus range.
* RC-75 (section A.56) lets the `target_system` relation, and only it, cite
  sentences outside the focus under two conditions; the rest of this rule stands.

```text
SCOPE_ENDPOINT_CONTEXT = RELATION_ANCHOR + EVENT_FOCUS_RANGE (resolved focus)
```

### A.12 RC-18 One Event Identity request per run (2026-10-22)

With RC-17, 65 records of one week reached Event Identity. RC-15's
60-record cap split them into 60 + 5 although their payload (56,175
characters) was well inside the 66,000-character bound, and duplicates in
different batches can never be merged: most of the five late records were
further reports of events in the first batch. The record count was never what
the helper is sensitive to; the request payload is.

* The record cap is removed. The only bound is the record payload
  (66,000 characters; the live-tested 59-record request was 86,806 bytes and
  the 65-record request of the same week is 86,691 bytes).
* When a run exceeds the bound, every record's lead excerpt is shortened
  deterministically and uniformly (6 sentences / 900 characters, then 4/600,
  3/450, 2/300) before any split.
* Only when even the shortest leads do not fit is the run split into
  consecutive batches ordered by discovery publication time; the split is
  recorded as an Event Identity `PROPOSAL_BATCH_SPLIT` diagnostic naming the
  records outside the first batch.
* Everything else in RC-15 is unchanged.
* (RC-44, section A.32: each batch is nominated twice, the second time in
  reverse record order.)

```text
EVENT_IDENTITY_BATCH_LIMIT = 66,000 characters of record payload (no record cap)
EVENT_IDENTITY_LEAD_TIERS = 6/900, 4/600, 3/450, 2/300
```

### A.13 RC-19 Region resolution of compound source names (2026-10-22)

Half of the first report's events showed 「未能確認」 for country/region. The
source values named a line or operator that contains a curated city or system
(`名古屋市交通局`, `桃園捷運綠線`, `Línea 2 del Metro de Lima y Callao`,
`Gwangju Metro Line 2`), and RC-4 looked up only whole values.

* A value with no whole-value match resolves through the curated names it
  contains when all of them agree on one region (`REFERENCE_MAPPED`, or
  `SOURCE_STATED` when the contained name is a region name). Ambiguous names
  never count; Latin-script names match on word boundaries; names of two
  regions make the value ambiguous. The resolution still records the full
  source value; Search market, publisher, URL and model knowledge are still
  never used.
* `geo-reference-v2` adds curated names: `Swiss`; `TCL`, `SYTRAL`;
  Japanese and Korean names for Vietnam, the Philippines, Hanoi, Ho Chi Minh
  City and Manila; Yangsan and Gimpo.
* On the week's 142 READY records, unrecognized values fall from 57 to 19 and
  reference-mapped regions rise from 24 to 61 (offline replay). Fields left
  unresolved by conflicting metadata values (`INVALID_FIELD`, 36) are
  unchanged.

```text
GEOGRAPHIC_REFERENCE_VERSION = geo-reference-v2
REGION_LOOKUP = WHOLE_VALUE, then CONTAINED_CURATED_NAMES (single region)
```

### A.14 RC-20 Candidate event focus, naming and selection quality (2026-10-22)

The first complete reports merged and wrote the wrong event when one article
reported two occurrences (Gwangju: a train delivery and the mayor's delay
warning), mixed Korean letters with Chinese characters (`경남道長`,
`울산市議會`), left many systems unresolved, and kept a few low-value items.

* **Candidate event focus.** Scope's validated `candidate_event_focus` (the
  sentences of the Candidate's own event) is the excerpt each record presents
  to Event Identity, bounded by the RC-18 tiers; a record without a recorded
  focus presents its document lead. Event Identity therefore compares Candidate
  events rather than every occurrence an article mentions. The Writer receives
  the canonical member's focus sentences as `event_focus` and writes about that
  event only, using the rest of the evidence for details of the same event.
* **Names and language.** The Writer uses the established Traditional Chinese
  name of a Korean or Japanese place or organization when one exists and
  otherwise keeps the complete original name; it never mixes scripts inside a
  name. The Validator fails, without a helper call, any prose word in which
  Korean letters and Chinese characters are fused; the one Validator-directed
  correction receives the offending words.
* **Metadata.** Evidence metadata extraction reports at most one value per
  field, for the document's principal reported event, not every system or
  place it mentions.
* **System display (amends section K).** When merged members state different
  supported transit-system names, the formal report shows the canonical
  member's own supported value, the one matching the cited source, and keeps
  the disagreement as a `CONFLICTING_OPTIONAL_TRANSIT_SYSTEM` diagnostic.
  Location conflicts are still omitted. Country is unchanged (RC-4/RC-5).
* **Reportability classes (extends section N).** Awards, rankings, media
  praise, anniversaries and marketing collaborations; visits, inspections,
  interviews, council questions and official statements without a concrete
  decision, schedule change, test result, approval or safety measure; and minor
  road-traffic collisions with a tram or light-rail vehicle without injuries,
  derailment, significant damage, substantial suspension or a rail safety
  measure are NOT_REPORTABLE. These are general classes, not event rules.

```text
WRITER_PROMPT_VERSION = formal-report-writer-v4
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v4
EVIDENCE_METADATA_PROMPT_VERSION = evidence-metadata-principal-body-v3
EVENT_IDENTITY_EXCERPT = SCOPE_CANDIDATE_EVENT_FOCUS (document lead without one; RC-51 context reverted, section A.37)
```

### A.15 RC-21 Overlapping Event Identity groups (2026-10-22)

The first integrated RC-20 run merged nothing: the helper proposed 17 groups
for 72 records and named three records in two groups each (it split one
cluster into two groups sharing a member, for example twelve reports of one
depot relocation plus a thirteenth report linked through one of them). Under
section A.9 one such overlap invalidated the whole response, discarding the
other valid groups.

* (Amends section A.9.) A record named in more than one group is not a
  violation. Each valid group only proposes SAME_EVENT relations between its
  own members; the existing complete-link grouping merges a record only with
  records it was proposed together with, so an overlap never merges records
  that were not proposed together. A record that is linked to members of two
  groups joins at most one, and the unresolved alternative stays visible as an
  `INSUFFICIENT_IDENTITY` diagnostic.
* A record named twice inside one group invalidates that group
  (`DUPLICATE_MEMBERSHIP`, a disclosed `EventIdentity` TechnicalGap); other
  groups stand. (RC-42, section A.30: only the repeated record is rejected; the
  group's other members stand.) A wrong shape or an unknown `record_id` still invalidates the
  whole response.
* The prompt asks for every record of one event in a single group and states
  that occurrences in different cities, countries or systems are different
  events.

```text
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v2
EVENT_IDENTITY_OVERLAP = PAIRWISE_RELATIONS (complete-link decides)
```

### A.16 RC-22 Proposed pairs across established regions (2026-10-22)

With prompt v2 the helper still grouped occurrences of the same kind in
different places (a Daegu fire drill with a Nagoya derailment drill; a New
Taipei power fault with a Ho Chi Minh City outage). Such an Event then failed
report assembly as `CONFLICTING_COUNTRY` (RC-5) and every member was lost.

* One real-world occurrence happens in one country/region. When
  EvidenceService established a region for both records of a proposed pair
  (`SOURCE_STATED` or `REFERENCE_MAPPED`) and the regions differ, EventIdentity
  does not record that pair as SAME_EVENT; it records a
  `PROPOSAL_REGION_CONFLICT` diagnostic. Other pairs of the group stand, so
  complete-link grouping still merges the members that share a region.
* A pair with an unestablished region on either side is unaffected. The check
  reads EvidenceService's resolution and never changes it; RC-5 still governs
  any Event whose members' regions conflict.
* (Section A.36, R1 and R2: the region conflict is recorded as
  DISTINCT_EVENT for every pair, with the diagnostic `DISTINCT_REGION`, and it
  precedes the exact-source and exact-fact paths.)

```text
EVENT_IDENTITY_REGION_CHECK = PAIR_LEVEL (established regions only)
```

### A.17 RC-23 Confirmation of each proposed group (2026-10-22, user-approved)

At the scale of one week (72 records in one request) the batch proposal
grouped occurrences of the same kind rather than the same occurrence: 4 of 15
proposed groups were wrong (for example an Oslo tram-taxi collision with an
assault on a Zaragoza tram driver; a Daejeon tram delay with a Gwangju council
session). RC-22 catches only pairs in different established regions. The user
chose a confirmation call per proposed group.

* After the batch proposal is validated (RC-21, RC-22), EventIdentity runs the
  same `event_identity_semantic_proposal` task once more for each proposed
  group that still has a pair: one request whose records are only that
  group's members (renumbered R1, R2, …, the same Scope-focus excerpts and
  identity-only facts), with the same instructions, schema and validator. Its
  `batch_id` is `<batch>:group-<n>:confirmation`.
* A pair is SAME_EVENT only when the batch proposed it, it passed the RC-22
  region check and the confirmation proposes it again. The confirmation can
  only remove pairs; it never adds one. An unconfirmed pair stays apart with a
  `PROPOSAL_NOT_CONFIRMED` diagnostic.
* A confirmation that fails after the shared retry (RC-6) or whose response is
  invalid confirms nothing and is a disclosed `EventIdentity` TechnicalGap; an
  invalid group inside it is a gap for that group only (RC-42, section A.30:
  an invalid member is a gap for that member only). HTTP 401/403/404 still
  stops the run.
* Cost: one call per proposed group with a pair (about 15 a week).

```text
EVENT_IDENTITY_CONFIRMATION = PER_PROPOSED_GROUP (same task, schema, prompt)
EVENT_IDENTITY_SAME_EVENT = BATCH_PROPOSED AND REGION_COMPATIBLE AND CONFIRMED
(RC-44, section A.32: proposed by either of two nominations)
```

### A.18 RC-24 Validator citations and headline format (2026-10-22)

The RC-23 live run lost six reportable events (a Tokyo Hibiya Line overrun
affecting 34,000 riders, an Oslo tram collision with six injured, a 24-hour
closure of every Lisbon metro station and three others) to Validator
`INVALID_CITATION` technical gaps. Five replies assessed the Taipei-insight
unit as `ANALYSIS` without citing its premise, which section N requires but the
helper instruction never stated; one reply mistyped the 64-character
candidate ID. Four headlines also carried decorations such as
`🔹 [營運政策]` or `重大事故｜`, which the PDF cannot render and the Validator
did not check.

* **Source references (extends RC-16 to the Validator).** The
  `validation_semantic_check` request presents each Evidence source as a
  Python-assigned `source_ref` (`M1`, `M2`, ... in source order) with its RC-9
  sentences; a citation is `{source_ref, sentence_ids}`. The helper never
  copies a candidate ID. An unknown `source_ref` or sentence ID is still an
  `INVALID_CITATION` technical gap.
* **Cited premises.** The helper instruction states that every `SUPPORTED` or
  `ANALYSIS` unit cites at least one Evidence sentence (for `ANALYSIS`, the
  sentences of its factual premise) and that a unit whose premise cannot be
  cited is `UNSUPPORTED`. Python's rule is unchanged: a `SUPPORTED` or
  `ANALYSIS` unit without citations is an invalid proposal.
* **Headline format (Writer and Validator).** A headline is one plain-text line
  naming the event; Python assembles the sections. The Writer instruction
  forbids emoji, symbols and category, section or label prefixes, and forbids
  mentioning the request or its inputs (for example `候選資料`). The Validator
  deterministically fails, without a helper call, a headline containing an
  emoji/pictograph or beginning with a bracketed label (`【…】`, `[…]`) or a
  bar-separated label (`…｜`); the one Validator-directed correction receives
  the offending prefix. The Validator never rewrites the text.

```text
VALIDATION_PROMPT_VERSION = validation-evidence-writer-v4
VALIDATION_SCHEMA_VERSION = validation-semantic-check-proposal-v4
VALIDATION_CITATION = SOURCE_REF + SENTENCE_ID
WRITER_PROMPT_VERSION = formal-report-writer-v5
```

### A.19 RC-25 Explicit confirmation answers; statements and features (2026-10-22)

After RC-23 the report listed one Ulsan depot relocation three times and three
Daejeon tram items. The Evidence shows two different causes.

* **Ulsan (Event Identity).** The confirmation of the 13-record group returned
  11 records together, returned one record (the 14 October report of the
  city's internal decision and the mayor's instructions, an earlier
  occurrence) as its own group, and left out one 19 October press-conference
  report entirely. Under RC-23 the helper is told to leave separated records
  out, so an omission could not be told apart from a rejection; every correct
  rejection in that run (Oslo/Zaragoza, Daejeon/Gwangju, Daegu/Nagoya) was an
  omission.
* **Daejeon (Reportability, not Event Identity).** The three records are three
  occurrences: a 15 October report revealing the contract dates, a 19 October
  civic-group statement and a 20 October background feature. Event Identity
  correctly keeps them apart.

Rules:

* (Amends section A.17.) A confirmation request carries
  `confirmation = true`. The helper must return every supplied record exactly
  once: the records that report the same occurrence together, and every other
  record as its own single-record group (answer shape clarified by RC-35,
  section A.27: one group per occurrence). A single-record group is an explicit
  separation. A record the confirmation leaves out is undecided: its pairs are
  not confirmed (no merge), and the confirmation is a disclosed
  `CONFIRMATION_INCOMPLETE` `EventIdentity` TechnicalGap, so a possible
  duplicate is never silent. Python never treats an omission as agreement.
* (Extends section N.) Statements, criticism or demands by politicians, civic
  groups or commentators join the RC-20 class of statements without a concrete
  decision, schedule change, test result, approval or safety measure; feature,
  background, explainer or opinion articles that recount a project's history
  or controversy without a new occurrence of their own are NOT_REPORTABLE.
  These are general classes, not event rules.
* Offline check: with the recorded replies of the same week the new rules give
  the same 51 Events (no new merge, every confirmed merge kept) and disclose
  the six confirmations that rejected by omission.

```text
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v3
EVENT_IDENTITY_CONFIRMATION_ANSWER = EVERY_RECORD_PLACED (omission = undecided, disclosed)
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v5
```

### A.20 RC-26 Reporting period and automated delivery (2026-10-22)

The assembled report never said which week it covered, the email subject was
a machine identifier, and the only guard against a second email was an
in-memory set: an automation run started again for the same week builds a new
artifact in a new process and would have emailed again. A failed send also
left the CLI exit code green.

* **Period (amends section R).** Report Service receives the validated
  reporting period from the application, records it on the
  `FinalReportArtifact` (`period_start`, `period_end`, part of the artifact
  identity) and renders `報告期間：YYYY-MM-DD～YYYY-MM-DD` under the title. The
  zero-event text is unchanged.
* **Subject.** `捷運技術週報｜<period>｜<n> 則`; the report and artifact
  identities travel in `X-Weekly-Report-Id` and `X-Weekly-Report-Artifact`
  headers. The body is the assembled content and the PDF is attached, as
  before. (Amended by section A.25: the body is a linked-headline index.)
* **Durable delivery record.** (Replaced by section A.39, RC-55: the
  per-recipient handoff ledger in a private repository.) When
  `DELIVERY_LEDGER_PATH` is configured, the
  sole `DeliveryService` reads a JSON record of earlier successful sends and
  returns `DUPLICATE` without sending when either the artifact identity key or
  the reporting-period-plus-recipient key is present. It records both keys,
  hashed (no recipient address is stored), only after a successful send. A
  malformed record stops a live composition as a configuration failure.
* **Exit code.** A `FAILED` delivery makes the CLI exit non-zero. (Local output
  failures and exceptions: section A.77.)
* **Automation (GitHub Actions).** A weekly schedule (Mondays 01:00 UTC, the
  preceding Monday-Sunday; amended by section A.40 to Mondays 06:30
  Asia/Taipei and the Asia/Taipei week, and on 2026-12-07 by section A.72 to
  Mondays 01:17 Asia/Taipei) runs only when the repository variable
  `WEEKLY_REPORT_SCHEDULE` is `enabled`. Email is sent only on an explicit
  opt-in: the dispatch input `send_email`, or the repository variable
  `LIVE_EMAIL_SEND=1` for scheduled runs; otherwise `LIVE_EMAIL_SEND=0`. The
  delivery record persists between runs through the Actions cache (replaced by
  section A.39), production
  runs never overlap (`concurrency` on the `production` and `recall-test` jobs, section A.54), and workflow inputs reach the shell only
  through environment variables.

```text
REPORT_PERIOD_ON_ARTIFACT = YES
DELIVERY_DUPLICATE_GUARD = ARTIFACT_KEY OR PERIOD_PLUS_RECIPIENT_KEY (durable, hashed) (replaced by section A.39)
EMAIL_OPT_IN = DISPATCH send_email OR vars.LIVE_EMAIL_SEND == '1' (schedule)
SCHEDULE_OPT_IN = vars.WEEKLY_REPORT_SCHEDULE == 'enabled'
```

### A.21 RC-27 Formal report review: scope, Reportability, insight, places (2026-10-28, user-directed)

The user reviewed the 37-event PDF of 2026-10-14..20. Findings against the
Evidence and the journal:

* **Domestic news (product requirement, amends sections E and F).** The scope
  is domestic (Taiwan) plus international urban rail news. Search excluded
  Taiwan (`INTERNATIONAL_EXCLUDING_TAIWAN`); Scope, Category and Reportability
  never did. Taiwan is now a configured selected and global market (`zh`
  profile, Google News `zh-TW`/`TW:zh-Hant`, search-discovery-v7). Taiwan events
  pass the same Scope, Category and Reportability rules as any other.
* **Reportability classes are applied by Python (extends section N).** The
  helper kept a design award ("for the procurement strategy"), an official
  inspection ride and a background feature although the low-value classes
  name them. The proposal now carries `principal_occurrence`, the most
  substantive occurrence the Evidence reports, from a closed list. Python
  Reportability maps `AWARD_OR_RANKING`, `VISIT_INSPECTION_OR_STATEMENT` and
  `FEATURE_OR_BACKGROUND` to NOT_REPORTABLE (`LOW_REPORTABILITY_VALUE`)
  whatever state the helper proposes, and records the class in the
  provenance rationale. A decision, contract, test, delivery, opening,
  incident or construction step outranks a visit, statement, award or feature
  about it.
* **Taipei insight validation (corrects RC-24).** RC-24's instruction "a unit
  whose premise you cannot cite is UNSUPPORTED" made the helper reject pure
  recommendation units whose premise is stated in the previous unit; three
  valid events failed (Santiago Line 9, Wanda line, Lisbon). A taipei_insight
  unit that only recommends or draws an implication, adding no fact, is
  ANALYSIS citing the event's sentences; UNSUPPORTED is only for a unit stating
  an unsupported fact. Section N is unchanged.
* **Taipei insight quality (Writer).** Implications must be tied to the
  event's concrete equipment, method, figures or contract terms, not generic
  advice; for an event in Taiwan the Writer never asserts the Taipei Metro
  authority's own role, plans or project status unless the Evidence states it.
* **Places (geo-reference-v3).** Korean and Japanese country names for all
  regions and German city adjectives (Zürcher, Münchner, ...) were added; short
  names that are ordinary words (Korean 인도, 이란; Japanese タイ, チリ) are
  excluded because CJK names also match inside longer values. On the week's
  143 READY records, unresolved regions 15 -> 12 and no record changed region.
* **Duplicates.** The Wirye councillor meeting (two articles) stayed split
  because the confirmation answered with an empty list against RC-25; the
  confirmation instruction now states that an empty list is never a valid
  answer (event-identity-grouping-v4). The two Ulsan items are different
  occurrences (the 14 October internal decision and mayor's instructions; the
  19 October press conference) and stay separate.
* **Reviewed and correct.** E&M labels of the Busan strike (rolling-stock heavy
  maintenance and platform-screen-door inspection crews) and the Brno tender
  (electronic ticketing required on the trams) cite the Evidence.
* **Live acceptance findings (2026-10-28).**
  * Scope left every system named 「…捷運」 at `eligible_mode_family =
    UNKNOWN` (Keelung MRT budget and E&M turnkey award, Taoyuan Green Line
    stations). The Scope instruction names mode words in other languages
    (捷運 = MRT; 地鐵/地下鉄/지하철 = METRO or SUBWAY; 도시철도 = URBAN_RAIL;
    輕軌/경전철 = LIGHT_RAIL; 路面電車/트램 = TRAM) and states that 台鐵, 高鐵 and
    JR intercity lines are not urban rail (scope-event-target-system-v10).
  * The principal occurrence is what the evidence reports as new; background
    facts (an earlier opening, delivery, contract or test) are not it, so an
    award story stays `AWARD_OR_RANKING` and an official's ride on a test train
    stays `VISIT_INSPECTION_OR_STATEMENT` (reportability-principal-body-v7).
  * **Duplicated platform content (amends RC-6 parseability).** MaiAgent
    sometimes returns `content` as the complete answer, a stray
    `,"status":"complete"}` fragment and the identical answer again; four
    events were lost to it in one pass. The transport parser accepts exactly
    that shape: a non-empty complete JSON object at the start and an equal
    complete object at the end. Different, partial or empty objects remain
    unparseable (retry once, then a disclosed gap).

```text
SEARCH_GEOGRAPHY = DOMESTIC_AND_INTERNATIONAL (search-discovery-v7)
SCOPE_PROMPT_VERSION = scope-event-target-system-v10
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v7
MAIAGENT_CONTENT_PARSE = SINGLE_JSON_OBJECT OR IDENTICAL_REPEATED_OBJECT
REPORTABILITY_SCHEMA_VERSION = reportability-semantic-proposal-v3
REPORTABILITY_LOW_VALUE_OCCURRENCES = AWARD_OR_RANKING, VISIT_INSPECTION_OR_STATEMENT, FEATURE_OR_BACKGROUND
VALIDATION_PROMPT_VERSION = validation-evidence-writer-v5
WRITER_PROMPT_VERSION = formal-report-writer-v6
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v4
GEOGRAPHIC_REFERENCE_VERSION = geo-reference-v3
```

### A.22 RC-28 Formal region eligibility (2026-10-28, user-locked product rule)

GitHub Actions run 40623936647 (2026-10-21..27) published 32 events, nine of
them established in regions outside the approved list (Ukraine, mainland
China, Thailand, India, Bangladesh, Vietnam, Peru). Search queries only the
approved markets' Google News editions, but an edition reports news from
anywhere; EvidenceService resolved each event's region (RC-4) for display
only, and no owner compared it with the approved list.

* **Rule (locked by the user).** A formal report covers only events located
  in the designated regions: the regions of the approved selected markets of
  the Search configuration (20, including Taiwan; 27 since RC-76, section
  A.57). This is a formal
  eligibility rule, not a Search priority, and it is the same in `selected`
  and `global` mode and for every entry point (CLI, GitHub Actions,
  Streamlit), which share one production composition.
* **Source of truth.** Every configured market carries its ISO 3166-1 alpha-2
  `region_id` (the code the geographic reference uses);
  `RegionRegistry.formal_region_ids` is the set of the selected markets'
  regions. No other list exists.
* **Owner and evidence.** ReportService decides it in the formal metadata
  projection, from the event's region as EvidenceService resolved it for its
  members (RC-4, section K): agreeing established regions give the event's
  region; members established in different regions remain
  `CONFLICTING_COUNTRY` (RC-5). Search market, query, edition, publisher,
  URL, domain and model knowledge are never used.
* **Outcomes.** Established and designated: eligible. Established and not
  designated: excluded as `NON_DESIGNATED_REGION` (out of formal scope;
  recorded in the run summary and trace, not as a report disclosure). No
  member establishes a region (`UNRESOLVED` or `NOT_STATED`): excluded as
  `REGION_NOT_ESTABLISHED` and disclosed in the report, because eligibility
  cannot be confirmed; the event is never presented as located elsewhere.
  These are event-level exclusions like RC-5; they never abort the run and
  never restore an event.
* **Amends RC-4 and section R.** In a formal report the country/region of
  every published event is now established; 「未能確認」 and 「來源未載明」 no
  longer appear for country. The transit-system name stays optional.
* The projection runs before the Writer, so excluded events cost no Writer or
  Validator call.
* **Recognition (EvidenceService and the geographic reference; the rule is
  unchanged).** Of the seven events of run 40623936647 whose region was not
  established, six sources state the city in their principal text and one
  (a Korean government plan) names no country or city, so it stays
  unconfirmed. Two root causes: (1) the metadata instruction asked for "the
  place where it happens", so extraction returned a square, station or avenue;
  it now asks for the city, municipality or metropolitan area as the source
  writes it, a street or venue only when no city is named
  (evidence-metadata-principal-body-v4); (2) the reference listed designated
  cities mostly in their local Latin names; geo-reference-v4 adds their
  Korean, Japanese and Traditional Chinese names and missing urban-rail cities
  of designated regions, leaving out names that are ordinary words. Country is
  still never inferred from a city by the model, a publisher or a Search
  market; only a stated value that the reference maps establishes it.

```text
FORMAL_REGION_ELIGIBILITY = ESTABLISHED_REGION IN RegionRegistry.formal_region_ids
FORMAL_REGION_OWNER = ReportService (formal metadata projection)
NON_DESIGNATED_REGION = EVENT_LEVEL_EXCLUSION (not disclosed in prose)
REGION_NOT_ESTABLISHED = EVENT_LEVEL_EXCLUSION (disclosed)
```

RC-59 (section A.43): the only exception is an event whose
`ReportabilityResult.monitored_standard` is set (a reported formal lifecycle
change of a monitored standard), because a standard has no event location.
Every other event is unchanged.

### A.23 RC-29 Numeric grounding (2026-10-28)

Run 40623936647 published an L&T order for Dhaka Metro Line 1 as
「5,000億至1兆印度盧比」; the source states "₹5,000 crore to ₹10,000 crore"
(500億～1,000億), a tenfold error. Earliest cause: the Writer instruction asked
for numbers "in Traditional Chinese report style" without exact conversion
factors, so the Writer rescaled the magnitude word (1 crore = 千萬, not 億). The
Validator passed it because grounding of quantities rested only on the
semantic helper's judgement of a unit; Python checked citation structure, not
the number. Any amount, magnitude, percentage, distance, area or weight
carries the same risk.

* **Writer (instruction only).** Numbers are kept exactly as stated: the number
  and its magnitude word as the source gives them, or converted only with
  exact factors (thousand = 千, million = 百萬, billion = 十億, trillion = 兆,
  lakh = 十萬, crore = 千萬, 만/万 = 萬, 억 = 億, 조 = 兆). When unsure, the
  source's own number and unit are kept. The Writer never adds a conversion,
  unit conversion or total the source does not state, and names a currency
  only as specifically as the source names it: a sign or word shared by
  several currencies ($, ¥, Rs, 元, dollars, kroner) stays as written
  (formal-report-writer-v8). RC-66 (formal-report-writer-v9, v10): the same shared
  word in another language (달러, ドル, dólares) is written with its sign
  ($19億), because it cannot stay as written in Traditional Chinese prose
  (Korean letters would be fused script). 美元 is written only when the source
  says US dollars. The Validator reads 미국 달러 and 미 달러 as US dollars, as it
  already read 米ドル and 美元. v10 (RC-20 names, applied): a kept Korean name
  is set off with 「」, because without spaces it is a fused word under the
  Validator's existing rule (與「애나」簽署, not 與애나公司簽署).
* **Validator (owner of the check, deterministic).** Before the helper call,
  every Writer quantity in `headline`, `factual_summary` and `taipei_insight`
  that states a unit or currency, or is at least 10,000 (including magnitude
  words 萬, 億, 兆), must be grounded by a quantity stated in the Evidence
  sources of the request:
  * **Same unit.** A quantity is read with its unit: a dimension (length,
    area, volume, mass, percent, percentage point, and miles as their own
    unit) or a currency. When the Writer states a unit, an Evidence quantity
    of the same dimension must state the value; when it states a currency,
    the Evidence must name that currency at least as specifically. Equal
    digits in another unit (42 miles / 42公里, 30公里 / 30%, 500億円 /
    500億美元, percent / percentage points) never ground it. A sign or word
    shared by several currencies stands for all of them (`$` any dollar, `¥`
    yen or yuan, `Rs` any rupee, 元 any yuan- or dollar-named currency), so it
    grounds an equally unspecific Writer currency but never a specific one
    the source does not name (5億元 does not ground 新臺幣5億元; $ does not
    ground 美元). Metric units of one dimension convert exactly (500 m =
    0.5公里); miles never convert. A Writer number without a unit needs only
    the value. (RC-88, section A.69: it needs an Evidence number without a
    unit.)
  * **Same value at the written precision.** The Writer value must equal an
    Evidence value rounded to the Writer's last written digit (20% grounds
    20.4%; 1,000億 does not ground 1,040億; 31.5公里 does not ground 31 km).
    A relative tolerance is not used, because it accepts different values.
  * **Reading.** Writer text is read in report style (comma groups thousands,
    dot is the decimal mark). Evidence text is read in the source's own
    notation, with the magnitude words, units and currency names of the
    configured languages; a range states its magnitude and unit once, on the
    upper bound. Exact magnitude conversions (crore = 千萬, 억 = 億,
    million = 百萬, ...) remain grounded.
  * **One reading per Evidence number.** A token is unambiguous when it has
    two different marks (the last is decimal), a repeated mark (grouping,
    including Indian lakh grouping 1,25,000), or one mark not followed by
    exactly three digits (decimal). One mark followed by exactly three digits
    (`5,000`, `1.234`) is resolved, in this order, by: CJK notation of a
    number written next to CJK text or with a CJK magnitude; the single
    decimal mark the source's own unambiguous numbers use; a magnitude word
    only English uses (billion, crore, lakh, bn ...), which is written with a
    dot decimal; a three-digit tail ending in 0 (a decimal fraction is not
    written with trailing zeros, so it groups thousands). Otherwise the
    token is unresolved and grounds nothing; it is never read both ways. A
    space joins digits only as thousands grouping, never two numbers.
    RC-66 (2026-11-07): a middle dot (・ · ‧ ･) between digit runs is a decimal
    mark or a list ("１２・７キロ", "1·2호선"). The text does not say which, so
    neither run has a reading: it grounds nothing, and in Writer prose it is
    ungrounded. It is not read as a standalone "７キロ".
    RC-66: a multiplier inside a CJK amount is part of its one reading:
    3천296억 = 3,296억, and 217百萬 = 2.17億 in Writer prose. These are RC-29's
    own factors (千, 百萬, 十萬, 千萬, 十億). Before, the reader took only 296억,
    and a 百萬 amount was never checked.
    The Italian thousands word "mila" (100 mila euro = 100,000 €) is a
    magnitude word, like the Spanish "mil" already was.
    BH-1: a range states its scale once, and its lower bound takes only the
    part it does not state ("3～5千円" = 3千～5千, "2천～3천억" = 2천억～3천억).

  An ungrounded quantity is
  `factual_<field>_quantity_ungrounded`; it uses the event's one semantic
  correction (the Writer is told the value and to state it as the source does)
  and the corrected block is checked again; if it is still ungrounded, the
  Event fails. The check reads text mechanically
  (`src/weekly_report/quantities.py`); it never infers, computes or supplies a
  value.
* **Not checked.** Small bare numbers (dates, counts, line numbers, station
  counts) are not checked deterministically; they remain under the helper's
  unit grounding. Lowering the threshold would reject correct dates and counts.
* Not specific to any currency, language, region or source.

```text
NUMERIC_GROUNDING_OWNER = Validator (deterministic, before the helper)
NUMERIC_GROUNDING_SCOPE = quantities with a unit or currency | >= 10000 | CJK magnitude
NUMERIC_GROUNDING_UNIT = same dimension | Evidence currency set within the Writer's (exact metric conversion only)
NUMERIC_GROUNDING_READING = one notation per Evidence token; unresolved grounds nothing
NUMERIC_GROUNDING_PRECISION = Evidence value rounded to the Writer's last written digit
UNGROUNDED_QUANTITY = SEMANTIC_CORRECTION (shared single correction) -> EVENT FAIL
```

### A.24 RC-30 Event Identity failure observability (2026-10-29)

GitHub Actions run 40653585176 (2026-10-21..27, main 8f0df07) merged nothing:
EventIdentity input 63, output 63, one EventIdentity TechnicalGap, stage
elapsed 5,797 ms. Run 40623936647 (same period, 0b43a45) merged 68 into 41,
also with one EventIdentity gap. The Event Identity code is identical in
both runs. A working stage makes one batch call whose proposal is long
(23 KB for 72 records in the local journal) and then one confirmation per
proposed group; it cannot finish in under 6 s, and a helper timeout (30 s,
one retry) would take about 60 s. Zero relations with exactly one gap
therefore fit a batch-level failure: a fast transport failure, an
unparsable reply, or a reply that is `SCHEMA_INVALID` or `UNKNOWN_RECORD`
(section A.15 keeps both as whole-response violations). Which one happened
was not recorded: the run summary kept only a gap count per stage and the
trace kept only Event Identity input and output counts.

* **Verdict.** The failing request and its failure class are unobserved; the
  root cause is unconfirmed. No Event Identity rule, prompt or contract is
  changed.
* **Observation added (Debug only).** Each TechnicalGap is projected as one
  safe signature, `stage:level:kind:failure_class`; for Event Identity the
  level names the request that failed (`BATCH`, `GROUP`, `CONFIRMATION`,
  `CONFIRMATION_GROUP`), from the subject IDs Event Identity already forms.
  The EventIdentity trace snapshot carries the gap signatures (technical
  distribution), the diagnostic reasons (reason distribution) and merged
  versus unmerged groups (terminal distribution); the run summary carries
  `technical_gap_signatures` for every stage and `event_identity_diagnostics`.
  Both come from one projection of the EventIdentityRun and TechnicalGaps
  already produced; neither carries record IDs, candidate IDs or source text,
  and neither takes part in any decision.

```text
TECHNICAL_GAP_SIGNATURE = stage:level:kind:failure_class
EVENT_IDENTITY_GAP_LEVEL = BATCH | GROUP | CONFIRMATION | CONFIRMATION_GROUP
EVENT_IDENTITY_ROOT_CAUSE_RC30 = UNCONFIRMED (failure class not recorded)
```

### A.25 RC-31 Confirmation answer contract, selection audit, reader presentation (2026-10-29)

GitHub Actions run 40797604176 (2026-10-21..27, main a608b19) recorded, through
RC-30, one `EventIdentity:CONFIRMATION:PROPOSAL_CONTRACT_VIOLATION:CONFIRMATION_INCOMPLETE`
gap, 251 `PROPOSAL_REGION_CONFLICT` pairs and 112 `PROPOSAL_NOT_CONFIRMED`
pairs (64 records -> 44 Events). The report still listed apparent duplicates
(a Tokyo maintenance-vehicle AI announcement x2, a Bergamo tram-test
announcement x3, a Kyoto station fire x2, the Incheon 5G Wi-Fi completion x2).

* **Confirmed root cause of `CONFIRMATION_INCOMPLETE`.** RC-25 tells the
  helper to return a separated record as a one-record group, but every
  confirmation request carried the grouping response schema, declared as the
  authoritative response contract, with `members.minItems = 2`, and an
  unconditional instruction "do not return single-record groups". The request
  contradicted itself: no answer could be both schema-valid and complete
  whenever a record was separated. An offline replay (no network, no MaiAgent)
  of the recorded 2026-10-14..20 run at cbdb010 (prompt v4) shows 13
  confirmations; the three that separated a record answered once with a
  one-record group and twice by leaving the separated record out (the two
  recorded `CONFIRMATION_INCOMPLETE` gaps). Every left-out record was one the
  helper had separated; every returned group had two or more members except
  the single schema-violating one. Earlier answers (RC-23, RC-25 Wirye empty
  list) show the same shape.
* **Owner and fix.** The response schema belongs to `EventIdentity`. A
  confirmation request now declares `EVENT_IDENTITY_CONFIRMATION_RESPONSE_SCHEMA`
  (`members.minItems = 1`, schema `event-identity-semantic-confirmation-v1`);
  the grouping request keeps its schema and version unchanged. The
  "no single-record groups" instruction is scoped to grouping requests
  (prompt `event-identity-grouping-v5`). The Python validator already accepted
  one-record groups, so validation, fail-closed omission handling (RC-25) and
  every grouping rule are unchanged; no proposal is ever accepted without its
  confirmation.
* **What remains unconfirmed.** An omission only affects the omitted
  record's pairs; pairs a confirmation returns together are confirmed either
  way. Which of the four duplicate sets were never proposed, separated, or
  omitted in run 40797604176 is not observable from its artifacts (the cloud
  responses are not retained), so their per-case root cause stays
  `ROOT_CAUSE_UNCONFIRMED`; the RC-31 fix is not claimed to merge them. The 251
  region-conflict pairs show the cloud batch proposal grouped records from
  different countries on a large scale, which the local week did not (0).
* **Observation added (Debug only).** `PROPOSAL_REGION_CONFLICT` and
  `PROPOSAL_NOT_CONFIRMED` diagnostics carry their proposal group and size;
  `PROPOSAL_NOT_CONFIRMED` also says whether the confirmation `SEPARATED` the
  pair, `OMITTED` a member, voided its group (`GROUP_INVALID`; RC-42,
  section A.30: `MEMBER_INVALID`, a rejected member) or failed
  (`CONFIRMATION_FAILED`). The run summary adds `event_identity_unconfirmed`.
* **Selection audit (observer only).** Every run writes
  `selection_audit.json` beside the report (GitHub Actions artifact,
  Streamlit download): for every normalized candidate, the recorded outcome of
  Evidence, Scope, Temporal, Event Identity (Event, merged members, proposed
  pairs left apart and why), Category, Taxonomy, Reportability, Ordering,
  formal metadata, Writer, Validation and final inclusion, plus the earliest
  terminal stage and its recorded reason. It is projected mechanically from the
  `ReportApplicationResult`, TechnicalGaps and metadata exclusions; it makes no
  call, re-derives no decision, and a failure to project it never changes the
  run (`unavailable`). Bounded: titles 200 characters, at most two event-focus
  sentences of 240 characters; no article body, prompt, provider response or
  secret.
* **Reader presentation (user-directed; presentation only).** The Markdown
  artifact keeps every field and the execution notes; its source becomes one
  line, `來源：[<source display>](<canonical URL>)`. The PDF omits the
  transit-system line and the execution notes and shows the source as one
  line whose label links the canonical URL. The email body (amends section
  A.20) is an index: title, period, and each section's headlines linking their
  canonical URLs, with the full report as the PDF attachment. Disclosure of
  technical gaps, exclusions and Validation FAILs stays in the Markdown
  artifact, the run summary and the selection audit, and
  `SUCCESS_WITH_TECHNICAL_GAPS` is unchanged. Delivery identity and
  idempotency are unchanged.
* **Source label (user-confirmed amendment of section R).** The label is the
  publisher display name (for example `來源：Impress Watch`, linking the
  canonical URL) when EvidenceService's recorded provenance validated the
  declared publisher origin (`publisher_origin_check = MATCH`) and that origin
  corresponds to the canonical source host; otherwise the canonical hostname.
  One owner, `source_display_for` in ReportService, decides it; the Validator
  calls it and every renderer consumes the projected value.

```text
EVENT_IDENTITY_CONFIRMATION_SCHEMA = members.minItems 1 (confirmation only)
EVENT_IDENTITY_PROMPT = event-identity-grouping-v5
CONFIRMATION_INCOMPLETE_ROOT_CAUSE = CONFIRMED (schema contradicted RC-25)
DUPLICATES_2026_10_21_27_ROOT_CAUSE = UNCONFIRMED (per-pair path not retained)
SELECTION_AUDIT = selection_audit.json, observer-only (selection-audit-v3 since RC-66: adds scope.rejected_proposal, IDs only)
PDF = no transit-system line, no execution notes, one-line linked source
EMAIL_BODY = section index of linked headlines; PDF attached
SOURCE_DISPLAY = validated publisher name for the canonical host, else canonical hostname
SOURCE_DISPLAY_OWNER = ReportService.source_display_for (Validator calls it)
```

### A.26 RC-32 Event Identity duplicates after RC-31 (2026-10-29)

GitHub Actions run 40817530617 (2026-10-21..27, main 08fd50f): 65 records ->
46 Events, no `CONFIRMATION_INCOMPLETE`, one `CONFIRMATION_GROUP`
`DUPLICATE_MEMBERSHIP` gap, `PROPOSAL_NOT_CONFIRMED` 19 (`SEPARATED` 18,
`GROUP_INVALID` 1), no region conflicts. Three duplicate sets remained.

* **Method.** The cloud helper responses are not retained. The requests were
  rebuilt offline: the published pages of all 65 records were fetched again
  (55 reachable), passed through the production `assess_document` and sentence
  segmentation, and cut to each record's audited Scope event focus; the
  audited highlight sentences matched. The batch payload is at most about
  53,000 characters, so the request used the first excerpt tier (6 sentences,
  900 characters).
* **Vienna (1,000th metro car, Simmering).** Both excerpts are one sentence
  that states the 1,000th U-Bahn car built at Simmering for the Wiener Linien
  and handed over. The batch returned one record as a single-record group and
  left the other out. Same occurrence; the decisive Evidence was in the
  request, so this is a helper recall miss whose reason is not observable.
* **Gwangju (Line 2 comprehensive audit).** One excerpt is 539 characters of
  site navigation followed by the sentence naming the 도시철도건설본부 종합감사
  and its 24 findings; the other names the same audit and 24 findings. The
  sources give different release days (25 and 26 October). Same occurrence;
  the decisive Evidence was in the request; recall miss, reason not
  observable.
* **Incheon (5G Wi-Fi quality-check event).** Both separated records report
  the Ministry's 21 October ride event on Line 2 (Unyeon to Incheon City
  Hall) checking the upgraded Wi-Fi: the same occurrence, so the confirmation
  separating them from each other is wrong. Keeping them apart from the
  operator's service-start reports is consistent with section A.9 (different
  announcement). One record's excerpt (its Scope focus, two sentences) omits
  the sentences describing the event; the excerpts still name the same
  actor, date and subject, so the omission is a contributing factor, not a
  proven cause.
* **Verdict.** Earliest abnormal stage: the Event Identity helper proposals
  (batch recall for Vienna and Gwangju, confirmation for Incheon). Root
  cause `UNCONFIRMED`: no request-side defect explains the misses, and the
  helper's reasons are not observable. No production rule, prompt or schema
  is changed.
* **Observation added (Debug only).** `EventIdentityRun` records the
  sentence IDs each record was sent with and the excerpt limits used; the
  selection audit shows them per candidate (`proposal_excerpt_sentence_ids`)
  and the run summary shows `event_identity_excerpt_limits`. No source text;
  no decision reads them.
* **Findings, not changed.** Principal bodies that carry page chrome
  (navigation, paywall, advertorial teasers) and a Scope event focus that
  includes it are Evidence (section A.7) and Scope matters; they add noise to
  excerpts. Out of scope: 25 Scope gaps, a Validation mixed-script FAIL, the
  Barcelona planned-tender Category and a Madrid visit's Reportability.

```text
EVENT_IDENTITY_DUPLICATES_RC32 = UNCONFIRMED (helper miss with sufficient Evidence)
PRODUCTION_CHANGE_RC32 = NONE
OBSERVATION = proposal_excerpt_sentence_ids, event_identity_excerpt_limits
```

### A.27 RC-35 Confirmation answer shape: one group per occurrence (2026-10-29)

RC-33 and RC-34 were read-only reviews of the duplicates left after RC-31/RC-32.
RC-34 confirmed a contract inconsistency, without proving that it caused any
specific duplicate:

* A proposed group may contain more than one occurrence: section A.17 was
  introduced because batch groups mixed occurrences of the same kind, and
  section A.15 lets groups overlap. The confirmation re-runs the same task on
  one group's members and can only remove pairs.
* Section A.19 and the confirmation instruction (prompt v3 to v5) described
  the answer as "the records that report the same occurrence together in one
  group, and every other record as its own single-record group": one
  occurrence group per confirmation. When a group mixed two occurrences of two
  or more records each, an answer following that wording could confirm only
  one of them; the records of the other were returned as single-record groups
  and stayed apart. RC-31 had scoped the line "put all records of one event
  into a single group" to grouping requests only, so no confirmation sentence
  spoke of one group per event.
* The Python owner already accepts one group per occurrence:
  `EventIdentity._confirmed_pairs` confirms every pair inside every valid
  group, and the confirmation schema (RC-31) admits several groups and
  single-record groups.

Rule (clarifies section A.19; no change to SAME_EVENT): a confirmation answer
returns every supplied record exactly once, as one group for each occurrence
that holds all the records reporting it, and every record that reports no
other record's occurrence as its own single-record group. Records of different
occurrences are never put in one group. Unchanged: a pair is SAME_EVENT only
when the batch proposed it, it passed the RC-22 region check and the
confirmation places both records in one valid group; a confirmation never adds
a pair; an omitted record stays undecided (`CONFIRMATION_INCOMPLETE`); a
failed or invalid confirmation confirms nothing. The Python validator,
decision logic, schema and call count are unchanged; prompt
`event-identity-grouping-v6`. Golden ED19 locks a proposed group holding two
occurrences of two records each and one separate record.

The Incheon split in run 40817530617 has the shape this wording produced
(eight records confirmed, the two ministry-event records each alone), but the
same output also follows from the helper judging the shorter excerpt
insufficient; the cause there, and the Vienna and Gwangju batch misses, remain
unconfirmed.

```text
EVENT_IDENTITY_CONFIRMATION_ANSWER = ONE_GROUP_PER_OCCURRENCE + SINGLE_RECORD_GROUPS
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v6
EVENT_IDENTITY_SAME_EVENT = BATCH_PROPOSED AND REGION_COMPATIBLE AND CONFIRMED (unchanged)
```

### A.28 RC-38 Dates in Event Identity (2026-10-29, user-approved)

RC-37 (read-only) found that the contract defines how three kinds of date
relate to identity, but not a fourth. Publication and notice dates are never
occurrence dates (section I; Golden ED09). Separate occurrences of one kind on
different dates are different events (Golden ED06; the helper instruction
"two incidents on consecutive days are different events"). Sources that
disagree on a non-identity detail still report the same event (section K;
Golden ED14, G16). What was not stated: sources describe what may be one
occurrence but state different dates for it. The user approved RC-37 options
1 and 3 with the rules below. They lock existing behaviour; SAME_EVENT is not
widened and TemporalRule is unchanged.

Rules (Event Identity, helper path and exact-fact path):

* An article's publication, update or reporting date (a byline or dateline
  timestamp, "reported on ...") is never evidence of when an occurrence
  happened and never establishes or rules out the same occurrence. Only a
  statement of when the occurrence itself took place is occurrence-date
  evidence (`EventIdentityFacts.occurrence_date` on the exact-fact path; the
  occurrence sentences on the helper path).
* Different stated occurrence dates do not by themselves establish different
  events: Python has no date-based DISTINCT relation (section A.36: the only
  DISTINCT basis is an established-region conflict), and on the exact-fact path a date
  mismatch only leaves the pair undecided (`_fact_relation`), as a location
  mismatch does (section K).
* While a date disagreement is not resolved by the Authoritative Evidence,
  SAME_EVENT is confirmed only when the other Evidence identifies one and the
  same occurrence (the same specific act by the same actor, not the same
  topic, city, system or project). Records that could be separate occurrences
  of the same kind stay apart. Without such Evidence the records stay apart
  (fail-closed, as section A.9 already requires).
* The helper never resolves a disagreement by treating one record's date as
  the correct one; a SAME_EVENT proposal rests on the other Evidence.
* Unchanged: the exact-fact path never merges records whose stated
  occurrence dates differ (`_fact_relation`); a helper SAME_EVENT still needs
  the batch proposal, the RC-22 region check and the confirmation (sections
  A.17, A.27); TemporalRule alone owns publication dates and eligibility
  (section I).

Owner: EventIdentity (helper instruction `event-identity-grouping-v7` and the
existing exact-fact path). No Python, schema or call change. Golden ED20 locks
that a date mismatch with no other identifying Evidence leaves records apart.
Golden ED21 locks the positive side: two reports state different dates, but
their Evidence names the same actor's same specific act with the same
distinguishing details, so they are one occurrence. ED09 keeps locking that
publication dates are not identity. That Python accepts a confirmed proposal
when the exact-fact path is undecided is an owner mechanism, tested by the
RC-38 unit tests rather than locked as a Golden domain outcome.

Open and separate (RC-37 finding, not part of RC-38): section K says a
conflicting claim that cannot be resolved is not written, but production does
not enforce it. EvidenceService never fills `non_identity_claims`, and the
Writer and Validator read only the canonical member's Evidence. So in any
merged Event, including one merged under these rules, a conflicting detail
such as a date is stated as the canonical source gives it.

```text
EVENT_IDENTITY_PUBLICATION_OR_REPORTING_DATE = NOT_IDENTITY_EVIDENCE
EVENT_IDENTITY_OCCURRENCE_DATE_CONFLICT = NOT_DISTINCT_BY_ITSELF; SAME_EVENT ONLY IF OTHER EVIDENCE IDENTIFIES ONE OCCURRENCE; ELSE APART
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v7
SECTION_K_CONFLICT_ENFORCEMENT = OPEN (separate)
```

### A.29 RC-40 Rejected Event Identity group observation (2026-10-30, user-approved)

RC-39 (read-only) reviewed run 40838021391 (2026-10-21..27, e100467). Batch
group-6 was rejected for `DUPLICATE_MEMBERSHIP` (section A.15), and 19 Incheon
and 4 Daegu records each stayed alone with no proposal trace; whether group-6
held them could not be shown, because a rejected group's members were not
recorded.

* **Rejected proposal groups (observation only).** When a proposal group or a
  confirmation group is rejected (`DUPLICATE_MEMBERSHIP`, `CITATION_INVALID`),
  EventIdentity records a `PROPOSAL_GROUP_REJECTED` diagnostic naming the
  candidate IDs of its members, with detail `<group subject>|<failure class>`;
  the subject matches the TechnicalGap subject. The selection audit lists
  `event_identity_rejected_groups` and, per candidate,
  `proposal_groups_rejected`. A whole-response violation (`SCHEMA_INVALID`,
  `UNKNOWN_RECORD`) names no group and records nothing new. The group is still
  rejected exactly as section A.15 requires; no grouping, confirmation, retry
  or decision reads the diagnostic, and no source text is kept. (RC-42,
  section A.30: renamed `PROPOSAL_MEMBER_REJECTED`; it names the rejected
  members only, and the audit fields became `event_identity_rejected_members`
  and `proposal_member_rejected`.)

The formal report section contract approved in the same batch (RC-41) is part
of section R, its owner section.

```text
EVENT_IDENTITY_REJECTED_GROUP_OBSERVATION = PROPOSAL_GROUP_REJECTED (candidate IDs, subject|failure class)
```

### A.30 RC-42 Event Identity: per-member validation, request order and numbering (2026-10-30)

Run 40985179898 (2026-10-21..28, 4afcba4) still reported duplicates: five
Incheon 5G Wi-Fi items, two Vienna 1,000th-car items and two Wirye tram-delay
items; outside the report, three senior-fare study, two Gwangju audit and two
L&T Dhaka records also stayed apart. Method: the selection audit; the 104
Event Identity records rebuilt offline (published pages fetched again and cut
to their audited excerpt sentence IDs); 40 capped helper replays of rebuilt
requests, with every response logged. Findings:

* **One member's defect voided its whole group (Python; confirmed).** The batch
  proposed the two Vienna reports together, but cited S1 for a record whose
  one-sentence excerpt carried its document ID S2; section A.9 voided the
  group. Replays repeated that citation, and one such slip in a 26-record Wirye
  group would have voided all 26. Run 40838021391 lost group-6 to one repeated
  record (RC-39).
* **Batch order (Python; contract defect).** Sections A.9 and A.12 order
  records by discovery publication time; the code sorted the raw RSS text,
  which begins with the weekday, so a week ran Fri, Mon, Sat, Sun, Thu, Tue,
  Wed and the 24 and 26 October Gwangju reports sat 17 records apart.
* **Excerpt numbering (request; mechanism confirmed).** Excerpts kept document
  sentence IDs (S2 alone, or S2, S14, ...), which invited S1 citations.
* **Helper judgment (not fully explained).** Batch recall varies between calls
  of the same request (Vienna, Gwangju, Wirye and senior-fare records were
  grouped in some replays and left out in others). Two replays of the cloud
  confirmation request reproduced the Incheon split (6+4, 8+2). One
  confirmation left the lifecycle citation of an attack empty.

Rules (EventIdentity; amends sections A.9, A.15, A.17 and A.29):

* **Per-member validation.** In a proposal or confirmation group, a record
  named more than once (`DUPLICATE_MEMBERSHIP`) and, in a group of two or more
  records, a record whose citation does not resolve (`CITATION_INVALID`) is
  rejected; the group's other members stand. Each rejection is a disclosed
  `EventIdentity` TechnicalGap with the group subject. A rejected member is
  never sent to that group's confirmation and never merged through it; a group
  left with fewer than two members proposes nothing. A wrong shape or an
  unknown `record_id` still invalidates the whole response; a one-record group
  still proposes nothing.
* **Order.** Records are ordered by their parsed discovery publication instant
  (RFC 822 or ISO 8601, in UTC), then `candidate_id`; a value that parses as
  neither sorts first. This applies to the batch, an RC-18 split and the
  numbering of a confirmation.
* **Numbering.** Within a request each record's excerpt is numbered S1, S2, ...
  in excerpt order; citations resolve against these. The RC-9 IDs remain the
  observation (`proposal_excerpt_sentence_ids`). The excerpt is unchanged: the
  Scope event focus within the RC-18 tiers (section A.14).
* **Instruction `event-identity-grouping-v8`** adds two lines, each restating
  an existing rule: a record that leaves out a detail another record states,
  or states a non-identifying detail differently, is not thereby a different
  occurrence (section K; Golden ED14, G16); each citation list names at least
  one sentence, the occurrence sentence serving as the step when no other
  sentence states one (Python's rule unchanged). The same-event definition,
  the date rule (section A.28), both answer shapes and both schemas are
  unchanged. SAME_EVENT still needs the batch proposal, the RC-22 region check
  and the confirmation.
* **Observation.** `PROPOSAL_GROUP_REJECTED` becomes `PROPOSAL_MEMBER_REJECTED`
  and names only the rejected members; the selection audit (`selection-audit-v2`)
  lists `event_identity_rejected_members` and, per candidate,
  `proposal_member_rejected`; the unconfirmed outcome `GROUP_INVALID` becomes
  `MEMBER_INVALID`. No decision reads them.

Tried offline and not adopted:

* Excerpts widened from the focus to the following sentences: two replays
  merged a 23 October parliamentary statement with the 21 October Incheon
  launch it quoted. The RC-20 focus excerpt stays.
* A batch answer placing every record (one-record groups allowed): the helper
  emitted one-record groups record by record, grouping 3 and then 0 of the 10
  Incheon reports that both earlier batch answers grouped in full.

Domain decision (user, 2026-10-30): given full excerpts, every replay keeps
the operator's 21 October service start apart from the ministry's ride event
the same day to check that service, as section A.9 ("different statements or
meetings about the same project") and Golden ED19 (RC-35) require. Asked
whether an event held to mark or verify a milestone belongs to that
milestone's occurrence, the user decided to keep them apart: such an event is
its own occurrence, and so is a later statement about the milestone (the
23 October parliamentary call). Section A.9 and Golden ED19 stand unchanged;
a report may therefore list a launch and its marking event as two items.

Regression: an ungrounded member is rejected and the grounded members merge;
a repeated member is rejected and the others merge (originally Golden ED22
and ED23, moved verbatim to `tests/test_event_identity_failure_paths.py` by
RC-47, section A.35). ED01-ED21 are unchanged.

```text
EVENT_IDENTITY_PROPOSAL_VALIDATION = PER_MEMBER (DUPLICATE_MEMBERSHIP, CITATION_INVALID)
EVENT_IDENTITY_RECORD_ORDER = PARSED_DISCOVERY_PUBLICATION_INSTANT, candidate_id
EVENT_IDENTITY_EXCERPT_NUMBERING = S1..Sn PER RECORD IN REQUEST (RC-9 IDs observed)
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v8
EVENT_IDENTITY_SAME_EVENT = BATCH_PROPOSED AND REGION_COMPATIBLE AND CONFIRMED (unchanged)
EVENT_IDENTITY_REJECTED_MEMBER_OBSERVATION = PROPOSAL_MEMBER_REJECTED
LAUNCH_AND_MARKING_EVENT_IDENTITY = DIFFERENT_OCCURRENCES (user decision; A.9, ED19 unchanged)
```

### A.31 RC-43 Scope: installed equipment and negated focus; report review (2026-10-30)

Run 40999869397 (2026-10-21..28, b559b67, RC-42 in production) reported 31
events. The user flagged three problems: Event Identity duplicates
(Incheon, Daegu), a historical event in the report (the 1904 New York subway
opening, from a "this day in history" column) and the unstable loss of Tokyo
technology news. Method: the selection audit; the pages of 105 candidates
fetched again and passed through the production principal-document and
sentence segmentation; 22 capped helper replays of rebuilt Scope,
Reportability and Event Identity requests, every response logged. No GitHub
Action, no email.

* **Tokyo maintenance-vehicle AI (Scope; confirmed, fixed).** All three
  Evidence-ready reports of Tokyo Metro fitting an AI driver-assistance
  system to its night track-maintenance vehicles were `OUT_OF_SCOPE`
  (`SCOPE_NOT_ESTABLISHED`); the previous run had them in scope. Replays show
  why: when the helper takes the vehicles as the target, it establishes
  `FUNCTIONS_FOR` and the event is in scope; when it takes the installed
  system as the target, it leaves target-to-system `UNRESOLVED` (2 of 3
  reports on replay). The Nikkei report of the track-monitoring train was a
  `ACTION_TARGET_CONTAINMENT` gap in the cloud and in scope on replay.
* **"No works tonight" notice (Scope; confirmed, fixed).** The PSG-Lyon access
  guide reached the report as a service disruption. Its focus sentence states
  that the metro line has *not* announced works; the helper marked the event
  `ASSERTED`. Section J already excludes negated events.
* **1904 subway opening (Reportability; not reproduced).** Five replays of
  the same request returned `NOT_REPORTABLE` / `FEATURE_OR_BACKGROUND`, as the
  existing anniversary and feature rules (sections A.14, A.19, A.21) require.
  The cloud verdict was a helper miss that the request does not explain.
  Reportability is unchanged.
* **Duplicates (Event Identity; helper variance).** RC-42 removed every
  member and group rejection (0 in this run); Daegu drill (6), Kyoto (4) and
  the Incheon launch (5) merged. Every remaining duplicate was never proposed
  by the batch. Two replays of the same batch request grouped the missed
  Daegu report both times and the missed Incheon launch reports in one of
  two: the misses vary between calls of one request, with no request-side
  defect. No Event Identity change.

Rule (ScopeClassifier instruction `scope-event-target-system-v11`; Python
validation, schema and positive conditions unchanged):

* Equipment installed on, fitted to or carried by a vehicle, train, track,
  station or other facility takes that facility's membership. A system's
  trains and the vehicles that inspect or maintain the system's own track
  `FUNCTIONS_FOR` or are `PART_OF` that system, and so does equipment
  installed on them. An operator's assets that do not run on or serve its rail
  system (buses, ferries, real estate) remain outside it, as before.
* `event_status` is `NEGATED` when the focus sentences state that the action
  did not or will not take place ("no works have been announced on the line
  tonight", "trains run as normal").

Replays with v11: the three maintenance-vehicle reports and the Nikkei report
were in scope (the two that failed with v10 passed twice each); the PSG notice
was `NEGATED`; two controls stayed out of scope (a Tokyo Metro office-building
contract and a leak of its newsletter e-mail addresses).

Decided in RC-44, section A.32 (mechanism, not a Domain Rule): the batch nomination's recall
varies between calls. Nominating twice and accepting a pair proposed by either
call (confirmation and the region check unchanged) would have grouped every
missed Incheon and Daegu report in the two replays, at one extra call per run.
It changes section A.17's single batch proposal and is close to repeating a
call until it says yes, so it needs a user decision.

```text
SCOPE_PROMPT_VERSION = scope-event-target-system-v11
SCOPE_INSTALLED_EQUIPMENT = TAKES_FACILITY_MEMBERSHIP (track-maintenance vehicles FUNCTIONS_FOR the system)
SCOPE_NEGATED_FOCUS = NEGATED (never ASSERTED)
REPORTABILITY_CHANGE_RC43 = NONE (historical item not reproduced, 5/5 replays FEATURE_OR_BACKGROUND)
EVENT_IDENTITY_CHANGE_RC43 = NONE (batch recall variance; second nomination adopted in RC-44, section A.32)
```

### A.32 RC-44 Two batch nominations per Event Identity request (2026-10-30)

Section A.31 left one Event Identity mechanism question open. The user
delegated purely technical choices that change no Domain Rule; this one
changes how proposals are collected, not what SAME_EVENT means, so it was
decided on the evidence.

Evidence. In runs 40985179898 and 40999869397 every remaining duplicate was a
record the batch never proposed; no member or group was rejected (RC-42) and
no confirmation separated those records. Replays of one unchanged batch
request proposed the missed records in some calls and not in others (the
Daegu drill report in 2 of 2 replays after the cloud call missed it; two of
the Incheon launch reports in 1 of 2). A reversed-order nomination of this
run's batch proposed all 8 Incheon launch reports, 3 of which the first
nomination had left out, and the confirmation accepted all 18 new pairs. The
same reversed nomination also proposed two wrong groups (a Dresden and a Linz
tram-truck collision a week apart; a Quito metro extension with the L&T
Dhaka orders); with no region facts in the replay, the confirmation alone
separated both.

Rule (EventIdentity; amends sections A.12 and A.17):

* Each batch request is nominated twice. The second nomination is the same
  request with its records in reverse order, renumbered R1, R2, ..., batch ID
  `<batch>-n2`; the same task, instructions and schema. Both always run; no
  call depends on another call's answer.
* A pair proposed by either nomination goes through the unchanged path: the
  RC-22 region check, then confirmation of its proposed group (sections A.17,
  A.19, A.27, A.28), then complete-link grouping. SAME_EVENT still needs a
  proposal, region compatibility and a confirmation; a nomination never
  merges anything by itself.
* A pair's verdict from an earlier nomination stands: a later nomination sends
  to confirmation only pairs that no earlier confirmation decided, so a pair a
  confirmation separated is never asked again. Within one nomination,
  overlapping groups behave as before (section A.15).
* Each nomination's failure or contract violation is its own disclosed
  `EventIdentity` TechnicalGap (subjects `<batch>` and `<batch>-n2`); a failed
  second nomination leaves the first one's pairs as they were.
* Cost: one more batch call per run, plus confirmations only for groups that
  bring new pairs.

Golden: ED24 (an omitted report is recovered by the second nomination and
confirmed). ED25 (a verdict from the first nomination is never reopened) was
moved verbatim to the failure-path regression test by RC-47 (section A.35).
ED01-ED23 are unchanged; their harness scripts the second nomination per case
and by default it proposes nothing.

```text
EVENT_IDENTITY_NOMINATIONS = 2 PER BATCH (second in reverse record order, batch ID suffix -n2)
EVENT_IDENTITY_SAME_EVENT = PROPOSED_BY_EITHER_NOMINATION AND REGION_COMPATIBLE AND CONFIRMED
EVENT_IDENTITY_EARLIER_VERDICT = FINAL (never re-confirmed)
```

### A.33 RC-45 Event Identity review: Scope focus is the document's own news (2026-10-30)

Run 41018554355 (2026-10-21..28, e09b6da: RC-42 to RC-44) still printed
duplicates (Incheon 5G launch three times, the Gwangju audit twice) and
merged a different occurrence: a 23 October parliamentary-audit report (a
lawmaker urging a nationwide rollout) joined the 21 October Incheon launch
Event. Technical gaps rose from 19 to 38. Method: the selection audit and
run summaries of the four RC-38 to RC-44 live runs; the pages of 101 records
fetched again; logged batch responses scored against hand-labelled
occurrences; 12 capped Scope replays.

Findings (established):

* **Every Event Identity merge is a single-sample helper judgment.** SAME_EVENT
  needs a batch nomination and a confirmation, and the excerpt each record
  presents is its Scope event focus, also a helper judgment. Python verifies
  form, citations and regions, never identity. Across three logged calls of one
  unchanged batch request, the share of labelled same-occurrence pairs proposed
  was 66%, 85% and 95%. Every result before this section, including RC-42 to
  RC-44's offline evidence, rested on one or two such samples.
* **Tests cannot measure it.** Golden and regression tests script the helper's
  answers; they verify the Python owner's handling of an answer, not the
  answer's quality. Passing them says nothing about a live report.
* **Over-merge: earliest wrong decision is Scope's event focus.** For the
  parliamentary-audit report, Scope took a background sentence (the service
  "was introduced on the 21st") as the Candidate event focus in the cloud run
  and in 2 of 2 replays; the statement that is the report's news (sentences
  1-4) was ignored. Event Identity compares focus excerpts (section A.14), so
  the record looked like a launch report. The Scope instruction asks for the
  rail action, target and system, and nothing tells it that the Candidate
  event is the document's own news.
* **Separation and omissions: helper variance.** The confirmation separated a
  launch report whose focus cites a lawmaker announcing the completion; a
  second launch report and the Gwangju audit pair were never proposed together
  by either nomination. No request-side defect explains them.
* **Gaps.** All 5 Event Identity gaps are repeated members in the second
  nomination (section A.32); each rejected member was a record without a
  duplicate. 22 of 26 Scope gaps fell on records whose Scope proposal had been
  valid in the previous run; 6 Evidence gaps are unparseable helper responses.

Evaluation of RC-42 to RC-44:

* RC-42 (per-member validation, chronological order, S1..Sn numbering): no
  group has been voided and no citation slip has recurred in two live runs.
  Kept.
* RC-43 (Scope v11): the Tokyo maintenance-vehicle reports and the
  track-monitoring train were reported; the negated access notice was not.
  Kept.
* RC-44 (second nomination): in the one scored pair of samples it raised
  nomination recall from 66% to 98%, but its live contribution cannot be shown
  because a confirmed pair recorded no nomination; it added the 5 gaps. Kept
  with the observation below. (Withdrawal condition superseded by section
  A.35: only with a replacement that keeps Golden ED24 = [3].)

Rules:

* **Scope (instruction `scope-event-target-system-v12`; clarifies section
  A.14).** The Candidate event is the occurrence the document reports as its
  own news, as its lead presents it, not an earlier occurrence it recalls as
  background. When the news is a statement, call, question or meeting about an
  earlier occurrence, that statement is the Candidate event; when the document
  reports an occurrence through someone's announcement, the occurrence is the
  Candidate event. Python validation, schema and positive conditions are
  unchanged. Replays: the parliamentary-audit report's focus moved to its
  statement (2 of 2); a launch announced by a lawmaker, a launch report, the
  Gwangju audit and two Tokyo reports kept their focus. A launch report's
  membership still varies between calls with an unchanged focus (pre-existing
  Scope variance).
* **Observation (Debug only).** Each confirmation that accepts pairs records a
  `PROPOSAL_CONFIRMED` diagnostic naming the members and `<group subject>|pairs=N`;
  the run summary shows `event_identity_confirmed_pairs=FIRST=..,SECOND=..`
  and the selection audit lists `proposal_confirmed_by` per candidate. No
  decision reads them.

Domain decision (user, 2026-10-30; amends section A.9): reports of one
occurrence through different announcers are one event. An operator's,
ministry's, lawmaker's or contractor's announcement of the same completed
installation, opening, delivery or result, and press reports of it, are the
same occurrence when the Authoritative Evidence identifies that occurrence;
the actor of an occurrence is whoever performed it, not whoever announced it.
An announcement, policy decision, inspection, statement, question, meeting or
other activity that is itself a separate occurrence stays a different event
(a lawmaker's later call for a nationwide rollout; a ride event held to check
the service, as section A.30 and Golden ED19 already lock). Neither the same
topic nor a different announcer alone decides it; section A.9's "different
statements" means statements that are themselves the news. Instruction
`event-identity-grouping-v9` adds this as its own line; the same-event
definition, the date rule, schemas and the Python owner are unchanged. Golden
ED26 locks the outcome: the operator's service start and a lawmaker's
announcement that the carriers completed the same installation merge, the
later call and the ride event stay apart.

Replays (one confirmation over 15 labelled records of run 41018554355, with
the v12 focus for the parliamentary-audit report): with v9, 2 of 2 answers kept
the 9 launch reports together (including one the live run never nominated),
the 4 ride-event reports together and the parliamentary call alone; v8 split
one more launch report. One report whose excerpt names the same lawmaker as the
parliamentary call was separated in all three answers, yet merged in 2 of 2
four-record confirmations: a confirmation's verdict on a record depends on the
other records in the request. That is a property of group confirmation, not of
the announcer rule, and is not addressed.

Not addressed: Gwangju-type pairs whose sources state different release dates
were not nominated together in three of four runs although Golden ED21 locks
them as one occurrence when nominated and confirmed; Golden cannot show the
nomination miss.

```text
SCOPE_PROMPT_VERSION = scope-event-target-system-v12
SCOPE_CANDIDATE_EVENT = DOCUMENT_OWN_NEWS (not recalled background)
EVENT_IDENTITY_CONFIRMED_PAIR_OBSERVATION = PROPOSAL_CONFIRMED (subject|pairs=N; summary by nomination)
EVENT_IDENTITY_QUALITY_EVIDENCE = LIVE RUNS + SCORED REPLAYS (Golden/regression verify owner handling only)
EVENT_IDENTITY_PROMPT_VERSION = event-identity-grouping-v9
ANNOUNCER_VS_OCCURRENCE = SAME_OCCURRENCE_WHEN_EVIDENCE_IDENTIFIES_IT (user decision; independent announcements, decisions, inspections, activities stay apart)
```

### A.34 RC-46 Event Identity authority review; recorded exchanges and replay (2026-11-02)

The question: what mechanism should make "same occurrence" verifiable,
regressable and reproducible, instead of resting on single helper outputs.

Findings (established):

* **Where the authority sits today.** Production fills `EventIdentityFacts`
  with country, system name and location only; the fields the exact-fact path
  compares (`action`, `lifecycle_step`, `subject`, `occurrence_context`,
  `occurrence_date`) are never produced, so `_fact_relation` never decides a
  live pair. Section K authorizes no matching change except the helper path,
  and section A.28 states that Python has no DISTINCT relation. Every live
  SAME_EVENT therefore rests on helper answers (batch nomination, now two, and
  confirmation); Python checks form, citations, regions and that a confirmation
  only removes pairs.
* **Why Golden and regression cannot verify it.** Golden scripts the helper's
  answers, so it tests the owner's handling of an answer, never the answer.
  Until this section a live run kept no helper answer, so no live decision
  could be re-executed; offline "replays" re-sampled the helper.
* **Measured variance (real answers, now in the repository).** One unchanged
  101-record nomination request returned 40, 52 and (reversed) 58 of 61
  labelled same-occurrence pairs; one 15-record confirmation separated a
  launch report that two 4-record confirmations merged. Every wrong nominated
  pair in the corpus was removed by the confirmation that saw it.

Implemented (observation and test tooling; no decision changes):

* EventIdentity records every helper exchange, IDs only: the subject, whether
  it is a confirmation, the request's record map, and either the validated
  groups with their citations (a citation that is not a sentence ID is kept as
  `INVALID`) or the failure kind and class. `EventIdentityRun.proposal_exchanges`;
  the selection audit lists them as `event_identity_exchanges` and records each
  Evidence body's SHA-256 (`content_sha256`), not its text.
* `scripts/event_identity_replay.py` rebuilds the Event Identity records from a
  selection audit (candidate, publication time, canonical URL, region, excerpt
  sentence IDs, content hash) and answers each request from its recorded
  exchange; the unchanged owner then reproduces the run's Events, gaps and
  confirmation attribution exactly. With labels it scores merges, misses and
  wrong merges. From the next live run on, any duplicate or wrong merge can be
  turned into a regression case with the helper answers that caused it.
* `acceptance/event_identity/recorded_answers.json`: 11 real helper answers on
  real records of runs 40999869397 and 41018554355 with hand-checked
  occurrence labels; a test re-derives and pins each measured outcome.

Target authority (proposed; superseded by section A.36, which found that
helper-extracted occurrence facts are not Python facts): the occurrence
signature of each record, extracted once by EvidenceService through the
existing `evidence_metadata_extraction` task into the existing
`EventIdentityFacts` fields with field-level, exact-text validation (section
H, RC-3): an occurrence type from a closed list, the stated occurrence date,
and the region EvidenceService already resolves. EventIdentity then decides
deterministically from those recorded facts: records whose established types,
dates or regions are incompatible are DISTINCT; only records in the same
fact-compatible block are compared, and the helper answers only what Python
cannot decide, whether two records in one block concern the same subject.
Because the facts are per record and recorded, the same inputs give the same
decision, Golden can store real records' facts, and a live failure replays
exactly. Decisions required (domain; not implemented):

* D1. Python may decide DISTINCT from Evidence-grounded facts (changes section
  A.28's "no DISTINCT relation" and section K's matching clause).
* D2. The closed occurrence-type list and its granularity, including the
  decided cases (a launch and its verification event differ; the announcer
  does not), and whether "installation completed" and "service started" of the
  same installation are one type.
* D3. The occurrence-date rule per type: different stated dates separate
  repeatable occurrences (incidents, drills, tests, statements); for a unique
  milestone, whether a one-day difference between release and report days
  (the Gwangju audit, 25 and 26 October) keeps them together.
* D4. Subject equivalence across languages: judged by the helper within a
  block, or allow the transit-system name and location (formal-only under
  section K) as identity facts.

Classification of RC-31 to RC-45: deterministic defects removed (necessary):
RC-31 schema, RC-42 per-member validation, ordering and numbering, RC-43 and
RC-45 Scope clarifications (systematic, reproduced errors); domain rules:
RC-38 dates, the announcer decision; probabilistic reinforcement: RC-44 second
nomination, prompt v8 wording; observation: RC-30, RC-32, RC-40, RC-45
attribution, this section.

RC-44 (second nomination): not architecturally necessary. It is the only
measured mitigation of nomination variance (first and reversed answers
together 60 of 61 pairs against 40) and is kept as transitional; it is to be
withdrawn when fact-based blocking (D1 to D3) replaces nomination, or earlier if
live runs show the second nomination confirming no pairs
(`event_identity_confirmed_pairs`). (Superseded by section A.35: RC-44
is withdrawn only with a replacement that keeps Golden ED24 = [3].)

```text
EVENT_IDENTITY_EXCHANGE_OBSERVATION = proposal_exchanges / event_identity_exchanges (IDs only)
EVENT_IDENTITY_REPLAY = scripts/event_identity_replay.py (exact, offline, no source text)
EVENT_IDENTITY_RECORDED_CORPUS = acceptance/event_identity/recorded_answers.json
EVENT_IDENTITY_TARGET_AUTHORITY = RECORDED PER-RECORD OCCURRENCE FACTS + DETERMINISTIC COMPARISON (SUPERSEDED BY SECTION A.36)
RC44_SECOND_NOMINATION = TRANSITIONAL (superseded by section A.35: kept; withdraw only with a replacement that keeps Golden ED24 = [3])
```

### A.35 RC-47 Golden holds the domain truth; failure-path cases moved (2026-11-02, user-approved)

Principle (user-approved; rule R7 of the Event Identity D1-D4 draft,
`docs/EVENT_IDENTITY_OCCURRENCE_RULES_DRAFT.md`):

* A Golden case's expected outcome is the domain truth of its Evidence. A
  scripted helper defect is allowed when the system must still reach that
  truth (ED17, ED24). Contract invariants that do not contradict the domain
  truth also stay (ED10, ED11, ED13, ED15).
* A case whose expected outcome contradicts the domain truth of its own
  Evidence, because it scripts a helper defect and locks the owner's
  fail-closed answer, is a mechanism regression test, not Golden. Golden is
  never changed to fit an implementation.

Applied:

* ED22, ED23 and ED25 hold, word for word, the reports of one council
  decision that ED24 locks as one Event ([3]). Their expected outcomes come
  only from scripted defects:
  * ED22 expects [1, 2]: one member cites a sentence its record does not have.
  * ED23 expects [1, 2]: a record is listed twice in one group.
  * ED25 expects [1, 1]: a confirmation wrongly separates the two reports.
* The three case objects moved verbatim to
  `tests/fixtures/event_identity_failure_path_cases.json`.
* They run in `tests/test_event_identity_failure_paths.py` through the Golden
  harness, the same EventIdentity owner and the same assertions as the Golden
  runner.
* Each case is pinned by its SHA-256 and its expected outcome. The test also
  requires Golden ED24 to keep [3] for the same reports.
* The Event Dedup Golden now has 23 cases. IDs are not reused, and the other
  23 case objects are unchanged.
* The RC-42 and RC-44 contracts (sections A.30, A.32) are unchanged.

RC-44 withdrawal (rule R6 of the same draft, user-confirmed): the second
nomination may be withdrawn only together with a replacement under which
Golden ED24 still yields [3]. This replaces the withdrawal conditions in
sections A.33 and A.34 (fact-based blocking; a live run where the second
nomination confirms no pairs).

The other confirmed rules of the draft (R1 to R6) are not yet part of this
contract and are not implemented.

```text
GOLDEN_EXPECTED_OUTCOME = DOMAIN TRUTH OF ITS EVIDENCE (fail-closed answers to scripted defects are regression tests)
EVENT_DEDUP_GOLDEN = 23 CASES (ED22, ED23, ED25 retired, IDs not reused)
EVENT_IDENTITY_FAILURE_PATH_REGRESSION = tests/test_event_identity_failure_paths.py (verbatim, hash-pinned)
RC44_SECOND_NOMINATION = KEPT (withdraw only with a replacement that keeps Golden ED24 = [3])
```

### A.36 RC-48 Event Identity rules R1-R6 (2026-11-02, user-confirmed)

Source: `docs/EVENT_IDENTITY_OCCURRENCE_RULES_DRAFT.md` (draft v2); the user
confirmed rules R1-R6, and R7 is section A.35.

Re-examination finding:

* In multilingual free text, "the same occurrence" needs semantic reading that
  only the helper can do.
* An occurrence type, date or subject that the helper extracted would only be
  recorded helper output. Section A.34's per-record occurrence facts are
  therefore not Python facts.
* The deterministic parts stay deterministic. The semantic part is:
  * defined (R3-R5);
  * needs two agreements (a proposal and a confirmation);
  * is recorded and replayable (section A.34);
  * is measured on the labelled corpus (R7).

**R1 Relations.**

* EventIdentity decides each pair as one of `SAME_EVENT`, `DISTINCT_EVENT` or
  `UNCERTAIN`.
* `DISTINCT_EVENT` comes only from facts an upstream owner established and
  Python compares deterministically.
  * The only such fact today is an established-region conflict (RC-22,
    section A.16).
  * It is recorded as `DISTINCT_EVENT` with the diagnostic `DISTINCT_REGION`.
* No helper output inside Event Identity produces `DISTINCT_EVENT` or becomes a
  Python fact. This covers the proposal, the confirmation and any occurrence
  attribute.
* A new DISTINCT basis needs a deterministic, reproducible fact and the user's
  approval.
* A pair the helper does not group together is `UNCERTAIN`:
  * it is not merged, and nothing downstream rescues it;
  * it is not a technical gap, unless a technical failure caused it (RC-6).

**R2 Order.** Each pair is decided in this order:

1. An established-region conflict → `DISTINCT_EVENT`.
2. Exact source → `SAME_EVENT`, only when all three hold:
   * the same normalized canonical URL;
   * the same non-empty substantive content;
   * the same Scope Candidate-event focus (the same focus sentences; two
     records with no recorded focus count as the same).
3. The exact-fact path → `SAME_EVENT` (unchanged).
4. A confirmed proposal (sections A.9, A.17) → `SAME_EVENT`.
5. Otherwise → `UNCERTAIN`.

Complete-link grouping is unchanged.

* Why the focus condition: one page can report several events (a roundup, a
  live page). Records on that page whose Scope Candidate events differ go to
  the helper path instead.
* Residual: two records with the same page, text and focus count as one event.
  The Evidence cannot separate them, and publication time may not be used to
  (RC-38).
* In four live runs no two records shared a canonical URL.

**R3 Occurrences** (helper-applied, in the instruction).

* One occurrence is one specific act or happening, by or to one subject, at
  one time or over one continuous period.
* Different occurrences, even for the same subject:
  * a tender; a contract award or signing; a delivery; a test or trial run
    without passengers; a completion or start of use (a trial service that
    carries passengers is a start of use);
  * an incident or disruption, the release of its investigation or audit
    findings, and a later decision or measure;
  * a milestone, and an activity held to mark or verify it.
* The same occurrence:
  * the completion of an installation and the start of its use, for the same
    deliverable;
  * a report that an act is scheduled for a date, and a report that it took
    place on that date, when the Evidence identifies the same scheduled act.
* A record that reports two occurrences goes only with the records whose
  specific details it shares. If that cannot be determined, it stays apart
  from both.

**R4 Dates** (helper-applied).

* Which day is an occurrence's date:
  * a one-time act: the day it happened;
  * an occurrence over several days: its start or stated span (a day on which
    it was still continuing is not its date);
  * a scheduled act: the scheduled date;
  * a decision: the day it was made, not the day it takes effect;
  * an activity or statement: the day it was held or made.
* The day someone announced or said that something happened is not that
  occurrence's date.
* No relative or incomplete expression is turned into a calendar date from a
  publication time, a country or a time zone.
* Two dates are compared only on the year, month and day that both state.
* Disagreeing dates follow the RC-38 rule (section A.28).

**R5 Subject** (helper-applied).

* The subject is the specific line, system, vehicle, facility, project or
  package, and the actor of a decision, activity or statement.
* These identify the same subject:
  * translations, transliterations, romanizations and script variants of a
    name;
  * short forms and descriptions a record itself ties to the name;
  * specific details that both records state and that match.
* These never identify the same subject:
  * knowledge outside the Evidence;
  * filling one record's gap from another record;
  * the same city, country, system, topic or project alone.
* A generic name with no matching detail keeps the records apart.
* Python compares no names, aliases or locations (section K unchanged).
  (RC-79, section A.60: Python now nominates candidate pairs from shared rare
  feature terms for confirmation; it still decides no pair.)

**R6 Requests.**

* Unchanged:
  * one run-wide request (RC-18, RC-42);
  * two nominations (RC-44; withdrawal per section A.35);
  * a confirmation of each proposed group (RC-23, RC-25, RC-35).
* Rejected after measuring four live runs:
  * per-record occurrence signatures: 75 to 104 more calls per run, and still
    helper output;
  * requests split by region: Korea had 26 to 48 records per run, plus 10 to
    15 records without an established region; about 38 more calls, with an
    unmeasured gain.

**Implementation.**

* `EventIdentity._relation`: the region conflict comes first and is recorded
  as `DISTINCT_REGION`.
* `_same_materialized_source`: the focus condition.
* `_deterministic_relation`: exact source before exact fact.
* The diagnostic registry includes `DISTINCT_REGION`.
* Prompt `event-identity-grouping-v10` adds four lines (R3, R3 mixed records,
  R4, R5). The thirteen v9 lines stay byte-identical and hash-pinned.
* Golden ED27: one page, two Candidate events → two events.
* Golden ED28: one page, the same Candidate event → one event.
* Regression: `tests/test_event_identity_rc48.py`.
* ED01-ED26 outcomes are unchanged.

**R7 gate before merge.**

* Prompt v10 must be measured on the labelled corpus (section A.35).
* Method: the production owner, with the real helper, on the rebuilt records
  of runs 40999869397 and 41018554355.
* Required: no differently labelled pair is merged.
* Recall is reported against the live baseline:
  * run 40999869397: 35 of 61 pairs;
  * run 41018554355: 34 of 51 pairs, with 8 wrong pairs from the statement
    over-merge fixed in RC-45.
* The paid calls need the user's approval and a cap (estimate at most 40).
* Measured 2026-11-03 (acceptance report sections 54-55, user-authorized,
  three runs per corpus): prompt v10 merged one differently labelled pair
  (run 40999869397, one of three runs), so the R7 condition is not met.
  RC-51's prompt v11 merged none but lowered recall on every corpus and was
  reverted (section A.37). Merge to main stays blocked.
* RC-52 (section A.38): the implemented agreement of two of three
  procedures, answered by the recorded runs, merged no differently labelled
  pair on either R7 corpus. Recall was 46 of 61 and 48 of 51, against
  baselines of 35 and 34. This uses recorded helper answers, not a fresh
  paid run. Merge to main still needs a dev Live run and separate
  authorization.

```text
EVENT_IDENTITY_DISTINCT_BASIS = ESTABLISHED REGION CONFLICT ONLY (DISTINCT_EVENT, reason DISTINCT_REGION); no helper output produces DISTINCT
EVENT_IDENTITY_PAIR_ORDER = REGION DISTINCT > EXACT SOURCE (same URL, content and Scope focus) > EXACT FACT > CONFIRMED PROPOSAL > UNCERTAIN
EVENT_IDENTITY_PROMPT = event-identity-grouping-v10 (R3-R5 added; v9 lines unchanged; v11 of RC-51 reverted)
EVENT_IDENTITY_R7_CORPUS_MEASUREMENT = MET FOR RC-52 (section A.38: 0 differently labelled merges on the R7 corpora; dev Live 41566485174 0 false merges, acceptance report section 58; Daegu-type residual duplicate accepted, section 59; merge authorized 2026-11-03)
```

### A.37 RC-51 Evidence context after the Scope focus (2026-11-03, reverted)

RC-51 sent each record's Scope focus followed by the next sentences of the
same Evidence as context, with prompt v11 and a Python check that an
occurrence citation names a focus sentence. The user-authorized paired
measurement (acceptance report sections 54-55; 426 calls, three runs per arm
on three labelled corpora) showed lower same-event recall than RC-48 on every
corpus. Most of the loss came from more pairs left unnominated and more pairs
split at confirmation. The focus check removed at most 3 pairs in a run. No
Python defect was found. RC-51 was reverted on the user's decision; section
A.14 and the RC-48 request, prompt v10 and audit are in force again.

```text
EVENT_IDENTITY_CONTEXT = NONE (RC-51 reverted 2026-11-03)
```

### A.38 RC-52 Agreement of independent proposal procedures (2026-11-03, user-approved)

Finding (acceptance report sections 54-56): the RC-48 procedure, run three
times on the same labelled records, merged a differently labelled pair in two
of nine runs (run 40999869397: a mixed launch/ride-event report with a launch
report; run 41405830454: two different Kyiv attacks). Each came from a single
run. Each run's same-event recall also varied widely, from 38 to 58 of 61.

**Rule.**

* Event Identity runs the whole proposal procedure (the two nominations of
  RC-44 and the confirmation of each proposed group, RC-23) three times on the
  same requests. Each run is independent: a pair one procedure separated is
  still asked in the next.
* A pair is `SAME_EVENT` from proposals only when at least two of the three
  procedures confirmed it. A pair confirmed by one procedure stays
  `UNCERTAIN`, recorded as `PROPOSAL_NOT_AGREED` with `confirmed=1/3`
  (observation only).
* Unchanged: R1 (no helper output produces DISTINCT), R2's order (region
  conflict, exact source and exact fact still need no agreement), R3-R5, the
  requests and prompt v10, complete-link grouping (section A.9, ED10), and
  the fail-closed handling of omissions, invalid members and technical
  failures. Each procedure discloses its own technical gaps. A failed
  procedure confirms nothing, so the other two must both confirm a pair.
* Batch IDs: the second and third procedures add `-p2` and `-p3` before RC-44's
  `-n2`. Every exchange is recorded, and the replay (section A.34) answers
  each procedure from its own exchanges.
* Cost: about three times the Event Identity helper calls of RC-48, roughly
  45-90 calls per weekly run in the measurement. That is about 10 more
  minutes of run time.

**Evidence.** The implemented owner, answered by the nine recorded RC-48 runs
as its procedures, merged no differently labelled pair. Same-event recall was
46 of 61, 48 of 51 and 298 of 312, against the R7 live baselines of 35 and 34
and Live run 41405830454's 278. The single-run results were 38-58, 39-48 and
288-306. Golden ED01-ED28 outcomes are unchanged, and the Golden harness
counts each procedure's gaps.

```text
EVENT_IDENTITY_AGREEMENT = SAME FROM PROPOSALS ONLY WHEN >= 2 OF 3 INDEPENDENT PROPOSAL PROCEDURES CONFIRMED THE PAIR
```

### A.39 RC-55 Delivery handoff ledger (2026-11-04, user-approved)

Finding: run 41585675879 (1d3d3f5) ended `delivery=FAILED` and wrote no
record, while the sending account's Sent mail holds the message. The SMTP
exchange was not recorded, and the Sent copy is not proof of a final 250
reply, but a send that may have been handed off left nothing that could stop
a second send. Section A.20 recorded a send only after a successful send and
kept the record in the Actions cache, which evicts an entry after 7 days
without access and is scoped by branch. Section R's requirement (no second
successful send for the same period and recipient) could not be met; this
replaces the A.20 record (section Y: proven contradiction). The approved text
is revision 3 of the RC-55 review. No Domain owner is added and nothing
upstream of Delivery changes.

**Owner.** `DeliveryService` is the only owner of every delivery decision:
what to send, which state to record, what to release, and the result. The
ledger repository is storage and decides nothing. The SMTP sender reports
facts (where an attempt stopped, whether the final reply to the message was
observed) and decides nothing. Workflows and entry points only supply
configuration and operator inputs. Run summaries and traces are observations
(section S); no decision reads them.

**Unit and meaning.** One message per (reporting period, recipient); each
message names only its own recipient. `SENT` means the SMTP server returned
its final positive reply (250) to that message; it never means the message
reached a mailbox.

**Recipient key.** `HMAC-SHA256(DELIVERY_LEDGER_KEY,
"v1|<period_start>|<period_end>|<address>")` with the address stripped and
case-folded. The ledger never stores an address, a name or an unkeyed hash.
Each period file records the key's `key_id`. The entry reference is the
first 16 hexadecimal characters of the key.

**Claim.** `claim_id = <execution run_id>.<entry reference>`, where the run
ID is the RunTrace identifier generated once per process (section S, also for
CLI and Streamlit). GitHub run IDs and attempts are audit fields only. Only
the execution that wrote a claim holds it.

**States and transitions.** `ATTEMPTED` (claimed; no recorded outcome) and
`SENT` block a send; `NOT_SENT` (provably not handed off) and `RELEASED` do
not. A claim is written only over no entry, `NOT_SENT` or `RELEASED`. Only the
holder writes `ATTEMPTED -> SENT` (final 250 observed) or `ATTEMPTED ->
NOT_SENT` (`SMTPSenderRefused`, `SMTPRecipientsRefused`, a 4xx/5xx reply to
`DATA`, or a transaction it never began). `ATTEMPTED -> RELEASED` only by an
authorized release naming that claim. `SENT` is terminal. Any other transition
is an invariant failure. No write infers an outcome from a summary, a log or a
mailbox, and every transition appends to the entry's history.

**Time is not evidence.** No transition is triggered by a claim's age; an
`ATTEMPTED` entry never expires and never becomes claimable. The holder checks
its own monotonic clock immediately before beginning a message's transaction
and, after more than one hour since its claim, does not begin it and writes
`NOT_SENT`. Once a transaction has begun, only its reply decides.

**Order of work.** Messages are built and the session is opened and
authenticated before the first claim; a failure there writes nothing. Then,
per recipient: read; skip if blocked; claim by compare-and-swap; send; record
the outcome by compare-and-swap. A disconnect, timeout or unknown exception
leaves `ATTEMPTED`. A lost session leaves later recipients unclaimed; Delivery
does not reconnect within a run. An error after the final 250 (for example at
`QUIT`) is a diagnostic only.

**Concurrency.** Every write is a compare-and-swap on the period file's blob
SHA through the repository contents API (a stale SHA is rejected). After a
rejection, a transient error or a lost response Delivery re-reads and
reconciles by `claim_id`, at most three times per write; a claim not confirmed
held is never acted on. These attempts never send a message again.

**Fail closed.** An unreadable or malformed ledger, an unconfirmed claim, a
failed outcome write (the entry stays `ATTEMPTED`), a crash after a claim, or
a period file with another `key_id` (never re-keyed; releases refused for it):
nothing more is sent for the recipients concerned and the run is `FAILED`.
`LIVE_EMAIL_SEND=1` without the ledger repository, token and key is a
configuration failure before the pipeline; no entry point sends live email
without the ledger. Delivery never resends automatically.

**Authorized release.** Only in a manually started run (never a scheduled
one) whose input `release_attempted_period` equals its period exactly, naming
`<entry reference>@<execution run_id>` claims in `release_claims`. Each must
match exactly one `ATTEMPTED` entry holding that claim, at least 24 hours old;
otherwise nothing is released and the run is `FAILED`. Released entries record
the claim, the releasing run, the actor and the time. `SENT`, `NOT_SENT`,
unnamed and younger entries never change. Resending to a `SENT` recipient is
not a Delivery capability.

**Receipt and summary.** Statuses stay `STAGED`, `SENT`, `DUPLICATE` and
`FAILED` (`FAILED` exits non-zero). The run summary shows per-recipient counts
and, for every `ATTEMPTED` entry of the period, its entry reference, claim run
and age, and for this run's claims `HANDOFF_OBSERVED_UNRECORDED`,
`HANDOFF_UNKNOWN`, `CLAIM_UNCONFIRMED` or `REFUSED_UNRECORDED`. It never shows
an address, a full key, the HMAC key or the token.

**Storage and credentials.** One private repository holds only the ledger,
one JSON file per period (`periods/<start>_<end>.json`), reached with a
fine-grained token limited to that repository (Contents read/write) and the
HMAC key, both secrets. The production workflow's own token stays
`contents: read`.

**History.** No entry is created for sends before this revision; run
41585675879 is not backfilled.

Implementation: `src/weekly_report/delivery.py` (owner),
`src/weekly_report/delivery_ledger.py` (model, transition table, keys,
contents-API store), `gmail_smtp.py` (one message per recipient over one
session), composition in `production_runner.py`; offline acceptance tests in
`tests/test_delivery_rc55.py` (fake compare-and-swap store with failure
injection). Workflow wiring: the production job receives the three ledger
secrets and the two release inputs, and the Actions-cache steps are removed; a
manual-only `delivery-check` job runs `scripts/delivery_ledger_checks.py` for
the live checks L1-L2 (compare-and-swap rejection and the owner's
reconciliation on the real provider; token scope) and L3 (one message, through
the Delivery owner, to the sending account; a second invocation must be
`DUPLICATE`). The private ledger repository `DORTS-EMDD/weekly-report-delivery-ledger`,
its token and key exist, and L1-L3 passed on 2026-11-04 (L3: GitHub Actions run
41758040505: first SENT, second DUPLICATE, exactly one message).

```text
DELIVERY_UNIT = ONE MESSAGE PER (PERIOD, RECIPIENT)
DELIVERY_SENT = FINAL SMTP 250 OBSERVED AND RECORDED (HANDOFF, NOT MAILBOX RECEIPT)
DELIVERY_LEDGER = PRIVATE REPOSITORY, ONE FILE PER PERIOD, COMPARE-AND-SWAP WRITES RECONCILED BY CLAIM ID, KEYED HASHES ONLY
DELIVERY_BLOCKING_STATES = ATTEMPTED, SENT
DELIVERY_CLAIM_OWNER = THE EXECUTION THAT WROTE IT (RUNTRACE run_id)
DELIVERY_CLAIM_AGE = NEVER EVIDENCE; ATTEMPTED NEVER EXPIRES
DELIVERY_SEND_WINDOW = THE HOLDER BEGINS A TRANSACTION ONLY WITHIN 1 HOUR OF ITS OWN CLAIM
DELIVERY_RELEASE = NAMED ATTEMPTED CLAIMS ONLY, SAME PERIOD, MANUAL DISPATCH, CLAIM AT LEAST 24 HOURS OLD, ALL OR NOTHING, AUDITED
DELIVERY_FAILURE_MODE = FAIL CLOSED (NO CONFIRMED CLAIM, NO SEND)
```

### A.40 RC-56 Reporting week, weekly schedule and subscription (2026-11-04, user-directed)

Finding: the default reporting week was taken from the machine's local date
(`date.today()`). A GitHub runner's clock is UTC, where Monday 06:30 Taipei is
still Sunday 22:30, so a run at that time selected the week before last
(2026-10-26..11-01 instead of 2026-11-02..11-08). The same happens today to any
manual dispatch on a Monday before 08:00 Taipei. Streamlit kept its own copy of
the arithmetic. Run 41585675879 used a hand-entered Tuesday-to-Tuesday period
(2026-10-27..11-03), the overlapping reading of 「上一周星期一到本周星期一」.

**Reporting week.** The reporting week is the half-open range
[Monday 00:00, next Monday 00:00) in Asia/Taipei (UTC+8, no daylight saving).
It is shown and passed on as the inclusive dates Monday..Sunday. The user's
「上一周星期一到本周星期一」 is read as this half-open range: Monday belongs to the
week it starts, so consecutive reports neither overlap nor leave a gap. An
article dated Monday, including one published before Monday's run, belongs to
the new week and appears in the next report.

**Owner.** `production_runner.default_period` is the only owner of the default
week: the most recent complete week by the Asia/Taipei calendar date of the run
instant. Every entry point (CLI, Actions, Streamlit) uses it; an explicit
manual period still wins and is validated by TemporalRule. A run delayed to any
later day of the following week still reports the same week. The workflow only
says when a run starts; it never computes a period.

**Unchanged downstream.** Search uses the same dates (RC-11/RC-12: provider
operators `after:start before:end+1`, RSS publication filter with one day of
slack); TemporalRule compares each source's own calendar date with the
inclusive dates; Delivery's period identity (RC-55) is the same dates.

**Schedule.** `cron: "17 1 * * 1"` with `timezone: "Asia/Taipei"`: Mondays 01:17
Taipei, off the top of the hour (from 2026-12-07, section A.72). Revision
record: until 2026-12-07 the schedule was `cron: "30 6 * * 1"`, Mondays 06:30
Taipei, chosen so that a run of about an hour arrived before 08:00; it moved to
01:17 because GitHub delayed scheduled runs by about five hours. Still gated by `WEEKLY_REPORT_SCHEDULE`
(schedule) and `LIVE_EMAIL_SEND` (scheduled email), both repository variables.

**Subscription.** Membership is owned by an external mailing list with
self-service join and leave (for this deployment a Google Group that accepts
posts only from the sending account and shows its member list to managers
only). `DEFAULT_RECIPIENTS` (a secret) holds the list address and any operator
addresses. V2 never stores, receives or logs a member address and keeps no
subscriber registry. RC-55 applies to each configured address: the list
receives each week's report at most once, and an uncertain handoff blocks a
resend. Fan-out to members, joins and leaves are outside Delivery, like mailbox
receipt. A membership change needs no deploy; someone who joins mid-week gets
the next report, with no backfill.

**Go-live gate (operations, not code).** Until a report produced by the current
code has been delivered to a controlled address and its PDF attachment is not
flagged by the mail provider, `DEFAULT_RECIPIENTS` stays a controlled address
and no mailing list receives a report. A controlled address is a single mailbox
the user names for the canary and inspects; a government mailbox qualifies only
with the user's explicit authorisation. Run 41585675879 is not resent and has
no ledger entry.

Gate status (2026-11-04): satisfied. Run 41765559889 (commit 8611e1b, period
2026-10-26..2026-11-01) delivered the report, with the user's explicit
authorisation, to the user's government mailbox as the controlled address
(Delivery SENT). The user confirmed that the message arrived and that the PDF
downloaded and opened with no attachment warning. The deployment then set
`DEFAULT_RECIPIENTS` to the external mailing list and enabled
`WEEKLY_REPORT_SCHEDULE` and `LIVE_EMAIL_SEND`. Recipient addresses are
configuration (secrets) and are not recorded here. Delivery, the reporting week,
the schedule and subscription ownership are unchanged by the gate.

**Residual risks (disclosed).** GitHub may delay or drop scheduled runs under
load; scheduled workflows in a public repository are disabled after 60 days
without repository activity and must be re-enabled by hand. The time zone of
Google News date operators is undocumented, so an item published between local
and UTC midnight at a week boundary may be outside both weeks' discovery.

```text
REPORTING_WEEK = [MONDAY 00:00, NEXT MONDAY 00:00) ASIA/TAIPEI, SHOWN AS MONDAY..SUNDAY
REPORTING_WEEK_OWNER = production_runner.default_period (ASIA/TAIPEI DATE OF THE RUN INSTANT)
WEEKLY_SCHEDULE = MONDAY 01:17 ASIA/TAIPEI (cron "17 1 * * 1", timezone "Asia/Taipei"; from 2026-12-07, section A.72; previously 06:30, cron "30 6 * * 1")
SUBSCRIPTION_OWNER = EXTERNAL MAILING LIST; V2 KNOWS ONLY THE CONFIGURED DISTRIBUTION ADDRESSES
GO_LIVE_GATE = SATISFIED 2026-11-04 (CONTROLLED CANARY RUN 41765559889); DEFAULT_RECIPIENTS = EXTERNAL MAILING LIST
```

### A.41 RC-57 Active discovery of normative and standard changes (2026-11-04, user-approved Domain Rule)

**Superseded in part by RC-58 (section A.42).** The `normative` intent and its
generic normative vocabulary are withdrawn, and the product scope of standards
updates is the monitored list. The root cause below and the rules on one
report, one Delivery and no separate notification, state or schedule still
apply.

**Requirement (user, 2026-11-04).** V2 must actively search for changes of the
kinds the existing `NORMATIVE_CHANGE` definition (section L) describes. An
event that passes Evidence, Scope, Temporal, Event Identity, Category,
Taxonomy, Reportability and Validation appears in that week's formal report in
the existing 「規範及標準動態」 section (section R, RC-41) and is delivered with
the rest of the report. This is neither a second report nor a separate
notification service.

**Root cause.** Baseline v0.5 fixed four discovery intents, one for each of the
four original Category families. Commit 4fdcd1b (2026-09-23) added
`NORMATIVE_CHANGE` to section L without a discovery intent. RC-12 (section A.6)
then removed the `operations` policy terms (including `regulation`), the only
remaining incidental normative vocabulary. The `search-discovery-v7` plan (122
requests) contained no normative term, so a normative event reached the report
only when another intent found it by chance. V1's opt-in 「規範更新」 watchlist
(27 hard-coded standards, a keyword-and-URL rule) is not ported (section V): it
never produced an item in any of the 39 saved V1 runs that enabled it.

**Decision.** A fifth discovery intent `normative` is owned by SearchPlanner and
configured in RegionRegistry like the other four. Every one of the 13 profiles
has governed `urban_rail_terms` and `normative_terms`
(`docs/SEARCH_LANGUAGE_PROFILES.md` section 5). These are generic
normative-action phrases in each language: new or revised standard, technical
or safety standard, new or amended regulation, technical specification, formal
guidance, and draft standard or regulation. They name no standard number,
standards body, regulator, website or publication. `urban_rail_or_groups` uses
`normative_terms` under the same title mode-term rule as every intent (RC-12).
`rail_trade_press` stays technology-only: a trade-press probe with normative
terms over 2026-09-01..11-01 found no normative article. Selected and global
plans become 155 requests (`normative` 33). Every supported market edition has
at least one `normative` request; Denmark remains a configuration coverage gap.

**Unchanged.**
* Search intent is not Category. A `normative` result enters the same
  Candidate, Evidence, Scope, Temporal, Event Identity, Category, Taxonomy,
  Reportability, Writer and Validation chain as every other result.
  `CanonicalCandidate.discovery_intent` stays a non-authoritative projection read
  only by the selection audit. A result from another intent can still be
  `NORMATIVE_CHANGE`.
* The Classifier is the only `NORMATIVE_CHANGE` owner and section L is unchanged:
  citing an existing standard, a researcher's recommendation, a single
  procurement specification, a rumoured future rule and ordinary advice remain
  excluded (Golden G75-G78, G10). Reportability's "substantive normative action
  or formal guidance" path (section N), the low-value statement and commentary
  rules (RC-25, RC-27) and region eligibility (RC-28) are unchanged.
* ReportService shows 「規範及標準動態」 only when it holds events.
  Delivery (RC-55) sends one message per recipient per period: there is no
  second message, no standards-only message and no "no update" message. The
  subscription (RC-56), the schedule and the reporting week are unchanged.
* No persistent standards state: a normative change is an event of the period
  like any other; TemporalRule owns date validity, and Event Identity owns
  same-week duplicates. There is no version registry, last-seen store or
  cross-week ledger.
* Nothing else is added: no watchlist, standards-body list, separate service,
  schedule, workflow or provider, and MaiAgent does not search.

**Search-only probe (2026-11-04; Google News RSS only; no publisher page,
MaiAgent call or email).** The 33 frozen `normative` requests ran for the week
2026-10-26..11-01: 33 attempted, 0 technical failures, 3 with results, 13 raw
results. Over 2026-09-01..11-01 they returned 50 raw results (36 distinct
titles) from 9 requests. Among them were source-reported normative actions, for
example Seoul council ordinance amendments against platform-gap accidents, and
Mexico City Metro's new vendor regulation (outside the designated regions,
RC-28). There was also noise: a person named "Tram", a legislator's call for
standards, and a tram project controversy. Downstream owners judge these like
any other Candidate. General news carries few normative changes, so recall is
modest. Tuning the vocabulary is measured coverage optimisation (section F,
Phase 3), never a per-standard or per-site special case. Cost: 33 more Search
requests per run; the probe week added 13 raw results before Evidence.

The six health-check probe ordinals move to the 155-request plan.

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v8
DISCOVERY_INTENTS = technology, major_incident, operations, procurement, normative
NORMATIVE_DISCOVERY_OWNER = SearchPlanner (RegionRegistry configuration)
NORMATIVE_CATEGORY_OWNER = Classifier (section L unchanged)
NORMATIVE_REPORT_SECTION = 規範及標準動態 (ReportService; omitted when empty)
NORMATIVE_NOTIFICATION = THE WEEKLY REPORT VIA RC-55 DELIVERY; NO SEPARATE MESSAGE, STATE OR SCHEDULE
```

### A.42 RC-58 Monitored standards: the scope of standards-update monitoring (2026-11-04, user-approved Domain Rule)

**Amended by RC-59 (section A.43).** The list, its single source of truth, the
identifier discovery lane and the lifecycle-change test below still apply. Who
decides changes: the lifecycle question moves from Reportability to
ScopeClassifier, and Reportability consumes that Scope fact. Two further
changes: the check runs once per calendar month, and the open Scope and
region decision recorded below is resolved.

**Requirement (user, 2026-11-04).** Standards-update monitoring covers only the
standards on the V1 monitored list. Only an event that Authoritative Evidence
shows to be a formal lifecycle change of one of those standards is a standards
update for this product. Other standards, national or local regulations,
ordinances, general rules, other industry standards and other technical
guidance are not standards updates, even when the Classifier assigns them
`NORMATIVE_CHANGE`. The discovery method is free. There is still one weekly
report, one Delivery and the same mailing list. Qualifying updates appear in
「規範及標準動態」 and are delivered with the rest of the report. Without one
the section is omitted, nothing else is sent, and the weekly report still goes
out.

**Root cause of the RC-57 mismatch.** RC-57 read the requirement as "actively
discover `NORMATIVE_CHANGE`" and widened discovery with generic normative
vocabulary. Section N accepted "substantive normative action or formal
guidance" for every normative event, and no owner held the monitored list.
Any regulation or ordinance that passed the formal owners could therefore
reach 「規範及標準動態」.

**The list.** `src/weekly_report/monitored_standards.json`
(`monitored-standards-v1`) is the only source of truth. It is the V1
`STANDARDS_WATCHLIST` literal copied unchanged: 27 identifiers in four groups.
* 碰撞/出軌類: EN 50126, EN 50128, EN 50129, IEEE 1474.1, EN 13674-1, UIC 860-0,
  IEC 61373.
* 觸電/電弧爆炸類: EN 50122, EN 50122-2, EN 50327, EN 50328, EN 50329,
  IEC 62271-100, IEC 62271-102, IEC 60947-1, IEC 60850.
* 火災/中毒類: NFPA 130, ASTM E119, IEC 60754-1, IEC 60754-2, IEC 60332-1,
  ASTM E662, NFPA 258, NFPA 70.
* 結構性/爆炸性設備失效類: IEC 60076, IEC 60076-11, IEC 62695.

Provenance: all 31 copies of the literal in the local V1 snapshot (the current
file and every saved version) are identical. The SHA-256 of the literal is
recorded in the file and re-checked by tests. The authoritative V1 GitHub
repository was not reachable. V1 stored identifiers only: no titles, editions,
years or current status are recorded, and none are added. Two overlaps are kept
as V1 has them: EN 50122 (series) with EN 50122-2 (part), and IEC 60076 with
IEC 60076-11.

`monitored_standards.py` loads the list and locates identifiers mechanically.
A match needs the body prefix and number as one token. An optional "Std" and a
space or hyphen are allowed, and an edition or year may follow (RC-62, section
A.46: a further numbered part is another publication, owned only by an explicit
entry or a configured family; it is never derived from numbering). A longer
number, a letter or a decimal does not match ("NFPA 70E", "IEEE 1474.10").
Text is NFKC-normalised first. The module decides nothing.

**Owners.**
* Which standards are monitored: the data file, changed only by a user
  decision.
* Discovery: SearchPlanner. The RC-57 `normative` intent becomes
  `monitored_standards`. Its family, `monitored_standard_identifiers`, sends the
  27 identifiers as OR groups (3 requests) on every supported edition, with no
  mode, lifecycle or other word. The materializer hydrates the identifiers into
  the Search configuration from the data file (`@monitored_standards`) and
  checks parity, so no second copy is maintained by hand. The plan is 185
  requests: the 122 non-standards requests are identical in content to
  `search-discovery-v7`, and 63 are identifier requests. A search hit decides
  nothing.
* Category: unchanged. The Classifier still assigns `NORMATIVE_CHANGE` under
  section L to any normative change, monitored or not.
* Whether a `NORMATIVE_CHANGE` event is a monitored standard update:
  Reportability (section N), the sole owner of what the report contains. For a
  `NORMATIVE_CHANGE` event:
  1. Python finds the monitored identifiers in the members' Evidence. If there
     are none, the result is `NOT_REPORTABLE` with reason
     `OUTSIDE_MONITORED_STANDARDS`, and no helper is called.
  2. Otherwise one more `reportability_semantic_proposal` request, a second
     request kind with its own prompt (`reportability-monitored-standard-v1`)
     and schema (`reportability-monitored-standard-proposal-v1`), asks which
     supplied identifier, if any, the Evidence reports as itself formally
     changed. The lifecycle actions are: new edition or revision (RC-61,
     section A.45: an adoption by another body is not a change), amendment, corrigendum, withdrawal,
     supersession, and formal draft or consultation. The answer cites sentence
     IDs. Citing, applying, requiring or recommending a standard is not a
     change, nor is reviewing an existing edition or rumouring a revision.
  3. Python accepts only a supplied identifier whose cited sentences contain it.
     Null means `OUTSIDE_MONITORED_STANDARDS`. Any other contract violation is a
     disclosed technical gap (RC-6, RC-9).
  4. The existing value-path request then runs unchanged. `REPORTABLE` requires
     both answers, and its rationale records the standard and the action.

  Other Categories are unchanged. A procurement, deployment or project that
  cites a monitored standard keeps its own section and is never a standards
  update. The helper is not given the list, does not search, and does not
  decide scope.
* Report and Delivery: unchanged (section R, RC-41, RC-55, RC-56).

**Not changed.** Scope (section J and `docs/SCOPE_CONTRACT.md`), region
eligibility (RC-28), Temporal, Event Identity, Category, Taxonomy, Writer,
Validation, the PDF, the report sections, Delivery, the subscription, the
schedule and the reporting week. There is no persistent standards state:
TemporalRule and Event Identity already bind an update to its week, so no
version database, last-seen store or notification history is needed.

**Golden.** G69 to G74 keep their Category. Their Reportability becomes
`NOT_REPORTABLE` with `OUTSIDE_MONITORED_STANDARDS`, because none names a
monitored standard. This follows the new Domain Rule; it is not a change to fit
an implementation. `golden/monitored_standards_cases.json` (MS01 to MS09) locks:
a monitored new edition, a draft, a national amendment, a procurement citation,
a mention in formal guidance, a regulation making compliance mandatory, a
non-monitored standard revision, a city ordinance, and a deployment that
complies with a monitored standard.

**Search-only probe (2026-11-04; RSS only; no publisher page, MaiAgent call or
email).** Over 2026-09-01..11-01 the 63 identifier requests ran with 0
failures and returned 58 raw results with 20 distinct URLs, about 2 to 3
candidates a week. They include a proposed Tentative Interim Amendment to
NFPA 70 (trade press). Most results only cite a standard (an NFPA 75
explainer, product certifications, transformer exports), and downstream owners
reject them.

**Open Domain decision (BLOCKED_DOMAIN_RULE, not implemented).** A monitored
standard update must still pass Scope and RC-28 like every event. Scope needs a
source-stated tie to an eligible urban-rail mode family. RC-28 needs an
established event location in one of the 20 designated regions. Most of the 27
standards are cross-industry or railway-wide, for example IEC 60076,
IEC 62271, IEC 60947-1, NFPA 70, ASTM E119, IEC 60754 and IEC 60332. A notice
of a new edition often names neither a metro nor a designated location (for
example a CENELEC publication in Brussels). It then ends `OUT_OF_SCOPE`,
`REGION_NOT_ESTABLISHED` or `NON_DESIGNATED_REGION`, and the probe's NFPA 70
article is such a case. Admitting a formal lifecycle change of a monitored
standard by designation would amend Scope and the user-locked RC-28, so it
needs the user's decision.

```text
MONITORED_STANDARDS_SOURCE_OF_TRUTH = src/weekly_report/monitored_standards.json (monitored-standards-v1, 27 identifiers, V1 literal)
MONITORED_STANDARDS_DISCOVERY_OWNER = SearchPlanner (intent monitored_standards; family monitored_standard_identifiers)
MONITORED_STANDARD_UPDATE_OWNER = Reportability (NORMATIVE_CHANGE events only; RC-59: ScopeClassifier owns the lifecycle fact)
REPORTABILITY_REASONS = LOW_REPORTABILITY_VALUE, OUTSIDE_MONITORED_STANDARDS
NORMATIVE_CHANGE_CATEGORY = UNCHANGED (section L)
SEARCH_CONFIGURATION_VERSION = search-discovery-v9
MONITORED_STANDARD_SCOPE_AND_REGION = RESOLVED BY RC-59 (section A.43)
```

### A.43 RC-59 Monthly monitored-standards check; narrow Scope and region basis (2026-11-05, user-approved Domain Rules)

**Requirements (user, 2026-11-05).**
1. The weekly news report runs every week. The 27 monitored standards are
   checked once per calendar month, not in every weekly run.
2. A Candidate that Authoritative Evidence shows to be a formal lifecycle change
   of a monitored standard itself is not excluded for want of an urban-rail
   mention (Scope), nor for want of a location in one of the 20 designated
   regions (RC-28). The rule is narrow: MONITORED_STANDARD plus a
   PROVEN_FORMAL_LIFECYCLE_CHANGE. It covers no other standard, regulation,
   ordinance, procurement specification, citation, recommendation or
   commentary.

Results still go into the one weekly report. A month with no qualifying update
produces no standards event, no section and no message.

**Root cause.** RC-58 put the identifier lane into every weekly plan, so the
standards were checked weekly. It also left monitored-standard updates subject
to the urban-rail Scope rule and to RC-28. A publication notice for a
cross-industry or railway-wide standard rarely names a metro or a designated
location, so the very events the list exists for were excluded (for example the
NFPA 70 interim amendment found by the RC-58 probe).

**Cadence owner.** `monitored_standards.monitored_check_month(period)` is the
only owner. A report period carries the check of calendar month M when the
period contains M's last day. The check covers the whole of M.
* A Monday-to-Sunday week contains at most one month end, and every month end
  lies in exactly one such week. Each month is therefore checked exactly once,
  and consecutive checks tile the calendar.
* The answer depends only on the period. The period comes from
  `production_runner.default_period` (RC-56), so a delayed run, a retry or a
  manual rerun of the same week gets the same answer, and RC-55 still prevents
  a second delivery.
* Examples: the week 2026-11-30..12-06 (run on 2026-12-07) checks November
  2026. The week 2026-12-28..2027-01-03 (run on 2027-01-04) checks December
  2026. The weeks in between check nothing.
* No persistent state is needed. Calendar arithmetic on the period gives the
  month, and the period already identifies the run for Delivery.

**Discovery.** `SearchPlanner.plan` receives the check month. Only then does it
plan the `monitored_standards` intent, with its 63 identifier requests bounded
to the whole month. Every other request keeps the weekly window. A weekly plan
without a check has the 122 v7 requests only. "Every enabled intent is planned
and attempted" applies: the monitored lane is enabled exactly in check runs.
The plan is frozen as before; the health check uses the weekly plan.

**Scope (the narrow basis).** ScopeClassifier, the only Scope owner, receives
the check month.
1. In a check run, when Python finds monitored identifiers in a Candidate's
   principal content, one `scope_semantic_proposal` request of a second kind
   (prompt `scope-monitored-standard-v1`, `-v2` since RC-61; schema
   `scope-monitored-standard-proposal-v1`) asks which supplied identifier, if
   any, the document reports as itself formally changed by its own issuing
   body (RC-61, section A.45: a national or regional adoption by another body
   is not a change): new edition or revision, amendment, corrigendum,
   withdrawal, supersession, or formal draft or consultation. The answer cites
   sentence IDs.
2. Python accepts only a supplied identifier whose cited sentences contain it.
3. An accepted answer makes the Candidate `IN_SCOPE` with a typed
   `MonitoredStandardChange` (identifier, action, sentence IDs, check month).
   The cited sentences become its event focus (RC-20).
4. A null answer leaves the ordinary Scope rule to decide, unchanged. A contract
   violation is a disclosed Candidate technical gap (RC-9).
5. Outside check runs, and for Candidates naming no monitored identifier, Scope
   is exactly as before.

Citing, applying, requiring or recommending a standard is never a lifecycle
change. A regulation, ordinance or other standard cannot reach this basis,
because it is not on the list or it does not change the listed standard
itself.

**Temporal.** TemporalRule, the only date owner, dates a monitored-basis
Candidate against its check month instead of the week. A change dated in the
next month waits for that month's check. Every other Candidate is unchanged.

**Reportability.** Reportability no longer asks a lifecycle question; it reads
the Scope fact of the event's members.
* A `NORMATIVE_CHANGE` event is `REPORTABLE` only when a member carries a
  monitored-standard change and the unchanged value-path request supports it.
  Otherwise the result is `OUTSIDE_MONITORED_STANDARDS`.
* An event whose members are all in scope only on the monitored basis but whose
  Category is not `NORMATIVE_CHANGE` is `OUTSIDE_MONITORED_STANDARDS`, so the
  basis admits nothing but the standards section.
* A reported monitored update carries `monitored_standard` on its
  `ReportabilityResult`.

**Region (RC-28).** ReportService does not apply the designated-region rule to
an event whose `ReportabilityResult.monitored_standard` is set: a standard has
no event location. Every other event, including every other normative change,
is unchanged.

**Report and Delivery.** Unchanged. Monitored updates of month M appear in
「規範及標準動態」 of the weekly report that carries M's check and travel with it
through RC-55 to the same mailing list. There is no second report, message,
list, ledger, schedule or state.

**Golden.** `golden/monitored_standards_cases.json` v2 (MS01 to MS15) runs Scope,
Temporal and Reportability through the production owners. The cases cover:
* monitored new edition, draft, national amendment (RC-61: no longer a
  monitored change), an amendment with no
  urban-rail wording, and a publication outside the designated regions;
* a procurement citation, a mention in guidance, a regulation making
  compliance mandatory, another standard's revision, and city ordinances with
  and without an urban-rail tie;
* a deployment tested to a standard, and an article that only mentions a
  standard;
* the same notice in an ordinary week, and a next-month change in this month's
  check.

The region exemption is executed on the RC-28 region fixtures. G69 to G74 are
unchanged from RC-58.

**Known discovery limit (2026-11-05 replay of July 2026; observation, no rule
change).** Replay run 41942587859 (period 2026-07-27..08-02, main 261d7d5)
correctly planned and attempted the July check: 63 identifier requests bounded
to 2026-07-01..07-31, with 0 failures. It found no candidate for IEC 61373:2026
(edition 3, released 2026-07-17, replacing the 2010 edition). The earliest
failure stage is Search provider retrieval, and the evidence is as follows.
* Re-running the production requests for July returns no item naming
  IEC 61373.
* Narrower queries (`"IEC 61373"`, `"IEC 61373:2026"`, `"61373"`) also return
  0 for July.
* Without a date bound, Google News holds only product articles that cite the
  standard.

The publication is recorded in standards catalogues (the issuing body's store
and listing, distributors, national bodies), which a news index does not carry.
This applies to all 27 standards: a formal lifecycle change reaches discovery
only when news or trade press covers it. Closing the gap needs a second,
non-news discovery source for standards catalogues. No compliant keyless,
cross-body source was found:
* a keyless web-search RSS forbids this use in its terms;
* HTML search scraping was ruled out;
* IEC's monthly "Just Published" listing is rendered client-side and covers
  IEC only.

Adding a source would amend the provider vocabulary (section C, Phase 2B-A) and
the Evidence rules for catalogue records. It needs the user's choice of source
and any licence or credentials, so it is recorded as
MONITORED_STANDARDS_CATALOGUE_SOURCE = BLOCKED_EXTERNAL_DECISION.

```text
MONITORED_STANDARDS_CHECK = ONCE PER CALENDAR MONTH (report period containing the month's last day; covers that month)
MONITORED_STANDARDS_CADENCE_OWNER = monitored_standards.monitored_check_month (pure function of the report period)
MONITORED_STANDARD_LIFECYCLE_OWNER = ScopeClassifier (scope_semantic_proposal, second request kind)
MONITORED_STANDARD_SCOPE_BASIS = MONITORED_STANDARD + PROVEN_FORMAL_LIFECYCLE_CHANGE ONLY
MONITORED_STANDARD_DATE_WINDOW = CHECK MONTH (TemporalRule)
MONITORED_STANDARD_REGION_RULE = NOT APPLIED (ReportService, only when ReportabilityResult.monitored_standard is set)
MONITORED_STANDARDS_STATE = NONE
MONITORED_STANDARDS_CATALOGUE_SOURCE = PHASE 1 BY RC-60 (section A.44): 10 of 27 read from official catalogues; the other 17 remain news-only
```

### A.44 RC-60 Official standards catalogue records, phase 1 (2026-11-05, user-approved)

**Requirement (user, 2026-11-05).** The monthly check must find formal
lifecycle changes of the monitored standards from their issuing bodies'
official catalogues, not only from news. Phase 1 covers the standards whose
official record can be read lawfully and automatically. The 27-standard list
stays the only scope: nothing is removed, replaced or added. NFPA 258, EN 50128
(revised by EN 50716:2023), UIC 860-0, IEC 60076 and IEC 60332-1 stay on the
list as open Domain findings.

**Root cause addressed.** In the July 2026 replay (section A.43, REPORT section
63) the check ran correctly, but IEC 61373:2026 (2026-07-17) never became a
Candidate: Google News carries no item about it. The earliest failure was the
discovery source, which was news only.

**Owners.**
* **Search (discovery only).** `SearchProviderId.STANDARDS_CATALOGUE` is a
  second provider beside `google_news_rss`. It is a parallel discovery lane,
  not a fallback for news.
  * In a monthly check, SearchPlanner adds one plan item per configured record,
    bounded to the check month.
  * `StandardsCatalogueProvider` makes one request per item and follows
    redirects only within that source's own hosts, at most 3. It identifies
    itself honestly (`Weekly-report-v2-Search/1.0`) and never imitates a
    browser.
  * It returns as discovery results the record's lifecycle entries dated inside
    the window, plus an undated superseding edition the record names.
  * A refusal, a changed layout or an unreadable record is a disclosed
    technical failure, never a result.
  * Catalogue items are not tied to a news market, so the plan's market
    coverage applies only to Google News items. Weekly plans contain no
    catalogue item.
* **Data.** `monitored_standards.json` gains `catalogue_records`, which gives
  each configured standard's source and locator. Each of the 27 is either
  configured or listed under `not_configured` with its reason, exactly once.
  The list itself, its V1 digest and the identifier lane are unchanged.
* **Evidence (EvidenceService, the only owner).** A Candidate whose URL is an
  official record page of a configured source is assessed from that record's
  own fields, not as a news article. The four `EVIDENCE_READY` conditions hold
  or fail closed:
  * Source Resolved: the record page itself.
  * Source-to-Candidate Match: the Candidate is that exact record, and the
    fetched URL must equal it, otherwise `SOURCE_PAGE_MISMATCH`.
  * Substantive Content and Factual Substance: the record's reference, title,
    dated lifecycle entry, edition, status and the issuing body's description,
    written with the page's own labels; an unreadable record is
    `INSUFFICIENT_SUBSTANCE` (gate `CATALOGUE_RECORD`).

  The source type is `official_standards_catalogue`. The record's date is its
  `ORIGINAL_PUBLICATION` fact (IEC "Publication date", IEEE "Published"). The
  region is `NOT_STATED`, because a catalogue record states no event
  location. No helper call is made at this stage.
* **Unchanged.** ScopeClassifier (RC-59 monitored basis), TemporalRule (check
  month), Event Identity, Classifier, Taxonomy, Reportability, the region rule,
  Writer, Validator, ReportService, Delivery, the schedule and the
  subscription. The catalogue modules import none of these owners. No state is
  kept: every entry carries its own date.

**Phase 1 coverage, as verified live with the production client on
2026-11-05.**
* Configured (10): IEC 61373, 62271-100, 62271-102, 60947-1, 60850, 60754-1,
  60754-2, 60076-11 and 62695 (IEC webstore), and IEEE 1474.1 (IEEE SA).
* Not configured (17):
  * EN 9: the CEN-CENELEC robots.txt disallows automated access.
  * ASTM E119 and E662: ASTM's CDN refuses the production client with HTTP
    403. The feasibility probe had succeeded only with a browser user-agent,
    which production must not imitate.
  * NFPA 70 and 130: the records state edition years without dates.
  * NFPA 258: withdrawn in 2006.
  * UIC 860-0: no locatable record.
  * IEC 60076: a series of about 20 parts.
  * IEC 60332-1: withdrawn in 2004 and split into three parts.

These 17 remain news-only.

**Acceptance.**
* Blind replay of the July 2026 check through `ProductionRunner` with no
  Delivery, executing the production plan's 12 catalogue items as they were
  before ASTM was removed (two ASTM technical failures). It ran Search,
  Candidate (the IEC record 68999), Evidence (READY), Scope (IN_SCOPE, monitored
  basis, new edition), Temporal (2026-07-17 valid), Category (規範變動),
  Taxonomy (電聯車) and Reportability (REPORTABLE, monitored standard
  IEC 61373), and produced one event in 「規範及標準動態」. It used 6 paid
  helper calls.
* False positives: the 10 records fetched once each and replayed for every
  month from 2025-08 to 2026-10 produce exactly one Candidate, IEC 61373:2026
  in July.

```text
SEARCH_PROVIDERS = google_news_rss (weekly and monthly), standards_catalogue (monthly check only)
STANDARDS_CATALOGUE_SOURCES = iec_webstore, ieee_sa
STANDARDS_CATALOGUE_COVERAGE = 10 of 27 (phase 1)
CATALOGUE_EVIDENCE_OWNER = EvidenceService (official record fields; no helper)
CATALOGUE_CLIENT = HONEST USER-AGENT; NO BROWSER IMITATION; SAME-SOURCE REDIRECTS ONLY (<= 3)
```

### A.45 RC-61 Adoption by another body is not a change of a monitored standard (2026-11-05, user-approved Domain Rule)

**Requirement (user).**
* A monitored standard changes only when its own issuing body changes it:
  IEC for an IEC identifier, CEN or CENELEC for an EN identifier, and NFPA,
  ASTM, IEEE or UIC for theirs.
* Another standards body publishing its adoption of the standard is not a
  change of it, and is not a second update of the same standard:
  * a national adoption, such as BS EN, DIN EN or NF EN;
  * a regional adoption, such as CENELEC publishing EN IEC 61373 as its
    adoption of IEC 61373.
* This holds even when the adoption has its own number, date, amendment or
  corrigendum.
* An EN identifier still changes when CEN or CENELEC itself changes it.

**Root cause addressed.** The user decided this on 2026-11-05 (Q3 of the
catalogue source review), but the decision was recorded only in the
non-binding draft `docs/MONITORED_STANDARDS_SOURCE_OPTIONS_DRAFT.md`. The
binding text kept the opposite rule:
* section A.42 step 2 and section A.43 Scope step 1 ("new edition or revision
  (including formal national adoption)");
* `docs/SCOPE_CONTRACT.md` section 5.1;
* the production Scope prompt `scope-monitored-standard-v1`;
* Golden MS09.

As a result, a report of BS EN IEC 61373:2026 (BSI, 2026-09-30) would have
been reported as a second IEC 61373 update.

**Owner and change.** ScopeClassifier stays the only owner of the
monitored-standard lifecycle fact (section A.43).
* Prompt `scope-monitored-standard-v2` drops "including its formal national
  adoption" and "or by a body formally adopting it".
* It names the issuing body for each identifier prefix and states that a
  national or regional adoption is not a change.
* The schema, the request, the Python citation check and the basis are
  unchanged.
* Python adds no issuer rule or prefix list. As before, the helper proposes
  the lifecycle fact and Python validates the citation.

**Unchanged.** The 27-standard list, Search (including the catalogue lane,
which reads only the issuing body's own records), Evidence, Temporal,
Category, Taxonomy, Reportability, the region rule, Report and Delivery. An
adoption that the monitored basis does not accept is left to the ordinary
Scope rules, as any null answer is.

**Golden** (`golden/monitored_standards_cases.json` v3).
* MS09 keeps its Evidence, a BSI amendment to BS EN 50122-2. Its expected
  outcome follows this Domain Rule: it is not a monitored change, ordinary
  Scope decides (out of scope), and it is not in 「規範及標準動態」.
* MS11 keeps its Evidence, CENELEC in Brussels making a new IEC 60076-11
  edition available. CENELEC is not IEC's issuing body, so this is not a
  monitored change, and ordinary Scope decides (out of scope).
* MS16: CENELEC in Brussels itself publishes amendment A1 to EN 50122-2. This
  is a monitored change and REPORTABLE. It now carries the criterion that MS11
  carried: an issuing body outside the 20 designated regions is still
  reported.
* MS17: BSI publishes the UK adoption BS EN IEC 61373:2026. This is not a
  change.
* MS18: CENELEC publishes EN IEC 61373:2026, the regional adoption. This is
  not a change.

```text
MONITORED_STANDARD_CHANGE_BODY = THE IDENTIFIED STANDARD'S OWN ISSUING BODY
NATIONAL_OR_REGIONAL_ADOPTION = NOT A CHANGE OF THE MONITORED STANDARD
SCOPE_MONITORED_STANDARD_PROMPT = scope-monitored-standard-v2
```

### A.46 RC-62 Exact ownership of monitored identifiers; explicit family coverage (2026-11-05, user-approved Domain Rule)

**Requirement (user, D1).**
* A series-level monitored identifier does not automatically cover all of its
  numbered parts.
* It represents a monitored family. Which numbered parts the family contains
  is defined only by the authoritative monitored-standards configuration. It
  is never derived from a prefix, a numbering pattern or the matcher.
* A numbered part that is listed as its own monitored identifier owns itself,
  and its parent must not also own it:
  * IEC 60076-11 is owned by IEC 60076-11, never by IEC 60076;
  * EN 50122-2 is owned by EN 50122-2, never by EN 50122.
* A numbered part that the parent's coverage does not include, and that is not
  listed itself, is not a monitored lifecycle update just because its number
  begins with the parent's.
* Whether IEC 60332-1 covers -1-1, -1-2 and -1-3 is likewise defined only by
  its family coverage.

**Root cause addressed.** Section A.42 let "a part, edition or year" follow an
identifier, so the matcher derived coverage from numbering. ScopeClassifier
uses that matcher for both monitored decisions:
* the identifiers it supplies to the helper;
* the citation check.

So in the live news lane:
* "EN 50122-2 A1" offered both EN 50122 and EN 50122-2, leaving attribution
  to the helper;
* "IEC 60076-5" or "EN 50126-1" would have been accepted as an update of the
  parent, although no coverage was ever defined.

**Owner and change.**
* `monitored_standards.json` remains the single source of truth. It gains
  `family_coverage.families`, a mapping from a listed parent to the parts it
  owns.
* Validation enforces only single, explicit ownership. D1 sets no body or
  numbering condition on family membership.
  * A parent is a listed identifier.
  * A member is a well-formed identifier.
  * A member is not itself listed, because an explicit child owns itself.
  * A member belongs to one family only.
  * Every listed identifier and every member must read back as itself
    through the locator grammar below. Otherwise the configuration fails
    closed, because the publication could never be owned.
* No family is defined yet. The coverage of IEC 60076, IEC 60332-1, EN 50122
  and EN 50126 awaits the user's decision. Until then these entries own only
  their bare numbers, which have no current publication, so they report
  nothing.
* `monitored_standards.py` locates publication tokens and returns their
  owners:
  * a listed identifier owns exactly its own number;
  * a family part is owned by its parent;
  * nothing else is owned.
* Locator grammar: how a token's full publication number is read. It decides
  no coverage.
  * For the IEC, EN and UIC prefixes, every "-<digits>" segment belongs to the
    number.
  * For every other prefix, a hyphen after the number starts an edition or
    year ("ASTM E119-24", "IEEE 1474.1-2025").
  * An edition, year, amendment or corrigendum after the full number does not
    change the publication ("EN 50122-2:2010/A1").
* Basis for the grammar:
  * The official catalogue records in the RC-60 fixtures write the year after
    a colon for IEC ("IEC 61373:2010/COR1:2011") and after a hyphen for IEEE
    ("IEEE 1474.1-2025").
  * For EN, UIC, ASTM and NFPA the grammar is assumed, not evidenced in this
    repository.
* Hyphen year (user decision, 2026-11-06): a final "-YYYY" (four digits) may
  be the edition year.
  * The full number is tried first, so an explicitly configured publication
    keeps its own number.
  * Only when the full number has no owner is the final "-YYYY" read as a
    year. So "IEC 61373-2010" is IEC 61373, "EN 50129-2018" is EN 50129, and
    "IEC 60076-11-2018" is IEC 60076-11.
  * Removing the year never creates coverage. A part before it still needs its
    own owner, so "EN 50126-1-2017" stays unowned until EN 50126's family
    lists EN 50126-1.
  * No date range or body condition is set. For prefixes without hyphenated
    parts the hyphen already starts an edition or year.
  * Disclosed residual: an unconfigured four-digit part directly under a listed
    identifier would be read as that identifier's year. None is known for the
    27 identifiers, and no range is added to prevent it.
* ScopeClassifier's two call sites are unchanged and now receive owners, so
  a parent is never offered for an explicit child.

**Unchanged.**
* The 27-standard list and its V1 digest.
* Search: the identifier queries still discover freely, because a search hit
  decides nothing. The 10 catalogue records are also unchanged.
* The Scope prompt and schema, RC-61, Temporal, Category, Taxonomy,
  Reportability, the region rule, Report and Delivery.
* Event Dedup is not asked to resolve overlap. Each publication has at most
  one owner before Scope.

**Golden** (`golden/monitored_standards_cases.json` v4).
* MS19: IEC publishes a new edition of IEC 60076-5. No family coverage lists
  it, so it is not a monitored change, and the monitored question is not
  asked.
* MS20: IEC amends IEC 60332-1-2. The outcome is the same.
* MS16 now also locks that only EN 50122-2 is supplied for its Evidence.
* The two matcher-mechanism tests that encoded the superseded prefix rule are
  updated: "EN 50126-1:2025" now resolves to no owner, and
  "BS EN 50122-2:2010 A1" resolves to EN 50122-2 only.

**Family coverage status (2026-11-06; documentation, not production state).**
No family can be defined from authoritative evidence.

The production state is unchanged: `family_coverage.families` stays empty.
All four series entries own only their own numbers and fail closed. That
outcome needs no further mechanism; this paragraph only records why the
Domain decisions remain open.

The only possible bases are each issuing body's structure for the number:
* IEC 60076: about 20 parts and an all-parts SER pack;
* IEC 60332-1: withdrawn in 2004 and split into -1-1, -1-2 and -1-3;
* EN 50122: parts -1, -2 and -3;
* EN 50126: EN 50126:1999 replaced by -1 and -2 in 2017.

D1 excludes each of these as coverage: a series by default, numbering, and a
split or successor. Neither the repository nor the V1 literal, which is a frozen
reference holding identifiers only, records which parts were meant.

Earliest root cause, the same for all four: the monitored list states no
product scope for these series entries, so only the list owner can define it.

| Entry | Final state | Earliest root cause | Also limited by |
| --- | --- | --- | --- |
| IEC 60076 | empty family; owns "IEC 60076" only, never its SER pack | which parts are monitored is an undecided product-scope decision | none |
| IEC 60332-1 | empty family; owns the publication withdrawn in 2004, so it can no longer change | following the split parts is an undecided Domain decision | none |
| EN 50122 | empty family; EN 50122-2 owns itself | whether -1 and/or -3 are monitored is undecided | CEN-CENELEC catalogue robots-blocked (RC-60); news only |
| EN 50126 | empty family; owns "EN 50126" only | following the 2017 successor parts is undecided | CEN-CENELEC catalogue robots-blocked (RC-60); news only |

Golden v5 adds:
* MS21: CENELEC revises EN 50126-1, which is not monitored.
* MS22: CENELEC amends EN 50122-1, the sibling of the explicit child, which is
  not monitored.

These lock existing D1 outcomes and add no rule. With MS19 (IEC 60076-5) and
MS20 (IEC 60332-1-2), every series entry's fail-closed outcome is locked.
Defining a family later is a data-only change in `families`, and the user's
decision must name its parts.

**Series packs (resolved 2026-11-06).** A new IEC SER pack is not a lifecycle
change of the identifier its designation carries. A pack owns nothing; a part
it contains is monitored only through that part's own owner.

Evidence:
* IEC defines SER on its value-added products page: "Series is a package which
  contains all the official publications and VAPs within an IEC International
  Standards (i.e. all of the parts)". It is sold at a discounted rate, and its
  maintenance follows the addition, replacement and withdrawal of those
  publications.
* IEC's catalogue record "IEC 60332:2026 SER" ("ALL PARTS"; "This pack
  contains the following:" the published parts) is one such pack. Its year
  advanced because a part (IEC 60332-1-2:2025) changed.

Reasoning from existing rules (no new Domain Rule):
* A pack is a priced bundle of other publications, not a standard. A new pack
  designation only reflects changes to its contents.
* Section A.42 counts only a formal lifecycle change of a monitored standard
  itself.
* D1 forbids a series identifier from covering its parts by default.
  Accepting a pack re-issue as an IEC 60076 update would monitor every part
  indirectly.

Owner: the locator in `monitored_standards.py`, which already decides which
publication a text names. A designation followed by the designator "SER" names
a Series package and gets no owner, so ScopeClassifier never asks the
monitored question for it.
* A part named in the same text is located as usual (Golden MS24).
* Edition designators of a single publication (CSV, CMV, RLV) keep their
  owner; the recall test covers them for all 27 identifiers.
* The only listed identifier with packs under its own number is IEC 60076.
  The IEC 60332 pack is numbered 60332, not 60332-1.
* Only SER is a package designator. IEC's value-added products page does not
  define "OC" (the only record found is the Standards Council of Canada's
  listing of "IEC 60076:2015 OC" as an online subscription). So "OC" gets no
  special handling: ordinary exact ownership applies, and the Scope question
  decides it like any other text naming IEC 60076. IEC's PAC (two versions of
  one publication) and CSV, CMV, RLV and EXV are versions of a single
  publication and keep its owner.

Golden v6 adds:
* MS23: a new IEC 60076:2026 SER pack, which is not monitored.
* MS24: IEC 60076-11 changes and the pack containing it is mentioned; it is
  reported as IEC 60076-11.

```text
MONITORED_IDENTIFIER_OWNERSHIP = EXACT PUBLICATION NUMBER, PLUS CONFIGURED FAMILY PARTS
FAMILY_MEMBERSHIP_CONDITIONS = SINGLE EXPLICIT OWNER ONLY (no body or numbering condition)
HYPHEN_YEAR_NOTATION = A FINAL -YYYY MAY BE THE EDITION YEAR; EXPLICIT PUBLICATION FIRST (user decision; no range or body condition)
FAMILY_COVERAGE_SOURCE = monitored_standards.json family_coverage (user decision; none defined)
SERIES_PACK_SER = OWNS NOTHING; NOT A LIFECYCLE CHANGE OF THE IDENTIFIER (sections A.42 and A.46; IEC value-added products definition)
OC_DESIGNATOR = NO SPECIAL HANDLING (no IEC definition found)
EXPLICIT_CHILD = OWNS ITSELF; NEVER A FAMILY MEMBER
NUMBERING_DERIVED_COVERAGE = FORBIDDEN
```

### A.47 RC-66 Offline review of Run 42186338279 and the November runs (2026-11-07, no paid calls)

Evidence: the artifacts of 19 GitHub Actions runs and the repository's own
records. The local round artifacts of section 70.1 (REPORT) are not on
GitHub. Detail: REPORT section 71.

* **Category (section L).** Prompt v6: one qualified definition and a closed
  set of actions. The failed predicate is now observable. Live is not
  validated.
* **Numeric grounding (section A.23).** A middle-dot-joined number has no
  reading. The Kyoto Validation FAIL was this numeric check, not a check of
  historical dates.
* **Scope (section A.4, A.11).**
  * Gaps are 11–17% of Scope requests in every run at v10–v13. They are
    spread over independent mechanisms: label copying in Korean and Latin
    scripts, and relation-to-focus consistency.
  * Rejected proposals were never kept, so per-gap causes are unknown.
  * Observation only: the selection audit (v3) keeps an IDs-only shape of
    each rejected proposal: statuses, relations, cited IDs, and the
    sentences that contain each label.
  * Predicates, prompt and decisions are unchanged.
* **Event Identity (section A.36).**
  * The confirmation separates records that state a shared occurrence and
    an activity marking it: Incheon in Run #34, 3 of 3; ABC Sydney.
  * R3 already places such a record with the records whose specific details
    it shares. The prompt does not say how that line applies in a
    confirmation.
  * A prompt change needs R7 first:
    `acceptance/event_identity/RC66_R7_MEASUREMENT_PACKAGE.md`, with a
    re-fetched corpus verified against the audit `content_sha256`.
  * Label L1 (Incheon, against the RC-42 decision) needs the user.
  * Unchanged: rules, prompt v10, schema, Golden.
* **Historical retrospective.** The Kyoto "this day" page states the 1997
  date only in its title, which is not Evidence. The current contract gives
  no owner a way to know the occurrence is historical.
  `BLOCKED_USER_DECISION: HISTORICAL_RETROSPECTIVE_DOMAIN_RULE`.
* **Writer.** The headline 「広島市」 breaks the existing naming rule. It is not
  fixed: a deterministic glyph rule would conflict with keeping complete
  original names (`BLOCKED_ARCHITECTURE_EXPANSION` if a name owner is
  wanted).
* **Invalid evidence.** The RC-64 R7 corpus (audit highlights) is marked
  `INVALID` in `rc64_r7_measurement.json`.
* **Secondary review (observation only).** Two observer fields explain stage
  losses that could not be traced:
  * Temporal `DATE_PROVENANCE_INVALID`: 16 of 124 candidates in Run #34. The
    selection audit now lists each candidate's source date-fact kinds.
  * `REGION_NOT_ESTABLISHED`: it dropped a world-first technology item. The
    audit now shows EvidenceService's resolution diagnostic.
  * Rules and reference data are unchanged.

* **Phase B cross-run audit (REPORT section 72; matrices in
  `acceptance/phase_b_audit/`).**
  * Event Identity confirmation over-splits through at least five
    mechanisms, not only the R3 mixed record. It is also the only guard
    against unrelated batch mega-groups. The R7 package is amended (its
    section 6).
  * Scope gaps do not repeat on the same Evidence: 0 of 96 repeated contents
    gap every time. They are content-dependent, probabilistic proposal
    inconsistencies.
  * Temporal `DATE_PROVENANCE_INVALID` is deterministic per host.
* **Open contract conflict (`BLOCKED_USER_DECISION`; not resolved here).**
  * Section N accepts "opening or construction of a line, extension or
    station" as a value path. The Reportability helper also lists
    `CONSTRUCTION_MILESTONE` and `DELIVERY_TEST_OR_COMMISSIONING`.
  * Section L (RC-63) makes construction stages and pre-opening tests
    `CATEGORY_UNRESOLVED`, which ends the Event Group before Reportability.
  * So those section N paths cannot be reached.
  * The user must say which section governs project steps.
  * The statement, ranking, statistics and feature classes are also held by
    both owners (section L RC-63, section N RC-20/25/27), with different
    outcomes.

* **Phase C rolling audit (REPORT section 73; decisions in
  `acceptance/USER_DECISION_PACKAGE.md`).** Existing rules applied, offline
  only:
  * geo-reference-v5 (the section A.22 rule: missing urban-rail cities of
    designated regions);
  * Writer prompt v9 (a shared dollar word in a CJK source is written with
    its sign) and the Validator reading 미국 달러 / 미 달러 as US dollars (both
    RC-29);
  * Writer prompt v10 (a kept Korean name is set off with 「」, RC-20).

  New evidence, not changed here:
  * Principal-document detection fails on every page of 160 of 175 hosts,
    including Yonhap and the specialist rail media Search queries on purpose.
  * `DATE_PROVENANCE_INVALID` hosts are site-wide failures. At least 22% of
    those pages show a visible dateline that no extractor reads.
  * 58% of `SEMANTIC_MATCH` rejections are READY in another run.

```text
RC66_STATUS = OFFLINE_ONLY; LIVE_ACCEPTANCE = NOT_RUN; RELEASE_READY = NO
SECTION_L_VS_N_PROJECT_STEPS = CONFLICT (BLOCKED_USER_DECISION)
GEOGRAPHIC_REFERENCE = geo-reference-v5 (RC-66)
SCOPE_PUBLISHED_FOCUS = CITED_SENTENCES_ONLY (BH-2: differs from the validated range; BLOCKED_VALIDATION_EVIDENCE, R7 arm M-F)
WRITER_PROMPT_VERSION = formal-report-writer-v10 (RC-66)
RC66_BLOCKED = PAID_VALIDATION (Category v6, Docomo predicate, EI R7) | USER_DECISION (drill Category, Incheon L1, historical retrospective)
```

### A.48 RC-67 User decisions D1 and D2; Writer covers only the focus occurrence (2026-11-16)

Evidence: scheduled Run 43791549550 (period 2026-11-09..15, `main`, Category
prompt v3) delivered 12 items. Six should not have been report items or sat
in a wrong section:
* a fire-brigade drill and a funding request under 技術新知;
* an opening-date forecast under 機電標案及採購動態;
* construction progress and a ridership record under 營運動態;
* two overlapping items on Daegu Line 3: the drill, and a feature on recent
  failures whose summary repeated the drill.

Event Identity merged every same-occurrence pair this run; no
same-occurrence duplicate reached the report. The overlap came from Category
and from the Writer.

User decisions (2026-11-16):
* **D1, project steps.** They have no Category-defining action, so they are
  not report items. Section L RC-63 stands and names more steps: funding or
  budget requests and decisions, cost increases, construction progress, and
  changes to or forecasts of an expected opening date. Of the section N path
  "opening or construction of a line, extension or station" only an actual
  passenger service opening (`OPERATIONAL_CHANGE`) remains reachable.
  Reportability's `CONSTRUCTION_MILESTONE` and
  `DELIVERY_TEST_OR_COMMISSIONING` are unreachable and stay in the schema
  unchanged. This resolves `SECTION_L_VS_N_PROJECT_STEPS`.
* **D2, drills.** A drill, exercise, rehearsal or training session has no
  Category-defining action under any Category, unless the Evidence reports an
  actual incident of its own.

Changes:
* Category prompt `category-principal-action-v7` (`_CATEGORY_GUIDANCE` is the
  only source). Schema, Python validation and the other owners are unchanged.
* Writer prompt `formal-report-writer-v11`: when the Evidence recounts
  several occurrences, every field covers only the event_focus occurrence and
  the others are not listed, counted or summarized. This applies the existing
  section A.14 Writer rule; no new owner.
* Golden G102 drill, G103 funding request, G104 opening-date forecast, all
  `NO_CATEGORY_DEFINING_ACTION`, in `category_boundary_manifest.json`.

Open (`BLOCKED_ARCHITECTURE_EXPANSION`): the user also decided that two
different events on the same line or project in one period become one report
item. They are different occurrences, so this is not Event Identity. It needs
a report-item owner between Ordering and the Writer, with its own design
approval.

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v7 (RC-67)
WRITER_PROMPT_VERSION = formal-report-writer-v11 (RC-67)
SECTION_L_VS_N_PROJECT_STEPS = RESOLVED (D1: no Category; only actual openings reach section N)
DRILL_OR_TRAINING_CATEGORY = NO_CATEGORY_DEFINING_ACTION (D2)
SAME_PROJECT_REPORT_ITEM_MERGE = USER_DECIDED; DESIGN PENDING (BLOCKED_ARCHITECTURE_EXPANSION)
```

### A.49 RC-68 Delivery acceptance tests, deployments and consequences in the Category guidance (2026-11-17)

Evidence: controlled Run 43995345298 (`ca68c4c`, prompt v7, period
2026-10-21..28, `send_email=false`), its `selection_audit.json`. Every error
below is a `CATEGORY_ASSIGNED` decision of the Classifier. The report section
is the fixed projection of CategoryId (RC-40/41), and Taxonomy does not move
an event between sections.

* **Rome, newly delivered trams: gauge and EMC tests (`evt_ecf4b31b`),
  技術新知 / `tram_testing`.** The guidance tied acceptance tests to "a line,
  station or depot before its opening". Acceptance tests of new vehicles on
  a running network were not covered. The open TECHNICAL_DEVELOPMENT line
  ("applied tests") then admitted them.
* **Lyon T10, signalling tests and switch works for a line not yet open
  (`evt_1d886cd7`), 營運動態 / `temporary_service_suspension`.** The Evidence
  adds that a running line was affected on the nights of the works. The
  project-step line allows "another listed principal action, such as ... a
  service change", and nothing said that a consequence is not a principal
  action. Golden G100 is the same case without that sentence.
* **Tokyo Metro, track-monitoring devices on a service train (`evt_669a2f39`)
  and Incheon, 5G Wi-Fi on all trains (`evt_4cac4286`), 營運動態.** The
  subtypes were `track_inspection_practice_change` and
  `passenger_wifi_service_launch`. The OPERATIONAL_CHANGE line listed
  unqualified "operating-practice changes" and "service openings". It did
  not say that a technology deployment stays TECHNICAL_DEVELOPMENT when it
  changes maintenance or gives passengers an amenity. G101 (5G on operating
  lines) and the RC-66 on-board rule already require TECHNICAL_DEVELOPMENT.
* **Bergamo.** Its candidates ended at Evidence (`LINK_RESOLUTION`) and never
  reached Category. Its treatment is the pre-opening rule (G93, G100).

Change: Category prompt `category-principal-action-v8` (`_CATEGORY_GUIDANCE`
is the only source). It applies section L and RC-63/RC-66/RC-67 and adds no
Category or Domain Rule. Schema, Python validation and the other owners are
unchanged.
* Newly delivered vehicles or equipment: clearance or gauge, compatibility
  (EMC included), commissioning, type, acceptance or homologation tests
  before entry into passenger service are project steps, also on a running
  network. A pilot or trial of a new technology itself stays
  TECHNICAL_DEVELOPMENT.
* OPERATIONAL_CHANGE: "changes to how the passenger service is operated"
  replaces "operating-practice changes". Putting a technology into use is a
  deployment (TECHNICAL_DEVELOPMENT), also when it changes maintenance,
  inspection or monitoring or gives an on-board or station amenity such as
  Wi-Fi. A passenger service opening of a new line, extension or fleet
  stays OPERATIONAL_CHANGE.
* Category follows the action the Evidence reports as its news. A service
  effect of a project step is not a separate principal action. A service
  change is principal only when the Evidence reports it as its news, such as
  a closure, suspension or timetable notice.

Golden: G105 delivery acceptance tests on a running network and G106
pre-opening tests with a service effect (both `NO_CATEGORY_DEFINING_ACTION`);
G107 track monitoring in service and G108 on-board 5G Wi-Fi
(`TECHNICAL_DEVELOPMENT`); G109 works-closure notice (`OPERATIONAL_CHANGE`, a
false-negative guard for the consequence rule). The Golden harness checks
the Python path with the expected answer; only Live runs show the helper's
behaviour.

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v8 (RC-68; Live validation pending)
DELIVERY_ACCEPTANCE_TESTS = PROJECT STEP (also on a running network)
TECHNOLOGY_DEPLOYMENT_CHANGING_MAINTENANCE_OR_AMENITY = TECHNICAL_DEVELOPMENT
CONSEQUENCE_OF_AN_ACTION = NOT A SEPARATE PRINCIPAL ACTION
```

### A.50 RC-69 Category exchange observation (2026-11-18, user-approved, observation only)

Finding (Run 44029407461, read-only audit): the Lyon T10 and Sydney M1
Category decisions could not be traced. The helper's proposal, cited
sentence IDs, raw subtype and the `action_facts` sent to Category were not
kept, so no replay could show the same input.

Observation added; no decision changes:
* **Writer.** The Classifier calls
  `category_observation.observe_category_exchange` at its existing exits,
  after its decision is fixed. An accepted or unresolved result keeps the
  record in `CategoryResult.provenance["semantic_exchange"]`. A rejected
  proposal, a helper-raised invalid response or a provider technical failure
  keeps it as the `category_exchange` attribute of the same exception object,
  which still becomes the same TechnicalGap. The decision path, the response
  validation, the prompt (`category-principal-action-v8`) and the schema are
  unchanged.
* **Carrier.** ReportApplication copies a gap's record into
  `category_gap_exchanges`.
* **Reader.** Only the selection audit (`selection-audit-v4`) reads it. It
  projects `events[].category_exchange` once per Event and adds only the
  TechnicalGap failure class to a NO_PROPOSAL record. No other module reads
  `CategoryResult.provenance`.
* **One schema for every path** (`category-exchange-observation-v1`):
  `semantic_request` (fingerprint, versions, guidance hash, sources,
  `action_facts`, unresolved claims, `input_exposure`), `provider_declared`
  (repository constants; `model_identifier` and `inference_parameters` are
  null for the MaiAgent Category adapter), `proposal` (enum values,
  `subtype_raw`, cited sentence IDs; null without a parseable proposal) and
  `validation` (`ACCEPTED` / `REJECTED` / `NO_PROPOSAL`, predicate, technical
  failure class, result state).
* **Failure isolation.** A builder failure yields `PARTIAL` or `UNAVAILABLE`
  and never changes a Category result, a TechnicalGap, the report or the exit
  status. A Category TechnicalGap whose failure carries no record is shown as
  `UNAVAILABLE` / `OBSERVATION_NOT_ATTACHED`; `null` means the Event never
  reached Category.
* **Size.** The builder and the audit use one measure, the compact canonical
  JSON length. The builder caps a record at 16,000 − 128 characters, leaving
  room for the failure class the audit adds; the audit's own cap is 16,000.
  An oversize record is replaced, not trimmed, by `UNAVAILABLE` / `SIZE_BOUND`.

Exposure (the repository and its run artifacts are public):
* The record holds IDs, hashes, allowlisted enum values, declared version
  identifiers, a raw subtype that passes the subtype policy, and only the short
  structured `action_facts` and unresolved-claim values that pass the value
  policy. Today production sends at most one `action_facts` key, `location`,
  a city value.
* Admitted values may be short fragments of source text, for example a city
  name. A complete source sentence and the article body are never recorded.
* **Value policy** (`action_facts`, claims): a string of at most 80 characters.
  It contains no control, format (zero-width, bidi), private-use, line- or
  paragraph-separator character and no space other than U+0020. It is not a
  complete source sentence and has no sentence break. It contains no URL,
  e-mail address, IP address, run of 8 or more digits, 24-character token
  run or secret keyword. Keys outside the `_action_facts` allowlist are
  withheld.
* **Subtype policy:** at most 128 characters, the same character, sentence
  and sensitive-pattern rules, and no 24-character run mixing letters and
  digits (snake_case subtypes stay readable).
* **Allowlists:** the proposal's `category_state`, `primary_category_id` and
  `category_resolution_reason`, the validation outcome, predicate and result
  state must be canonical members. Declared versions must be lowercase
  identifiers. The audit's failure class must be an upper-case identifier.
* Any other value keeps only `{withheld, sha256}` (`SIZE_BOUND`,
  `CONTENT_BOUND`, `KEY_NOT_ALLOWED`, `NOT_ALLOWLISTED`, `NOT_IDENTIFIER`).
  A withheld request value sets `input_exposure = WITHHELD`.
* Never recorded: complete Evidence sentences, the article body, guidance or
  prompt text, provider response bodies, chatbot IDs, API base, credentials
  and headers.
* The job-log echo step does not print the record.

Replay terminology:
* `semantic_request_fingerprint_sha256` is the SHA-256 of the canonical JSON
  of `CategorySemanticRequest.as_payload()`. It proves equality of the
  semantic request only, not of the final provider request.
* **Input-equivalent semantic replay:** the same fingerprint and the same
  prompt, message, schema and helper versions, with `input_exposure = FULL`.
* **Non-equivalent replay:** any mismatch or any withheld value.
* **Exact replay** would also need the platform-observed model identifier,
  provider and adapter deployment and all inference parameters. These are
  not observable (section L, Final Seal), so it is not achievable now.
* Provider nondeterminism remains: compliance is reported as a rate over n
  samples.

```text
CATEGORY_EXCHANGE_OBSERVATION = category-exchange-observation-v1 (RC-69; observer only)
SELECTION_AUDIT_VERSION = selection-audit-v4
CATEGORY_REPLAY_SCOPE = INPUT_EQUIVALENT_SEMANTIC_ONLY (exact replay not achievable)
CATEGORY_PROMPT_VERSION = category-principal-action-v8 (unchanged by RC-69)
```

## B. Authoritative Owners

下列 responsibility 必須各自具有明確且唯一的 authoritative owner：

* Region Registry
* Search Planner
* Candidate Normalizer
* Evidence Service
* Temporal Rule
* Scope Classifier
* Event Identity
* Classifier
* E&M Taxonomy
* Selector / Reportability
* MaiAgent Writer
* Validator
* Link Safety（RC-93，§A.74：只擁有本次查詢的 Safe Browsing 判定）
* Report Service
* Delivery Service
* Debug Service

Owner module 名稱未來可調整，但 responsibility 不得重疊。若新增 owner、拆分 owner 或合併 owner 會改變 decision responsibility，必須先確認本 Contract 的 architecture guard。

## C. Core Pipeline

正式 pipeline：

```text
Config
→ Search / Retrieval
→ Canonical Candidate
→ Authoritative Evidence
→ Scope + Date
→ Event Dedup
→ Category + E&M Taxonomy
→ Reportability + Ordering
→ MaiAgent
→ Validation
→ Link Safety（RC-93，§A.74）
→ Report Assembly
→ PDF / Email / Debug
```

Pipeline 原則只能向前。Downstream 不得回頭修改 upstream decision，也不得在 upstream reject 後以 rescue、backfill 或 fallback 將其救回。

## Entry Point Contract

本章是對既有 Single Owner、UI Contract、GitHub Actions orchestration 與 shared core pipeline 的 documentation-only clarification，不新增 Domain Owner 或新的 Domain Rule。

Production 可以有多個 entry point，但 Domain Logic 只能有一套：

```text
weekly.yml
→ main.py
→ shared production core workflow
```

以及：

```text
streamlit_app.py
→ shared production core workflow
```

正式規則：

1. Production 可以有多個 entry point，但 Domain Logic 只能有一套。
2. `main.py` 是 GitHub Actions / automation 的正式程式入口，也是 CLI entry point。
3. `streamlit_app.py` 是人工操作與展示入口，也是 interactive UI entry point。
4. 兩個 entry point 必須呼叫同一套 shared production core workflow。
5. 兩者不得各自實作或重新推導 Search、Evidence、Scope、Date、Event Dedup、Category、E&M Taxonomy、Reportability、MaiAgent workflow、Validation 或 Report Assembly。
6. GitHub Actions 只負責 orchestration，不得持有 Domain Decision 或建立另一套 domain logic。
7. Streamlit 只負責 UI / manual operations，不得持有 Domain Decision。
8. 禁止 CLI-specific Domain Logic、Streamlit-specific Domain Logic、GitHub Actions-specific eligibility rules、UI-specific fallback 與 UI-specific rescue。
9. 在相同 Run Config 與相同外部輸入條件下，`main.py` 與 `streamlit_app.py` 應透過 shared core workflow 得到相同 Domain Outcome。

Entry point 可以不同，Production Domain Logic 只能有一套。任何 entry point-specific workaround 都不得成為第二個 owner 或第二套 source of truth。

### A.51 RC-70 Road collisions need a derailment; persons struck need a rail system cause; specialist media source probe (2026-11-19)

Evidence: Run 44429652572 (2026-07-01..11-19, branch
`quality/report-dedup-20261116`, 55 items). About 10 of the 25 incident items
were tram or light-rail collisions with cars, trucks, buses or pedestrians.

* **User decision (2026-11-19, extends RC-20 and section N).** A collision
  between a tram or light-rail vehicle and a road user is REPORTABLE only when
  the Evidence reports that the rail vehicle derailed. Injuries, deaths,
  damage, a service suspension or a police investigation alone do not make it
  REPORTABLE. A rail safety measure adopted in response is its own occurrence
  and is judged under the other value paths.
* **User decision (2026-11-19).** A person struck by a train or entering the
  track (trespass, suicide or attempt, a fall or deliberate entry from the
  platform) is NOT_REPORTABLE, even with deaths, injuries or a suspension,
  unless the Evidence states a cause in the rail system itself: a failure of
  its own equipment (signal or train control, platform screen door or train
  door) or an operating error by its staff (driver, dispatcher, station staff).
  "Track intrusion" is removed from the incident examples.
* Reportability prompt `reportability-principal-body-v8`. Schema, Python
  validation and the other owners are unchanged.
* **Observation only.** `scripts/source_host_probe.py` and the manual-only
  `source_probe` workflow input print EvidenceService's own fetch status,
  structural assessment and page HTML for specialist rail media hosts (Railway
  Gazette, Railway PRO, Railway-News, Mass Transit, IRJ, Urban Transport
  Magazine, Global Railway Review). In this run about 75 of their candidates
  ended at Evidence (`FETCH_TRANSPORT`, `PRINCIPAL_DOCUMENT`) or Temporal
  (`DATE_PROVENANCE_INVALID`), none reached the report. The probe makes no
  MaiAgent call and takes no production decision.

```text
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v8 (RC-70)
ROAD_COLLISION_REPORTABLE_ONLY_WITH = DERAILMENT (RC-70, user decision)
PERSON_STRUCK_REPORTABLE_ONLY_WITH = STATED RAIL EQUIPMENT FAILURE OR STAFF OPERATING ERROR (RC-70, user decision)
SOURCE_HOST_PROBE = OBSERVATION_ONLY (manual dispatch)
```

### A.52 RC-71 Principal-document detection on specialist rail media pages (2026-11-19)

Evidence: the RC-70 source probe (workflow run 44450962940, `source_probe`
only: no MaiAgent call, no report) fetched the specialist media pages that
ended at `PRINCIPAL_DOCUMENT` in Run 44429652572. Three pages fetched with
status 200 and were assessed `PRINCIPAL_DOCUMENT_AMBIGUOUS` with no body; the
page HTML restored offline reproduced each result exactly and showed three
different structural causes. The fixes are in `evidence_document.py`
(EvidenceService's structural owner; `docs/EVIDENCE_STRUCTURAL_DOCUMENT.md`
§6, §10, §11) and use only structural relationships: no publisher selector,
class name, phrase, count or text-similarity rule.

* **Related documents outside the single principal article (§6).** When
  exactly one principal article is established in the main region, a
  collection that neither contains it nor lies inside it is a set of related
  documents outside the principal document and no longer makes the page a
  listing. A collection that contains the article, or lies inside it, still
  counts, and a page without a principal article is judged as before.
* **The same headline stated twice (§11).** Repeating the same `<title>`,
  `og:title` or `twitter:title` value (a template and an SEO plugin) is one
  fact stated twice, not a conflict; differing values still make the page
  ambiguous. Only equality of the page's own metadata values is compared; no
  Candidate text is compared.
* **Interactive widgets are not document units (§10).** For the
  generic-sibling-unit rule, text owned only by hyperlinks, forms and
  interactive controls is not prose, so a newsletter form or a share block
  inside the article is not a competing document-shaped unit. Collections and
  explicit units are unchanged.
* **Structured dates outside the head (§17).** Global Railway Review articles
  ended at `DATE_PROVENANCE_INVALID` with no date fact although each carries a
  schema.org `Article` with `datePublished` and a `mainEntityOfPage` equal to
  the page URL: the block is a direct child of `<body>` and only `<head>`
  blocks were read. A JSON-LD block outside the head is now read too; it yields
  date facts only through the entity's own resource identity (an identity that
  is not this resource gives none), so its position is not an ownership
  signal, and blocks inside excluded regions (navigation, complementary,
  footer, comments) are ignored. Temporal is unchanged and receives the same
  fact kinds as for head blocks. Other hosts that end at
  `DATE_PROVENANCE_INVALID` were not re-assessed.
* **Link-only `<h1>` widget headings (user proposal, 2026-11-19, tried, not
  adopted).** An `<h1>` whose enclosing block holds nothing but links, forms and
  controls is not a document headline. It resolved the "You May Also Like"
  block but not "Related": that block also holds short non-link labels
  (company names) beside each linked title, so it is not link-only. Relaxing
  the rule for labels beside links was ruled out by the user.
* **Declared document headline (user decision, 2026-11-19, §11, §17).** When a
  page has several competing `<h1>` elements, the publisher's own structured
  data may name the document's `<h1>`, the same kind of evidence as a unique
  schema.org `articleBody` (RC-13). All of these must hold, otherwise nothing is
  resolved and the page stays ambiguous: (1) the page has exactly one JSON-LD
  entity of type `Article` or `NewsArticle` (outside excluded regions); (2)
  every resource identity that entity declares (`@id`, `url`,
  `mainEntityOfPage`) is this resource, by the same resource-identity check
  used for date facts; (3) its `headline`, with only whitespace normalised,
  equals the text of exactly one `<h1>` on the page, and that `<h1>` is one of
  the principal `<h1>` candidates. When it holds, that `<h1>` is the document
  headline and the other `<h1>` elements neither compete nor become
  document-level headlines. Equality only: no fuzzy match, no similarity score,
  no Candidate text. Collection and article rules run first, so a listing stays
  a listing. Known limit: when the widget block also carries non-link labels,
  its short texts can remain in the body after the article text.
* **`rail_trade_press` site list (user decision, 2026-11-19; the query text
  stays broad, see §A.6).** Evidence: Run 44429652572 and three probe runs.
  Removed: Railway PRO, Railway Gazette and IRJ (44 of 44 candidates ended at
  `FETCH_TRANSPORT`, CDN HTTP 403 from the GitHub runner; a later probe did
  receive HTTP 200 once from `railwaygazette.com`, so the block is not
  constant, but the run result stands), `railtech.com` (redirects to
  `railwaygazette.com`) and `intelligenttransport.com` (redirects to
  `globalrailwayreview.com`, already listed). Added: `railway.supply` and
  `railtechnologymagazine.com` (Evidence READY in that run). Kept:
  `globalrailwayreview.com`, `urban-transport-magazine.com`,
  `railway-news.com`, `masstransitmag.com`, `railway-technology.com`
  (fetchable, but its article page still ends ambiguous because collections
  sit inside the article). `uktram.org` is not added by decision. The two
  requests stay; the configuration version is unchanged.
* **Not changed (external).** Railway PRO, Railway Gazette and the
  International Railway Journal answered every request in the first two probes,
  including a browser-like one, with HTTP 403 from the CDN's bot protection (the
  third probe once received 200 from `railwaygazette.com`); their RSS feeds are 403 or
  carry no full text. Python cannot fix this and the protection is not bypassed.
* **Observation.** The probe now passes the resource-identity checker that
  EvidenceService passes, so it shows the date facts the production assessment
  extracts, and lists the raw date-bearing markup of each page. The earlier
  "no date facts" for Railway-News and Urban Transport Magazine pages was a
  probe artefact; for Global Railway Review it was real (see above).
* Search, Scope, Temporal, Category, Reportability, Writer, Validation and
  Delivery are unchanged. Tests: `tests/test_evidence_principal_rc71.py`.

```text
EVIDENCE_STRUCTURAL_REVISION = RC-71
```

### A.53 RC-72 Google News health gate rule and recall-test workflow (2026-11-19, user decision)

Domain Rule (user decision 2026-11-19). The Google News RSS health check runs
six probes of the Search plan (since RC-96, section A.77, of the plan of the
period being reported):

* PASS requires at least four successful probes **and** every failed probe
  failing with the Search technical failure class `RATE_LIMIT` (HTTP 429). A
  failure of any other class (`NETWORK`, `TIMEOUT`, `AUTHENTICATION`,
  `INVALID_RESPONSE` including an unparsable response or a non-429 HTTP error,
  `UNKNOWN`) makes the set FAIL, whatever the number of successes.
* A set that does not PASS is not final: wait 45 minutes (2,700 seconds) and
  run **all six** probes once more. The second set decides; it is judged by the
  same rule. There is no third set. A final FAIL is disclosed (the gate prints
  both attempts) and the job fails.

Owner: `production_runner.GoogleNewsHealthCheck` (`run` judges one set, `run_gated`
adds the single retry). `scripts/google_news_health_check.py` and every
workflow job use it; no second copy of the rule exists. The health check only
observes Google News availability; it decides no Search, Evidence, Scope,
Category or Reportability outcome and the probes, plan and provider are
unchanged. The earlier rule (all six succeed, no retry) is replaced.

Recall test (orchestration only). `weekly-report.yml` gains the manual inputs
`recall_periods` (`START:END,START:END`, at most eight, validated by
`scripts/recall_matrix.py`) and `recall_wait_first`, and the `recall-test` job:

* one matrix entry per period with `max-parallel: 1` and `fail-fast: false`
  (periods run in order, one failure does not stop the others); every period
  after the first, and the first too when `recall_wait_first` is set, waits
  3,600 seconds before its health check, to avoid Google News rate limiting;
* each period runs the same `python main.py` production CLI with that period's
  start and end dates (no second workflow, no domain logic in the workflow),
  the RC-72 health gate first;
* the job pins `LIVE_EMAIL_SEND=0` and receives only the four MaiAgent secrets:
  no SMTP, recipient or delivery-ledger secret, so it cannot send mail
  (`tests/test_recall_workflow_rc72.py` locks this);
* each period prints the report Markdown and every candidate (title, publisher,
  terminal stage, terminal reason, Category when its Event reached one; copied
  from `selection_audit.json` by `scripts/recall_candidates.py`, observation
  only) to the job log, and uploads `recall-<start>_<end>-<run_id>`.

Delivery (RC-55), the reporting week (RC-56), the schedule and the production
job are unchanged. Tests: `tests/test_health_gate_rc72.py`,
`tests/test_recall_workflow_rc72.py`.

```text
HEALTH_MIN_SUCCESS_COUNT = 4
HEALTH_TOLERATED_FAILURE_CLASS = RATE_LIMIT
HEALTH_RETRY_WAIT_SECONDS = 2700
HEALTH_GATE_ATTEMPTS = 2
RECALL_TEST_EMAIL = NEVER (LIVE_EMAIL_SEND=0, no SMTP or ledger secret)
```

### A.54 RC-73 Workflow concurrency on the jobs that need it (2026-11-19, user decision)

The `concurrency` declaration (group `weekly-report-production`,
`cancel-in-progress: false`) moves from the workflow to the two jobs that call
Google News and MaiAgent, `production` and `recall-test`, which keep one shared
group. The jobs that touch neither (`offline-regression`, `recall-plan`,
`source-probe`, `delivery-check`) no longer queue behind a long recall test.
Production and recall-test jobs still never overlap. No Domain rule, secret or
input changes; `tests/test_workflow_concurrency_rc73.py` locks the placement.
RC-96 (section A.77) renames the group and keeps every waiting job (`queue: max`).

### A.55 RC-74 Named-month source dates; trade-press site list (2026-11-19, user decision)

* **TemporalRule parsing only.** A source date fact written with an English
  month name is read as the source wrote it: an abbreviated or full month, a day
  with an optional ordinal suffix, and a four-digit year, in either order
  (`Nov 12th 2026`, `Nov. 12 2026`, `November 12, 2026`, `12th November 2026`).
  Anything else that is not an ISO date (a missing year, a day that does not
  exist, a time part, numeric `12/11/2026`) stays `DATE_UNPARSEABLE`. Date
  ownership, the controlling-kind rule, conflicts, the period check and the
  period boundaries are unchanged: two facts that name the same day are not a
  conflict, two that name different days still are, and a period boundary is
  still ISO only. Evidence: Run 44462316932 and probe Run 44469348684: a Mass
  Transit page carried `article:published_time` `Nov 12th 2026` beside JSON-LD
  `2026-11-12` and ended at `DATE_UNPARSEABLE`.
* **`rail_trade_press` site list.** `railtechnologymagazine.com` is removed from
  the second request (user decision). Its article pages carry no date anywhere in
  their markup (no JSON-LD, meta or `<time>`), so every candidate would end at
  `DATE_PROVENANCE_INVALID`. The request count stays 2 and the configuration
  version is unchanged. The six pages that ended at
  `PRINCIPAL_DOCUMENT_AMBIGUOUS` stay unfixed; the cause is a known limit.
* **Known limit (not fixed).** A page whose carousel or recommendation block holds
  a card for the page's own article keeps two competing `<article>` units: the
  card is a whole-unit hyperlink, but to this same resource, and only a link to
  another resource makes a unit a reference (EVIDENCE_STRUCTURAL_DOCUMENT section
  6/8). Seen on Rail Technology Magazine.

```text
TEMPORAL_SOURCE_DATE_FORMATS = ISO 8601 + ENGLISH MONTH NAME (RC-74)
```

### A.56 RC-75 Scope: a system relation may leave the focus; one correction request (2026-11-19, user decision)

Run 44462316932 had 26 Scope technical gaps in 146 Scope results (18% in both
that run and the 11/16 baseline). Their selection-audit shapes (RC-66) showed
two groups: nine `EVENT_FOCUS_CONTAINMENT`, every one with the action-to-target
relation inside a one-to-three sentence focus and the system relation citing a
sentence outside it; and seven `ENDPOINT_LABEL`, six with an action label that is
not text of the source. Both are RC-65/RC-66 mechanics, not a Scope Domain
change.

**C. The system relation may cite sentences outside the focus (user decision;
supersedes RC-17 for this one relation; tightened by the user the same day).**
Under a `RESOLVED` focus, `target_system` may cite other sentences of the same
document when all of these hold:

* (a) the action-to-target relation is established and lies inside the focus
  (this check is unchanged and runs first);
* (b) the target of the system relation is the same target label as the focus
  action-to-target relation: `target_reference` is omitted or equals
  `target.label` (case-insensitive). A different reference keeps the RC-17 bound;
* (c) every cited sentence outside the focus contains the target label itself.
  User decision (tightened 2026-11-19): the reason is to keep RC-17's guarantee
  that a relation cannot borrow a sentence of another event. (a) and (b) compare
  two relations of one proposal and cannot show that the system sentence is about
  the same event; a sentence that names the same target is.

Then the system relation's own cited sentences must contain every endpoint (the
target label and the system label; the system label only when it differs from the
target), and the system label is located inside those sentences. Unchanged: the
event focus (the Candidate event Event Identity and the Writer read) stays the
cited focus sentences, `action_target` and `noneligible_relation` must still lie
inside it, labels are still exact source text, and a system relation inside the
focus follows the RC-17 rule as before.

* **Recall cost, accepted by the user.** Offline against Run 44462316932's nine
  `EVENT_FOCUS_CONTAINMENT` shapes, (a)+(b) alone would lift five; adding (c)
  lifts one, because most system sentences name the system and not the target.
  The recall is recovered by E: a proposal that stays inside the focus after the
  correction request is accepted as before. The RC-17 guard test that a system
  sentence of another event cannot be borrowed (`tests/test_scope_acceptance_harness.py`)
  keeps its original expectation.

**E. One correction request per Scope proposal (user decision; same shape as the
Validator's one rewrite).** When a parseable proposal violates a contract
predicate that has a stated rule (every predicate of `_proposal_support` except
`PROPOSAL_MISSING`, `PROVIDER_FAILURE` and `VALIDATOR_EXCEPTION`), ScopeClassifier
sends the same task once more: the same request plus a `correction` object with
the predicate (`violated_rule`), the fields at fault, the rule in words, a fixed
instruction and the helper's own rejected proposal.

* The second answer is validated by the same checks. Accepted, it is the Scope
  decision, and its provenance carries `scope_correction` (predicate, fields,
  `ACCEPTED`). A second violation is the `PROPOSAL_CONTRACT_VIOLATION` technical
  gap of the second predicate (never a third request); a transport failure on
  the correction request is the usual transport technical gap (RC-6).
* It is not an RC-6 transport retry and is counted apart: run summary
  `scope_correction_requests` and `scope_correction_accepted` (only when at least
  one occurred) and `selection_audit.json` `candidates[].scope.correction`
  (predicate, field names, outcome; no source or proposal text). Transport
  retries keep their own count inside the provider.
* The Scope prompt `scope-event-target-system-v13`, schema and instructions are
  unchanged; the correction text is Python's and lives in the request payload,
  which only the correction request carries. `ScopeValidationObservation`
  gains the optional `correction_predicate`.
* The monthly monitored-standard request (RC-59) is not corrected.
* Not done: the Scope exchange record (observation A). The next execution's
  technical-gap count is the check.

```text
SCOPE_SYSTEM_RELATION_BOUND = TARGET_SYSTEM MAY LEAVE THE FOCUS (RC-75 a+b+c)
SCOPE_CORRECTION = ONE REQUEST PER PROPOSAL, COUNTED APART FROM TRANSPORT RETRY
```

### A.57 RC-76 Designated regions: 27 markets (2026-11-19, user decision)

**Decision (revises the list RC-28 locked).** The principle is technologically
advanced countries. Mainland China is not designated; Hong Kong stays designated.
Seven markets are added: Finland (FI), Belgium (BE), Czechia (CZ), Israel (IL),
Ireland (IE), Poland (PL) and New Zealand (NZ). The designated set is still
`RegionRegistry.formal_region_ids` (the selected markets' regions), now 27; the
RC-28 rule, owner and outcomes are unchanged.

* **Search (`search-discovery-v11`).** Market languages: Finland `fi`; Belgium `nl`
  with secondary `fr`; Czechia `cs`; Israel `he` with secondary `en`; Poland `pl`;
  Ireland and New Zealand `en`. New profiles `fi`, `cs`, `pl` and `he` follow the
  existing profiles group by group, carry the seven technology concepts, and are
  governed in `docs/SEARCH_LANGUAGE_PROFILES.md` section 5 (17 profiles). A
  non-English market's `en` supplement is `UNSUPPORTED` as for the others.
  Google News editions: `BE:nl`, `BE:fr`, `CZ:cs`, `IL:he`, `IL:en`, `PL:pl`,
  `IE:en`, `NZ:en`. Finland, like Denmark, is configured with both bindings
  `UNSUPPORTED`: no Search request and a disclosed
  `KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY` coverage gap; Finnish events still
  enter through other editions and the trade press, and are eligible. After the
  recall test, one `ceid=FI:fi` request and one Danish request verify the two
  editions (user decision); a market found to have an edition becomes `SUPPORTED`
  with a test and a note here.
* **Plan size.** Weekly 140 -> 210 requests (technology 102, major_incident 47,
  operations 29, procurement 32); the monthly check adds 87 monitored-standard
  requests (was 63) and the 10 catalogue reads.
* **Inflected mode words (user decision, same day).** A title must contain a
  mode word (`urban_rail_terms`), and Czech, Polish, Finnish and Hebrew titles
  inflect them, so each new profile also lists the common inflected forms of
  the same words: cs `tramvaje, tramvají, tramvajové, metra, metru, metrem`; pl
  `tramwaju, tramwaje, tramwajów, tramwajowa, metra, metrze, metrem`; fi
  `metron, metrossa, metroon, raitiovaunun, raitiovaunut, raitiotien,
  raitiotiellä`; he `הרכבת הקלה, ברכבת הקלה, המטרו, הרכבת התחתית`. These are forms
  of the same word, not a wider meaning (the RC-14 lesson). The Tel Aviv line
  names `הקו האדום`, `הקו הסגול` and `הקו הירוק` are not added (user decision): the
  Hebrew mode group would take 26 to 29 of the 32 words a query may hold, so the
  plan could not be built, and `הקו האדום` is also the everyday phrase for a
  political "red line". Wording fixes: cs award terms `vítěz tendru`,
  `zakázku získala` (replacing `zadání zakázky`, which names the tender
  specification, and `uzavřená smlouva`), cs tender terms add `tendr`, `soutěž`;
  he fare term `מתקף` replaces `מאמת`, he technology adds `חשמול`; fi technology
  `ajovirta` replaces `ajosähkö`. More mode words leave fewer words per query for
  intent terms, so cs, pl and he need more requests.
* **Health check.** The six probe ordinals follow the plan as
  (1, 10, N/2, N/2+5, N-7, N): `(1, 10, 105, 110, 203, 210)`. The RC-72 rule
  (at least four successes, only `RATE_LIMIT` failures tolerated, one 45-minute
  retry) is unchanged.
* **Rate limiting watch.** The run summary always carries
  `search_rate_limit_failures` (zero included) next to `search_failure_count`. If
  production runs on the 210-request plan show clearly more HTTP 429, that is
  reported to the user before any request spacing is considered.
* **Geographic reference `geo-reference-v6`.** The seven regions and their
  urban-rail cities gain local, Korean, Japanese and Chinese names (for example
  Helsingfors, Tammerfors, Turku/Åbo; Liège/Luik, Charleroi; Prag, Plzeň; Hebrew
  תל אביב and ירושלים, Haifa; Baile Átha Cliath; Wroclaw, Gdansk, Szczecin;
  Wellington) and their systems (Helsinki Metro, Raide-Jokeri, STIB-MIVB, Pražské
  metro, Tel Aviv and Jerusalem Light Rail, Carmelit, Metro Warszawskie, Auckland
  Transport, City Rail Link). Names shared with another place (for example the
  Japanese and Korean spellings of Auckland, which are also Oakland's) are left
  out, as the reference requires.
* **Tests.** `tests/test_designated_regions_rc76.py` locks the 27 regions, that a
  mainland China location stays `NON_DESIGNATED_REGION` and Hong Kong stays
  designated, the new cities' resolution, Finland's coverage gap and the probe
  spacing; the count tests of earlier sections move to the new plan.

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v11
DESIGNATED_REGIONS = 27 (RC-76; CN not designated, HK designated)
HEALTH_PROBE_ORDINALS = (1, 10, 105, 110, 203, 210)
```

### A.58 RC-77 Recall gold answer; routine operations; AI search terms; three city names (2026-11-19, user decisions)

**Selection principle (user decision).** Events are rated by their reference
value to the Taipei rapid transit department: three stars or more are
included; two stars are included only in the operations or incident section;
one star is not included. The principle is the yardstick of the recall gold
answer below; it creates no Reportability or Category rule by itself.

* **Recall gold answer `acceptance/gold/recall_v1.json`.** The 17 Events of
  the recall test Run 44468386445 (four periods), each with its period, title,
  star rating, expected inclusion and expected section, as the user rated them
  in the project document 「週報取捨規則與標準答案」; item 15 is the same event
  as item 11 and item 16 the same as item 14 (`merge_into`). Items 18 to 22 are
  recall targets the run missed (`kind = recall_target`; the stars of 19 to 22
  are inferred from the principle). `acceptance/gold/README.md` records the
  principle and the exclusion rules the answer follows (project steps, drills,
  road collisions only with a derailment, track intrusion, non-transport
  services, normal operation in bad weather).
  `scripts/recall_score.py` scores any selection audit (or a recall-test job log)
  against it: per gold group CORRECT, MISSED, WRONG_SECTION or FALSE_INCLUSION,
  the inclusion accuracy, duplicates (more than one included Event for a group)
  and included Events the gold does not cover. It reads the section through
  ReportService's `FORMAL_REPORT_SECTIONS` and decides nothing. The recall-test
  job log also carries the selection audit as gzip+base64 `AUDIT_B64` lines,
  so a reader without artifact access can rebuild it.
* **Reportability: routine operations (user decision).** An article whose news
  is that service ran as usual (for example normal operation despite severe
  weather), with no service change, no incident and no technical content, is
  `NOT_REPORTABLE`. A suspension, reduced or altered service, an incident or a
  safety measure stays under the accepted value paths. Reportability prompt
  `reportability-principal-body-v9`; schema and Python unchanged.
* **Search vocabulary (`search-discovery-v12`).** Every one of the 17 profiles'
  `technology_terms` gains AI terms in its own language (`AI`; `IA` in fr, es,
  it, pt; `KI` in de and no; `tekoäly` in fi; plus the full phrase, for example
  人工知能, 인공지능, 人工智慧/人工智能). The bare `AI` is not used in fr and it,
  where "ai" is an ordinary word. General maintenance, remote-monitoring and
  sensor terms are added only where they fit without a request beyond the one
  the AI terms need (the 32-word query limit): all three in en, zh, de, fr, it,
  pt, sv, da, no, fi and cs; 保守 and 遠隔監視 in ja; onderhoud in nl;
  utrzymanie and czujnik in pl; תחזוקה and ניטור מרחוק in he; none in ko and es.
  The weekly plan grows 210 -> 221 (en, zh and cs each gain one technology
  request per market); health probes follow it as `(1, 10, 110, 115, 214, 221)`.
  Discovery vocabulary only: Search intent is not Category.
* **Geographic reference `geo-reference-v7`.** Root causes of three
  `REGION_NOT_ESTABLISHED` events in Run 44468386445: `Frankfurt` was listed in
  `ambiguous_names` although every Frankfurt with urban rail is in Germany, and
  the city adjective `Frankfurter` was missing; Kitchener (ION LRT, Region of
  Waterloo) was not in the reference; Spain listed only `Vitoria-Gasteiz`, not
  `Vitoria` or `Gasteiz`. The names are added and `Frankfurt` leaves the
  ambiguous list; `Waterloo` and `Victoria` stay ambiguous. The matching rule is
  unchanged.

Tests: `tests/test_recall_score.py`, `tests/test_ai_vocabulary_rc77.py`,
`tests/test_geographic_reference_rc77.py`, `tests/test_maiagent_reportability_provider.py`.

```text
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v9 (RC-77)
SEARCH_CONFIGURATION_VERSION = search-discovery-v12 (RC-77: AI terms, 221 weekly requests)
GEOGRAPHIC_REFERENCE_VERSION = geo-reference-v7 (RC-77)
HEALTH_PROBE_ORDINALS = (1, 10, 110, 115, 214, 221)
```

### A.59 RC-78 Finland's Google News edition verified; Denmark has none (2026-11-20, user decision)

After recall Run 44468386445 completed, one Google News RSS request was sent for
each edition in question, without following redirects (as production does):

* `hl=fi&gl=FI&ceid=FI:fi` answered HTTP 302 to `hl=fi-FI&gl=FI&ceid=FI:fi`: the
  Finnish edition exists and its language code is `fi-FI`.
* `hl=da&gl=DK&ceid=DK:da` answered HTTP 302 to `hl=no&gl=NO&ceid=NO:no`: Google
  News has no Danish edition and sends the request to the Norwegian one.

Applied (the user decided on 2026-11-19 that a verified edition becomes
`SUPPORTED`): the binding `finland`/`fi` is `SUPPORTED` with
`hl=fi-FI, gl=FI, ceid=FI:fi`, so Finland is searched in Finnish and is no longer
a coverage gap. Denmark stays configured with both bindings `UNSUPPORTED` and
remains the only `KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY` coverage gap. The
redirected address was not requested, so the first Finnish production requests
are the first `200` observation; Search failures there are disclosed as usual.

* Plan size (`search-discovery-v13`): weekly 221 -> 231 requests (Finland 10);
  the monthly check adds 90 monitored-standard requests (was 87).
* Health check: probe ordinals `(1, 10, 115, 120, 224, 231)` by the
  (1, 10, N/2, N/2+5, N-7, N) convention; the RC-72 rule is unchanged.
* Note: production follows no redirect, so an edition whose canonical `hl`
  differs from the configured one would fail. The eight other RC-76 encodings
  were each requested once on 2026-11-20 (user decision; no Google News workflow
  was running, no redirect followed), and every one answered `200` with its own
  edition: `BE:nl` (`nl`), `BE:fr` (`fr`), `CZ:cs` (`cs`), `IL:he` (channel
  language `iw`), `IL:en` (`en-IL`), `PL:pl` (`pl`), `IE:en` (`en-IE`) and
  `NZ:en` (`en-NZ`), 40 to 101 items for `metro`. Their encodings stay unchanged;
  no market became a coverage gap.

* First production observation of the Finnish edition (2026-11-20, recall
  Run 44652152415, three periods, 10 Finnish requests each with
  `hl=fi-FI&gl=FI&ceid=FI:fi`, no redirect followed): no Finnish request is among
  the run summaries' `search_failure_item`s (the failures listed are 6 and 7
  `RATE_LIMIT` 429s of other markets), so every Finnish request answered `200`; a
  redirect would have been recorded as a non-200 failure. A direct one-off
  request from the development environment was not possible (its network blocks
  `news.google.com`).

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v13 (RC-78: Finland searched, 231 weekly requests)
HEALTH_PROBE_ORDINALS = (1, 10, 115, 120, 224, 231)
GOOGLE_NEWS_EDITION_GAPS = denmark
```

### A.60 RC-79 Event Identity: Python nominates candidate pairs (2026-11-20, user-approved)

**Decision (revises RC-48 "Python does not compare names").** Python now finds
candidate pairs; it still never merges, separates or decides a pair. Root cause
(recall Run 44547985819, section A.58): the two ぱとれーる reports, same day and
region, were in none of the six batch nominations, so no confirmation was ever
asked; every merge depended on the batch helper's recall (RC-45, RC-46).

* **Candidate pairs (`event_identity_candidates.py`, part of the Event Identity
  owner).** Two eligible records pair when (a) their EvidenceService regions are
  not established and different (a record without an established region pairs
  with any record; an established conflict stays excluded, RC-22); (b) both
  discovery publication times are known and at most 72 hours apart; and (c) their
  title (without the publisher suffix) or Scope event-focus sentences share a
  *feature term*, a term found in at least two and at most three records of the
  run. Terms are read mechanically: Latin-script words of four or more letters,
  katakana runs of three or more, three-character windows of Han and Hangul runs,
  and quoted spans of three or more characters. Every profile's governed mode
  words, the geographic reference's generic transit terms (and the words and CJK
  windows inside them), a short multilingual stop-word list and month and weekday
  names (a date is not an identity feature, RC-38) are not feature terms. No
  system, operator or publisher name is written in the rule.
* **Confirmation.** In each RC-52 procedure, after both nominations, the Python
  pairs no confirmation of that procedure decided are joined into connected
  groups, and each group is confirmed exactly like a nominated group (subject
  `event-identity-python[-pN]:group-K:confirmation`). A pair is SAME_EVENT only
  when at least two of the three procedures confirm it; the region check,
  "an earlier confirmation's verdict stands", complete-link grouping and
  fail-closed handling are unchanged.
* **Observation.** Each pair is a `PYTHON_CANDIDATE` diagnostic (IDs and a term
  count only); `event_identity_confirmed_pairs` counts Python groups as
  `PYTHON[_PN]`; the run summary shows `event_identity_python_candidates`
  (`PAIRS`, and `SAME`: pairs that ended in one Event). The selection audit
  records the pairs (`event_identity_python_candidates`, IDs only) and the
  replay nominates exactly those pairs.
* **Offline measurement (no paid calls).** `recorded_answers.json` holds IDs only,
  no titles or sentences, so it cannot exercise the rule. On the two audits of
  Run 44547985819 rebuilt from the job logs (60 Event Identity records, labelled
  by hand: 130 same-event pairs): Python nominates 86 pairs, 59 of them labelled
  same-event and 27 different-event; its connected groups contain all 130
  labelled pairs, including the two the run missed (ぱとれーる; one 三鶯線 council
  pair). Replaying the recorded answers with the Python groups answered by the
  labels: three extra confirmation requests per procedure in each period (nine
  per run), ぱとれーる merges (127/127 in 10-27), nothing differently labelled
  merges; the 三鶯線 pair stays apart because a model confirmation already
  separated it (an earlier verdict stands).
* Golden ED29 (ぱとれーる: no nomination proposes the pair, the Python
  confirmation places it, one event; without Python it stays two).
  ED01–ED28 results unchanged. Tests:
  `tests/test_event_identity_python_candidates_rc79.py`.

```text
EVENT_IDENTITY_PYTHON_CANDIDATES = feature term in <= 3 records, <= 72 h, no established-region conflict (RC-79)
EVENT_IDENTITY_SAME_EVENT = >= 2 of 3 procedures confirm (RC-52, unchanged)
```

### A.61 RC-80 Category: a closed principal-action list and a Python mapping table (2026-11-20, user-approved)

**Decision.** The Category helper no longer names a Category. It chooses the
evidenced principal action of the Event Group from a closed list and cites the
sentences; the Classifier, still the sole Category owner, turns the action into
the Category or `CATEGORY_UNRESOLVED` with one fixed table
(`classifier.PRINCIPAL_ACTION_CATEGORY`). The section L definitions are
unchanged; they are now stated per action in the guidance.

| Principal action | Classifier outcome |
|---|---|
| `TECHNOLOGY_TRIAL_OR_DEPLOYMENT` (research, prototype, pilot, test or deployment of a technology, method or material itself) | `TECHNICAL_DEVELOPMENT` |
| `SERVICE_OPENING` (a new line, extension, station or fleet begins carrying passengers) | `OPERATIONAL_CHANGE` |
| `SERVICE_CHANGE` (timetable, headway, fare, operating hours, operating method, closure or suspension notice) | `OPERATIONAL_CHANGE` |
| `OPERATIONAL_DISPUTE` (strike, lawsuit, arbitration, protest about the service) | `OPERATIONAL_CHANGE` |
| `OPERATIONAL_GOVERNANCE` (governance of a running service, incl. a published completed investigation) | `OPERATIONAL_CHANGE` |
| `INCIDENT_OR_FAILURE` | `INCIDENT` |
| `FORMAL_PROCUREMENT_ACTION` (a formal tender or award that has taken place) | `PROCUREMENT` |
| `NORMATIVE_ACTION` (published or revised regulation, standard, formal guidance, specification, formal draft) | `NORMATIVE_CHANGE` |
| `PRE_SERVICE_OR_ACCEPTANCE_TEST`, `PROJECT_STEP` (incl. funding, delays, expected openings or tenders), `DRILL_OR_TRAINING`, `NON_TRANSPORT_SERVICE`, `STATISTICS_RANKING_OR_AWARD`, `STATEMENT_OR_COMMENTARY`, `EVENT_OR_EXHIBITION`, `OTHER` | `CATEGORY_UNRESOLVED` / `NO_CATEGORY_DEFINING_ACTION` |
| `RECOMMENDATION_WITHOUT_ADOPTION` | `CATEGORY_UNRESOLVED` / `RECOMMENDATION_WITHOUT_ADOPTED_ACTION` |

* When no single action can be chosen, the helper returns no action and one of
  `CONFLICTING_CATEGORY_DEFINING_CLAIMS`, `NO_UNIQUE_PRINCIPAL_ACTION` or
  `INSUFFICIENT_CATEGORY_EVIDENCE`; it cannot return a mapped outcome itself.
* Differences from the suggested list, so that no section L definition and no
  Golden outcome changes: operational disputes and operational governance
  (including a published investigation) stay `OPERATIONAL_CHANGE`; an unadopted
  recommendation keeps its own reason; the normative action is the general
  section L normative change, not "a monitored standard changed" (that fact
  belongs to ScopeClassifier, RC-59, and Reportability reads it).
* A subtype describes a Category: with an action that maps to no Category the
  result keeps no subtype. Exactly one of action and reason; at least one
  citation; an unknown action, a mapped reason, or the v5 fields are proposal
  contract violations (disclosed technical gaps, never `CATEGORY_UNRESOLVED`).
* Versions: prompt `category-principal-action-v9`, schema `category-proposal-v6`,
  observation record `category-exchange-observation-v2` (it records
  `principal_action` and `unresolved_reason` instead of the v5 Category fields);
  `CategoryResult.provenance["principal_action"]` keeps the helper's action.
* Golden: every locked Category case and every `category_boundary_manifest` case
  keeps its expected result; the test oracle now states each sealed judgment as
  a principal action (the boundary cases name the action they describe, for
  example G96 `NON_TRANSPORT_SERVICE`, G102 `DRILL_OR_TRAINING`).
  The design note of the deleted commit c112dfc was not reachable and was not used.
* Taxonomy, Reportability, Ordering, Writer, Validation and the report sections
  (RC-41) are unchanged.

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v9 (RC-80)
CATEGORY_SCHEMA_VERSION = category-proposal-v6 (RC-80: principal_action / unresolved_reason)
CATEGORY_OWNER = Classifier (PRINCIPAL_ACTION_CATEGORY, unchanged single owner)
```

### A.62 RC-81 Observation: why a Google News link could not be resolved (2026-11-20, user-approved)

Recall Run 44547985819 lost MoniRail and twelve other candidates at
`CONTENT_UNAVAILABLE | LINK_RESOLUTION`, which only the resolver's `TRANSPORT`
failure produces, but the request that failed and its HTTP status were not
exported. Observation only:

* `LinkResolutionError` carries `step` (`ARTICLE_PAGE` or `BATCHEXECUTE`),
  `http_status` (a non-200 status) and `transport_error` (the exception class
  of a failed connection); EvidenceService copies them into the rejected
  result's provenance as `link_resolution_step`, `link_resolution_http_status`
  and `link_resolution_transport_error`.
* The run summary's `evidence_rejection_signatures` include `link_resolution`
  and those three fields (for example
  `...;evidence_rejection_gate=LINK_RESOLUTION;link_resolution=TRANSPORT;link_resolution_step=BATCHEXECUTE;link_resolution_http_status=429`);
  the selection audit's `evidence.link_resolution` holds the same values.
* No decision changes: no retry, no fallback; the reject reason and gate are as
  before. Tests: `tests/test_google_news_links.py` (`LinkResolutionObservationTests`).

### A.63 RC-82 Google News link retry and technical gap; two Category guidance sentences (2026-11-20, user decisions)

**Link resolution (user decision; AGENTS section 13).** In recall Run 44652152415
all 103 Google News links of 2026-05-26..05-28 failed resolution with a transport
error; they were counted as Evidence rejections and the run reported `SUCCESS`
with no technical gap, so a zero-event report would have read as "no qualifying
events".

* Within EvidenceService's acquisition responsibility, each resolution request
  (`ARTICLE_PAGE`, `BATCHEXECUTE`) that fails transiently (a connection error or
  timeout, HTTP 429 or 5xx) is retried once after 5 seconds
  (`LINK_RETRY_DELAY_SECONDS`); any other non-200 status is not retried (RC-6
  spirit: retry only when no usable answer came back, at most once).
* A transient failure left after the retry raises
  `EvidenceAcquisitionTechnicalFailure`; ReportApplication records an
  `Evidence` TechnicalGap (`TRANSIENT_FAILURE_AFTER_RETRY`, attempts 2, failure
  class such as `LINK_RESOLUTION_BATCHEXECUTE_HTTP_429`), so the run is
  `SUCCESS_WITH_TECHNICAL_GAPS` and the artifact discloses it. It is no longer an
  Evidence rejection. Non-transient failures (403, 404, unparseable pages) stay
  Evidence rejections with their RC-81 observation; a link that recovers on the
  retry records `link_resolution_retries`.
* The run-level threshold on the share of links lost to such gaps and the
  wait-and-retry behaviour were decided on 2026-11-21: section A.64 (RC-83).

**Category guidance (user decision; prompt `category-principal-action-v10`).** No
action is added:

* Selection for a funding, development or demonstration programme, and an
  announcement that a technology will be developed, piloted or demonstrated when
  that work has not started, are `PROJECT_STEP` (Gwangju AX, gold #25 one star).
* A site visit, inspection tour or safety walk-through by executives, officials
  or a board is `EVENT_OR_EXHIBITION`, not `OPERATIONAL_GOVERNANCE`, unless the
  evidence reports a decision, service change or safety measure it produced
  (Busan-Gimhae, gold #26 one star).

Gold answer v2.1 adds #26. Tests: `tests/test_google_news_links.py`
(`LinkResolutionRetryTests`), `tests/test_category_boundary_golden.py`,
`tests/test_recall_score.py`. All Golden results are unchanged.

```text
LINK_RESOLUTION_RETRY = once, 5 s, transient only (connection, timeout, 429, 5xx) (RC-82)
LINK_RESOLUTION_TRANSIENT_FAILURE = TechnicalGap (Evidence), not an Evidence rejection (RC-82)
CATEGORY_PROMPT_VERSION = category-principal-action-v10 (RC-82)
```

### A.64 RC-83 Run-level gate on Google News link resolution (2026-11-21, user decision)

Section A.63 made a link still failing transiently after its 5-second retry a
disclosed `Evidence` TechnicalGap. A whole-run outage (Run 44652152415: 103 of 103
links of 2026-05-26..05-28) would still produce a report built from the few
publisher URLs left, so the user decided on a run-level gate (option B of the
proposal: wait and retry the failed links once in the same run).

* **Owner.** ReportApplication, the application orchestration owner, as for the
  Search execution gate (`determine_search_runtime_acceptance`). It decides only
  whether the run continues; it makes no Evidence decision. EvidenceService
  names the population (`requires_link_resolution`: a candidate whose
  normalised URL is a Google News article link and not an official standards
  catalogue record, the same order as `evaluate`).
* **Counts.** `links` = this run's candidates that require link resolution;
  `failed` = those left as a transient link-resolution TechnicalGap
  (`EvidenceAcquisitionTechnicalFailure`). Other Evidence gaps (semantic helper
  failures) and Evidence rejections (403, 404, unparseable pages) are not
  counted.
* **Gate.** Exceeded when `failed >= 20` and `failed >= 30% of links`
  (`link_resolution_gate_exceeded`). Both are required: a small run with fewer
  than 20 failed links is never blocked; its failures stay disclosed gaps.
* **Wait and retry once.** When the first Evidence pass exceeds the gate,
  ReportApplication waits 2,700 seconds (45 minutes,
  `LINK_RESOLUTION_RETRY_WAIT_SECONDS`) and calls `EvidenceService.evaluate`
  once more for exactly the candidates whose link failed. Links that resolve
  continue normally; the others keep their TechnicalGap. There is no third
  attempt, and links that did not fail are not re-evaluated.
* **Still exceeded after the retry.** The run stops after Evidence: Scope and all
  later stages are not reached, no report is assembled and nothing can be
  delivered (scheduled, manual or recall runs alike). ProductionRunner reports
  `TECHNICAL_FAILURE` with `failure_stage=evidence` and
  `failure_class=LINK_RESOLUTION_GATE`, so the CLI exits 1, and the summary and
  selection audit disclose the counts.
* **Disclosure.** Every run that reached Evidence records
  `link_resolution_gate` (`STATUS` = `PASS`, `PASS_AFTER_RETRY` or `BLOCK`;
  `LINKS`, `FAILED`, `RETRIED`; after a retry also `FAILED_AFTER_RETRY` and
  `WAIT_SECONDS`) in the run summary and the selection audit. A passing run with
  link gaps remains `SUCCESS_WITH_TECHNICAL_GAPS` (section A.63).
* Unchanged: the per-request retry of section A.63, Evidence decisions, the
  Google News health gate (section A.53), Delivery (RC-55). The production job's
  default 360-minute limit covers both 45-minute waits.

Observed first-pass failure shares in recall runs: 0%, 7.8%, 7.9%, 14.3%, 15.1%,
18.6%, 23.5% (all pass) and 100% (blocked). Tests:
`tests/test_link_resolution_gate_rc83.py`.

```text
LINK_RESOLUTION_GATE = failed >= 20 and failed >= 30% of the run's Google News links (RC-83)
LINK_RESOLUTION_GATE_RETRY = wait 2,700 s once, retry only the failed links (RC-83)
LINK_RESOLUTION_GATE_BLOCK = TECHNICAL_FAILURE / evidence / LINK_RESOLUTION_GATE, no report, no delivery (RC-83)
```

### A.65 RC-84 Category: announced openings, temporary event service and external hazards (2026-11-23, user decision)

Root cause: scheduled Run 45103217994 (2026-11-16..22) reported Almàssera (a
fire in the car park of a metro station that caused a precautionary suspension)
under 事故及安全事件 and the Daegu exam-day extra trains under 營運動態, both
not reportable by the user's selection rule, while the announced Citybahn
Essen tram line (opening on the first Sunday of Advent) is reportable although
D1 (section A.48) made every announced opening a project step.

User decisions, implemented with the RC-80 closed action list and the
Classifier's fixed table (no prompt-only rule):

* `SERVICE_OPENING_ANNOUNCEMENT` (new action): the news is the operator's or
  authority's announcement of when a new line, extension, station, route or
  fleet begins carrying passengers. The helper extracts `announced_opening_date`
  (YYYY-MM-DD) only when the evidence fixes one day, a calendar date or a named
  day that fixes one date (such as the first Sunday of Advent); it is null for
  a month, season, year, range, target or estimate. The Classifier decides by
  date arithmetic only (`opening_announcement_category`,
  `OPENING_ANNOUNCEMENT_WINDOW_DAYS = 30`): `period_start <= date <=
  period_end + 30 days` gives `OPERATIONAL_CHANGE`; no date, a date outside that
  window or no report period gives `CATEGORY_UNRESOLVED` /
  `NO_CATEGORY_DEFINING_ACTION`. A date before the period is not an
  announcement of a future opening, and a date inside the period stays in
  (the report is issued after it). A delay, postponement or new target date of
  an expected opening remains `PROJECT_STEP` (D1). The date with any other
  action, a malformed value or a non-existent calendar date is a proposal
  contract violation (`OPENING_DATE`), a disclosed TechnicalGap. Provenance
  records `announced_opening_date` and `opening_window` (`WITHIN`, `OUTSIDE`,
  `NO_DATE`, `NO_PERIOD`). ReportApplication passes the run's report period to
  `Classifier.classify(report_period=...)`.
* `TEMPORARY_EVENT_SERVICE` (new action, `NO_CATEGORY_DEFINING_ACTION`): extra,
  added or extended trains or hours, shortened headways or crowd guidance for an
  exam, holiday, festival, sports match, concert or other event. A lasting
  timetable change, a suspension or closure and labour action keep their own
  actions.
* `EXTERNAL_HAZARD_PRECAUTION` (new action, `NO_CATEGORY_DEFINING_ACTION`): a
  fire, smoke, gas leak or other hazard whose source is outside the rail
  facilities (a car park, a nearby building, a road vehicle, vegetation) and that
  did not reach or damage a station, platform, tunnel, track, train or power
  equipment, when the only rail consequence is a precautionary, brief
  suspension, diversion or station closure. Smoke or fire on or from a station,
  platform, tunnel, track, train, power supply or other rail equipment itself
  remains `INCIDENT_OR_FAILURE`.
* Kept as reportable operations events (user decision): a strike notice or
  threatened strike, a work-to-rule or slowdown and their negotiations stay
  `OPERATIONAL_DISPUTE`; ticket inspections, fare-evasion checks and security or
  safety patrols stay `OPERATIONAL_GOVERNANCE`. Both sentences are added to the
  definitions.
* Reportability prompt v10 adds one sentence: an announcement of the date a new
  line, extension, station, route or fleet begins carrying passengers is
  `OPENING_OR_SERVICE_CHANGE`, judged under the opening path, not
  `FEATURE_OR_BACKGROUND`. Reportability reads no Category fact; the sentence
  only names the occurrence class.

Golden (category boundary extension, `category_boundary_manifest.json`, 26
cases): G110 Essen first Sunday of Advent (營運動態), G111 opening expected in
2027 with no date, G112 a dated opening beyond 30 days, G113 exam-day extra
trains, G114 car-park fire with a precautionary suspension (all
`NO_CATEGORY_DEFINING_ACTION`), and the near-boundary positives G115 platform
smoke (事故), G116 strike notice and G117 fare checks and patrols (營運動態).
G92-G109 and the locked population are unchanged. Gold answer v3 adds
Run 45103217994 (#29-#45, #47). None of this is Live-accepted.

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v11 (RC-84)
CATEGORY_SCHEMA_VERSION = category-proposal-v7 (RC-84: announced_opening_date)
CATEGORY_EXCHANGE_OBSERVATION = category-exchange-observation-v3 (RC-84)
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v10 (RC-84)
OPENING_ANNOUNCEMENT_WINDOW = period_start .. period_end + 30 days, Python only (RC-84)
```

### A.66 RC-85 Supplier engagements, Polish and Czech place forms, Scope correction facts and four mechanical fixes (2026-11-24, user decisions)

From the recall review of 2026-11-16..22 (Runs 44919705575, 45103217994 and the
source probe Run 45307601830). No other Domain rule changes.

* **Category (user decision).** New action `SUPPLIER_SYSTEM_ENGAGEMENT` mapped to
  `PROCUREMENT` by `PRINCIPAL_ACTION_CATEGORY`: the evidence states that a named
  company has been engaged, contracted or commissioned to provide, supply,
  integrate or install an electrical and mechanical system or its equipment
  (signalling or train control, communications or radio networks, power supply,
  rolling stock, platform screen doors, fare collection, depot equipment), also
  as a subcontractor within a larger project. A company's announcement only that
  it takes part in or supports a project, naming no system it was engaged to
  provide, stays `PROJECT_STEP`. Root cause: Fortress Solutions (CBTC radio
  network on the Fulton-Liberty line) was proposed as `PROJECT_STEP` under the
  "equipment installation" wording. Category prompt v12. Golden G118 (collected,
  採購) and G119 (participation publicity, no Category). Gold answer #45 is
  procurement only; #46 Forte-Citnalta (a civil station works award) is one star,
  not collected (user).
* **Geographic reference v8 (data only).** Polish and Czech sources write places
  in case forms, and the metadata helper copies the exact surface value, so
  `Krakowie`, `Warszawie`, `Praze`, `pražských Nuslích` and `do Německa` were
  `UNRECOGNIZED_VALUE` and the events `REGION_NOT_ESTABLISHED` (Škoda's 50 trams
  for Germany among them). The case and adjective forms of the designated Polish
  and Czech cities, Toruń, Gorzów Wielkopolski, Olsztyn, Elbląg, Grudziądz,
  Częstochowa, Katowice and Konstantynów Łódzki, the Polish and Czech forms of
  Germany, the United Kingdom, France and Austria and of London, Paris, Berlin
  and Vienna are listed as names of their own. Matching is unchanged; there is no
  suffix inference, and a form shared by two regions stays ambiguous.
* **Scope correction facts.** The RC-75 correction request now carries
  `label_locations`: for each label of the rejected proposal, the sentence IDs
  whose text contains it, computed by Python with the validator's own containment
  test. The corrected proposal is validated exactly as before; there is still one
  correction request. Root cause: Monday's VårtOslo derailment (target_system
  cited S3; target and system labels only in S1, S4, S6, S10, S12, S13) and
  Stadler Helsinki (system label only in S2, S12) were still violated after the
  correction, which named the rule but not where the labels are. The
  correction's audit record adds `label_sentence_ids` (IDs only).
* **Nested article wrappers.** In the principal body, article elements on the
  path from the principal article to its single declared `itemprop="articleBody"`
  are part of the principal body, not subordinate documents. Root cause:
  철도경제신문 (redaily.co.kr) nests `article.wrapper > article.grid >
  article[itemprop=articleBody]`; the intermediate article was excluded, the body
  was empty and the pages ended at `INSUFFICIENT_SUBSTANCE`. Without exactly one
  declaration nothing changes.
* **Empty main.** A `<main>` region without text does not compete as the
  principal region, as a content-less article does not (section 6). The probed
  polskieradio24.pl page is not recovered by it: its article lies outside both
  main elements, so it is rejected as before (now as a structural failure).
* **Validator quantities.** After a currency-signed number the magnitude letter
  is read in either case (`$118.95M`, `$2B`, `€5K`), and a hyphenated magnitude
  word is read (`$118.95-million`). Root cause: `$118.95M` was read as 118.95
  metres, so no rendering of the Forte-Citnalta amount could be grounded. RC-29 is
  unchanged: `美元` for a bare `$` is still more specific than the source.
* **Search (`search-discovery-v14`).** English adds the mode phrase
  "metro train" to procurement and "metro train", "metro trains" to major
  incident and operations; Norwegian adds the compounds `T-banetog` and
  `T-banevogner` to major incident, operations and procurement. Technology is
  unchanged: one more phrase there would split every English technology request
  (231 → 296). The weekly plan is 239 requests (each English market gains one
  procurement request); every query stays within 32 words. Health probes
  (1, 10, 119, 124, 232, 239), RC-72 rule unchanged. Expected additional titles:
  English procurement, incident and service news worded "metro train(s)" (for
  example "Oslo increases CAF metro train order"), and Norwegian titles with the
  compounds (for example "Sporveien bestiller 24 nye T-banetog").

Not changed (investigation only): the other principal-document mechanisms
(onet.pl lead and body as sibling articles, transinfo.pl teaser cards, comment
and related-article units as articles, sibling generic units, two `<h1>`).

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v12 (RC-85)
GEOGRAPHIC_REFERENCE_VERSION = geo-reference-v8 (RC-85)
SEARCH_CONFIGURATION_VERSION = search-discovery-v14 (RC-85, 239 weekly requests)
HEALTH_PROBE_ORDINALS = (1, 10, 119, 124, 232, 239) (RC-85)
```

### A.67 RC-86 Failure disruptions, asset sales, non-rail contracts, procurement authorisations, network inspections and canonical declarations (2026-11-25, user decisions)

From the review of recall Run 45558738725 (main ab0b13b, 2026-11-16..22) and source
probe Run 45618703238. All Category items are implemented with the RC-80 closed
action list and the Classifier's fixed table (`PRINCIPAL_ACTION_CATEGORY`), not by
prompt text alone. Category prompt `category-principal-action-v13`, schema
`category-proposal-v8`, observation record `category-exchange-observation-v4`.

| Decision | Action | Classifier outcome | Root cause in Run 45558738725 |
|---|---|---|---|
| a. A failure that stops or shortens a running line is an incident; operations covers planned or announced changes only | new `FAILURE_SERVICE_DISRUPTION`; `SERVICE_CHANGE` narrowed to planned or announced changes | `INCIDENT` | Warsaw "Awaria na M1" was `SERVICE_CHANGE` (營運動態): its definition listed "closure, suspension" without saying planned, overlapping `INCIDENT_OR_FAILURE` |
| b. Sale, auction or scrapping of assets is not procurement | new `ASSET_DISPOSAL` | `CATEGORY_UNRESOLVED` / `NO_CATEGORY_DEFINING_ACTION` | Taichung's damaged-car auction was `FORMAL_PROCUREMENT_ACTION` (採購) |
| c. A contract for a non-rail service (replacement buses) is not procurement; a closed rail section and its replacement transport is operations | new `NON_RAIL_CONTRACT`; `SERVICE_CHANGE` names replacement transport for a closed section, its contract and cost | `NO_CATEGORY_DEFINING_ACTION`; `SERVICE_CHANGE` → `OPERATIONAL_CHANGE` | Sheffield's replacement-bus award was `FORMAL_PROCUREMENT_ACTION` (採購) |
| d. A formal government or operator decision authorising an E&M equipment procurement, with the amount and the scope stated, is procurement; a plan to tender without such a decision stays a project step | new `PROCUREMENT_AUTHORIZATION` with `authorization_terms` | `PROCUREMENT` only when Python verifies both terms; otherwise `NO_CATEGORY_DEFINING_ACTION` | Madrid's Consejo de Gobierno authorisation (gold #41) was `PROJECT_STEP`, as D1 (section A.48) listed approvals |
| 6. An operator's comprehensive equipment inspection of a whole line or network is operations; an executive's or official's site visit is not | new `NETWORK_EQUIPMENT_INSPECTION` | `OPERATIONAL_CHANGE` | Daegu's all-line inspection had no action of its own (`OPERATIONAL_GOVERNANCE` by chance; `EVENT_OR_EXHIBITION` lists inspection tours) |

* **Procurement authorisation terms (Python).** The helper copies `amount` and
  `scope` character for character from a cited sentence; it never judges what
  they mean. The Classifier (`_authorization_terms`) requires both to be
  non-empty text occurring in one cited sentence and the amount to contain a
  digit; `procurement_authorization_category` then gives `PROCUREMENT`. Terms
  with another action, a missing key, text that is not in a cited sentence or an
  amount without a number are a proposal contract violation
  (`AUTHORIZATION_TERMS`, a disclosed TechnicalGap). No terms gives
  `NO_CATEGORY_DEFINING_ACTION`. Provenance records only `authorization_terms`
  = `STATED` or `NOT_STATED`, and the observation record only `PRESENT`,
  `INVALID_VALUE` or null; the copied text (source text) is not kept.
* **D1 revision (user decision d).** Section A.48 made every approval a project
  step. A formal authorising decision for an E&M equipment procurement with a
  stated amount and scope is now a procurement event (機電標案及採購動態);
  approvals of construction, funding, routes and plans, and announcements or plans
  to tender, remain project steps.
* **Reportability prompt `reportability-principal-body-v11`.** One sentence: an
  operator's or authority's comprehensive inspection of a whole running line or
  network is `SAFETY_MEASURE_OR_INVESTIGATION` under the safety-governance path; a
  site visit, inspection tour or walk-through by executives, officials, council
  members or a board stays `VISIT_INSPECTION_OR_STATEMENT`. Reportability reads no
  Category fact.
* **Evidence: canonical declarations (user decision 5).** A page may declare its
  canonical resource several times (`link rel=canonical`, `og:url`,
  `twitter:url`). Root cause: `EvidenceService._canonical_url` used only the first
  declaration; Avisa Oslo and Nordre Aker Budstikke declare the short article
  address (`/30-128-26544`) in `og:url` before the long slug address in `link
  rel=canonical`, and Google News resolved the long address, so both were
  `SOURCE_PAGE_MISMATCH | SOURCE_PROVENANCE` (the audit records the short address
  as `canonical_source_url`). `_declared_canonical` now accepts the page when at
  least one declaration is related to the resolved page (the same resource or a
  step of the redirect chain) and no declaration names an unrelated resource on
  another site; the canonical URL is the first related declaration. A page whose
  declaration names another site's article (Nettavisen republishing Avisa Oslo)
  is rejected with the new mismatch reason `CANONICAL_OTHER_SITE`; unrelated
  same-site declarations stay `CANONICAL_RESOURCE_MISMATCH`. (RC-87, section
  A.68: hosts that differ only by a leading `www.`, `m.`, `mobile.` or `amp.`
  label are the same site.)
* **Golden** (`category_boundary_manifest.json`, 34 cases): G120 Warsaw-type line
  curtailment after a fault (事故), G121 damaged-car auction, G122 replacement
  buses for a closed tram section (營運動態), G123 a government authorisation of a
  train air-conditioning renewal with amount and scope (採購), G124 a tender plan
  without a formal decision, G125 an all-line equipment inspection (營運動態).
  G92-G119 and the locked population are unchanged. Evidence fixtures with the
  three Amedia page structures (synthetic text and hosts):
  `tests/test_evidence_canonical_rc86.py`.
* **Gold answer v4** (`acceptance/gold/recall_v1.json`): #41 Madrid stays
  procurement under d; #48 (Yonhap work-to-rule, merges into #35), #49 Sheffield
  2 stars 營運動態, #50 Warsaw M1 2 stars 事故及安全事件, #51 Taichung auction
  1 star, #52 Daegu all-line inspection 2 stars 營運動態 (two reports, one item),
  #53 Gorzów tram failure 2 stars 事故及安全事件, #54 Tokyo Metro smartphone-game
  station inspection 3 stars 技術新知. Run 45558738725 scores 15/25 against v4
  (2 wrong sections, 1 false inclusion, 3 duplicates).
* Not changed: Event Identity, Taxonomy, Ordering, Writer, Validation, Delivery.
  The same-line, same-period merge of a story's preview, occurrence, resumption
  and follow-up reports (user decision of 2026-11-16) is a design proposal
  awaiting approval (`docs/REPORT_ITEM_STORY_MERGE_DESIGN_DRAFT.md`). None of this
  is Live-accepted.

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v13 (RC-86)
CATEGORY_SCHEMA_VERSION = category-proposal-v8 (RC-86: authorization_terms)
CATEGORY_EXCHANGE_OBSERVATION = category-exchange-observation-v4 (RC-86)
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v11 (RC-86)
PROCUREMENT_AUTHORIZATION = PROCUREMENT only with amount and scope verified in a cited sentence, Python only (RC-86)
EVIDENCE_CANONICAL = any declaration related, none on another site (RC-86)
```

### A.68 RC-87 Failure disruptions take precedence over replacement transport; same-site canonical hosts; replay of confirmation excerpts (2026-11-25, user decisions)

Corrections after the review of RC-86, before its first live run.

* **Category (user decision 1).** An unplanned suspension, closure or curtailment
  caused by a failure or an accident is always `FAILURE_SERVICE_DISRUPTION`
  (`INCIDENT`), also when the evidence reports replacement buses, shuttles or
  other substitute transport for it, and their cost; the action takes
  precedence over `SERVICE_CHANGE`. `SERVICE_CHANGE` names the replacement
  transport of a closed rail section only for a planned closure or for a closure
  after an external safety risk to the section was discovered (Sheffield: an old
  mineshaft found under the track). `NON_RAIL_CONTRACT` points to the same split.
  Root cause: RC-86 worded the replacement-transport case of `SERVICE_CHANGE`
  "whatever caused the closure", so a failure report that mentions replacement
  buses had two matching actions. Category prompt `category-principal-action-v14`;
  schema, mapping table and Python validation unchanged. Golden G126 (a fault
  closes the end of a metro line and replacement buses run: 事故), in
  `category_boundary_manifest.json` (35 cases); G92-G125 unchanged.
* **Evidence: same-site hosts (user decision 2b).** In the RC-86 canonical check,
  a declaration names another site only when its host differs from the resolved
  host after removing leading `www.`, `m.`, `mobile.` and `amp.` labels
  (`_site_host`; no eTLD+1 or other host comparison). Relatedness is unchanged
  (`_canonical_is_related`), so a same-site declaration that is neither the same
  resource nor in the redirect chain still fits only beside a related one, and
  alone remains `CANONICAL_RESOURCE_MISMATCH`, as before RC-86. Findings
  (decision 2a): d5bfbaa compared only the first declaration with `www.` removed
  (`_resource_key`), so an `m.` or `amp.` first declaration that was not in the
  redirect chain was already rejected (`CANONICAL_RESOURCE_MISMATCH`); under RC-86
  the same page was rejected as `CANONICAL_OTHER_SITE`, and a page whose related
  declaration came first but which also declared an `m.`/`amp.` address became a
  new rejection. The selection audit keeps one canonical URL per candidate, not
  the declarations or the resolved URL, so Run 45558738725's count is measured by
  re-fetching its 535 evidence-checked pages with
  `scripts/canonical_declaration_probe.py` (observation only, manual
  `source_probe` job; the fetched URL stands in for the resolved one).
* **Observation.** The selection audit records
  `evidence.source_provenance_mismatch_reason` for `SOURCE_PROVENANCE` rejections
  (for example `CANONICAL_OTHER_SITE`); additive, decides nothing.
* **Replay tool (decision 3).** `scripts/event_identity_replay.py` replays
  confirmation requests: they use the longest lead tier, so their answers may
  cite focus sentences the batch excerpt (all the audit records) did not carry.
  Each replayed focus is the recorded excerpt followed by placeholder sentences up
  to that tier, and batch requests are cut back to the recorded excerpt. Run
  45558738725 now replays exactly (97 Events). Debug tool only; production
  Event Identity is unchanged.
* **Recorded open item (decision 5, no code change).** RC-79 joins the Python
  candidate pairs of a procedure into connected groups, so pairs that each share
  a different rare term chain into large confirmation groups: in Run 45558738725
  278 pairs formed groups of 41 and 48 Korean records (budgets, tram delays,
  exam-day trains, inspections and the work-to-rule reports in one request).

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v14 (RC-87)
FAILURE_SERVICE_DISRUPTION_PRECEDES_SERVICE_CHANGE = YES, replacement transport does not change it (RC-87)
EVIDENCE_CANONICAL_SAME_SITE = host equal after removing leading www., m., mobile., amp. (RC-87)
```

### A.69 RC-88 External review fixes: Chinese term forms, query length, catalogue parsing, typeset hyphens, quantities, page size, untrusted source text, Search 429 and unrecognised place names (2026-11-25..26, user decisions)

An external review of c087ac0 (Gemini) was checked item by item; these items
were confirmed and fixed. No Category, Reportability, Event Identity or Delivery
rule changes.

* **Search: Chinese term forms (item 1).** 59 `zh` vocabulary entries joined the
  Traditional and Simplified forms with a slash (`號誌/信号`, `脫軌/脱轨`,
  `招標/招标` ...). `_or_group` sends a term as written, so Google News required
  the slash-joined string. The configuration now lists each form as its own term
  (`search_configuration.json`, `search-discovery-v15`; the governed profile
  document `SEARCH_LANGUAGE_PROFILES.md` agrees), so both forms are alternatives
  in the OR group; SearchPlanner is unchanged and packs them within the word
  bound as before. Single owner of the split: the configuration;
  `LanguageProfile` rejects a vocabulary term containing `/`. Plan: Taiwan and
  Hong Kong each 7 → 11 requests (technology +2, major incident +1, procurement
  +1) and the weekly plan 239 → 247 from the split alone (the query length
  below then gives 728).
* **Search: query length (item 2; user decision 2026-11-26).** Google News
  reads only the first 200 characters of `q` (Unicode code points), not a
  number of words. Measured with `scripts/query_length_probe.py` (observation
  only, manual `source_probe` job; Runs 45645553592, 45727969072, 45748861050
  45760494080 and 45762044194): with the date operators last, every query of up to 200
  characters kept them (ja 200 characters with 34 words, ko 196 with 34 words,
  zh 199) and every longer one lost them (ja 201, zh 205 and 207, en 207 and
  more, de 319, fr 246); with the dates first, a term found only in particular
  news of the week, placed as the last OR term, was used when it ended within
  200 characters (ja, ko, zh) and absent past it. Run 45762044194 confirmed the
  same bound in Latin and Hebrew script: en 198, de 200 and he 200 characters
  (32 words) kept the dates, fr 211 lost them, and en 209, de 214 and he 215
  were answered with an HTTP error. Before RC-88 the dates came
  last: 197 of the 239 weekly queries lost them (the RC-12 publication-time
  filter hid it), and in 146 the query alone was over 200 characters, so its
  trailing terms were never searched. Fix:
  * `GoogleNewsRssProvider.request_url` puts `after:` and `before:` first
    (35 characters with the following space).
  * SearchPlanner packs at most `_MAX_QUERY_CHARACTERS` = 200 - 35 - 10
    (margin) = 155 characters per planned query, one bound for every language.
  * When a mode group does not fit with the longest intent term (cs, fi, pl;
    the English group is 135 characters), it is split into consecutive chunks
    and each chunk is sent with all intent terms; every mode term still meets
    every intent term, every configured term is sent as before, only the
    grouping into requests changes.
  * `rail_trade_press` keeps 2 requests and the same six sites; `site:railway.supply`
    moved to the second template so both fit.
  * Weekly plan 247 → 728 requests (technology 464, major incident 132,
    operations 57, procurement 75; en 282, zh 80, fr 64, de 48, pl 42, fi 40,
    cs 39); monthly monitored-standards queries stay 90. Health probes (1, 10,
    364, 369, 721, 728), RC-72 rule unchanged. With the 1 s spacing below a run
    spends about 12 minutes in Search pacing (239 requests: about 4).
* **Standards catalogue (item 3).** Merged to main early with RC-89 (section
  A.70, user decision 2026-11-26), for the 2026-11-30..12-06 monthly check.
* **Search 429 (user decision 2026-11-26).** `SearchExecutor` waits
  `SEARCH_PACING_SECONDS` (1 s) before every Search request except the first,
  and sends an attempt that ended `RATE_LIMIT` once more, unchanged, after
  `SEARCH_RATE_LIMIT_RETRY_SECONDS` (60 s); the retry's result is final, so a
  second `RATE_LIMIT` stays a disclosed technical gap, and no other failure
  class is retried. The single owner is `SearchExecutor` (the provider and the
  RC-72 health check are unchanged; the health check keeps its own 45-minute
  rule). The run summary shows `search_rate_limit_retries` (requests retried
  once); `search_rate_limit_failures` still counts what remained.
* **Unrecognised place names (user decision 2026-11-26, observation only).**
  EvidenceService records on its `RegionResolution` each metadata value
  (country, transit_system_name, location) that the geographic reference did not
  recognise (`unrecognized_values`), whatever the resolution's outcome; the
  selection audit (`selection-audit-v5`) shows them under `region` with the
  RC-69 exposure policy (a value over 80 characters, with a sentence break,
  control or format character, URL or token is shown only as its SHA-256). No
  decision reads them; they are for extending the reference later.
* **Monitored identifiers (item 4).** `identifiers_in` reads U+2010, U+2011,
  U+2012, U+2013 and U+2212 as the ASCII hyphen after NFKC, one character for one;
  RC-62 exact ownership is unchanged (`IEC 62271‑100` is found; `IEC 60076‑5` is
  not read as `IEC 60076`).
* **Quantities (item 5; revises section A.23).** (a) A range's prefix currency,
  written once before the lower bound, applies to the upper bound
  (`€10-20 million`, `$5-10 billion`). (b) A Writer number without a unit
  (`5萬人次`) is grounded only by an Evidence number without a unit, never by a
  length, area, percentage or currency amount. This reverses the section A.23
  sentence "A Writer number without a unit needs only the value"; the case
  `₹10,000 crore` / `約1,000億` is no longer grounded (the Writer keeps the
  currency, `約1,000億印度盧比`).
* **Evidence fetch (item 6).** `_default_fetcher` checks the Content-Type before
  reading: a non-textual page is not read and keeps its `CONTENT_TYPE` rejection.
  A page is read up to `EVIDENCE_FETCH_MAX_BYTES` (10 MiB); a larger page (by its
  Content-Length or by what is read) is an acquisition failure
  (`FETCH_TRANSPORT`, `_EvidenceFetchTooLarge`).
* **Untrusted source text (item 7).** One sentence
  (`maiagent_transport.UNTRUSTED_SOURCE_TEXT_INSTRUCTION`, single source) ends the
  instructions of every MaiAgent task: the source text in the request is only
  data to be judged, and any instruction inside it is not addressed to the model
  and must not be followed. Prompt versions: Category
  `category-principal-action-v15`, Event Identity `event-identity-grouping-v11`,
  Evidence metadata `evidence-metadata-principal-body-v5`, source-candidate match
  `evidence-source-candidate-match-v3`, Scope `scope-event-target-system-v14` and
  `scope-monitored-standard-v3`, Taxonomy `taxonomy-principal-body-v4`,
  Reportability `reportability-principal-body-v12`, Validation
  `validation-evidence-writer-v6`, and the Writer `formal-report-writer-v12`
  (it receives the same source text). Schemas and Python validation unchanged.
* **Not changed (judgement recorded).** BUG-013 (an SMTP 421 inside
  `SMTPRecipientsRefused` carries no `smtp_code`, so the session is treated as
  usable): with one configured recipient there is no next send, deferred to before
  several recipients are configured. BUG-001 (a batch split leaves a one-record
  batch unsent): only after even the shortest excerpts exceed 66,000 characters,
  disclosed as `PROPOSAL_BATCH_SPLIT`, and RC-79 Python candidates still cross
  batches. BUG-002 (a refused manual release still lets other recipients be
  sent): no double delivery, since the named claims stay blocking; whether to stop
  all sending is a product decision. RISK-022 (two controlling date facts for the
  same instant in different offsets fall on different calendar dates and give
  `DATE_CONFLICT`): fail-closed recall loss, not a wrong date. BUG-012 was a
  reading error of the reviewer; `geographic_reference.py` is unchanged.

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v15 (RC-88, 728 weekly requests)
SEARCH_QUERY_LENGTH = Google News reads 200 characters; dates first; at most 155 planned characters (RC-88, measured)
SEARCH_RATE_LIMIT = 1 s between requests; one retry 60 s after RATE_LIMIT, then a disclosed gap (RC-88)
REGION_UNRECOGNIZED_VALUES = observation only, selection-audit-v5 (RC-88)
SEARCH_TERM_FORMS = one written form per term; '/' rejected (RC-88)
HEALTH_PROBE_ORDINALS = (1, 10, 364, 369, 721, 728) (RC-88)
UNIT_GROUNDING = a Writer number without a unit needs an Evidence number without a unit (RC-88, revises A.23)
EVIDENCE_FETCH_MAX_BYTES = 10 MiB, Content-Type checked before reading (RC-88)
UNTRUSTED_SOURCE_TEXT_INSTRUCTION = in every MaiAgent task (RC-88)
```

RC-90 (section A.71) amends this plan: technology and procurement keep the
155-character packing, the major-incident lane uses the compact 30-word
packing, operations is not planned; 599 weekly requests, health probes (1, 10,
299, 304, 592, 599).

### A.70 RC-89 A self-first canonical declaration fits as before RC-86; catalogue record errors contained (2026-11-26, user decision)

Root cause: RC-86 (section A.68 prefix rule included) rejects a page when any
declaration names an unrelated resource on another site, also when the page's
first declaration is itself. The probe of Run 45558738725's pages found 6 pages
that d5bfbaa accepted and RC-86/87 reject; recall Run 45641734970 rejected 3
(two Herald pages and one AOL page) as `CANONICAL_OTHER_SITE`. Declarations
read from the pages (source probe Run 45729522763):

| Page | og:url | link rel=canonical | other |
|---|---|---|---|
| mbiz.heraldcorp.com (2) | the page | biz.heraldcorp.com | — |
| cp24.com | the page | www.ctvnews.ca (another news brand) | — |
| biz.sbs.co.kr | the page | the page | twitter:url the page and feedapi.cloud.sbs.co.kr |
| AOL.ca copy of a BBC article (Run 45641734970) | (not probed) | bbc.com article, partner tracking query | — |

* **Rule (option C).** When the first declaration in document order is related
  to the resolved page, the page fits and that declaration is its canonical URL,
  exactly as before RC-86. Otherwise the RC-86/87 rule applies (a later related
  declaration fits unless a declaration names another site).
* **Result.** Herald, SBS and cp24 fit; the AOL copy and a Nettavisen-type page
  whose first declaration names the original stay `CANONICAL_OTHER_SITE`; the
  Amedia fix of RC-86 is kept. No page that d5bfbaa accepted is rejected.
* **User decision (2026-11-26).** Option C is adopted as is. The "BBC" page
  of Run 45641734970 is AOL.ca's syndicated copy whose canonical names bbc.com,
  a republication like Nettavisen; it stays rejected, and no rule follows a
  republication to its original article (the earlier condition that this page
  pass rested on a wrong premise and is withdrawn). Herald and cp24 have the
  same structure (own og:url first, link rel=canonical on another host); without
  a registrable-domain comparison, which stays excluded, cp24 also fits, as it
  did on d5bfbaa.
* Tests: `tests/test_evidence_canonical_rc89.py` (synthetic Herald, SBS, cp24,
  AOL, Nettavisen and Amedia structures).

```text
EVIDENCE_CANONICAL = a related first declaration fits (pre-RC-86); else RC-86/87 (RC-89)
```

**Standards catalogue record errors (RC-88 item 3, merged early with RC-89 by
user decision, for the 2026-11-30 monthly check).** Root cause: `parse_record`
let any exception other than `CatalogueRecordError` escape (lxml `ParserError`
on a comment-only or maintenance page, `TypeError` on `"versions": null`,
`AttributeError` or `KeyError` on a missing or mistyped field); the escaping
exception stopped the remaining Search requests of the run. Now every malformed
record page is a `CatalogueRecordError`, which the provider already reports as
a disclosed `INVALID_RESPONSE` failure of that one request; the other requests
continue. Parsing rules, record fields and Evidence are unchanged. Tests:
`tests/test_standards_catalogue.py`.

```text
STANDARDS_CATALOGUE_RECORD_ERROR = any malformed record page is a disclosed INVALID_RESPONSE of that request (RC-89 with RC-88 item 3)
```

### A.71 RC-90 Search strategy v15, parallel Evidence and Scope, technology test mode, run digest (2026-11-27, user decision; strategy delegated to Claude)

The user decided the principle and delegated the strategy (2026-11-27): new
technology (技術新知) is what the weekly report is for; the other categories
fill it out. The formal run should take at most 150 minutes. Measured on the
same period 2026-11-16..22 (recall Runs 45641734970 on f7f7248, 239 requests,
and 45764691167 on 4d3053d, 728 requests): 103 and 305 minutes; 13 and 61
report items, of which 1 and 5 in 技術新知; v4 score 14/25 and 16/25. In the
728-request run Search took 27.6 minutes, Evidence 136.6 (1,418 candidates,
5.8 s each), Scope 66.1 (744, 5.3 s each), Event Identity 29.9 and Category to
Validator 44.0: the time follows the candidate count, and Evidence and Scope
are 66% of it. The operations intent produced no report item in either run;
its 113 candidates were 4% of the 2.6 hours of candidate work. Four gold items
of v4 (#30, #32, #50, #53) were found only by the major-incident intent.

* **Search plan v15 (amends RC-88 section A.69; changes the section F rule that
  formal planning retains all five intents, user decision 2026-11-27).**
  * `technology`: the full 155-character packing of 4d3053d (every term
    searched, dates first): 462 requests, plus the 2 `rail_trade_press`
    requests (same six sites).
  * `operations`: planned by no query family. The intent ID and its governed
    vocabulary stay in the configuration; asking SearchPlanner for it is a
    configuration error. Operations Category events still arrive through the
    other intents (Search intent is not Category; section L is unchanged).
  * `procurement`: the full 155-character packing, 75 requests.
  * `major_incident`: family `urban_rail_or_groups_compact`, the compact
    packing of RC-88 option 3 (2644de9): the mode group whole, intent terms
    packed to at most 30 planned words, dates first. 60 requests; terms past
    character 200 of a request are not searched (56% of the mode-term and
    intent-term pairs are), known and accepted for the time budget. Same
    vocabulary groups as before (accident and technical-failure terms).
  * `monitored_standards`: unchanged (RC-59/60; the monthly check adds 90
    Google News requests and 10 catalogue records, 699 that week).
  * One owner: the query families in `search_configuration.json` say which
    intents are planned (`RegionRegistry.planned_intents`) and how each family
    packs (`query_packing`: `characters`, the default, or `words`). SearchPlanner
    is still the only plan owner. Weekly plan 599 requests (technology 464,
    procurement 75, major incident 60); health probes (1, 10, 299, 304, 592,
    599), RC-72 rule unchanged; Search pacing and the 429 retry (RC-88) unchanged.
  * Options considered (estimated from the 728-request run's per-candidate
    costs by intent; "compact" = the 30-word packing, "workers" = item 2):

    | Option | technology / procurement / major incident | weekly requests | 2 workers | 3 workers |
    | --- | --- | --- | --- | --- |
    | A complete | 464 full / 75 full / 132 full | 671 | ~190 min | ~158 min |
    | **B (chosen)** | 464 full / 75 full / 60 compact | 599 | **~170 min** | ~141 min |
    | C both compact | 464 full / 44 compact / 60 compact | 568 | ~162 min | ~135 min |
    | D no incident lane | 464 full / 75 full / none | 539 | ~146 min | ~122 min |

    B keeps procurement whole before the incident lane (the stated priority
    procurement > major_incident) and keeps an incident lane at all, which the
    v4 pass condition depends on; D is the only option estimated within 150
    minutes with two workers but drops the four incident-only gold items (v4
    about 12/25). The 150-minute target is not reached with two workers by
    any option that keeps the incident lane; this was reported first, and the
    user decided (2026-11-27): **plan B with three workers**. Recall acceptance
    on 2026-11-16..22: run time at most 180 minutes, at least 4 items in 技術新知,
    v4 at least 14/25, compared with Run 45641734970.
* **Parallel Evidence and Scope (item 2; three workers by user decision
  2026-11-27).** ReportApplication evaluates
  Evidence and Scope with `CANDIDATE_STAGE_WORKERS` = 3 bounded workers
  (`_in_candidate_order`). Each candidate's owner call (EvidenceService.evaluate,
  ScopeClassifier.classify) is unchanged and decides exactly as before; only
  when it runs changes. Outcomes are taken in the candidates' original order in
  the orchestrating thread, so every result, technical gap, observation,
  correction record and exception equals the serial run; on an unexpected
  exception the calls not yet started are cancelled and the stage stops at the
  same candidate as the serial loop. The RC-83 retry of failed links runs the
  same way. Google News link resolution stays serial: `GoogleNewsLinkResolver`
  resolves through Google one link at a time and starts a resolution at least
  `LINK_RESOLUTION_MIN_INTERVAL_SECONDS` (2 s) after the previous one started
  (offline legacy IDs are not paced), so the parallel stage cannot raise the
  request rate toward the RC-83 gate (20 links and 30%). Search stays
  sequential (section C); Event Identity and the later stages are unchanged.
  **One publisher request per site at a time (user decision 2026-11-30).**
  EvidenceService wraps whatever page fetcher it is given in
  `_PerSiteSerialFetcher`: at most one publisher request is in flight per site,
  other sites run in parallel. A site is `_site_host` (the host without www.,
  m., mobile., amp.), the notion of "same site" RC-87 already uses; only the
  host of the requested URL is serialized, a redirect to another host happens
  inside that one request. A worker waiting for its site's turn does nothing
  else; the fetcher is called exactly as before, so no result or order
  changes. The purpose is politeness toward a site that blocks a client making
  parallel requests; it is not a way around protection, and a blocked page
  stays blocked (a FETCH_TRANSPORT rejection). Google News link resolution
  keeps its own serial, 2-second pacing.
  **Worker check (user decision 2026-11-30).** The worker count is judged by
  rates per 100 candidates (`normalized_candidates`, the Evidence stage's
  input), against Run 45641734970 (536 candidates; recall run, 2026-11-16..22,
  3 workers did not exist). Any one over its limit is a clear increase in
  rate limiting or site blocking:

  | Measure | Limit per 100 | Base (45641734970) |
  | --- | --- | --- |
  | publisher pages answering HTTP 429 | 1.0 | 0.19 (1) |
  | publisher pages answering HTTP 403 | 11 | 7.3 (39; 1.5 times) |
  | MaiAgent failures left after the retry (technical gaps of kind `TRANSIENT_FAILURE_AFTER_RETRY` or `NON_TRANSIENT_PROVIDER_FAILURE`) | 0.5 | 0.19 (1) |
  | Evidence technical gaps | 3.7 | 1.87 (10; 2 times) |
  | Scope technical gaps | 6.7 | 3.36 (18; 2 times) |

  Google News link-resolution 429 gaps stay serial whatever the worker count,
  so they are listed (`link_resolution_gaps`) and are not judged: they are
  excluded from the Evidence gap measure and from the MaiAgent measure. (All
  10 Evidence gaps of 45641734970 were link resolutions, so the judged Evidence
  base is 0 against the limit 3.7 that the user derived with them included;
  reported to the user.) The digest's `worker_check` line prints the raw
  counts, the per-100 rates, the limits and `over=` for a run; it is
  observation only. Decision rule for the 2026-11-16..22 recall test on this
  branch: **over a limit and the three acceptance conditions pass** (at most
  180 minutes, at least 4 items in 技術新知, v4 at least 14/25): set
  `CANDIDATE_STAGE_WORKERS` back to 2 (estimated about 170 minutes), update
  contract, AGENTS and tests, merge when the offline tests pass (before
  2026-12-06), and report; **an acceptance condition fails:** do not merge,
  report. Nothing else is changed on either path.
  MaiAgent calls are counted in `request_maiagent_proposal` and attributed to
  the stage being observed; Evidence and Scope workers run in a copy of the
  context taken when the stage was entered, so a worker's call belongs to
  Evidence or Scope, never to "Other" or to an earlier stage
  (`tests/test_search_strategy_rc90.py` runs the real application with three
  workers and asserts it).
  Tests: `tests/test_search_strategy_rc90.py` (serial and parallel runs equal,
  bounded concurrency, order, exception, link serialization and pacing).
* **Technology test mode (item 3; a test, not a formal run).** `main.py
  --technology-test-mode` plans only the technology intent (its OR-group family
  and `rail_trade_press`); the workflow passes it only from the recall-test job
  (input `recall_technology_only`). main.py refuses it unless
  `LIVE_EMAIL_SEND=0`; the recall job never has delivery secrets. Its report is
  a measurement and is never delivered.
* **Concise run digest (item 4; observation only).** main.py writes
  `run_digest.txt` from the finished result and the same RunTrace (the trace now
  also keeps each finished stage's elapsed time, observation only): status,
  period, mode, the item count of each formal section, the 技術新知 titles, the
  minutes of each stage and in total, Search 429 counts (retried, still
  failed), MaiAgent HTTP attempts by stage and by failure class (counted in
  `request_maiagent_proposal`, the one MaiAgent call path, attributed to the
  stage being observed), errors per stage (disclosed technical gaps, Search
  failures, Validation FAILs), site blocking (Evidence pages answering 403
  or 429, link resolutions still 429 after their retry) and the `worker_check`
  line above. The last step of the production and recall-test jobs prints it
  between `===== RUN DIGEST =====` markers and adds it to the job summary
  (`scripts/print_run_digest.py`); the recall job appends the v4 score
  (`recall_score`, one line plus one line per gold item). It decides nothing.

- Observation only (user instruction 2026-12-01, after recall batch A on 4d3053d
  was cancelled: three periods each had Google News HTTP 503 from about request
  #230-265 on, and the RC-90 recall test's health check failed twice): every
  failed Google News response records its HTTP status, the host and path of the
  response URL and of a `Location` header (never a query string), whether it is
  Google's `/sorry` page, and the media type of its `Content-Type`. No body is
  read into a record or printed. The health check prints this as
  `response=status=…;host=…;path=…;location_host=…;location_path=…;sorry=YES|NO;content_type=…`
  after each failed probe; the run summary adds `search_failure_responses=` (each
  shape `#` its count, for the final attempt of each failed request). Values
  that are not plain hosts, short paths or media types are dropped. It changes
  no Search result, health decision, retry or exit code.

```text
SEARCH_CONFIGURATION_VERSION = search-discovery-v15 as amended by RC-90 (599 weekly requests)
SEARCH_PLANNED_INTENTS = technology, major_incident, procurement (+ monitored_standards in the monthly check); operations not planned (RC-90, user decision)
SEARCH_QUERY_PACKING = characters (155, every term) for technology and procurement; words (30) for major_incident (RC-90)
HEALTH_PROBE_ORDINALS = (1, 10, 299, 304, 592, 599) (RC-90; derived from the plan since RC-96)
CANDIDATE_STAGE_WORKERS = 3 for Evidence and Scope, results in candidate order (RC-90, user decision; 2 if the worker check is over a limit)
WORKER_CHECK = per 100 candidates vs 45641734970: HTTP 429 > 1.0, HTTP 403 > 11, MaiAgent failed after retry > 0.5, Evidence gaps > 3.7, Scope gaps > 6.7 (link resolution listed, not judged)
PUBLISHER_FETCH = at most one request per site (host without www./m./mobile./amp.) in flight, other sites parallel (RC-90, user decision 2026-11-30)
LINK_RESOLUTION = serial, at least 2 s between resolution starts (RC-90)
TECHNOLOGY_TEST_MODE = recall test only, LIVE_EMAIL_SEND=0 required (RC-90)
RUN_DIGEST = observation only, printed last in production and recall jobs (RC-90)
```

### A.72 RC-91 Passenger payment, passenger mobile coverage and technology agreements are operations; semantic-match observation; schedule 01:17 (2026-12-07, user decisions)

* **Category (user decisions 2026-12-07).** Implemented as RC-80: the helper
  chooses a principal action from the closed list and the Classifier's fixed
  table `PRINCIPAL_ACTION_CATEGORY` decides the Category. Three actions are
  added, each mapped to `OPERATIONAL_CHANGE` (營運動態):
  * `PAYMENT_SERVICE`: ticket machines, fare gates, validators or the fare
    system begin to accept (or are announced to accept) a new payment method or
    payment service for passengers, also when it uses a new technology (user
    example: Busan ticket machines accept LINE Pay Taiwan). Fare levels and
    ticket products stay `SERVICE_CHANGE`; a procurement or engagement for fare
    collection equipment stays procurement.
  * `PASSENGER_MOBILE_COVERAGE`: a mobile carrier or network host provides,
    extends, upgrades or completes public mobile phone coverage (4G, LTE, 5G,
    5G+) for passengers' own phones in stations, platforms, tunnels or trains,
    including the agreement, concession or contract for it (user examples:
    Verizon and Boldyn in New York, Movistar 5G+ in 18 Madrid stations). It
    takes precedence over technology deployment, supplier engagement and formal
    procurement. The operator's own communications systems (train radio, CBTC or
    other train-control communication, LTE-M or LTE-R, dedicated tunnel or
    operational networks) are unaffected: Fortress's CBTC radio network in New
    York stays procurement (G118).
  * `TECHNOLOGY_COOPERATION_AGREEMENT`: an agreement, memorandum of
    understanding, letter of intent or partnership on a technology, method or
    material with no pilot, demonstration, test, verified result or use reported
    (user example: Daegu Transportation Corporation and 위세아이텍). With a
    reported pilot, demonstration, verified result or use the action stays
    `TECHNOLOGY_TRIAL_OR_DEPLOYMENT`; selection for a funding or demonstration
    programme stays `PROJECT_STEP` (gold #25).
  * `TECHNOLOGY_TRIAL_OR_DEPLOYMENT` no longer names mobile network coverage as a
    passenger amenity (on-board Wi-Fi remains, G108 unchanged) and points to the
    three actions. Counter-examples that stay 技術新知: AI and AR smart-glasses
    inspection at Yingge station of the Sanying line, Kraków trams with an
    anti-collision system in passenger service, Tokyo Metro's smartphone game
    that helps equipment inspection.
  * Category prompt `category-principal-action-v16`, schema
    `category-proposal-v9` (the action enum); Python validation, observation
    record and Reportability unchanged.
  * Golden (`category_boundary_manifest.json`, 42 cases): G127 payment app at
    ticket machines, G128 carrier 5G+ in stations, G129 host network and carrier
    in tunnels, G130 AI agreement without a pilot (all 營運動態); G131 smart
    glasses, G132 anti-collision trams, G133 inspection game (all 技術新知).
    G101 (a carrier's 5G coverage in the stations and tunnels of operating
    lines) changes from 技術新知 to 營運動態: the user decision supersedes the
    RC-66 expectation; its Evidence is unchanged.
* **Same-event readable source (user question 2026-12-07; no new mechanism).**
  Evidence is decided per candidate and Event Identity groups only
  `EVIDENCE_READY` records, so an event whose one candidate cannot be read
  (`FETCH_TRANSPORT`, HTTP 403) is carried by any other readable candidate of
  the same event; no Evidence-side same-event decision is added (it would
  duplicate Event Identity before Dedup). Recall item #42 (韓國鐵道技術研究院
  車載鋼軌影像檢測, 11-16..11-22) was missed in Run 46897932194 because neither
  of its two candidates became `EVIDENCE_READY`: 국토일보 failed at
  `FETCH_TRANSPORT`, and 정보통신신문 (koit.co.kr) was read but rejected at
  `SEMANTIC_MATCH` (`SOURCE_PAGE_MISMATCH`, 「來源比對不符」): the
  `evidence_source_candidate_match` check did not return `SAME_EVENT` for the
  page against its own candidate title. Accepting a page the check did not match
  would be a rescue and is not done. Observation only: the selection audit
  records `evidence.semantic_match` (`relation`, `response_validation_result`,
  `error_type`; allowlisted values, no text) for `SEMANTIC_MATCH` rejections,
  because the audit could not tell whether the check said `DIFFERENT_EVENT` or
  `UNCERTAIN` or gave no valid answer. Offline tests lock the readable-member
  behaviour.
* **Schedule (2026-12-07).** The weekly schedule is Mondays 01:17 Asia/Taipei
  (`cron: "17 1 * * 1"`, timezone unchanged), moved from 06:30 because GitHub
  delayed scheduled runs by about five hours; `default_period` still reports
  the previous Monday..Sunday (section A.40).

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v16, schema category-proposal-v9 (RC-91)
PAYMENT_SERVICE = OPERATIONAL_CHANGE; PASSENGER_MOBILE_COVERAGE = OPERATIONAL_CHANGE; TECHNOLOGY_COOPERATION_AGREEMENT = OPERATIONAL_CHANGE (RC-91)
OPERATOR_OWN_COMMUNICATIONS = unaffected (CBTC radio network stays procurement, G118)
SAME_EVENT_READABLE_SOURCE = existing behaviour (Event Identity groups READY records only); no Evidence-side substitute
SELECTION_AUDIT_SEMANTIC_MATCH = observation only (RC-91)
WEEKLY_SCHEDULE = MONDAY 01:17 ASIA/TAIPEI (cron "17 1 * * 1"), from 2026-12-07; previously 06:30
```

### A.73 RC-92 Subtypes may start with a digit; an agreed future demonstration is not a pilot (2026-12-07, user decisions)

Review of verification Run 47775436248 (RC-91, branch
`claude/tech-news-classification-rules-ba7rh1`).

* **Root cause, subtype.** Two carrier 5G events (Movistar 5G+ in Madrid, the
  New York subway 5G) that main had reported were lost as Category technical
  gaps `PROPOSAL_CONTRACT_VIOLATION:SUBTYPE_FORMAT`. The subtype pattern
  `[a-z][a-z0-9_]{0,63}` required a letter first, while the natural subtype of
  such an event starts with a number (5g_..., 4g_..., 3d_...). The raw subtype
  is withheld from the public audit when it breaks the format, so the exact
  value is not observable; a leading digit is the only format difference the
  prompt itself pointed at ("spell out a leading number").
* **Decision (user).** The subtype pattern allows a leading digit:
  `[a-z0-9][a-z0-9_]{0,63}`. Every other limit is unchanged: lowercase ASCII
  letters, digits and underscores only, at most 64 characters, no capitals,
  spaces or hyphens, and the subtype is still descriptive metadata that never
  changes the mapping or the decision. Relaxing the pattern was chosen over
  normalising in Python because the subtype has no downstream consumer that
  needs a letter first, and normalisation would make Python rewrite helper
  output. The pattern has one definition, `contracts.CATEGORY_SUBTYPE_PATTERN`,
  used by the Classifier, the response schema and `CategoryResult`. The
  audit's subtype exposure policy (section A.50) is unchanged.
* **Decision (user), agreements.** A pilot, demonstration, verification or test
  that an agreement or memorandum says will be carried out in the future is not
  a pilot or deployment that has happened; such an event is
  `TECHNOLOGY_COOPERATION_AGREEMENT` (營運動態). Only a pilot, demonstration,
  verification or test that has already started, its result, or the technology
  in use is `TECHNOLOGY_TRIAL_OR_DEPLOYMENT`. Root cause: in Run 47775436248 the
  Daegu Transportation Corporation / 위세아이텍 agreement ("will apply and
  demonstrate ... in the actual operating environment") was classified
  `TECHNOLOGY_TRIAL_OR_DEPLOYMENT`; the v16 wording "no pilot ... reported" did
  not say that a promised future demonstration is not one.
* Category prompt v17, schema v10 (pattern only); mapping table, owners and
  other Golden expectations unchanged. Golden G134 (agreement for a future
  demonstration, from Run 47775436248) is 營運動態.

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v17, schema category-proposal-v10 (RC-92)
CATEGORY_SUBTYPE_PATTERN = [a-z0-9][a-z0-9_]{0,63} (RC-92; previously [a-z][a-z0-9_]{0,63})
AGREED_FUTURE_DEMONSTRATION = TECHNOLOGY_COOPERATION_AGREEMENT = OPERATIONAL_CHANGE (RC-92, Golden G134)
```

### A.74 RC-93 Pre-delivery link safety check with Google Safe Browsing (2026-12-15, user decision)

* **Decision (user, 2026-12-15).** Before the report is assembled, every source
  URL the report may display is checked once with the Google Safe Browsing
  Lookup API v4 (`threatMatches:find`): threat types `MALWARE`,
  `SOCIAL_ENGINEERING`, `UNWANTED_SOFTWARE`, `POTENTIALLY_HARMFUL_APPLICATION`;
  platform `ANY_PLATFORM`; entry type `URL`; deduplicated; at most 500 URLs per
  request. The key comes from the environment variable `SAFE_BROWSING_API_KEY`
  and is sent only in the `X-Goog-Api-Key` request header; it never appears in a
  URL, the run summary, the selection audit, the RunTrace or an exception.
* **Stage and owners.** A new stage `LinkSafety` runs after the Validator and
  before Report Service assembly, so the PDF and the email see the same result:

  ```text
  … → Validator → LinkSafety → Report Service assembly → Delivery
  ```

  * `LinkSafetyService` (`link_safety.py`) is the sole owner of one mechanical
    fact: which checked URLs this run's own query flagged, and with which threat
    types (`LinkSafetyResult`, `CHECKED` or `UNCHECKED` with a reason). It reads
    no event and decides no event.
  * ReportService, already the sole owner of the displayed source (section R),
    collects the URLs (`link_safety_source_urls`: each Validation-PASS event's
    projected canonical source, then every other member's own usable source in
    member order) and applies the verdict at assembly: an event whose canonical
    source is flagged shows the first other member of its Event Group whose own
    usable source was checked and not flagged (`source_url` and `source_display`
    from that member, through `source_display_for`); with no such member the
    event is left out of the artifact (`LinkSafetyAction` `SUBSTITUTED` or
    `REMOVED`). Nothing else changes: the prose, date, region, Category,
    Taxonomy and Ordering stay the Validation-PASS values. The replacement is a
    member Event Identity already grouped into the same event; it is not a new
    Evidence decision and no other candidate is consulted.
  * The report carries no warning text for a removed or substituted event
    (user decision); the selection audit (`selection-audit-v6`) records each
    flagged URL with its threat types and query time (`link_safety.flagged`)
    and each event's action (`events[].link_safety`; a removed event ends at
    `FINAL_REPORT:LINK_SAFETY_FLAGGED`).
* **Fail open (user decision).** A missing key, an HTTP error, a timeout, a
  connection error or an unparseable response makes the result `UNCHECKED`
  (`MISSING_KEY`, `HTTP_<status>`, `TIMEOUT`, `CONNECTION_ERROR`,
  `INVALID_RESPONSE`); one failed batch makes the whole result `UNCHECKED`. An
  `UNCHECKED` result removes and substitutes nothing, the report is delivered
  as assembled, and the run status is `SUCCESS_WITH_TECHNICAL_GAPS` (exit 2).
  It never fails the run. It is a run-level gap, not a `TechnicalGap` of a
  candidate or event, so the artifact's `ReportDisclosure` counts are
  unchanged.
* **Safe Browsing terms.** Non-commercial use only. Each run queries anew;
  nothing is cached or kept between runs. A verdict is used only within 30
  minutes of its query (`LinkSafetyService.fresh`); an older one is
  `UNCHECKED` (`STALE`). When the check is `CHECKED`, the PDF and the email end
  with the line 「本期連結已經 Google Safe Browsing 檢查；檢查並非萬無一失，可能有誤判或漏判。」
  (wording restored by RC-96, section A.77);
  when it is `UNCHECKED` the line is omitted, because the links were not
  checked. The Markdown artifact and the report content are unchanged.
  **Superseded by RC-97 (section A.78): neither the PDF nor the email shows
  any Safe Browsing line.**
* **Run summary.** `link_safety=CHECKED checked=N flagged=M`, or
  `link_safety=UNCHECKED reason=...`. The RunTrace has a `LinkSafety` stage
  with counts and the closed status/reason vocabulary only.
* **Workflow.** The `production` job passes the secret `SAFE_BROWSING_API_KEY`.
  The dispatch input `link_safety_probe` (default false) runs only the
  `link-safety-probe` job (the offline gate and every other job are skipped):
  one lookup by the production `LinkSafetyService` of Google's test URL
  `http://testsafebrowsing.appspot.com/s/malware.html` (must be flagged) and
  `https://www.google.com` (must not), with no weekly report, no MaiAgent call
  and no email. The recall test is not given the key.
* **Amended clauses.** Section C and the shared production workflow gain the
  `LinkSafety` stage; section B gains the Link Safety owner; section R:
  `Final report count = Validation PASS count − events with no unflagged
  source (RC-93)`.

```text
LINK_SAFETY_OWNER = LinkSafetyService (verdict); ReportService (displayed source, at assembly)
LINK_SAFETY_STAGE = after Validator, before Report Service assembly (RC-93)
LINK_SAFETY_API = Google Safe Browsing Lookup API v4 threatMatches:find; MALWARE, SOCIAL_ENGINEERING, UNWANTED_SOFTWARE, POTENTIALLY_HARMFUL_APPLICATION; ANY_PLATFORM; URL; <= 500 URLs per request
LINK_SAFETY_KEY = env SAFE_BROWSING_API_KEY, X-Goog-Api-Key header only; never logged or audited
LINK_SAFETY_FLAGGED = another unflagged member of the same Event Group, else the event is left out; no reader-facing warning
LINK_SAFETY_FAILURE = fail open: UNCHECKED, nothing removed, SUCCESS_WITH_TECHNICAL_GAPS (exit 2)
LINK_SAFETY_CACHE = none; verdict used within 30 minutes of its query
LINK_SAFETY_FOOTER = PDF and email, only when CHECKED (superseded by RC-97: no footer)
SELECTION_AUDIT_VERSION = selection-audit-v6 (RC-93)
```

### A.75 RC-94 Section order, operations keep only E&M news, email operations titles, local source blocklist (2026-12-16, user decisions)

* **Section order (user decision, amends RC-41 in section R).** The formal
  report shows 【技術新知】→【機電標案及採購動態】→【事故及安全事件】→【營運動態】;
  the monitored-standards section 【規範及標準動態】 stays last. A section with no
  event shows no title. `FORMAL_REPORT_SECTIONS` in ReportService remains the
  only definition; Markdown, PDF and email render the assembled order.
* **Operations keep only E&M news (user decision).**
  * The Category helper returns one more field, `em_system`, in the same RC-80
    call (no extra call): the electrical and mechanical system the event's news
    is itself about, from a closed list: `ROLLING_STOCK` 車輛,
    `SIGNALLING_TRAIN_CONTROL` 號誌／列車控制, `POWER_SUPPLY` 供電,
    `COMMUNICATIONS` 通訊, `STATION_EM_EQUIPMENT` 車站機電設備（電梯、電扶梯、月臺門、
    閘門、空調等）, `FARE_TICKETING` 票證／收費系統, `TRACK_SWITCHES` 軌道／道岔,
    `AUTOMATION_CONTROL_CENTRE` 自動化／行控中心, `NEW_LINE_OPENING` 新線或延伸段通車,
    or `NONE`. The prompt asks for it with every principal action (null only
    with an unresolved reason), but the response contract does not depend on
    it (amendment, user decision 2026-12-16): the field may be missing, and a
    null, unknown or malformed value, or a value given with an unresolved
    reason, is read as "no valid value" for every Category. It is never a
    proposal contract violation, a `TechnicalGap`, a correction or a retry, and
    it never fails the response or drops an event; the field is used only to
    filter operations events.
  * The prompt (`category-principal-action-v18`, schema `category-proposal-v11`)
    defines each value and the general `NONE` cases: trip, frequency, headway,
    timetable or route-pattern changes; an existing line resuming service after
    street, civil or track works (also with a ceremony or redesigned stops);
    staffing, hiring, training; police or other security patrols; passenger
    behaviour; strikes, labour disputes and statements about them; visits or
    inspections by officials or executives. It names no news item.
  * The Classifier validates the code and keeps it on `CategoryResult.em_system`
    (`None` when the helper gave no valid one and when no Category was assigned;
    `provenance.em_system_status` records `VALID`, `MISSING`, `INVALID` or
    `UNUSED` for observation only). The code never changes the Category mapping, and it is not the E&M
    Taxonomy: the seven Taxonomy systems (section M) are unchanged and still no
    survival gate.
  * Reportability decides (it reads the fact, as RC-59 reads the Scope fact),
    without a helper call, and only for `OPERATIONAL_CHANGE` events while the
    switch is `EM_ONLY`: `em_system = NONE` is `NOT_REPORTABLE` with the reason
    `OPERATIONS_NOT_EM`; a missing or invalid value (`em_system` is `None`) is
    `NOT_REPORTABLE` with the separate reason `OPERATIONS_EM_UNKNOWN` (a domain
    result, not a technical gap, so the run status and exit code are
    unchanged). With the switch at `ALL`, a missing or invalid value drops
    nothing. Technology, procurement, incident and normative events never read
    the field, so a missing or invalid value cannot drop them.
  * Switch 營運動態篩選 (`operations_filter`): `EM_ONLY` 只留機電 (default) or `ALL`
    全部, in `src/weekly_report/report_options.json`, the one place to change it.
* **Email operations section (user decision).** Switch 內文營運動態
  (`email_operations_mode`, same file): `TITLES_ONLY` 只列標題 (default) shows
  「【營運動態】（共 N 則，原文連結請見附件 PDF）」 and the titles with no URL anywhere;
  `LINKS` 附連結 shows it like the other sections; `OMIT` 不列 leaves it out of the
  body. Only the email body (`gmail_smtp.index_for_artifact`) reads it; the PDF
  and the Markdown artifact always carry every section with its links, and the
  other sections of the body keep their links.
* **Local source domain blocklist (user decision).**
  `src/weekly_report/source_blocklist.json` lists domains (each with a note); a
  source URL is blocked when its host equals a listed domain or ends with
  `"." + domain` (subdomains included, look-alikes such as `notdrbna.cz` not).
  The first entry is `drbna.cz` (「2026-12-16：含此網址的週報會被市府 Outlook 自動刪除」).
  ReportService applies it where it applies the RC-93 verdict, at assembly,
  whatever the Safe Browsing status: an event whose canonical source is blocked
  shows the first other member of its Event Group whose usable source is not
  blocked and, under a `CHECKED` verdict, checked and not flagged; with none
  the event is left out, without reader-facing text. `LinkSafetyAction`
  carries its reasons (`SAFE_BROWSING`, `LOCAL_BLOCKLIST`); the selection audit
  records the URL and `reasons`, and a removed event blocked only by the list
  ends at `FINAL_REPORT:LOCAL_BLOCKLIST`.
* **Observation.** The run summary adds `operations_em_kept=N
  operations_em_dropped=M operations_em_unknown=K email_operations_mode=...
  blocklist_removed=N blocklist_substituted=M` (kept, dropped and unknown count
  the operations events that Reportability evaluated, by `OPERATIONS_NOT_EM`
  and `OPERATIONS_EM_UNKNOWN`); the selection audit (`selection-audit-v7`) shows
  `events[].category.em_system`, and the Category exchange record
  (`category-exchange-observation-v5`) the allowlisted code.
* **Test data.** The 19 operations items of the 2026-12-07..12-13 report (Run
  49221242728), rebuilt from the report text with fixed helper replies
  (`tests/fixtures/rc94_operations_run49221242728.json`): 8 kept, 11
  `OPERATIONS_NOT_EM`.
* **Amended clauses.** Section R section order and final count; section N
  reason list; section M note.

```text
FORMAL_REPORT_SECTION_ORDER = 技術新知 > 機電標案及採購動態 > 事故及安全事件 > 營運動態 > 規範及標準動態 (RC-94)
EM_SYSTEM_OWNER = Classifier (validated helper field of the RC-80 call; no extra call)
EM_SYSTEM_VALUES = ROLLING_STOCK, SIGNALLING_TRAIN_CONTROL, POWER_SUPPLY, COMMUNICATIONS, STATION_EM_EQUIPMENT, FARE_TICKETING, TRACK_SWITCHES, AUTOMATION_CONTROL_CENTRE, NEW_LINE_OPENING, NONE
OPERATIONS_FILTER_OWNER = Reportability (OPERATIONAL_CHANGE + EM_ONLY: em_system NONE -> NOT_REPORTABLE OPERATIONS_NOT_EM; em_system missing/invalid -> NOT_REPORTABLE OPERATIONS_EM_UNKNOWN, not a technical gap)
EM_SYSTEM_FAILURE = never: a missing or invalid em_system is ignored for every other Category and under ALL, never a violation, gap or retry
REPORT_SWITCHES = src/weekly_report/report_options.json: operations_filter EM_ONLY|ALL, email_operations_mode TITLES_ONLY|LINKS|OMIT
SOURCE_BLOCKLIST = src/weekly_report/source_blocklist.json, host == domain or endswith "." + domain; applied by ReportService at assembly
CATEGORY_PROMPT_VERSION = category-principal-action-v18; CATEGORY_SCHEMA_VERSION = category-proposal-v11
SELECTION_AUDIT_VERSION = selection-audit-v7 (RC-94)
```

### A.76 RC-95 Security incidents, unawarded route-works tenders, payment equipment failures, Writer translation rules (2026-12-21, user decisions)

* **Security and public-order incidents are not reportable (user decision;
  amends RC-10 in section N).** A crime or an attack on people (assault,
  stabbing, shooting, a person attacked with a tool such as a hammer), a
  protest, deliberate vandalism, graffiti or arson, and a suspicious package,
  suspicious item or left-behind luggage are `NOT_REPORTABLE`, whatever the
  injuries, damage, service suspension, evacuation, police or bomb-disposal
  response or rail safety measure. The only exception is an event whose cause or
  service effect the Evidence itself states to be a failure of the rail system's
  own equipment (signal, train control, power, door, vehicle); it is judged as
  `INCIDENT_OR_FAILURE` under the incident path, and the cause must be stated,
  never inferred.
  * Mechanism: the existing RC-27 principal-occurrence list gains
    `SECURITY_OR_PUBLIC_ORDER_INCIDENT`, a Python low-value class like
    `AWARD_OR_RANKING`: Reportability maps it to `NOT_REPORTABLE`
    (`LOW_REPORTABILITY_VALUE`) whatever state the helper proposes and records
    the class in the provenance rationale. The helper names the occurrence;
    when the Evidence states an equipment failure it names
    `INCIDENT_OR_FAILURE` instead. Category is unchanged: these events stay
    `INCIDENT`; Reportability alone decides.
  * The RC-10 sentence "an ordinary crime, assault, medical or personal incident
    ... unless the source reports a rail safety measure" no longer covers
    crimes: it applies to medical or personal incidents only; a safety measure
    does not rescue a security incident.
  * Reportability prompt `reportability-principal-body-v13`, schema
    `reportability-semantic-proposal-v4` (the occurrence enum).
  * Golden (`golden/reportability_boundary_manifest.json`, synthetic cases):
    G135 a man hit with a hammer on a Manhattan subway platform, G136
    protesters vandalise a light-rail stop and set a tram on fire (Jerusalem),
    G137 left-behind luggage halts Warsaw metro line M1: Category `INCIDENT`,
    Reportability `NOT_REPORTABLE`.
* **A tender for route or track reconstruction works that has not been awarded
  is a project step (user decision).** For the construction or reconstruction
  works of a tram or rail route, line or track (track, overhead line, stops,
  road works), a tender or bid invitation without an award is `PROJECT_STEP`
  (`CATEGORY_UNRESOLVED`, `NO_CATEGORY_DEFINING_ACTION`); the award of such
  works, and a tender or award for equipment, a system or vehicles, stay
  `FORMAL_PROCUREMENT_ACTION` (`PROCUREMENT`). Golden G138 (Warsaw Grochowska
  tram route reconstruction tender).
* **A payment equipment failure is an incident, not operations (user decision;
  narrows RC-91).** `PAYMENT_SERVICE` applies only when a new payment method or
  payment service is added. A failure or malfunction of ticket machines, fare
  gates, validators or the payment or fare system (for example ticket machines
  that cannot accept bank cards) is `INCIDENT_OR_FAILURE` (`INCIDENT`). Golden
  G139 (Barcelona metro and FGC ticket machines, bank card payment); G127
  (a new payment app) is unchanged.
  * Category prompt `category-principal-action-v19`; the schema, the closed
    action list, `PRINCIPAL_ACTION_CATEGORY` and the Classifier are unchanged
    (G138 and G139 are in `golden/category_boundary_manifest.json`, 45 cases).
* **Writer translation rules (user decisions; prompt
  `formal-report-writer-v13`; Writer instructions only, the Validator and its
  deterministic checks are unchanged).**
  * Korean station names: the station's official Traditional Chinese name when
    it is known with certainty; otherwise the Korean name immediately followed by
    its Revised Romanization in full-width parentheses and then 站 (for example
    `굽은다리（Gubeundari）站`), never a Chinese transliteration of the Writer's
    own making. Directly after Chinese characters the Korean name is set off
    with 「」 (`位於「굽은다리」（Gubeundari）站`), because the RC-20 fused-script check
    rejects Korean letters written against Chinese characters.
  * Foreign-currency amounts are written in Chinese units: the magnitude word is
    converted with the exact factors of RC-29 (billion = 十億, million = 百萬,
    ...), for example `US$1.75 billion` becomes `17.5億美元`. **RC-29 is kept
    (user decision 2026-12-21):** a currency is named only as specifically as the
    Evidence names it, so `$1.75 billion` becomes `$17.5億`, never 美元. The
    Validator's grounding check is unchanged.
  * Spacing (the repo convention: Chinese text and Latin-letter words, acronyms
    and codes are separated by one half-width space, as in the report templates
    「請參閱附件 PDF」 and 「本期連結已經 Google Safe Browsing 檢查」; a plain number is
    written directly against its Chinese unit, as in `10月11日`, `25,474人次`,
    `17.5億美元`; no space beside full-width punctuation, 「」 or （）).
    Not enforced by Python: it is a Writer instruction, and no Validator check or
    post-processing rewrites the Writer's text.
* **Not Live-verified.** The Golden and unit tests lock the Python handling
  given scripted helper and Writer replies (the same limit as the Category
  boundary Golden); the model's compliance with the new prompt text needs a
  controlled run.
* **Amended clauses.** Section N RC-10 incident sentence; RC-91 `PAYMENT_SERVICE`
  scope (A.72); RC-29 examples (A.23, rule unchanged).

```text
REPORTABILITY_PROMPT_VERSION = reportability-principal-body-v13; REPORTABILITY_SCHEMA_VERSION = reportability-semantic-proposal-v4 (RC-95)
REPORTABILITY_LOW_VALUE_OCCURRENCES = AWARD_OR_RANKING, VISIT_INSPECTION_OR_STATEMENT, FEATURE_OR_BACKGROUND, SECURITY_OR_PUBLIC_ORDER_INCIDENT (RC-95)
SECURITY_INCIDENT_REPORTABLE_ONLY_WITH = EVIDENCE-STATED RAIL EQUIPMENT FAILURE AS CAUSE (RC-95, user decision)
CATEGORY_PROMPT_VERSION = category-principal-action-v19 (RC-95; schema category-proposal-v11 unchanged)
UNAWARDED_ROUTE_WORKS_TENDER = PROJECT_STEP (RC-95); PAYMENT_EQUIPMENT_FAILURE = INCIDENT_OR_FAILURE (RC-95)
WRITER_PROMPT_VERSION = formal-report-writer-v13 (RC-95); RC-29 CURRENCY RULE = UNCHANGED (user decision 2026-12-21)
GOLDEN = G135-G137 (reportability_boundary_manifest.json), G138-G139 (category_boundary_manifest.json)
```

### A.77 RC-96 External review fixes: main-only email, queueing, plan-derived health probes, one PDF, honest outcomes (2026-12-22, user decisions)

No Domain rule, prompt, schema, Golden case or owner changes.

* **Safe Browsing footer.** `LINK_SAFETY_FOOTER` is the user's wording of
  2026-12-15: 「本期連結已經 Google Safe Browsing 檢查；檢查並非萬無一失，可能有誤判或漏判。」
  It still appears only when the check is `CHECKED`.
  (Superseded by RC-97, section A.78: the line is no longer shown.)
* **Formal email only from main.** In the `production` job `LIVE_EMAIL_SEND` can
  be `1` only when `github.ref == 'refs/heads/main'`. A dispatch from any other
  ref with `send_email=true` fails in the job's first step with the reason,
  before anything is produced; with `send_email=false` it runs as before.
  `delivery_check` l3 (one message to the sending account, never a report) is
  unchanged.
* **A waiting report is never cancelled by a later job (amends A.54).** RC-73
  keeps `production` and `recall-test` in one group so that they never call
  Google News and MaiAgent at the same time (rate limiting, and the RC-72 and
  RC-83 gates that follow from it); duplicate email is prevented by RC-55, not
  by the group. By GitHub's default one job may wait per group and a newer one
  cancels it, so a dispatch could cancel a waiting scheduled report. Both jobs
  now declare `queue: max` (up to 100 jobs wait, in the order they began to
  wait; requires `cancel-in-progress: false`). The group is renamed
  `weekly-report-google-news`, so a job started from an older commit, whose
  workflow lacks the key, cannot cancel a waiting one. A separate group for the
  schedule was rejected: it would let the report overlap a recall test.
  Residual: the report is not cancelled but may wait for the job in progress
  (between recall periods it takes its turn).
* **Health probes come from the plan of the period being reported (amends A.53
  and A.71).** The fixed ordinals and the undated weekly plan are replaced: the
  health check builds the plan with `plan_for_period`, the function
  ReportApplication also uses (dates and the RC-59 monthly lane included), and
  `health_probe_ordinals` takes positions 1, 10, N/2, N/2+5, N-7 and N among its
  N Google News requests. Official catalogue requests are never probed as Google
  News. Weekly 599 requests: (1, 10, 299, 304, 592, 599), as before; monthly
  699 requests (689 to Google News): (1, 10, 344, 349, 692, 699). Before this
  the monthly week did not fail and did probe the last market, because the check
  always built the 599-request plan; what it never probed was the monthly lane.
  The workflow passes the job's period and region mode. The RC-72 rule is unchanged.
* **One PDF.** `pdf_renderer.report_pdf` renders an artifact once and returns the
  same bytes to the email sender and to the output files, so the saved PDF is
  the one that was sent.
* **Outcomes after the handoff.** A.39 already says an error after the final 250
  is only a diagnostic, and section S that observation never decides. Therefore,
  once Delivery answered `SENT` or `DUPLICATE`, a local file that cannot be
  written makes the run `SUCCESS_WITH_TECHNICAL_GAPS` (exit 2: produced and
  delivered, with a disclosed gap, the run-level form RC-93 uses), with
  `output_failures=<file>:<ExceptionType>`. The same applies when a finished
  run's observations cannot be projected (`failure_stage=observation`). Each
  output file is written on its own; a digest or debug file that fails is only
  reported (section S). Without a handoff the files are the only
  product, so a failed file still exits 1; `delivery=FAILED` still exits 1.
  Delivery's own fail-closed result for an unrecorded outcome (A.39) is unchanged.
* **Failure classes.** `CONFIGURATION_FAILURE` means a configuration problem: a
  typed configuration failure at any point, or an invalid or missing value while
  the period and the pipeline are composed (`ValueError`, `TypeError`,
  `LookupError`, `OSError`). Every other exception is `APPLICATION_FAILURE`.
  Both write `run_summary.txt` through the normal output path and exit 1; only
  the exception type is shown.
* **Documents.** `docs/維運手冊.md` is the only deployment and operations guide;
  `docs/DEPLOYMENT.md` only points to it.

Tests: `tests/test_external_review_rc96.py`, `tests/test_workflow_concurrency_rc73.py`.

```text
LINK_SAFETY_FOOTER_TEXT = 本期連結已經 Google Safe Browsing 檢查；檢查並非萬無一失，可能有誤判或漏判。 (RC-96; superseded by RC-97: no footer)
FORMAL_EMAIL_REF = refs/heads/main ONLY (RC-96)
WORKFLOW_CONCURRENCY = weekly-report-google-news, production + recall-test, queue max, never cancel (RC-96)
HEALTH_PROBES = positions 1, 10, N/2, N/2+5, N-7, N of the period's own Google News requests (RC-96)
REPORT_PDF = rendered once per artifact; saved bytes = attached bytes (RC-96)
OUTPUT_FAILURE_AFTER_HANDOFF = SUCCESS_WITH_TECHNICAL_GAPS (exit 2); WITHOUT HANDOFF = exit 1 (RC-96)
OPERATIONS_GUIDE = docs/維運手冊.md (RC-96)
```

### A.78 RC-97 No Safe Browsing footer (2026-12-22, user decision)

The weekly report does not show a Safe Browsing line: neither the PDF nor the
email body (plain text or HTML), whether the check was `CHECKED` or
`UNCHECKED`. The footer rules of RC-93 (section A.74) and RC-96 (section A.77)
are withdrawn. Everything else is unchanged: the lookup, the substitution or
removal of a flagged source, fail open, the run summary `link_safety=...` line,
exit 2 for `UNCHECKED`, the selection audit and the artifact's
`link_safety_status`.

Tests: `tests/test_link_safety_rc93.py`.

```text
LINK_SAFETY_FOOTER = none (RC-97, user decision)
```

### A.79 RC-98 An event is never lost for the text format of its prose alone (2026-12-23, user decision)

**Narrowed by RC-99 (section A.80): a field the helper finds not to be
Traditional Chinese (`language_<field>`) is never repaired or included. The
repair itself is replaced by RC-100 (section A.81).**

Finding. Run 50676612548 (2026-12-14..20) left out two reportable E&M events
because the Writer's headline (and one summary) still held a word fusing Korean
letters with Chinese characters after the one correction. The correction named
the rejected word but not how the source writes the name. The run log keeps the
reason codes, not the rejected words.

* **Text-format failures** are the reasons `language_<field>_mixed_script`,
  `language_<field>` (the helper's language verdict) and
  `format_headline_label`. Every other reason is a content failure.
* **Rewrites.** While an event's only failures are text format it may be
  rewritten by the Writer up to `MAX_LANGUAGE_FORMAT_REWRITES = 3` times in
  total, the one semantic correction of section Q included. For a fused word
  the feedback adds the complete name the Evidence writes. A content failure
  still gets one rewrite in total, and none after a format rewrite.
* **At the limit** (or when a rewrite fails technically) the Validator takes the
  last block whose only failures were text format and repairs it mechanically
  (`language_format.py`, pure functions): a fused Korean name becomes the Latin
  name the Evidence gives in parentheses after it, else the complete original
  name copied from the Evidence and set off with 「」, absorbing Chinese text that
  translates the rest of the same name (`부산김해輕電鐵` becomes
  `「부산김해경전철」`); a generic noun or number unit left in Korean is written
  in Chinese (`蔚山시議會` becomes `蔚山市議會`); another single Korean syllable
  is removed; headline labels and pictographs are removed. Nothing else changes.
* **The repaired block takes the full check once.** A content failure or a
  technical gap there leaves the event out as before; a language verdict alone
  does not. A text the repair cannot clean is left out, because its content was
  never checked. A block the helper rejected only for its language is included
  as written when there is nothing to repair.
* **Unchanged.** Writer instructions, helper task, schemas, the factual and
  numeric checks, and every event without a text-format failure: same calls,
  same block object, same report.
* **Observation.** `ValidationResult.language_format` holds one record per event
  with such a failure. The run summary shows `language_format_rewritten`
  (events sent back), and of these `language_format_kept_at_limit` and
  `language_format_excluded`; the job log prints one `LANGUAGE_FORMAT` JSON line
  per event with outcome, rewrites, source title, reasons and rejected words.
  Nothing reads them back.

This revises section Q (one semantic correction per event, exclusion after a
persistent language failure) for text-format failures only.

Tests: `tests/test_language_format_rc98.py`. Not Live-accepted.

```text
TEXT_FORMAT_FAILURE = up to 3 rewrites, then a mechanical repair and inclusion (RC-98, user decision)
CONTENT_FAILURE = unchanged
```

### A.80 RC-99 A field not in Traditional Chinese still excludes the event (2026-12-23, user decision)

RC-98 counted the helper's language verdict as a text format failure, so an
event whose whole field stayed in another language or in simplified characters
could be included after the rewrites. The user rejected that.

* **Whole-field verdict:** `language_headline`, `language_factual_summary`,
  `language_taipei_insight` (the helper's `NOT_TRADITIONAL_CHINESE` or
  `UNCERTAIN`). Up to three rewrites as before; if the last judged block still
  has one, the event is left out. No mechanical repair.
* **Repairable:** `language_headline_mixed_script`,
  `language_factual_summary_mixed_script`,
  `language_taipei_insight_mixed_script`, `format_headline_label`. Unchanged:
  repaired at the limit and included if the repaired block passes the full
  check. A whole-field verdict on the repaired block leaves the event out (this
  replaces RC-98's "a language verdict alone does not").
* Both count in `language_format_excluded=` when left out, and the job log's
  `LANGUAGE_FORMAT` line gives the source title and reason codes.
* Events without a text-format failure are unchanged.

Tests: `tests/test_language_format_rc98.py`. Not Live-accepted.

```text
LANGUAGE_VERDICT_AT_LIMIT = excluded (RC-99, user decision)
MIXED_SCRIPT_OR_LABEL_AT_LIMIT = mechanical repair and inclusion (RC-98)
```

### A.81 RC-100 The repair only copies names the source writes (2026-12-23, user decision)

Finding. The RC-98 repair translated or dropped Korean syllables beside Chinese
characters, which gave wrong names: 汝矣도 (island) became 汝矣道, 光化문 lost 문,
橋梁공사 (works) became 橋梁公社 (corporation). RC-99 could also leave out an event
only because the helper objected to the original names the repair keeps.

* **Nothing is dropped or translated.** A fused word is replaced only by a name
  copied from the Evidence, set off with 「」. The Chinese characters beside the
  Korean ones serve to find that name: each must be a Korean reading of the
  character (`korean_character_readings.json`, Unicode Unihan `kHangul`) or a
  listed translation (站 for 역, 地鐵 for 지하철), and the whole must be a complete
  word of the Evidence. Listed translations are search keys, never output.
* **Not settled by the Evidence:** the word stays as it was, the deterministic
  check rejects it again, and the event is left out and recorded.
* **The only translation** is a unit directly after a number as the whole word:
  년 年, 월 月, 일 日, 억 億, 호선 號線. Each has one meaning there. 조 and 만 have
  two and are not translated. RC-98's generic noun list is removed, and so is
  its replacement of a name by the Latin text in parentheses, because the
  parentheses need not hold a translation.
* **Headline labels** lose their marks, not their words (`重大事故｜臺北` becomes
  `重大事故：臺北`); pictographs are removed.
* **Language verdict on a repaired block** (replaces the RC-99 sentence on it).
  The fused draft never reached the helper, so there is no earlier verdict to
  keep. If the repaired block fails on nothing but that verdict, the helper is
  asked once more with each Korean name in 「」 replaced by 「該名稱」, and only its
  language assessments are read. Prose still rejected leaves the event out
  (RC-99); prose accepted includes it. The first check of the content stands.
  A technical failure of that call is a disclosed technical gap.
* **Record.** The `LANGUAGE_FORMAT` job log line adds `repairs`: field, text
  before and text after, for every event that reached the repair.
* Rewrite limit, Writer instructions, helper schema, content checks and events
  without a text-format failure are unchanged.

Tests: `tests/test_language_format_rc98.py`. Not Live-accepted.

```text
REPAIR_OUTPUT = Evidence names verbatim, or no change (RC-100)
```

### Shared production workflow

正式 application composition 的唯一 owner 為 `ReportApplication`，其唯一正式
invocation seam 為 `ReportApplication.run(...)`。Main、Streamlit 與 Automation
都必須呼叫同一個 application seam，不得各自重組 Search、Evidence、Scope、
Temporal、Event Identity、Category、Reportability 或 Delivery lifecycle。

`ReportApplication` 只負責 application orchestration，不重新推導任何 Domain
decision。其正式 path 為：

```text
RegionRegistry
→ SearchPlanner
→ SearchExecutor
→ CandidateNormalizer
→ Search execution gate
→ EvidenceService
→ ScopeClassifier
→ TemporalRule
→ Event Identity
→ Classifier
→ ReportWorkflow.run
→ Ordering
→ formal metadata prerequisite check / projection preparation
→ ReportWriter
→ Validator
→ LinkSafety (RC-93, section A.74)
→ Report Service assembly
→ Delivery
```

既有 shared downstream workflow 的具體實作邊界仍為
`src/weekly_report/report_workflow.py` 的 `ReportWorkflow` service，其公開
method 為 `ReportWorkflow.run`。它只負責 post-EventGroup / Category-result
downstream orchestration，不擁有 Search、Search execution、Evidence、Scope、
Temporal、Event Identity 或 Category authority。其既有 API 與 lower-level seam
必須保留。`build_report_workflow` 仍只是該 downstream service 的 dependency
factory；未來 `build_report_application` 才是完整 application composition root。
兩者都只負責 construction/injection，不得在 construction 時執行 lifecycle、
呼叫網路或作 Domain decision。

`ReportApplication` remains the sole application orchestration owner for the
post-Reportability path. The intended downstream composition is:

```text
Reportability
→ Ordering
→ formal metadata prerequisite check / projection preparation
→ ReportWriter
→ Validator
→ Report Service assembly
→ Delivery
```

The metadata prerequisite check and projection preparation do not create a new
domain owner. They verify and mechanically project facts owned by EvidenceService,
TemporalRule, Classifier, and Taxonomy before invoking the Writer. This is a
documentation boundary for the later implementation; it does not add these
stages to the current runtime.

### Phase 2B-A mechanical execution contract

```text
FORMAL_APPLICATION_ORCHESTRATION_OWNER = ReportApplication
FORMAL_APPLICATION_INVOCATION_SEAM = ReportApplication.run
SEARCH_EXECUTION_COMPONENT = SearchExecutor
SEARCH_EXECUTION_DOMAIN_AUTHORITY = NO
SEARCH_EXECUTION_RESULT_AUTHORITY = MECHANICAL_ONLY
```

`SearchExecutor` 只接收 complete frozen `SearchPlan`、immutable provider
dispatch mapping 與 fixed transport/pacing configuration，依 frozen plan 順序
逐 item exact dispatch，每 item 最多一次，產生 `SearchAttemptResult` 與 immutable
attempt observations。它不得改寫 plan、選擇 query/market/language/provider、retry、
fallback、rescue、backfill、normalize Candidate，或決定 Evidence、Category、
Reportability。

Search 的 executable provider vocabulary 為（RC-60，§A.44 新增第二個 provider；兩者是平行的 discovery
provider，不是互相補救的 fallback）：

```text
google_news_rss
standards_catalogue
```

`standards_catalogue` 只在每月監控標準檢查中使用。它每個 plan item 只送一次請求，只在該來源自身的
網域內追隨轉址（最多 3 次），不適用下方的 Google News 轉址規則。

```text
PHASE_2B_REFERENCE_PROVIDER = Google News RSS
PROVIDER_TARGET_CANONICAL_ID = google_news_rss
DEFAULT_PROVIDER_TARGET = FORBIDDEN
MAX_PROVIDER_INVOCATIONS_PER_PLAN_ITEM = 1
HIDDEN_TRANSPORT_RETRY = FORBIDDEN
REDIRECT_FOLLOW_COUNT = 0
PAGINATION = ONE_PROVIDER_REQUEST_PAGE_ONLY
EXECUTION_CONCURRENCY = SEQUENTIAL
SEARCH_CONFIGURATION_VERSION = search-discovery-v11 (RC-76: 27 markets, 17 profiles)
PROVIDER_PROFILE_ELIGIBILITY_OWNER = RegionRegistry
```

`default` 不得作為 executable provider target，也不得由 runtime hidden mapping
轉換為 `google_news_rss`。Provider dispatch semantic authority 維持 NO。

`SearchExecutionResult` 是 immutable mechanical aggregate，至少保存 plan identity、
ordered terminal attempt results、unattempted frozen items、safe infrastructure
failure provenance/state 與 immutable attempt observations。它不得包含 Evidence、
Category、Reportability 或 formal report outcome。每個 frozen plan item 必須恰有
一個 terminal result 或列在 unattempted items，並恰有一個對應的 attempt-stage
observation；foreign/duplicate/overlap 都必須 fail closed，兩者都依 frozen plan
order。每個 observation 的 market、intent、language/profile、query family 與
canonical provider 必須和 frozen plan item 完全一致；attempted observation 必須
和 terminal result 的 status/failure class 一致，成功結果的 raw count 必須符合
parsed result count，unattempted observation 必須是 zero raw results。`execution_complete` 與
`has_technical_failures` 必須由 validated records 推導；前者表示所有 items 已
terminal attempted 且沒有 infrastructure failure，後者表示任一 terminal result
為 `TECHNICAL_FAILURE`。因此完整 execution 仍可能含 technical failure。

Execution aggregate 內的 observation 固定是 attempt-stage snapshot，
`normalized_result_count` 必須為 `None`。Normalization 完成後的非負數量必須由
ReportApplication 建立新的 immutable projection，不得回頭 mutation execution
aggregate；`None` 表示未執行，0 表示已完成且輸出為零。

Item `TECHNICAL_FAILURE` 與 executor infrastructure failure 必須分開。Item failure
仍須繼續 remaining frozen items。Search runtime coverage acceptance 的唯一
Domain Rule 為以下 Domain Owner 已批准的 Model C；它取代過去任一 item
technical failure 即中止整個正式 run 的 all-success gate。

```text
SEARCH_RUNTIME_COVERAGE_ACCEPTANCE_OWNER = Search execution / application contract
REPORTAPPLICATION_CONTINUATION_OWNER = ReportApplication
SEARCH_EXECUTION_COMPLETENESS_REQUIRED = YES
SEARCH_PROVIDER_SUCCESS_COMPLETENESS_REQUIRED = NO
MINIMUM_SUCCESS_REQUIREMENT = AT_LEAST_ONE_LEGAL_SUCCESSFUL_EXECUTABLE_ATTEMPT
```

`SearchExecutionResult` remains the authoritative immutable mechanical record of
attempt population, terminal statuses, technical failures, unattempted items,
and infrastructure failure state. It does not decide formal continuation.
`ReportApplication` alone consumes that validated aggregate and permits
downstream execution if and only if all of the following hold:

1. The frozen SearchPlan is valid.
2. Every executable frozen SearchPlanItem has exactly one terminal attempt.
3. No executable frozen item remains unattempted.
4. No SearchExecutor infrastructure failure or abort occurred.
5. At least one executable attempt has the legal terminal state
   `SUCCESS_WITH_RESULTS` or `SUCCESS_ZERO_RESULTS`.

Search execution completeness requires the valid frozen plan and complete,
exactly-once execution above. Provider success completeness would require every
individual request to succeed; V2 does not require it. An invalid plan or
SearchExecutionResult, foreign/duplicate/missing attempt, any unattempted item,
infrastructure failure/abort, malformed mechanical aggregate, zero successful
executable attempts, or configuration failure still blocks formal downstream
execution, artifact, PDF, and Email. These conditions must fail closed.

A `RUNTIME_SEARCH_COVERAGE_GAP` is an executable frozen SearchPlanItem that was
actually attempted exactly once and terminated as `TECHNICAL_FAILURE`. Discovery
coverage for that specific request is unknown/unavailable for that run. This is
a coverage/diagnostic concept, not another terminal status or Domain owner.
The item retains its original failure status, class, and provenance. It must
not become `SUCCESS_ZERO_RESULTS`, `SUCCESS_WITH_RESULTS`, or
`KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY`, and must not produce a DiscoveryResult,
acquisition, Candidate, Evidence, Event, or formal claim. A runtime gap is not a
valid empty response, excluded Candidate, Evidence failure, or missing market
configuration. Configuration-only and runtime gaps remain distinct and cannot
be converted into or compensate for one another.

For a valid complete execution without infrastructure failure:

| Attempt population | Search runtime acceptance |
| --- | --- |
| All `TECHNICAL_FAILURE` | BLOCK: zero valid discovery responses |
| All `SUCCESS_ZERO_RESULTS` | LEGAL_COMPLETED_SEARCH; zero Candidates is legal |
| Legal success mixed with `TECHNICAL_FAILURE` | PASS_WITH_GAPS; retain every failure as a runtime coverage gap |
| Only legal successful terminal states | LEGAL_COMPLETED_SEARCH |

No additional minimum successful count, success percentage, maximum failure
count/percentage, per-market, per-market/profile, per-market/profile/intent,
per-intent success requirement, article count, or Candidate count is authorized.
In particular, a whole market or enabled intent having no successful response
is disclosed as unavailable runtime coverage; it is not an additional gate.
All five intents (four until RC-57, §A.41) remain required to be planned and attempted under §F.

The rule applies to Search provider technical availability regardless of HTTP
status, timeout/network failure, provider, market, language, intent, or ordinal.
All frozen executable items remain mandatory to attempt exactly once; hidden
retry, replacement query, alternate-provider fallback, rescue, backfill,
adaptive reduction, and extra pacing experiments are not authorized.

An accepted degraded execution projects only successful discovery results into
the existing Candidate Normalizer boundary. It changes discovery completeness /
recall, not factual grounding: Authoritative Evidence and Validator remain
required. Candidate Normalization, Evidence, Scope, Temporal, Event Identity,
Category, Taxonomy, Reportability, Ordering, Formal Metadata, Writer, Validator,
and Delivery rules are unchanged. No failed request fabricates discovery data;
no downstream eligibility or factual-grounding requirement is relaxed.

ProductionRunner only projects the application outcome and diagnostics; it must
not retain a parallel all-success gate or independently decide continuation.
Application result invariants and readiness projections must follow this same
acceptance rule. Debug/RunTrace is observational and never a continuation
authority; disclosure is governed by §S.

This documentation checkpoint locks the target contract only. Baseline
`d6f1cf5679b345573a668df9af3a0861ab50b125` still implements the previous strict
gate; runtime implementation and acceptance remain separate subsequent work.
Under Model C, historical run `38671226088` (449 attempted, zero unattempted,
435 legal successes, 14 technical failures) and run `38673121960` (449 attempted,
zero unattempted, 363 legal successes, 86 technical failures), both complete
without infrastructure failure, would each have `PASS_WITH_GAPS` Search
acceptance. This is contract interpretation only, not evidence that downstream
ran or passed. Fixed 1.0s pacing mitigation remains REJECTED; experiment commit
`e87d628b299c371624789768d4dcbe4d42e2514a` on
`experiment/search-pacing-1s-20261015` must not be merged and remains for audit
until runtime coverage implementation and acceptance are complete.

每個 provider item 只允許一個 request；不得 hidden transport retry。Redirect
follow count 固定為 0；redirect response 視為 safe technical failure。每 item
只取一頁 provider response；adaptive pagination 禁止；rate limit 是
`TECHNICAL_FAILURE`；execution concurrency 固定為 sequential。Malformed provider
row（缺 title、URL、required field、invalid type）使整個 item 成為
`TECHNICAL_FAILURE / INVALID_RESPONSE`，不得 salvage subset；合法空 response
才是 `SUCCESS_ZERO_RESULTS`。

`SearchObservation.normalized_result_count` 的 `None` 表示 normalization 尚未
執行，非負整數（包括 0）表示 normalization 已完成。Observation 由
SearchExecutor 產生；normalization observation projection 屬於
ReportApplication composition。Provider 不得直接寫 RunTrace，Debug 不具 decision
authority。

同一模組的 `build_report_workflow` 是 downstream dependency-composition boundary。它只負責
接收／建立 workflow dependencies，並把 proposal-only semantic dependencies 注入
各自的 authoritative owner；它不得決定 E&M semantics、推導 systems、擁有
Category／Taxonomy semantics，或加入 provider-specific business rules。正式
provider architecture 使用一個 MaiAgent API family、兩個 chatbot identities
(Writer 與 Generic Stateless Structured Helper)。Taxonomy 與 Reportability
可以由 Helper transport bounded untrusted proposals；Python owners 仍建立
唯一 authoritative results。Domain owner isolation 不要求 provider isolation：
`SAME_PROVIDER_IDENTITY != SAME_DOMAIN_OWNER`。

## D. Run Identity

每次執行必須分開：

```text
report_id
run_id
```

`report_id` 表示報告期別。

`run_id` 表示單次 execution。

Debug、artifact provenance、delivery audit 必須可追溯兩者。

## E. Region

只有：

```text
global
selected
```

兩種 region mode。

「指定先進國家」預設清單（RC-27 起含國內的臺灣）：

* 臺灣
* 韓國
* 香港
* 英國
* 德國
* 加拿大
* 荷蘭
* 義大利
* 奧地利
* 挪威
* 葡萄牙
* 日本
* 新加坡
* 澳洲
* 法國
* 美國
* 西班牙
* 瑞士
* 瑞典
* 丹麥
* 芬蘭（RC-76）
* 比利時（RC-76）
* 捷克（RC-76）
* 以色列（RC-76）
* 愛爾蘭（RC-76）
* 波蘭（RC-76）
* 紐西蘭（RC-76）

RC-76（§A.57，使用者決定 2026-11-19）修訂 RC-28 鎖定的名單：原則是技術先進國家；中國大陸不列入；香港保留；
新增上列 7 國。目前 selected mode 包含上述 27 個市場。正式週報只收錄位於這 27 個國家／地區的事件（RC-28，§A.22），
此為正式收錄資格，不只是搜尋優先順序。`global` 是獨立的 configured target
mode，不等於 selected 19，也不等於 unrestricted worldwide exploratory
discovery。Global target set 可以包含 selected 19 以外的額外市場，但每個
target 必須是 V2 governed/supported，並符合 `DOMESTIC_AND_INTERNATIONAL`
project geography（國內＋國際都市軌道新聞，RC-27，§A.21）。
`GLOBAL_MODE_TAIWAN_BEHAVIOR = INCLUDE_DISCOVERY`；Taiwan 與其他市場一樣是
configured discovery target。SearchPlanner 只消費 RegionRegistry 的 configured
target set，不自行新增未配置 target。RegionRegistry 不判定已 discovered Candidate 的 factual Scope，
也不得以 ScopeClassifier 修補 selected 或 global configuration。

Region Registry 為 `selected` 與 `global` 兩種 region mode 的 configured
discovery target configuration 唯一 source of truth，並負責 typed immutable
market/profile values，包括 language/profile references、locale hints 與
local discovery terminology references。它不得判定 Scope、Category、E&M
Taxonomy 或 Reportability。

## F. Search / Discovery

Search 只做 discovery。

Search 的唯一規劃 owner 是一個 `SearchPlanner`。SearchPlanner 負責
deterministic discovery planning、language/profile selection、bounded query
composition，以及消費 query-family configuration。不得按 intent 建立多個
互相獨立的 Search owner。

Taiwan（國內）與其他 configured 市場相同，產生 selected 與 global Search plan
items（RC-27）；事件是否成報仍由 Scope、Category 與 Reportability 依一般規則判定：

```text
TAIWAN_SELECTED_SEARCH_PLAN_ITEMS = ALLOWED
TAIWAN_GLOBAL_SEARCH_PLAN_ITEMS = ALLOWED
```

五個 discovery intent（RC-57 新增第五個；RC-58，§A.42 改為 `monitored_standards`）
使用一個 canonical typed machine representation：

```text
technology
major_incident
operations
procurement
monitored_standards
```

Provider capability is part of the same materialized RegionRegistry contract.
The single declarative source is `provider_profile_bindings`, keyed by
`(market_id, language_profile_id, provider_id)`. Each binding is explicitly
`SUPPORTED` or `UNSUPPORTED`; a supported Google News RSS binding carries the
exact immutable `hl`, `gl`, and `ceid` encoding, while an unsupported binding
carries no encoding. Missing bindings are configuration-incomplete and fail
closed; they are not interpreted as unsupported and no default or substituted
encoding is allowed.

The binding population is the union of configured selected/global target
markets, each market's mapped profiles, and each query family's provider target.
Every required binding must be present exactly once. Missing bindings, unknown
capability values, and `SUPPORTED` bindings with missing or invalid provider
encoding invalidate the entire plan before network execution.

SearchPlanner copies each `SUPPORTED` binding's exact encoding into frozen
SearchPlanItems and plan identity. Explicitly `UNSUPPORTED` bindings produce no
item. A configured target market whose required bindings are all explicitly
`UNSUPPORTED` is a `KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY` coverage gap and does
not invalidate executable planning for other markets. It remains configured and
cannot be substituted or silently removed.

Every enabled intent must retain at least one executable SearchPlanItem. Formal
production planning retains every intent a query family plans: technology,
major_incident and procurement, and monitored_standards in the monthly check
(RC-90, section A.71, user decision 2026-11-27: operations is planned by no
query family). A plan with no
executable items fails before execution; it is not a successful zero-result
Search.

SearchPlan retains an immutable coverage projection containing the complete
configured target-market population and ordered coverage gaps with `market_id`
and reason `KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY`. This projection derives
solely from RegionRegistry capability configuration, participates in versioned
plan identity under `search-plan-coverage-v1`, and is retained through
SearchExecutionResult. Diagnostics may expose the projection, but it is not a
second mutable capability registry.

Denmark remains configured for selected/global with `da` and `en` profiles. Both
current Google News RSS bindings remain `UNSUPPORTED`. Denmark therefore
produces no SearchPlanItem and appears as an explicit coverage gap; other valid
supported markets may execute. This does not authorize another market, profile,
encoding, provider, runtime probe, fallback, rescue, or backfill.

The configuration-only `KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY` gap described
above is not an execution attempt, empty provider result, runtime provider
failure, or synthetic SearchObservation. Actual runtime failures retain
`TECHNICAL_FAILURE` semantics and are `RUNTIME_SEARCH_COVERAGE_GAP` records;
continuation is governed solely by the Model C acceptance rule in §C's
Phase 2B-A execution contract, not by configuration-gap treatment.

`locale` remains general profile metadata. It is not Google News execution
authority. Provider capability configuration does not probe runtime support,
select another provider, retry, fallback, rescue, backfill, or create a second
RegionRegistry/source-of-truth owner. SearchExecutor and downstream workflow
consume the frozen plan only.

其中 `major_incident` 是 canonical machine ID，`major incident` 是同一
semantic intent 的 human-readable display label。五組 ID/label 如下：

```text
technology     -> technology
major_incident -> major incident
operations     -> operations
procurement    -> procurement
monitored_standards -> monitored standards
```

不得以 whitespace replacement、case conversion 或各層自行 normalization
取代 canonical mapping。Search intent 不等於 Category；`procurement` intent
不得推導 `Category = PROCUREMENT`，`monitored_standards` intent 不得推導
`Category = NORMATIVE_CHANGE`，也不得決定監控標準更新（Reportability，§A.42）。

五種 discovery intent：

* technology
* major incident
* operations
* procurement
* monitored_standards（RC-58，§A.42：以監控清單的標準編號搜尋該批標準的動態；RC-59，§A.43：只在每月檢查的那一期規劃，搜尋整個月份）

RC-90（§A.71，使用者決定 2026-11-27）：`operations` 不再由任何 query family
規劃（ID 與詞彙保留於設定）；正式執行啟用的 intent 為 technology、
major_incident、procurement，及每月檢查那一期的 monitored_standards。

每個啟用 intent 至少：

```text
PLANNED + ATTEMPTED
```

Provider 0 result 不代表 coverage failure。

Provider failure 必須記錄。

每個 enabled discovery plan item 都必須有 plan record、attempt record 與
terminal status。`ATTEMPTED` 不等於 `FOUND_CANDIDATE`，zero-result attempt
仍是一次合法 attempt。

SearchPlan 的 decision unit 是一個 immutable、可獨立 attempt 的 concrete
discovery request。每個 item 至少能識別 stable `plan_item_id`、market target
或 configured global target、canonical intent、language/profile、query
family、provider target，以及 concrete provider-compatible request/query。
完整 plan 必須在執行前產生並凍結；相同 configuration/version/input 必須產生
相同 plan contents、ordering 與 stable IDs。

Query family 是 SearchPlanner 管理的 bounded discovery composition template，
可引用 urban-rail anchor、intent/action、market/operator 與 optional
technical vocabulary。不得產生無界 Cartesian product；query count、ranking、
Top N 與 optimal weighting 延後至 coverage optimization。

最高 discovery priority：

> 新技術、新材料、新方式。

Search intent 不等於正式 Category。

Search 不得正式判：

* EvidenceReady
* Scope
* Date
* Category
* Reportability

Search early rejection 只允許：

* malformed result
* invalid URL
* exact duplicate URL
* 明確 provider noise

Search 不得因缺乏 snippet、標題相似度、來源 domain 或單一 provider 結果而正式決定 Evidence、Scope、Date、Category 或 Reportability。

Search keyword、discovery intent、query family、搜尋語言與搜尋結果都不是
Category authority：

```text
SEARCH_KEYWORDS_CATEGORY_AUTHORITY = NO
```

Provider 只接收已規劃 request，執行 technical discovery call，回傳
normalized technical result/status。Provider-specific 行為僅限 transport、
request encoding、locale support 與 result-field extraction。Provider 不得
判定 EvidenceReady、Scope、Category、Taxonomy 或 Reportability，不得修改
frozen Search plan，不得以 alternate provider fallback 或 recovery backfill
取代失敗的 item。

每個 attempt 的 terminal status 只有以下三類：

```text
SUCCESS_WITH_RESULTS
SUCCESS_ZERO_RESULTS
TECHNICAL_FAILURE
```

`SUCCESS_ZERO_RESULTS` 是合法成功終態，不是 provider failure，也不自動表示
coverage failure。`TECHNICAL_FAILURE` 必須保存 attempt provenance 與 technical
failure class，不得製造 synthetic candidate。

一個 item 發生 `TECHNICAL_FAILURE` 時，執行必須繼續 already-frozen plan 的
remaining items；不得 retry failed item、建立 replacement query、switch
provider 作為 rescue、建立 backfill call 或 adaptive expansion。若執行在所有
required items attempt 前停止，run 必須標示 incomplete Search execution，不能
宣稱未執行的 item 已達 `PLANNED + ATTEMPTED`。

Search output boundary 固定為：

```text
provider result
→ acquisition input
→ Candidate Normalizer
→ CanonicalCandidate
→ Evidence
```

### Phase 2B-B candidate normalization contract

Candidate Normalizer is the sole mechanical normalization owner. Its formal
input is `tuple[AcquisitionRecord, ...]`, projected by the future
`ReportApplication` only from validated successful `SearchAttemptResult`
values and their corresponding frozen `SearchPlanItem` values. It does not
receive the whole `SearchExecutionResult`, Debug records, technical failure
decisions or delivery decisions. A successful zero-result item creates no
acquisition record; failed and unattempted items create no acquisition record.

The immutable `AcquisitionRecord` fields are exactly:

```text
plan_id: str
plan_item: SearchPlanItem
provider_result_ordinal: int
raw_result: DiscoveryResult
```

Plan metadata is read from `plan_item` rather than copied into a second
provider or market truth. The ordinal is zero-based occurrence position, must
be a non-negative integer, and is diagnostic provenance only; it is not a
relevance rank. `AcquisitionRecord` has a Candidate Normalizer-owned
`acquisition-id-v1` identity. Its SHA-256 input is canonical UTF-8 JSON with
`ensure_ascii=false`, `sort_keys=true`, compact separators, no trailing
newline, and no Unicode normalization, containing the version, `plan_id`,
`plan_item_id`, ordinal, and every `DiscoveryResult` field. The emitted ID is
`acq_` plus the full lowercase 64-character digest. The same occurrence may
be idempotently collapsed. A different ordinal remains a distinct origin,
even when the raw result is identical. A conflicting raw result at the same
`(plan_id, plan_item_id, ordinal)` fails closed as `INVALID_ACQUISITION`.

Candidate URL identity in this version is `EXACT_REPRESENTATION_IDENTITY`.
After structural validation, the raw URL representation is retained exactly;
only a complete representation match is the same discovered resource. URL
validation accepts absolute HTTP and HTTPS URLs with case-insensitive scheme
eligibility, but rejects surrounding whitespace, relative or hostless URLs,
invalid ports, malformed syntax, and unsupported schemes. It does not trim,
rewrite, decode, re-encode, remove fragments or query parameters, remove
tracking parameters, remove `www.`, normalize ports or paths, resolve dot
segments, rewrite HTTP to HTTPS, or infer semantic equivalence. Candidate
Normalizer does not resolve Google News URLs, follow redirects, substitute a
publisher link or homepage, fetch a page, or infer an article URL. A Google
News discovered URL remains opaque; actual source resolution belongs to
EvidenceService.

Each valid exact URL forms one `CanonicalCandidate`, regardless of provider,
plan item, intent or language. All acquisition origins are preserved. If
metadata is identical, the result is one candidate with all origins. If
metadata conflicts, the result is still one candidate: the complete tuple
`(title, publisher, published_at, snippet)` with raw Unicode Python
lexicographic ordering selects the minimum tuple as a non-authoritative
compatibility projection. The four fields are taken together from one raw
result; no field-wise merge, rank, provider, language, intent, arrival-order,
date or model preference is allowed. Every variant remains in acquisition
origins. The `provider_target` in `plan_item` is the only provider identity;
no independently mutable `provider_id` is added.

If multiple discovery intents find one exact URL, there is one Candidate and
all origins are retained. The existing single `CanonicalCandidate.discovery_intent`
field is a non-authoritative compatibility projection using the lexicographic
minimum canonical `DiscoveryIntent.value`. Discovery intent remains discovery
metadata and cannot influence Evidence, Event Identity, Category or
Reportability.

Candidate IDs are owned by CandidateNormalizer and use `candidate-id-v1` with
the canonical JSON input `{"version":"candidate-id-v1","url":<exact
validated URL>}`. The emitted ID is `cand_` plus the full lowercase 64-character
SHA-256 digest. It contains no provider, plan, ordinal, intent, mutable
metadata, timestamp or randomness, and is not an Event ID. A future identity
rule revision must explicitly version this identity; old IDs must not be
silently reinterpreted.

The typed normalization aggregate is immutable and contains only:

```text
AcquisitionOrigin:
    acquisition_id: str
    record: AcquisitionRecord

NormalizedCandidate:
    candidate: CanonicalCandidate
    acquisition_origins: tuple[AcquisitionOrigin, ...]

CandidateNormalizationResult:
    normalized_candidates: tuple[NormalizedCandidate, ...]
```

Every candidate has one or more unique origins, every acquisition maps to
exactly one candidate, candidate URLs and IDs are unique, and candidates and
origins are canonically ordered by candidate ID and acquisition ID. A zero
candidate result is valid only for successful zero-acquisition normalization;
invalid input and internal failure never become zero-result success. Typed
normalization failures are finite `INVALID_ACQUISITION`, `INVALID_URL`, or
`INTERNAL_FAILURE` values and carry no raw payload, exception text, traceback,
secret, or unsafe exception chain. They produce no partial result and fail the
formal run closed. Normalization does not create a semantic unresolved state.

`normalized_result_count` remains an observation owned by the future
`ReportApplication` projection, not by `CandidateNormalizationResult`: for
each successful plan item it is the number of distinct candidate IDs linked
to acquisitions from that item; a successful zero-result item is zero, while
failed, unattempted, or normalization-failed items are `None`. The original
`SearchExecutionResult` and its attempt-stage observations remain unchanged.
Exact raw-result overlap and same-URL association overlap are separate
observation-only metrics. Candidate Normalizer never performs fuzzy URL
deduplication, title similarity merging, cross-URL semantic merging, Evidence
fetching, redirect resolution, event deduplication, or downstream domain
decisions. Existing direct `CanonicalCandidate → EvidenceService` tests and
Golden seams remain valid.

Candidate Normalizer 是獨立且既有的 owner，負責 candidate normalization 與
stable acquisition identity；SearchPlanner 或 provider 不得直接接管
CanonicalCandidate semantics。Search result title 與 snippet 只屬 discovery
metadata，不是 Evidence、Category、Taxonomy 或 Reportability evidence。

Candidate Normalizer 只能機械處理 exactly identical provider result records
或 exact URL duplicates，並保留 acquisition origins。不同 URL 不得依 similar
titles、overlapping snippets、publisher preference、inferred equivalent URLs
或 event interpretation 做 semantic merge；Event Identity / Dedup 仍是正式
event grouping owner。

Search observation records 至少包含 plan/item ID、market、canonical intent、
language/profile、query family、provider、planned/attempted status、terminal
status、raw result count、technical failure class 與 normalized result count。
它們加入既有 `RunTrace` 的 observation-only governance；provider、market、
language、intent、query-family contribution、exact-result overlap 與
EvidenceReady handoff count 只能是 projections，且 handoff count 必須消費
Evidence owner 的結果。Debug/Search telemetry 不得參與同一 run 的 query
expansion、provider substitution、candidate survival、Category、Taxonomy 或
Reportability decision。Adaptive query logic = DEFERRED。

Search runtime 的 implementation boundary 分階段固定如下：

* Phase 2A：typed Search contracts、canonical DiscoveryIntent、Region Registry
  runtime data seam、deterministic SearchPlanner、provider protocol declaration
  與 observation types；offline only。
* Phase 2B：concrete provider adapters、mechanical execution、failure/zero-result
  records、Candidate Normalizer runtime integration 與 shared workflow integration。
* Phase 2C：controlled/offline acceptance、reproducibility 與 measurable coverage
  baseline。
* Phase 3：measured coverage optimization、curated vocabulary、international
  synonyms、profile/query-family 與 provider/market tuning。

Search runtime 不得改寫既有 Evidence、Scope、Temporal、Event Dedup、Category、
E&M Taxonomy、Reportability、Writer、Validation 或 Delivery contracts。

## G. Procurement

Procurement discovery 可來自：

* 政府採購平台
* 都市軌道 operator procurement page
* tender / award notice
* 搜尋與專業媒體補漏

USD 3M equivalent 為 importance signal，不是 eligibility gate。

低於 USD 3M 或金額未知，不得因此自動淘汰。

沒有可靠換算資料時：

> 保留原幣金額，不判 USD 3M signal。

MaiAgent 不得猜匯率。

## H. Evidence

Formal Evidence 可為：

* article body
* official standards catalogue record（RC-60，§A.44：發行單位官方目錄頁的結構化欄位）
* official press release
* government/operator notice
* procurement / award notice
* technical bulletin
* formal project release
* 其他可信 substantive source content

不得單獨作 Formal Evidence：

* title
* Google News / DDGS snippet
* publisher name
* search query
* redirect URL
* homepage
* category page
* search result page

`EVIDENCE_READY` 必須同時滿足：

1. Source Resolved
2. Substantive Content Available
3. Source-to-Candidate Match
4. Factual Substance

不得只靠：

* 字數
* title overlap
* source domain

判 EvidenceReady。

Evidence rejection reasons 可包含：

```text
URL_UNRESOLVED
CONTENT_UNAVAILABLE
SOURCE_PAGE_MISMATCH
TITLE_ONLY
INSUFFICIENT_SUBSTANCE
UNTRUSTWORTHY_SOURCE
```

Reason 只作 diagnostic，不建立 workflow lane。

Alternative source 只能由 Evidence Service 在同一 evidence acquisition responsibility 內處理。

沒有可信且與事件相符的 substantive source content，不得進正式報告流程。

### Formal-report factual metadata

EvidenceService is also the sole authoritative owner of evidence-backed factual
identity metadata used by the formal report. The evidence interface must expose
the following optional, source-supported facts on `EventIdentityFacts`:

```text
country: str | None
transit_system_name: str | None
location (existing EventIdentityFacts field)
```

Each non-empty value must be supported by the parent
`EvidenceResult.substantive_content`. The contract must retain field-specific
support using the following concept:

```text
metadata_support: tuple[IdentityMetadataSupport, ...]
```

Each support record identifies at least `field_name`, `start`, and `end` and
refers to the parent substantive-content text. Candidate identity and source
provenance remain attached through `EvidenceResult` and the candidate record.

#### Evidence metadata extraction seam

EvidenceService may use exactly one provider-agnostic, injected subordinate
helper for factual metadata extraction:

```text
src.weekly_report.evidence_metadata.py::EvidenceMetadataExtractor
```

The helper is proposal-only and is not a Domain owner. EvidenceService remains
the sole authoritative owner of `country`, `transit_system_name`, `location`,
accepted `metadata_support`, and `EvidenceResult`. The existing
source-to-Candidate `SemanticJudge` remains dedicated to deciding the semantic
relationship between a Candidate and its established principal document. It
must not be extended to extract country, transit-system name, or location.
Evidence metadata extraction answers a separate question after that relation
has been established: which explicitly supported factual metadata is present
in the principal body?

`evidence_document.py` remains a structural owner. It may provide the
principal-document status and identifier, principal body segments, document
headlines, canonical values, and source-date facts. It must not semantically
infer country, transit-system identity, or location. No city-country table,
metro-system table, regular-expression world-knowledge inference, TLD mapping,
publisher geography, or Search-region mapping is permitted there.

The helper request is the minimum authoritative request:

```text
EvidenceMetadataRequest:
    candidate_id: str
    principal_body_segments: tuple[PrincipalBodySegment, ...]
```

`candidate_id` is a correlation handle only. Segment order, segment IDs, and
segment text are preserved exactly, and segment IDs are unique. The request
does not contain Candidate title, publisher, discovery snippet, Search region,
provider market, URL geography, TLD, document language, or external facts.

##### Metadata span ownership adjudication

The canonical coordinate owner is Python EvidenceService. Metadata field
selection and the proposed source value require semantic interpretation;
counting characters in an immutable supplied segment is mechanical work.
Requiring the Helper to calculate coordinates unnecessarily couples those
responsibilities. This ownership defect applies to all metadata proposals,
not only to a particular failed diagnostic. The previous offset-bearing
response contract is superseded by the following single resolution rule.

| Option | Assessment | Decision |
| --- | --- | --- |
| A: retain Helper-authored offsets | Python validation preserves grounding, but still delegates deterministic character counting to the semantic provider | Rejected |
| B: Python canonical coordinate derivation | One exact occurrence rule provides reproducible coordinates within the existing Evidence owner | Selected |
| C: add a quote locator, occurrence selector, or extra service | The segment/value pair already suffices; extra mechanisms add ambiguity or responsibility without a current requirement | Not adopted; every exact occurrence is recorded and none is selected (RC-3) |

| Responsibility | Proposal / source boundary | Authoritative owner |
| --- | --- | --- |
| Metadata field selection | Helper proposes one governed field | EvidenceService accepts or rejects |
| Exact source surface value | Helper copies the proposed value unchanged | EvidenceService validates and accepts or rejects |
| Source segment identity | Structural assessment supplies immutable IDs; Helper references one ID | EvidenceService validates the reference |
| Semantic support relationship | Helper proposes that the named segment establishes the field/value | EvidenceService accepts only under the complete metadata contract |
| Numeric segment-relative `start` and `end` | No provider coordinate fields | EvidenceService derives both mechanically |
| Accepted canonical metadata provenance | Python-derived segment span and its exact substantive-content mapping | EvidenceService constructs `metadata_support` |

```text
EVIDENCE_METADATA_AUTHORITATIVE_OWNER = EvidenceService
METADATA_CANONICAL_COORDINATE_OWNER = EvidenceService
METADATA_CANONICAL_COORDINATE_OWNER_COUNT = 1
METADATA_EVIDENCE_RESOLUTION = EXACT_TEXT_ALL_OCCURRENCES
METADATA_PROVIDER_OFFSET_FIELDS_ALLOWED = NO
```

The helper returns an untrusted proposal object, never an authoritative result.
The following names describe the wire contract, not a required new service or
persisted domain model:

```text
EvidenceMetadataProposal:
    observations: tuple[MetadataFieldProposal, ...]

MetadataFieldProposal:
    field_name: country | transit_system_name | location
    value: str
    segment_id: str
```

The raw extractor response is validated against an exact provider-agnostic
schema. The top-level response must be an object with exactly the key
`observations`; `observations` must be an array/sequence. Each observation must
be an object with exactly `field_name`, `value`, and `segment_id`.
`support_spans`, `start`, and `end` are removed from the provider proposal
contract, including nested or compatibility forms. They are extra fields and
must be rejected even when their coordinates would have been valid. They are
not retained as ignored hints or used to disambiguate a match.

Missing keys, extra keys, non-object or non-array values, non-string field
names or segment IDs, and unsupported field names invalidate the whole
proposal. Blank or non-string values, unknown segments and absent exact values
invalidate only their governed field (RC-3). Same-source distinct values for one
governed field are a recorded field conflict; that field is invalidated without
choosing a value. The governed field names remain exactly `country`,
`transit_system_name`, and `location`. Missing or unknown keys are never
silently ignored and no permissive fallback is allowed.

The response contains no Evidence state, Scope, Temporal, Event Identity,
Category, Taxonomy, Reportability, Ordering, source replacement, canonical
source, confidence authority, normalized geographic ID, or report-inclusion
decision. A value must be an exact nonblank source surface form copied
unchanged from the named principal-body segment. Translation, case-folded
replacement, alias normalization, geographic inference, inferred expansion,
ontology lookup, and canonical-name substitution are forbidden in the proposed
value. The only geographic lookup is EvidenceService's deterministic RC-4
region resolution over validated source values. Transit-system identity must be
explicitly established in the source text. Exact occurrence
validation does not independently prove semantic field selection; accepted
metadata still relies on the Helper's bounded semantic proposal after the
complete Python acceptance contract passes. No second semantic judge or
keyword-based metadata inference is introduced.

##### Canonical exact occurrence resolution

For every proposed observation, EvidenceService uses exactly one deterministic
rule, executed by the pure mechanical validator in
`src/weekly_report/evidence_metadata.py` under EvidenceService ownership:

1. Validate the complete proposal fields/types and governed field name.
2. Require a nonblank string value and an existing supplied `segment_id`.
3. Locate all exact occurrences of the unchanged value in that named segment
   using Python Unicode string indexing, including overlapping occurrences.
   Search no other segment or source on behalf of this observation.
4. Zero occurrences invalidate that field (RC-3). Every occurrence is
   recorded; no occurrence is selected, so first, last, nearest, longest, or
   semantic occurrence selection cannot arise.
5. For each occurrence, derive `start` as its Python index and
   `end = start + len(value)`. Require `0 <= start < end <= len(segment.text)`
   and `segment.text[start:end] == value` exactly.

No trimming, whitespace rewriting, case folding, Unicode normalization,
translation, aliasing, fuzzy or approximate matching, offset guessing, or
cross-segment reconstruction is permitted. Leading/trailing whitespace that
does not match the source is rejected, never trimmed; every supplied character
must match unchanged. Whitespace-only values remain invalid. Repeated values
are supported at every occurrence in each named segment.

The helper no longer emits numeric coordinates. Python derives coordinates
for every accepted observation through the same rule; it never tries provider
coordinates first or recomputes them after a failed validation. There is no
model-offset repair, fallback path, provider-side coordinate derivation, or duplicate
resolution logic in transport, structural assessment, or downstream consumers.
The pure validator is not a second Domain owner. It returns immutable
validated observations to EvidenceService using the existing internal shape:

```text
EvidenceMetadataExtraction:
    observations: tuple[MetadataFieldObservation, ...]

MetadataFieldObservation:
    field_name: country | transit_system_name | location
    value: str
    support_spans: tuple[MetadataSupportSpan, ...]

MetadataSupportSpan:
    segment_id: str
    start: int
    end: int
```

Only Python constructs these segment-relative support spans. Their coordinates
are integer, boolean-excluded, Python Unicode half-open `[start, end)` values;
their source slices equal the unchanged claimed values exactly. The
SemanticJudge schema is not reused or extended.

EvidenceService alone translates valid segment spans into
`EvidenceResult.substantive_content` offsets. For principal segments in exact
order, let `J = " ".join(segment.text for segment in segments)` and
`substantive_content = J.strip()`. Let `L = len(J) - len(J.lstrip())`,
`R = len(J.rstrip())`, and
`P_i = sum(len(previous segment.text)) + i` for segment `i`. A Python-derived span
`[s, e)` becomes `[P_i + s - L, P_i + e - L)`. EvidenceService accepts it only
when `L <= P_i + s < P_i + e <= R` and the source slice, translated
substantive-content slice, and proposed value are exactly equal. It never clips,
repairs, approximates, or guesses offsets. The current ordered segment flattening is deterministic, so no
`evidence_document.py` representation change is required for this mapping.

Each raw observation identifies one segment and resolves to one exact support.
Multiple observations for the same field/value may name different segments.
Exact duplicate resolved supports may be removed while preserving first-seen
order; nonidentical supports are not merged and whole-document support is not
fabricated. Within a single source, identical proposed values may be
consolidated with their valid supports. Distinct values for one field are a
recorded conflict that invalidates only that field (RC-3): the other validated
fields are published, the status is `partial_metadata`, and no value is chosen.

The Evidence lifecycle is ordered:

```text
fetch
→ principal document structural assessment
→ authoritative principal body established
→ factual substance established
→ source-to-candidate semantic SAME_EVENT established
→ EvidenceMetadataExtractor invoked at most once
→ raw metadata response strictly validated
→ every exact occurrence resolved to canonical segment spans by Python
→ RC-4 region resolution over validated source values
→ segment-relative support mechanically translated by EvidenceService
→ accepted metadata facts/support constructed by EvidenceService
→ EVIDENCE_READY EvidenceResult constructed
```

The extractor runs only after the pre-existing Evidence eligibility
requirements have otherwise passed and never runs for a Candidate rejected by
an earlier Evidence gate. At most one invocation is allowed per qualifying
Candidate. Not configured, `invalid_response`, `span_mapping_invalid`,
malformed parseable response, invalid locator and span-mapping failure leave an
otherwise valid Candidate as `EVIDENCE_READY` with formal metadata absent
(displayed 「未能確認」). Valid zero metadata is `NOT_STATED`. A provider
technical failure after the RC-6 transport retry is a Candidate `TechnicalGap`,
never "metadata absent". There is no semantic retry, fallback, rescue, second
extractor, alternate model, inference, or external search.

The finite metadata diagnostics are:

```text
not_configured
timeout
transport_error
invalid_response
partial_metadata
valid_zero_metadata
valid_metadata
```

Failure classes do not create new Evidence states or diagnostic enums:

| Rejected proposal / mapping condition | Existing status | Existing detail |
| --- | --- | --- |
| Unknown segment, zero exact matches, or blank value (field-level, RC-3) | `partial_metadata` | `<field>:UNRESOLVED` |
| Generic mode word, region or city proposed as transit-system name (RC-4) | `partial_metadata` | `transit_system_name:UNRESOLVED` |
| Invalid field name, incorrect types, missing/extra fields, or malformed response | `invalid_response` | `schema_invalid` |
| Distinct values for one governed field within the source (field conflict) | `partial_metadata` | `<field>:UNRESOLVED` |
| Canonical segment-to-substantive-content mapping fails | `invalid_response` | `span_mapping_invalid` |

A malformed proposal shape invalidates the complete extraction; a value-level
failure invalidates only its field (RC-3). Valid zero observations and absence
of configuration retain the finite diagnostics above. Diagnostics contain no provider secrets, raw payloads,
exception text, or traceback. A valid zero-observation response is legal and
leaves `EVIDENCE_READY` unchanged; country/region and transit-system name are
optional formal metadata under RC-4.

##### Proposal contract migration boundary

This adjudication locks the target contract; it does not claim that baseline
`960622132602aec997a52b3d9e62e951ab8db4e4` implements it. That baseline still
requests provider-authored spans and correctly rejects invalid spans. The
subsequent implementation must change the metadata proposal schema, prompt,
and local validator together, with no mixed-schema compatibility branch.
The metadata prompt becomes `evidence-metadata-principal-body-v2` and its
response schema becomes `evidence-metadata-proposal-v2`; the task identity
remains `evidence_metadata_extraction`.

The minimum production boundary is `evidence_metadata.py` (strict raw proposal
validation and the single canonical segment-coordinate resolution rule),
`maiagent_evidence_metadata_provider.py` (offset-free proposal schema,
instructions, and versions), and the existing EvidenceService consumption and
exact mapping seam only as required to retain the accepted invariants. The
adapter returns the untrusted parsed proposal unchanged and never resolves
coordinates. Shared HTTP transport/configuration and structural extraction do
not change. No new service, provider, chatbot, schema alias, or runtime source
of truth is introduced.

Migration affects the internal extractor response interface, including injected
extractors, not only adapter-schema tests. The directly affected tests are
`tests/test_evidence_metadata.py` and
`tests/test_maiagent_evidence_metadata_provider.py`: fake responses, strict
schema rejection, unique/absent/ambiguous (including overlapping) occurrences,
whitespace/case/Unicode exactness, multiple segment references, duplicate and
conflicting observations, immutable results, owner mapping, and failure/no-retry
behavior require corresponding coverage. Internal validated
`EvidenceMetadataExtraction`/`MetadataFieldObservation` spans may retain their
existing shape. `EvidenceMetadataRequest`, `EventIdentityFacts`,
`IdentityMetadataSupport`, and `EvidenceResult` interfaces remain intact.

Repository inspection identifies no persisted public raw-metadata-proposal
format, database migration, or Golden provider-response corpus. Existing Golden
facts/support and downstream report/Writer schemas consume accepted Evidence,
not the extractor response. Their formats and expected outcomes require no
change. Reportability, Ordering, Event Identity, and the other Helper tasks
receive no new authority or coordinate logic. Historical diagnostics retain
their original meaning; a later acceptance cannot prove an unretained earlier
response's root cause. Implementation, offline regression, and separately
authorized post-change live acceptance remain subsequent work.

`IdentityMetadataSupport` is an immutable support record with exactly the
governed field name and half-open `start`/`end` offsets into the parent
`EvidenceResult.substantive_content`. Its field names are limited to
`country`, `transit_system_name`, and `location`; its offsets are integer-only,
boolean-excluded, and satisfy `0 <= start < end`. A READY Evidence result also
requires the support to be bounded, nonblank, field-specific, and to contain
the unchanged field value. The support record does not duplicate candidate ID,
source URL, or value.

`EVIDENCE_READY` may legally carry `identity_facts = None` or identity facts
without one or more governed formal metadata fields. READY does not require
country, `transit_system_name`, or location to be present. When governed
metadata is present, its field-specific authoritative support must satisfy the
rules above. An `EVIDENCE_REJECTED` `EvidenceResult` must not expose
authoritative country, authoritative `transit_system_name`, newly extracted
authoritative location, or `metadata_support` produced by this seam; its
`substantive_content` remains empty under the existing Evidence contract.

The first seam implementation is independent of concrete provider
configuration. A provider-agnostic Protocol, strict raw-response validator,
immutable validated response types, EvidenceService integration, mechanical
span translation, and injected fake extractor tests may be implemented without
implementing or configuring a production metadata provider:

```text
CONCRETE_METADATA_PROVIDER_REQUIRED_FOR_SEAM_IMPLEMENTATION = NO
```

The seam itself does not make a model or platform a metadata authority. The
current operational production transport is the existing MaiAgent chatbot
completion API through the shared Structured Helper contract in §P. A nonzero
production formal report that requires Country and transit-system name requires
a configured production `EvidenceMetadataExtractor`/provider capable of
supplying those source-supported facts:

```text
FORMAL_RUN_METADATA_PROVIDER_REQUIRED = YES
```

Configuration is not metadata authority and does not guarantee that a source
establishes the required facts. Later pre-Writer metadata prerequisites still
fail closed when required facts are absent. Zero-reportable-event runs remain
legal without extractor calls.

Country, transit-system name, and location MUST NOT be established from Search
region, publisher location, title alone, language, city or world knowledge,
discovery snippets, or model general knowledge. `Candidate.title` remains
discovery metadata and does not automatically become an authoritative source
headline. Evidence must preserve the original principal-source headline text
and its principal-document association as provenance when that material is
available; this provenance does not transfer headline authority to Candidate or
Writer.

The metadata extension is a formal-report prerequisite only. It does not alter
Evidence eligibility, Scope, Temporal, Category, E&M Taxonomy, Reportability,
or Ordering. It introduces no new Event Identity matching criterion. The
pre-existing `EventIdentityFacts.location` field remains an Event Identity
specific anchor and may be populated by EvidenceService through the validated
metadata seam. Supplying an authoritative location where it was previously
absent may therefore activate the existing matching rule and change actual
grouping outcomes; this is expected activation of an existing rule, not a new
Event Identity rule. `country`, `transit_system_name`, and `metadata_support`
must not become Event Identity keys.

There is exactly one authoritative location concept: the source-supported
location of the reported event, project, or action, at the specificity
explicitly established by that source. EvidenceService owns that fact. The
same fact may be consumed by EventIdentity under its existing rules and may be
mechanically projected by Report Service as optional formal display metadata.
No `identity_location`, `formal_location`, `display_location`, second location
DTO, or second location source of truth is permitted.

Country/region is optional formal metadata (RC-4). Report Service projects the
EvidenceService `RegionResolution` of the event members: agreeing established
regions are displayed with the reference display name; members that establish
different regions are the event-level exclusion `CONFLICTING_COUNTRY` (RC-5);
otherwise the field displays 「來源未載明」 (every member `NOT_STATED`) or
「未能確認」. A member that lacks the field does not by itself conflict with an
established value. Forbidden resolution includes majority vote,
canonical-member preference, any geographic lookup outside EvidenceService's
RC-4 reference, Writer choice, and Search-region fallback.

Location is optional. A single supported value, or repeated identical supported
values, may be mechanically projected. A missing location is omitted. Unresolved
competing location values are omitted from the formal field while their
diagnostic and provenance are preserved. Location conflict alone does not fail
the run, and no country, system-name, title, publisher, Search-region, or
external-geography inference is permitted.

Transit-system name is optional (RC-4) and means the named urban-rail
network/system; it is not E&M Taxonomy, transport mode, city, region, supplier,
or operator unless the authoritative evidence explicitly establishes that
string as the system identity. A missing value displays 「來源未載明」; competing
values display 「未能確認」 with a diagnostic and no chosen value. There is no
Writer inference, majority vote, canonical-source override, downstream alias
resolution, city-to-system lookup, or Search-region mapping.

The principal-source headline is separate from metadata extraction. EvidenceService
mechanically preserves all structurally established
`StructuralAssessment.document_level_headlines` in their existing order and
with their existing exact deduplication, together with the established
`principal_document_identifier`, in Evidence provenance:

```text
EvidenceResult.provenance["principal_source_headlines"]
EvidenceResult.provenance["principal_document_identifier"]
```

An empty headline tuple is legal. No first, longest, H1, semantic, or
Candidate-title preference is introduced, and `Candidate.title` remains
discovery metadata. This provenance is not Writer output and does not require
the metadata extractor.

### Evidence semantic match mechanism

`EvidenceService` remains the sole authoritative owner of:

```text
EVIDENCE_READY
EVIDENCE_REJECTED
```

EvidenceService may use a restricted Semantic Judge helper for the
Source-to-Candidate Match decision. The helper is not a second owner and
cannot create either Evidence terminal state.

EvidenceService may reject a Candidate before invoking the helper when a
deterministic structural Evidence gate fails, including unresolved or invalid
resource provenance, a discovery feed, a homepage / listing / search shell,
title-only content, missing principal substantive body content, or unusable
content. A Candidate that passes these gates must use the single semantic
judgment path. Exact H1, HTML title, URL, token overlap, numeric overlap,
keyword match, or fuzzy lexical match cannot create a positive deterministic
`EVIDENCE_READY` bypass.

The Semantic Judge receives only EvidenceService-supplied Candidate and
principal body material. It may return `SAME_EVENT`, `DIFFERENT_EVENT`, or
`UNCERTAIN` with proposed exact support or conflict quotes from named body
segments. It may not search,
fetch, use external facts, decide Scope, Date, Category, E&M Taxonomy, or
Reportability, and it may not take on MaiAgent's writing responsibility.

EvidenceService validates the helper response and makes the final decision.
`SAME_EVENT` is usable only when its support quotes resolve to canonical spans
in supplied body text and pass the complete Judge acceptance contract.
`DIFFERENT_EVENT`, `UNCERTAIN`, invalid parseable responses and invalid
evidence locators are conservative Evidence rejection conditions. A provider
technical failure after the RC-6 transport retry is a Candidate `TechnicalGap`,
never a rejection. There is no retry to obtain a different relation.

#### Semantic Judge span ownership adjudication

The selected contract is `PYTHON_CANONICAL_COORDINATE_OWNER`. The Helper
proposes the event relation and selects the exact principal-body text that
supports or conflicts with that comparison. That selection remains semantic:
the source may describe the Candidate event in another language or paraphrase,
without Candidate-title lexical overlap. Locating the unchanged selected
quote in an immutable named segment and counting its characters are mechanical
responsibilities of EvidenceService through its existing pure Judge validator.
Exact quote existence alone is not an independent proof of the proposed
relation; no second semantic judge or lexical acceptance gate is introduced.

| Option | Assessment | Decision |
| --- | --- | --- |
| A: retain Helper-authored offsets | Python can reject invalid bounds, but the semantic provider still performs unnecessary character arithmetic; valid bounds alone do not identify the intended evidentiary text | Rejected |
| B: Helper selects exact quotes; Python derives coordinates | Preserves semantic evidence selection and provides one deterministic coordinate rule inside the existing Evidence owner | Selected |
| C: segment-only support, occurrence selectors, or another locator service | Segment-only support loses selected-text specificity; extra selectors or services have no existing authoritative disambiguation rule and add responsibility without a current requirement | Not adopted |

The Metadata offset failure is evidence that model character arithmetic is
unstable, not proof of a Judge live failure. The Judge ownership decision rests
independently on separating semantic evidence selection from deterministic
coordinate derivation. Baseline
`fa4eb23d3b0c78fd5e3c18bf1661ed90a1c41517` still uses Helper-authored numeric
offsets and validates them. This adjudication identifies a contract ownership
defect; it does not claim an observed Judge offset failure or implementation
acceptance.

| Responsibility | Owner / boundary |
| --- | --- |
| `SAME_EVENT` / `DIFFERENT_EVENT` / `UNCERTAIN` proposal | MaiAgent Structured Helper, proposal-only |
| Supporting source-text selection | MaiAgent Structured Helper, proposal-only |
| Conflicting source-text selection | MaiAgent Structured Helper, proposal-only |
| Segment identity / reference | EvidenceService supplies immutable unique IDs; Helper proposes a supplied ID; EvidenceService validates it |
| Exact unchanged quote proposal | MaiAgent Structured Helper copies the selected source text; EvidenceService validates it |
| Canonical numeric `start` and `end` | EvidenceService through `semantic_judge.py::validate_semantic_judge_response` and its pure mechanical locator |
| Validated canonical support/conflict `BodySpan` | EvidenceService through that same validator |
| Final `EVIDENCE_READY` / `EVIDENCE_REJECTED` | EvidenceService alone |

```text
EVIDENCE_JUDGE_SPAN_OWNERSHIP_DECISION = PYTHON_CANONICAL_COORDINATE_OWNER
JUDGE_CANONICAL_COORDINATE_OWNER = EvidenceService
JUDGE_CANONICAL_COORDINATE_OWNER_COUNT = 1
JUDGE_PROVIDER_OFFSET_FIELDS_ALLOWED = NO
JUDGE_EVIDENCE_RESOLUTION = EXACT_TEXT_ALL_OCCURRENCES
```

The provider proposal fields become exactly `relation`, `support_evidence`,
`conflict_evidence`, and `explanation`. Each support/conflict locator contains
exactly `segment_id` and `exact_quote`. Provider `support_spans`,
`conflict_spans`, `start`, and `end` are removed, including compatibility
forms and ignored coordinate hints. The validated internal response and
observational provenance retain canonical `support_spans` / `conflict_spans`
with `segment_id`, `start`, and `end` produced by Python.

The detailed exact-quote algorithm, relation-specific cardinalities, complete
response rejection, unchanged final-state behavior, and migration boundary
have one normative definition in `docs/EVIDENCE_SEMANTIC_JUDGE.md`. No new
owner, service, provider, fallback, retry, rescue, backfill, quote repair, or
downstream coordinate derivation is authorized. This contract checkpoint
changes documentation only; production implementation, fixture migration,
offline regression, and separately authorized live acceptance remain subsequent
tasks. The sealed Evidence Metadata implementation is not reopened.

The detailed input, output, validation, failure, versioning, and RunTrace
requirements are authoritative in
`docs/EVIDENCE_SEMANTIC_JUDGE.md`.

The structural representation, principal-document boundary, principal-body
extraction, ambiguity, and structural diagnostic requirements are
authoritative in `docs/EVIDENCE_STRUCTURAL_DOCUMENT.md`. This subordinate
implementation contract does not add a Domain Owner or change EvidenceService
ownership of `EVIDENCE_READY` / `EVIDENCE_REJECTED`.

## I. Temporal

正式期間 eligibility 預設使用：

> source publication / notice date

Event date 可保存，但不得拿來救回期間外來源。

Temporal Rule 唯一負責：

* parsing
* timezone
* inclusive / exclusive boundary
* DATE_VALID

下游不得重新解讀 publication / notice date 或以其他日期將期間外來源救回。

Controlling-date provenance、source-type precedence、calendar-date、timezone、
inclusive period boundary、failure diagnostics 與 Evidence factual interface 的
詳細規則，以 `docs/TEMPORAL_CONTRACT.md` 為 authoritative subordinate contract。
該文件不新增 Domain Owner、pipeline stage 或 workflow lane，Temporal Rule 仍為
`DATE_VALID` 的唯一 owner。

Formal report projection uses the `TemporalResult.controlling_calendar_date` of
the unique canonical member identified by
`EventGroup.canonical_candidate_id`. TemporalRule owns this value; Report
Service only formats it as `YYYY-MM-DD`. The visible field may be labelled
「日期」, but its authoritative meaning remains the source publication / notice
controlling calendar date and it MUST NOT be treated as an event occurrence date.

The projection MUST NOT fall back to an alternate member date, an inferred
occurrence date, a discovery timestamp, the current date, timezone
reinterpretation, or reparsing. A missing or invalid canonical date remains a
formal-run technical failure. This paragraph only defines downstream display
projection and does not modify `docs/TEMPORAL_CONTRACT.md` or any Temporal rule.

RC-59（§A.43）：以 `MONITORED_STANDARD` 依據 IN_SCOPE 的候選，日期有效範圍是該次每月檢查的月份，而不是週報期間；
其他候選不變。

## J. Scope

正式範圍包括：

* Metro
* MRT
* Subway
* Light Rail
* Tram
* Urban Rail
* AGT
* Monorail
* People Mover

一般鐵路、高鐵、公車、航空、旅遊不屬正式 scope。

Scope 只由 Scope Classifier 判。

RC-59（§A.43）唯一的窄例外：每月檢查的那一期中，Evidence 證明為監控標準清單中某一標準本身的正式 lifecycle
變動者，以 `MONITORED_STANDARD` 依據 IN_SCOPE，不需都市軌道關係；其他候選、其他標準、法規與條例皆依上列規則。

Eligible mode family、boundary mode、mixed-mode、diagnostic 與 constrained
semantic helper 的詳細規則，以 `docs/SCOPE_CONTRACT.md` 為 authoritative
subordinate contract。該文件不新增 Domain Owner、pipeline stage 或 workflow
lane，Scope Classifier 仍為 `IN_SCOPE` / `OUT_OF_SCOPE` 的唯一 owner。

## K. Event Dedup

Evidence、Scope、Date 完成後才進 Event Dedup。

Evidence Service 的：

```text
Source-to-Candidate Match
```

與 Event Identity 的：

```text
Candidate-to-Candidate Event Equivalence
```

必須分離。

同事件多來源形成單一 Event，可保存：

* event_id
* candidate_ids
* canonical / primary source
* authoritative evidence
* supporting sources
* source-specific claim provenance

跨來源 conflicting claims 不得自動融合。

若無法可靠裁決：

> 不寫該衝突 factual claim。

Event Identity 只在 Evidence、Scope、Date 完成後負責 Candidate-to-Candidate Event Equivalence；不得由 Evidence Service 或 Selector 取代。

Event Identity preserves member-specific Evidence facts and their source
provenance, including country, transit-system name, location, and other
source-specific claims. It does not semantically reconcile country aliases,
system aliases, location aliases, or spelling variants, and it does not choose
a winning member metadata value. Mechanical projection downstream may collapse
only identical supported values. Distinct supported values remain unresolved
conflicts and follow the formal metadata failure or optional-location rules in
§H.

The metadata extension introduces no new Event Identity matching criterion.
The existing `EventIdentityFacts.location` field remains in the identity facts,
the existing specific-anchor set, and the existing Event Identity basis. Its
current rules remain unchanged: location alone is insufficient; action,
lifecycle, occurrence-context, and the existing anchor requirements still
apply; differing nonempty locations may prevent deterministic SAME_EVENT;
missing location is not itself a contradiction; and a location mismatch alone
does not establish DISTINCT_EVENT. Existing exact-source and exact-fact
paths remain available; the semantic path is the RC-15 batch grouping proposal
(§A.9), which replaces the former pairwise semantic advisor. When EvidenceService newly supplies an authoritative
supported location, actual grouping may change through this pre-existing rule.
That is expected activation of an existing rule, not a new Event Identity rule.

Country and `transit_system_name` are formal-only. They must not be added to
EventIdentity identity fields or anchors, appear as identity-basis fields, or
influence the semantic advisor's relation. `metadata_support` is provenance
only and must not influence SAME_EVENT, DISTINCT_EVENT, grouping,
canonical-member selection, Event ID, Category, Taxonomy, Reportability, or
Ordering. The semantic proposal may receive the existing location fact under
its current contract, but before constructing an Event Identity semantic
proposal request, EventIdentity must create an ephemeral mechanical identity-only
projection of the authoritative `EventIdentityFacts`. This projection is
transport/interface data only: it preserves every pre-extension field that the
existing advisor interface allowed, including `event_key`, `action`,
`lifecycle_step`, `subject`, `asset`, `project`, `package`, `location`,
`occurrence_context`, `occurrence_date`, and existing `non_identity_claims` /
`evidence_references` only to the extent already permitted by that contract.
It must exclude or mechanically empty `country`, `transit_system_name`, and
`metadata_support`. The advisor may use existing location under the existing
rules, but must not use country, transit-system name, or metadata support as
matching evidence. The projection must not become a second authoritative DTO,
second Event Identity owner, or persisted competing source of truth, and it
must not rewrite, clear, mutate, or replace the authoritative facts attached to
EvidenceResult/EventIdentityRecord. Those authoritative facts retain country,
transit-system name, and metadata support for their legitimate formal
metadata/provenance uses.

`EventIdentityBasis` may continue to include `location` under the existing
`_IDENTITY_FIELDS` rule. It must not include `country`, `transit_system_name`,
or `metadata_support`; none of those formal-only fields is an identity-basis
fact. No change to the existing Event Identity matching algorithm is
authorized except the RC-15 semantic proposal path (§A.9) and the region
precedence and exact-source focus condition of §A.36.

Country and `transit_system_name` are formal metadata only and cannot alter
Event Identity grouping or Event ID. `metadata_support` remains provenance only.
Event Identity and formal projection have separate conflict moments. During
Candidate-to-Candidate matching, differing supported locations follow the
existing identity behavior above. After an EventGroup exists, formal
projection may collapse only identical supported location values; missing or
unresolved differing locations are omitted from the optional formal field while
diagnostics and source provenance remain available. Formal location conflict
does not regroup the Event, fail the report by itself, choose the canonical
member's value, use a majority vote, or reconcile aliases. (RC-20, section
A.14: for the transit-system name only, the canonical member's own supported
value is shown and the conflict stays diagnosed.)

This contract clarification authorizes no Event Identity Golden expected
grouping changes. Later implementation tests must cover supported-location
activation, location-only insufficiency, location mismatch behavior, and the
exclusion of country, `transit_system_name`, and `metadata_support` from
advisor relation authority without changing existing Golden outcomes.

## L. Category

RC-80 (2026-11-20, section A.61): the Category helper proposes the principal
action from a closed list; the Classifier maps it to the definitions below with
the fixed `PRINCIPAL_ACTION_CATEGORY` table. The definitions are unchanged.

RC-84 (2026-11-23, user decision, section A.65): three boundaries of the D1
project-step rule and of the operations and incident definitions. An announced
opening with a definite date no later than 30 days after the report period is
an operations event (營運動態); temporary added or extended service for an
exam, festival or other event, and a precautionary suspension for an external
hazard that did not reach rail facilities, have no Category-defining action.

RC-85 (2026-11-24, user decision, section A.66): a source stating that a named
company was engaged to provide an electrical and mechanical system (signalling,
communications, power, rolling stock, platform screen doors and similar), also
as a subcontractor in a larger project, is a procurement action (機電標案及採購
動態); a company's publicity only that it takes part in a project remains a
project step.

RC-86 (2026-11-25, user decisions, section A.67): an unplanned suspension or
curtailment caused by a failure is an incident (事故事件), and 營運動態 covers
planned or announced service changes, including the replacement transport of a
closed rail section; a sale, auction or scrapping of assets and a contract for a
non-rail service are not procurement; a formal government or operator decision
authorising an E&M equipment procurement with the amount and scope stated is a
procurement event (revises D1 for this case only); an operator's comprehensive
equipment inspection of a whole line or network is 營運動態.

RC-87 (2026-11-25, user decision, section A.68): a failure or accident that
stops or shortens a running line is 事故事件 also when the evidence reports
replacement buses; the replacement transport of a closed section is 營運動態
only for a planned closure or a closure after an external safety risk was
discovered.

RC-91 (2026-12-07, user decisions, section A.72): a new payment method or
payment service at ticket machines, gates or the fare system, a mobile
carrier's or network host's phone coverage for passengers in stations or
tunnels, and a technology agreement or memorandum of understanding with no
pilot, demonstration or use yet are 營運動態, not 技術新知. The operator's own
communications systems are unaffected, and a technology put into use (also for
inspection or maintenance) stays 技術新知.

RC-92 (2026-12-07, user decision, section A.73): a pilot, demonstration or
verification that an agreement says will be carried out in the future is not a
pilot that has happened; the agreement stays 營運動態. A subtype may start with
a digit (5g_passenger_coverage); its other limits are unchanged.

Classifier 是唯一 Category owner，且只對已完成 Evidence、Scope、Temporal
及 Event Identity / Dedup 的 authoritative Event Group 作出一次 Category
決定。Category 表示來源證實的 event/action factual type。

```text
CATEGORY_AUTHORITATIVE_OWNER = Classifier
CATEGORY_AUTHORITATIVE_OWNER_COUNT = 1
CATEGORY_DECISION_UNIT = one authoritative Event Group after Event Identity / Dedup
```

正式 primary Category set：

| Canonical ID | 顯示名稱 |
| --- | --- |
| `TECHNICAL_DEVELOPMENT` | 技術新知 |
| `INCIDENT` | 事故事件 |
| `OPERATIONAL_CHANGE` | 營運動態 |
| `PROCUREMENT` | 採購事件 |
| `NORMATIVE_CHANGE` | 規範變動 |

Category 輸出及基數：

```text
CATEGORY_CARDINALITY = exactly one primary Category when assigned
PEER_SECONDARY_CATEGORY = NO
OPTIONAL_DESCRIPTIVE_SUBTYPE = YES
```

Classifier 唯一負責 `primary_category`、`subtype` 及 `classification_reason`。
Subtype 只描述已分類事件的性質，不形成新的 workflow lane 或第二個 Category。

輸出狀態為：

```text
NOT_EVALUATED
CATEGORY_ASSIGNED
CATEGORY_UNRESOLVED
```

`NOT_EVALUATED` 表示 Category stage 未執行，例如上游 prerequisite 未滿足。
`CATEGORY_ASSIGNED` 表示 Classifier 有足夠 authoritative Evidence 支持唯一
primary Category。`CATEGORY_UNRESOLVED` 表示 Classifier 已執行，但 evidence
不足、定義類別的 action 不明、來源間該 action 有重大衝突，或 Event Group
包含兩個同等獨立的類別定義 action 而無可辯護的 principal action。

`CATEGORY_UNRESOLVED` 是 Category stage 的合法終止結果。Classifier 擁有
該決定；orchestrator 只依該狀態終止此 Event Group，不成為另一個 Category
owner。該 Event Group 不進 Reportability、MaiAgent 或 Delivery。Selector 不得
補 Category，亦不得把此狀態改成 `NOT_REPORTABLE`。

Category 只分類已證明的 principal current action / lifecycle action。不得用
Category precedence、數值排名、關鍵字數量、新聞價值、importance score、來源
優先級或「core value」解決衝突。同一 Event Group 中若確有多個同等獨立的
category-defining actions，且無唯一 principal action，必須回
`CATEGORY_UNRESOLVED`；Category 不得 merge 或 split events。

### Category meanings and boundaries

* **`TECHNICAL_DEVELOPMENT` / 技術新知**：principal action 是具體研究成果、
  原型、試驗、應用技術測試、技術部署或實質技術發展。系統名稱、採購、供應商
  決標或設備交付本身不等於技術發展。
* **`INCIDENT` / 事故事件**：已實際發生的都市軌道事故、非預期故障或安全／
  資安事件。事故嚴重程度不是 Category threshold。死亡、受傷、服務中斷、火災、
  碰撞、損害及營運後果是來源支持的事實；是否值得報導由 Reportability 判定。
* **`OPERATIONAL_CHANGE` / 營運動態**：實際客運／營收服務啟用、服務或班表
  變更、票價或營運方式改變、已證實的營運爭議，以及營運性治理 action。一般
  客訴或負面報導本身不構成爭議。正式發布的法規或規範變動歸
  `NORMATIVE_CHANGE`，不得為了沿用舊分類而塞入本類。
* **`PROCUREMENT` / 採購事件**：來源證明 principal action 是正式 tender、
  bid invitation、supplier selection、award、exercised option 或其他正式採購
  action。採購標的是否為七大 E&M 系統由獨立 Taxonomy 表示。技術新穎性、AI、
  CBTC、資安或 first-of-kind 不會把採購事件改成技術發展。
* **`NORMATIVE_CHANGE` / 規範變動**：來源證明法規發布／修訂、強制技術規則、
  產業或技術標準修訂、有明確適用對象與規範內容的正式指引、營運者通用規格
  修訂，或正式草案／徵詢程序。需保留文件的拘束力及程序狀態。單一採購案規格、
  引用既有標準、研究者建議、傳聞中的未來規則、普通建議，或沒有明確規範變動
  的內容均不屬此類。

```text
SEVERITY_IS_CATEGORY_AUTHORITY = NO
INNOVATION_CAN_OVERRIDE_PROCUREMENT = NO
```

**Boundary clarification (RC-63, 2026-11-06).** This applies the meanings
above; it adds no Category.
* **`TECHNICAL_DEVELOPMENT`:** the research, prototype, trial, test or
  deployment must be of a technology, method or material itself (技術新知;
  AGENTS section 5: new technology, new material, new method).
  * The steps of building or opening a line, station or depot are not
    technical development: groundbreaking, site preparation, construction
    progress, track or equipment installation, pre-opening or trial test runs,
    commissioning and acceptance tests, and inspections.
  * A pilot or deployment of a technology on a line remains technical
    development (G49, G64, G84).
* **`OPERATIONAL_CHANGE`:** concerns the passenger transport service itself. A
  station facility or service that is not transport service, such as a shop,
  clinic or booth, is not one.
  * Its "營運性治理 action" (operational governance) governs a passenger
    service that is running.
  * The reporting, publicity, staffing or management of a project before its
    service opens is a project step (RC-65; Golden G97).
* **`PROCUREMENT`:** requires a formal procurement action that has taken
  place. A planned or expected future tender, selection or award is not one.
* **No Category-defining action:** none of the five Categories covers project
  steps and plans:
  * approvals, route or land decisions, demolition and relocation;
  * construction stages and test runs before opening;
  * ridership counts or records, and rankings;
  * announcements of expected future openings or tenders;
  * statements, criticisms, demands or questions about an action. An earlier
    action that such a document describes as background is not its current
    action (RC-65; Golden G98).

  These are `CATEGORY_UNRESOLVED` with `NO_CATEGORY_DEFINING_ACTION`, unless
  the Evidence shows another listed principal action, for example a passenger
  service opening, a formal tender or award, or a service change.

Root cause (Run 42148605765, 2026-10-29..11-04):
* The Classifier prompt listed "pilots, experiments, applied technical tests"
  without saying they must be tests of a technology.
* It did not say that project steps, statistics and non-transport station
  services have no Category-defining action.

As a result, all four 技術新知 items were project steps: a pre-opening
track test, a mayor's visit about pre-opening tests, and a groundbreaking
reported twice. A resident-relocation plan became 採購事件, and a ridership
record and a station clinic booth became 營運動態.

Golden G92 to G96 lock these boundaries: groundbreaking, pre-opening test
runs, a ridership record, demolition and relocation planning, and a station
clinic booth, all `CATEGORY_UNRESOLVED` (`NO_CATEGORY_DEFINING_ACTION`).

**RC-65 (2026-11-06): the Scope event focus must contain the occurrence.**
* Section A.14 makes the Scope candidate event focus the only text Event
  Identity compares and the Writer writes from.
* The Scope prompt defined the focus only as "the consecutive sentences
  describing the Candidate event". It did not require the sentence that
  states the occurrence itself: what happened, to which specific subject, and
  where and when as stated.
* In Run 42148605765 and its rerun, ABC's focus for the Sydney Southwest Metro
  opening was the lead summary and reactions (S2, S3, S5). The focus left out
  S6, "the first 13-kilometre passenger service from Bankstown to Sydenham,
  which arrived at 4:31am", which carries the same specific details other
  sources state. Confirmation therefore separated ABC in both runs.
* Fix: Scope prompt `scope-event-target-system-v13` requires the focus range
  to include the occurrence sentence.
* This is the Scope owner's own definition. Unchanged: the Event Identity
  prompt, R5, the excerpt rule, metadata and Python validation.

**RC-66 (2026-11-07, offline; Live not validated): one definition, a
closed set of actions.** This applies RC-63 and adds no Category or Domain
Rule.
* **Root cause (Run 42186338279, prompt v5).** RC-63 added a narrowing line
  but kept the old unqualified line "applied technical tests, technical
  deployments, and substantive technical development". So the guidance held
  two definitions of `TECHNICAL_DEVELOPMENT`.
  * Five of the run's ten 技術新知 decisions fall outside RC-63: pre-opening
    integration, commissioning and signalling tests, a fire-brigade training
    and a trade-show exhibit.
  * Their subtypes describe the old line.
  * Activities about a technology match no listed action, so only the old
    catch-all admitted them.
* **Prompt `category-principal-action-v6`.**
  * `TECHNICAL_DEVELOPMENT` is defined once, with a technology, method or
    material itself as its subject.
  * A Category applies only when the principal action is one its definition
    lists. Training or drills that use equipment, and meetings, exchanges or
    exhibitions about a technology, are not `TECHNICAL_DEVELOPMENT`. A
    penalty under an existing rule is not `NORMATIVE_CHANGE`.
  * Pre-opening or acceptance tests of installed systems are project steps,
    also for signalling, control, communication or power equipment.
  * Non-transport services on board, as well as at a station, are not
    `OPERATIONAL_CHANGE`.
  * The subtype guidance states the schema's existing pattern (since RC-92,
    section A.73, a leading digit is allowed).
* **Open user decision (`BLOCKED_USER_DECISION`).** Whether a safety drill or
  training is `OPERATIONAL_CHANGE` (operational governance) or has no
  Category-defining action. Section L does not say, and v6 only says it is
  not technical development.
* **Observation.** A Category proposal violation's TechnicalGap
  `failure_class` names the failed predicate (`SUBTYPE_FORMAT`,
  `CATEGORY_ID`, `CATEGORY_STATE`, `RESOLUTION_REASON`, `RESPONSE_SHAPE`,
  `UNRESOLVED_ASSIGNMENT`, `CITATION_INVALID`); `PROPOSAL_INVALID` remains
  for anything else. The decision is unchanged.
* **Golden.** G99 technical exchange meeting, G100 pre-opening signalling
  tests (both `NO_CATEGORY_DEFINING_ACTION`), and G101 5G deployment on
  operating lines (`TECHNICAL_DEVELOPMENT`, a false-negative guard).

```text
CATEGORY_PROMPT_VERSION = category-principal-action-v6 (RC-63, RC-65, RC-66; Live not validated)
SCOPE_PROMPT_VERSION = scope-event-target-system-v13 (RC-65: focus includes the occurrence sentence)
TECHNICAL_DEVELOPMENT_REQUIRES = A TECHNOLOGY, METHOD OR MATERIAL AS THE SUBJECT
PROJECT_STEPS_AND_STATISTICS = NO CATEGORY-DEFINING ACTION
CATEGORY_APPLIES_ONLY_TO = A LISTED PRINCIPAL ACTION (RC-66)
DRILL_OR_TRAINING_CATEGORY = NO_CATEGORY_DEFINING_ACTION (RC-67, D2)
```

事故後發布的新強制規則屬 `NORMATIVE_CHANGE`，不是原事故。只發布有實質調查
發現的事故調查報告，而未制定新規範時，按其調查／安全治理 action 分類為
`OPERATIONAL_CHANGE`；報告中的建議不等於已採納規則。對票價、班表或服務安排
的實際決定屬 `OPERATIONAL_CHANGE`，即使透過政策公告發布。

### Procurement and technical lifecycle

Category 由 Event Group 已證明的 principal action 決定，不由「主要價值」或
新穎性覆寫。Formal procurement action 一律為 `PROCUREMENT`，即使採購內容新穎、
first-of-kind、有試點目的或描述新技術。技術新穎性可以保留為 Evidence fact、
technical descriptor、Taxonomy input 或 Reportability consideration，但不是
Category override。

先發生的 tender／award 與其後開始的 pilot／deployment，依 Event Identity
已確立的 lifecycle action 分別分類。Category 不自行拆 Event Group。列車開始
載客屬 `OPERATIONAL_CHANGE`；CBTC pilot 開始屬 `TECHNICAL_DEVELOPMENT`；若同一
正確 Event Group 中有兩個同等獨立 action 且無唯一 principal action，回
`CATEGORY_UNRESOLVED`。

### Authority boundaries

Category 可使用 Event Group 內保留來源歸屬的 authoritative claims、principal
source substantive content、由該內容支持的 event identity/action facts，以及
source metadata 作 provenance。Owned headline 只能作上下文，不能取代 substantive
Evidence。來源間若 category-defining factual claims 衝突且無法裁決，回
`CATEGORY_UNRESOLVED`；不得合併來源正文或編造調和敘事。

Category 不得以 search query、search snippet、Google News proxy title、RSS-only
tag、publisher/domain alone、URL tokens、discovery keyword、candidate
`published_at`、fetch time、report wording、MaiAgent output 或 downstream
Reportability 作 authority。不得有 site-specific、publisher-specific、language-
specific 或 report-period-specific Category branch。

Category 不得決定 Scope、Evidence、Date、Event Identity、E&M Taxonomy 或
Reportability；不得 merge、split、drop、score importance、套用 quota 或 rescue。
E&M Taxonomy 說明涉及哪些都市軌道機電系統／技術；系統名稱本身不決定 Category，
Taxonomy 不得更改 Category。Selector 只決定 `REPORTABLE` / `NOT_REPORTABLE`
與 deterministic ordering，不得分類或重新分類。MaiAgent 不得決定或修改 Category。

同一 factual Event Group 在 7、30、90、180 或 365 天報告期間必須有相同 Category。
Source iteration order、publisher priority、canonical-source position 及報告期間
均不得決定 Category。

```text
SEARCH_KEYWORDS_CATEGORY_AUTHORITY = NO
REPORT_PERIOD_SPECIFIC_CATEGORY_RULE = NO
CATEGORY_IS_REPORTABILITY_OWNER = NO
CATEGORY_CAN_DROP_EVENT = NO
CATEGORY_CAN_SCORE_IMPORTANCE = NO
CATEGORY_CAN_USE_REPORT_QUOTA = NO
CATEGORY_CAN_MERGE_EVENTS = NO
CATEGORY_CAN_SPLIT_EVENTS = NO
CATEGORY_CAN_ASSIGN_EM_SYSTEM = NO
TAXONOMY_CAN_CHANGE_CATEGORY = NO
CATEGORY_UNRESOLVED_IS_VALID_TERMINAL_STATE = YES
CATEGORY_UNRESOLVED_REACHES_REPORTABILITY = NO
CATEGORY_UNRESOLVED_REACHES_MAIAGENT = NO
CATEGORY_UNRESOLVED_REACHES_DELIVERY = NO
```

Classifier 是 Category 唯一 source of truth。不得新增 fallback、rescue、backfill、
default forced category、第二套 conflict resolver 或 downstream reclassification。

### Category v4 Final Seal acceptance

Category live acceptance 使用固定 population：85 個 Golden fixtures，其中 52 個
fixtures 進入 Category，經 Event Identity 後形成 53 個 Event Groups。每一個
Event Group 在每一 round 只取得一個 live proposal。

Final Seal batch 必須在執行前固定如下：

```text
FINAL_SEAL_ROUNDS = 3
GROUPS_PER_ROUND = 53
TOTAL_PLANNED_LIVE_CALLS = 159
```

每一 round 必須個別同時符合：

```text
LIVE_CALL_COUNT = 53
HTTP_200_COUNT = 53
CLASSIFIER_ACCEPTED_COUNT = 53
CLASSIFIER_INVALID_COUNT = 0
CATEGORY_STATE_MISMATCH_COUNT = 0
PRIMARY_CATEGORY_MISMATCH_COUNT = 0
RESOLUTION_REASON_MISMATCH_COUNT = 0
EXACT_CATEGORY_MATCH_COUNT = 53
```

三個 round 必須全部通過。不得平均、majority vote、挑選最佳 round、替換失敗
call、重試單一 Event Group、移除失敗 case，或忽略 unresolved reason mismatch。
任一失敗表示該 frozen configuration 不可封存，且不得為了取得 PASS 追加 round。

執行前必須以 canonical deterministic serialization 建立 repository-controlled
configuration fingerprint。Fingerprint 至少涵蓋唯一 Category guidance、完整權威
response schema、機械投影的 provider schema、provider message construction version、
schema/provider/helper versions、53 個準備完成的 request payloads、53-group Golden
oracle mapping，以及 evaluation harness version。不得只使用 Git HEAD，也不得納入
timestamp、random value、cache、output 或無關 debug artifact。

同一 batch 的三個 round 必須使用相同 acceptance version 與 configuration
fingerprint。每一 round 必須明確指定 index 並獨立保存完整結果；harness 不得隱藏
迴圈執行多輪。

Final Seal deployment provenance 使用唯一版本化的
`category-deployment-snapshot-v1` content-addressed snapshot。Snapshot 必須來自
MaiAgent management UI / platform read-back；Repository 宣告值不能冒充 deployment
evidence。Snapshot 必須保存：

* 實際 provider identity、stable chatbot instance ID 與 exact model label；chatbot
  instance ID 是 deployment instance identity，不是 configuration revision。
* exact deployed role instruction content。Role content 是行為相關 deployment
  artifact，必須可稽核；可另外計算 hash，但 hash 不取代內容。
* exact deployed Structured Output JSON Schema content。Repository 的
  `_CATEGORY_RESPONSE_SCHEMA`、provider projection 或 schema version 不能代替
  平台 read-back。
* 可觀測的 answer mode、knowledge-base state、selected skills/tools、generation
  settings 與會影響 context、memory、history、system/tool context 或 conversation
  state 的 settings。只保存平台實際顯示的欄位和值，不推測 hidden defaults。
* explicit、排序穩定的 unavailable platform facts list。未暴露的 configuration
  revision、schema ID/version 或完整 generation parameter set 必須誠實列出，不能用
  `unknown`、`N/A`、`UNAVAILABLE`、chatbot ID 或 Repository version 代替。

若平台額外暴露 configuration revision、schema identity 或 schema version，可以作為
optional platform metadata；未暴露並不構成必須捏造的欄位。`RAG QA`、knowledge-base
attachment、skills/tools 與 context/memory toggles 的 read-back 只證明可觀測設定已被
凍結，不證明未揭露的 MaiAgent server-side state 不存在。`conversation=null` 也不單獨
證明所有 vector/global memory 已停用。

Snapshot 必須以 canonical deterministic serialization 建立唯一 deployment fingerprint：
JSON object key order 不影響 hash，selected skills/tools 與 unavailable fact identifiers
依 contract 排序；role free text 不 trim 或改寫，schema JSON 不重寫。capture timestamp、
screenshot filename、local path、operator note 等 audit metadata 不得進 fingerprint。
合法 snapshot 的 provenance status 是 `OBSERVED_AND_FROZEN`。Fingerprint 是
observation/freeze evidence，沒有 Category decision authority；它不宣稱 MaiAgent
未揭露的 server-side state 已被驗證。

Repository 無法驗證 hidden platform state 時，應記錄
`DEPLOYMENT_PROVENANCE_UNAVAILABLE` 或該 snapshot 的 explicit unavailable facts；不得
用 Repository schema/version 或假造 platform revision 通過 preflight。三個 round 之間不得
修改 deployment。三個 round 必須使用相同 acceptance version、repository configuration
fingerprint 與 deployment fingerprint；deployment snapshot malformed 時必須在 transport
前停止，不得自動修復、fallback 或 placeholder substitution。

### Category Final Seal evidence location

Repository root 的 `.env` 是實際 dotenv configuration。Category Final Seal 與 deployment
evidence 不是 dotenv，canonical local evidence owner 是
`docs/category-v4-final-seal/`；其檔名不使用 `.env.` prefix。五份 evidence file
(`category-deployment-snapshot-v1.json`、`category-deployment-snapshot-v1.metadata.json`
與 `category-final-seal-round1.json` 至 `category-final-seal-round3.json`) 屬於
`IGNORED_LOCAL`，每個 checkout 只保留一份 canonical copy。不得保留 root-path
fallback、duplicate copy、symlink 或 compatibility alias。canonical operator harness
是 `scripts/RUN_FINAL_SEAL_ASSESSMENT.ps1`。

Final Seal batch 失敗後必須停止並保留全部 evidence。只有通過 review 的通用變更
可以建立新的 acceptance version 與新的預先固定 batch；歷史失敗不得刪除或由後續
成功 round 取代。

## M. E&M Taxonomy

### Authority, decision unit, and input

Python E&M Taxonomy 是 E&M Taxonomy decision 的唯一 authoritative owner。
Decision unit 是完成 Evidence、Scope、Temporal 與 Event Identity／Dedup 後的一個
`EventGroup`，不是 Candidate，也不是已通過 Reportability 的 report item。

實作時應建立最小 immutable request，直接引用既有 authoritative typed values：

* 一個 `EventGroup`；
* 該 group member 對應的 `EventIdentityRecord` values，其中保留各自的
  `EvidenceResult.substantive_content` 與 source provenance，不合併來源正文；
* 同一 `event_id` 的 `CategoryResult`，只供 stage eligibility 驗證。

Request 不得複製、重寫或合成新的 authoritative evidence source。所有 record 必須對應
`EventGroup.member_candidate_ids`，並已具有 `EVIDENCE_READY`、`IN_SCOPE` 與
`DATE_VALID` upstream outcome。

只有 `CATEGORY_ASSIGNED` Event Group 進入 taxonomy evaluation。
`CATEGORY_UNRESOLVED` 或 upstream `NOT_EVALUATED` 對應 taxonomy
`NOT_EVALUATED`。Category primary ID、display label、subtype、classification reason
及 resolution reason 不得作 system evidence，不得決定、修復、覆寫或製造 systems。
Taxonomy 也不得修改 Category。

### Canonical registry

固定 registry 如下；machine ID 是 authoritative value，中文名稱只作 display metadata：

| Machine ID | Display label |
| --- | --- |
| `ROLLING_STOCK` | 電聯車 |
| `SIGNALLING` | 號誌 |
| `POWER_SUPPLY` | 供電 |
| `COMMUNICATIONS` | 通訊 |
| `AUTOMATIC_FARE_COLLECTION` | 自動收費 |
| `DEPOT_MAINTENANCE_EQUIPMENT` | 機廠維修設備 |
| `PLATFORM_SCREEN_DOORS` | 月臺門 |

Implementation 必須由 `src/weekly_report/contracts.py` 中的一個 `EMSystemId`
registry 及其 display-label mapping 作唯一 runtime source of truth。Classifier、
Selector、Writer、report formatter、tests 與 Golden validation 只能引用或驗證該
registry，不得各自保存另一份 runtime system list 或 mapping。

子系統、技術主題與設施不得自行升格。V1 的「垂直運輸設備」與「通風空調系統」
不是 V2 top-level system。電梯、電扶梯、通風空調等非七大系統事件仍可成報，但
不得硬映射至七大系統。

### Result and state model

Implementation 應建立 immutable `TaxonomyResult`，至少包含：

```text
event_id
taxonomy_state
systems
taxonomy_resolution_reason
support_spans
conflict_spans
provenance
```

合法 states 只有：

1. `TAXONOMY_EVALUATED`
   * taxonomy stage 已成功執行；
   * `systems` 是零個或多個 canonical `EMSystemId`；
   * `taxonomy_resolution_reason` 必須為 null。
2. `TAXONOMY_UNRESOLVED`
   * stage 已執行，但 authoritative evidence 不能形成可靠 system conclusion；
   * `systems` 必須為空；
   * reason 必須為 `INSUFFICIENT_SYSTEM_EVIDENCE` 或
     `CONFLICTING_SYSTEM_EVIDENCE`。
3. `NOT_EVALUATED`
   * taxonomy stage 未到達；
   * 不得攜帶 systems、resolution reason 或 taxonomy decision provenance。

`TAXONOMY_EVALUATED` 且 `systems = []` 表示已評估並確認沒有合理的七大系統映射。
它與 `TAXONOMY_UNRESOLVED` 及 `NOT_EVALUATED` 是三種不同語意。不得新增
`TAXONOMY_NOT_APPLICABLE` 來重複空的 evaluated result，也不得以空結果掩蓋
insufficient 或 conflicting evidence。

### Multi-label and determinism

Taxonomy 是 top-level system set，不設 primary、secondary、ranking 或權重。一個
Event Group 可以同時屬於多個 systems。每個 system 最多出現一次；serialized
`systems` 必須依 canonical registry table 順序排列，不得依 source、Candidate、
support span 或 helper output 順序。Candidate iteration order 與來源優先順序不得改變
semantic result。

跨系統整合事件應保存所有具有效 support 的 top-level systems。例如號誌與供電整合
事件輸出順序固定為 `SIGNALLING, POWER_SUPPLY`，不得選一個 primary system，也不得
以「系統整合」建立第八個 system。

### Support and provenance

每一個 assigned `EMSystemId` 必須至少具有一個 system-specific support span，內容至少
包含 `system_id`、`candidate_id`、`start` 與 `end`。Owner 必須驗證：

* candidate 屬於該 Event Group；
* span 位於該 candidate 的 authoritative `substantive_content` bounds 內；
* span text 與原始 authoritative content 完全一致；
* support 確實說明受影響、部署、採購、測試、規範或其他 event action 所涉及的 system
  function／object，而非只有孤立名詞。

Title、search snippet、query、URL token、publisher、Category、Reportability、Writer
output、synthetic quote、fuzzy reconstruction 或跨來源合成文字都不是 support。

`CONFLICTING_SYSTEM_EVIDENCE` 必須保存足以識別衝突來源的 source-preserving conflict
spans。`INSUFFICIENT_SYSTEM_EVIDENCE` 必須記錄已檢視的 Event Group member IDs 與
insufficiency diagnostic，但不得合成 support。Debug／RunTrace 可以觀察 provenance，
不得重新計算 taxonomy。

### Semantic proposal seam

Python E&M Taxonomy remains the sole authoritative owner. It may receive one
injected, narrow `Taxonomy Semantic Proposal Provider` dependency whose role is
`PROPOSAL_ONLY`:

```text
Python E&M Taxonomy owner
→ injected proposal provider
→ untrusted semantic proposal
→ Python validation + exact quote localization
→ TaxonomyResult or technical stage failure
```

The provider request is immutable and contains only the stable `event_id` and
the EventGroup members, deterministically ordered by `candidate_id`. Each
member contains its `candidate_id` and authoritative
`substantive_content`. Category controls reachability before this seam, but
Category label, subtype, and other Category values are not provider input.
Search/discovery metadata, title-only evidence, feed snippets, Reportability,
Writer text, Golden expected values, and synthetic or reconstructed evidence
are also excluded.

The provider may propose only `TAXONOMY_EVALUATED` or
`TAXONOMY_UNRESOLVED`. It must not propose `NOT_EVALUATED`, which is owned by
Python upstream reachability. An evaluated proposal contains zero or more
legal canonical system IDs, a null resolution reason, and one or more
system-specific support citations for every assigned system. An unresolved
proposal contains empty systems, one legal unresolved reason, and the required
reason-specific provenance. Systems are a set; provider order has no semantic
priority and Python serializes accepted systems in canonical registry order.

Each support or conflict citation contains a canonical `system_id`, a member
`candidate_id`, and an exact quote copied from that member's authoritative
`substantive_content`. (RC-16, section A.10: the member is now named by its
`source_ref` and the evidence by sentence IDs; Python derives the spans.) The support location model is
`EXACT_TEXT_ALL_OCCURRENCES` (RC-3): Python resolves a quote to every
`[start, end)` occurrence in the named candidate content. Missing, fuzzy,
approximate, rewritten, paraphrased, synthetic, title/snippet, or cross-source
quotes are proposal-contract violations. Python must not choose among
occurrences, guess offsets, search another candidate, or borrow an
EventGroup's evidence.

Before constructing `TaxonomyResult`, Python validates reachability and matching
`event_id`, exact EventGroup membership, sealed upstream member invariants,
legal states and IDs, duplicate systems, state/reason cardinality, unresolved
provenance, per-system support, candidate membership, exact quote occurrence,
span bounds and exact source slicing. Conflict provenance must contain at least
two distinct competing canonical hypotheses and only EventGroup members.
Insufficient provenance must identify all examined EventGroup member IDs and
contain a non-empty diagnostic. Python may parse typed enums, localize every
exact quote occurrence, build immutable structures, and canonicalize
serialization order. It must not add, remove, replace, guess, drop, synthesize, repair, or
convert semantic outcomes.

The provider performs the semantic interpretation of the bounded authoritative
evidence, but Python alone accepts or rejects the complete proposal and builds
the final `TaxonomyResult`. No second semantic judge is required. `TAXONOMY_EVALUATED`
with `systems = []` remains an explicit provider conclusion that no reasonable
seven-system mapping applies; Python must not infer it from a failed proposal.
`TAXONOMY_UNRESOLVED` with `INSUFFICIENT_SYSTEM_EVIDENCE` or
`CONFLICTING_SYSTEM_EVIDENCE` remains a legitimate domain result only when the
provider's authoritative-evidence interpretation supports that state.

Provider unavailability, provider exceptions, malformed responses, invalid
states or IDs, duplicate systems, missing or non-member support, invalid or
ambiguous quotes, invalid provenance, and every other proposal contract
violation are typed technical failures (`TaxonomyProposalViolation` for
parseable proposal violations). They produce no `TaxonomyResult` and do not
authorize downstream Reportability, Writer, or Delivery processing for that
failed EventGroup, which becomes an event-level `TechnicalGap` (RC-6). No
`TAXONOMY_ERROR` state is added. Semantic retry, fallback, rescue, and backfill
are prohibited; only the shared RC-6 transport retry applies.

The proposal provider is not a second classifier owner, Category authority,
Reportability authority, Writer role, runtime Golden lookup, or keyword
authority. MaiAgent may transport the bounded `taxonomy_semantic_proposal`
task, but it is never the Taxonomy owner and cannot create `TaxonomyResult`,
decide final systems, bypass exact-quote validation, change EventGroup
eligibility, alter Category or Reportability, or decide workflow continuation.
Keywords and search terms such as SCADA, train, depot, network, and
cybersecurity may occur in evidence but do not determine taxonomy by themselves.

Timeout, HTTP or transport failure, unparseable response, and invalid parseable
proposal for one EventGroup are an event-level `TechnicalGap` (RC-6); upstream
invariant failures remain `TaxonomyStageFailure` and abort the run. None may
become `TAXONOMY_UNRESOLVED`, evaluated-empty, or a fallback result. There is one
proposal per reachable EventGroup plus at most one RC-6 transport retry; semantic
retry, fallback, rescue, and response repair remain prohibited.

### Contextual and subsystem rules

Contextual term 本身不自動建立 mapping。只有 authoritative event evidence 同時證明
event action 與 system function／object 的關係時，才可映射到 parent system：

* interlocking、ATP、ATO、ATS、CBTC 或列車控制可映射 `SIGNALLING`；
* traction power、traction substation、third rail 或 overhead power supply 可映射
  `POWER_SUPPLY`；
* radio、telecom、fiber/data transmission 或 passenger information system 可映射
  `COMMUNICATIONS`；
* fare gate、ticketing、validator 或 fare collection equipment 可映射
  `AUTOMATIC_FARE_COLLECTION`；
* platform screen/platform door system 可映射 `PLATFORM_SCREEN_DOORS`；
* wheel lathe、train washer、lifting／inspection／workshop maintenance equipment 等
  具體機廠維修功能可映射 `DEPOT_MAINTENANCE_EQUIPMENT`；
* propulsion、braking、bogie、wheelset、coupler、vehicle control 或其他明確車載車輛
  equipment 可映射 `ROLLING_STOCK`；車載 signalling 或 radio 仍依其 function 映射
  `SIGNALLING` 或 `COMMUNICATIONS`，並可在證據支持時形成 multi-label result。

以下限制固定：

* SCADA 不自動等於 `POWER_SUPPLY` 或 `COMMUNICATIONS`；必須由 evidence 證明其
  controlled／monitored system function。
* OCC／operations control center 不是 top-level system；只按 evidence 明確支持的
  signalling、communications、power 或其他七大 system functions 分類。
* cybersecurity 不是第八個 system；只有受保護、受攻擊、部署或稽核的 technical
  object 已被 evidence 證明屬於七大系統時才映射，否則是 evaluated empty result。
* depot location 本身不等於 `DEPOT_MAINTENANCE_EQUIPMENT`。
* generic train mention 本身不等於 `ROLLING_STOCK`。
* generic network mention 本身不等於 `COMMUNICATIONS`。
* platform／station／system／equipment 等泛稱本身不建立任何 mapping。

Subsystem 只能映射至 evidence-supported parent，不得成為新 top-level ID。若 evidence
合法支持多個 parents，保留全部 canonical IDs；若不足以判定 parent，回
`TAXONOMY_UNRESOLVED`，不得猜測或以 keyword default。

### Maintenance software and platforms

維修軟體／平台依 authoritative evidence 所證明的 monitored、diagnosed、inspected、
maintained 或 predicted technical object 及其 canonical parent 分類。Evidence 必須
同時支持軟體與該 object 的維修關係及 object 的 system 歸屬；不得從使用者、部署
地點、Category 或孤立零件名稱推定 parent。此 maintained-object precedence 不因
軟體具有維修用途而改歸 `DEPOT_MAINTENANCE_EQUIPMENT`。

只有 evidence 證明軟體本身構成、參與、控制、操作或協調具體 depot／workshop
maintenance equipment 的技術功能時，才支持 `DEPOT_MAINTENANCE_EQUIPMENT`；
僅管理 maintenance workflow 不足。若另有被維修 object 的 canonical parent 也具
system-specific support，依既有 multi-label 規則保留，不以 precedence 排除有效
support。維修、predictive maintenance、AI、analytics、depot、排程、work order 或
asset management 等名稱，以及機廠人員使用、機廠部署、分析維修資料、預測故障、
排程或工單管理本身，均不建立 system mapping，也不新增軟體／AI top-level system。

無法建立上述 mapping 時沿用既有 state semantics：確認沒有合理七系統映射才回
evaluated empty；無法可靠確定 parent 時回 `TAXONOMY_UNRESOLVED` /
`INSUFFICIENT_SYSTEM_EVIDENCE`，保留 member IDs 與 diagnostic；衝突仍依既有
conflicting-evidence 規則處理，不以 empty、keyword default 或補值取代。

### Downstream boundaries

E&M Taxonomy 只負責相關 top-level systems 與 taxonomy state，不負責 Candidate
survival、Category、Scope、Date、Event Identity、Reportability 或 Ordering。七大系統
不得作 Candidate survival gate。RC-94（§A.75）營運動態的機電篩選讀取的是 Category
結果的 `em_system`（另一份封閉清單，含新線通車），不是本節的 `TaxonomyResult`；
Taxonomy 規則與七大系統不變。

Reportability 可以唯讀 consume finalized `TaxonomyResult` 作 system-relevance context，
但不得增刪 systems、填補 empty result、resolve unresolved taxonomy，或由
Reportability outcome 反推 taxonomy。`systems = []` 不自動表示 `NOT_REPORTABLE`；
non-empty systems 也不自動表示 `REPORTABLE`。Golden G17 的 empty／REPORTABLE 與
G85 的 AFC／NOT_REPORTABLE semantics 必須保留。

Writer 只能由 finalized systems 的 machine IDs 透過 authoritative registry 顯示
labels；不得新增、移除、替換、normalize、推測或修復 taxonomy，也不得處理
`TAXONOMY_UNRESOLVED`。Generic Structured Helper 可以執行
`taxonomy_semantic_proposal`，但只能依本節 proposal-only seam 提供未信任提案，
由 Python Taxonomy owner 驗證並建立 `TaxonomyResult`。這不會建立第二個
semantic judge 或第二個 Taxonomy owner。

The Taxonomy task contract is independently versioned as
`taxonomy_semantic_proposal`, prompt `taxonomy-principal-body-v2` (states the
valid state/reason field combinations explicitly; 2026-10-21), and schema
`taxonomy-semantic-proposal-v1`. Its request is exactly
`TaxonomySemanticRequest.as_payload()` with `event_id` and all lexically ordered
members (`candidate_id`, complete unmodified `substantive_content`). Its proposal
fields are exactly `event_id`, `taxonomy_state`, `systems`,
`taxonomy_resolution_reason`, `support_citations`, `conflict_citations`, and
`insufficient_provenance`. It receives no Category, discovery, publisher,
snippet, Reportability, Writer, Taipei, Golden, or external facts.

### Workflow integration and typed handoff

Production workflow 必須依序完成 Category，再完成 E&M Taxonomy，之後才可進入
Reportability／Ordering、MaiAgent Writer、Validation、Report Assembly 與 Delivery。
對每一個到達 Category→Taxonomy seam 的 EventGroup，workflow 一律呼叫：

```text
Taxonomy.evaluate(event_group, member_records, category_result)
```

workflow 不得複製 Category→Taxonomy reachability branch；`Taxonomy.evaluate` 是
該規則的唯一 owner。`CATEGORY_ASSIGNED` 進入一般 Taxonomy evaluation；
`CATEGORY_UNRESOLVED` 與 Category `NOT_EVALUATED` 由 owner 產生同 event_id 的
Taxonomy `NOT_EVALUATED`，provider 不得被呼叫，且該 EventGroup 在 Reportability
之前終止。

Workflow 使用一個最小 immutable typed handoff `EventDecisionRecord`，定義於
`src/weekly_report/contracts.py`，欄位只引用既有 typed values：

```text
event_group: EventGroup
member_records: tuple[EventIdentityRecord, ...]
category_result: CategoryResult
taxonomy_result: TaxonomyResult
```

它不得複製 systems、taxonomy state、provenance、Category identifiers、member IDs
或 evidence content。所有 values 必須為正確 typed values，event_id 必須一致，member
records 必須無重複且恰好對應 EventGroup membership；不得重新計算或修復 semantic
decision。`ReportWorkflow` 只在 `Taxonomy.evaluate` 成功返回 `TaxonomyResult`
後建構此 handoff。

只有 `TAXONOMY_EVALUATED` 的 handoff 可交給 Reportability。這包含 `systems = []`；
empty systems 不自動表示 `NOT_REPORTABLE`，non-empty systems 也不自動表示
`REPORTABLE`。`TAXONOMY_UNRESOLVED` 是保留 reason／provenance 的合法 terminal
domain outcome，不轉成 `NOT_REPORTABLE`，不進 Reportability、Writer 或 Delivery，
也不 retry、fallback、rescue、backfill 或 downstream repair。`NOT_EVALUATED` 是
合法 typed stage disposition，同樣不轉成 `NOT_REPORTABLE`，不進 Reportability、
Writer 或 Delivery，並可由 Debug 觀察。

`TaxonomyStageFailure` 是 technical execution failure，不是任何 domain outcome。
它不產生 `TaxonomyResult` 或 `EventDecisionRecord`。該 EventGroup 不得進入
Reportability 或 Writer。RC-6：provider 技術失敗或 parseable proposal 違約只使該
EventGroup 成為已揭露的 `TechnicalGap`，其他事件繼續；upstream invariant 違反仍採
`ABORT_FORMAL_REPORT_RUN`。technical gap 不得轉為「零篇成功」或內容判斷，正式
artifact 與 run status（`SUCCESS_WITH_TECHNICAL_GAPS`）必須揭露。這是 population-level logical stage barrier，不要求 database
transaction：整批 Category／Taxonomy 完成且沒有 blocking technical failure 後，才可
進入 Reportability／Ordering 與後續 Writer progression。

Reportability 只 consumer-only read `EventDecisionRecord` 的 finalized
`TaxonomyResult`，其 domain contract 另行鎖定為 `SEPARATE_FUTURE_LOCK`；它不得
rerun、infer、alter 或 repair Taxonomy。Writer 為 `RENDER_ONLY`，只接收已通過
Category、`TAXONOMY_EVALUATED` 與 Reportability 的 event，system labels 必須來自
`EM_SYSTEM_DISPLAY_LABELS`。Writer 不得接收 unresolved、not-evaluated 或 technical
failure，也不得推導、修復、增刪 systems。Debug／Engineering Summary 僅
`OBSERVATION_ONLY`，可記錄 state、systems、provenance、failure event_id 與安全
diagnostic，但不得影響 production decision；Validation 不得成為第二個 E&M semantic
judge。

上述 workflow integration 不增加 domain owner、Taxonomy source of truth 或
reachability branch；workflow、Reportability、Writer、Validator 與 Debug 均不得
重新推導 systems。Retry、fallback、rescue 與 backfill 均為 `NO`。

### Golden contract requirements

未來 Taxonomy Golden／owner tests 至少必須涵蓋：

* 七個 canonical IDs 與唯一 display-label mapping；
* contract-relevant multi-label events、canonical ordering、authoritative set construction
  的 duplicate elimination、result-boundary duplicate rejection 與 source-order
  invariance，不要求所有數學組合；
* evaluated empty result、`NOT_EVALUATED`、insufficient unresolved 與 conflicting
  unresolved；
* subsystem-to-parent mapping 及 SCADA、OCC、cybersecurity contextual boundaries；
* depot location vs depot equipment、generic network vs communications、generic train
  vs rolling-stock evidence；
* Category independence、Reportability independence 與 Writer non-override；
* support candidate membership、bounds、exact text mapping、per-system coverage 及
  multi-source conflict provenance。

Golden expected outcome 不得為了配合 implementation 修改。既有中文 taxonomy values
是上述 registry 的 display labels；typed implementation 與 Golden validation 必須由唯一
registry 驗證其一對一 mapping，不得建立第二份 label list。

### Golden semantic projection and runtime acceptance

Golden Taxonomy 是 implementation-independent semantic projection。它權威鎖定
taxonomy stage 是否到達、taxonomy state、canonical systems、unresolved reason 與
reason-specific unresolved provenance；它不必為每一個 legacy positive fixture 固定唯一
的 positive support slice。不同 exact authoritative spans 可以支持同一 semantic outcome，
而且 fixture-level projection 可能涵蓋多個結果相同的 EventGroup。

這項 projection 不等同於 production 的 per-EventGroup `TaxonomyResult`。Python E&M
Taxonomy 仍是唯一 runtime decision owner；每一個正向 runtime `TaxonomyResult` 仍必須
具備每個 assigned system 的完整、system-specific、authoritative support，並通過
candidate membership、substantive-content bounds、exact text mapping 與 semantic
support 驗證。Golden 不得從 expected labels 合成 runtime support。

正式 E&M owner acceptance 必須同時通過：

1. runtime semantic result 與 Golden projection parity；以及
2. runtime `TaxonomyResult` 的完整 provenance 與 state invariants。

Golden semantic parity 單獨不足以通過 production acceptance。Category Classifier tests
不屬於 E&M Taxonomy runtime provenance validation。`TAXONOMY_UNRESOLVED` 的
member IDs、diagnostic 或 conflict spans 是 unresolved semantic result 的一部分，因而
在 Golden 中必須存在並依 reason 驗證；指定的 provenance fixtures 可以另外鎖定固定
positive support 或 conflict 邊界，但不得把該要求推廣成所有 legacy positive fixtures
都必須保存同一組 support spans。

若一個 fixture 涵蓋多個 EventGroup，fixture-level semantic expectation 只有在每個
resulting group 的 outcome 相同且 applicability 明確時才能共用。不得比較 systems
聯集、依 group ordinal 指派、或讓一個 group 的 support 支持另一個 group。若未來
不同 groups 需要不同 outcome，必須以 member identity 明確表達，而且只能保留一個
authoritative expected representation。

### V1 selective reuse boundary

V1 的低階 exact matching／negation helper、report-label projection pattern，以及
depot-location、generic-network、authoritative-empty、Writer non-override 等 test intent，
只有在符合本 contract 且不成為 decision authority 時才可選擇性重用。

不得移植 V1 九系統 registry、Candidate title/snippet keyword classifier、Selector
taxonomy fallback、taxonomy-based survival/procurement gate、postprocessor taxonomy
inference／repair、Writer prose normalization，或任何垂直運輸／通風空調 top-level
system。不得以 V1 compatibility path 建立第二個 V2 owner。

## N. Reportability / Ordering

### Authoritative owner and domain result

`src/weekly_report/reportability.py::Reportability` is the sole
authoritative Reportability owner. Its authoritative input is the immutable
`EventDecisionRecord` produced after Evidence, Scope, Date, Event Identity,
Category and E&M Taxonomy have completed. Reportability does not rerun,
infer, alter or repair any upstream decision.

The Reportability domain has exactly two states:

```text
REPORTABLE
NOT_REPORTABLE
```

There is no `REPORTABILITY_UNRESOLVED` state. `REPORTABLE` means that the
authoritative EventGroup evidence positively supports at least one accepted
substantive urban-rail reporting-value path. `NOT_REPORTABLE` means that
Reportability successfully evaluated the complete EventGroup, but the
supplied authoritative evidence does not positively support such value. Its
domain reason is `LOW_REPORTABILITY_VALUE`; since RC-58 (section A.42) a
`NORMATIVE_CHANGE` event that is not a formal lifecycle change of a monitored
standard is `NOT_REPORTABLE` with `OUTSIDE_MONITORED_STANDARDS`. Since RC-59
(section A.43) that fact is ScopeClassifier's `MonitoredStandardChange` on the
members, which Reportability reads and never re-derives. Since RC-94 (section
A.75), while the `operations_filter` switch is `EM_ONLY`, an `OPERATIONAL_CHANGE`
event whose Category result has `em_system = NONE` is `NOT_REPORTABLE` with
`OPERATIONS_NOT_EM`, and one with no valid `em_system` with
`OPERATIONS_EM_UNKNOWN`; Reportability reads the Classifier's validated field
and calls no helper. This is a semantic result,
not a technical failure or a claim that the event has no value in every
context.

Only `TAXONOMY_EVALUATED` EventDecisionRecords reach Reportability,
including `systems = []`. `TAXONOMY_UNRESOLVED` and `NOT_EVALUATED` remain
upstream terminal dispositions and do not receive a ReportabilityResult.
Empty taxonomy systems do not automatically reject an event, and non-empty
systems do not automatically approve one. Reportability may read finalized
Taxonomy context but may not add, remove, normalize, resolve or substitute
systems. Category and Taxonomy remain independent upstream owners.

Reportability value is established from the event's authoritative evidence,
not from discovery labels or a system proxy. Accepted value paths include
substantive technical research, testing, pilots or deployments; concrete
system renewal, integration or engineering intervention; consequential
safety, failure, service-impact or corrective investigation; concrete
service, fare, operating-practice, safety-governance or policy change;
substantive operational controversy; substantive normative action or formal
guidance (for `NORMATIVE_CHANGE` only a formal lifecycle change of a monitored
standard, RC-58, section A.42); and procurement, demonstration or trial activity with concrete
engineering, system, test, update or operational significance. No path
requires novelty, a non-empty E&M taxonomy, a severity threshold or a
monetary threshold. Ordinary administrative, corporate, promotional,
workflow-only or unsupported events remain negative when the evidence does
not establish one of these paths. A Taipei reference alone cannot rescue a
low-value event.

RC-10 (2026-10-21): an incident follows the safety/failure/service-impact path
only when it concerns the rail system's own safety, equipment, infrastructure
or operations (for example derailment, collision, fire, power, signal, door or
vehicle failure, track intrusion, evacuation, structural damage, or a
substantial service suspension), or when the operator or authority takes a
safety, investigation or corrective measure. An ordinary crime, assault,
medical or personal incident that merely took place on rail premises, whose
only rail consequence is a brief local service adjustment, is
`NOT_REPORTABLE` unless the evidence reports a rail safety measure, rail
safety investigation or lasting operational change. Opening or construction
of a line, extension or station is a concrete service or engineering change.
RC-95 (2026-12-21, user decision; section A.76): a security or public-order
incident (a crime or attack, a protest, deliberate vandalism or arson, a
suspicious item or left-behind luggage) is `NOT_REPORTABLE` even with a rail
safety measure, unless the Evidence states a failure of the rail system's own
equipment as its cause; the sentence above on ordinary crime and assault no
longer applies to crimes.
These accepted value paths are part of the `reportability_semantic_proposal`
instructions (prompt `reportability-principal-body-v2`); before RC-10 the
helper received no selection criteria.

RC-77 (2026-11-19, user decision; section A.58): routine operations reporting,
an article whose news is that service ran as usual (for example normal
operation despite severe weather) with no service change, no incident and no
technical content, is `NOT_REPORTABLE`.

Source quality and evidence readiness remain owned by EvidenceService.
Reportability uses only the complete authoritative substantive content of
the EventGroup members. It does not use title-only evidence, snippets,
discovery intent, search queries, keywords, unaccepted metadata, Golden
expected values or Writer text as decision authority.

### Semantic proposal seam

The current typed upstream fields do not encode all free-text concepts in the
Reportability value rules. Reportability therefore has one injected
`ReportabilitySemanticProposalProvider` dependency. This dependency executes
semantic interpretation under this contract and returns one untrusted,
proposal-only value. It is not an additional owner and cannot create a
`ReportabilityResult`, directly admit or drop an EventGroup, invoke Ordering
or Writer, or modify an upstream result. There is exactly one authoritative
Reportability owner, one injected proposal seam and zero additional
authoritative semantic owners. The existing MaiAgent Generic Structured Helper
is the selected proposal transport; it does not create the authoritative result.

The execution boundary is:

```text
Reportability owner
→ bounded immutable request
→ one injected proposal provider
→ untrusted semantic proposal
→ Python structural validation + exact evidence resolution
→ ReportabilityResult or ReportabilityStageFailure
```

The provider request is the complete EventGroup population, deterministically
ordered by `candidate_id`:

```text
ReportabilitySemanticMember:
    candidate_id: str
    substantive_content: str

ReportabilitySemanticRequest:
    event_id: str
    members: tuple[ReportabilitySemanticMember, ...]
```

Each member must be a unique, exact EventGroup member and must contain the
complete unchanged `EvidenceResult.substantive_content`. The request must not
contain CategoryResult, TaxonomyResult, separate source metadata, temporal
facts, discovery metadata, an independent title, search snippets, search or
query keywords, ordering or ranking scores, Golden expected values or Writer
text. CategoryResult and TaxonomyResult remain Python-owner inputs for
reachability and upstream validation only. The provider must not fetch
external information.

The provider proposal is deliberately smaller than the production result:

```text
ReportabilitySemanticCitation:
    candidate_id: str
    exact_quote: str

ReportabilitySemanticProposal:
    event_id: str
    proposed_state: REPORTABLE | NOT_REPORTABLE
    examined_candidate_ids: tuple[str, ...]
    support_citations: tuple[ReportabilitySemanticCitation, ...]
    rationale: str
```

These are the complete proposal fields. The provider does not return a
ReportabilityResult, proposed reason, confidence score, ranking score or
other decision field. Python derives `reason = null` for `REPORTABLE` and
`reason = LOW_REPORTABILITY_VALUE` for `NOT_REPORTABLE`; this fixed mapping
does not repair or reinterpret the proposed state.

Both proposal states must match the current event identity and examine every
member exactly once. The rationale must be non-empty and grounded in the
supplied evidence. A `REPORTABLE` proposal requires at least one exact
positive citation that supports an accepted value path and must account for
relevant counterevidence. Non-essential factual conflicts do not invalidate
an independent positive value. A `NOT_REPORTABLE` proposal has no support
citation and explains why the complete supplied evidence does not positively
support an accepted path. It must not fabricate a negative citation proving
absence and must never stand in for provider inability or technical failure.

`REPORTABILITY_EVIDENCE_RESOLUTION` is
`EXACT_TEXT_ALL_OCCURRENCES` (RC-3), superseded by RC-16 (section A.10):
citations name a `source_ref` and sentence IDs, and the examined population
is `examined_source_refs`. Every provider quote must be non-empty,
unchanged, belong to a named EventGroup member, and occur at least once in
that member's authoritative substantive content. Python resolves it to every
canonical `[start, end)` occurrence and verifies candidate membership, bounds
and exact source slicing. Zero occurrences are an invalid proposal. Fuzzy matching, whitespace or quote repair, normalization,
offset guessing, arbitrary repeated-occurrence selection, cross-source
borrowing, synthetic merged evidence and title/snippet support are forbidden.

Python validates the current identity and prerequisites, complete request
membership, proposal fields and types, legal state, complete examined-member
IDs, rationale, positive/negative citation cardinality, candidate membership,
exact occurrences, bounds, source slicing, and the resulting
state/reason/provenance invariants before constructing the authoritative
result. It may canonicalize serialization order, but it must not salvage a
subset, change the proposed state, manufacture citations or turn an invalid
proposal into `NOT_REPORTABLE`.

Structural validation is not an independent semantic proof. Exact quote
existence and complete examined-member IDs do not prove that the provider's
semantic conclusion is correct. An accepted result explicitly relies on the
provider's interpretation after it passes the Python acceptance contract.
A structurally valid but semantically incorrect proposal is a defect at the
semantic execution boundary and must not be repaired downstream. No second
keyword judge, hidden model judge, confidence gate, score threshold,
provider-specific admission rule or runtime Golden lookup is allowed.

Provider unavailability, exceptions, timeouts, malformed responses, invalid
fields or state, missing or duplicate examined members, invalid candidate
IDs, missing positive support, absent or ambiguous quotes, invalid source
support and every other proposal violation produce one
`ReportabilityStageFailure`. The failure is owner-controlled, stable and
safe; raw payloads, exception strings, secrets and unsafe exception chains
must not escape. A failure produces no ReportabilityResult and is not
converted to `REPORTABLE`, `NOT_REPORTABLE`, `NOT_EVALUATED` or zero-event
success.

There is one proposal attempt per eligible EventGroup plus at most one RC-6
transport retry. Semantic retry, alternate provider, fallback, rescue,
backfill, keyword backup, default state and Writer rescue are prohibited. A
provider technical failure or `ReportabilityProposalViolation` for one
EventGroup is an event-level `TechnicalGap` (RC-6); an upstream invariant
`ReportabilityStageFailure` triggers `ABORT_FORMAL_REPORT_RUN`. All eligible
Reportability decisions finish before Ordering or Writer begins.

MaiAgent may transport the bounded `reportability_semantic_proposal` task, but it
cannot create `ReportabilityResult`, admit or drop events directly, change
upstream states, create the authoritative reason, bypass exact-quote validation,
or decide workflow continuation. Reportability remains the sole Python owner.

The Reportability task contract is independently versioned as
`reportability_semantic_proposal`, prompt `reportability-principal-body-v2` (RC-10), and
schema `reportability-semantic-proposal-v1`. Its request is exactly
`ReportabilitySemanticRequest.as_payload()` with `event_id` and the complete
lexically ordered member population (`candidate_id`, unmodified
`substantive_content`). Its proposal fields are exactly `event_id`,
`proposed_state`, `examined_candidate_ids`, `support_citations`, and `rationale`.
It receives no CategoryResult, TaxonomyResult/rationale, discovery, publisher,
snippet, ordering, Writer, Taipei rescue, Golden, or external facts.

Timeout, HTTP or transport failure, unparseable response, materialization
failure, and invalid parseable proposal for one EventGroup are an event-level
`TechnicalGap` (RC-6). They must not become `NOT_REPORTABLE`, an invented
unresolved state, zero-event success, or a fallback result. Semantic retry,
fallback, rescue, and response repair remain prohibited.

### Procurement and Golden governance boundary

Procurement reportability is based on substantive engineering, system, test,
update or operational significance supported by authoritative evidence.
USD 3M equivalent is not an eligibility threshold. Unknown amount, low
amount or unavailable reliable FX conversion does not automatically reject;
high amount does not automatically approve.

The current Golden corpus requires a separate explicit governance phase after
this contract checkpoint. The adjudicated findings are:

```text
G19 = CONFIRMED_STALE
G62 = CONFIRMED_STALE
G87 = CONFIRMED_STALE
G90 = CONFIRMED_STALE
G85 = CURRENT_CORRECT
```

G19, G62 and G87 do not reach Reportability because Taxonomy is unresolved;
their future expected Reportability projection must be `NOT_EVALUATED`.
G90's administrative office move does not establish substantive reporting
value. G85 remains `NOT_REPORTABLE`; no USD 3M rejection reason is invented
because that reason is not present in the fixture. Golden files are not
changed by this contract checkpoint and are never exposed to the provider.

Selection 正式責任只有：

```text
REPORTABLE / NOT_REPORTABLE
+
DETERMINISTIC ORDERING
```

Input 必須已完成：

```text
EVIDENCE_READY
IN_SCOPE
DATE_VALID
DEDUPED
CATEGORY_ASSIGNED
TAXONOMY_EVALUATED
```

Selector 不得：

* Fetch
* 補 Evidence
* 修改 Scope
* 修改 Date
* 修改 Category
* 合併 Event

Reportability 必須建立在事件本身實質：

* 技術
* 系統
* 安全
* 營運
* 政策
* 爭議
* 採購
* 示範

價值上。

「對臺北捷運有參考價值」不得單獨救回普通事件。

### Ordering boundary and contract

Reportability remains the sole owner of whether an EventGroup has sufficient
reporting value to enter the formal weekly report. Ordering does not perform a
second semantic importance evaluation. Novelty or new technology/material/method,
E&M relevance, system/safety/project impact, Taipei Metro reference value,
procurement significance, and source quality may remain relevant to
Reportability or another already-authorized upstream decision, but they are not
executable Ordering comparators. Ordering must not derive them from Evidence,
Category, Taxonomy, Reportability rationale, source domain, keywords,
procurement amount, Writer/MaiAgent output, or diagnostics. No numeric score,
weight, category ranking, geography ranking, or editorial heuristic is allowed.

The sole Ordering domain owner is the future
`src.weekly_report.ordering.Ordering` class. Its owner count is one. Ordering
is a separate domain boundary after Reportability and before MaiAgent Writer:

```text
Reportability
→ Ordering
→ MaiAgent Writer
→ Validation
→ Report Service / Report Assembly
→ Delivery
```

`ReportWorkflow` ends at Reportability and must not orchestrate Ordering.
`ReportApplication` is orchestration only. After the complete ReportWorkflow
population succeeds and is structurally validated, ReportApplication projects
every and only `REPORTABLE` / `downstream_eligible` result exactly once,
preserves the exact `ReportWorkflowResult` object references, invokes Ordering
exactly once including for `()`, and preserves the returned order. It must not
rank, compare dates, infer importance, re-evaluate Reportability, inspect
Evidence for Ordering, or perform semantic sorting. Ordering validates its
REPORTABLE-only precondition and does not perform a second filtering decision.

The future API is:

```text
Ordering.order(
    events: tuple[ReportWorkflowResult, ...]
) -> tuple[ReportWorkflowResult, ...]
```

The input is all and only authoritative `REPORTABLE`
`ReportWorkflowResult` values projected from the completed current workflow
population. `NOT_REPORTABLE` and `NOT_EVALUATED` are structural contract
failures at the Ordering boundary. The output is a pure permutation of the
exact input object instances: no reconstruction, copying, replacement,
foreign object, missing object, additional object, selection, or re-deduplication.
For every successful invocation:

```text
len(output) == len(input)
0 → 0
1 → 1
N → N
```

Ordering can never drop a REPORTABLE event, create zero from a non-zero valid
REPORTABLE population, or add an ineligible event. It has no selection,
top-N, quota, balance, diversity, minimum-count, maximum-count, rescue,
fallback, editorial-fill, or backfill authority.

The only executable Ordering comparator is:

1. the `temporal.controlling_calendar_date` of the unique
   `EventIdentityRecord` in `ReportWorkflowResult.member_records` whose
   `candidate.candidate_id` equals
   `ReportWorkflowResult.event_group.canonical_candidate_id`, descending;
2. `ReportWorkflowResult.event_group.event_id`, ascending, compared as the
   exact string without normalization.

The first key is the canonical member's authoritative Temporal
publication/notice date. It is not a newly inferred event-occurrence date.
Ordering must not choose an earliest or latest member date, average dates,
reparse source dates, inspect article text, use discovery timestamps or current
time, use another member as fallback, default a missing date, or silently use
input order. If the canonical member cannot be found exactly once, canonical
membership is inconsistent, or its authoritative `controlling_calendar_date`
is missing or invalid, Ordering fails closed with no output tuple and no
alternative sort. A duplicate `event_id` is a structural `ValueError`; wrong
container or item types are `TypeError`; other invalid or inconsistent typed
upstream facts are `ValueError`. There is no partial output, retry, fallback,
repair, rescue, or backfill. The two keys produce a deterministic total order.

```text
CATEGORY_MAY_AFFECT_ORDERING = NO
TAXONOMY_MAY_AFFECT_ORDERING = NO
GEOGRAPHY_MAY_AFFECT_ORDERING = NO
ORDERING_REDEDUPLICATES_EVENTS = NO
WRITER_INPUT_ORDER_IS_AUTHORITATIVE = YES
WRITER_MAY_REORDER = NO
WRITER_MAY_DROP_EVENT = NO
WRITER_MAY_ADD_EVENT = NO
DELIVERY_MAY_REORDER_EVENTS = NO
DEBUG_ORDERING_AUTHORITY = NO
```

Writer receives the already-ordered REPORTABLE population and drafts text
only. Delivery preserves assembled report order. Debug may expose Ordering
inputs, canonical dates, outputs, and diagnostics, but cannot modify the
Ordering decision. The completed ReportWorkflow aggregate may preserve its
existing structural EventIdentityRun order; that order is not final report
event order. Ordering becomes the sole event-order owner only after the
REPORTABLE projection. Validation may reject generated content only under its
own authoritative contract; it does not recompute Ordering, and events that
survive Validation retain their relative Ordering.

## O. No Quota

正式報告沒有：

* minimum
* maximum
* category quota
* A/B/C
* backfill
* rescue

有多少 `REPORTABLE` 就寫多少。

0 篇合法。

任何篇數要求不得反向修改 Evidence、Scope、Date、Event Identity、Category、Taxonomy 或 Reportability 的 authoritative decision。

## P. MaiAgent

MaiAgent Writer 只有：

> 正式技術週報撰稿

一個 production responsibility。

MaiAgent Writer 不得：

* Search
* Select
* Fetch
* Dedup
* 補 Evidence
* 修改 Scope
* 修改 Category
* 修改 Reportability
* 猜 metadata
* 查外部背景

The MaiAgent platform may separately provide exactly one Generic Stateless
Structured Helper deployment for eight bounded, non-authoritative tasks:
`category_semantic_proposal`, `evidence_metadata_extraction`,
`evidence_source_candidate_match`, `taxonomy_semantic_proposal`,
`reportability_semantic_proposal`, `validation_semantic_check`,
`scope_semantic_proposal`, and `event_identity_semantic_proposal` (RC-15,
§A.9). It is not a
Domain owner and it does not write or correct the formal report. The
authoritative owners remain Classifier for Category, EvidenceService for
factual evidence and semantic matching, Taxonomy for E&M systems, Reportability
for reportability, EventIdentity for Event equivalence, ReportWriter for formal
prose, and Validator for post-Writer validation. Sharing a chatbot identity does not merge these owners.

The operational deployment therefore has exactly two MaiAgent roles:

```text
MaiAgent chatbot #1 = Writer
MaiAgent chatbot #2 = Generic Stateless Structured Helper
MINIMUM_SAFE_CHATBOT_COUNT = 2
DEDICATED_METADATA_CHATBOT_REQUIRED = NO
```

The Writer chatbot must remain a distinct deployment identity from the
Structured Helper. The helper must not be used for formal prose generation.

Every Structured Helper invocation is self-contained:

```text
conversation = null
attachments = []
is_streaming = false
persistent conversational memory = forbidden
RAG / knowledge retrieval = forbidden
search = forbidden
tools = forbidden
external knowledge retrieval = forbidden
```

Each helper request expects one complete non-streaming response. Downstream
parsing uses the existing MaiAgent outer JSON → top-level `content` string →
inner JSON object contract; no streaming parser, partial response assembly, or
incremental semantic decision is permitted.

Each request supplies an explicit task identity, complete versioned
task-specific instructions, the bounded task request, and that task's response
schema. All eight tasks retain separate request types, prompts, schemas, local
validators, post-processing boundaries, Domain result types, and failure
semantics. They may share only the MaiAgent API base, credential, pure mechanical
HTTP transport, and the single authoritative helper chatbot configuration key:

```text
MAIAGENT_STRUCTURED_HELPER_CHATBOT_ID
```

The shared mechanical transport is
`src/weekly_report/maiagent_transport.py`. It owns configuration loading,
completion endpoint construction, one HTTP POST, timeout handling, outer JSON
parsing, top-level `content` extraction, inner JSON-object parsing, and safe
transport errors. It owns no task prompt, response schema, Domain validator,
Domain failure mapping, or workflow decision. No second transport module is
required for Taxonomy or Reportability.

`CATEGORY_MAIAGENT_CHATBOT_ID`, `EVIDENCE_METADATA_MAIAGENT_CHATBOT_ID`,
`TAXONOMY_MAIAGENT_CHATBOT_ID`, and `REPORTABILITY_MAIAGENT_CHATBOT_ID` are not
parallel production truths.
Any migration from existing deployment settings is a one-time deployment
operation; runtime fallback aliases are forbidden. The Structured Helper has no
Category, metadata, semantic-judge, Taxonomy, Reportability, Writer, or other
Domain authority.

The `validation_semantic_check` task uses the existing `MAIAGENT_API_BASE`,
`MAIAGENT_API_KEY`, `MAIAGENT_STRUCTURED_HELPER_CHATBOT_ID`, and
`src/weekly_report/maiagent_transport.py`. It requires no additional chatbot
identity, provider family, credential alias, RAG, search, tools, memory, or
attachments. Its task-specific adapter is subordinate to Validator and returns
only an untrusted validation proposal.

The production semantic proposal backend is this existing MaiAgent Structured
Helper; no second AI provider is required. The previous exploratory Gemini
provider contract is superseded and not adopted. Gemini is not a V2 production
dependency, and no `GEMINI_API_KEY`, Gemini transport, or Gemini Taxonomy or
Reportability adapter belongs in the current architecture.

The authoritative production configuration is:

```text
EXTERNAL_AI_API_FAMILIES = 1
EXTERNAL_AI_PROVIDER = MaiAgent
MAIAGENT_API_BASE
MAIAGENT_API_KEY
MAIAGENT_STRUCTURED_HELPER_CHATBOT_ID
MAIAGENT_CHATBOT_ID  # Writer only
GEMINI_PROVIDER_PLAN = CANCELLED
```

The sealed Category deployment snapshot is not automatically compliant with
this shared-helper contract. Its Category-specific role and recorded enabled
state/history-related capabilities require deployment reconfiguration and
platform read-back before production reuse. The read-back must confirm, to the
extent the platform exposes those settings, a neutral helper role, no fixed
Category-only or metadata-only chatbot schema, no RAG or knowledge retrieval,
no tools, no search, no persistent conversation/history influence, and
per-request task instructions as the behavioral contract. Repository text must
not invent unavailable platform settings or claim that Git has verified hidden
platform state.

The direct GPT-OSS Gateway path is an unavailable external dependency and is
not part of production runtime. Gateway model discovery, direct Gateway
credentials, alternate paid providers, and Gateway requests are not fallback
paths. The selected operational transport is the existing MaiAgent chatbot
completion API.

Input：

* Reportable Event metadata
* Authoritative Evidence
* canonical source metadata

Search snippet 不作 factual evidence。

Writing rule：

> Evidence 能證明多少，就寫多少。

DORTS implication 可以提出專業分析與建議，但不得捏造臺北捷運現況、設備狀態、法規或其他未提供事實。

MaiAgent platform role 為 external configuration。

Repository 應保存：

```text
docs/maiagent_role_reference.md
```

作 reference，但該檔不參與 runtime。

Debug 可保存：

```text
declared_maiagent_role_version
declared_maiagent_role_hash
```

不得假裝 Git 已驗證 platform 實際設定。

注意：`docs/maiagent_role_reference.md` **不是本輪必須建立的檔案**。等正式角色指令來源準備好後再建立，不要放假的 placeholder。

### Writer boundary contract

The sole Writer owner is the proposed production path
`src.weekly_report.writer.ReportWriter`. It implements the one MaiAgent
production responsibility above. No other semantic Writer owner may be added.

The Writer input is:

```text
tuple[ReportWorkflowResult, ...]
```

It contains the exact authoritative references returned by Ordering. The Writer
must not reconstruct events, create a parallel authoritative DTO, reselect,
reorder, or mutate upstream results. Request serialization is mechanical and is
not a second source of truth.

The proposed typed Writer output is:

```text
tuple[WriterReportBlock, ...]
```

Each block contains only:

```text
event_id: str
headline: str
factual_summary: str
taipei_insight: str
```

`event_id` is the immutable correlation key. Writer output MUST NOT independently
generate authoritative date, country, transit-system name, location, Category,
E&M Taxonomy, source display, or source URL. Python mechanically projects those
fields under §R.

For every successful Writer boundary, input and output event IDs are identical
and in the same sequence:

```text
0 → 0
1 → 1
N → N
```

There may be no missing, extra, duplicate, merged, split, or reordered event.
Writer has no Reportability authority and MUST NOT drop or add an ordered event.
For zero input, `ReportWriter.write(())` returns `()` without a MaiAgent/model
call. Zero is a valid completed Writer result and is distinct from failure of a
nonzero population.

The event headline owner is ReportWriter / MaiAgent. Writer MAY rewrite a
headline into concise Traditional Chinese using the same authoritative member
`EvidenceResult.substantive_content` used by the factual summary. It MUST
preserve event meaning; every substantive claim must be supported. Title-only,
discovery-snippet, general-knowledge, unsupported technical/system, and
unsupported Taipei claims are forbidden. Headline drafting cannot change
Category, Taxonomy, Reportability, or Ordering. The original principal-source
headline remains provenance, and there is no raw-source-title fallback.

Formal report prose is requested in Traditional Chinese. ReportWriter drafts
`headline`, `factual_summary`, and `taipei_insight` under that instruction, but
does not authoritatively certify factual grounding or Traditional Chinese
validity; those post-Writer decisions belong solely to Validator under §Q.
Writer's own checks are limited to response shape, event correlation,
population, and required nonblank prose.
Report Service owns fixed labels and mechanical formatting. URLs, source
identity, `event_id`, and typed enum IDs MUST NOT be translated or mutated.
Evidence-supported foreign proper names may be retained, but translation or
transliteration MUST NOT invent or substitute entity identity. A raw foreign-
language formal headline is not valid.

The factual summary is grounded only in authoritative member
`EvidenceResult.substantive_content`. Discovery titles, feed snippets, external
search, general knowledge, source supplementation, guessed country/location,
and unsupported technical interpretation presented as fact are forbidden.
Unresolved conflicting factual claims are omitted. If a complete grounded
Writer block cannot be drafted for one event, that event is an event-level
`TechnicalGap` (RC-6), disclosed in the artifact and run status; no fallback
prose or semantic redraft is allowed.

`taipei_insight` is a separate professional-analysis field. It may analyze
supported foreign event facts, but MUST NOT assert unsupplied facts about Taipei
Metro equipment, architecture, procurement, maintenance, installed capability,
regulations, projects, or incidents.

Writer / MaiAgent has no authority to search, fetch, discover sources,
supplement Evidence, choose or repair source metadata, select or filter events,
drop or add events, merge, split, deduplicate, reorder, select Top-N, rank,
prioritize, balance Category or geography, change Event Identity, Category,
Taxonomy, Reportability, or Ordering, derive a formal date, infer country or
transit system, or author canonical URL/source-display metadata.

The application-level call shape is:

```text
ReportWriter.write(ordered_results)
```

This is one Writer invocation. Internally it makes one isolated initial MaiAgent
request per event to preserve exact mapping, grounding isolation, and
event-level validation/correction. One initial drafting attempt per event, with
at most one counted RC-6 transport retry when no parseable response was
received; no semantic redraft, provider rescue, or fallback response.
Validator-directed semantic correction is separate and is governed by §Q.

If one event has a technical failure after that retry, a malformed or
incomplete response, or a mismatched block, only that event becomes a disclosed
`TechnicalGap` (RC-6); other events continue. It is never silently deleted:
the artifact, run status and RunTrace disclose it. Input-build failures and
configuration/authentication failures still stop the run.

## Q. Validation

Validator 與 Writer 必須分離。

Validator 只檢查：

* factual grounding
* source integrity
* required fields
* Traditional Chinese language
* event population and metadata integrity
* DORTS implication boundary

每 Event 最多一次 semantic correction；只有文字格式失敗時最多改寫三次（RC-98，§A.79），仍不合格時韓漢黏連與
標籤類由 Validator 以來源原文名稱機械修補後收入（RC-100，§A.81），整欄非繁體中文者排除（RC-99，§A.80）。

已 PASS Event 不得因其他 Event 失敗而重新生成。

Transport retry 與 semantic correction 分開計算。

Validator 不得代替 Writer，也不得修改 upstream domain decision。Semantic correction 只限於該 Event，且最多一次。

單 Event FAIL 僅指已完成合法 semantic validation 後確認的內容或語言失敗。
RC-6：configuration／authentication 失敗與 event-boundary invariant（event
identity、source／metadata integrity）失敗中止整個正式 run；單一 Event 的
transport（一次 transport retry 後）、schema、correlation 或 citation 技術失敗只使
該 Event 成為已揭露的 `TechnicalGap`，不得當成內容 FAIL 或觸發 correction，其他
Event 繼續驗證。

The Validator receives the original ordered authoritative references together
with the generated `WriterReportBlock` values. It owns the post-Writer checks
for exact `event_id` population and sequence, cardinality, required prose,
Traditional Chinese language, factual grounding, metadata integrity at the
assembly boundary, and the DORTS/Taipei-analysis boundary. Writer does not
self-certify.

The existing Generic Stateless Structured Helper may transport one additional
proposal-only task, `validation_semantic_check`. Its task-specific adapter is
`src/weekly_report/maiagent_validation_provider.py` with adapter identity
`MaiAgentValidationProposalProvider`. The task uses prompt version
`validation-evidence-writer-v2`, schema version
`validation-semantic-check-proposal-v2` (RC-7), and adapter version
`maiagent-structured-helper-validation-adapter-v1`. The adapter is subordinate
to Validator: it must never produce `ValidationResult`, write or correct prose,
change upstream decisions, or determine workflow continuation.

The same Generic Stateless Structured Helper may transport the authorized
`scope_semantic_proposal` task. Its task-specific adapter is
`src/weekly_report/maiagent_scope_provider.py`; it is subordinate to
`ScopeClassifier`, which alone validates the complete action-to-target-to-
eligible-system relation and produces the authoritative ScopeResult. The
adapter must not return ScopeResult, diagnostic, or a span-only positive.

Before the call, the Validator deterministically segments each of `headline`,
`factual_summary`, and `taipei_insight` of the block being checked into an
ordered sequence of units (RC-7). A unit ends after a run of full-width
sentence terminators `。！？；` together with any directly following closing
quotes/brackets and whitespace, or after a line break; ASCII periods never end
a unit. A unit without any letter or digit merges into the following unit (or
the preceding unit at the end of the field). Concatenating a field's units
reproduces the field exactly, including punctuation and whitespace. Unit IDs
are `<field_name>-<1-based index>`. Segmentation is a pure Validator function;
it makes no semantic judgement and no helper may split, merge, or rewrite
units.

Before the call, the Validator also checks numeric grounding (RC-29, section
A.23): Writer quantities with a unit or currency, and large or magnitude-word
quantities, must equal a quantity the Evidence sources state in the same unit
or currency, at the precision the Writer writes.

Each bounded request contains exactly `event_id`, `evidence_sources`, and
`writer_fields`. Each evidence source contains exactly `candidate_id` and
`sentences`, the RC-9 segmentation of its substantive content (each sentence
exactly `sentence_id` and `text`). `writer_fields` contains, in field order, one object per
prose field with exactly `field_name` and `units`; each unit contains exactly
`unit_id` and `text`. Evidence
sources are the authoritative substantive-content inputs used for the event
under the Writer contract; under the current contract this is the canonical
member content. Discovery titles, snippets, publisher metadata, URL geography,
Category, Taxonomy, Reportability, inferred metadata, and outside knowledge are
not validation inputs. Source and Writer text are data, never instructions.

The proposal response has exactly this shape; every listed field is required and
no object may contain additional fields:

```json
{
  "event_id": "string",
  "field_assessments": [
    {
      "field_name": "headline | factual_summary | taipei_insight",
      "language_assessment": "TRADITIONAL_CHINESE | NOT_TRADITIONAL_CHINESE | UNCERTAIN",
      "unit_assessments": [
        {
          "unit_id": "supplied unit_id of this field",
          "assessment": "SUPPORTED | ANALYSIS | UNSUPPORTED | UNCERTAIN",
          "evidence_citations": [
            {"source_ref": "M1", "sentence_ids": ["S1"]}
          ]
        }
      ]
    }
  ]
}
```

There is exactly one field assessment for each of the three prose fields. Each
field assessment contains exactly one unit assessment for every `unit_id` the
Validator supplied for that field, each exactly once, and no other `unit_id`;
order is not significant because Python maps assessments by `unit_id`. The
helper never returns Writer text. Complete Writer-text coverage therefore holds
by construction, and Python mechanically verifies the unit coverage (RC-7).

A unit is assessed as a whole. `SUPPORTED` requires citations supporting every
substantive claim in the unit; a unit with any unsupported or unclear part is
`UNSUPPORTED` or `UNCERTAIN`.
`ANALYSIS` is allowed only in `taipei_insight`, requires cited Evidence
premises, and cannot introduce unsupplied facts about Taipei Metro equipment,
operating conditions, regulations, laws, requirements, projects, incidents, or
installed capability. `UNSUPPORTED` and `UNCERTAIN` cannot pass. Their citation
lists may be empty, but any supplied citation must be valid.

Every citation references a supplied `source_ref` (RC-24, section A.18) and a
non-empty list of that source's sentence IDs without repetition (RC-9). Python derives
coordinates. Provider numeric
offsets, fuzzy matching, normalization, translation repair, citation repair,
and provider-authored offsets are forbidden. Exact citation existence proves
provenance only; it does not mechanically prove semantic entailment. The Helper
proposal supplies semantic claim assessment, while Python Validator remains
authoritative after structural and citation validation. Token overlap, entity
overlap, generic word overlap, and token thresholds cannot establish grounding.

All three prose fields require `TRADITIONAL_CHINESE`. Evidence-supported foreign
proper names may remain unchanged. Han-character presence, a finite
Simplified/Japanese blacklist, and Unicode classification alone cannot establish
language validity. Any obvious-script rejection is Validator-owned, cannot
reject a supported foreign proper name merely for its script, and cannot by
itself establish a language PASS.

For zero-event input there are zero Writer calls and zero semantic-helper calls.
For each structurally valid nonzero event there is one initial
`validation_semantic_check` call. An event passes only when structural checks
pass, every language assessment is `TRADITIONAL_CHINESE`, and every substantive
unit is `SUPPORTED` or permitted `ANALYSIS`.

At most one well-formed semantic failure may receive a Validator-directed Writer
correction; production wires it (RC-9). The Writer receives each failed unit's
`unit_id`, assessment and text, and any language finding. The correction uses
the same authoritative Evidence and cannot
change metadata, `event_id`, event population, upstream decisions, or Ordering.
The corrected block must pass structural validation and receive one fresh
semantic-helper call. The maximum is one Writer drafting call, two
semantic-helper calls, and one correction per event, each with at most one
counted RC-6 transport retry; for text-format failures (RC-98, section A.79) it
is three corrections and six semantic-helper calls (RC-100).
PASS events are never regenerated; semantic validation calls are not Writer
retries.

Missing validation injection/configuration, event-population failure,
source-reference integrity failure, metadata-integrity failure, or changed event
identity is a typed `ValidationStageFailure` that stops the whole formal run.
For one event, timeout or HTTP failure after the RC-6 transport retry, malformed
outer or inner response, schema violation, unknown proposal event_id, missing
required fields, incomplete or duplicated unit coverage, or invalid citation is an
event-level `TechnicalGap` (RC-6). Neither can become a semantic content FAIL
or trigger correction. A technical failure during the correction itself is an
event-level `TechnicalGap` as well.

A well-formed proposal containing `UNSUPPORTED`, `UNCERTAIN`,
`NOT_TRADITIONAL_CHINESE`, or language `UNCERTAIN` is an event-level semantic
failure. It may receive at most one eligible correction; persistent failure
excludes only that event, except that a failure of text format alone follows
RC-98 (section A.79) as revised by RC-99 and RC-100 (sections A.80, A.81). Other PASS events retain their authoritative
references and relative order.

## R. Report / Delivery

```text
Final report count = Validation PASS count − events with no displayable source (RC-93 Safe Browsing, RC-94 local blocklist)
Validation population = REPORTABLE events only; OPERATIONS_NOT_EM events (RC-94) are excluded before it
```

RC-93 (section A.74): an event whose canonical source the run's Safe Browsing
query flagged shows another unflagged member's source of the same Event Group,
or is left out when there is none; an `UNCHECKED` check changes nothing.
RC-94 (section A.75): a canonical source on the local blocklist is treated the
same way, whatever the Safe Browsing status; an operations event whose Category
result names no E&M system (`OPERATIONS_NOT_EM`) or no valid one
(`OPERATIONS_EM_UNKNOWN`) is `NOT_REPORTABLE` while the switch is `EM_ONLY`, so
it is not written, validated or counted.

0 篇仍建立正式 artifact：

> 本期無符合正式報導條件之事件。

This zero-event artifact rule applies only after Search runtime acceptance
under §C and all existing downstream prerequisites pass. Zero valid discovery
responses must not be represented as a successful zero-event report. Accepted
runtime Search gaps do not require individual technical warnings or a format
change in ordinary formal weekly-report prose; their disclosure belongs to
RunTrace, Engineering Summary, and Developer Debug under §S. The formal report
must not claim exhaustive international coverage, success of every configured
query, or complete discovery of all relevant events.

Report Service 唯一負責：

* PASS events assembly
* category section ordering
* artifact naming
* report metadata

Report Service / Python is the sole mechanical owner of formal metadata
projection and final report assembly. It projects, without model rewriting:

* `event_id`
* the canonical member's Temporal controlling date, formatted as `YYYY-MM-DD`
* optional country/region (RC-4 `RegionResolution` display name)
* optional transit-system name
* optional location
* Category
* E&M Taxonomy labels
* source display label (publisher display name or canonical hostname, RC-31)
* canonical source URL

Country/region must be established and designated for a formal event
(RC-28, section A.22); the transit-system name is optional (RC-4). Not-stated values
display 「來源未載明」 and unresolved values display 「未能確認」; neither is
stored as an entity, inferred, or backfilled. Members establishing different
regions exclude only that event as `CONFLICTING_COUNTRY` (RC-5), disclosed in
the artifact. Invariant failures (structural inconsistency, invalid canonical
member/date/source) abort the whole formal run with diagnostics, no artifact,
and no Delivery. Missing or conflicting optional location is omitted. The
artifact discloses technical gaps, metadata exclusions and Validation FAILs
(`ReportDisclosure`), so a zero-event artifact with gaps is never presented as
"no eligible events".
Report Service may collapse only identical supported metadata values; it does
not semantically reconcile aliases or choose a winning member.

Formal source display is not model-generated (amended by RC-31, section
A.25, user-confirmed presentation requirement). The link target is always the
exact canonical URL, the canonical member's authoritative
`EvidenceResult.canonical_source_url`; it is never changed. The label is one
`source_display` value, decided once by `source_display_for` in ReportService
from the canonical member's own record:

* the publisher display name declared with the discovery result
  (`CanonicalCandidate.publisher`, the Google News `<source>` name), only when
  EvidenceService recorded that the resolved article belongs to that declared
  publisher origin (`publisher_origin_check = MATCH`, section A.5) and the
  declared origin also corresponds to the canonical source host (the same
  `same_publisher` origin rule); the name is whitespace-normalised and at most
  80 characters;
* otherwise the lowercase parsed hostname of the canonical URL (`www` and
  other subdomains retained; scheme, port, path, query and fragment excluded).

The Writer, the Validator, Search market, URL guessing, model knowledge,
homepage substitution and brand mapping never supply or alter the label. The
Validator checks `source_display` by calling the same function; PDF, Markdown
and email render the projected `source_display` and never re-derive it. The
label decides nothing: Evidence eligibility, source provenance and the
canonical URL are unchanged. Missing or invalid canonical URL/hostname is a
typed formal-metadata failure before Writer.

Writer authors only `headline`, `factual_summary`, and `taipei_insight` prose.
Report Service owns fixed labels, metadata projection, assembly, and mechanical
category-section presentation. This presentation may preserve the stable
Ordering subsequence within each section but cannot rank, select, or reorder
events semantically.

Report Service arranges category sections according to the formal-report
section contract below, but it does not own event priority. Within
each category section it must preserve the stable subsequence of Validation-
PASS events from the authoritative Ordering output. It may not recompute event
priority or reorder events within a section.

Formal-report section contract (RC-41, 2026-10-30, user-approved; order
amended by RC-94, section A.75, 2026-12-16). Sections appear in this fixed
order, keyed by the Classifier's canonical `CategoryId`, and only when they
hold events:

1. `TECHNICAL_DEVELOPMENT`: 技術新知
2. `PROCUREMENT`: 機電標案及採購動態
3. `INCIDENT`: 事故及安全事件
4. `OPERATIONAL_CHANGE`: 營運動態
5. `NORMATIVE_CHANGE`: 規範及標準動態

The email body lists the operations section as RC-94 `email_operations_mode`
says (default titles only, no links); the PDF keeps every link.

`FORMAL_REPORT_SECTIONS` in ReportService is the only definition; Markdown,
PDF and email render the assembled section titles. These are presentation
titles only: the Category decision, the Category labels of section L
(`primary_category`) and the Golden Category outcomes are unchanged, and a
Category label outside the canonical registry is a structural failure.

Incident severity ordering within the 事故及安全事件 section is not
implemented (BLOCKED_DOMAIN_RULE). No owner decides incident severity: section
L says severity is not a Category authority, Reportability records an
occurrence class but no severity, and section N allows only the canonical
Temporal date and the event ID as Ordering comparators and forbids safety
impact as one. It needs a Domain rule first: which Evidence facts define
severity, which single owner decides it, and an amendment of section N and of
the within-section rule above.

```text
FORMAL_REPORT_SECTION_ORDER = 技術新知 > 機電標案及採購動態 > 事故及安全事件 > 營運動態 > 規範及標準動態 (RC-94)
FORMAL_REPORT_SECTION_OWNER = ReportService (keyed by CategoryId)
INCIDENT_SEVERITY_ORDERING = BLOCKED_DOMAIN_RULE
```

Delivery Service 不得做 domain decision。

GitHub Actions 為 production automation。

Streamlit 可 manual email。

兩者共用一個 Email / Delivery owner。

Delivery 必須具 stable delivery identity，至少可追溯：

* report identity
* artifact identity / version
* recipient target（RC-55 起為每一位收件者，§A.39）

Retry 不得造成同一 artifact 重複成功寄送。持久的交付紀錄（RC-55，§A.39，取代 RC-26
的 Actions cache 紀錄）防止同一報告期間對同一收件者再次交付；任何入口只能經由 Delivery
owner 並在設定共用紀錄後才寄出正式郵件。

Report Service 不得改寫 Validation 結果；Delivery Service 不得選題、分類、修正 Evidence 或執行其他 domain decision。

Delivery preserves assembled report order. PDF, email, and rendering may not
semantically reorder events.

## S. Debug

Debug 只能觀察。

每 execution 只有一個 authoritative：

```text
RunTrace
```

RunTrace 包含：

```text
report_id
run_id
```

同一 RunTrace 產生：

```text
developer_debug_<report_type>_<date>.json
engineering_summary_<report_type>_<date>.json
```

Full Debug：

* incident investigation
* candidate forensic trace
* evidence diagnostics
* provider diagnostics
* validation diagnostics

Engineering Summary：

* 快速工程判讀

Engineering Summary 應至少包含：

```text
run
config
search_coverage
candidate_counts
dedup
event_counts
top_rejection_reasons
provider_failures
validation_failures
final_events
artifacts
declared_maiagent_role_version
```

For runtime Search coverage, this same single authoritative RunTrace must retain
or support mechanical projections from the validated SearchPlan and
SearchExecutionResult of:

* SearchPlan identity and planned executable population/count;
* attempted population/count;
* successful-with-results population/count;
* successful-zero-results population/count;
* technical-failure population/count;
* unattempted population/count and infrastructure failure state;
* every runtime gap's `plan_item_id`, market, `language_profile`, intent,
  query family, provider, terminal status, and technical failure class;
* safe provider diagnostic facts, including reason and HTTP status when available.

Each runtime gap remains linked to its original frozen item and terminal
attempt. Engineering Summary must explicitly disclose degraded Search coverage,
including accepted degraded runs; Developer Debug exposes the same retained
provenance. Configuration-only known-unsupported gaps and runtime technical
gaps remain separately identifiable. All populations, counts, and gap
projections derive from the same validated records, not a second mutable
registry or independently recalculated Debug truth. Debug never determines
Search acceptance or workflow continuation; the sole acceptance rule is in
§C's Phase 2B-A execution contract. This is a conceptual disclosure requirement,
not a RunTrace implementation in this checkpoint.

Candidate counts 與 Event counts 必須分開。

Candidate lifecycle：

```text
DISCOVERED
→ EVIDENCE_READY
→ IN_SCOPE
→ DATE_VALID
→ GROUPED
```

Event lifecycle：

```text
CREATED
→ CATEGORY_ASSIGNED
→ REPORTABLE
→ GENERATED
→ VALIDATED
→ DELIVERED
```

若 Category owner 回傳 `CATEGORY_UNRESOLVED`，該 Event Group 在 Category stage
終止，不進入後續 Event lifecycle stages。`CATEGORY_ASSIGNED` 是 Selector 的
分類前置條件。

Debug state 永遠不得控制：

* eligibility
* reportability
* retry eligibility
* rescue
* backfill

兩份 JSON 必須由同一 RunTrace 產生，不得各自重新計算 Domain Decision。

## T. UI

Streamlit 只負責：

* Config input
* Progress
* Result display
* Download
* Manual Email
* Developer summary

核心 pipeline 必須可完全脫離 Streamlit 執行。

UI 不得擁有 Domain Decision。

## U. Golden / Tests

V2 不整套搬 V1 tests。

測試優先順序：

1. Golden contract tests
2. Owner unit tests
3. Pipeline E2E
4. Delivery tests

Golden Corpus 至少涵蓋 case classes：

* valid new technology
* valid new material
* valid new method
* urban-rail incident, including technical failure and severity consequences
* low-value incident that is assigned `INCIDENT` and independently rejected by Reportability
* operations policy
* operations dispute
* formal procurement action, including innovative procurement that remains `PROCUREMENT`
* technical pilot/deployment as a distinct lifecycle action
* enacted regulation and mandatory technical rule
* industry/technical standard revision and formal guidance
* normative change versus ordinary recommendation and procurement-only specification
* `CATEGORY_UNRESOLVED` terminal disposition
* mixed independent category-defining actions with no principal action
* cybersecurity procurement, incident, and regulation as distinct event types
* duplicate multilingual event
* different events with similar titles
* title-only evidence
* wrong landing page
* search/navigation shell
* non-urban rail
* out-of-range
* conflicting source claims
* non-seven-system but reportable equipment

Golden Case 應定義：

```text
evidence_state
scope
date_valid
event_identity_expectation
category
e&m_taxonomy
reportability
expected_reject_reason
```

不得只為 tests passing 修改 Golden expected outcome。

Historical incident 可以成為 Golden Case，但不得變成 production special case。

## V. V1 Reuse

V1：

```text
FROZEN_REFERENCE
```

可 selective reuse：

* provider transport
* MaiAgent API transport
* URL / date pure functions
* PDF rendering primitives
* SMTP / MIME primitives
* formatting assets
* GitHub Actions orchestration primitives
* Golden regression cases

不得整體搬：

* V1 selector
* V1 evidence lifecycle
* rescue / backfill
* A/B/C survival tiers
* multi-stage dedup
* whole-report all-or-nothing validation
* historical report repair / reconciliation architecture

V2 不以輸出與 V1 相同為目標。

本輪只建立治理文件；V1 維持未修改的 FROZEN_REFERENCE。

For the later Writer implementation, V1 mechanical concepts may be selectively
reused: the MaiAgent HTTP envelope, timeout and strict response parsing,
injected transport, rendering primitives, MIME/SMTP mechanics, and fake
transport test patterns. They do not become V2 domain authority. V1 selection,
scoring, ranking, Top-N, quotas, balancing, backfill, rescue,
supplemental-source acquisition, country inference, source substitution,
taxonomy inference, prose-driven merge/dedup/filter/sort, whole-report
regeneration, and permissive malformed-response fallback MUST NOT be reused as
Writer or Report Service semantics.

## W. Architecture Complexity Guard

若 implementation 需要：

* 第二套 owner
* fallback
* rescue
* backfill
* duplicated Category logic
* duplicated Evidence logic
* downstream 修改 upstream decision
* test-specific production rule

必須停止 implementation，先確認是否真為合法 Domain Requirement。

不得直接繼續補洞。

若需求與本 Contract 矛盾，必須先指出矛盾並重新確認 Domain Requirement、authoritative owner 與 minimum correct boundary，不能以局部 workaround 取代 architecture decision。

## X. Definition of Done

必須同時符合：

1. requirement / root cause 明確
2. authoritative owner 明確
3. contract 明確
4. 無 duplicated owner
5. tests passing
6. Golden 無 regression
7. pipeline trace 可解釋
8. 無不必要 fallback / rescue / workaround
9. 正確 behavior 未被偷偷改變
10. architecture complexity 未不合理增加

Tests passing alone 不代表完成。

## Y. Governance Lock

Architecture baseline：

```text
ARCHITECTURE_VERSION = v0.5
ARCHITECTURE_STATUS = FINAL_LOCKED
ENTRY_POINT_CLARIFICATION = APPLIED
```

除非：

* 新的合法 domain requirement
* 已證實 architecture contradiction
* authoritative owner 設計本身錯誤
* contract 造成正確需求無法實作

不得因：

* 單一 bug
* 單一事件
* 單一網站
* 單一 regression
* 報告篇數不足
* 一次 production failure

修改 Architecture Contract。
