"""Open or close a course, then build the website.

Usage: python3 scripts/build.py <output folder> <private materials folder>

Environment:
  ACTION  "Open course", "Close course", "Close all courses", or "rebuild" (the automatic close)
  COURSE  a course id from courses.json (for Open course and Close course)
  DAYS    1-5: how many days the course stays open (Open course only)
  NOW     optional, for testing: an ISO date-time to use as "now"

A course is open until 16:00 Riyadh time on its last day. The open courses and their
closing times are kept in state/open.json. Everything else is closed: its folder on the
website holds only a "Course closed" page, and none of its files.
"""
import datetime as dt
import html
import json
import os
import shutil
import sys
from zoneinfo import ZoneInfo

RIYADH = ZoneInfo("Asia/Riyadh")
CLOSE_HOUR = 16
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state", "open.json")


def now():
    if os.environ.get("NOW"):
        return dt.datetime.fromisoformat(os.environ["NOW"]).astimezone(RIYADH)
    return dt.datetime.now(RIYADH)


def closing_time(opened, days):
    last_day = opened.date() + dt.timedelta(days=days - 1)
    until = dt.datetime.combine(last_day, dt.time(CLOSE_HOUR), RIYADH)
    if until <= opened:              # opened after 16:00: count from tomorrow
        until += dt.timedelta(days=1)
    return until


def fill(template, **values):
    for k, v in values.items():
        template = template.replace("{{" + k + "}}", html.escape(v))
    return template


def main():
    out, private = sys.argv[1], sys.argv[2]
    courses = json.load(open(os.path.join(ROOT, "courses.json"), encoding="utf-8"))
    ids = [c["id"] for c in courses]
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}

    action = (os.environ.get("ACTION") or "rebuild").strip()
    course = (os.environ.get("COURSE") or "").strip()
    days = int(os.environ.get("DAYS") or 1)
    t = now()

    if action in ("Open course", "Close course") and course not in ids:
        sys.exit(f"Unknown course: {course!r}. Choose one of: {', '.join(ids)}")
    if action == "Open course":
        if not 1 <= days <= 5:
            sys.exit("Days must be between 1 and 5.")
        until = closing_time(t, days)
        state[course] = until.isoformat()
        print(f"Opened {course} until {until:%A %d %B %Y, %H:%M} Riyadh time")
    elif action == "Close course":
        state.pop(course, None)
        print(f"Closed {course}")
    elif action == "Close all courses":
        state = {}
        print("Closed all courses")
    elif action != "rebuild":
        sys.exit(f"Unknown action: {action!r}")

    # the automatic close: drop every course whose time has passed
    for cid, until in list(state.items()):
        if cid not in ids or dt.datetime.fromisoformat(until) <= t:
            state.pop(cid)
            print(f"Automatic close: {cid}")

    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")

    # build the site
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    site = os.path.join(ROOT, "site")
    shutil.copy(os.path.join(site, "index.html"), out)
    closed_tpl = open(os.path.join(site, "closed.html"), encoding="utf-8").read()
    empty_tpl = open(os.path.join(site, "empty.html"), encoding="utf-8").read()
    open(os.path.join(out, ".nojekyll"), "w").close()

    status = []
    for c in courses:
        cid, dest = c["id"], os.path.join(out, c["id"])
        src = os.path.join(private, cid)
        is_open = cid in state
        if is_open and os.path.isdir(src) and os.listdir(src):
            shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".*"))
            if not os.path.exists(os.path.join(dest, "index.html")):
                with open(os.path.join(dest, "index.html"), "w", encoding="utf-8") as f:
                    f.write(fill(empty_tpl, TITLE=c["title"]))
        else:
            os.makedirs(dest)
            tpl = empty_tpl if is_open else closed_tpl
            with open(os.path.join(dest, "index.html"), "w", encoding="utf-8") as f:
                f.write(fill(tpl, TITLE=c["title"]))
        until = dt.datetime.fromisoformat(state[cid]) if is_open else None
        status.append({**c, "open": is_open,
                       "until": until.strftime("%A %d %B, %H:%M") if until else None})
        print(f"  {cid}: {'OPEN until ' + until.strftime('%Y-%m-%d %H:%M') if is_open else 'closed'}")

    with open(os.path.join(out, "status.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": t.strftime("%d %B %Y, %H:%M"), "courses": status}, f, indent=2)


if __name__ == "__main__":
    main()
