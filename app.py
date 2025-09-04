import streamlit as st

from core.db import init_db
from core.seed import seed_from_templates
from pages import home, catalogs, plan, calendar

st.set_page_config(page_title="PEM Planner", layout="wide")
init_db()
seed_from_templates()

st.markdown("""
<style>
div[data-baseweb="tab-list"] {
  justify-content: center;
  gap: 8px;
  border-bottom: 1px solid #e5e7eb;
  margin-bottom: 1rem;
}
button[role="tab"] {
  border-radius: 10px 10px 0 0;
  padding: 8px 16px !important;
  font-weight: 600 !important;
}
</style>
""", unsafe_allow_html=True)

tabs = st.tabs(["Inicio", "Catálogos", "Planificar", "Calendario"])
with tabs[0]:
    home.render()
with tabs[1]:
    catalogs.render()
with tabs[2]:
    plan.render()
with tabs[3]:
    calendar.render()
