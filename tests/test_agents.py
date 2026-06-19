import unittest
from unittest.mock import MagicMock, patch
import os
import sys

# Ensure the parent directory is in sys.path so we can import our modules
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from daily_commit import select_repository
from project_creator import determine_project_type_due
from database import Database

class TestDailyCommitAgent(unittest.TestCase):
    
    def setUp(self):
        self.repos = [
            {"full_name": "user/repo-a", "name": "repo-a", "owner": "user", "default_branch": "main"},
            {"full_name": "user/repo-b", "name": "repo-b", "owner": "user", "default_branch": "main"},
            {"full_name": "user/repo-c", "name": "repo-c", "owner": "user", "default_branch": "main"}
        ]
        self.mock_logger = MagicMock()

    def test_repo_selection_avoids_previous_target(self):
        """Repository selection must avoid the repository targeted in the last run."""
        last_targeted = "user/repo-b"
        
        # Run multiple times to verify it never picks repo-b
        for _ in range(50):
            selected = select_repository(self.repos, last_targeted, self.mock_logger)
            self.assertNotEqual(selected["full_name"], last_targeted)
            self.assertIn(selected, self.repos)

    def test_repo_selection_falls_back_if_single_repo(self):
        """Repository selection must fallback to the single repo if only one exists."""
        single_repo = [{"full_name": "user/only-one", "name": "only-one", "owner": "user", "default_branch": "main"}]
        last_targeted = "user/only-one"
        
        selected = select_repository(single_repo, last_targeted, self.mock_logger)
        self.assertEqual(selected["full_name"], "user/only-one")

    def test_repo_selection_random_if_no_previous_history(self):
        """Repository selection must pick randomly if there is no previous run history."""
        selected = select_repository(self.repos, None, self.mock_logger)
        self.assertIn(selected, self.repos)

class TestIdempotencyAndScheduling(unittest.TestCase):
    
    def setUp(self):
        self.mock_db = MagicMock(spec=Database)
        self.config = {
            "project_creator": {
                "simple_project_interval_days": 3,
                "complex_project_interval_days": 7
            }
        }
        self.mock_logger = MagicMock()

    @patch("database.datetime")
    def test_scheduling_complex_due_first(self, mock_datetime):
        """Should prioritize complex projects if no complex project has ever been created."""
        # Mock current time: 2026-06-19
        import datetime
        mock_datetime.now.return_value = datetime.datetime(2026, 6, 19, 12, 0, 0)
        
        # No complex history, no simple history
        self.mock_db.get_last_project_creation.side_effect = lambda t: None
        
        due = determine_project_type_due(self.mock_db, self.config, self.mock_logger)
        self.assertEqual(due, "complex")

    @patch("database.datetime")
    def test_scheduling_simple_due_if_interval_passed(self, mock_datetime):
        """Simple project should be due if simple interval passed and complex is fresh."""
        import datetime
        now = datetime.datetime(2026, 6, 19, 12, 0, 0)
        mock_datetime.now.return_value = now
        
        # Simple last created 4 days ago (interval is 3 days) -> Due
        # Complex last created 2 days ago (interval is 7 days) -> Not due
        def mock_get_last_project_creation(project_type):
            if project_type == "simple":
                return datetime.datetime(2026, 6, 15, 12, 0, 0)
            if project_type == "complex":
                return datetime.datetime(2026, 6, 17, 12, 0, 0)
            return None
            
        self.mock_db.get_last_project_creation.side_effect = mock_get_last_project_creation
        
        due = determine_project_type_due(self.mock_db, self.config, self.mock_logger)
        self.assertEqual(due, "simple")

    @patch("database.datetime")
    def test_scheduling_nothing_due(self, mock_datetime):
        """Nothing should be due if both simple and complex projects are fresh."""
        import datetime
        now = datetime.datetime(2026, 6, 19, 12, 0, 0)
        mock_datetime.now.return_value = now
        
        # Simple last created 1 day ago (interval is 3 days) -> Not due
        # Complex last created 1 day ago (interval is 7 days) -> Not due
        def mock_get_last_project_creation(project_type):
            return datetime.datetime(2026, 6, 18, 12, 0, 0)
            
        self.mock_db.get_last_project_creation.side_effect = mock_get_last_project_creation
        
        due = determine_project_type_due(self.mock_db, self.config, self.mock_logger)
        self.assertIsNone(due)

if __name__ == "__main__":
    unittest.main()
