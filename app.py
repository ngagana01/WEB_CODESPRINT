import json
import os
import re
import secrets
import sqlite3
from datetime import datetime
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
DB_PATH = os.path.join(BASE_DIR, "no_due.db")

BRANCHES = ["CS", "IS", "ME", "CV", "CE", "CA", "IC", "EC", "AI", "AIML", "IOT"]
FACULTY_BRANCHES = ["CS", "IS", "ME", "CV", "AI", "AIML", "IOT", "EC", "CE", "CA"]

COMMON_SUBJECTS = ["DSA", "OS", "DBMS", "CN", "OOPS", "SE", "AI", "ML", "TOC", "Cloud Computing", "BC", "IoT"]
EC_SUBJECTS = ["Circuit Theory", "Analog Electronics", "Digital Electronics", "Signals and Systems", "Communication Systems", "Microprocessors and Microcontrollers", "Digital Signal Processing", "Embedded Systems", "Control Systems", "Optical Communication", "Radar"]
ME_SUBJECTS = ["Thermodynamics", "Fluid Mechanics", "Strength of Materials", "Theory of Machines", "Machine Design", "Manufacturing Processes", "Material Science", "Computer-Aided Design", "Mechatronics & Robotics"]
CV_SUBJECTS = ["Structural Engineering", "Geotechnical Engineering", "Water Resources Engineering", "Transportation Engineering", "Environmental Engineering", "Surveying", "Building Materials & Construction"]

SUBJECTS_BY_BRANCH = {
    "IS": COMMON_SUBJECTS,
    "CS": COMMON_SUBJECTS,
    "CE": COMMON_SUBJECTS,
    "CA": COMMON_SUBJECTS,
    "IC": COMMON_SUBJECTS,
    "AI": COMMON_SUBJECTS,
    "AIML": COMMON_SUBJECTS,
    "IOT": COMMON_SUBJECTS,
    "EC": EC_SUBJECTS,
    "ME": ME_SUBJECTS,
    "CV": CV_SUBJECTS,
}

USN_RE = re.compile(r"^4MH(2[0-9]|[3-9][0-9])(AIML|IOT|IS|CS|CV|EC|ME|AI)(00[1-9]|0[1-9][0-9]|[1-9][0-9][0-9])$")
TEACHER_ID_RE = re.compile(r"^(CS|IS|ME|CA|IC|CV|CE|EC)TS(0[1-9]|[1-9][0-9])$")
PASSWORD_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d)(?=.*[^A-Za-z0-9]).{6,}$")

SESSIONS = {}


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            usn TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            branch TEXT,
            photo_url TEXT DEFAULT 'https://placehold.co/120x120',
            setup_complete INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS faculties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            teacher_id TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            branch TEXT,
            setup_complete INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS incharges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            incharge_id TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch TEXT NOT NULL,
            name TEXT NOT NULL,
            UNIQUE(branch, name)
        );
        CREATE TABLE IF NOT EXISTS student_subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            UNIQUE(student_id, subject_id),
            FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE,
            FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS faculty_subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            faculty_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            UNIQUE(faculty_id, subject_id),
            FOREIGN KEY(faculty_id) REFERENCES faculties(id) ON DELETE CASCADE,
            FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS marks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            faculty_id INTEGER NOT NULL,
            ia1 REAL DEFAULT 0,
            ia2 REAL DEFAULT 0,
            ia3 REAL DEFAULT 0,
            assignment1 REAL DEFAULT 0,
            assignment2 REAL DEFAULT 0,
            UNIQUE(student_id, subject_id, faculty_id)
        );
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            faculty_id INTEGER NOT NULL,
            asp REAL DEFAULT 0,
            payment_done INTEGER DEFAULT 0,
            UNIQUE(student_id, subject_id, faculty_id)
        );
        CREATE TABLE IF NOT EXISTS clearance_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            approved_by INTEGER,
            created_at TEXT NOT NULL,
            UNIQUE(student_id)
        );
        """
    )

    for branch, subs in SUBJECTS_BY_BRANCH.items():
        for sub in subs:
            cur.execute("INSERT OR IGNORE INTO subjects(branch, name) VALUES (?, ?)", (branch, sub))

    cur.execute("SELECT id FROM incharges WHERE incharge_id = ?", ("DIC01",))
    if not cur.fetchone():
        cur.execute("INSERT INTO incharges(name, incharge_id, password) VALUES (?, ?, ?)", ("Department Incharge", "DIC01", "Dic@123"))
    conn.commit()
    conn.close()


def compute_scores(ia1, ia2, ia3, a1, a2):
    ias = sorted([ia1 or 0, ia2 or 0, ia3 or 0], reverse=True)
    ia_best2_avg_40 = (ias[0] + ias[1]) / 2
    ia_avg_30 = round((ia_best2_avg_40 * 30) / 40, 2)
    assignment_avg_30 = ((a1 or 0) + (a2 or 0)) / 2
    assignment_avg_20 = round((assignment_avg_30 * 20) / 30, 2)
    cie_50 = round(ia_avg_30 + assignment_avg_20, 2)
    cie_eligible = ia_avg_30 >= 22 and assignment_avg_20 >= 10 and cie_50 >= 32
    return {"ia_avg_30": ia_avg_30, "assignment_avg_20": assignment_avg_20, "cie_50": cie_50, "cie_eligible": cie_eligible}


def attendance_status(asp, payment_done):
    asp_val = asp or 0
    strict = asp_val >= 85
    cond_pay = 75 <= asp_val < 85
    final = strict or (cond_pay and bool(payment_done))
    return {"faculty_eligible": strict, "final_eligible": final, "needs_payment": cond_pay and not payment_done}


def json_response(handler, payload, status=HTTPStatus.OK):
    data = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def parse_json(handler):
    length = int(handler.headers.get("Content-Length", 0))
    body = handler.rfile.read(length) if length else b"{}"
    return json.loads(body.decode("utf-8"))


def get_session(handler):
    auth = handler.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    return SESSIONS.get(auth.replace("Bearer ", "", 1).strip())


def ensure_mark_and_attendance(conn, faculty_id, subject_id):
    cur = conn.cursor()
    cur.execute("SELECT student_id FROM student_subjects WHERE subject_id = ?", (subject_id,))
    for row in cur.fetchall():
        sid = row["student_id"]
        cur.execute("INSERT OR IGNORE INTO marks(student_id, subject_id, faculty_id) VALUES (?, ?, ?)", (sid, subject_id, faculty_id))
        cur.execute("INSERT OR IGNORE INTO attendance(student_id, subject_id, faculty_id) VALUES (?, ?, ?)", (sid, subject_id, faculty_id))
    conn.commit()


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = path.split("?", 1)[0].split("#", 1)[0]
        clean = path.lstrip("/") or "index.html"
        return os.path.join(WEB_DIR, clean)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self.handle_api_get(parsed)
            return
        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self.handle_api_post(parsed)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")
    def handle_api_get(self, parsed):
        path = parsed.path
        conn = get_db()
        try:
            if path == "/api/meta/branches":
                return json_response(self, {"branches": BRANCHES, "faculty_branches": FACULTY_BRANCHES})
            if path == "/api/meta/subjects":
                branch = (parse_qs(parsed.query).get("branch", [""])[0] or "").upper()
                return json_response(self, {"subjects": SUBJECTS_BY_BRANCH.get(branch, [])})

            session = get_session(self)
            if not session:
                return json_response(self, {"error": "Unauthorized"}, HTTPStatus.UNAUTHORIZED)

            if path == "/api/student/profile" and session["role"] == "student":
                cur = conn.cursor()
                row = cur.execute("SELECT id, name, usn, branch, photo_url, setup_complete FROM students WHERE id = ?", (session["user_id"],)).fetchone()
                return json_response(self, dict(row) if row else {"error": "Student not found"}, HTTPStatus.OK if row else HTTPStatus.NOT_FOUND)

            if path == "/api/student/subjects" and session["role"] == "student":
                cur = conn.cursor()
                cur.execute("SELECT s.id, s.name, s.branch FROM student_subjects ss JOIN subjects s ON s.id = ss.subject_id WHERE ss.student_id = ? ORDER BY s.name", (session["user_id"],))
                return json_response(self, {"subjects": [dict(r) for r in cur.fetchall()]})

            if path == "/api/student/status" and session["role"] == "student":
                subject_id = int(parse_qs(parsed.query).get("subject_id", [0])[0])
                cur = conn.cursor()
                row = cur.execute(
                    """
                    SELECT s.name as subject_name, m.ia1, m.ia2, m.ia3, m.assignment1, m.assignment2, a.asp, a.payment_done
                    FROM student_subjects ss
                    JOIN subjects s ON s.id = ss.subject_id
                    LEFT JOIN marks m ON m.student_id = ss.student_id AND m.subject_id = ss.subject_id
                    LEFT JOIN attendance a ON a.student_id = ss.student_id AND a.subject_id = ss.subject_id
                    WHERE ss.student_id = ? AND ss.subject_id = ?
                    ORDER BY m.id DESC, a.id DESC LIMIT 1
                    """,
                    (session["user_id"], subject_id),
                ).fetchone()
                if not row:
                    return json_response(self, {"error": "Subject not found for student"}, HTTPStatus.NOT_FOUND)
                scores = compute_scores(row["ia1"] or 0, row["ia2"] or 0, row["ia3"] or 0, row["assignment1"] or 0, row["assignment2"] or 0)
                att = attendance_status(row["asp"] or 0, row["payment_done"] or 0)
                final_eligible = scores["cie_eligible"] and att["final_eligible"]
                reasons = []
                if not scores["cie_eligible"]:
                    reasons.append("CIE criteria not satisfied")
                if not att["final_eligible"]:
                    reasons.append("Attendance criteria not satisfied")
                return json_response(self, {"subject": row["subject_name"], "ia1": row["ia1"] or 0, "ia2": row["ia2"] or 0, "ia3": row["ia3"] or 0, "assignment1": row["assignment1"] or 0, "assignment2": row["assignment2"] or 0, "attendance": row["asp"] or 0, **scores, **att, "final_eligible": final_eligible, "reasons": reasons})

            if path == "/api/student/hall-ticket" and session["role"] == "student":
                cur = conn.cursor()
                row = cur.execute("SELECT cr.status, s.name, s.usn, s.branch FROM clearance_requests cr JOIN students s ON s.id = cr.student_id WHERE cr.student_id = ?", (session["user_id"],)).fetchone()
                if not row or row["status"] != "approved":
                    return json_response(self, {"error": "Hall ticket not available yet"}, HTTPStatus.BAD_REQUEST)
                return json_response(self, {"student_name": row["name"], "usn": row["usn"], "branch": row["branch"], "signed_by": "HOD", "status": "Approved"})

            if path == "/api/faculty/profile" and session["role"] == "faculty":
                cur = conn.cursor()
                row = cur.execute("SELECT id, name, teacher_id, branch, setup_complete FROM faculties WHERE id = ?", (session["user_id"],)).fetchone()
                if not row:
                    return json_response(self, {"error": "Faculty not found"}, HTTPStatus.NOT_FOUND)
                subs = cur.execute("SELECT s.id, s.name FROM faculty_subjects fs JOIN subjects s ON s.id = fs.subject_id WHERE fs.faculty_id = ? ORDER BY s.name", (session["user_id"],)).fetchall()
                payload = dict(row)
                payload["subjects"] = [dict(r) for r in subs]
                return json_response(self, payload)

            if path in ["/api/faculty/marks", "/api/faculty/attendance"] and session["role"] == "faculty":
                subject_id = int(parse_qs(parsed.query).get("subject_id", [0])[0])
                cur = conn.cursor()
                if not cur.execute("SELECT 1 FROM faculty_subjects WHERE faculty_id = ? AND subject_id = ?", (session["user_id"], subject_id)).fetchone():
                    return json_response(self, {"error": "Not your subject"}, HTTPStatus.FORBIDDEN)
                ensure_mark_and_attendance(conn, session["user_id"], subject_id)

                if path == "/api/faculty/marks":
                    cur.execute(
                        """
                        SELECT st.id as student_id, st.name, st.usn, m.ia1, m.ia2, m.ia3, m.assignment1, m.assignment2
                        FROM student_subjects ss
                        JOIN students st ON st.id = ss.student_id
                        LEFT JOIN marks m ON m.student_id = st.id AND m.subject_id = ss.subject_id AND m.faculty_id = ?
                        WHERE ss.subject_id = ? ORDER BY st.usn
                        """,
                        (session["user_id"], subject_id),
                    )
                    rows = []
                    for idx, r in enumerate(cur.fetchall(), start=1):
                        scores = compute_scores(r["ia1"] or 0, r["ia2"] or 0, r["ia3"] or 0, r["assignment1"] or 0, r["assignment2"] or 0)
                        rows.append({"serial": idx, "student_id": r["student_id"], "name": r["name"], "usn": r["usn"], "ia1": r["ia1"] or 0, "ia2": r["ia2"] or 0, "ia3": r["ia3"] or 0, "ia_avg_30": scores["ia_avg_30"], "assignment1": r["assignment1"] or 0, "assignment2": r["assignment2"] or 0, "assignment_avg_20": scores["assignment_avg_20"], "cie_50": scores["cie_50"], "eligible": "YES" if scores["cie_eligible"] else "NO"})
                    return json_response(self, {"rows": rows})

                cur.execute(
                    """
                    SELECT st.id as student_id, st.name, st.usn, a.asp
                    FROM student_subjects ss
                    JOIN students st ON st.id = ss.student_id
                    LEFT JOIN attendance a ON a.student_id = st.id AND a.subject_id = ss.subject_id AND a.faculty_id = ?
                    WHERE ss.subject_id = ? ORDER BY st.usn
                    """,
                    (session["user_id"], subject_id),
                )
                rows = []
                for idx, r in enumerate(cur.fetchall(), start=1):
                    asp = r["asp"] or 0
                    rows.append({"serial": idx, "student_id": r["student_id"], "name": r["name"], "usn": r["usn"], "asp": asp, "eligible": "YES" if asp >= 85 else "NO"})
                return json_response(self, {"rows": rows})

            if path == "/api/incharge/requests" and session["role"] == "incharge":
                cur = conn.cursor()
                rows = cur.execute("SELECT cr.id, cr.status, cr.created_at, s.name as student_name, s.usn, s.branch FROM clearance_requests cr JOIN students s ON s.id = cr.student_id ORDER BY cr.id DESC").fetchall()
                return json_response(self, {"requests": [dict(r) for r in rows]})

            return json_response(self, {"error": "Not found"}, HTTPStatus.NOT_FOUND)
        finally:
            conn.close()
    def handle_api_post(self, parsed):
        path = parsed.path
        conn = get_db()
        try:
            data = parse_json(self)

            if path == "/api/auth/student-login":
                usn = (data.get("usn") or "").strip().upper()
                password = data.get("password") or ""
                if not USN_RE.match(usn):
                    return json_response(self, {"error": "Invalid USN"}, HTTPStatus.BAD_REQUEST)
                if not PASSWORD_RE.match(password):
                    return json_response(self, {"error": "Invalid password format"}, HTTPStatus.BAD_REQUEST)
                cur = conn.cursor()
                row = cur.execute("SELECT id, password, setup_complete FROM students WHERE usn = ?", (usn,)).fetchone()
                if row and row["password"] != password:
                    return json_response(self, {"error": "Incorrect password"}, HTTPStatus.UNAUTHORIZED)
                if not row:
                    cur.execute("INSERT INTO students(name, usn, password) VALUES (?, ?, ?)", (f"Student {usn[-3:]}", usn, password))
                    conn.commit()
                    user_id = cur.lastrowid
                    setup_complete = 0
                else:
                    user_id = row["id"]
                    setup_complete = row["setup_complete"]
                token = secrets.token_hex(24)
                SESSIONS[token] = {"role": "student", "user_id": user_id}
                return json_response(self, {"token": token, "role": "student", "setup_complete": bool(setup_complete)})

            if path == "/api/auth/faculty-login":
                teacher_id = (data.get("teacher_id") or "").strip().upper()
                password = data.get("password") or ""
                if not TEACHER_ID_RE.match(teacher_id):
                    return json_response(self, {"error": "Invalid Teacher ID"}, HTTPStatus.BAD_REQUEST)
                if not PASSWORD_RE.match(password):
                    return json_response(self, {"error": "Invalid password format"}, HTTPStatus.BAD_REQUEST)
                cur = conn.cursor()
                row = cur.execute("SELECT id, password, setup_complete FROM faculties WHERE teacher_id = ?", (teacher_id,)).fetchone()
                if row and row["password"] != password:
                    return json_response(self, {"error": "Incorrect password"}, HTTPStatus.UNAUTHORIZED)
                if not row:
                    cur.execute("INSERT INTO faculties(name, teacher_id, password) VALUES (?, ?, ?)", (f"Faculty {teacher_id}", teacher_id, password))
                    conn.commit()
                    user_id = cur.lastrowid
                    setup_complete = 0
                else:
                    user_id = row["id"]
                    setup_complete = row["setup_complete"]
                token = secrets.token_hex(24)
                SESSIONS[token] = {"role": "faculty", "user_id": user_id}
                return json_response(self, {"token": token, "role": "faculty", "setup_complete": bool(setup_complete)})

            if path == "/api/auth/incharge-login":
                incharge_id = (data.get("incharge_id") or "").strip().upper()
                password = data.get("password") or ""
                cur = conn.cursor()
                row = cur.execute("SELECT id, password FROM incharges WHERE incharge_id = ?", (incharge_id,)).fetchone()
                if not row or row["password"] != password:
                    return json_response(self, {"error": "Invalid incharge credentials"}, HTTPStatus.UNAUTHORIZED)
                token = secrets.token_hex(24)
                SESSIONS[token] = {"role": "incharge", "user_id": row["id"]}
                return json_response(self, {"token": token, "role": "incharge"})

            session = get_session(self)
            if not session:
                return json_response(self, {"error": "Unauthorized"}, HTTPStatus.UNAUTHORIZED)

            if path == "/api/student/setup" and session["role"] == "student":
                name = (data.get("name") or "").strip() or "Student"
                branch = (data.get("branch") or "").upper().strip()
                subjects = data.get("subjects") or []
                photo_url = (data.get("photo_url") or "https://placehold.co/120x120").strip()
                if branch not in BRANCHES:
                    return json_response(self, {"error": "Invalid branch"}, HTTPStatus.BAD_REQUEST)
                if len(subjects) != 6:
                    return json_response(self, {"error": "Select exactly 6 subjects"}, HTTPStatus.BAD_REQUEST)
                allowed = set(SUBJECTS_BY_BRANCH.get(branch, []))
                if any(sub not in allowed for sub in subjects):
                    return json_response(self, {"error": "Invalid subject selection"}, HTTPStatus.BAD_REQUEST)
                cur = conn.cursor()
                cur.execute("UPDATE students SET name = ?, branch = ?, photo_url = ?, setup_complete = 1 WHERE id = ?", (name, branch, photo_url, session["user_id"]))
                cur.execute("DELETE FROM student_subjects WHERE student_id = ?", (session["user_id"],))
                for sub in subjects:
                    sid = cur.execute("SELECT id FROM subjects WHERE branch = ? AND name = ?", (branch, sub)).fetchone()["id"]
                    cur.execute("INSERT INTO student_subjects(student_id, subject_id) VALUES (?, ?)", (session["user_id"], sid))
                conn.commit()
                return json_response(self, {"message": "Student profile created"})

            if path == "/api/faculty/setup" and session["role"] == "faculty":
                name = (data.get("name") or "").strip() or "Faculty"
                branch = (data.get("branch") or "").upper().strip()
                subjects = data.get("subjects") or []
                if branch not in FACULTY_BRANCHES:
                    return json_response(self, {"error": "Invalid faculty branch"}, HTTPStatus.BAD_REQUEST)
                limit = 4 if branch == "EC" else 3
                if not (1 <= len(subjects) <= limit):
                    return json_response(self, {"error": f"Select between 1 and {limit} subjects"}, HTTPStatus.BAD_REQUEST)
                allowed = set(SUBJECTS_BY_BRANCH.get(branch, []))
                if any(sub not in allowed for sub in subjects):
                    return json_response(self, {"error": "Invalid subject selection"}, HTTPStatus.BAD_REQUEST)
                cur = conn.cursor()
                cur.execute("UPDATE faculties SET name = ?, branch = ?, setup_complete = 1 WHERE id = ?", (name, branch, session["user_id"]))
                cur.execute("DELETE FROM faculty_subjects WHERE faculty_id = ?", (session["user_id"],))
                for sub in subjects:
                    sid = cur.execute("SELECT id FROM subjects WHERE branch = ? AND name = ?", (branch, sub)).fetchone()["id"]
                    cur.execute("INSERT INTO faculty_subjects(faculty_id, subject_id) VALUES (?, ?)", (session["user_id"], sid))
                conn.commit()
                return json_response(self, {"message": "Faculty profile created"})
            if path == "/api/faculty/marks/update" and session["role"] == "faculty":
                subject_id = int(data.get("subject_id") or 0)
                student_id = int(data.get("student_id") or 0)
                ia1 = float(data.get("ia1") or 0)
                ia2 = float(data.get("ia2") or 0)
                ia3 = float(data.get("ia3") or 0)
                a1 = float(data.get("assignment1") or 0)
                a2 = float(data.get("assignment2") or 0)
                if any(x < 0 for x in [ia1, ia2, ia3, a1, a2]):
                    return json_response(self, {"error": "Marks cannot be negative"}, HTTPStatus.BAD_REQUEST)
                if any(x > 40 for x in [ia1, ia2, ia3]) or any(x > 30 for x in [a1, a2]):
                    return json_response(self, {"error": "Marks out of range"}, HTTPStatus.BAD_REQUEST)
                cur = conn.cursor()
                if not cur.execute("SELECT 1 FROM faculty_subjects WHERE faculty_id = ? AND subject_id = ?", (session["user_id"], subject_id)).fetchone():
                    return json_response(self, {"error": "Not your subject"}, HTTPStatus.FORBIDDEN)
                cur.execute(
                    """
                    INSERT INTO marks(student_id, subject_id, faculty_id, ia1, ia2, ia3, assignment1, assignment2)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(student_id, subject_id, faculty_id)
                    DO UPDATE SET ia1 = excluded.ia1, ia2 = excluded.ia2, ia3 = excluded.ia3,
                                  assignment1 = excluded.assignment1, assignment2 = excluded.assignment2
                    """,
                    (student_id, subject_id, session["user_id"], ia1, ia2, ia3, a1, a2),
                )
                conn.commit()
                return json_response(self, {"message": "Marks updated"})

            if path == "/api/faculty/attendance/update" and session["role"] == "faculty":
                subject_id = int(data.get("subject_id") or 0)
                student_id = int(data.get("student_id") or 0)
                asp = float(data.get("asp") or 0)
                if asp < 0 or asp > 100:
                    return json_response(self, {"error": "Attendance must be between 0 and 100"}, HTTPStatus.BAD_REQUEST)
                cur = conn.cursor()
                if not cur.execute("SELECT 1 FROM faculty_subjects WHERE faculty_id = ? AND subject_id = ?", (session["user_id"], subject_id)).fetchone():
                    return json_response(self, {"error": "Not your subject"}, HTTPStatus.FORBIDDEN)
                cur.execute(
                    """
                    INSERT INTO attendance(student_id, subject_id, faculty_id, asp)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(student_id, subject_id, faculty_id)
                    DO UPDATE SET asp = excluded.asp
                    """,
                    (student_id, subject_id, session["user_id"], asp),
                )
                conn.commit()
                return json_response(self, {"message": "Attendance updated"})

            if path == "/api/student/pay-fine" and session["role"] == "student":
                subject_id = int(data.get("subject_id") or 0)
                cur = conn.cursor()
                cur.execute("UPDATE attendance SET payment_done = 1 WHERE student_id = ? AND subject_id = ? AND asp >= 75 AND asp < 85", (session["user_id"], subject_id))
                if cur.rowcount == 0:
                    return json_response(self, {"error": "Payment not required for this subject"}, HTTPStatus.BAD_REQUEST)
                conn.commit()
                return json_response(self, {"message": "Dummy payment successful"})

            if path == "/api/student/clearance/request" and session["role"] == "student":
                cur = conn.cursor()
                rows = cur.execute(
                    """
                    SELECT m.ia1, m.ia2, m.ia3, m.assignment1, m.assignment2, a.asp, a.payment_done
                    FROM student_subjects ss
                    LEFT JOIN marks m ON m.student_id = ss.student_id AND m.subject_id = ss.subject_id
                    LEFT JOIN attendance a ON a.student_id = ss.student_id AND a.subject_id = ss.subject_id
                    WHERE ss.student_id = ?
                    """,
                    (session["user_id"],),
                ).fetchall()
                if len(rows) < 6:
                    return json_response(self, {"error": "Complete student setup first"}, HTTPStatus.BAD_REQUEST)
                for r in rows:
                    scores = compute_scores(r["ia1"] or 0, r["ia2"] or 0, r["ia3"] or 0, r["assignment1"] or 0, r["assignment2"] or 0)
                    att = attendance_status(r["asp"] or 0, r["payment_done"] or 0)
                    if not (scores["cie_eligible"] and att["final_eligible"]):
                        return json_response(self, {"error": "Not eligible in all subjects"}, HTTPStatus.BAD_REQUEST)
                cur.execute(
                    """
                    INSERT INTO clearance_requests(student_id, status, created_at)
                    VALUES (?, 'pending', ?)
                    ON CONFLICT(student_id)
                    DO UPDATE SET status = 'pending', approved_by = NULL, created_at = excluded.created_at
                    """,
                    (session["user_id"], datetime.utcnow().isoformat()),
                )
                conn.commit()
                return json_response(self, {"message": "No-due clearance request sent"})

            if path.startswith("/api/incharge/requests/") and path.endswith("/approve") and session["role"] == "incharge":
                req_id = int(path.split("/")[4])
                cur = conn.cursor()
                cur.execute("UPDATE clearance_requests SET status = 'approved', approved_by = ? WHERE id = ?", (session["user_id"], req_id))
                if cur.rowcount == 0:
                    return json_response(self, {"error": "Request not found"}, HTTPStatus.NOT_FOUND)
                conn.commit()
                return json_response(self, {"message": "Request approved"})

            return json_response(self, {"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError:
            return json_response(self, {"error": "Invalid input"}, HTTPStatus.BAD_REQUEST)
        finally:
            conn.close()


def run_server(port=8000):
    init_db()
    os.makedirs(WEB_DIR, exist_ok=True)
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Server running at http://localhost:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run_server()
