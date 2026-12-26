import json, os, re, pathlib, requests
from bs4 import BeautifulSoup

BASE = "https://www.nti.sci.eg/dey/"
STATE = pathlib.Path("state.json")
CLOSED = re.compile(r"\(\s*Registration\s+closed\s+for\s+this\s+track\s*\)", re.I)

def get(url):
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.text

def parse(html):
    """يرجّع {اسم الكورس: مفتوح؟}"""
    text = "\n".join(BeautifulSoup(html, "html.parser").stripped_strings)
    text = CLOSED.sub("§CLOSED", text)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    start = next((i for i, l in enumerate(lines) if "Category:" in l), None)
    if start is None:
        return {}
    if lines[start].endswith("Category:"):
        start += 1
    courses, last = {}, None
    for l in lines[start + 1:]:
        if l == "Back":
            break
        if l.startswith("§CLOSED"):
            if last:
                courses[last] = False
        elif l not in ("Apply", "Close"):
            courses[l] = True
            last = l
    return courses

def notify(msg):
    # مفيش طباعة للرابط: فيه الـ token، والـ logs عامة
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}/sendMessage",
            data={"chat_id": os.environ["TG_CHAT_ID"], "text": msg}, timeout=30)
    except requests.RequestException:
        raise SystemExit("Telegram: فشل الاتصال") from None
    if r.status_code != 200:
        raise SystemExit(f"Telegram: الرسالة ماتبعتتش (HTTP {r.status_code})")

def main():
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        notify("رسالة تجربة: البوت متوصل")
    old = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}
    ids = set(re.findall(r"coursesev\.php\?catID=(\d+)", get(BASE + "catev.php")))
    ids = sorted(ids or {"201", "202", "205", "207"})
    new, found, alerts = dict(old), 0, []
    for cid in ids:
        url = f"{BASE}coursesev.php?catID={cid}"
        try:
            courses = parse(get(url))
        except requests.RequestException as e:
            print("skip", cid, e)
            continue
        found += len(courses)
        for name, is_open in courses.items():
            key = f"{cid}|{name}"
            if is_open and not old.get(key):
                alerts.append(f"• {name}\n{url}")
            new[key] = is_open
    if not found:
        raise SystemExit("مفيش كورسات اتقرت: الموقع واقع أو شكله اتغير")
    if alerts:
        for i in range(0, len(alerts), 5):
            notify("كورسات NTI مفتوحة للتسجيل:\n\n" + "\n\n".join(alerts[i:i + 5]))
    STATE.write_text(json.dumps(new, ensure_ascii=False, indent=1), "utf-8")
    print(f"checked {found} courses, {len(alerts)} alerts")

if __name__ == "__main__":
    main()
