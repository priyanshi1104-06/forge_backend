from groq import Groq
from app.config import GROQ_KEY

MODEL = "llama-3.3-70b-versatile"


def _fallback_recommendation(
    profile: dict,
    goal: str,
    include_diet: bool,
    include_workout: bool,
    reason: str,
) -> str:
    age = profile.get("age") or "your age"
    weight = profile.get("weight_kg") or "your current weight"
    height = profile.get("height_cm") or "your height"
    experience = profile.get("experience_level") or "beginner"

    sections = [
        "AI service is temporarily unavailable, so here is a practical backup recommendation.",
        "",
        f"Profile: age {age}, weight {weight} kg, height {height} cm, experience level {experience}.",
        f"Goal: {goal}.",
    ]

    if include_workout:
        sections.extend(
            [
                "",
                "Weekly workout plan:",
                "Day 1: Full body strength - squats, push-ups, rows, lunges, plank. Do 3 sets of 8-12 reps.",
                "Day 2: Low-intensity cardio - 30-40 minutes of brisk walking, cycling, or incline treadmill.",
                "Day 3: Upper body - shoulder press, rows, chest press or push-ups, biceps curls, triceps extensions. Do 3 sets of 10-12 reps.",
                "Day 4: Rest or mobility - 15-20 minutes of stretching and light walking.",
                "Day 5: Lower body - squats, Romanian deadlifts, step-ups, glute bridges, calf raises. Do 3 sets of 8-12 reps.",
                "Day 6: Cardio intervals - 5 minute warm-up, then 8 rounds of 30 seconds hard and 90 seconds easy.",
                "Day 7: Rest.",
                "Progression: when all sets feel comfortable, add a small amount of weight or 1-2 reps next week.",
            ]
        )

    if include_diet:
        sections.extend(
            [
                "",
                "Daily nutrition guide:",
                "Protein: include a lean protein source in every meal, such as eggs, paneer, tofu, chicken, fish, dal, or Greek yogurt.",
                "Carbs: choose rice, roti, oats, potatoes, fruit, or whole grains around workouts.",
                "Fats: include small portions of nuts, seeds, olive oil, avocado, or peanut butter.",
                "Plate method: half vegetables, one quarter protein, one quarter carbs, plus water.",
                "For fat loss, keep portions slightly smaller than maintenance. For muscle gain, add one extra protein-rich snack.",
            ]
        )

    sections.extend(
        [
            "",
            "Recovery: sleep 7-9 hours, warm up before training, and stop if you feel sharp pain.",
            f"Technical note: Groq request failed with: {reason}",
        ]
    )

    return "\n".join(sections)


def get_recommendation(profile: dict, goal: str, include_diet: bool, include_workout: bool) -> str:
    if not GROQ_KEY:
        return _fallback_recommendation(
            profile,
            goal,
            include_diet,
            include_workout,
            "GROQ_API_KEY is not set",
        )

    prompt = f"""
    Create a personalized fitness plan for:
    - Age: {profile.get('age')}
    - Weight: {profile.get('weight_kg')}kg
    - Height: {profile.get('height_cm')}cm
    - Goal: {goal}
    - Experience: {profile.get('experience_level')}

    {"Include a detailed weekly workout split with sets and reps." if include_workout else ""}
    {"Include a daily meal plan with macros and calories." if include_diet else ""}
    Be specific and practical.
    """

    try:
        client = Groq(api_key=GROQ_KEY)
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            timeout=30,
        )
        content = response.choices[0].message.content
    except Exception as error:
        return _fallback_recommendation(
            profile,
            goal,
            include_diet,
            include_workout,
            str(error) or error.__class__.__name__,
        )

    if not content:
        return _fallback_recommendation(
            profile,
            goal,
            include_diet,
            include_workout,
            "Groq returned an empty response",
        )

    return content
