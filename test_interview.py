import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as kk


class InterviewPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        kk.DB = Path(self.tmp.name) / "test.db"
        kk.init()
        self.client = kk.app.test_client()
        response = self.client.post("/api/drafts", json={
            "consent": True, "transcript": "I shape clay by hand.",
            "craft": "Traditional pottery", "artisan": "Test artisan"
        })
        self.assertEqual(response.status_code, 201)
        self.draft_id = response.get_json()["id"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_answer_is_saved_and_adaptive_followup_is_returned(self):
        response = self.client.post(f"/api/drafts/{self.draft_id}/answer", json={
            "question": "Where do you find clay?", "answer": "I select clay by its moisture and feel."
        })
        data = response.get_json()
        self.assertTrue(data["saved"])
        self.assertTrue(data["next"]["adaptive"])
        self.assertIn("feel", data["next"]["question"])
        with closing(kk.conn()) as db:
            row = db.execute("SELECT answers_json FROM knowledge WHERE id=?", (self.draft_id,)).fetchone()
        self.assertIn("moisture", row["answers_json"])

    def test_retry_does_not_duplicate_answer(self):
        payload = {"question": "How do you prepare clay?", "answer": "I knead the clay."}
        first = self.client.post(f"/api/drafts/{self.draft_id}/answer", json=payload).get_json()
        retry = self.client.post(f"/api/drafts/{self.draft_id}/answer", json=payload).get_json()
        self.assertFalse(first.get("duplicate", False))
        self.assertTrue(retry["duplicate"])
        self.assertEqual(retry["answer_count"], 1)

    def test_dictation_corrections_update_the_saved_answer(self):
        url = f"/api/drafts/{self.draft_id}/answer"
        self.client.post(url, json={"question": "How do you prepare clay?", "answer": "I knead it."})
        revised = self.client.post(url, json={
            "question": "How do you prepare clay?", "answer": "I knead it until the moisture feels even."
        }).get_json()
        self.assertFalse(revised["duplicate"])
        self.assertEqual(revised["answer_count"], 1)
        with closing(kk.conn()) as db:
            row = db.execute("SELECT answers_json FROM knowledge WHERE id=?", (self.draft_id,)).fetchone()
        self.assertIn("moisture feels even", row["answers_json"])

    def test_consent_is_required(self):
        response = self.client.post("/api/drafts", json={"transcript": "A story", "consent": False})
        self.assertEqual(response.status_code, 400)

    def test_approved_guide_remains_searchable_for_learners(self):
        self.client.post(f"/api/drafts/{self.draft_id}/answer", json={
            "question": "How do you shape clay?", "answer": "I shape the clay slowly by hand."
        })
        updated = self.client.post(f"/api/drafts/{self.draft_id}/guide", json={
            "title": "Hand-shaped pottery", "materials": "Clay", "steps": "Shape clay slowly by hand.",
            "precautions": "Not documented."
        })
        self.assertEqual(updated.status_code, 200)
        approved = self.client.post(f"/api/drafts/{self.draft_id}/approve")
        self.assertEqual(approved.get_json()["status"], "approved")
        guides = self.client.get("/api/knowledge?q=pottery").get_json()
        self.assertEqual(len(guides), 1)
        answer = self.client.post("/api/ask", json={"question": "How do artisans shape clay?"}).get_json()
        self.assertEqual(answer["mode"], "approved_record_match")
        self.assertIn("slowly by hand", answer["answer"])

    def test_health_does_not_probe_ollama(self):
        with patch("app.urllib.request.urlopen", side_effect=AssertionError("health must not wait on Ollama")):
            response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
