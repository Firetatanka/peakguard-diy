import unittest
from grok_feedback import CONSENT, apply_proposal, eligible

OLD = "Die Demo startet nach dem Öffnen der App."
NEW = "Die Demo startet sofort nach dem Öffnen der App."

class ProposalTests(unittest.TestCase):
    def issue(self, body):
        return {"action": "opened", "issue": {"state": "open", "title": "Frage zur Demo", "body": body}}

    def test_explicit_consent(self):
        self.assertIsNotNone(eligible(self.issue(CONSENT + "\nIn der Demo fehlt eine Erklärung.")))
        self.assertIsNone(eligible(self.issue("Ohne Zustimmung.")))
        self.assertIsNone(eligible(self.issue("> " + CONSENT)))

    def test_sensitive_inputs_skipped(self):
        for value in ("192.168.3.5", "pilot@example.org", "Bearer TestToken", "https://example.org"):
            self.assertIsNone(eligible(self.issue(CONSENT + "\n" + value)))

    def test_only_one_known_paragraph(self):
        proposal = {"summary": "Hinweis", "old": OLD, "new": NEW}
        self.assertEqual(apply_proposal(OLD + "\n", proposal), NEW + "\n")
        for doc in (OLD + "\n" + OLD, "Ein anderer Dokumentinhalt."):
            with self.assertRaises(ValueError):
                apply_proposal(doc, proposal)

    def test_markup_and_multiline_rejected(self):
        for bad in ("<script>Hier steht ein ausreichend langer Text.</script>",
                    "Ein langer Text zum Link https://example.com",
                    "Eine lange Erklärung.\nUnd dann neuer Absatz."):
            with self.assertRaises(ValueError):
                apply_proposal(OLD, {"summary": "Hinweis", "old": OLD, "new": bad})

    def test_no_patch_for_code_issue(self):
        self.assertIsNone(apply_proposal(OLD, {"summary": "Manuell prüfen", "old": None, "new": None}))

if __name__ == "__main__":
    unittest.main()
