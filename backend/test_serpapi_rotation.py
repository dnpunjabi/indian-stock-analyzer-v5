import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from backend.catalyst_scraper import fetch_latest_news_for_query
from backend.llm_config import (
    clear_serpapi_key_state,
    get_serpapi_keys_pool,
    mark_serpapi_key_failed,
)
from backend.main import encode_key, get_serpapi_keys_pool as main_get_serpapi_keys_pool


class TestSerpApiKeyBank(unittest.TestCase):
    def setUp(self):
        clear_serpapi_key_state()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "watchlist_database.db")
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS alert_settings (key TEXT PRIMARY KEY, value TEXT)"
        )
        conn.commit()
        conn.close()

    def tearDown(self):
        clear_serpapi_key_state()
        self.tmpdir.cleanup()

    def test_aggregates_env_and_decoded_db_keys(self):
        encoded_db = encode_key(json.dumps(["db_key_one_123456", "env_key_one_123456"]))
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT OR REPLACE INTO alert_settings (key, value) VALUES ('serpapi_api_key', ?)",
            (encoded_db,),
        )
        conn.commit()
        conn.close()

        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("SERPAPI_API_KEY")}
        clean_env.update({
            "DATABASE_DIR": self.tmpdir.name,
            "SERPAPI_API_KEY": "env_key_one_123456",
            "SERPAPI_API_KEY_2": "env_key_two_123456, env_key_three_123456",
        })
        with patch.dict(os.environ, clean_env, clear=True):
            keys = get_serpapi_keys_pool()
            main_keys = main_get_serpapi_keys_pool()

        expected = [
            "env_key_one_123456",
            "env_key_two_123456",
            "env_key_three_123456",
            "db_key_one_123456",
        ]
        self.assertEqual(keys, expected)
        self.assertEqual(main_keys, expected)
        self.assertTrue(all(not k.startswith("b64_") for k in main_keys))

    def test_cooldown_and_blacklist_skip_failed_keys(self):
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("SERPAPI_API_KEY")}
        clean_env.update({
            "DATABASE_DIR": self.tmpdir.name,
            "SERPAPI_API_KEY_1": "serp_key_alpha_1111",
            "SERPAPI_API_KEY_2": "serp_key_beta_2222",
            "SERPAPI_API_KEY_3": "serp_key_gamma_3333",
        })
        with patch.dict(os.environ, clean_env, clear=True):
            mark_serpapi_key_failed("serp_key_alpha_1111", 429)
            mark_serpapi_key_failed("serp_key_beta_2222", 401)
            active = get_serpapi_keys_pool()
            self.assertEqual(active, ["serp_key_gamma_3333"])

            # include_cooldown=True still returns all configured keys
            all_keys = get_serpapi_keys_pool(include_cooldown=True)
            self.assertEqual(
                all_keys,
                ["serp_key_alpha_1111", "serp_key_beta_2222", "serp_key_gamma_3333"],
            )

            # Saving/clearing restores the key
            clear_serpapi_key_state(["serp_key_alpha_1111"])
            self.assertEqual(
                get_serpapi_keys_pool(),
                ["serp_key_alpha_1111", "serp_key_gamma_3333"],
            )

    @patch("backend.catalyst_scraper.requests.get")
    def test_scraper_rotates_and_remembers_429_cooldown(self, mock_get):
        r_429 = MagicMock()
        r_429.status_code = 429

        r_200 = MagicMock()
        r_200.status_code = 200
        r_200.json.return_value = {
            "organic_results": [{"title": "Polycab Q3", "snippet": "Revenue up 20%"}]
        }

        mock_get.side_effect = [r_429, r_200, r_200]

        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("SERPAPI_API_KEY")}
        clean_env.update({
            "DATABASE_DIR": self.tmpdir.name,
            "SERPAPI_API_KEY_1": "serp_quota_hit_1111",
            "SERPAPI_API_KEY_2": "serp_healthy_2222",
        })
        with patch.dict(os.environ, clean_env, clear=True):
            # First call hits key 1 (429), rotates to key 2 (200)
            snippets1, prov1 = fetch_latest_news_for_query("POLYCAB", use_serpapi=True)
            self.assertEqual(prov1, "SerpApi Search")
            self.assertEqual(len(snippets1), 1)
            self.assertEqual(mock_get.call_count, 2)

            # Second call skips cooled-down key 1 and goes straight to key 2
            snippets2, prov2 = fetch_latest_news_for_query("POLYCAB", use_serpapi=True)
            self.assertEqual(prov2, "SerpApi Search")
            self.assertEqual(len(snippets2), 1)
            self.assertEqual(mock_get.call_count, 3)
            self.assertIn("serp_healthy_2222", mock_get.call_args_list[2][0][0])


if __name__ == "__main__":
    unittest.main()
