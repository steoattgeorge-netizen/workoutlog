"""Workout rules: validation, save, history, search, edit, delete, compare."""

from datetime import datetime

import db


def init() -> None:
    db.init_db()


def _clean_title(title) -> str | None:
    text = (title or "").strip()
    return text or None


def _parse_date(value: str):
    text = (value or "").strip()
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return None
    return text


def _parse_exercise(raw: dict, index: int):
    """Return (record, error). Blank rows are skipped (record is None, error is None)."""
    name = str(raw.get("name", "")).strip()
    weight_text = str(raw.get("weight", "")).strip()
    sets_text = str(raw.get("sets", "")).strip()
    reps_text = str(raw.get("reps", "")).strip()
    if not any((name, weight_text, sets_text, reps_text)):
        return None, None

    label = f"Exercise {index}"
    if not name:
        return None, f"{label}: enter a name."
    try:
        weight = float(weight_text)
    except ValueError:
        return None, f"{label}: weight must be a number."
    if weight < 0:
        return None, f"{label}: weight cannot be negative."
    if not sets_text.isdigit() or int(sets_text) <= 0:
        return None, f"{label}: sets must be a whole number greater than zero."
    if not reps_text.isdigit() or int(reps_text) <= 0:
        return None, f"{label}: reps must be a whole number greater than zero."
    return {
        "name": name,
        "weight": weight,
        "sets": int(sets_text),
        "reps": int(reps_text),
    }, None


def validate_workout(date: str, title: str, exercises: list) -> tuple[str | None, str | None, list, str | None]:
    """Return (date, title, exercise records, error)."""
    parsed_date = _parse_date(date)
    if parsed_date is None:
        return None, None, [], "Date must be YYYY-MM-DD."
    clean_title = _clean_title(title)
    if clean_title is not None and len(clean_title) > 80:
        return None, None, [], "Title must be 80 characters or fewer."

    records = []
    for index, raw in enumerate(exercises, start=1):
        record, error = _parse_exercise(raw, index)
        if error:
            return None, None, [], error
        if record:
            records.append(record)
    if not records:
        return None, None, [], "Add at least one exercise."
    return parsed_date, clean_title, records, None


def _insert_exercises(conn, workout_id: int, records: list) -> None:
    conn.executemany(
        """
        INSERT INTO exercises (workout_id, name, weight, sets, reps)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (workout_id, row["name"], row["weight"], row["sets"], row["reps"])
            for row in records
        ],
    )


def save_workout(date: str, title: str, exercises: list) -> tuple[bool, str, int | None]:
    parsed_date, clean_title, records, error = validate_workout(date, title, exercises)
    if error:
        return False, error, None
    with db.connect() as conn:
        cursor = conn.execute(
            "INSERT INTO workouts (date, title) VALUES (?, ?)",
            (parsed_date, clean_title),
        )
        workout_id = cursor.lastrowid
        _insert_exercises(conn, workout_id, records)
    return True, "Workout saved.", workout_id


def update_workout(workout_id: int, date: str, title: str, exercises: list) -> tuple[bool, str]:
    parsed_date, clean_title, records, error = validate_workout(date, title, exercises)
    if error:
        return False, error
    with db.connect() as conn:
        existing = conn.execute(
            "SELECT workout_id FROM workouts WHERE workout_id = ?",
            (workout_id,),
        ).fetchone()
        if existing is None:
            return False, "Workout not found."
        conn.execute(
            "UPDATE workouts SET date = ?, title = ? WHERE workout_id = ?",
            (parsed_date, clean_title, workout_id),
        )
        conn.execute("DELETE FROM exercises WHERE workout_id = ?", (workout_id,))
        _insert_exercises(conn, workout_id, records)
    return True, "Workout updated."


def delete_workout(workout_id: int) -> tuple[bool, str]:
    with db.connect() as conn:
        existing = conn.execute(
            "SELECT workout_id FROM workouts WHERE workout_id = ?",
            (workout_id,),
        ).fetchone()
        if existing is None:
            return False, "Workout not found."
        conn.execute("DELETE FROM workouts WHERE workout_id = ?", (workout_id,))
    return True, "Workout deleted."


def _workout_dict(row, exercises=None) -> dict:
    item = {
        "workout_id": row["workout_id"],
        "date": row["date"],
        "title": row["title"] or "",
    }
    if exercises is not None:
        item["exercises"] = exercises
    return item


def _exercise_dict(row) -> dict:
    return {
        "exercise_id": row["exercise_id"],
        "name": row["name"],
        "weight": row["weight"],
        "sets": row["sets"],
        "reps": row["reps"],
    }


def _exercises_for(conn, workout_id: int) -> list:
    rows = conn.execute(
        """
        SELECT exercise_id, name, weight, sets, reps
        FROM exercises
        WHERE workout_id = ?
        ORDER BY exercise_id
        """,
        (workout_id,),
    ).fetchall()
    return [_exercise_dict(row) for row in rows]


def list_workouts() -> list:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT workout_id, date, title
            FROM workouts
            ORDER BY date ASC, workout_id ASC
            """
        ).fetchall()
        workouts = []
        for row in rows:
            item = _workout_dict(row)
            item["exercise_count"] = conn.execute(
                "SELECT COUNT(*) AS n FROM exercises WHERE workout_id = ?",
                (row["workout_id"],),
            ).fetchone()["n"]
            workouts.append(item)
    return workouts


def get_workout(workout_id: int):
    with db.connect() as conn:
        row = conn.execute(
            "SELECT workout_id, date, title FROM workouts WHERE workout_id = ?",
            (workout_id,),
        ).fetchone()
        if row is None:
            return None
        return _workout_dict(row, _exercises_for(conn, workout_id))


def search_workouts(term: str) -> list:
    query = (term or "").strip()
    if not query:
        return []
    like = f"%{query}%"
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT w.workout_id, w.date, w.title
            FROM workouts w
            LEFT JOIN exercises e ON e.workout_id = w.workout_id
            WHERE w.date LIKE ? COLLATE NOCASE
               OR IFNULL(w.title, '') LIKE ? COLLATE NOCASE
               OR IFNULL(e.name, '') LIKE ? COLLATE NOCASE
            ORDER BY w.date ASC, w.workout_id ASC
            """,
            (like, like, like),
        ).fetchall()
        found = []
        for row in rows:
            item = _workout_dict(row)
            item["exercise_count"] = conn.execute(
                "SELECT COUNT(*) AS n FROM exercises WHERE workout_id = ?",
                (row["workout_id"],),
            ).fetchone()["n"]
            found.append(item)
    return found


def format_weight(weight: float) -> str:
    number = float(weight)
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def _weights_on(conn, name: str, date: str) -> list:
    rows = conn.execute(
        """
        SELECT e.weight
        FROM exercises e
        JOIN workouts w ON w.workout_id = e.workout_id
        WHERE e.name = ? COLLATE NOCASE AND w.date = ?
        ORDER BY e.exercise_id ASC
        """,
        (name.strip(), date),
    ).fetchall()
    return [row["weight"] for row in rows]


def compare_weights(name: str, first_date: str, second_date: str) -> tuple[bool, str]:
    exercise = (name or "").strip()
    if not exercise:
        return False, "Enter an exercise name."
    first = _parse_date(first_date)
    second = _parse_date(second_date)
    if first is None or second is None:
        return False, "Both dates must be YYYY-MM-DD."

    with db.connect() as conn:
        first_weights = _weights_on(conn, exercise, first)
        second_weights = _weights_on(conn, exercise, second)

    missing = []
    if not first_weights:
        missing.append(first)
    if not second_weights:
        missing.append(second)
    if missing:
        dates = " and ".join(missing)
        return False, f"No record for {exercise} on {dates}."

    first_weight = first_weights[0]
    second_weight = second_weights[0]
    difference = second_weight - first_weight
    if difference > 0:
        change = "Increase"
    elif difference < 0:
        change = "Decrease"
    else:
        change = "No change"

    lines = [
        exercise,
        f"{first}: {format_weight(first_weight)} kg",
        f"{second}: {format_weight(second_weight)} kg",
        f"Difference: {format_weight(difference)} kg ({change})",
    ]
    if len(first_weights) > 1 or len(second_weights) > 1:
        lines.append("More than one record exists on a date. The earliest record on each date is compared.")
    return True, "\n".join(lines)
