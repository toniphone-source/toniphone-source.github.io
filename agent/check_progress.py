"""Run the free self-check of every course module on the my-progress branch.

Usage:  python check_progress.py <courses-main-dir> [<courses-progress-dir>] > progress.json

A module counts as done when its exercise.py exits cleanly and prints "complete!".
The self-checks use a pretend Claude, so no API key is needed and nothing costs money.
Course titles and the list of courses come from the main branch.
"""
import datetime
import json
import os
import re
import subprocess
import sys


def git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip().lstrip("﻿")


def branch_info(path):
    if not path or not os.path.isdir(os.path.join(path, ".git")):
        return None
    return {"date": git(path, "log", "-1", "--format=%cs"), "subject": git(path, "log", "-1", "--format=%s")}


def course_dirs(root):
    found = []
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if name.startswith("langgraph-course") and os.path.isdir(path) and modules(path):
            found.append(name)
    return found


def modules(course_path):
    return sorted(m for m in os.listdir(course_path)
                  if m.startswith("module") and os.path.isfile(os.path.join(course_path, m, "exercise.py")))


def course_title(course_path):
    """'# LangGraph Course 4: RAG, answering from your documents (≈ 90 min)' -> 'Course 4: RAG, answering from your documents'"""
    try:
        with open(os.path.join(course_path, "README.md"), encoding="utf-8-sig") as f:
            for line in f:
                if line.startswith("# "):
                    t = line[2:].strip()
                    t = re.sub(r"\s*\((?:≈|~)?[^)]*\)\s*$", "", t)       # drop "(≈ 90 min)"
                    t = re.sub(r"^LangGraph\s+(?=Course)", "", t)          # drop leading "LangGraph "
                    t = re.sub(r"^(Course \d+)\s+[—–-]\s+", r"\1: ", t)    # "Course 1 — x" -> "Course 1: x"
                    t = re.sub(r"^(.+?)\s+[—–-]\s+(Course \d+)$", r"\2: \1", t)  # "x — Course 1" -> "Course 1: x"
                    return t
    except OSError:
        pass
    return os.path.basename(course_path)


def module_passes(course_path, module):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    env.pop("ANTHROPIC_API_KEY", None)
    try:
        r = subprocess.run([sys.executable, os.path.join(module, "exercise.py")], cwd=course_path,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180, env=env)
    except subprocess.TimeoutExpired:
        print(f"timeout: {course_path}/{module}", file=sys.stderr)
        return False
    ok = r.returncode == 0 and "complete!" in r.stdout
    print(f"{'PASS' if ok else 'fail'}: {os.path.basename(course_path)}/{module}", file=sys.stderr)
    return ok


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    main_dir = sys.argv[1]
    progress_dir = sys.argv[2] if len(sys.argv) > 2 and os.path.isdir(sys.argv[2]) else None
    out = {
        "checked_at": datetime.date.today().isoformat(),
        "main": branch_info(main_dir),
        "progress": branch_info(progress_dir),
        "courses": {},
    }
    for course in course_dirs(main_dir):
        info = {"title": course_title(os.path.join(main_dir, course))}
        p_path = os.path.join(progress_dir, course) if progress_dir else None
        if p_path and os.path.isdir(p_path):
            results = {m: module_passes(p_path, m) for m in modules(p_path)}
            info.update(modules=results, passed=sum(results.values()), total=len(results),
                        complete=bool(results) and all(results.values()))
        out["courses"][course] = info
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
