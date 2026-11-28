"""Turn progress.json into changes to journey.json. No AI here: everything is predictable.

Usage:  python plan_update.py progress.json journey.json safe.json tasks.json

  journey.json  updated in place with the full plan
  safe.json     the same, but with only the safe changes (activity note + progress bars)
  tasks.json    the stops Claude must write text for; [] means Claude is not needed
Prints a one-line summary for the commit message.

What it plans:
  - progress bars on "Coming up" courses (modules passing / total)
  - the "Latest activity" note, from the newest commit on main or my-progress
  - a course whose modules all pass: status done, dated, moved after the other finished courses
  - a course folder with no stop yet: a new "Coming up" stop before "What's next"
"""
import copy
import datetime
import json
import sys

COURSES_URL = "https://github.com/toniphone-source/LangGraph_CustomCourse"
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def month_label(iso):
    y, m, _ = iso.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def short(title):
    return title.split(":")[0].strip()          # "Course 4: RAG ..." -> "Course 4"


def find_stop(journey, stop_id):
    for ch in journey["chapters"]:
        for i, s in enumerate(ch["stops"]):
            if s["id"] == stop_id:
                return ch, i, s
    return None, None, None


def chapter(journey, chapter_id):
    return next(ch for ch in journey["chapters"] if ch["id"] == chapter_id)


def course_stops(journey):
    return {s["course"]: s for ch in journey["chapters"] for s in ch["stops"] if s.get("course")}


def activity(progress, journey, newly_completed):
    main, prog, courses = progress.get("main"), progress.get("progress"), progress["courses"]
    if prog and (not main or prog["date"] >= main["date"]):
        stops = course_stops(journey)
        name = lambda c: short(stops[c]["title"]) if c in stops else short(courses[c]["title"])
        # Courses already shown as done on the page don't count as "working on"
        partial = [c for c, i in courses.items()
                   if 0 < i.get("passed", 0) < i.get("total", 0) and stops.get(c, {}).get("status", "next") == "next"]
        current = journey.get("activity")
        if newly_completed:
            c = newly_completed[-1]
            text = f"Finished {name(c)}: all {courses[c]['total']} modules pass"
        elif partial:
            c = partial[-1]                      # the furthest course you have started
            text = f"Working on {name(c)}: {courses[c]['passed']} of {courses[c]['total']} modules done"
        elif current and current.get("date") == prog["date"]:
            return current                       # same push as last time: keep the note
        else:
            text = "Practising with my LangGraph courses"
        return {"date": prog["date"], "text": text}
    if main:
        subject = main["subject"].strip()
        subject = subject if len(subject) <= 90 else subject[:87].rstrip() + "..."
        return {"date": main["date"], "text": f"Updated the course materials: {subject}"}
    return journey.get("activity")


def main():
    progress_path, journey_path, safe_path, tasks_path = sys.argv[1:5]
    progress = json.load(open(progress_path, encoding="utf-8"))
    journey = json.load(open(journey_path, encoding="utf-8"))
    original = copy.deepcopy(journey)
    courses = progress["courses"]
    today = progress.get("checked_at") or datetime.date.today().isoformat()
    notes = []

    # 1. Progress bars on courses that are still "Coming up"
    stops = course_stops(journey)
    for c, info in courses.items():
        s = stops.get(c)
        if not s or s["status"] != "next":
            continue
        if info.get("passed", 0) > 0 and not info.get("complete"):
            bar = {"passed": info["passed"], "total": info["total"]}
            if s.get("progress") != bar:
                s["progress"] = bar
                notes.append(f"{short(s['title'])} {bar['passed']}/{bar['total']}")
        else:
            s.pop("progress", None)

    # 2. Latest activity note
    newly_completed = [c for c, i in courses.items()
                       if i.get("complete") and stops.get(c, {}).get("status") == "next"]
    act = activity(progress, journey, newly_completed)
    if act != journey.get("activity"):
        journey["activity"] = act
        notes.append("activity")

    safe = copy.deepcopy(journey)
    tasks = []

    # 3. Finished courses: done, dated, moved after the last finished course
    when = month_label((progress.get("progress") or {}).get("date") or today)
    for c, info in courses.items():
        s = course_stops(journey).get(c)
        if not (s and s["status"] == "next" and info.get("complete")):
            continue
        ch, i, _ = find_stop(journey, s["id"])
        ch["stops"].pop(i)
        s.update(status="done", date=when)
        s.pop("progress", None)
        s.pop("storyLabel", None)
        s["links"] = [{"label": "Get the course →", "href": COURSES_URL}]
        target = chapter(journey, "langgraph")
        target["stops"].append(s)
        tasks.append({"id": s["id"], "kind": "completed", "course": c, "title": s["title"]})
        notes.append(f"completed {short(s['title'])}")

    # 4. New course folders: a "Coming up" stop before "What's next"
    known = course_stops(journey)
    for c, info in courses.items():
        if c in known:
            continue
        s = {"id": c, "course": c, "date": "Next", "title": info["title"], "what": "",
             "skills": [], "story": "", "status": "next",
             "links": [{"label": "Preview the course →", "href": COURSES_URL}]}
        if info.get("passed", 0) > 0 and not info.get("complete"):
            s["progress"] = {"passed": info["passed"], "total": info["total"]}
        coming = chapter(journey, "coming-up")
        idx = next((i for i, x in enumerate(coming["stops"]) if x["id"] == "whats-next"), len(coming["stops"]))
        coming["stops"].insert(idx, s)
        tasks.append({"id": c, "kind": "new", "course": c, "title": info["title"]})
        notes.append(f"new {short(info['title'])}")

    for doc in (journey, safe):
        if doc != original:
            doc["updated"] = today

    for path, doc in ((journey_path, journey), (safe_path, safe)):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(doc, f, indent=2, ensure_ascii=False)
            f.write("\n")
    with open(tasks_path, "w", encoding="utf-8") as f:
        json.dump(tasks, f, indent=2, ensure_ascii=False)

    print(", ".join(notes) if notes else "no changes")


if __name__ == "__main__":
    main()
