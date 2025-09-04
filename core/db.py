from pathlib import Path
import sqlite3
import pandas as pd

DB_PATH = Path(__file__).resolve().parent.parent / "pem.db"

def get_conn():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def execute(query, params=()):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(query, params)
    conn.commit()
    return cur.lastrowid

def load_df(query, params=()):
    conn = get_conn()
    return pd.read_sql_query(query, conn, params=params)

def ensure_column(table: str, column: str, decl: str):
    info = load_df(f"PRAGMA table_info({table})")
    if column not in info["name"].values:
        execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")

def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS professionals(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rut TEXT UNIQUE,
            name TEXT NOT NULL,
            phone TEXT,
            email TEXT,
            licencia TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS schools(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            comuna TEXT,
            address TEXT,
            necesita_automovil TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS assignments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_dt TEXT NOT NULL,
            end_dt TEXT NOT NULL,
            professional_id INTEGER NOT NULL,
            school_id INTEGER NOT NULL,
            notes TEXT,
            FOREIGN KEY (professional_id) REFERENCES professionals(id) ON DELETE CASCADE,
            FOREIGN KEY (school_id) REFERENCES schools(id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS assignment_staff(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignment_id INTEGER NOT NULL,
            professional_id INTEGER NOT NULL,
            UNIQUE(assignment_id, professional_id),
            FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE,
            FOREIGN KEY (professional_id) REFERENCES professionals(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
