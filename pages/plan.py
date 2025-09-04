# pages/plan.py
from datetime import datetime, date, time
import pandas as pd
import streamlit as st

from core.db import load_df, execute
from core.utils import (
    check_conflicts_block,
    set_assignment_members,
    get_assignment_members,
    normalize_bool_str,
)

def render():
    st.header("Planificar / Editar actividades")

    # Catálogos
    df_p = load_df("SELECT id, name, COALESCE(licencia,'No') AS licencia FROM professionals ORDER BY name")
    df_s = load_df("SELECT id, name, COALESCE(necesita_automovil,'No') AS necesita_automovil FROM schools ORDER BY name")
    if df_p.empty or df_s.empty:
        st.warning("Primero carga **Profesionales** y **Colegios** en Catálogos.")
        return

    # Normalizamos IDs a int nativos (evita numpy.int64 en widgets)
    pros_options_new = [int(x) for x in df_p["id"].tolist()]
    school_options_new = [int(x) for x in df_s["id"].tolist()]

    # ========= Crear nueva =========
    st.subheader("Nueva actividad")
    col1, col2 = st.columns(2)
    with col1:
        d = st.date_input("Fecha", value=date.today(), key="new_date")
        start_t = st.time_input("Inicio", value=time(9, 0), key="new_start")
    with col2:
        end_t = st.time_input("Término", value=time(10, 30), key="new_end")
        notes = st.text_input("Notas (opcional)", key="new_notes")

    # multi-select de profesionales (al menos 1)
    pro_ids = st.multiselect(
        "Profesionales (selecciona 1 o más; el primero será responsable)",
        options=pros_options_new,
        format_func=lambda x: df_p.set_index("id").loc[x, "name"],
        key="new_pros",
    )
    school_id = st.selectbox(
        "Colegio",
        options=school_options_new,
        format_func=lambda x: df_s.set_index("id").loc[x, "name"],
        key="new_school",
    )

    start_dt = datetime.combine(d, start_t)
    end_dt = datetime.combine(d, end_t)

    # Validaciones previas
    if end_dt <= start_dt:
        st.error("La hora de término debe ser posterior al inicio.")
        return
    if not pro_ids:
        st.error("Selecciona al menos un profesional.")
        return

    # Reglas de licencia vs necesita auto
    necesita_auto = df_s.set_index("id").loc[int(school_id), "necesita_automovil"]
    pros_lic = df_p[df_p["id"].isin([int(x) for x in pro_ids])][["id", "licencia", "name"]]
    if necesita_auto == "Sí" and all(pros_lic["licencia"] == "No"):
        st.warning("🚗 El colegio requiere automóvil y **ningún** profesional seleccionado tiene licencia registrada.")

    # Choques para cualquiera de los seleccionados
    conflicts = check_conflicts_block(start_dt, end_dt, [int(x) for x in pro_ids])
    if conflicts:
        st.error(f"⚠️ Choque con actividad(es) ID {conflicts}")

    if st.button("Guardar actividad"):
        if conflicts:
            st.warning("No se guardó porque existen choques. Ajusta horario o profesionales.")
        else:
            main_prof = int(pro_ids[0])
            aid = execute(
                "INSERT INTO assignments(start_dt,end_dt,professional_id,school_id,notes) VALUES(?,?,?,?,?)",
                (start_dt.isoformat(), end_dt.isoformat(), main_prof, int(school_id), notes or None),
            )
            # miembros: incluye a todos (también al principal)
            set_assignment_members(aid, [int(x) for x in pro_ids])
            st.success(f"Actividad guardada (ID {aid}).")
            # st.rerun()  # descomenta si quieres refrescar al guardar

    st.divider()

    # ========= Editar existente =========
    st.subheader("Editar / eliminar actividad")
    df = load_df("""
        SELECT a.id, a.start_dt, a.end_dt,
               a.professional_id AS principal_id,
               p.name AS principal, p.licencia,
               s.id AS school_id, s.name AS colegio, s.necesita_automovil,
               a.notes
        FROM assignments a
        JOIN professionals p ON p.id = a.professional_id
        JOIN schools s ON s.id = a.school_id
        ORDER BY a.start_dt DESC
    """)
    if df.empty:
        st.info("No hay actividades para editar aún.")
        return

    # Opciones como int puros
    sel_options = [int(x) for x in df["id"].tolist()]
    sel_id = st.selectbox("Selecciona actividad (ID)", options=sel_options)
    row = df.set_index("id").loc[int(sel_id)]

    # leer miembros actuales (int puros)
    memb_df = get_assignment_members(int(sel_id))
    current_members = memb_df["id"].tolist() if not memb_df.empty else [int(row["principal_id"])]
    current_members = [int(x) for x in current_members]

    # Normalizamos también opciones para edición
    pros_options = [int(x) for x in df_p["id"].tolist()]
    school_options = [int(x) for x in df_s["id"].tolist()]
    current_school = int(row["school_id"])

    # formulario de edición
    col1, col2 = st.columns(2)
    with col1:
        d2 = st.date_input("Fecha", value=pd.to_datetime(row["start_dt"]).date(), key="edit_date")
        start_t2 = st.time_input("Inicio", value=pd.to_datetime(row["start_dt"]).time(), key="edit_start")
    with col2:
        end_t2 = st.time_input("Término", value=pd.to_datetime(row["end_dt"]).time(), key="edit_end")
        notes2 = st.text_input("Notas", value=row.get("notes") or "", key="edit_notes")

    # profesionales (multiselect)
    pro_ids2 = st.multiselect(
        "Profesionales (primero = responsable)",
        options=pros_options,
        default=current_members,
        format_func=lambda x: df_p.set_index("id").loc[x, "name"],
        key="edit_pros",
    )

    # colegio (selectbox) — calcula el índice (int puro)
    try:
        default_idx = school_options.index(current_school)
    except ValueError:
        default_idx = 0

    school_id2 = st.selectbox(
        "Colegio",
        options=school_options,
        index=int(default_idx),
        format_func=lambda x: df_s.set_index("id").loc[x, "name"],
        key="edit_school",
    )

    start_dt2 = datetime.combine(d2, start_t2)
    end_dt2 = datetime.combine(d2, end_t2)

    if end_dt2 <= start_dt2:
        st.error("La hora de término debe ser posterior al inicio.")
        return

    if not pro_ids2:
        st.error("Selecciona al menos un profesional para editar.")
        return

    # Validación licencia
    necesita_auto2 = df_s.set_index("id").loc[int(school_id2), "necesita_automovil"]
    pros_lic2 = df_p[df_p["id"].isin([int(x) for x in pro_ids2])][["id", "licencia", "name"]]
    if necesita_auto2 == "Sí" and all(pros_lic2["licencia"] == "No"):
        st.warning("🚗 El colegio requiere automóvil y **ningún** profesional seleccionado tiene licencia registrada.")

    # Choques (excluyendo esta misma actividad)
    conflicts2 = check_conflicts_block(
        start_dt2, end_dt2, [int(x) for x in pro_ids2], exclude_assignment_id=int(sel_id)
    )
    if conflicts2:
        st.error(f"⚠️ Choque con actividad(es) ID {conflicts2}")

    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("💾 Guardar cambios"):
            if conflicts2:
                st.warning("No se guardó porque existen choques.")
            else:
                main_prof2 = int(pro_ids2[0])
                execute(
                    "UPDATE assignments SET start_dt=?, end_dt=?, professional_id=?, school_id=?, notes=? WHERE id=?",
                    (start_dt2.isoformat(), end_dt2.isoformat(), main_prof2, int(school_id2), notes2 or None, int(sel_id)),
                )
                set_assignment_members(int(sel_id), [int(x) for x in pro_ids2])
                st.success("Actividad actualizada.")
                # st.rerun()  # descomenta si quieres refrescar al guardar
    with c2:
        if st.button("🗑️ Eliminar actividad"):
            execute("DELETE FROM assignments WHERE id=?", (int(sel_id),))
            st.success("Actividad eliminada.")
            st.rerun()
