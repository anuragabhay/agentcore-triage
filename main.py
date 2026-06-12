"""
Local CLI executor — runs the agent locally for testing.

Usage:
    python main.py                            # defaults: classify_only, JIRA-101
    python main.py --mode process_ticket      # full pipeline
    python main.py --ticket-id KAN-1          # specific ticket
    python main.py --mode classify_only --ticket-id KAN-1  # both
"""

import os
import argparse

# Load .env file if present (local dev convenience)
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("[env] Loaded .env file")
except ImportError:
    print("[env] python-dotenv not installed — using system env vars only")

from agent import manager


def main():
    parser = argparse.ArgumentParser(description="Agentic Ticket-Triage System — Local Runner")
    parser.add_argument("--mode", default="classify_only",
                        choices=["classify_only", "process_ticket", "process_all", "query_episodes"],
                        help="Agent execution mode (default: classify_only)")
    parser.add_argument("--ticket-id", default="JIRA-101",
                        help="Jira ticket ID to process (default: JIRA-101)")
    args = parser.parse_args()

    dry_run = os.getenv("DRY_RUN_MODE", "True").lower() in ("true", "1", "yes")
    print(f"\n{'='*60}")
    print(f"  Agentic Ticket-Triage System")
    print(f"  Mode:      {args.mode}")
    print(f"  Ticket:    {args.ticket_id}")
    print(f"  Dry-run:   {dry_run}")
    print(f"  Jira URL:  {os.getenv('JIRA_BASE_URL', 'not set')}")
    print(f"{'='*60}\n")

    result = manager.run(mode=args.mode, ticket_id=args.ticket_id)
    print(f"\n{'='*60}")
    print(f"  Result: {result}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
