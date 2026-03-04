import os
import duckdb
import streamlit as st


@st.cache_resource
def get_connection():
    token = st.secrets.get("MOTHERDUCK_TOKEN") or os.environ.get("MOTHERDUCK_TOKEN")
    if not token:
        st.error("MOTHERDUCK_TOKEN not set.")
        st.stop()
    return duckdb.connect(f"md:liveable?motherduck_token={token}", read_only=True)


def run_query(query: str, params: list = None):
    con = get_connection()
    if params:
        return con.execute(query, params).df()
    return con.execute(query).df()


def load_sql(path: str) -> str:
    with open(path, "r") as f:
        return f.read()