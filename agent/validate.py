"""Check Claude's edit of journey.json before it goes live.

Usage:  python validate.py planned.json journey.json tasks.json
Exit code 0 = safe to publish. Anything else = reject Claude's edit.

Claude may only change "what", "story" and "skills" of the stops listed in tasks.json
(and "title" of a new course), and may only append skill names to existing groups.
Everything else must be exactly as planned.
"""
import json
import sys

EDITABLE = {"completed": {"what", "story", "skills"}, "new": {"what", "story", "skills", "title"}}


def fail(msg):
    print(f"REJECTED: {msg}")
    sys.exit(1)


def text_ok(value, field, max_len):
    if not isinstance(value, str) or not value.strip():
        fail(f"{field} is empty")
    if len(value) > max_len:
        fail(f"{field} is longer than {max_len} characters")
    if "<" in value or "http" in value.lower():
        fail(f"{field} contains markup or a link")


def main():
    planned = json.load(open(sys.argv[1], encoding="utf-8"))
    try:
        edited = json.load(open(sys.argv[2], encoding="utf-8"))
    except (OSError, ValueError) as e:
        fail(f"journey.json is not valid JSON ({e})")
    tasks = {t["id"]: t for t in json.load(open(sys.argv[3], encoding="utf-8"))}

    if set(edited) != set(planned):
        fail("top-level keys changed")
    for key in ("updated", "activity"):
        if edited[key] != planned[key]:
            fail(f"'{key}' changed")

    pch, ech = planned["chapters"], edited["chapters"]
    if [c["id"] for c in pch] != [c["id"] for c in ech]:
        fail("chapters added, removed or reordered")
    for p, e in zip(pch, ech):
        if {k: v for k, v in p.items() if k != "stops"} != {k: v for k, v in e.items() if k != "stops"}:
            fail(f"chapter '{p['id']}' changed")
        if [s["id"] for s in p["stops"]] != [s.get("id") for s in e["stops"]]:
            fail(f"stops added, removed or moved in chapter '{p['id']}'")
        for ps, es in zip(p["stops"], e["stops"]):
            task = tasks.get(ps["id"])
            allowed = EDITABLE[task["kind"]] if task else set()
            for k in set(ps) | set(es):
                if k not in allowed and ps.get(k) != es.get(k):
                    fail(f"stop '{ps['id']}' field '{k}' must not change")
            if task:
                text_ok(es.get("what"), f"{ps['id']}.what", 400)
                text_ok(es.get("story"), f"{ps['id']}.story", 700)
                text_ok(es.get("title"), f"{ps['id']}.title", 90)
                skills = es.get("skills")
                if not isinstance(skills, list) or not 1 <= len(skills) <= 8:
                    fail(f"{ps['id']}.skills must be a list of 1-8 tags")
                for s in skills:
                    text_ok(s, f"{ps['id']}.skills tag", 40)
                if task["kind"] == "completed" and es["story"] == ps["story"]:
                    fail(f"{ps['id']}.story was not rewritten")

    if set(edited["groups"]) != set(planned["groups"]):
        fail("skill groups added or removed")
    for name, items in planned["groups"].items():
        new = edited["groups"][name]
        if new[: len(items)] != items:
            fail(f"group '{name}' had skills removed or reordered")
        for s in new[len(items):]:
            text_ok(s, f"group '{name}' tag", 40)

    print(f"OK: {len(tasks)} stop(s) written, nothing else changed")


if __name__ == "__main__":
    main()
