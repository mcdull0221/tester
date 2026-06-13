#!/usr/bin/env python
"""Schedule Monitor — run periodic exploration patrols."""
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.explorers.monitor import ExplorationMonitor
from src.explorers.explorer_agent import ExplorerAgent


def main():
    monitor = ExplorationMonitor()
    # Schedule patrol for TianXuan device page
    monitor.schedule_patrol(
        "https://app.example.com/#/device/list/iot",
        interval_hours=24
    )

    print("=" * 60)
    print("Monitor started")
    print("Scheduled patrols:")
    for url, config in monitor.scheduled_patrols.items():
        print(f"  - {url} (every {config['interval_hours']}h)")
    print("Press Ctrl+C to stop.")
    print("=" * 60)

    while True:
        try:
            for url in list(monitor.scheduled_patrols.keys()):
                if monitor.should_run_patrol(url):
                    print(f"\nRunning patrol for {url}...")
                    try:
                        agent = ExplorerAgent(headless=True)
                        result = agent.explore_url(url)
                        changes = monitor.detect_changes(url, result)
                        if changes:
                            print(f"  Changes detected: {len(changes)}")
                            for change in changes:
                                print(f"    - {change.get('description', '')}")
                        else:
                            print("  No changes detected")
                        monitor.record_patrol_run(url)
                    except Exception as e:
                        print(f"  Patrol failed: {e}")

            time.sleep(60)  # Check every minute
        except KeyboardInterrupt:
            print("\nMonitor stopped.")
            break


if __name__ == "__main__":
    main()
