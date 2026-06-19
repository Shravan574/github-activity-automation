# GitHub Activity Automation System

An automated, configurable background tool written in Python that interacts with the GitHub REST API v3 to maintain repository activity and auto-generate structured starter projects on a customizable schedule.

The system is powered by two distinct agents:
- **Daily Commit Agent**: Makes a small random number of commits daily to a random personal repository to keep the GitHub contribution graph active.
- **Project Creator Agent**: Periodically generates and seeds new starter repositories (supporting Python, JavaScript, and Go, in both simple and complex structures) with optional Hugging Face AI project generation.

---

## Technical Architecture & Design Decisions

### State Persistence via SQLite
We chose **SQLite** (`state.db`) for tracking execution history and project uniqueness instead of a plain JSON file or external database.
* **Why SQLite?** SQLite is included in Python's standard library, requiring zero setup or local service configuration. Unlike JSON files, SQLite handles concurrent execution safely, provides strong relational schemas (with full execution history), and prevents data corruption during simultaneous read/write cycles.

### Agent Idempotency & Scheduler Guard
- The **Daily Commit Agent** checks the database to verify if it has already recorded a successful execution for the current calendar date (`YYYY-MM-DD`). If so, it yields immediately (idempotency guard) unless the `--force` flag is specified.
- The **Project Creator Agent** runs based on configurable intervals: `simple_project_interval_days` (default 3) and `complex_project_interval_days` (default 7). The agent calculates the elapsed time since the last recorded creation of each project type, ensuring projects are only created when due.

---

## Project Structure

```
github-activity-automation/
├── config.json         # Unified system parameters, commit messages, and project ideas
├── database.py         # SQLite database interface for runs and duplicate checks
├── daily_commit.py     # Command-line script for the Daily Commit Agent
├── project_creator.py  # Command-line script for the Project Creator Agent
├── helpers.py          # Structured logging, config loader, and REST client wrappers
├── requirements.txt    # Pinned dependency specifications (requests, python-dotenv)
├── .gitignore          # Rules to exclude environment variables, databases, logs, and venvs
├── .env.example        # Reference template for required API tokens
└── tests/
    ├── __init__.py     # Test package indicator
    └── test_agents.py  # Unittest suite for repo selection, scheduling, and idempotency
```

---

## Prerequisites

- **Python**: Version `3.10` or higher (verified on Python 3.14.0).
- **Git**: Installed and configured in the system PATH.
- **GitHub Account**: A valid account with access to generate a Personal Access Token.
- **OS Compatibility**: Runs out of the box on Windows, macOS, and Linux.

---

## Setup Instructions

### 1. Clone the Repository
Clone this repository to your local system and navigate to the folder:
```bash
git clone https://github.com/yourusername/github-activity-automation.git
cd github-activity-automation
```

### 2. Create and Activate a Virtual Environment
Create a localized Python environment to avoid package contamination:

* **Windows (PowerShell)**:
  ```powershell
  python -m venv .venv
  .venv\Scripts\Activate.ps1
  ```
* **macOS / Linux**:
  ```bash
  python -m venv .venv
  source .venv/bin/activate
  ```

### 3. Install Dependencies
Install the required packages pinned in `requirements.txt`:
```bash
pip install -r requirements.txt
```

---

## API Key & Credentials Setup

### 1. Create a GitHub Personal Access Token (PAT)
1. Go to your GitHub account settings.
2. Navigate to **Developer Settings** > **Personal Access Tokens** > **Tokens (classic)**.
3. Click **Generate new token (classic)**.
4. Set a name (e.g. `GitHub Activity Automation`).
5. Select the **`repo`** scope (Full control of private and public repositories). This is required to read repository lists, create new repositories, and push file commits.
6. Click **Generate Token** and copy the token immediately.

### 2. (Optional) Create a Hugging Face API Token
To allow the Project Creator Agent to generate unique AI-inspired project titles and descriptions:
1. Sign up/log in at [Hugging Face](https://huggingface.co/).
2. Navigate to **Settings** > **Access Tokens**.
3. Create a new token with **`read`** role.
4. Copy the token. If omitted, the agent automatically falls back to the local ideas listed in `config.json`.

### 3. Configure the `.env` File
Create a new file named `.env` in the root of the project (copying `.env.example`) and fill in your keys:
```env
GITHUB_TOKEN=ghp_yourActualGitHubTokenHere
HF_TOKEN=hf_yourOptionalHuggingFaceTokenHere
```
*Note: `.env` is ignored by Git in `.gitignore` to prevent secret leaks.*

---

## Configuration Guide (`config.json`)

All runtime settings are located in `config.json`. You can modify these values without touching the Python code:

| Key | Description | Default Value |
| :--- | :--- | :--- |
| `kill_switch` | Globally halts both agents immediately when set to `true`. | `false` |
| `daily_commit.tracking_file` | The filename targeted for automated daily commits. | `.contributions` |
| `daily_commit.min_commits` | Minimum number of random commits per daily run. | `1` |
| `daily_commit.max_commits` | Maximum number of random commits per daily run. | `3` |
| `daily_commit.commit_messages` | List of messages chosen randomly for daily commits. | See `config.json` |
| `project_creator.simple_project_interval_days` | Frequency (in days) to create a simple single-file project. | `3` |
| `project_creator.complex_project_interval_days` | Frequency (in days) to create a complex directory project. | `7` |
| `project_creator.languages` | Target languages available for repository creations. | `["python", "javascript", "go"]` |
| `project_creator.hf_model` | Hugging Face model endpoint queried for AI generations. | `"meta-llama/Meta-Llama-3-8B-Instruct"` |
| `project_creator.fallback_ideas` | Hardcoded ideas loaded if Hugging Face is offline or token is omitted. | Organized by language |
| `logging.log_file` | Location of the output log file. | `"activity.log"` |
| `logging.log_level` | Severity threshold for logging (`DEBUG`, `INFO`, `WARNING`, `ERROR`). | `"INFO"` |

---

## Running the Agents Manually

Ensure your virtual environment is active before running the commands.

### Daily Commit Agent
Run the Daily Commit Agent:
```bash
python daily_commit.py
```
* **Bypass Idempotency**: If the agent already ran today, it will skip. To bypass this check for testing, use the `--force` (or `-f`) flag:
  ```bash
  python daily_commit.py --force
  ```

### Project Creator Agent
Run the Project Creator Agent:
```bash
python project_creator.py
```
* **Configuration Overrides**:
  * Force execution bypassing intervals:
    ```bash
    python project_creator.py --force
    ```
  * Force specific complexity instead of auto-scheduling:
    ```bash
    python project_creator.py --type simple --force
    python project_creator.py --type complex --force
    ```

---

## Kill Switch Mechanism

If you ever need to stop both agents from making any external API calls:
1. Change the `"kill_switch": false` key in `config.json` to `"kill_switch": true`.
2. **Alternatively**, create an empty file named `kill_switch.flag` in the project root.
If either indicator is detected, both agents will log a warning and exit immediately with code `0`.

---

## Scheduling Automated Runs

To keep your profile active, configure a scheduler to execute the scripts automatically.

### Option A: Linux/macOS (Cron)
Open your crontab manager:
```bash
crontab -e
```
Add the following lines to run the Daily Commit Agent every day at 10:00 AM and the Project Creator every day at 12:00 PM (replace path with your absolute path):
```cron
0 10 * * * /absolute/path/to/github-activity-automation/.venv/bin/python /absolute/path/to/github-activity-automation/daily_commit.py >> /absolute/path/to/github-activity-automation/cron.log 2>&1
0 12 * * * /absolute/path/to/github-activity-automation/.venv/bin/python /absolute/path/to/github-activity-automation/project_creator.py >> /absolute/path/to/github-activity-automation/cron.log 2>&1
```

### Option B: Windows (Task Scheduler)
Create a task in Windows Task Scheduler:
1. Open **Task Scheduler** and click **Create Basic Task**.
2. Set Trigger to **Daily**.
3. Set Action to **Start a Program**.
4. In the **Program/script** input, enter the absolute path to the virtual env python:
   `C:\path\to\github-activity-automation\.venv\Scripts\python.exe`
5. In **Add arguments**, enter the script name:
   `daily_commit.py` (or `project_creator.py`)
6. In **Start in**, enter the absolute directory:
   `C:\path\to\github-activity-automation`

---

## Unit Testing

Run the test suite using Python's standard `unittest` framework:
```bash
python -m unittest discover -s tests -p "test_*.py"
```

---

## Troubleshooting

### 1. `ModuleNotFoundError: No module named 'requests'`
* **Cause**: You are executing the scripts in the global Python shell without activating the virtual environment, or the packages were not installed.
* **Fix**: Activate the virtual environment (`source .venv/bin/activate` or `.venv\Scripts\Activate.ps1`) and execute `pip install -r requirements.txt`.

### 2. `GitHub API Auth Failure: status 401`
* **Cause**: The `GITHUB_TOKEN` in your `.env` file is missing, expired, or has incorrect characters.
* **Fix**: Ensure your PAT classic token is generated with `repo` scope, check that it matches exactly (starts with `ghp_`), and ensure the `.env` file is located in the root folder without spaces around the `=`.

### 3. `rate limit exceeded`
* **Cause**: Too many API calls were made in a short time, exceeding GitHub's 5000 requests/hour limit for authenticated users.
* **Fix**: The agents respect rate limits and only use 1-4 calls per run. Ensure you do not have other scripts draining your token. Check your rate limits directly by visiting `https://api.github.com/rate_limit` with your token.
