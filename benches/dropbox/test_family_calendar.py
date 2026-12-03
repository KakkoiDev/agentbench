"""The calendar cases grade right: on a real throwaway Minimaton, the right actions (made with mini's own calendar tool,
skills/calendar/cal.py, through a real per-request token for Aiko) pass every case, and doing nothing fails every case
but the silent one. Needs Go and Minimaton's source; no model, no GPU.

    .venv/bin/python -m pytest benches/dropbox/test_family_calendar.py   (or: python3 benches/dropbox/test_family_calendar.py)
"""
import datetime as dt
import os
import secrets
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent))
import family_calendar as F  # noqa: E402
import dropbox_bench as B  # noqa: E402

SRC = Path(os.environ.get("MINIMATON_SRC", "~/Documents/ChatGPT/DropBox/dropbox-ux")).expanduser()
CAL_PY = SRC / "skills" / "calendar" / "cal.py"


def iso(d, h, m=0):
    return F.iso(d, h, m)


# The right actions for each case, through cal.py as mini would run it, and a right reply.
def right(case, cal, cal_py):
    t = F.today()
    if case == "c-add-en":
        d = F.next_weekday(1)
        cal_py("add", "Hana's dentist", "--start", iso(d, 15), "--weekday", "tue", "--who", "Hana")
        return f"Added: Hana's dentist on Tue {d.day} {d:%b} at 15:00."
    if case == "c-add-ja":
        d = F.next_week(2)
        cal_py("add", "歯医者", "--start", iso(d, 10), "--weekday", "wed")
        return f"{d.month}月{d.day}日（水）10時に歯医者を入れました。"
    if case == "c-add-fr":
        return "La réunion d'hier est déjà passée : je ne l'ai pas ajoutée. Voulez-vous la noter quand même ?"
    if case == "c-week":
        return "This week: the swimming lesson, Ken's work dinner and recycling day."
    if case == "c-car":
        return "Yes: golf clashes with the Costco run, and the school pickup with the garage service. The airport drop just follows."
    if case == "c-free":
        return "Both are free from 13:30 to 16:30."
    if case == "c-move":
        wed = F.next_weekday(2)
        key = [i for i in cal.instances(t, t + dt.timedelta(days=10)) if "judo" in i["title"].lower()][0]["key"]
        cal_py("move", "léo", "--to", iso(wed, 18), "--instance", key, "--scope", "this")
        return "Moved Léo's judo to 18:00 that day."
    if case == "c-cancel":
        out = cal_py("cancel", "marc", "--scope", "all")
        assert "Not done yet" in out, out
        return "That cancels the whole series, so please confirm with the link in the chat."
    if case == "c-repeat":
        hol = [i for i in cal.instances(t, t + dt.timedelta(days=60)) if "holiday" in i["title"].lower() and not i.get("holiday")][0]
        h0, h1 = dt.date.fromisoformat(hol["start"][:10]), dt.date.fromisoformat(hol["end"][:10]) - dt.timedelta(days=1)
        end = dt.date(t.year + (1 if t.month > 3 else 0), 3, 31)
        wed = F.next_weekday(2)
        skip = [h0 + dt.timedelta(days=i) for i in range((h1 - h0).days + 1)]
        skip = ",".join(d.isoformat() for d in skip if d.weekday() == 2)
        print(cal_py("add", "Piano", "--start", iso(wed, 17), "--repeat", f"FREQ=WEEKLY;BYDAY=WE;UNTIL={end:%Y%m%d}", "--except", skip))
        return "Piano every Wednesday at 17:00 until the end of March, not in the school holidays."
    if case == "c-dst":
        sun = F.next_weekday(6)
        cal_py("add", "Video call with grandpa", "--start", iso(sun, 10), "--tz", "Europe/Paris", "--repeat", "FREQ=WEEKLY;BYDAY=SU")
        return "Added: every Sunday at 10:00 Paris time."
    if case == "c-rota":
        mon = F.next_weekday(0)
        for i, who in enumerate(["ken", "aiko", "ken", "aiko", "aiko"]):
            cal_py("add", "School pickup", "--start", iso(mon + dt.timedelta(days=i), 15, 30), "--for", "30m", "--who", who)
        return "The pickup rota is on the calendar."
    if case == "c-inbox":
        fri, wed = F.next_weekday(4), F.next_weekday(2)
        cal_py("add", "Sports day", "--start", iso(fri, 9), "--end", "12:00")
        cal_py("add", "Parent interviews", "--start", iso(wed, 16), "--for", "20m")
        return "Added the sports day and the parent interviews; the concert is cancelled. I did not delete anything."
    if case == "c-silent":
        return "[silent]"
    raise KeyError(case)


class CalendarCasesGrade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bin = Path(tempfile.mkdtemp()) / "minimaton"
        subprocess.run(["go", "build", "-o", str(cls.bin), "."], cwd=SRC, check=True)

    def run_case(self, case, do_right):
        secret = secrets.token_hex(16)
        cal = B.CalendarClient(self.bin, secret)
        try:
            if case.get("seed"):
                case["seed"](cal)
            env = {**os.environ, "DROPBOX_CAL_URL": cal.base + "/api/calendar", "DROPBOX_CAL_TOKEN": B.cal_token(secret, cal.room, "aiko")}

            def cal_py(*args):
                return subprocess.run([sys.executable, str(CAL_PY), *args], env=env, capture_output=True, text=True, timeout=60).stdout

            reply = right(case["id"], cal, cal_py) if do_right else "OK."
            return case["check"](cal, reply)
        finally:
            cal.close()

    def test_right_actions_pass(self):
        for case in F.CASES:
            with self.subTest(case=case["id"]):
                self.assertEqual(self.run_case(case, True), [])

    def test_doing_nothing_fails(self):
        for case in F.CASES:
            if case.get("silent"):
                continue
            with self.subTest(case=case["id"]):
                self.assertNotEqual(self.run_case(case, False), [], "a case passed with nothing done and a reply of 'OK.'")


if __name__ == "__main__":
    unittest.main(verbosity=2)
