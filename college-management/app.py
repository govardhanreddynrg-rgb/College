from flask import Flask, render_template, request, redirect, session, flash
import sqlite3
from datetime import date, datetime
import smtplib

app = Flask(__name__)
app.secret_key = "MLA_College_Secret_2026"

def get_db_connection():
    conn = sqlite3.connect("college.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row 
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY, usn TEXT, name TEXT, password TEXT, year TEXT, class TEXT, phone TEXT, email TEXT, status TEXT)""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS teachers(id INTEGER PRIMARY KEY, name TEXT, password TEXT, phone TEXT, email TEXT)""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS timetable(id INTEGER PRIMARY KEY, class TEXT, subject TEXT, teacher TEXT, time TEXT, date TEXT)""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, student_usn TEXT, class TEXT, subject TEXT, date TEXT, status TEXT)""")
    cursor.execute("SELECT * FROM teachers")
    if not cursor.fetchall():
        cursor.execute("INSERT INTO teachers (name, password, phone, email) VALUES ('teacher1', '1234', '0000000000', 'teacher@example.com')")
    conn.commit()
    conn.close()

init_db()

# --- Sorters for your tables ---
@app.template_filter('format_date')
def format_date_filter(value):
    try: return datetime.strptime(value, "%Y-%m-%d").strftime("%A, %B %d, %Y")
    except: return value

def get_time_value(t_str):
    if not t_str: return 9999
    try:
        start = t_str.split("-")[0].strip().lower()
        parts = start.split(":")
        hour = int(''.join(filter(str.isdigit, parts[0])))
        minute = int(''.join(filter(str.isdigit, parts[1][:2]))) if len(parts) > 1 else 0
        if hour < 7: hour += 12 
        return hour * 100 + minute
    except: return 9999

def sort_tt(rows, reverse_date=False):
    data = list(rows)
    data.sort(key=lambda x: get_time_value(x['time']))
    if reverse_date: data.sort(key=lambda x: x['date'], reverse=True)
    return data

def group_by_class(sorted_rows):
    grouped = {}
    for row in sorted_rows:
        c = row['class']
        if c not in grouped: grouped[c] = []
        grouped[c].append(row)
    return dict(sorted(grouped.items()))

def group_by_date(sorted_rows):
    grouped = {}
    for row in sorted_rows:
        d = row['date']
        if d not in grouped: grouped[d] = []
        grouped[d].append(row)
    return grouped

# ================= 1. THE MASTER EMAIL FUNCTION =================
def send_email(to_email, subject, message):
    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        # Your exact credentials (Spaces removed for Google Security)
        server.login("govardhanreddynrg@gmail.com", "lstzuoshcwnpbesc") 
        full_msg = f"Subject: {subject}\n\n{message}"
        server.sendmail("govardhanreddynrg@gmail.com", to_email, full_msg)
        server.quit()
        print(f"Email sent successfully to {to_email}")
    except Exception as e: 
        print("Email Error:", e)

# ================= LOGIN SYSTEM =================
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u, p = request.form["username"], request.form["password"]
        if u == "admin" and p == "1234":
            session["role"] = "admin"
            return redirect("/admin")
            
        conn = get_db_connection()
        teacher = conn.execute("SELECT * FROM teachers WHERE name=? AND password=?", (u, p)).fetchone()
        if teacher:
            session.update({"role": "teacher", "user": u})
            conn.close()
            return redirect("/teacher")
            
        student = conn.execute("SELECT * FROM students WHERE usn=? AND password=?", (u, p)).fetchone()
        if student:
            if student["status"] == "suspended": return "Account Suspended"
            session.update({"role": "student", "user": u, "class_group": f"{student['year']} - {student['class']}"})
            conn.close()
            return redirect("/student")
            
        conn.close()
        return "Invalid Login Credentials"
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ================= ADMIN ROUTES =================
@app.route("/admin")
def admin():
    if session.get("role") != "admin": return redirect("/")
    return render_template("admin.html")

@app.route("/manage_students", methods=["GET", "POST"])
def manage_students():
    if session.get("role") != "admin": return redirect("/")
    conn = get_db_connection()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            s_usn, s_name, s_pass = request.form["usn"], request.form["name"], request.form["password"]
            s_year, s_class = request.form["year"], request.form["class"]
            s_phone, s_email = request.form["phone"], request.form["email"]

            conn.execute("INSERT INTO students (usn, name, password, year, class, phone, email, status) VALUES (?,?,?,?,?,?,?,?)",
                         (s_usn, s_name, s_pass, s_year, s_class, s_phone, s_email, "active"))
            
            # TRIGGER 1: STUDENT ACCOUNT CREATED EMAIL
            if s_email: 
                send_email(s_email, "Student Portal Account Created", f"Welcome to the College Portal, {s_name}!\n\nYour login details are:\nUSN: {s_usn}\nPassword: {s_pass}\n\nPlease login to view your timetable and attendance.")
        
        elif action == "delete": conn.execute("DELETE FROM students WHERE id=?", (request.form["id"],))
        elif action in ["suspend", "activate"]:
            new_status = 'suspended' if action == 'suspend' else 'active'
            conn.execute("UPDATE students SET status=? WHERE id=?", (new_status, request.form["id"]))
        conn.commit()
        
    students = conn.execute("SELECT * FROM students").fetchall()
    conn.close()
    return render_template("manage_students.html", students=students)

@app.route("/manage_teachers", methods=["GET", "POST"])
def manage_teachers():
    if session.get("role") != "admin": return redirect("/")
    conn = get_db_connection()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            t_name, t_pass = request.form["name"], request.form["password"]
            t_phone, t_email = request.form["phone"], request.form["email"]
            conn.execute("INSERT INTO teachers (name, password, phone, email) VALUES (?,?,?,?)", (t_name, t_pass, t_phone, t_email))
            
            # TRIGGER 1B: TEACHER ACCOUNT CREATED EMAIL
            if t_email: 
                send_email(t_email, "Faculty Account Created", f"Welcome, Professor {t_name}!\n\nYour Faculty Portal password is: {t_pass}\n\nPlease login to view your assigned classes.")
        
        elif action == "delete": conn.execute("DELETE FROM teachers WHERE id=?", (request.form["id"],))
        conn.commit()
    teachers = conn.execute("SELECT * FROM teachers").fetchall()
    conn.close()
    return render_template("manage_teachers.html", teachers=teachers)

@app.route("/manage_timetable", methods=["GET", "POST"])
def manage_timetable():
    if session.get("role") != "admin": return redirect("/")
    conn = get_db_connection()
    today = str(date.today())
    today_display = date.today().strftime("%A, %B %d, %Y") 
    
    if request.method == "POST":
        y, c, d = request.form["year"].strip(), request.form["class"].strip(), request.form["date"].strip()
        comb_class = f"{y} - {c}"
        conflicts = []
        valid_periods = []
        times_in_form = set() 
        
        for i in range(1, 7):
            sub, tchr, tm = request.form.get(f"subject_{i}"), request.form.get(f"teacher_{i}", "N/A"), request.form.get(f"time_{i}")
            if sub and tm:
                sub, tchr, tm = sub.strip(), tchr.strip(), tm.strip().replace(" ", "")
                if tm in times_in_form:
                    conflicts.append(f"FORM ERROR: You entered the time '{tm}' more than once!")
                    continue
                times_in_form.add(tm)

                if tchr and tchr not in ["", "N/A"]:
                    conflict = conn.execute("SELECT * FROM timetable WHERE teacher=? AND date=? AND LOWER(time)=LOWER(?) AND LOWER(class)!=LOWER(?)", (tchr, d, tm, comb_class)).fetchone()
                    if conflict: conflicts.append(f"ALREADY ASSIGNED: Teacher '{tchr}' is already booked at {tm} in {conflict['class']}.")
                
                valid_periods.append((comb_class, sub, tchr, tm, d))
        
        if conflicts:
            for conf in conflicts: flash(conf)
        else:
            if valid_periods:
                for vp in valid_periods:
                    conn.execute("INSERT INTO timetable (class, subject, teacher, time, date) VALUES (?,?,?,?,?)", vp)
                conn.commit()
                flash(f"✅ Timetable successfully published for {comb_class}!")
                
                # TRIGGER 2: TIMETABLE PUBLISHED EMAIL
                st_emails = conn.execute("SELECT email FROM students WHERE year=? AND LOWER(class)=LOWER(?) AND email IS NOT NULL", (y, c)).fetchall()
                for s in st_emails: 
                    send_email(s['email'], f"Timetable Update: {comb_class}", f"A new schedule for your class has been posted for {d}.\nPlease login to your Student Portal to view your classes.")

    tt_raw = conn.execute("SELECT * FROM timetable WHERE date=?", (today,)).fetchall()
    tt_other = conn.execute("SELECT * FROM timetable WHERE date!=?", (today,)).fetchall()
    teachers = conn.execute("SELECT name FROM teachers").fetchall()
    conn.close()
    
    return render_template("manage_timetable.html", today_date=today_display, today_group=group_by_class(sort_tt(tt_raw)), other_group=group_by_date(sort_tt(tt_other, True)), teachers=teachers)

@app.route("/delete_timetable", methods=["POST"])
def delete_timetable():
    conn = get_db_connection()
    conn.execute("DELETE FROM timetable WHERE id=?", (request.form["id"],))
    conn.commit()
    conn.close()
    return redirect("/manage_timetable")


# ================= TEACHER ROUTES (ATTENDANCE LOGIC) =================
@app.route("/teacher")
def teacher():
    if session.get("role") != "teacher": return redirect("/")
    conn = get_db_connection()
    today = str(date.today())
    today_display = date.today().strftime("%A, %B %d, %Y")
    raw_today = conn.execute("SELECT * FROM timetable WHERE teacher=? AND date=?", (session["user"], today)).fetchall()
    raw_past = conn.execute("SELECT * FROM timetable WHERE teacher=? AND date!=?", (session["user"], today)).fetchall()
    conn.close()
    return render_template("teacher.html", today_date=today_display, tt_today=sort_tt(raw_today), tt_past=group_by_date(sort_tt(raw_past, True)), user=session["user"])

@app.route("/mark_attendance", methods=["GET", "POST"])
def mark_attendance():
    if session.get("role") != "teacher": return redirect("/")
    conn = get_db_connection()
    
    if request.method == "POST":
        step = request.form.get("step")
        if step == "select_class":
            sel_c, sel_s = request.form["class"], request.form["subject"]
            parts = sel_c.split(" - ")
            if len(parts) == 2: sts = conn.execute("SELECT * FROM students WHERE year=? AND LOWER(class)=LOWER(?) AND status='active'", (parts[0], parts[1])).fetchall()
            else: sts = conn.execute("SELECT * FROM students WHERE LOWER(class)=LOWER(?) AND status='active'", (sel_c,)).fetchall()
            conn.close()
            return render_template("mark_attendance.html", students=sts, t_class=sel_c, subject=sel_s, step="mark")
            
        elif step == "submit_attendance":
            d = str(date.today())
            for usn in request.form.getlist("usn"):
                stat = request.form.get(f"status_{usn}")
                
                # 1. Save the attendance to database
                conn.execute("INSERT INTO attendance (student_usn, class, subject, date, status) VALUES (?,?,?,?,?)", 
                             (usn, request.form["class"], request.form["subject"], d, stat))
                
                # TRIGGER 3: CHECK FOR LOW ATTENDANCE (< 75%)
                student_info = conn.execute("SELECT name, email FROM students WHERE usn=?", (usn,)).fetchone()
                if student_info and student_info["email"]:
                    # Count total classes and present classes for this student
                    total = conn.execute("SELECT COUNT(*) FROM attendance WHERE student_usn=?", (usn,)).fetchone()[0]
                    presents = conn.execute("SELECT COUNT(*) FROM attendance WHERE student_usn=? AND status='Present'", (usn,)).fetchone()[0]
                    
                    # Only trigger if they've had at least 3 classes total (prevents 0% spam on Day 1)
                    if total >= 3:
                        percentage = (presents / total) * 100
                        if percentage < 75.0:
                            msg = f"Dear {student_info['name']},\n\nURGENT: Your overall attendance has dropped to {round(percentage, 2)}%.\n\nUniversity regulations require a minimum of 75% attendance. Please attend your upcoming classes regularly to avoid academic penalty."
                            send_email(student_info["email"], "⚠️ URGENT: Low Attendance Warning", msg)

            conn.commit()
            conn.close()
            return redirect("/teacher")
            
    classes = conn.execute("SELECT DISTINCT class, subject FROM timetable WHERE teacher=?", (session["user"],)).fetchall()
    conn.close()
    return render_template("mark_attendance.html", classes=classes, step="select")


# ================= STUDENT ROUTES =================
@app.route("/student")
def student():
    if session.get("role") != "student": return redirect("/")
    conn = get_db_connection()
    today, cl_gp, usn = str(date.today()), session["class_group"], session["user"]
    today_display = date.today().strftime("%A, %B %d, %Y")
    
    tt_t = sort_tt(conn.execute("SELECT * FROM timetable WHERE LOWER(class)=LOWER(?) AND date=?", (cl_gp, today)).fetchall())
    tt_p = sort_tt(conn.execute("SELECT * FROM timetable WHERE LOWER(class)=LOWER(?) AND date!=?", (cl_gp, today)).fetchall(), True)
    
    att = conn.execute("SELECT * FROM attendance WHERE student_usn=? ORDER BY date DESC", (usn,)).fetchall()
    
    stats = {}
    for r in att:
        s = r["subject"]
        if s not in stats: stats[s] = {"t":0, "p":0}
        stats[s]["t"] += 1
        if r["status"] == "Present": stats[s]["p"] += 1
        
    percents = {k: round((v['p']/v['t'])*100, 2) for k,v in stats.items()}
    overall = round((sum(x['p'] for x in stats.values())/sum(x['t'] for x in stats.values()))*100, 2) if stats else 0
    
    conn.close()
    return render_template("student.html", today_date=today_display, tt_today=tt_t, tt_past=group_by_date(tt_p), attendance=att, percents=percents, overall=overall, class_name=cl_gp)

if __name__ == "__main__":
    app.run(debug=True)