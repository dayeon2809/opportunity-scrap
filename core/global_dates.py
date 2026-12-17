import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.normalize import clean_text

KST = ZoneInfo("Asia/Seoul")
MONTHS = {}
for number, names in enumerate((
    "january jan janvier januar enero janeiro",
    "february feb février fevrier februar febrero fevereiro",
    "march mar mars märz maerz marzo março marco",
    "april apr avril abril",
    "may mai mayo maio",
    "june jun juin juni junio junho",
    "july jul juillet juli julio julho",
    "august aug août aout agosto",
    "september sep sept septembre septiembre setembro",
    "october oct octobre oktober octubre outubro",
    "november nov novembre noviembre novembro",
    "december dec décembre dezember diciembre dezembro",
), 1):
    MONTHS.update({name: number for name in names.split()})

MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_PATTERN = re.compile(
    rf"(?<!\d)(?P<year>20\d{{2}})\s*[-./年]\s*(?P<month>\d{{1,2}})\s*[-./月]\s*(?P<day>\d{{1,2}})(?:日)?(?!\d)"
    rf"|(?<!\d)(?P<d>\d{{1,2}})(?:st|nd|rd|th)?[.\s,–-]+(?:(?:de|of)\s+)?(?P<m>{MONTH})\.?[\s,–-]+(?:de\s+)?(?P<y>20\d{{2}})(?!\d)"
    rf"|\b(?P<m2>{MONTH})\.?\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?[\s,–-]+(?P<y2>20\d{{2}})(?!\d)",
    re.I,
)
CLOCK_PATTERN = re.compile(
    r"(?<!\d)(?:(\d{1,2})[:h](\d{2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?"
    r"|(\d{1,2})\s*(a\.?m\.?|p\.?m\.?)|\b(noon|midnight)\b)", re.I,
)
TZ_PATTERN = re.compile(
    r"\b(?:UTC|GMT)\s*[+-]\s*\d{1,2}(?::?\d{2})?\b"
    r"|\b(?:UTC|GMT|CET|CEST|EET|EEST|JST|KST|HKT|SGT|AWST|AEDT|AEST|NZDT|NZST|EST|EDT|PST|PDT|MST|MDT|WAT)\b"
    r"|\b(?:Central European (?:Summer )?Time|Japan Standard Time|Korean Standard Time)\b"
    r"|\b[A-Z][A-Za-z_]+/[A-Z][A-Za-z_]+(?:/[A-Z][A-Za-z_]+)?\b",
)
OFFSETS = dict(UTC=0, GMT=0, CET=60, CEST=120, EET=120, EEST=180, JST=540, KST=540, HKT=480,
               SGT=480, AWST=480, AEST=600, AEDT=660, NZST=720, NZDT=780, EST=-300, EDT=-240,
               PST=-480, PDT=-420, MST=-420, MDT=-360, WAT=60)
OFFSETS.update({"Central European Time": 60, "Central European Summer Time": 120,
                "Japan Standard Time": 540, "Korean Standard Time": 540})

DATE_LABELS = {
    "deadline_date": r"(?:final |submission |application |registration )?deadline|closing date|applications? (?:close[s]?|due)|"
                     r"applications? (?:are )?(?:open )?until|apply (?:by|until)|submissions? (?:close[s]?|due)|"
                     r"application period (?:ended|(?:closes?|ends?))(?: on)?|deadline for (?:applications|submissions)(?: is)?|"
                     r"(?:date limite|clôture des candidatures)|bewerbungsfrist|einsendeschluss|"
                     r"fecha límite|convocatoria abierta hasta(?: el)?|inscriç(?:ão|ões) até|prazo de inscrição|応募締切|応募期限|申請截止|報名截止|截止日期|"
                     r"\b(?:EOIs? (?:close|due)|at the latest by|apply no later than|deadline to apply is|applications? (?:are |will be )?accepted (?:until|through))\b",
    "application_start_date": r"applications? open(?:s|ing)?(?!\s+until)|applications? (?:start|begin)|"
                              r"submission start|opening date|début des candidatures|bewerbungsstart|応募開始|報名開始|EOIs? (?:open|opened)",
    "published_date": r"published(?: on)?|posted(?: on)?|date de publication|掲載日",
    "result_date": r"(?:results|selection|selected applicants|awardees).{0,30}(?:announced|notified)|"
                   r"announcement date|notification date|notifications?|結果発表",
    "program_start_date": r"(?:program(?:me)?|residency|festival) (?:starts|begins|start date)",
    "program_end_date": r"(?:program(?:me)?|residency|festival) (?:ends|end date)",
}


def dates_in(text):
    for match in DATE_PATTERN.finditer(text):
        groups = match.groupdict()
        year = groups["year"] or groups["y"] or groups["y2"]
        month = int(groups["month"]) if groups["month"] else MONTHS[(groups["m"] or groups["m2"]).lower()]
        try:
            yield match, date(int(year), month, int(groups["day"] or groups["d"] or groups["d2"]))
        except ValueError:
            continue


def timezone_for(label):
    if label in OFFSETS:
        return timezone(timedelta(minutes=OFFSETS[label]))
    if not label:
        return None
    match = re.fullmatch(r"(?:(?:UTC|GMT)\s*)?([+-])\s*(\d{1,2})(?::?(\d{2}))?", label)
    if match:
        sign, hours, minutes = match.groups()
        if int(hours) <= 14 and int(minutes or 0) <= 59:
            return timezone(timedelta(minutes=(int(hours) * 60 + int(minutes or 0)) * (-1 if sign == "-" else 1)))
    try:
        return ZoneInfo(label)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def clock_in(text):
    match = CLOCK_PATTERN.search(text)
    if not match:
        return None
    hour, minute, second, suffix, hour_only, meridiem, named = match.groups()
    # Midnight without a qualifier is ambiguous at the boundary between calendar dates.
    if named:
        return time(12) if named.lower() == "noon" else None
    hour = int(hour or hour_only)
    suffix = suffix or meridiem
    if suffix:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if suffix.lower().startswith("p") else 0)
    try:
        return time(hour, int(minute or 0), int(second or 0))
    except ValueError:
        return None


def deadline_parts(quote, wanted=None):
    found = list(dates_in(quote))
    if not found:
        return None, None, None
    if wanted:
        found = [(match, day) for match, day in found if day.isoformat() == wanted]
    if not found:
        return None, None, None
    match, value = found[-1]
    suffix = quote[match.end():match.end() + 50]
    iso = re.match(r"T(\d{2}:\d{2}(?::\d{2})?)(Z|[+-]\d{2}:\d{2})(?!\d)", suffix)
    if iso and (instant := clock_in(iso.group(1))):
        zone = "UTC" if iso.group(2) == "Z" else iso.group(2)
        return value.isoformat(), instant.isoformat(), zone if timezone_for(zone) else None
    nearby = quote[max(0, match.start() - 48):match.start()] + " " + suffix
    zones = [part.group() for part in TZ_PATTERN.finditer(nearby) if timezone_for(part.group())]
    labeled_dot_clock = re.sub(r"(\btime\s*:\s*\d{1,2})\.(\d{2})", r"\1:\2", nearby, flags=re.I)
    clock = clock_in(labeled_dot_clock)
    return value.isoformat(), clock.isoformat() if clock else None, zones[-1] if zones else None


def extract_schedule(text):
    schedule, evidence = {}, {}
    collapsed = clean_text(text)
    for field, label in DATE_LABELS.items():
        candidates = []
        for match in re.finditer(label, collapsed, re.I):
            following = collapsed[match.end():match.end() + 110]
            if re.match(r"\s*(?:to apply is|to submit(?: applications?)? is)\b", following, re.I):
                following = re.sub(r"^\s*(?:to apply is|to submit(?: applications?)? is)\s*", " ", following, flags=re.I)
            found = next(dates_in(following), None)
            if not found or found[0].start() > 38:
                before = collapsed[max(0, match.start() - 50):match.start()]
                prior = list(dates_in(before))
                if prior and re.fullmatch(r"[\s:–—,().-]*", before[prior[-1][0].end():]):
                    date_match, value = prior[-1]
                    candidates.append((value.isoformat(), clean_text(before[date_match.start():] + match.group())))
                continue
            date_match, value = found
            prefix = following[:date_match.start()]
            if re.search(r"\b(?:has passed|past deadline|residency period|residency starts|residency ends|program dates|(?:festival|event|program(?:me)?) (?:ends?|starts?|end date)|published|posted|post date|opening date|applications? open)\b", prefix, re.I) or len(prefix.split()) > 7:
                continue
            tail = following[date_match.end():]
            tail = re.split(r"[!?](?:\s|$)|\.\s+(?=[A-Z])|\b(?:deadline|applications? (?:close|open)|results|program dates|residency (?:starts|ends|period))\b", tail, 1, re.I)[0]
            candidates.append((value.isoformat(), clean_text(match.group() + following[:date_match.end()] + tail[:45])))
        unique_dates = {value for value, _ in candidates}
        if len(unique_dates) == 1:
            def rank(candidate):
                value, quote = candidate
                _, clock, zone = deadline_parts(quote, value)
                return bool(zone), bool(clock), -len(quote)

            schedule[field], evidence[field] = max(candidates, key=rank)
    if not schedule.get("deadline_date"):
        for label in re.finditer(r"\b(?:open call(?: duration)?|application period|call for program proposals)\s*[:,]?\s*(?:from\s+)?", collapsed, re.I):
            segment = collapsed[label.end():label.end() + 100]
            for date_match, value in dates_in(segment):
                prefix = segment[:date_match.start()]
                if re.fullmatch(rf"\s*(?:(?:{MONTH})\.?\s+)?\d{{1,2}}(?:st|nd|rd|th)?(?:\s+(?:{MONTH}))?(?:\s+20\d{{2}})?\s*(?:[-–—]|to|until)\s*", prefix, re.I):
                    schedule["deadline_date"] = value.isoformat()
                    evidence["deadline_date"] = clean_text(label.group() + segment[:date_match.end()])
                    break
            if schedule.get("deadline_date"):
                break
    if schedule.get("deadline_date"):
        _, schedule["deadline_time"], schedule["deadline_timezone"] = deadline_parts(
            evidence["deadline_date"], schedule["deadline_date"],
        )
        quote = evidence["deadline_date"]
        if re.search(r"\b24:00(?::00)?\b|\bmidnight at the end of\b", quote, re.I):
            schedule["deadline_boundary"] = "end_of_day"
            schedule["deadline_time"] = "00:00:00"
        elif re.search(r"\bmidnight\b", quote, re.I) and not schedule["deadline_time"]:
            schedule["deadline_boundary"] = "ambiguous_midnight"
        if schedule["deadline_time"] and not schedule["deadline_timezone"]:
            declared = re.search(r"\ball (?:dates and )?times are\s+", collapsed, re.I)
            zone = TZ_PATTERN.match(collapsed, declared.end()) if declared else None
            if zone and timezone_for(zone.group()):
                schedule["deadline_timezone"] = zone.group()
                evidence["deadline_timezone"] = declared.group() + zone.group()
    return schedule, evidence


def deadline_instant(schedule):
    zone = timezone_for(schedule.get("deadline_timezone"))
    if not (schedule.get("deadline_date") and schedule.get("deadline_time") and zone):
        return None
    local = datetime.fromisoformat(f'{schedule["deadline_date"]}T{schedule["deadline_time"]}')
    if schedule.get("deadline_boundary") == "end_of_day":
        local += timedelta(days=1)
    first, second = local.replace(tzinfo=zone, fold=0), local.replace(tzinfo=zone, fold=1)
    # An ambiguous or nonexistent local time needs an explicit offset before conversion.
    return first if first.utcoffset() == second.utcoffset() else None


def lifecycle(schedule, *, now=None, cancelled=False, explicitly_closed=False):
    now = now or datetime.now(timezone.utc)
    if cancelled:
        return "cancelled"
    if explicitly_closed:
        return "closed"
    if schedule.get("deadline_boundary") == "ambiguous_midnight":
        day = date.fromisoformat(schedule["deadline_date"])
        zone = timezone_for(schedule.get("deadline_timezone")) or timezone(timedelta(hours=-12))
        return "closed" if now.astimezone(zone).date() > day else "unknown"
    end = deadline_instant(schedule)
    day = date.fromisoformat(schedule["deadline_date"]) if schedule.get("deadline_date") else None
    zone = timezone_for(schedule.get("deadline_timezone"))
    latest_possible_day = now.astimezone(zone or timezone(timedelta(hours=-12))).date()
    earliest_possible_day = now.astimezone(zone or timezone(timedelta(hours=14))).date()
    if (end and end <= now) or (day and day < latest_possible_day):
        return "closed"
    if schedule.get("application_start_date") and date.fromisoformat(schedule["application_start_date"]) > earliest_possible_day:
        return "upcoming"
    if schedule.get("rolling") is True:
        return "rolling"
    if end:
        return "closing_soon" if end <= now + timedelta(days=7) else "open"
    if day and day > earliest_possible_day:
        return "closing_soon" if day <= earliest_possible_day + timedelta(days=7) else "open"
    return "unknown"
