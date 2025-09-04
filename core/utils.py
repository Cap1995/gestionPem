# core/utils.py
from pathlib import Path
from datetime import date, datetime, timedelta
from typing import List, Optional, Dict, Tuple

import pandas as pd
import streamlit as st

from .db import load_df, execute

# ---------- Rutas ----------
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

# ---------- Utilidades varias ----------
def normalize_bool_str(x) -> Optional[str]:
    if x is None:
        return None
    s = str(x).strip().lower()
    if s in {"si", "sí", "s", "y", "yes", "true", "1"}:
        return "Sí"
    if s in {"no", "n", "false", "0"}:
        return "No"
    return str(x)

def week_bounds(any_date) -> tuple[date, date]:
    """Devuelve (lunes, domingo) para la fecha dada (date o datetime.date)."""
    if isinstance(any_date, list):
        any_date = any_date[0]
    if not isinstance(any_date, date):
        any_date = any_date.date()
    monday = any_date - timedelta(days=any_date.weekday())
    sunday = monday + timedelta(days=6)
    return monday, sunday

def read_template_df(base_name: str, required_cols: set) -> Optional[pd.DataFrame]:
    """Lee /templates/base_name.(csv|xlsx) y valida columnas (normaliza a minúsculas)."""
    csv_path  = TEMPLATES_DIR / f"{base_name}.csv"
    xlsx_path = TEMPLATES_DIR / f"{base_name}.xlsx"

    if csv_path.exists():
        df = pd.read_csv(csv_path)
    elif xlsx_path.exists():
        df = pd.read_excel(xlsx_path)
    else:
        return None

    df.columns = [c.strip().lower() for c in df.columns]
    faltantes = required_cols - set(df.columns)
    if faltantes:
        st.warning(f"Plantilla {base_name} sin columnas requeridas: {faltantes}. Columnas: {list(df.columns)}")
        return None
    return df

def build_ics(events: List[Dict], calendar_name: str = "PEM Planner") -> str:
    """
    Crea texto ICS simple. events: dicts con keys:
    uid, start(pd.Timestamp/datetime), end, summary, description, location
    """
    def fmt(dt) -> str:
        if isinstance(dt, pd.Timestamp):
            return dt.strftime("%Y%m%dT%H%M%S")
        if isinstance(dt, datetime):
            return dt.strftime("%Y%m%dT%H%M%S")
        return pd.to_datetime(dt).strftime("%Y%m%dT%H%M%S")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//PEM Planner//ES",
        f"X-WR-CALNAME:{calendar_name}",
    ]
    for ev in events:
        uid = ev.get("uid") or f"{ev.get('summary','evt')}-{fmt(ev['start'])}"
        summary = (ev.get("summary") or "").replace("\n", " ")
        description = (ev.get("description") or "").replace("\n", "\\n")
        location = (ev.get("location") or "").replace("\n", " ")
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTART:{fmt(ev['start'])}",
            f"DTEND:{fmt(ev['end'])}",
            f"SUMMARY:{summary}",
            f"DESCRIPTION:{description}",
            f"LOCATION:{location}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\n".join(lines)

# ---------- Miembros (muchos-a-muchos) ----------
def get_assignment_members(assignment_id: int) -> pd.DataFrame:
    """Devuelve los profesionales asociados a una actividad."""
    q = """
    SELECT p.id, p.name
    FROM assignment_staff m
    JOIN professionals p ON p.id = m.professional_id
    WHERE m.assignment_id = ?
    ORDER BY p.name
    """
    return load_df(q, (assignment_id,))

def set_assignment_members(assignment_id: int, professional_ids: List[int]) -> None:
    """Setea la lista de profesionales de una actividad (borra y re-inserta)."""
    execute("DELETE FROM assignment_staff WHERE assignment_id = ?", (assignment_id,))
    for pid in professional_ids:
        execute(
            "INSERT OR IGNORE INTO assignment_staff(assignment_id, professional_id) VALUES(?, ?)",
            (assignment_id, int(pid)),
        )

# ---------- Choques considerando todos los miembros ----------
def check_conflicts_block(
    start_dt: datetime,
    end_dt: datetime,
    professional_ids: List[int],
    exclude_assignment_id: Optional[int] = None
) -> List[int]:
    """
    Revisa solapamientos entre [start_dt, end_dt) y cualquier otra actividad
    en la que participen los profesionales dados (como principal o miembro).
    """
    if not professional_ids:
        return []

    q = """
    SELECT a.id, a.start_dt, a.end_dt,
           a.professional_id AS principal_id,
           m.professional_id AS member_id
    FROM assignments a
    LEFT JOIN assignment_staff m ON m.assignment_id = a.id
    """
    df = load_df(q)
    if df.empty:
        return []

    df["start_dt"] = pd.to_datetime(df["start_dt"])
    df["end_dt"]   = pd.to_datetime(df["end_dt"])

    target_set = set(int(x) for x in professional_ids)
    conflicts = []

    for _, row in df.iterrows():
        if exclude_assignment_id is not None and int(row["id"]) == int(exclude_assignment_id):
            continue

        participants = {int(row["principal_id"])}
        if pd.notnull(row["member_id"]):
            participants.add(int(row["member_id"]))

        if row["start_dt"] < end_dt and row["end_dt"] > start_dt:
            if target_set & participants:
                conflicts.append(int(row["id"]))

    return sorted(set(conflicts))
