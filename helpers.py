import os
import json
import logging
import base64
import sys
from typing import Dict, Any, List, Tuple, Optional

# Try to import requests. We'll specify it in requirements.txt
try:
    import requests
except ImportError:
    print("Error: 'requests' package is required. Please install it using 'pip install requests'.", file=sys.stderr)
    sys.exit(1)

# Helper to load .env manually (prevents external dependency requirements for simple cases)
def load_env(dotenv_path: str = ".env") -> None:
    """Reads a local .env file and sets environment variables."""
    if os.path.exists(dotenv_path):
        with open(dotenv_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, val = line.split("=", 1)
                    # Strip quotes if present
                    val = val.strip().strip('"').strip("'")
                    os.environ[key.strip()] = val
    else:
        # Check parent folder if running inside a subdirectory during tests
        parent_path = os.path.join("..", dotenv_path)
        if os.path.exists(parent_path):
            load_env(parent_path)

def load_config(config_path: str = "config.json") -> Dict[str, Any]:
    """Loads the JSON configuration file."""
    # Check current directory
    if os.path.exists(config_path):
        path = config_path
    else:
        # Check parent folder (fallback for running tests)
        path = os.path.join(os.path.dirname(__file__), config_path)
        if not os.path.exists(path):
            raise FileNotFoundError(f"Configuration file not found at {config_path}")
            
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def setup_logging(config: Dict[str, Any]) -> logging.Logger:
    """Configures structured logging to stdout and file."""
    log_config = config.get("logging", {})
    log_file = log_config.get("log_file", "activity.log")
    log_level_str = log_config.get("log_level", "INFO").upper()
    
    # Map string log level to logging module constants
    level = getattr(logging, log_level_str, logging.INFO)
    
    # Root logger configuration
    logger = logging.getLogger("github_activity_automation")
    logger.setLevel(level)
    
    # Clear existing handlers to prevent duplicate logging
    if logger.hasHandlers():
        logger.handlers.clear()
        
    formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # File handler
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    return logger

def check_kill_switch(config: Dict[str, Any], logger: logging.Logger) -> None:
    """Checks if the kill switch is active in configuration or via a flag file."""
    kill_switch_active = config.get("kill_switch", False)
    flag_file_exists = os.path.exists("kill_switch.flag")
    
    if kill_switch_active or flag_file_exists:
        logger.warning(
            "Kill switch is active (config: %s, flag file: %s). Exiting agent immediately without making API calls.",
            kill_switch_active, flag_file_exists
        )
        sys.exit(0)

class GitHubClient:
    """A wrapper client for the GitHub REST API v3 using requests."""
    
    def __init__(self, token: str, logger: logging.Logger):
        self.token = token
        self.logger = logger
        self.base_url = "https://api.github.com"
        self.headers = {
            "Authorization": f"token {self.token}",
            "Accept": "application/vnd.github.v3+json"
        }
        
    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        """Helper to send authenticated HTTP requests with error handling."""
        url = f"{self.base_url}{path}"
        timeout = kwargs.pop("timeout", 15)
        
        try:
            response = requests.request(method, url, headers=self.headers, timeout=timeout, **kwargs)
            # Log rate limit warnings if close to limit
            rate_remaining = response.headers.get("X-RateLimit-Remaining")
            if rate_remaining and int(rate_remaining) < 50:
                self.logger.warning("GitHub API Rate Limit is low: %s remaining", rate_remaining)
                
            return response
        except requests.exceptions.Timeout as e:
            self.logger.error("GitHub API timeout on %s %s: %s", method, path, str(e))
            raise
        except requests.exceptions.RequestException as e:
            self.logger.error("GitHub API network error on %s %s: %s", method, path, str(e))
            raise

    def get_authenticated_user(self) -> str:
        """Fetches the username of the authenticated token owner."""
        response = self._request("GET", "/user")
        if response.status_code == 200:
            return response.json().get("login")
        else:
            self.logger.error("Failed to authenticate GITHUB_TOKEN. Status: %s, Body: %s", response.status_code, response.text)
            raise ValueError(f"GitHub Auth Failure: status {response.status_code}")

    def fetch_user_repositories(self) -> List[Dict[str, Any]]:
        """Fetches all non-forked, non-archived repositories owned by the user."""
        repos = []
        page = 1
        per_page = 100
        
        while True:
            # We use affiliation=owner to ensure we only target the user's repositories
            path = f"/user/repos?type=owner&page={page}&per_page={per_page}"
            response = self._request("GET", path)
            
            if response.status_code != 200:
                self.logger.error("Failed to fetch repositories. Status: %s, Body: %s", response.status_code, response.text)
                response.raise_for_status()
                
            page_repos = response.json()
            if not page_repos:
                break
                
            for repo in page_repos:
                if not repo.get("fork") and not repo.get("archived"):
                    repos.append({
                        "name": repo.get("name"),
                        "full_name": repo.get("full_name"),
                        "default_branch": repo.get("default_branch", "main"),
                        "owner": repo.get("owner", {}).get("login")
                    })
                    
            if len(page_repos) < per_page:
                break
            page += 1
            
        return repos

    def get_file_details(self, owner: str, repo: str, path: str, branch: str = "main") -> Tuple[Optional[str], Optional[str]]:
        """Retrieves the file content (decoded) and SHA from a repository."""
        url_path = f"/repos/{owner}/{repo}/contents/{path}?ref={branch}"
        response = self._request("GET", url_path)
        
        if response.status_code == 200:
            data = response.json()
            sha = data.get("sha")
            content_b64 = data.get("content", "")
            
            # Base64 decode content
            # GitHub returns base64 content with newline characters sometimes, strip them
            content_clean = content_b64.replace("\n", "").replace("\r", "")
            decoded = base64.b64decode(content_clean.encode("utf-8")).decode("utf-8")
            return decoded, sha
        elif response.status_code == 404:
            return None, None
        else:
            self.logger.error("Failed to check file content. Status: %s, Body: %s", response.status_code, response.text)
            response.raise_for_status()

    def update_file(self, owner: str, repo: str, path: str, content: str, commit_message: str, sha: Optional[str] = None, branch: str = "main") -> str:
        """Creates or updates a file in the repository. Returns the new file SHA."""
        url_path = f"/repos/{owner}/{repo}/contents/{path}"
        
        # Base64 encode the new content
        encoded_content = base64.b64encode(content.encode("utf-8")).decode("utf-8")
        
        body = {
            "message": commit_message,
            "content": encoded_content,
            "branch": branch
        }
        if sha:
            body["sha"] = sha
            
        response = self._request("PUT", url_path, json=body)
        
        if response.status_code in (200, 201):
            result = response.json()
            new_sha = result.get("content", {}).get("sha")
            self.logger.info("Successfully committed file '%s' in repository '%s/%s'. Commit SHA: %s", 
                             path, owner, repo, result.get("commit", {}).get("sha"))
            return new_sha
        else:
            self.logger.error("Failed to commit file. Status: %s, Body: %s", response.status_code, response.text)
            response.raise_for_status()

    def create_repository(self, name: str, description: str) -> Dict[str, Any]:
        """Creates a new public repository under the authenticated user's account."""
        url_path = "/user/repos"
        body = {
            "name": name,
            "description": description,
            "private": False,
            "auto_init": False  # We will seed manually via Contents API
        }
        
        # Check if python boolean 'False' is mapped correctly to JSON 'false'
        # requests automatically handles dict serialization to JSON
        response = self._request("POST", url_path, json=body)
        
        if response.status_code == 201:
            data = response.json()
            self.logger.info("Successfully created repository '%s'. Clone URL: %s", name, data.get("html_url"))
            return {
                "name": data.get("name"),
                "html_url": data.get("html_url"),
                "owner": data.get("owner", {}).get("login"),
                "default_branch": data.get("default_branch", "main")
            }
        else:
            self.logger.error("Failed to create repository '%s'. Status: %s, Body: %s", name, response.status_code, response.text)
            response.raise_for_status()
