"""RC-95 (section A.76) Reportability boundary Golden: security and public-order incidents.

A crime or attack, a protest or deliberate vandalism, and a suspicious or
left-behind item are NOT_REPORTABLE; the Category stays INCIDENT. The cases run
through the production Classifier and Reportability owners with scripted
helper replies (as the Category boundary Golden does), so they lock Python's
handling of the principal occurrence, not the model's judgment.
"""

from __future__ import annotations

import json
import unittest
from dataclasses import replace

from src.weekly_report.classifier import Classifier
from src.weekly_report.contracts import (
    LOW_VALUE_OCCURRENCES,
    CategoryState,
    ReportabilityOccurrence,
    ReportabilityReason,
    ReportabilityState,
)
from src.weekly_report.maiagent_reportability_provider import (
    MAIAGENT_REPORTABILITY_RESPONSE_SCHEMA,
    PROMPT_VERSION,
    REPORTABILITY_INSTRUCTIONS,
)
from src.weekly_report.reportability import Reportability
from tests.test_classifier_golden import GOLDEN, _GoldenSemanticOracle, _materialize_groups, _materialize_record
from tests.test_reportability_owner import _Provider, _decision
from tests.test_reportability_rc27 import _reply

MANIFEST = json.loads((GOLDEN / "reportability_boundary_manifest.json").read_text(encoding="utf-8"))
OCCURRENCE = "SECURITY_OR_PUBLIC_ORDER_INCIDENT"


def _fixture(entry):
    return json.loads((GOLDEN / entry["file"]).read_text(encoding="utf-8"))


class ReportabilityBoundaryGoldenTests(unittest.TestCase):
    def test_manifest_is_isolated_from_the_locked_population(self):
        locked = json.loads((GOLDEN / "manifest.json").read_text(encoding="utf-8"))
        boundary = json.loads((GOLDEN / "category_boundary_manifest.json").read_text(encoding="utf-8"))
        ids = [entry["case_id"] for entry in MANIFEST["cases"]]
        self.assertEqual(ids, ["G135", "G136", "G137"])
        self.assertEqual(MANIFEST["case_count"], len(ids))
        self.assertTrue(MANIFEST["category_acceptance_population_excluded"])
        self.assertTrue(set(ids).isdisjoint(entry["case_id"] for entry in locked["cases"]))
        self.assertTrue(set(ids).isdisjoint(entry["case_id"] for entry in boundary["cases"]))

    def test_security_incidents_stay_incidents_and_are_not_reportable(self):
        for entry in MANIFEST["cases"]:
            fixture = _fixture(entry)
            expected = fixture["expected"]
            with self.subTest(case_id=entry["case_id"]):
                self.assertEqual(fixture["case_id"], entry["case_id"])
                self.assertEqual(expected["reportability"], "NOT_REPORTABLE")
                self.assertEqual(expected["reportability_principal_occurrence"], OCCURRENCE)
                records = tuple(_materialize_record(candidate) for candidate in fixture["candidates"])
                groups = _materialize_groups(fixture, records)
                self.assertEqual(len(groups), 1)
                category = Classifier(_GoldenSemanticOracle(expected, "INCIDENT_OR_FAILURE")).classify(groups[0], records)
                self.assertIs(category.category_state, CategoryState.CATEGORY_ASSIGNED)
                self.assertEqual(category.primary_category_id.value, "INCIDENT")

                body = fixture["candidates"][0]["source_content"]
                decision = replace(_decision(groups[0], {"C1": body}), category_result=category)
                # Whatever state the helper proposes, Python applies the class.
                for proposed in ("REPORTABLE", "NOT_REPORTABLE"):
                    reply = _reply(groups[0], OCCURRENCE, state=proposed)
                    result = Reportability(_Provider(reply)).evaluate(decision)
                    self.assertEqual(result.reportability_state, ReportabilityState.NOT_REPORTABLE)
                    self.assertEqual(result.reportability_reason, ReportabilityReason.LOW_REPORTABILITY_VALUE)
                    self.assertTrue(result.provenance.rationale.startswith(f"[{OCCURRENCE}]"))

    def test_an_incident_the_evidence_attributes_to_equipment_failure_is_still_judged(self):
        # The exception: the helper names INCIDENT_OR_FAILURE, not the security
        # class, when the evidence states a failure of the rail system's own equipment.
        fixture = _fixture(MANIFEST["cases"][0])
        records = tuple(_materialize_record(candidate) for candidate in fixture["candidates"])
        group = _materialize_groups(fixture, records)[0]
        decision = _decision(group, {"C1": fixture["candidates"][0]["source_content"]})
        result = Reportability(_Provider(_reply(group, "INCIDENT_OR_FAILURE"))).evaluate(decision)
        self.assertEqual(result.reportability_state, ReportabilityState.REPORTABLE)

    def test_the_class_is_a_python_low_value_class_in_the_schema_and_prompt(self):
        self.assertIn(ReportabilityOccurrence(OCCURRENCE), LOW_VALUE_OCCURRENCES)
        field = MAIAGENT_REPORTABILITY_RESPONSE_SCHEMA["properties"]["principal_occurrence"]
        self.assertEqual(set(field["enum"]), {item.value for item in ReportabilityOccurrence})
        self.assertEqual(PROMPT_VERSION, "reportability-principal-body-v13")
        text = "\n".join(REPORTABILITY_INSTRUCTIONS)
        for phrase in (
            "A security or public-order incident is NOT_REPORTABLE whatever its injuries, damage, service suspension, police response or rail safety measure",
            "a crime or an attack on people",
            "a protest, or deliberate vandalism, graffiti or arson",
            "a suspicious package, suspicious item or abandoned or left-behind luggage",
            "The only exception is when the evidence itself states that a failure of the rail system's own equipment",
            "SECURITY_OR_PUBLIC_ORDER_INCIDENT",
        ):
            self.assertIn(phrase, text)
        # The earlier ordinary-crime wording no longer offers a safety-measure exception for security incidents.
        self.assertNotIn("An ordinary crime, assault, medical or personal incident", text)


if __name__ == "__main__":
    unittest.main()
