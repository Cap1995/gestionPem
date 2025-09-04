# pages/calendar.py
from io import BytesIO
import pandas as pd
import plotly.express as px
import streamlit as st

from core.db import load_df, execute
from core.utils import week_bounds, normalize_bool_str, build_ics


def render():
    st.header("Calendario (semana/mes)")

    # --- Dataset base: responsable + lista de todos los profesionales
    df = load_df("""
        WITH members AS (
          SELECT
            a.id AS assignment_id,
            REPLACE(GROUP_CONCAT(DISTINCT p2.name), ',', ', ') AS profesionales
          FROM assignments a
          LEFT JOIN assignment_staff m ON m.assignment_id = a.id
          LEFT JOIN professionals p2 ON p2.id = m.professional_id
          GROUP BY a.id
        )
        SELECT
          a.id, a.start_dt, a.end_dt,
          p.name AS profesional,                                  -- responsable
          COALESCE(mem.profesionales, p.name) AS profesionales,   -- todos los que van
          p.licencia,
          s.name AS colegio, s.necesita_automovil, a.notes
        FROM assignments a
        JOIN professionals p ON p.id = a.professional_id
        JOIN schools s ON s.id = a.school_id
        LEFT JOIN members mem ON mem.assignment_id = a.id
    """)
    if df.empty:
        st.info("Aún no hay actividades.")
        return

    df["start_dt"] = pd.to_datetime(df["start_dt"])
    df["end_dt"]   = pd.to_datetime(df["end_dt"])
    df["dur_min"]  = (df["end_dt"] - df["start_dt"]).dt.total_seconds() / 60

    # --- Barra de filtros
    with st.container():
        c1, c2, c3, c4 = st.columns([1.2, 1.4, 1.4, 1.2])
        with c1:
            base_date = df["start_dt"].min().date()
            pick = st.date_input("Semana", value=base_date, help="Elige un día y mostramos su semana (Lun–Dom)")
        monday, sunday = week_bounds(pick)
        with c2:
            all_pros = load_df("SELECT name FROM professionals ORDER BY name")["name"].tolist()
            profs = st.multiselect(
                "Profesionales",
                all_pros,
                help="Filtra por uno o más profesionales (responsables o miembros)"
            )
        with c3:
            schools = st.multiselect(
                "Colegios",
                sorted(df["colegio"].unique().tolist()),
                help="Filtra por uno o más colegios"
            )
        with c4:
            color_by = st.radio("Colorear por", ["Colegio", "Responsable"], horizontal=True)

    # --- Filtrado por semana + selects
    mask_week = (df["start_dt"].dt.date >= monday) & (df["start_dt"].dt.date <= sunday)
    dfw = df.loc[mask_week].copy()

    if profs:
        def include_row(s: str) -> bool:
            names = [x.strip() for x in (s or "").split(",")]
            return any(p in names for p in profs)
        dfw = dfw[dfw["profesionales"].apply(include_row)]

    if schools:
        dfw = dfw[dfw["colegio"].isin(schools)]

    st.caption(f"Mostrando del **{monday}** al **{sunday}** · {len(dfw)} actividades")

    # --- Resumen
    with st.expander("Resumen de la semana", expanded=False):
        c1, c2, c3 = st.columns(3)
        with c1: st.metric("Actividades", len(dfw))
        with c2: st.metric("Responsables únicos", dfw["profesional"].nunique())
        with c3: st.metric("Colegios únicos", dfw["colegio"].nunique())

    # --- Timeline
    if dfw.empty:
        st.warning("No hay actividades que cumplan los filtros.")
    else:
        color_col = "colegio" if color_by == "Colegio" else "profesional"
        categories = sorted(dfw[color_col].unique().tolist())
        color_discrete_map = {cat: px.colors.qualitative.Plotly[i % 10] for i, cat in enumerate(categories)}

        fig = px.timeline(
            dfw.sort_values(["profesional", "start_dt"]),
            x_start="start_dt", x_end="end_dt",
            y="profesional",   # eje por responsable (limpio)
            color=color_col,
            color_discrete_map=color_discrete_map,
            hover_data={
                "id": True,
                "colegio": True,
                "profesional": True,
                "profesionales": True,  # todos los asistentes
                "licencia": True,
                "necesita_automovil": True,
                "notes": True,
                "start_dt": True,
                "end_dt": True
            },
            title=None
        )
        fig.update_yaxes(autorange="reversed")
        fig.update_layout(
            margin=dict(l=10, r=10, t=10, b=10),
            hoverlabel_bgcolor="white",
            xaxis_title=None, yaxis_title=None
        )
        # línea "hoy" si cae dentro de la semana
        today = pd.Timestamp.today()
        if monday <= today.date() <= sunday:
            fig.add_vline(x=today, line_dash="dot", line_width=2, line_color="black")

        st.plotly_chart(fig, use_container_width=True)

    # --- Choques (por responsable)
    st.subheader("Choques (solapamientos) en la semana")
    overlaps = []
    for prof in dfw["profesional"].unique():
        dpf = dfw[dfw["profesional"] == prof].sort_values("start_dt").reset_index(drop=True)
        for i in range(len(dpf)):
            for j in range(i + 1, len(dpf)):
                if dpf.loc[i, "start_dt"] < dpf.loc[j, "end_dt"] and dpf.loc[i, "end_dt"] > dpf.loc[j, "start_dt"]:
                    overlaps.append({
                        "profesional": prof,
                        "A_id": int(dpf.loc[i, "id"]),
                        "B_id": int(dpf.loc[j, "id"]),
                        "A_inicio": dpf.loc[i, "start_dt"],
                        "A_termino": dpf.loc[i, "end_dt"],
                        "B_inicio": dpf.loc[j, "start_dt"],
                        "B_termino": dpf.loc[j, "end_dt"],
                    })
    if overlaps:
        st.error("Se encontraron choques:")
        st.dataframe(pd.DataFrame(overlaps), use_container_width=True)
    else:
        st.success("No hay choques en la semana filtrada.")

    # --- Detalle
    st.subheader("Detalle de actividades")
    if not dfw.empty:
        dfv = dfw.copy()
        dfv["inicio"]  = dfv["start_dt"].dt.strftime("%Y-%m-%d %H:%M")
        dfv["término"] = dfv["end_dt"].dt.strftime("%Y-%m-%d %H:%M")
        dfv["req.auto"] = dfv["necesita_automovil"].apply(normalize_bool_str)
        dfv = dfv[["id","colegio","profesional","profesionales","inicio","término","licencia","req.auto","notes"]]
        st.dataframe(dfv, use_container_width=True)

    # --- Exportar
    st.subheader("Exportar")
    colx, coli = st.columns([1,1])
    with colx:
        if not dfw.empty:
            export = dfw.copy()
            export["inicio"] = export["start_dt"].dt.strftime("%Y-%m-%d %H:%M")
            export["termino"] = export["end_dt"].dt.strftime("%Y-%m-%d %H:%M")
            export = export[[
                "id", "inicio", "termino", "profesional", "profesionales", "licencia",
                "colegio", "necesita_automovil", "notes"
            ]]
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                export.to_excel(writer, index=False, sheet_name="Agenda semanal")
            buf.seek(0)
            st.download_button(
                "⬇️ Excel (semana)",
                data=buf,
                file_name=f"agenda_{monday}_a_{sunday}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
    with coli:
        if not dfw.empty:
            events = []
            for _, r in dfw.iterrows():
                events.append({
                    "uid": str(r["id"]),
                    "start": r["start_dt"],
                    "end": r["end_dt"],
                    "summary": f'{r["colegio"]} · {r["profesional"]}',
                    "description": (r.get("notes") or f'Asisten: {r.get("profesionales","")}'),
                    "location": r["colegio"],
                })
            ics_text = build_ics(events, calendar_name=f"Agenda PEM {monday} a {sunday}")
            st.download_button(
                "📅 iCal (.ics)",
                data=ics_text.encode("utf-8"),
                file_name=f"agenda_{monday}_a_{sunday}.ics",
                mime="text/calendar"
            )

    # --- Eliminar actividades (cancelaciones)
    st.subheader("Administrar actividades")
    if not dfw.empty:
        def _opt_label(x: int) -> str:
            row = dfw.set_index("id").loc[x]
            start_str = pd.to_datetime(row["start_dt"]).strftime("%Y-%m-%d %H:%M")
            return f'ID {x} · {row["colegio"]} · {row["profesional"]} · {start_str}'

        sel_id = st.selectbox(
            "Selecciona una actividad",
            options=dfw["id"].tolist(),
            format_func=_opt_label,
            key="cal_admin_sel",
        )

        col_a, col_b = st.columns([1, 3])
        with col_a:
            confirm = st.checkbox("Confirmar eliminación", key="cal_del_confirm")

        if st.button("🗑️ Eliminar actividad seleccionada", disabled=not confirm, key="cal_delete_btn"):
            execute("DELETE FROM assignments WHERE id=?", (int(sel_id),))
            st.success(f"Actividad ID {sel_id} eliminada.")
            st.rerun()
