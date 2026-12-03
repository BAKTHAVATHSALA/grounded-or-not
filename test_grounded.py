"""Tests for the groundedness checker."""

import unittest

from grounded import check, missing_facts

POLICY = (
    "Customers may return unused items in their original packaging within 30 days "
    "of purchase for a full refund. "
    "Proof of purchase or an order receipt is required for all returns. "
    "Original shipping fees are non-refundable. "
    "Approved refunds are issued to the original payment method within 5 to 7 business days. "
    "Sale and clearance items are final sale and cannot be returned."
)


class TestGroundedCore(unittest.TestCase):
    """Core cases required by the brief: supported, unsupported, and mixed."""

    def test_supported_answer(self):
        answer = (
            "Unused items can be returned within 30 days of purchase for a full refund. "
            "Returned items must be in their original packaging."
        )
        verdicts = [v.verdict for v in check(POLICY, answer)]
        self.assertEqual(verdicts, ["SUPPORTED", "SUPPORTED"])

    def test_unsupported_answer(self):
        answer = (
            "We cover free return shipping on every order. "
            "You will also receive a 10% discount code for your next visit."
        )
        verdicts = [v.verdict for v in check(POLICY, answer)]
        self.assertEqual(verdicts, ["UNSUPPORTED", "UNSUPPORTED"])

    def test_in_between_answer(self):
        answer = (
            "You can return unused items in their original packaging within 30 days of purchase. "
            "We will email you a prepaid return shipping label automatically."
        )
        verdicts = [v.verdict for v in check(POLICY, answer)]
        self.assertEqual(verdicts, ["SUPPORTED", "UNSUPPORTED"])


class TestGroundedStretches(unittest.TestCase):
    """Stretch cases: contradictions (number, negation) and missing required facts."""

    def test_contradicted_number(self):
        answer = "You can return unused items in their original packaging within 60 days of purchase."
        verdicts = check(POLICY, answer)
        self.assertEqual([v.verdict for v in verdicts], ["CONTRADICTED"])
        self.assertIn("60", verdicts[0].reason)

    def test_contradicted_negation(self):
        answer = "Original shipping fees are refunded."
        verdicts = check(POLICY, answer)
        self.assertEqual([v.verdict for v in verdicts], ["CONTRADICTED"])
        self.assertIn("Negation", verdicts[0].reason)

    def test_missing_required_facts(self):
        answer = "You can return unused items within 30 days of purchase for a full refund."
        missing = missing_facts(
            answer,
            required=["30 days", "original packaging", "receipt is required"],
        )
        self.assertEqual(missing, ["original packaging", "receipt is required"])


class TestKnownLimitations(unittest.TestCase):
    """Documented failures from probing unseen answers (see README)."""

    @unittest.expectedFailure
    def test_paraphrase_with_synonyms(self):
        answer = "Buyers can send back unopened merchandise inside 30 days to get their money back."
        self.assertEqual([v.verdict for v in check(POLICY, answer)], ["SUPPORTED"])

    @unittest.expectedFailure
    def test_spelled_out_number_contradiction(self):
        answer = "You can return unused items in their original packaging within sixty days of purchase."
        self.assertEqual([v.verdict for v in check(POLICY, answer)], ["CONTRADICTED"])


if __name__ == "__main__":
    unittest.main()
