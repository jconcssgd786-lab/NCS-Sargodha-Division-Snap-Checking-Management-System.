
import streamlit as st
import sqlite3
import pandas as pd
import hashlib
import secrets
import os
import json
from datetime import datetime, date
from pathlib import Path

# ---------------- CONFIGURATION ----------------

st.set_page_config(
    page_title="NCS Sargodha Division",
    page_icon="🛡️",
    layout="wide"
)

DATA_DIR = Path(os.getenv("NCS_DATA_DIR", "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "ncs_database.db"

DISTRICTS = ["Sargodha", "Khushab", "Mianwali", "Bhakkar"]

DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

# ---------------- DATABASE ----------------

def connect_db():
    return sqlite3.connect(DB_PATH)

def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, 310000
    )
    return salt.hex() + "$" + digest.hex()

def verify_password(password, stored):
    try:
        salt, digest = stored.split("$")
        calculated = hashlib.pbkdf2_hmac(
            "sha256", password.encode(),
            bytes.fromhex(salt), 310000
        )
        return calculated.hex() == digest
    except Exception:
        return False

def initialize_database():
    with connect_db() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT,
            district TEXT
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS checking(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_code TEXT UNIQUE,
            district TEXT,
            naka_location TEXT,
            check_date TEXT,
            check_time TEXT,
            incharge TEXT,
            rank TEXT,
            force_number TEXT,
            vehicle_number TEXT,
            vehicle_type TEXT,
            vehicle_model TEXT,
            persons_checked INTEGER,
            result TEXT,
            recovery TEXT,
            quantity TEXT,
            fir_number TEXT,
            police_station TEXT,
            action_taken TEXT,
            remarks TEXT,
            photographs TEXT,
            created_by TEXT,
            created_at TEXT
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            action TEXT,
            record_code TEXT,
            event_time TEXT
        )
        """)

        # Create initial administrator only when configured.
        if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            username = os.getenv("NCS_ADMIN_USER")
            password = os.getenv("NCS_ADMIN_PASSWORD")
            if username and password:
                con.execute(
                    "INSERT INTO users(username,password,role,district) VALUES(?,?,?,?)",
                    (username, hash_password(password),
                     "Division Admin", None)
                )

initialize_database()

# ---------------- AUDIT ----------------

def log_action(username, action, record_code=""):
    with connect_db() as con:
        con.execute(
            "INSERT INTO audit(username,action,record_code,event_time) VALUES(?,?,?,?)",
            (username, action, record_code, datetime.now().isoformat())
        )

# ---------------- LOGIN ----------------

def login():
    st.markdown("# 🛡️ NCS SARGODHA DIVISION")
    st.subheader("Snap Checking Management System")

    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submit = st.form_submit_button("LOGIN", use_container_width=True)

    if submit:
        with connect_db() as con:
            user = con.execute(
                "SELECT * FROM users WHERE username=?",
                (username,)
            ).fetchone()

        if user and verify_password(password, user[2]):
            st.session_state["user"] = {
                "username": user[1],
                "role": user[3],
                "district": user[4]
            }
            log_action(username, "LOGIN")
            st.rerun()
        else:
            st.error("Invalid username or password.")

# ---------------- RECORD ACCESS ----------------

def get_records(user):
    with connect_db() as con:
        if user["role"] == "Division Admin":
            return pd.read_sql_query(
                "SELECT * FROM checking ORDER BY id DESC", con
            )

        return pd.read_sql_query(
            "SELECT * FROM checking WHERE district=? ORDER BY id DESC",
            con, params=(user["district"],)
        )

def generate_record_code(district):
    prefix = {
        "Sargodha": "SGD",
        "Khushab": "KSB",
        "Mianwali": "MWI",
        "Bhakkar": "BKR"
    }[district]

    today = date.today().strftime("%Y%m%d")

    with connect_db() as con:
        count = con.execute(
            "SELECT COUNT(*) FROM checking WHERE record_code LIKE ?",
            (f"{prefix}-{today}-%",)
        ).fetchone()[0]

    return f"{prefix}-{today}-{count+1:04d}"

# ---------------- NEW SNAP CHECKING ----------------

def new_check(user):
    st.header("📋 NEW NAKA SNAP CHECKING")

    districts = (
        DISTRICTS if user["role"] == "Division Admin"
        else [user["district"]]
    )

    if not districts or districts[0] not in DISTRICTS:
        st.error("No authorized district assigned.")
        return

    with st.form("checking_form"):

        st.subheader("A. Naka Information")

        c1, c2, c3 = st.columns(3)

        district = c1.selectbox("District", districts)
        location = c2.text_input("Naka Location")
        check_date = c3.date_input("Checking Date", date.today())

        c1, c2, c3 = st.columns(3)

        check_time = c1.time_input("Checking Time")
        incharge = c2.text_input("Naka In-charge")
        rank = c3.text_input("Rank")

        force_no = st.text_input("Force Number")
        
        st.subheader("B. Vehicle Information")

        c1, c2, c3 = st.columns(3)

        vehicle_number = c1.text_input("Vehicle Registration")
        vehicle_type = c2.selectbox(
            "Vehicle Type",
            ["Car", "Motorcycle", "Truck", "Bus",
             "Rickshaw", "Van", "Other"]
        )
        vehicle_model = c3.text_input("Make / Model")

        persons = st.number_input(
            "Number of Persons Checked",
            min_value=0,
            value=0
        )

        st.subheader("C. Checking Result")

        result = st.selectbox(
            "Checking Status",
            [
                "Normal",
                "No Contraband Found",
                "Suspicious - Further Verification",
                "Referred to Police",
                "Case Registered",
                "Recovery Made"
            ]
        )

        st.subheader("D. Recovery Details")

        c1, c2 = st.columns(2)

        recovery = c1.text_input("Substance / Item")
        quantity = c2.text_input("Quantity")

        c1, c2 = st.columns(2)

        fir_number = c1.text_input("FIR Number")
        police_station = c2.text_input("Police Station")

        action = st.text_area("Action Taken")
        remarks = st.text_area("Remarks")

        st.subheader("E. Photograph Upload")

        photographs = st.file_uploader(
            "Upload Naka Photographs",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True
        )

        confirm = st.checkbox(
            "I confirm that the information is accurate "
            "and collected under departmental authority."
        )

        submit = st.form_submit_button(
            "SAVE SNAP CHECKING",
            use_container_width=True
        )

    if submit:

        if not location or not incharge:
            st.error("Naka Location and In-charge are required.")
            return

        if not confirm:
            st.error("Please confirm the declaration.")
            return

        code = generate_record_code(district)

        folder = UPLOAD_DIR / code
        folder.mkdir(parents=True, exist_ok=True)

        photo_paths = []

        for i, photo in enumerate(photographs or []):
            filename = f"{i+1}_{secrets.token_hex(4)}_{Path(photo.name).name}"
            filepath = folder / filename
            filepath.write_bytes(photo.getbuffer())
            photo_paths.append(str(filepath))

        with connect_db() as con:
            con.execute("""
                INSERT INTO checking(
                    record_code,district,naka_location,
                    check_date,check_time,incharge,rank,
                    force_number,vehicle_number,vehicle_type,
                    vehicle_model,persons_checked,result,
                    recovery,quantity,fir_number,
                    police_station,action_taken,remarks,
                    photographs,created_by,created_at
                )
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                code, district, location,
                str(check_date), str(check_time),
                incharge, rank, force_no,
                vehicle_number, vehicle_type,
                vehicle_model, int(persons), result,
                recovery, quantity, fir_number,
                police_station, action, remarks,
                json.dumps(photo_paths),
                user["username"],
                datetime.now().isoformat()
            ))

        log_action(user["username"], "NEW CHECKING", code)

        st.success(f"Record successfully saved: {code}")

# ---------------- ALL RECORDS ----------------

def all_records(user):
    st.header("📁 ALL SNAP CHECKING RECORDS")

    df = get_records(user)

    if df.empty:
        st.info("No records available.")
        return

    search = st.text_input(
        "Search by vehicle number, record number or location"
    )

    if search:
        mask = (
            df["record_code"].fillna("").str.contains(search, case=False) |
            df["vehicle_number"].fillna("").str.contains(search, case=False) |
            df["naka_location"].fillna("").str.contains(search, case=False)
        )
        df = df[mask]

    st.dataframe(df, use_container_width=True, hide_index=True)

    st.download_button(
        "DOWNLOAD EXCEL-COMPATIBLE CSV",
        df.to_csv(index=False).encode("utf-8-sig"),
        "NCS_Snap_Checking_Records.csv",
        "text/csv"
    )

# ---------------- DASHBOARD ----------------

def dashboard(user):
    st.header("📊 DIVISION DASHBOARD")

    df = get_records(user)

    total = len(df)

    vehicles = (
        df["vehicle_number"].fillna("").str.strip().ne("").sum()
        if total else 0
    )

    persons = (
        df["persons_checked"].fillna(0).sum()
        if total else 0
    )

    suspicious = (
        df["result"].str.contains(
            "Suspicious|Police|Case|Recovery",
            case=False, na=False
        ).sum()
        if total else 0
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total Checking", total)
    c2.metric("Vehicles Checked", int(vehicles))
    c3.metric("Persons Checked", int(persons))
    c4.metric("Follow-up Outcomes", int(suspicious))

    st.subheader("District-wise Checking")

    if total:
        district_data = (
            df.groupby("district").size().reset_index(name="Records")
        )

        st.bar_chart(
            district_data.set_index("district")
        )

        st.dataframe(
            district_data,
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("Checking statistics will appear here.")

# ---------------- USER MANAGEMENT ----------------

def user_management(user):
    st.header("👤 USER MANAGEMENT")

    if user["role"] != "Division Admin":
        st.warning("Division Administrator access required.")
        return

    with st.form("create_user"):
        username = st.text_input("New Username")
        password = st.text_input("Password", type="password")

        role = st.selectbox(
            "User Role",
            ["Division Admin", "District Admin", "Naka Operator"]
        )

        district = st.selectbox(
            "District",
            ["None"] + DISTRICTS
        )

        submit = st.form_submit_button("CREATE USER")

    if submit:
        if len(password) < 12:
            st.error("Password must contain at least 12 characters.")
        elif role != "Division Admin" and district == "None":
            st.error("Select a district.")
        else:
            try:
                with connect_db() as con:
                    con.execute("""
                        INSERT INTO users(username,password,role,district)
                        VALUES(?,?,?,?)
                    """, (
                        username,
                        hash_password(password),
                        role,
                        None if district == "None" else district
                    ))

                log_action(user["username"], "CREATE USER")
                st.success("User created successfully.")

            except sqlite3.IntegrityError:
                st.error("Username already exists.")

    with connect_db() as con:
        users = pd.read_sql_query(
            "SELECT id,username,role,district FROM users", con
        )

    st.dataframe(users, use_container_width=True, hide_index=True)

# ---------------- MAIN APPLICATION ----------------

def main():

    if "user" not in st.session_state:
        login()
        return

    user = st.session_state["user"]

    st.markdown("""
    <style>
    .stApp {background-color:#f3f6fa;}
    [data-testid="stSidebar"] {
        background-color:#102b49;
    }
    [data-testid="stSidebar"] * {
        color:white;
    }
    div[data-testid="stMetric"] {
        background:white;
        padding:15px;
        border-radius:10px;
        border:1px solid #dce4ed;
    }
    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    # 🛡️ NCS SARGODHA DIVISION
    ### SNAP CHECKING MANAGEMENT SYSTEM
    """)

    with st.sidebar:

        st.title("NCS SARGODHA")
        st.caption("Division Management Portal")

        st.write("User:", user["divisionadmin"])
        st.write("Role:", user["NCS@Sgd2026#Admin"])

        menu = st.radio(
            "MAIN MENU",
            [
                "Dashboard",
                "New Snap Checking",
                "All Checking Records",
                "User Management"
            ]
        )

        if st.button("LOGOUT"):
            log_action(user["username"], "LOGOUT")
            del st.session_state["user"]
            st.rerun()

    if menu == "Dashboard":
        dashboard(user)

    elif menu == "New Snap Checking":
        new_check(user)

    elif menu == "All Checking Records":
        all_records(user)

    elif menu == "User Management":
        user_management(user)


if __name__ == "__main__":
    main()
