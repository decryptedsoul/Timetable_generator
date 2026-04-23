"""
Timetable Generator
====================
Reads classes from a JSON file and schedules them across:
  - 1 day   (Monday — extend NUM_DAYS or use --days for more days)
  - 9 time slots
  - 66 rooms

Constraints enforced:
  1. Two classes of the same section cannot share the same (day, slot).
  2. An instructor cannot teach two classes at the same (day, slot).
  3. A room can hold at most one class per (day, slot).

Usage:
  python timetable_generator.py
  python timetable_generator.py --json path/to/file.json --days 5
"""

import json
import argparse
from collections import defaultdict
from ortools.sat.python import cp_model


# ─────────────────────────────────────────────────────────────
#  CONFIGURATION
# ─────────────────────────────────────────────────────────────

DEFAULT_JSON = "Cleaned_TimeTable_MONDAY.json"
NUM_DAYS     = 1        # Monday only; set to 5 for a full week
NUM_SLOTS    = 9        # time slots per day
NUM_ROOMS    = 66

SLOT_LABELS = [
    "08:00-09:00", "09:00-10:00", "10:00-11:00",
    "11:00-12:00", "12:00-13:00", "13:00-14:00",
    "14:00-15:00", "15:00-16:00", "16:00-17:00",
]
DAY_LABELS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


# ─────────────────────────────────────────────────────────────
#  STEP 1 — LOAD & CLEAN JSON
# ─────────────────────────────────────────────────────────────

def load_classes(json_path: str) -> list:
    """
    Load the JSON file and return a cleaned list of class dicts.
    Each dict has:
        id         : int  — unique index
        section    : str  — class/section name
        instructor : str  — instructor name
        course     : str  — course code/name

    Rows with no course, or where the section field contains an
    embedded instructor name (very long with whitespace), are cleaned.
    """
    with open(json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    classes = []
    for entry in raw:
        section    = entry.get("class", "").strip()
        instructor = entry.get("Instructor", "").strip()
        course     = entry.get("course", "").strip()

        # Skip rows with no course
        if not course:
            continue

        # Skip fully blank rows
        if not section and not instructor:
            continue

        # Some rows have the instructor embedded inside the "class" field
        # as a very long whitespace-padded string — normalise them.
        if len(section) > 60:
            section = ""

        classes.append({
            "id":         len(classes),
            "section":    section    or "UNKNOWN_SECTION",
            "instructor": instructor or "UNKNOWN_INSTRUCTOR",
            "course":     course,
        })

    print(f"Loaded {len(classes)} classes from '{json_path}'.")
    return classes


# ─────────────────────────────────────────────────────────────
#  STEP 2 — BUILD CSP VARIABLES
# ─────────────────────────────────────────────────────────────

def build_variables(model, classes, num_days, num_slots, num_rooms):
    """
    Create one BoolVar per (class, day, slot, room) combination.

    x[(c, d, s, r)] = 1  means:
        class c is held on day d, in time slot s, in room r.
    """
    x = {}
    for cls in classes:
        c = cls["id"]
        for d in range(num_days):
            for s in range(num_slots):
                for r in range(num_rooms):
                    x[(c, d, s, r)] = model.NewBoolVar(f"x_c{c}_d{d}_s{s}_r{r}")
    return x


# ─────────────────────────────────────────────────────────────
#  STEP 3 — ADD CONSTRAINTS
# ─────────────────────────────────────────────────────────────

def constraint_each_class_scheduled_once(model, x, classes, num_days, num_slots, num_rooms):
    """
    Every class must appear in the timetable exactly once —
    assigned to exactly one (day, slot, room).
    """
    for cls in classes:
        c = cls["id"]
        model.AddExactlyOne(
            x[(c, d, s, r)]
            for d in range(num_days)
            for s in range(num_slots)
            for r in range(num_rooms)
        )


def constraint_one_class_per_room_per_slot(model, x, classes, num_days, num_slots, num_rooms):
    """
    Constraint 3 — A room can hold at most 1 class per (day, slot).
    """
    for d in range(num_days):
        for s in range(num_slots):
            for r in range(num_rooms):
                model.AddAtMostOne(
                    x[(cls["id"], d, s, r)] for cls in classes
                )


def constraint_same_section_not_same_slot(model, x, classes, num_days, num_slots, num_rooms):
    """
    Constraint 1 — Two classes of the same section cannot share a (day, slot).
    """
    section_map = defaultdict(list)
    for cls in classes:
        section_map[cls["section"]].append(cls["id"])

    for section, ids in section_map.items():
        if len(ids) < 2:
            continue
        for d in range(num_days):
            for s in range(num_slots):
                # Sum over all rooms: at most one class from this section per slot
                model.AddAtMostOne(
                    x[(c, d, s, r)]
                    for c in ids
                    for r in range(num_rooms)
                )


def constraint_same_instructor_not_same_slot(model, x, classes, num_days, num_slots, num_rooms):
    """
    Constraint 2 — An instructor cannot teach two classes at the same (day, slot).
    """
    instructor_map = defaultdict(list)
    for cls in classes:
        instructor_map[cls["instructor"]].append(cls["id"])

    for instructor, ids in instructor_map.items():
        if len(ids) < 2:
            continue
        for d in range(num_days):
            for s in range(num_slots):
                model.AddAtMostOne(
                    x[(c, d, s, r)]
                    for c in ids
                    for r in range(num_rooms)
                )


# ─────────────────────────────────────────────────────────────
#  STEP 4 — SOLVE
# ─────────────────────────────────────────────────────────────

def solve(classes, num_days, num_slots, num_rooms, time_limit=120):
    """
    Build the CP-SAT model, attach all constraints, and run the solver.
    Returns (solver, variable_dict, status_code).
    """
    model  = cp_model.CpModel()
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit

    print("Building variables ...")
    x = build_variables(model, classes, num_days, num_slots, num_rooms)

    print("Adding constraints ...")
    constraint_each_class_scheduled_once     (model, x, classes, num_days, num_slots, num_rooms)
    constraint_one_class_per_room_per_slot   (model, x, classes, num_days, num_slots, num_rooms)
    constraint_same_section_not_same_slot    (model, x, classes, num_days, num_slots, num_rooms)
    constraint_same_instructor_not_same_slot (model, x, classes, num_days, num_slots, num_rooms)

    print("Solving ...")
    status = solver.Solve(model)
    return solver, x, status


# ─────────────────────────────────────────────────────────────
#  STEP 5 — EXTRACT RESULTS
# ─────────────────────────────────────────────────────────────

def extract_schedule(solver, x, classes, num_days, num_slots, num_rooms):
    """
    Walk every variable and collect the ones set to 1 by the solver.
    Returns a list of dicts, one entry per scheduled class.
    """
    schedule = []
    for cls in classes:
        c = cls["id"]
        for d in range(num_days):
            for s in range(num_slots):
                for r in range(num_rooms):
                    if solver.Value(x[(c, d, s, r)]) == 1:
                        schedule.append({
                            **cls,
                            "day":  d,
                            "slot": s,
                            "room": r,
                        })
    return schedule


# ─────────────────────────────────────────────────────────────
#  STEP 6 — DISPLAY
# ─────────────────────────────────────────────────────────────

def print_timetable(schedule, num_days, num_slots):
    """
    Print a 2-D timetable grid.
      Rows = time slots  |  Columns = days
      Cell = Course  Section  RmXX
    """
    # grid[day][slot] = list of scheduled entries
    grid = [[[] for _ in range(num_slots)] for _ in range(num_days)]
    for entry in schedule:
        grid[entry["day"]][entry["slot"]].append(entry)

    col_w  = 40
    slot_w = 14
    sep    = "+" + ("-" * slot_w) + ("+" + "-" * col_w) * num_days + "+"

    # Column header
    header = f"|{'Time':^{slot_w}}"
    for d in range(num_days):
        header += f"|{DAY_LABELS[d]:^{col_w}}"
    header += "|"

    print(sep)
    print(header)
    print(sep)

    for s in range(num_slots):
        # Build cell lines for each day
        cells = []
        max_lines = 1
        for d in range(num_days):
            lines = [
                f"{e['course']}  {e['section']}  Rm{e['room']}"[:col_w - 2]
                for e in grid[d][s]
            ]
            cells.append(lines)
            max_lines = max(max_lines, len(lines))

        for ln in range(max_lines):
            time_label = SLOT_LABELS[s] if ln == 0 else ""
            row = f"|{time_label:^{slot_w}}"
            for d in range(num_days):
                cell_text = cells[d][ln] if ln < len(cells[d]) else ""
                row += f"|{cell_text:<{col_w}}"
            print(row + "|")

        print(sep)


def print_schedule_list(schedule):
    """Print a flat sorted list of every scheduled class."""
    fmt = "{:<4} {:<10} {:<14} {:<4} {:<22} {:<20} {}"
    print()
    print(fmt.format("#", "Day", "Time", "Rm", "Course", "Section", "Instructor"))
    print("-" * 90)
    for i, e in enumerate(sorted(schedule, key=lambda x: (x["day"], x["slot"], x["room"])), 1):
        print(fmt.format(
            i,
            DAY_LABELS[e["day"]],
            SLOT_LABELS[e["slot"]],
            e["room"],
            e["course"],
            e["section"],
            e["instructor"],
        ))
    print("-" * 90)
    print(f"Total scheduled: {len(schedule)}")


# ─────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(description="CSP Timetable Generator")
    parser.add_argument("--json", default=DEFAULT_JSON,
                        help="Path to classes JSON file")
    parser.add_argument("--days", type=int, default=NUM_DAYS,
                        help="Number of days to schedule (default 1)")
    return parser.parse_args()


def check_feasibility(classes, num_days, num_slots):
    """
    Warn if any section or instructor has more classes than available slots.
    This is a quick sanity check before invoking the solver.
    """
    available = num_days * num_slots

    section_counts    = defaultdict(int)
    instructor_counts = defaultdict(int)
    for cls in classes:
        section_counts[cls["section"]]       += 1
        instructor_counts[cls["instructor"]] += 1

    worst_section    = max(section_counts,    key=section_counts.get)
    worst_instructor = max(instructor_counts, key=instructor_counts.get)

    if section_counts[worst_section] > available:
        print(
            f"WARNING: Section '{worst_section}' has {section_counts[worst_section]} classes "
            f"but only {available} slots available. Increase --days."
        )
    if instructor_counts[worst_instructor] > available:
        print(
            f"WARNING: Instructor '{worst_instructor}' has {instructor_counts[worst_instructor]} "
            f"classes but only {available} slots available. Increase --days."
        )


def main():
    args    = parse_args()
    classes = load_classes(args.json)

    check_feasibility(classes, args.days, NUM_SLOTS)

    solver, x, status = solve(classes, args.days, NUM_SLOTS, NUM_ROOMS)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        print(f"\nSolution found  [{solver.StatusName(status)}]\n")
        schedule = extract_schedule(solver, x, classes, args.days, NUM_SLOTS, NUM_ROOMS)
        print_timetable(schedule, args.days, NUM_SLOTS)
        print_schedule_list(schedule)
    else:
        print(f"\nNo solution found  [{solver.StatusName(status)}]")
        print("Try:  python timetable_generator.py --days 5")


if __name__ == "__main__":
    main()