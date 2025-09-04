import pandas as pd
import streamlit as st

from core.db import load_df, execute
from core.seed import seed_from_templates
from core.utils import normalize_bool_str

def render():
    st.header("Catálogos")

    # Profesionales
    st.subheader("Profesionales")
    with st.expander("Agregar profesional"):
        col1, col2 = st.columns(2)
        with col1:
            rut = st.text_input("RUT")
            name = st.text_input("Nombre", key="p_name")
        with col2:
            phone = st.text_input("Teléfono")
            email = st.text_input("Email")
        licencia = st.selectbox("¿Tiene licencia de conducir?", ["Sí", "No"], index=1)

        if st.button("Guardar profesional"):
            if not name.strip():
                st.error("El nombre es obligatorio.")
            else:
                try:
                    execute(
                        "INSERT INTO professionals(rut,name,phone,email,licencia) VALUES(?,?,?,?,?)",
                        (rut or None, name.strip(), phone or None, email or None, licencia),
                    )
                    st.success("Profesional guardado.")
                except Exception as e:
                    st.error(f"Error: {e}")

    st.dataframe(
        load_df("SELECT id, rut, name, phone, email, COALESCE(licencia,'No') AS licencia FROM professionals ORDER BY name"),
        use_container_width=True
    )

    # Colegios
    st.subheader("Colegios")
    with st.expander("Agregar colegio"):
        name = st.text_input("Nombre del colegio", key="s_name")
        col1, col2 = st.columns(2)
        with col1:
            comuna = st.text_input("Comuna")
        with col2:
            address = st.text_input("Dirección")
        necesita_automovil = st.selectbox("¿Requiere automóvil para llegar?", ["Sí", "No"], index=1)

        if st.button("Guardar colegio"):
            if not name.strip():
                st.error("El nombre es obligatorio.")
            else:
                execute(
                    "INSERT INTO schools(name,comuna,address,necesita_automovil) VALUES(?,?,?,?)",
                    (name.strip(), comuna or None, address or None, necesita_automovil),
                )
                st.success("Colegio guardado.")

    st.dataframe(
        load_df("SELECT id, name, comuna, address, COALESCE(necesita_automovil,'No') AS necesita_automovil FROM schools ORDER BY name"),
        use_container_width=True
    )

    # Carga masiva
    st.subheader("Carga masiva desde Excel/CSV")
    st.caption(
        "Columnas esperadas:\n"
        "- professionals: rut, name, phone, email, licencia\n"
        "- schools: name, comuna, address, necesita_automovil"
    )
    file = st.file_uploader("Sube archivo", type=["xlsx", "xls", "csv"])
    kind = st.selectbox("¿A qué catálogo cargarás?", ["professionals", "schools"])

    if st.button("Importar", disabled=(file is None)):
        try:
            if file.name.endswith(".csv"):
                df = pd.read_csv(file)
            else:
                df = pd.read_excel(file)
            df.columns = [c.strip().lower() for c in df.columns]

            if kind == "professionals":
                needed = {"rut", "name", "phone", "email", "licencia"}
                if not needed.issubset(df.columns):
                    st.error(f"Faltan columnas: {needed - set(df.columns)}")
                else:
                    for _, r in df.iterrows():
                        execute(
                            """
                            INSERT INTO professionals(rut,name,phone,email,licencia)
                            VALUES(?,?,?,?,?)
                            ON CONFLICT(rut) DO UPDATE SET
                                name=excluded.name,
                                phone=excluded.phone,
                                email=excluded.email,
                                licencia=excluded.licencia
                            """,
                            (
                                str(r.get("rut") or "").strip(),
                                str(r.get("name") or "").strip(),
                                str(r.get("phone") or "").strip(),
                                str(r.get("email") or "").strip(),
                                normalize_bool_str(r.get("licencia")),
                            ),
                        )
                    st.success("Importación de profesionales completada.")
            else:
                needed = {"name", "comuna", "address", "necesita_automovil"}
                if not needed.issubset(df.columns):
                    st.error(f"Faltan columnas: {needed - set(df.columns)}")
                else:
                    for _, r in df.iterrows():
                        execute(
                            "INSERT INTO schools(name,comuna,address,necesita_automovil) VALUES(?,?,?,?)",
                            (
                                str(r.get("name") or "").strip(),
                                str(r.get("comuna") or "").strip(),
                                str(r.get("address") or "").strip(),
                                normalize_bool_str(r.get("necesita_automovil")),
                            ),
                        )
                    st.success("Importación de colegios completada.")
        except Exception as e:
            st.error(f"Error al procesar archivo: {e}")

    st.divider()
    st.subheader("Cargar desde plantillas (carpeta templates)")
    st.caption("Inserta professionals.* y schools.* si las tablas están vacías.")
    if st.button("Cargar plantillas ahora"):
        seed_from_templates()
        st.experimental_rerun()
