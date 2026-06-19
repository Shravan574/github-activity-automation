import argparse
import sys
import random
import logging
from datetime import datetime

from helpers import load_env, load_config, setup_logging, check_kill_switch, GitHubClient
from database import Database

AGENT_NAME = "daily_commit"

def parse_args():
    parser = argparse.ArgumentParser(description="GitHub Activity Automation - Daily Commit Agent")
    parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Bypass the once-per-day execution check and run the agent anyway."
    )
    return parser.parse_args()

def main():
    args = parse_args()
    
    # 1. Load environment variables and configurations
    load_env()
    try:
        config = load_config()
    except Exception as e:
        print(f"Error loading configuration: {e}", file=sys.stderr)
        sys.exit(1)
        
    # 2. Setup logger
    logger = setup_logging(config)
    logger.info("Daily Commit Agent started.")
    
    # 3. Check for kill switch
    try:
        check_kill_switch(config, logger)
    except SystemExit:
        raise
    except Exception as e:
        logger.error("Error checking kill switch: %s", str(e))
        sys.exit(1)
        
    # 4. Check for GITHUB_TOKEN
    token = load_github_token(logger)
    
    # 5. Initialize database
    db = Database()
    
    # 6. Idempotency Check
    if not args.force:
        if db.has_run_today(AGENT_NAME):
            logger.info("Agent has already run successfully today. Skipping execution (idempotency guard active). Use --force to override.")
            sys.exit(0)
    else:
        logger.info("Force flag detected. Bypassing daily idempotency check.")

    try:
        # 7. Initialize GitHub client and authenticate
        client = GitHubClient(token, logger)
        username = client.get_authenticated_user()
        logger.info("Authenticated as GitHub user: %s", username)
        
        # 8. Fetch user's non-forked, non-archived repositories
        logger.info("Fetching repositories...")
        repos = client.fetch_user_repositories()
        if not repos:
            logger.warning("No eligible repositories found for owner '%s'. The agent cannot make commits.", username)
            db.log_run(AGENT_NAME, "FAILED", {"reason": "No repositories found"})
            sys.exit(0)
            
        logger.info("Found %d eligible repositories.", len(repos))
        
        # 9. Select a repository at random, avoiding the previous run's repository if possible
        last_run_meta = db.get_last_run_metadata(AGENT_NAME)
        last_repo_name = last_run_meta.get("targeted_repo")
        
        selected_repo = select_repository(repos, last_repo_name, logger)
        logger.info("Selected repository for commits: %s", selected_repo["full_name"])
        
        # 10. Configure commit details
        agent_config = config.get("daily_commit", {})
        tracking_file = agent_config.get("tracking_file", ".contributions")
        min_commits = agent_config.get("min_commits", 1)
        max_commits = agent_config.get("max_commits", 3)
        commit_messages_pool = agent_config.get("commit_messages", ["docs: update contributions"])
        
        num_commits = random.randint(min_commits, max_commits)
        logger.info("Plan: push %d commit(s) to tracking file '%s'.", num_commits, tracking_file)
        
        # Ensure we have enough distinct commit messages if possible
        if len(commit_messages_pool) >= num_commits:
            selected_messages = random.sample(commit_messages_pool, num_commits)
        else:
            # Fallback to random choices with replacement if pool is too small
            selected_messages = [random.choice(commit_messages_pool) for _ in range(num_commits)]
            
        # 11. Sequential file commits
        repo_owner = selected_repo["owner"]
        repo_name = selected_repo["name"]
        branch = selected_repo["default_branch"]
        
        # Get the current file details
        content, file_sha = client.get_file_details(repo_owner, repo_name, tracking_file, branch)
        
        for i in range(num_commits):
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_entry = f"[{now_str}] Automated commit {i + 1} of {num_commits} by Daily Commit Agent.\n"
            
            if content is None:
                new_content = log_entry
                logger.info("Tracking file '%s' does not exist. It will be created.", tracking_file)
            else:
                new_content = content + log_entry
                
            commit_msg = selected_messages[i]
            logger.info("Making commit %d/%d with message: '%s'", i + 1, num_commits, commit_msg)
            
            # Perform update
            file_sha = client.update_file(
                owner=repo_owner,
                repo=repo_name,
                path=tracking_file,
                content=new_content,
                commit_message=commit_msg,
                sha=file_sha,
                branch=branch
            )
            # Update local content buffer for next iteration
            content = new_content
            
        # 12. Record successful run
        metadata = {
            "targeted_repo": selected_repo["full_name"],
            "commit_count": num_commits,
            "commit_messages": selected_messages,
            "forced": args.force
        }
        db.log_run(AGENT_NAME, "SUCCESS", metadata)
        logger.info("Daily Commit Agent completed successfully.")
        
    except Exception as e:
        logger.error("An error occurred during execution: %s", str(e), exc_info=True)
        # Log failure state to database
        try:
            db.log_run(AGENT_NAME, "FAILED", {"error": str(e), "forced": args.force})
        except Exception as db_err:
            logger.error("Failed to log failure status to SQLite: %s", str(db_err))
        sys.exit(1)

def load_github_token(logger: logging.Logger) -> str:
    """Loads the GITHUB_TOKEN from env variables."""
    import os
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        logger.error("Missing GITHUB_TOKEN environment variable. Please define it in your .env file.")
        sys.exit(1)
    return token

def select_repository(repos: list, last_repo_name: str, logger: logging.Logger) -> dict:
    """Selects a repository at random, avoiding the last targeted repo if possible."""
    if not repos:
        raise ValueError("Repo list is empty")
        
    if len(repos) == 1:
        logger.info("Only one repository is available. Selecting it despite previous run history.")
        return repos[0]
        
    if last_repo_name:
        filtered_repos = [r for r in repos if r["full_name"] != last_repo_name]
        if filtered_repos:
            logger.info("Avoided targeting last run's repo: %s", last_repo_name)
            return random.choice(filtered_repos)
            
    # Fallback if filtering returns empty or last_repo_name is not set
    return random.choice(repos)

if __name__ == "__main__":
    main()
