"""A deterministic, rule-based coach wrapped as a Pydantic AI ``FunctionModel``.

It is used when there is no API key (``AI_MODEL=test``), as the fallback when a
real model is unavailable, and the baseline the evals compare models with. It picks a routine
for the goal (upper body, run, swim, ...) and fills it slot by slot, choosing the
best exercise the user's equipment allows, and progresses from the last workout.
As a fallback its plan is not checked by the agent's output validator, so it uses
the same safety rules from ``catalog`` while it builds the plan.
"""

import json
import re

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.catalog import (
    CATALOG_BY_NAME,
    CatalogEntry,
    Routine,
    quoted_phrases,
    routine_for,
    session_minutes,
    should_avoid_impact,
)
from app.schemas import PlanRequest

# Each slot lists exercises from best to fallback; the first one the user's
# equipment allows is used. Bodyweight options always come last.
SQUAT = ["Barbell back squat", "Goblet squat", "Leg press", "Bodyweight squats"]
PUSH = [
    "Barbell bench press",
    "Dumbbell bench press",
    "Chest press machine",
    "Push-ups",
]
PULL = [
    "Barbell bent-over row",
    "One-arm dumbbell row",
    "Seated cable row",
    "Banded rows",
    "Prone Y-raises",
]
HINGE = [
    "Barbell deadlift",
    "Dumbbell Romanian deadlift",
    "Kettlebell swings",
    "Glute bridges",
]
PRESS = [
    "Barbell overhead press",
    "Dumbbell shoulder press",
    "Kettlebell clean and press",
    "Pike push-ups",
]
CORE = ["Pallof press", "Plank hold (seconds)", "Dead bugs"]
SLOTS: dict[Routine, list[tuple[str, list[str]]]] = {
    "strength": [
        ("squat", SQUAT),
        ("push", PUSH),
        ("pull", PULL),
        ("hinge", HINGE),
        ("press", PRESS),
        ("core", CORE),
    ],
    "upper": [
        ("push", PUSH),
        ("pull", PULL),
        ("press", PRESS),
        ("back", ["Lat pulldown", "Band pull-aparts", "Bird dogs"]),
        ("arms", ["Chair dips"]),
        ("core", CORE),
    ],
    "lower": [
        ("squat", SQUAT),
        ("hinge", HINGE),
        ("legs", ["Reverse lunges"]),
        ("hold", ["Banded lateral walks", "Wall sit (seconds)"]),
        ("calves", ["Calf raises"]),
        ("core", CORE),
    ],
    "core": [
        ("core", ["Dead bugs", "Plank hold (seconds)"]),
        ("core", ["Pallof press", "Bird dogs"]),
        ("core", ["Turkish get-up", "Mountain climbers", "Bird dogs"]),
        ("core", ["Plank hold (seconds)", "Dead bugs"]),
        ("hips", ["Glute bridges"]),
    ],
    "cardio": [
        (
            "engine",
            [
                "Freestyle laps",
                "Rowing machine intervals (seconds)",
                "Bike sprint intervals (seconds)",
                "Kettlebell swings",
                "Fast step-ups",
            ],
        ),
        ("legs", ["Goblet squat", "Reverse lunges", "Bodyweight squats"]),
        (
            "conditioning",
            ["Dumbbell thrusters", "Mountain climbers", "Fast step-ups", "Push-ups"],
        ),
        (
            "easy",
            [
                "Kickboard laps",
                "Steady bike ride (minutes)",
                "Banded lateral walks",
                "Glute bridges",
            ],
        ),
        ("core", ["Plank hold (seconds)", "Dead bugs"]),
    ],
    "run": [
        ("easy", ["Easy run (minutes)", "Brisk walk (minutes)"]),
        ("legs", ["Goblet squat", "Reverse lunges", "Bodyweight squats"]),
        ("hinge", ["Dumbbell Romanian deadlift", "Glute bridges"]),
        ("calves", ["Calf raises"]),
        ("core", ["Plank hold (seconds)", "Dead bugs"]),
    ],
    "ride": [
        ("easy", ["Steady bike ride (minutes)", "Brisk walk (minutes)"]),
        ("engine", ["Bike sprint intervals (seconds)", "Fast step-ups"]),
        ("squat", SQUAT),
        ("hinge", HINGE),
        ("core", ["Plank hold (seconds)", "Dead bugs"]),
        ("stretch", ["Hip flexor stretch (seconds)"]),
    ],
    # Without a pool this is dry-land training for swimmers.
    "swim": [
        ("engine", ["Freestyle laps", "Rowing machine intervals (seconds)"]),
        ("easy", ["Kickboard laps", "Fast step-ups"]),
        ("pull", PULL),
        ("push", ["Push-ups"]),
        ("hips", ["Glute bridges"]),
        ("core", ["Plank hold (seconds)", "Dead bugs"]),
    ],
    "boxing": [
        ("boxing", ["Shadow boxing (seconds)"]),
        ("push", ["Push-ups"]),
        ("legs", ["Goblet squat", "Bodyweight squats"]),
        ("conditioning", ["Dumbbell thrusters", "Mountain climbers", "Fast step-ups"]),
        ("pull", PULL),
        ("core", CORE),
    ],
    "mobility": [
        ("stretch", ["World's greatest stretch"]),
        ("stretch", ["Cat-cow"]),
        ("stretch", ["Hamstring stretch (seconds)"]),
        ("stretch", ["Band pull-aparts", "Downward dog to cobra"]),
        ("stretch", ["Hip flexor stretch (seconds)"]),
        ("core", ["Bird dogs", "Glute bridges"]),
    ],
}
CUES = {
    "squat": "Sit down between your heels; knees track over toes.",
    "push": "Ribs down, lower with control, press smoothly.",
    "pull": "Squeeze your shoulder blades together on every rep.",
    "hinge": "Hips back, flat back, feel the hamstrings stretch.",
    "back": "Move slowly and feel your back do the work.",
    "press": "Brace your belly and press without arching your back.",
    "arms": "Elbows point straight back; stop before the shoulders pinch.",
    "core": "Brace like you're about to be poked in the belly.",
    "legs": "Stay tall and push through the whole foot.",
    "hips": "Push through your heels and squeeze at the top.",
    "hold": "Keep steady tension and breathe all the way through.",
    "calves": "Rise slowly, pause at the top, lower slowly.",
    "engine": "Hard but controlled; keep breathing steadily.",
    "easy": "Easy pace: you should still be able to talk.",
    "boxing": "Hands up, stay light on your feet, snap punches back.",
    "conditioning": "Smooth reps beat fast sloppy ones.",
    "stretch": "Slow breaths; move only in a pain-free range.",
}
ICONS: dict[Routine, str] = {
    "cardio": "running",
    "run": "running",
    "ride": "cycling",
    "swim": "swimming",
    "boxing": "boxing",
    "mobility": "yoga",
}
MAX_PROGRESS_REPS = 50
SAFETY_NOTE = "Skip any move that hurts; ask a professional if unsure. "


def _latest_request(messages: list[ModelMessage]) -> PlanRequest:
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in message.parts:
            if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                return PlanRequest.model_validate(json.loads(part.content))
    raise ValueError("No training request in the conversation.")


def _allowed(entry: CatalogEntry, equipment: set[str], avoid_impact: bool) -> bool:
    has_gear = entry.equipment == "bodyweight" or entry.equipment in equipment
    return has_gear and not (avoid_impact and entry.high_impact)


def _last_reps(request: PlanRequest) -> dict[str, list[int]]:
    """'Goblet squat 12, 12, 10' -> {'goblet squat': [12, 12, 10]}."""
    if request.last_workout is None:
        return {}
    done = {}
    for line in request.last_workout.exercises:
        match = re.match(r"\s*(.*?)[\s:·-]*([\d,\s]+)$", line)
        if match and match.group(1):
            done[match.group(1).casefold()] = [
                int(value) for value in re.findall(r"\d+", match.group(2))
            ]
    return done


def _dose(entry: CatalogEntry, level: str, minutes: int) -> tuple[int, int, int]:
    """(sets, reps per set, rest seconds) for this exercise and level."""
    beginner, advanced = "begin" in level, "advan" in level
    sets = 2 if entry.focus == "mobility" else 4 if advanced else 3
    if entry.seconds_per_rep >= 60:  # minutes-based: about 40% of the session
        return 1, min(max(4, minutes * 2 // 5), 20 if beginner else 40), 0
    if entry.seconds_per_rep >= 45:  # pool laps
        return sets, 4 if beginner else 6, 45
    if entry.seconds_per_rep >= 20:  # Turkish get-up
        return sets, 2, 60
    if entry.seconds_per_rep == 1:  # timed holds and intervals
        return sets, 30 if beginner else 45, 30
    reps = 8 if advanced and entry.focus == "strength" else 12 if beginner else 10
    rest = {"strength": 120 if advanced else 90, "cardio": 45, "core": 45}.get(
        entry.focus, 20
    )
    return sets, reps, rest


def _fit_minutes(rows: list[dict], minutes: int) -> None:
    """Shorten the session in place: fewer sets first, then fewer exercises.

    Short sessions keep several exercises with 1-2 sets instead of one long one.
    """

    def total() -> float:
        return session_minutes(
            [(r["name"], [r["reps"]] * r["sets"], r["rest_seconds"]) for r in rows]
        )

    while total() > minutes:
        longest = max(rows, key=lambda row: row["sets"])
        if longest["sets"] > 2 or (longest["sets"] == 2 and len(rows) <= 4):
            longest["sets"] -= 1
        elif len(rows) > 1:
            rows.pop()
        else:  # one set that is still too long (pool laps): do fewer reps
            longest["reps"] = max(1, longest["reps"] - 1)
            if longest["reps"] == 1:
                return


def build_plan(request: PlanRequest) -> dict:
    level = request.experience_level.casefold()
    routine = routine_for(request.goal, request.plan_name)
    equipment = set(request.equipment) or {"bodyweight"}
    avoid_impact = should_avoid_impact(request.notes)
    quoted = quoted_phrases(request.notes)
    last = _last_reps(request)

    rows: list[dict] = []
    used: set[str] = set()
    for slot, names in SLOTS[routine]:
        for name in names:
            entry = CATALOG_BY_NAME[name.casefold()]
            if (
                name in used
                or not _allowed(entry, equipment, avoid_impact)
                or any(phrase in name.casefold() for phrase in quoted)
            ):
                continue
            sets, reps, rest = _dose(entry, level, request.minutes_per_session)
            cue = CUES[slot]
            best = max(last.get(name.casefold(), [0]))
            if 0 < best < MAX_PROGRESS_REPS and entry.seconds_per_rep < 20:
                reps = best + 1
                cue = f"Last time {best}: aim for {reps}."
            rows.append(
                {
                    "name": name,
                    "sets": sets,
                    "reps": reps,
                    "rest_seconds": rest,
                    "notes": cue,
                }
            )
            used.add(name)
            break
    if not rows:  # the notes ruled everything out: one easy bodyweight move
        rows = [
            {
                "name": "Bodyweight squats",
                "sets": 1,
                "reps": 10,
                "rest_seconds": 0,
                "notes": CUES["squat"],
            }
        ]
    _fit_minutes(rows, request.minutes_per_session)

    icon = ICONS.get(routine, "weights")
    if routine == "cardio" and "pool" in equipment:
        icon = "swimming"
    elif routine == "cardio" and "bike" in equipment:
        icon = "cycling"
    goal = request.goal.rstrip(".!")
    title = request.plan_name or f"{goal[:1].upper()}{goal[1:]} plan"
    progress = (
        f"It builds on {request.last_workout.name}. "
        if request.last_workout is not None
        else ""
    )
    return {
        "title": title[:60],
        "icon": icon,
        "exercises": [
            row | {"reps": ", ".join([str(row["reps"])] * row["sets"])} for row in rows
        ],
        "coach_notes": (
            f"{SAFETY_NOTE if avoid_impact else ''}{progress}"
            f"{request.frequency_per_week} days a week, about "
            f"{request.minutes_per_session} minutes each. When every set feels easy, "
            "add a rep or a little weight."
        )[:200],
    }


def baseline_function(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    plan = build_plan(_latest_request(messages))
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, plan)])


def baseline_model() -> FunctionModel:
    return FunctionModel(baseline_function, model_name="baseline")
