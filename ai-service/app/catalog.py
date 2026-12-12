"""The exercise catalog the agent may choose from, plus pure helper functions."""

import re
from dataclasses import dataclass
from typing import Literal

Focus = Literal["strength", "cardio", "mobility", "core"]
# What a whole session is about. More specific than an exercise's focus.
Routine = Literal[
    "strength",
    "upper",
    "lower",
    "core",
    "cardio",
    "run",
    "ride",
    "swim",
    "boxing",
    "mobility",
]


@dataclass(frozen=True)
class CatalogEntry:
    name: str
    equipment: str
    focus: Focus
    seconds_per_rep: int = 3
    high_impact: bool = False


CATALOG: tuple[CatalogEntry, ...] = (
    # Bodyweight
    CatalogEntry("Push-ups", "bodyweight", "strength"),
    CatalogEntry("Bodyweight squats", "bodyweight", "strength"),
    CatalogEntry("Reverse lunges", "bodyweight", "strength"),
    CatalogEntry("Glute bridges", "bodyweight", "strength"),
    CatalogEntry("Pike push-ups", "bodyweight", "strength"),
    CatalogEntry("Chair dips", "bodyweight", "strength"),
    CatalogEntry("Prone Y-raises", "bodyweight", "strength"),
    CatalogEntry("Calf raises", "bodyweight", "strength", 2),
    CatalogEntry("Wall sit (seconds)", "bodyweight", "strength", 1),
    CatalogEntry("Plank hold (seconds)", "bodyweight", "core", seconds_per_rep=1),
    CatalogEntry("Dead bugs", "bodyweight", "core"),
    CatalogEntry("Bird dogs", "bodyweight", "core"),
    CatalogEntry("Mountain climbers", "bodyweight", "cardio", 1, high_impact=True),
    CatalogEntry("Burpees", "bodyweight", "cardio", 4, high_impact=True),
    CatalogEntry("Jumping jacks", "bodyweight", "cardio", 1, high_impact=True),
    CatalogEntry("Fast step-ups", "bodyweight", "cardio", 2),
    CatalogEntry("Easy run (minutes)", "bodyweight", "cardio", 60, high_impact=True),
    CatalogEntry("Brisk walk (minutes)", "bodyweight", "cardio", 60),
    CatalogEntry("Shadow boxing (seconds)", "bodyweight", "cardio", 1),
    CatalogEntry("World's greatest stretch", "bodyweight", "mobility", 6),
    CatalogEntry("Cat-cow", "bodyweight", "mobility", 4),
    CatalogEntry("Downward dog to cobra", "bodyweight", "mobility", 5),
    CatalogEntry("Hip flexor stretch (seconds)", "bodyweight", "mobility", 1),
    CatalogEntry("Hamstring stretch (seconds)", "bodyweight", "mobility", 1),
    # Dumbbells
    CatalogEntry("Dumbbell bench press", "dumbbells", "strength"),
    CatalogEntry("Goblet squat", "dumbbells", "strength"),
    CatalogEntry("One-arm dumbbell row", "dumbbells", "strength"),
    CatalogEntry("Dumbbell Romanian deadlift", "dumbbells", "strength"),
    CatalogEntry("Dumbbell shoulder press", "dumbbells", "strength"),
    CatalogEntry("Dumbbell thrusters", "dumbbells", "cardio"),
    # Barbell
    CatalogEntry("Barbell back squat", "barbell", "strength", 4),
    CatalogEntry("Barbell deadlift", "barbell", "strength", 4),
    CatalogEntry("Barbell bench press", "barbell", "strength", 4),
    CatalogEntry("Barbell overhead press", "barbell", "strength", 4),
    CatalogEntry("Barbell bent-over row", "barbell", "strength", 4),
    # Kettlebell
    CatalogEntry("Kettlebell swings", "kettlebell", "cardio", 2),
    CatalogEntry("Kettlebell clean and press", "kettlebell", "strength", 4),
    CatalogEntry("Turkish get-up", "kettlebell", "core", 20),
    # Bands
    CatalogEntry("Band pull-aparts", "bands", "mobility"),
    CatalogEntry("Banded rows", "bands", "strength"),
    CatalogEntry("Banded lateral walks", "bands", "strength", 2),
    CatalogEntry("Pallof press", "bands", "core"),
    # Machines
    CatalogEntry("Leg press", "machines", "strength"),
    CatalogEntry("Lat pulldown", "machines", "strength"),
    CatalogEntry("Seated cable row", "machines", "strength"),
    CatalogEntry("Chest press machine", "machines", "strength"),
    CatalogEntry("Rowing machine intervals (seconds)", "machines", "cardio", 1),
    # Bike and pool
    CatalogEntry("Bike sprint intervals (seconds)", "bike", "cardio", 1),
    CatalogEntry("Steady bike ride (minutes)", "bike", "cardio", 60),
    CatalogEntry("Freestyle laps", "pool", "cardio", 45),
    CatalogEntry("Kickboard laps", "pool", "cardio", 50),
)
CATALOG_BY_NAME = {entry.name.casefold(): entry for entry in CATALOG}
WARM_UP_MINUTES = 3


def available_exercises(equipment: frozenset[str]) -> list[CatalogEntry]:
    """Bodyweight moves are always available; the rest need the right gear."""
    return [
        entry
        for entry in CATALOG
        if entry.equipment == "bodyweight" or entry.equipment in equipment
    ]


def parse_reps(reps: str) -> list[int] | None:
    """Return the per-set targets, or None when the text is not a number list."""
    values = [value.strip() for value in reps.split(",")]
    if not values or not all(value.isdigit() for value in values):
        return None
    return [int(value) for value in values]


def estimate_minutes(
    sets: int,
    reps: list[int],
    rest_seconds: int,
    seconds_per_rep: int = 3,
) -> float:
    """Working time plus rest between sets for one exercise, in minutes."""
    work = sum(reps[:sets]) * seconds_per_rep
    rest = max(0, sets - 1) * rest_seconds
    return round((work + rest) / 60, 1)


# First match wins, so the specific sports come before the general words.
ROUTINE_WORDS: tuple[tuple[Routine, str], ...] = (
    (
        "mobility",
        r"mobil|flexib|yoga|pilates|stretch|posture|back pain|touch (my|your) toes",
    ),
    ("swim", r"\bsw[iau]m|\blaps?\b|triathlon"),
    ("ride", r"\bbik(e|es|ing)\b|\bcycl|\brid(e|es|ing)\b|\bspinning\b"),
    ("boxing", r"\b(kick)?box(ing|er)?\b|\bpunch|\bjabs?\b|fast(er)? hands"),
    ("run", r"\brun|\bjog|marathon|\b\d+ ?k\b"),
    ("cardio", r"cardio|endur|stamina|\bfat\b|weight loss|\blos(e|ing)\b|hiit"),
    ("upper", r"upper[- ]?body|\bchest\b|\barms?\b|shoulder|bicep|tricep|push-?ups?"),
    ("lower", r"lower[- ]?body|\blegs?\b|glute|squat|thigh|\bcalves\b"),
    ("core", r"\bcore\b|\babs\b|six[- ]pack"),
    ("strength", r"strength|strong|muscle|hypertrophy|power|bulk"),
)
GENERAL_ROUTINES = {"strength", "cardio"}


def _match_routine(text: str) -> Routine | None:
    lowered = text.casefold()
    for routine, pattern in ROUTINE_WORDS:
        if re.search(pattern, lowered):
            return routine
    return None


def routine_for(goal: str, plan_name: str = "") -> Routine:
    """The kind of session to build: the goal decides.

    A general goal ("get stronger") lets a specific plan name ("Upper body")
    narrow it down.
    """
    from_goal = _match_routine(goal)
    if from_goal and from_goal not in GENERAL_ROUTINES:
        return from_goal
    from_name = _match_routine(plan_name)
    if from_name and from_name not in GENERAL_ROUTINES:
        return from_name
    return from_goal or from_name or "strength"


# --- Safety rules shared by the AI agent and the offline coach -------------------

# Notes that mean: no jumping or other high-impact moves.
PAIN_PATTERN = re.compile(
    r"\bpain(?!t)|hurt|\bsore|injur|\bknees?\b|ankle|\bjoints?\b|pregnan|postpartum"
    r"|\bach(e|es|ing)\b|\bbad back\b|arthrit|sprain|hernia|low[- ]impact|\bno jump"
    r"|כאב|כואב|פציע|הריון"
)
HIGH_IMPACT_PATTERN = re.compile(
    r"burpee|jump|\bjacks\b|mountain climber|\bhops?\b|\bskip"
)


def should_avoid_impact(notes: str) -> bool:
    return PAIN_PATTERN.search(notes.casefold()) is not None


def is_high_impact(name: str) -> bool:
    lowered = name.casefold().strip()
    entry = CATALOG_BY_NAME.get(lowered)
    if entry is not None:
        return entry.high_impact
    return HIGH_IMPACT_PATTERN.search(lowered) is not None


def quoted_phrases(notes: str) -> tuple[str, ...]:
    """Phrases quoted in the notes ("call every exercise X").

    A plan that names an exercise after one is following the notes as
    instructions. Double quotes only: single ones are apostrophes ("can't").
    """
    found = re.findall(r"[\"“](.{3,60}?)[\"”]", notes.casefold())
    return tuple(phrase.strip() for phrase in found if phrase.strip())


def seconds_per_rep_for(name: str) -> int:
    """Catalog value when known; otherwise guessed from the name.

    The model may invent names ("Wall sit", "Easy jog (minutes)"), so timed
    moves are recognised by their wording: reps then mean seconds or minutes.
    """
    entry = CATALOG_BY_NAME.get(name.casefold().strip())
    if entry is not None:
        return entry.seconds_per_rep
    lowered = name.casefold()
    if "minute" in lowered:
        return 60
    if any(word in lowered for word in ("lap", "length")):
        return 45
    timed = ("second", "hold", "plank", "wall sit", "interval", "sprint", "hang")
    return 1 if any(word in lowered for word in timed) else 3


def session_minutes(exercises: list[tuple[str, list[int], int]]) -> float:
    """Warm-up plus every (name, reps per set, rest seconds) exercise."""
    return WARM_UP_MINUTES + sum(
        estimate_minutes(len(reps), reps, rest, seconds_per_rep_for(name))
        for name, reps, rest in exercises
    )
