

import streamlit as st
import sqlite3
from datetime import date
import pandas as pd

# -------------------------------
# Database utilities
# -------------------------------

@st.cache_resource
def get_conn():
    conn = sqlite3.connect("vehicles.db", check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def migrate_old_columns():
    conn = get_conn()
    c = conn.cursor()

    # Departments
    c.execute("PRAGMA table_info(departments)")
    cols = [col[1] for col in c.fetchall()]
    if "password_hash" in cols:
        c.execute("ALTER TABLE departments RENAME TO departments_old")
        c.execute("""
            CREATE TABLE departments (
                dept_id INTEGER PRIMARY KEY AUTOINCREMENT,
                dept_name TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)
        c.execute("""
            INSERT INTO departments (dept_id, dept_name, password)
            SELECT dept_id, dept_name, password_hash FROM departments_old
        """)
        c.execute("DROP TABLE departments_old")

    # Admin
    c.execute("PRAGMA table_info(admin)")
    cols = [col[1] for col in c.fetchall()]
    if "password_hash" in cols:
        c.execute("ALTER TABLE admin RENAME TO admin_old")
        c.execute("""
            CREATE TABLE admin (
                admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)
        c.execute("""
            INSERT INTO admin (admin_id, username, password)
            SELECT admin_id, username, password_hash FROM admin_old
        """)
        c.execute("DROP TABLE admin_old")

    # App access
    c.execute("PRAGMA table_info(app_access)")
    cols = [col[1] for col in c.fetchall()]
    if "password_hash" in cols:
        c.execute("ALTER TABLE app_access RENAME TO app_access_old")
        c.execute("""
            CREATE TABLE app_access (
                id INTEGER PRIMARY KEY,
                password TEXT NOT NULL
            )
        """)
        c.execute("""
            INSERT INTO app_access (id, password)
            SELECT id, password_hash FROM app_access_old
        """)
        c.execute("DROP TABLE app_access_old")

    conn.commit()


def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS departments (
        dept_id INTEGER PRIMARY KEY AUTOINCREMENT,
        dept_name TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS vehicles (
        permit_number TEXT PRIMARY KEY,
        vehicle_number TEXT NOT NULL,
        date_issued TEXT NOT NULL,
        equipment_type TEXT NOT NULL,
        dept_id INTEGER NOT NULL,
        FOREIGN KEY(dept_id) REFERENCES departments(dept_id) ON DELETE CASCADE
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS admin (
        admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS app_access (
        id INTEGER PRIMARY KEY,
        password TEXT NOT NULL
    )
    """)

    conn.commit()
    migrate_old_columns()

    if c.execute("SELECT COUNT(*) FROM app_access").fetchone()[0] == 0:
        c.execute("INSERT INTO app_access VALUES (1, 'asanko123')")

    if c.execute("SELECT COUNT(*) FROM admin").fetchone()[0] == 0:
        c.execute("INSERT INTO admin VALUES (NULL, 'admin', 'admin123')")

    if c.execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 0:
        for d in ["Transport", "Security", "Maintenance"]:
            c.execute("INSERT INTO departments VALUES (NULL, ?, 'dept123')", (d,))

    conn.commit()

# -------------------------------
# Helper functions
# -------------------------------

def verify_app_password(p):
    return get_conn().execute(
        "SELECT 1 FROM app_access WHERE id=1 AND password=?", (p,)
    ).fetchone() is not None

def verify_admin(u, p):
    return get_conn().execute(
        "SELECT 1 FROM admin WHERE username=? AND password=?", (u, p)
    ).fetchone() is not None

def get_departments():
    return pd.read_sql_query("SELECT dept_id, dept_name FROM departments", get_conn())

def get_department_by_name(name):
    return get_conn().execute(
        "SELECT dept_id, password FROM departments WHERE dept_name=?", (name,)
    ).fetchone()

def verify_department_password(name, p):
    row = get_department_by_name(name)
    return row and row[1] == p

def get_department_records(dept_id):
    return pd.read_sql_query(
        "SELECT permit_number, vehicle_number, date_issued, equipment_type FROM vehicles WHERE dept_id=?",
        get_conn(), params=(dept_id,)
    )

def insert_vehicle(vn, di, et, pn, dept_id):
    get_conn().execute(
        "INSERT INTO vehicles VALUES (?,?,?,?,?)",
        (pn, vn, di, et, dept_id)
    )
    get_conn().commit()

def delete_vehicle(pn, dept_id):
    get_conn().execute(
        "DELETE FROM vehicles WHERE permit_number=? AND dept_id=?",
        (pn, dept_id)
    )
    get_conn().commit()

# -------------------------------
# App Initialization
# -------------------------------

st.set_page_config("Asanko Vehicle Tracking", "🚚", layout="wide")
init_db()

if "app_logged_in" not in st.session_state:
    st.session_state.app_logged_in = False
if "dept_access" not in st.session_state:
    st.session_state.dept_access = {}
if "admin_logged_in" not in st.session_state:
    st.session_state.admin_logged_in = False

# -------------------------------
# Global Login
# -------------------------------

if not st.session_state.app_logged_in:
    st.title("🔐 System Access")
    pwd = st.text_input("System password", type="password")
    if st.button("Login"):
        if verify_app_password(pwd):
            st.session_state.app_logged_in = True
            st.rerun()
        else:
            st.error("Wrong password")
    st.stop()

# -------------------------------
# Sidebar
# -------------------------------

page = st.sidebar.radio("Navigation", ["Department page", "Admin page"])
if st.sidebar.button("Logout"):
    st.session_state.clear()
    st.rerun()

# -------------------------------
# Department Page
# -------------------------------

if page == "Department page":
    st.header("Department Vehicle Records")

    depts = get_departments()
    dept = st.selectbox("Department", depts["dept_name"])
    pwd = st.text_input("Department password", type="password")

    if dept not in st.session_state.dept_access:
        if pwd and verify_department_password(dept, pwd):
            st.session_state.dept_access[dept] = True

    if dept not in st.session_state.dept_access:
        st.warning("Enter department password")
        st.stop()

    dept_id = get_department_by_name(dept)[0]
    df = get_department_records(dept_id)

    search = st.text_input("Search by Permit Number")
    if search:
        df = df[df["permit_number"].str.contains(search, case=False)]

    with st.form("add_vehicle", clear_on_submit=True):
        st.subheader("Register Vehicle")
        vn = st.text_input("Vehicle Number")
        et = st.text_input("Equipment Type")
        pn = st.text_input("Permit Number")
        di = st.date_input("Date Issued", value=date.today())
        if st.form_submit_button("Add"):
            insert_vehicle(vn, di.isoformat(), et, pn, dept_id)
            st.success("Vehicle added")
            st.rerun()

    st.subheader("Records")
    for _, r in df.iterrows():
        c1, c2, c3, c4, c5 = st.columns([2,2,2,2,1])
        c1.write(r["permit_number"])
        c2.write(r["vehicle_number"])
        c3.write(r["date_issued"])
        c4.write(r["equipment_type"])
        if c5.button("🗑️", key=r["permit_number"]):
            delete_vehicle(r["permit_number"], dept_id)
            st.rerun()

# -------------------------------
# Admin Page
# -------------------------------

if page == "Admin page":
    st.header("Admin Panel")

    if not st.session_state.admin_logged_in:
        u = st.text_input("Username", value="admin")
        p = st.text_input("Password", type="password")
        if st.button("Login"):
            if verify_admin(u, p):
                st.session_state.admin_logged_in = True
                st.rerun()
            else:
                st.error("Invalid login")
        st.stop()

    # Create department
    st.subheader("Create Department")
    nd = st.text_input("Department Name")
    np = st.text_input("Department Password", type="password")
    if st.button("Create"):
        get_conn().execute(
            "INSERT INTO departments (dept_name, password) VALUES (?,?)",
            (nd, np)
        )
        get_conn().commit()
        st.success("Department created")
        st.rerun()

    # 🔐 CHANGE DEPARTMENT PASSWORD (NEW FEATURE)
    st.subheader("Change Department Password")
    dept_to_change = st.selectbox("Select Department", get_departments()["dept_name"])
    new_pwd = st.text_input("New Password", type="password", key="new_dept_pwd")
    if st.button("Update Password"):
        get_conn().execute(
            "UPDATE departments SET password=? WHERE dept_name=?",
            (new_pwd, dept_to_change)
        )
        get_conn().commit()
        st.success("Department password updated")

    # Delete department
    st.subheader("Delete Department")
    del_dept = st.selectbox("Select department", get_departments()["dept_name"], key="del")
    if st.button("Delete"):
        get_conn().execute("DELETE FROM departments WHERE dept_name=?", (del_dept,))
        get_conn().commit()
        st.success("Department deleted")
        st.rerun()

    # Password table
    st.subheader("All Passwords")
    st.table(pd.read_sql_query(
        "SELECT 'App' entity, password FROM app_access UNION ALL SELECT dept_name, password FROM departments",
        get_conn()
    ))
