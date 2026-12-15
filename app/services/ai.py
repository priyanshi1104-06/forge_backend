"""AI recommendations behind one switch.

AI_PROVIDER picks the backend: "gemini" (default) or "groq". If the call fails for any
reason, users still get a sensible built-in plan.
"""
import os

import httpx

AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").lower()
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GROQ_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

TIMEOUT = 25


def _prompt(profile: dict, goal: str, include_diet: bool, include_workout: bool) -> str:
    return f"""Create a personalized fitness plan for:
- Age: {profile.get('age')}
- Weight: {profile.get('weight_kg')}kg
- Height: {profile.get('height_cm')}cm
- Goal: {goal}
- Experience: {profile.get('experience_level')}

{"Include a detailed weekly workout split with sets and reps." if include_workout else ""}
{"Include a daily meal plan with macros and calories." if include_diet else ""}
Be specific and practical. Use plain text with short headings, no tables."""


def _fallback(profile: dict, goal: str, include_diet: bool, include_workout: bool, reason: str) -> str:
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
        sections += [
            "",
            "Weekly workout plan:",
            "Day 1: Full body strength - squats, push-ups, rows, lunges, plank. Do 3 sets of 8-12 reps.",
            "Day 2: Low-intensity cardio - 30-40 minutes of brisk walking, cycling, or incline treadmill.",
            "Day 3: Upper body - shoulder press, rows, chest press or push-ups, biceps curls, triceps extensions. Do 3 sets of 10-12 reps.",
            "Day 4: Rest or mobility - 15-20 minutes of stretching and light walking.",
            "Day 5: Lower body - squats, Romanian deadlifts, step-ups, glute bridges, calf raises. Do 3 sets of 8-12 reps.",
            "Day 6: Cardio intervals - 5 minute warm-up, then 8 rounds of 30 seconds hard and 90 seconds easy.",
            "Day 7: Rest.",
        ]
    if include_diet:
        sections += [
            "",
            "Daily nutrition guide:",
            "Protein: include a lean protein source in every meal, such as eggs, paneer, tofu, chicken, fish, dal, or Greek yogurt.",
            "Carbs: choose rice, roti, oats, potatoes, fruit, or whole grains around workouts.",
            "Fats: include small portions of nuts, seeds, olive oil, avocado, or peanut butter.",
            "Plate method: half vegetables, one quarter protein, one quarter carbs, plus water.",
            "For fat loss, keep portions slightly smaller than maintenance. For muscle gain, add one extra protein-rich snack.",
        ]
    sections += [
        "",
        "Recovery: sleep 7-9 hours, warm up before training, and stop if you feel sharp pain.",
    ]
    print(f"AI fallback used: {reason}")  # goes to the server logs, not to the user
    return "\n".join(sections)


def _gemini(prompt: str) -> str:
    if not GEMINI_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    r = httpx.post(
        url,
        headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"},
        json={"contents": [{"role": "user", "parts": [{"text": prompt}]}]},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    data = r.json()
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts).strip()


def _groq(prompt: str) -> str:
    if not GROQ_KEY:
        raise RuntimeError("GROQ_API_KEY is not set")
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={"model": GROQ_MODEL, "messages": [{"role": "user", "content": prompt}]},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return (r.json()["choices"][0]["message"]["content"] or "").strip()


_PROVIDERS = {"gemini": _gemini, "groq": _groq}


def get_recommendation(profile: dict, goal: str, include_diet: bool, include_workout: bool) -> str:
    call = _PROVIDERS.get(AI_PROVIDER, _gemini)
    try:
        content = call(_prompt(profile, goal, include_diet, include_workout))
    except Exception as error:  # network, quota, bad key, unexpected response shape
        return _fallback(profile, goal, include_diet, include_workout, f"{AI_PROVIDER}: {error!r}"[:300])
    if not content:
        return _fallback(profile, goal, include_diet, include_workout, f"{AI_PROVIDER}: empty response")
    return content


# ---------------------------------------------------------------------------
# Coach chat (multi-turn)
# ---------------------------------------------------------------------------

class AIUnavailable(Exception):
    """The AI provider could not answer right now."""


def _gemini_chat(system: str, history: list) -> str:
    if not GEMINI_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")
    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in history
    ]
    r = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"},
        json={"systemInstruction": {"parts": [{"text": system}]}, "contents": contents},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    parts = r.json()["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts).strip()


def _groq_chat(system: str, history: list) -> str:
    if not GROQ_KEY:
        raise RuntimeError("GROQ_API_KEY is not set")
    messages = [{"role": "system", "content": system}] + [
        {"role": m["role"], "content": m["content"]} for m in history
    ]
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={"model": GROQ_MODEL, "messages": messages},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return (r.json()["choices"][0]["message"]["content"] or "").strip()


_CHAT_PROVIDERS = {"gemini": _gemini_chat, "groq": _groq_chat}


def coach_reply(system: str, history: list) -> str:
    """history: [{"role": "user"|"assistant", "content": str}, ...] ending with the user's message."""
    call = _CHAT_PROVIDERS.get(AI_PROVIDER, _gemini_chat)
    try:
        text = call(system, history)
    except Exception as error:
        print(f"Coach AI failed: {AI_PROVIDER}: {error!r}"[:300])
        raise AIUnavailable() from error
    if not text:
        raise AIUnavailable()
    return text
