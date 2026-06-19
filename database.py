import sqlite3
import json
import os
from datetime import datetime

class Database:
    def __init__(self, db_path="state.db"):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        """Initializes tables if they do not exist."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Table to track execution of agents
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS agent_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agent_name TEXT NOT NULL,
                    run_date TEXT NOT NULL,
                    run_time TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata TEXT
                )
            """)
            
            # Table to track created projects
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS created_projects (
                    project_name TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    project_type TEXT NOT NULL,
                    language TEXT NOT NULL,
                    repo_url TEXT NOT NULL,
                    description TEXT
                )
            """)
            conn.commit()

    def log_run(self, agent_name: str, status: str, metadata_dict: dict = None) -> None:
        """Logs an agent run to the database."""
        now = datetime.now()
        date_str = now.date().isoformat()
        time_str = now.strftime("%Y-%m-%d %H:%M:%S")
        metadata_str = json.dumps(metadata_dict) if metadata_dict else None
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO agent_runs (agent_name, run_date, run_time, status, metadata) VALUES (?, ?, ?, ?, ?)",
                (agent_name, date_str, time_str, status, metadata_str)
            )
            conn.commit()

    def has_run_today(self, agent_name: str) -> bool:
        """Checks if the agent has a successful run today."""
        today_str = datetime.now().date().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT 1 FROM agent_runs WHERE agent_name = ? AND run_date = ? AND status = 'SUCCESS' LIMIT 1",
                (agent_name, today_str)
            )
            return cursor.fetchone() is not None

    def get_last_run_metadata(self, agent_name: str) -> dict:
        """Retrieves the metadata of the last successful run of an agent."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT metadata FROM agent_runs WHERE agent_name = ? AND status = 'SUCCESS' ORDER BY run_time DESC LIMIT 1",
                (agent_name,)
            )
            row = cursor.fetchone()
            if row and row[0]:
                try:
                    return json.loads(row[0])
                except json.JSONDecodeError:
                    return {}
            return {}

    def log_created_project(self, name: str, project_type: str, language: str, repo_url: str, description: str = None) -> None:
        """Logs a created project to avoid future duplicates."""
        time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO created_projects (project_name, created_at, project_type, language, repo_url, description) VALUES (?, ?, ?, ?, ?, ?)",
                (name, time_str, project_type, language, repo_url, description)
            )
            conn.commit()

    def is_project_duplicate(self, name: str) -> bool:
        """Checks if a project name has already been created in the past."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM created_projects WHERE project_name = ? LIMIT 1", (name,))
            return cursor.fetchone() is not None

    def get_last_project_creation(self, project_type: str) -> datetime:
        """Gets the datetime of the last created project of a specific type."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT created_at FROM created_projects WHERE project_type = ? ORDER BY created_at DESC LIMIT 1",
                (project_type,)
            )
            row = cursor.fetchone()
            if row:
                try:
                    return datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    return None
            return None
