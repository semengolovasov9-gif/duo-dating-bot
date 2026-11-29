import os
import tempfile
import unittest

DB_FILE = os.path.join(tempfile.gettempdir(), "duo_database_ci_test.sqlite")
os.environ["DUO_DB_PATH"] = DB_FILE

import database as db


class DatabaseMatchingTests(unittest.TestCase):
    def setUp(self):
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)
        db.init_db()
        db.save_profile(1, "Alice", 25, "Ж", "Berlin", "М", "❤️ Серьёзные отношения", "", "")
        db.save_profile(2, "Bob", 27, "М", "Berlin", "Ж", "❤️ Серьёзные отношения", "", "")
        db.save_profile(3, "Charlie", 27, "М", "Hamburg", "Ж", "❤️ Серьёзные отношения", "", "")
        db.save_profile(4, "Dave", 27, "М", "Berlin", "Ж", "🤝 Дружба", "", "")

    def test_city_and_purpose_filters_are_exact_case_insensitive(self):
        results = db.get_candidates(1, 18, 30, city="berlin", purpose="❤️ Серьёзные отношения")
        self.assertEqual([p["user_id"] for p in results], [2])

    def test_profile_delete_cleans_matching_data(self):
        db.add_like(1, 2)
        db.add_skip(1, 3)
        db.delete_profile(1)
        self.assertIsNone(db.get_profile(1))
        self.assertEqual(db.get_candidates(2, 18, 100, city="Berlin", purpose="❤️ Серьёзные отношения"), [])

    def test_age_filter(self):
        results = db.get_candidates(1, 26, 28, city="Berlin", purpose="❤️ Серьёзные отношения")
        self.assertEqual([p["user_id"] for p in results], [2])


if __name__ == "__main__":
    unittest.main()
