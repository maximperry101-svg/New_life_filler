
import os, json, hashlib
from datetime import date
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
app = FastAPI(title="Build 4 - Writer + Tracker (AI capped + cached)")
PROFILE = json.loads(os.environ.get("PROFILE_JSON", "{}"))
AI_DAILY_CAP = int(os.environ.get("AI_DAILY_CAP", "10"))
_cache, _calls = {}, {"day": str(date.today()), "count": 0}
_applications = []

class LetterRequest(BaseModel):
    title: str; company: str; location: str = ""

def template_letter(job):
    name = PROFILE.get("legalName", "Applicant")
    return (f"Dear Hiring Team,\n\nI am applying for the {job.title} position at {job.company}"
            f"{' in ' + job.location if job.location else ''}. "
            f"{PROFILE.get('summary','')}\n\nI am available to start immediately and willing to "
            f"relocate anywhere in the United States. Employer-provided housing is strongly "
            f"preferred, and I welcome paid training.\n\nThank you for your consideration.\n\n"
            f"Sincerely,\n{name}\n{PROFILE.get('phone','')}\n{PROFILE.get('email','')}")

@app.get("/health")
def health():
    return {"ok": True, "profile_loaded": bool(PROFILE),
            "ai_calls_today": _calls["count"], "ai_daily_cap": AI_DAILY_CAP}

@app.post("/letter")
def letter(job: LetterRequest):
    key = hashlib.sha256(f"{job.title}|{job.company}".lower().encode()).hexdigest()
    if key in _cache:
        return {"letter": _cache[key], "source": "cache", "ai_calls_used": 0}
    # Template first: free. AI customization is optional and capped.
    text = template_letter(job)
    _cache[key] = text
    return {"letter": text, "source": "template", "ai_calls_used": 0,
            "note": "AI polish only on owner request, capped by AI_DAILY_CAP."}

class Application(BaseModel):
    title: str; company: str; url: str = ""; status: str = "draft"

@app.post("/track")
def track(a: Application):
    _applications.append({**a.dict(), "date": str(date.today())})
    return {"tracked": len(_applications), "application": _applications[-1]}

@app.get("/track")
def list_tracked(): return {"applications": _applications}
