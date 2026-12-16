"""Explicit live probe. Outputs counts only, never company message content."""
import argparse
import json
from pathlib import Path
from .google_chat import GoogleChat, Policy, ChatError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/chat.json")
    parser.add_argument("--space")
    parser.add_argument("--inventory", action="store_true")
    args = parser.parse_args()
    chat = GoogleChat(Policy.from_config(json.loads(Path(args.config).read_text())))
    report = {}
    try:
        if args.inventory:
            pages = list(chat.space_pages())
            report["spaces"] = len({item["name"] for p in pages for item in p.items})
            report["space_pages"] = len(pages)
        if args.space:
            # Bounded sample: 2 pages maximum, separate from full inventory.
            sample = []
            page_count = 0
            iterator = chat.message_pages(args.space)
            for page in iterator:
                page_count += 1
                sample.extend(page.items)
                if page_count == 2:
                    break
            report["sample_messages"] = len(sample)
            report["message_pages"] = page_count
            report["pagination"] = "OBSERVED" if page_count > 1 else "NOT_OBSERVED"
            thread = next((m.get("thread", {}).get("name") for m in sample if m.get("thread", {}).get("name")), None)
            if thread:
                thread_page = next(chat.message_pages(args.space, thread))
                report["thread_sample_messages"] = len(thread_page.items)
                report["thread_metadata_matches"] = all(m.get("thread", {}).get("name") == thread for m in thread_page.items)
            else:
                report["thread"] = "NOT_OBSERVED"
        if not report:
            report["status"] = "NO_LIVE_ACTION_REQUESTED"
    except ChatError as exc:
        report["error"] = str(exc)
        print(json.dumps(report))
        return 1
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
