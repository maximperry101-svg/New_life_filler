"""Offline résumé and answer tools adapted from the New Life command center."""
import os
import re

SENSITIVE = re.compile(r"\b(ssn|social security|disabilit\w*|veteran|military|identity|gender|sex\b|race|ethnic\w*|criminal|felony|convict\w*|"
                       r"arrest|background check|citizen|authorized to work|work authorization|legally authorized|sponsor|visa|"
                       r"pronoun|lgbt|religio|drug|salary history|date of birth|birth ?date|dob|marital|signature)\b", re.I)
def _a(p, k):
    return (p.get("applicant") or {}).get(k)


def transport_line(profile):
    """Only use the owner's explicit statement from private storage."""
    line=_a(profile,"transport_line")
    if line is None: line=os.getenv("NL_TRANSPORT_LINE","")
    return " ".join(str(line).split())[:200]


def _live_test(p, company):
    flt = p.get("first_live_test") or {}
    if company and flt.get("employer") and flt["employer"].lower() in company.lower():
        return flt
    return {}


def build_answers(profile, job):
    """Map normalized question regexes -> truthful profile-backed values (None => owner input needed)."""
    p = profile
    ft = _live_test(p, job.get("company"))
    full = " ".join(x for x in (_a(p, "first_name"), _a(p, "last_name")) if x)
    summary = (p.get("resume") or {}).get("professional_summary", "").strip()
    motivation = (ft.get("motivation") or "").strip() or summary
    extra = (ft.get("additional_qualifications") or "").strip() or summary
    return [
        (r"first name|given name", _a(p, "first_name")),
        (r"last name|surname|family name", _a(p, "last_name")),
        (r"preferred name|nickname", _a(p, "preferred_name")),
        (r"full name|^name$|your name", full or None),
        (r"e-?mail", _a(p, "email")),
        (r"phone|mobile|telephone|cell", _a(p, "phone")),
        (r"\bcity\b|current location|town", _a(p, "current_city")),
        (r"\bstate\b|province", _a(p, "current_state")),
        (r"country", _a(p, "country")),
        (r"street|address|zip|postal", None),
        (r"reference", None),
        (r"employment dates|start date.*previous|dates of employment", None),
        (r"desired (pay|salary)|salary expectation|expected (pay|salary)|pay (rate|expectation)", None),
        (r"cdl|commercial driver|driving record|insurance|license (class|number|state)|real id|endorsement", None),
        (r"transportation|own vehicle|travel availability", transport_line(profile) or None),
        (r"valid driver|driver.s licen[cs]e", "Yes" if (_a(p, "drivers_license") or "").lower() == "valid" else None),
        (r"relocat", "Yes" if _a(p, "relocation") else None),
        (r"education|highest level|degree|school", _a(p, "education")),
        (r"housing", "Yes" if ft.get("employee_housing_required") else None),
        (r"roommate", ft.get("roommate_preference")),
        (r"shift", ft.get("shift_preference")),
        (r"referr|how did you hear|source", ft.get("referral_source")),
        (r"position|role|job title|department", ft.get("preferred_position")),
        (r"employment type|full[- ]time|year[- ]round|seasonal", ft.get("employment_type")),
        (r"availab|start date|when can you start", "Immediately" if (_a(p, "availability") or "") == "immediate" else None),
        (r"weekend", "Yes" if _a(p, "weekends") == "available" else None),
        (r"overtime", "Yes" if _a(p, "overtime") == "available" else None),
        (r"years.*experience|experience.*years", None),
        (r"why|motivation|interest|cover letter|about yourself|tell us", motivation or None),
        (r"qualification|additional (info|information)|comments|anything else|skills|experience", extra or None),
    ]


def match_field(label, answers):
    """Return (status, value): status in matched | sensitive | unknown."""
    text = (label or "").strip().lower()
    if not text:
        return "unknown", None
    if SENSITIVE.search(text):
        return "sensitive", None
    if re.search(r"reference|supervisor|former|previous|emergency contact|license number|school name", text):
        return "unknown", None
    for pattern, value in answers:
        if re.search(pattern, text):
            return ("matched", str(value)) if value not in (None, "") else ("unknown", None)
    return "unknown", None


def build_resume_text(profile, job):
    """Reorders/emphasizes skills for the job; never changes facts, dates, or adds qualifications."""
    r = profile.get("resume") or {}
    a = profile.get("applicant") or {}
    excluded = {e.lower() for e in r.get("excluded_employers", [])}
    text = ((job.get("title") or "") + " " + (job.get("description") or "")).lower()
    skills = list(r.get("skills", []))
    skills.sort(key=lambda s: 0 if any(w in text for w in s.lower().split() if len(w) > 3) else 1)
    lines = [" ".join(x for x in (a.get("first_name"), a.get("last_name")) if x), r.get("headline", ""),
             " | ".join(x for x in (a.get("email"), a.get("phone"), ", ".join(y for y in (a.get("current_city"), a.get("current_state")) if y)) if x),
             "", "SUMMARY", (r.get("professional_summary") or "").strip(), "", "SKILLS", ", ".join(skills), "", "EXPERIENCE"]
    if transport_line(profile):lines.insert(1,transport_line(profile))
    for e in r.get("employment_history", []):
        if (e.get("employer") or "").lower() in excluded:
            continue
        lines.append(" · ".join(str(v) for v in (e.get("position"), e.get("employer"), e.get("location"), e.get("approximate_duration") or e.get("duration")) if v))
        lines += ["  - " + x for x in e.get("responsibilities", [])]
        if e.get("certification"):
            lines.append("  - " + e["certification"])
    if a.get("education"):
        lines += ["", "EDUCATION", str(a["education"])]
    return "\n".join(lines)


def fit_answer(profile, job):
    """Use only existing experience and describe how it would transfer."""
    resume = profile.get("resume") or {}
    evidence = " ".join([resume.get("professional_summary") or "",
                         *resume.get("skills", []),
                         *(e.get("position","") for e in resume.get("employment_history", []))]).lower()
    role = str(job.get("title") or "").lower()
    if not re.search(r"paint(?:ing|er)", evidence):
        return ""
    if re.search(r"liner installer|travel.*(?:crew|laborer|installer|carpenter)|fixture install|merchandis", role):
        return ("On painting jobs, the quality of the finish depends on how well the surface is prepared. "
                "I check the work area, organize materials and look for defects before the next step. "
                "I would bring those habits to your traveling crew and learn your installation methods from the crew lead.")
    if re.search(r"stock(?:er|ing)|inventory|retail sales worker",role) and re.search(r"warehouse|inventory|material handling",evidence):
        return ("My warehouse work taught me to handle materials carefully and keep stock organized. "
                "On jobsites I also plan what supplies are needed next. I would use both skills to "
                "keep shelves stocked, flag shortages and leave aisles ready for customers.")
    if "hat maker" in role:
        return ("Detailed finish work has trained me to notice small differences in shape, color and texture. "
                "I would enjoy learning hat shaping from an experienced maker and helping customers choose a fit and finish.")
    if "sledding" in role:
        return ("I can help with property upkeep, basic repairs and outdoor work. I am new to mushing "
                "and would follow your training closely for dog care, guest safety and trail routines.")
    if "guest services" in role and "customer" in evidence:
        return ("I have worked directly with customers on renovation projects and checked finished rooms before handoff. "
                "I would bring that attention to guest requests, help with room turnovers and learn your reservation system.")
    if re.search(r"housekeep|custodi|porter|cleaning|janitor", role):
        return ("Painting has taught me to protect finished surfaces, check the details of a room and leave "
                "it ready for the next person. I would bring that same care to cleaning guest rooms and "
                "shared spaces, following your procedures and reporting any damage I notice.")
    if re.search(r"guest|front desk|dining|barista|hostess|attendant", role):
        return ("On painting jobs, I have to plan the next steps while keeping work areas clean and usable. "
                "I would bring that attention to detail to each shift, keep supplies organized and "
                "learn your service standards so guests get consistent help.")
    if re.search(r"maintenance|facilities|grounds|building|turn|make.ready",role):
        if "drywall" in evidence:
            return ("My painting and drywall repair experience would be useful for room turns and routine "
                    "repairs. I can assess surface damage, plan the work in order and check the finish "
                    "before a space goes back into use.")
    if re.search(r"estimat|coordinat|dispatch|support", role):
        if re.search(r"lead|supervis|coordinat",evidence):
            return ("Leading painting work has taught me to break a job into steps, communicate changes and "
                    "keep track of what still needs attention. I would use those habits to keep requests "
                    "organized and make handoffs clear while I learn your systems.")
    return ""


def build_cover_letter(profile, job):
    ft = _live_test(profile, job.get("company"))
    r = profile.get("resume") or {}
    a = profile.get("applicant") or {}
    body = (ft.get("motivation") or fit_answer(profile, job) or r.get("professional_summary") or "").strip()
    title, company = job.get("title", ""), job.get("company", "")
    place = " in " + job["location"] if job.get("location") and len(job["location"])<60 else ""
    name = " ".join(filter(None,[a.get("first_name"),a.get("last_name")]))
    close = (ft.get("additional_qualifications") or
             "I would welcome a conversation about the schedule, start date and what you need from a new team member. Thank you for your time.")
    intro=transport_line(profile) if not job.get("remote") else ""
    return "\n\n".join(x for x in [intro,"Dear Hiring Team,", "I am applying for the %s position at %s%s." % (title,company,place),
                         body, close, "Sincerely,\n"+name] if x)


def qc_check(profile, job, resume_text, answers):
    """Return list of problems; empty list means ready for owner review."""
    problems = []
    r = profile.get("resume") or {}
    for e in r.get("excluded_employers", []):
        if e.lower() in resume_text.lower():
            problems.append("Excluded employer present in resume: " + e)
    allowed = {(e.get("employer") or "").lower() for e in r.get("employment_history", [])}
    for line in resume_text.splitlines():
        m = re.match(r"^\S.* - (.+?), .+ \(.*\)$", line)
        if m and m.group(1).lower() not in allowed:
            problems.append("Unrecognized employer in resume: " + m.group(1))
    if re.search(r"\b(19|20)\d\d\b", " ".join(l for l in resume_text.splitlines() if " - " in l and "(" in l)):
        problems.append("Resume contains an employment year not present in the profile")
    for a in answers:
        if a.get("status") == "matched" and SENSITIVE.search(a.get("label", "")):
            problems.append("Sensitive field auto-filled: " + a["label"])
    if "salary_period" in job and job.get("tier") == "reject":
        problems.append("Opportunity below score threshold")
    return problems


def application_notes(profile, job):
    """Private form suggestions, separate from the employer-facing letter."""
    company = str(job.get("company") or "").strip().casefold()
    title = str(job.get("title") or "").strip().casefold()
    extras, checks = {}, []
    fit = fit_answer(profile, job)
    if company == "cascade lodge" and "guest services" in title:
        checks.append("Choose Front Desk for Guest Services. Use the posted rate only if it suits you. Check availability and the two age questions before submitting.")
        extras["First choice on this form"] = "Front Desk"
        extras["Availability for review"] = "I can start as soon as we confirm the work schedule, employee housing and the time needed to drive to Lutsen."
        if fit:
            extras["Strongest attributes"] = "I notice details, organize work in the order it needs to happen and check the finished space before handing it over."
            extras["Skill I want to improve"] = "I want to learn a hotel reservation system and get faster at handling check-ins while keeping each booking accurate."
            extras["Why Cascade Lodge"] = ("I like that the job combines helping guests at the desk with making sure the rooms are ready. "
                                            "I would use the care I learned working in finished homes to catch problems before a guest checks in.")
        extras["Housing question"] = "Is a private room available on arrival, what does it cost per day, and what would I owe before the first paycheck?"
    elif "lajitas golf resort" in company and title in ("hat maker", "facilities maintenance technician"):
        checks.append("The application asks for a résumé and three professional references. Confirm the six-month commitment, screening requirements and move-in costs before agreeing.")
        extras["Housing question"] = "Is an efficiency available by the start date? What deposit, furnishings and utility payments will I need before my first paycheck?"
    elif company == "renosys" and "liner installer" in title:
        checks.append("Open Travel Liner Installer on the company page. Its application button leads to Indeed. Confirm the wage and the first project date.")
        extras["Travel and housing question"] = ("What is the starting hourly rate and first paid training date? "
            "Do you pay the hotel directly from the first night, including training and days off? "
            "Would I need a card hold, and where would I stay between projects?")
    elif "aramark" in company and "caprock" in company:
        checks.append("Check that the job site is Caprock in Mobeetie, Texas. Ask for the start date and room assignment in writing.")
        extras["Housing and work schedule"] = ("When could I start, how many hours a week should I expect and how long is the assignment? "
            "Is a room available on arrival and on days off, with meals included? Are any charges due before my first paycheck?")
    return extras, checks


def answer_question(profile, job, question):
    """Conservative copy helper for one actual form label, not blind autofill.

    Unknown/sensitive/compound questions intentionally have no suggested value.
    The caller may copy a matched answer only after reviewing it.
    """
    text = ' '.join(str(question or '').casefold().replace('’', "'").split()).strip(' ?*:')
    def result(status, value=None):
        return {'status': status, 'value': str(value) if value not in (None, '') else None}
    if not text:
        return result('unknown')
    if SENSITIVE.search(text) or re.search(r'\b(age|years old|over 18|at least 18|work eligibility|work permit|citizenship|authorization|immigration)\b', text):
        return result('sensitive')
    if re.search(r'\b(and|or|previous|former|emergency|reference|supervisor|confirm|verify)\b|[/\n]', text):
        return result('unknown')
    a = profile.get('applicant') or {}
    fields = [
        (r'(?:legal )?(?:first|given) name', 'first_name'),
        (r'(?:legal )?(?:last|family|sur)name|surname|last name|family name', 'last_name'),
        (r'preferred name|nickname', 'preferred_name'),
        (r'(?:your |primary |personal )?e-?mail(?: address)?', 'email'),
        (r'(?:your |primary |mobile |cell |contact )?(?:phone|telephone|mobile|cell)(?: number)?', 'phone'),
        (r'(?:current |your )?city', 'current_city'),
        (r'(?:current |your )?state(?: of residence)?', 'current_state'),
        (r'(?:current |your )?country(?: of residence)?', 'country'),
        (r'(?:highest (?:level of )?)?education(?: level)?', 'education'),
    ]
    for pattern, key in fields:
        if re.fullmatch(pattern, text):
            value = a.get(key)
            return result('matched', value) if isinstance(value, str) and value.strip() else result('unknown')
    if re.fullmatch(r'(?:your |legal )?full name|name', text):
        if a.get('first_name') and a.get('last_name'):
            return result('matched', f"{a['first_name']} {a['last_name']}")
    if re.fullmatch(r'(?:position|role|job title)(?: (?:applied for|desired))?|(?:what )?position (?:are you applying for|of interest)', text):
        if job.get('title'):
            return result('matched', job['title'])
    if re.fullmatch(r"(?:do you (?:have|hold) (?:a )?)?valid driver'?s? licen[cs]e", text):
        if str(a.get('drivers_license') or '').casefold() == 'valid':
            return result('matched', 'Yes')
    if re.fullmatch(r'(?:are you willing to |willing to )relocate', text):
        # Do not treat a non-empty string such as "no" as a positive answer.
        if a.get('relocation') is True or str(a.get('relocation')).casefold() in ('yes', 'willing'):
            return result('matched', 'Yes')
    if re.fullmatch(r'(?:do you have )?reliable transportation', text):
        line = transport_line(profile)
        if line:
            return result('matched', line)
    if re.fullmatch(r'(?:are you (?:available|willing) to work |can you work )?weekends', text) and a.get('weekends') == 'available':
        return result('matched', 'Yes')
    if re.fullmatch(r'(?:are you (?:available|willing) to work |can you work )?overtime', text) and a.get('overtime') == 'available':
        return result('matched', 'Yes')
    if re.fullmatch(r'why (?:are you interested in (?:this (?:job|position|role)|working here)|do you want (?:this job|to work here))', text):
        value = fit_answer(profile, job)
        if value:
            return result('matched', value)
    return result('unknown')
