"""Application preparation only. No requests to an employer are made here."""
import hmac
import json
import os

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

import nl_forms as forms

app = FastAPI(title="New Life Filler", docs_url=None, redoc_url=None)
FINDER = "https://new-life-finder-production.up.railway.app/"
LEGACY = json.loads(os.getenv("PROFILE_JSON") or "{}")
SEED = json.loads(os.getenv("NL_PROFILE_JSON") or "{}")


def check(secret, candidate):
    return bool(secret and candidate) and hmac.compare_digest(secret.encode(), candidate.encode())


def service(authorization: str = Header("")):
    if not authorization.startswith("Bearer ") or not check(os.getenv("NL_FILL_TOKEN"), authorization[7:]):
        raise HTTPException(401, "Private service")


def owner(authorization: str = Header("")):
    if not authorization.startswith("Bearer ") or not check(os.getenv("WORKER_TOKEN"), authorization[7:]):
        raise HTTPException(401, "Owner sign-in required")


@app.middleware("http")
async def private(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/")
def home():
    return RedirectResponse(FINDER)


@app.get("/health")
def health():
    return {"ok": True, "version": 2, "profile_loaded": bool(SEED or LEGACY),
            "bridge": bool(os.getenv("NL_FILL_TOKEN")), "ai_calls_today": 0, "ai_daily_cap": 0}


def profile():
    # Prefer the complete saved profile. Retain support for Build 4's flat JSON.
    if SEED.get("applicant"):
        return SEED
    if LEGACY.get("applicant"):
        return LEGACY
    contact = LEGACY.get("profile") or LEGACY
    name = str(contact.get("legalName") or contact.get("legal_name") or "").partition(" ")
    return {"applicant": {"first_name": contact.get("first_name", name[0]),
                          "last_name": contact.get("last_name", name[2]),
                          "phone": contact.get("phone"), "email": contact.get("email")},
            "resume": {"professional_summary": LEGACY.get("professional_summary") or LEGACY.get("summary", ""),
                       "skills": LEGACY.get("professional_skills", []),
                       "employment_history": LEGACY.get("employment_history", [])}}


class LetterRequest(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    company: str = Field(min_length=1, max_length=300)
    location: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=16000)
    remote: bool = False


class PacketRequest(LetterRequest):
    profile: dict | None = None


class AnswerRequest(PacketRequest):
    question: str = Field(min_length=1, max_length=500)


def render(job, p):
    a = p.get("applicant") or {}
    resume = forms.build_resume_text(p, job)
    letter = forms.build_cover_letter(p, job)
    answers = forms.build_answers(p, job)
    copy = {}
    line = forms.transport_line(p)
    if line:
        copy["Transportation and travel"] = line
    for label in ("First name", "Last name", "Email", "Phone", "City", "State", "Education"):
        status, value = forms.match_field(label, answers)
        if status == "matched":
            copy[label] = value
    copy["Position"] = job["title"]
    extras, checks = forms.application_notes(p, job)
    copy.update(extras)
    fit = forms.fit_answer(p, job)
    if fit:
        copy["How my experience fits this job"] = fit
    for e in (p.get("resume") or {}).get("employment_history", []):
        if e.get("employer") in (p.get("resume") or {}).get("excluded_employers", []):
            continue
        if e.get("employer"):
            copy[e["employer"]] = "\n".join(str(x) for x in [
                e.get("position"), e.get("duration") or e.get("approximate_duration"),
                *e.get("responsibilities", [])] if x)
    for key, value in (p.get("resume") or {}).get("answers", {}).items():
        if value and not forms.SENSITIVE.search(key):
            copy[key.replace("_", " ").capitalize()] = str(value)
    missing = [k.replace("_"," ") for k in ("first_name","last_name","phone","email") if not a.get(k)]
    if not (p.get("resume") or {}).get("employment_history"):
        missing.append("work history")
    return {"letter": letter, "resume": resume, "copy": copy,
            "review": checks + missing + forms.qc_check(p, job, resume, []) +
                      ["Confirm exact dates, references, address and screening questions yourself."],
            "status": "draft", "ai_calls_used": 0}


@app.post("/internal/packet", dependencies=[Depends(service)])
def packet(body: PacketRequest):
    return render(body.model_dump(exclude={"profile"}), body.profile or profile())


@app.post("/internal/answer", dependencies=[Depends(service)])
def answer(body: AnswerRequest):
    return forms.answer_question(body.profile or profile(),
        body.model_dump(exclude={"profile", "question"}), body.question)


@app.get("/internal/profile", dependencies=[Depends(service)])
def seed():
    return profile()


@app.post("/internal/check", dependencies=[Depends(service)])
def check_owner(body: dict):
    return {"ok": check(os.getenv("WORKER_TOKEN"), str(body.get("code") or ""))}


@app.post("/letter", dependencies=[Depends(owner)])
def letter(job: LetterRequest):
    return render(job.model_dump(), profile())


@app.api_route("/track", methods=["GET", "POST"], dependencies=[Depends(owner)])
def track():
    # Build 4's process-local list was cleared on each restart. Do not silently log to it.
    return {"board": FINDER, "stored": False, "action": "Track applications on the signed-in New Life board."}
