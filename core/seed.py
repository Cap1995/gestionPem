from .db import load_df, execute
from .utils import read_template_df, normalize_bool_str

def seed_from_templates():
    # Professionals
    c = load_df("SELECT COUNT(*) AS c FROM professionals")
    if int(c.loc[0, "c"]) == 0:
        df = read_template_df("professionals", {"rut","name","phone","email","licencia"})
        if df is not None and not df.empty:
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

    # Schools
    c = load_df("SELECT COUNT(*) AS c FROM schools")
    if int(c.loc[0, "c"]) == 0:
        df = read_template_df("schools", {"name","comuna","address","necesita_automovil"})
        if df is not None and not df.empty:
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
