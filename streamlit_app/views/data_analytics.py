"""Compact, continuous analytics dashboard backed by existing DuckDB models."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.services.project_state import PROJECT_ROOT, database_candidates, dvc_metadata_state


PRIMARY = "#A34F78"
SECONDARY = "#B6A2C9"
PALE = "#DCC5D6"
TEXT = "#302735"
MUTED = "#827782"
SUCCESS = "#16805D"


@st.cache_data(ttl=60, show_spinner=False)
def _read_objects_cached(path: str, mtime_ns: int, size: int) -> set[str]:
    """Cache DuckDB object names until the selected database file changes."""
    del mtime_ns, size
    with duckdb.connect(path, read_only=True) as connection:
        return {str(row[0]) for row in connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
        ).fetchall()}


@st.cache_data(ttl=60, show_spinner=False)
def _query_cached(path: str, mtime_ns: int, size: int, sql: str) -> pd.DataFrame:
    """Cache a read-only analytical query by database version and SQL text."""
    del mtime_ns, size
    with duckdb.connect(path, read_only=True) as connection:
        return connection.execute(sql).df()


@st.cache_data(ttl=120, show_spinner=False)
def _dvc_metadata_cached(pointer_mtime: int, lock_mtime: int) -> dict:
    """Read only DVC metadata files; this deliberately does not execute the DVC CLI."""
    del pointer_mtime, lock_mtime
    return dvc_metadata_state()


def _database_signature(database: Path) -> tuple[str, int, int]:
    """Return the cache identity for a DuckDB file, including its latest modification."""
    resolved = database.resolve()
    stat = resolved.stat()
    return str(resolved), stat.st_mtime_ns, stat.st_size


def _query(database: Path, sql: str) -> pd.DataFrame:
    """Run or reuse a query against a real model in DuckDB without writing to it."""
    path, mtime_ns, size = _database_signature(database)
    return _query_cached(path, mtime_ns, size, sql)


def _read_objects(database: Path) -> set[str]:
    """Return cached table and view names for the selected database version."""
    path, mtime_ns, size = _database_signature(database)
    return _read_objects_cached(path, mtime_ns, size)


def _selected_database() -> Path | None:
    """Let the user choose among DuckDB files that actually exist in the project."""
    candidates = database_candidates()
    if not candidates:
        return None
    paths = [str(path.resolve()) for path in candidates]
    default = str((PROJECT_ROOT / "database" / "bike_sharing.duckdb").resolve())
    current = st.session_state.get("dataops_database")
    if current not in paths:
        current = default if default in paths else paths[0]
    selected = st.selectbox(
        "Base DuckDB",
        paths,
        index=paths.index(current),
        format_func=lambda item: Path(item).relative_to(PROJECT_ROOT).as_posix(),
        key="dataops_database",
        label_visibility="collapsed",
    )
    return Path(selected)


def _chart_frame(title: str, frame: pd.DataFrame, key: str) -> None:
    """Keep detailed rows and CSV downloads in a collapsed panel below the charts."""
    if frame.empty:
        return
    with st.expander(f"Données détaillées · {title}", expanded=False):
        st.dataframe(frame, width="stretch", hide_index=True, height=230)
        st.download_button(
            "Télécharger le CSV",
            frame.to_csv(index=False).encode("utf-8"),
            file_name=f"{key}.csv",
            mime="text/csv",
            key=f"download_{key}",
            width="content",
        )


def _chart_layout(fig: go.Figure, height: int = 280) -> go.Figure:
    """Apply one light, compact chart style to the analytics page."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 18, "r": 18, "t": 42, "b": 18},
        font={"family": "Arial, sans-serif", "color": TEXT, "size": 11},
        title={"font": {"size": 14, "color": TEXT}, "x": 0.02, "xanchor": "left"},
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        legend={"orientation": "h", "y": 1.12, "x": 1, "xanchor": "right", "font": {"size": 10}},
        hoverlabel={"bgcolor": "#FFFFFF", "font": {"color": TEXT}},
    )
    fig.update_xaxes(showgrid=False, linecolor="#EDE3E9", tickfont={"color": MUTED})
    fig.update_yaxes(gridcolor="#F1EAF0", zerolinecolor="#EDE3E9", tickfont={"color": MUTED})
    return fig


def _show_missing_model(model: str) -> None:
    """Clearly mark marts absent from the currently selected DuckDB file."""
    st.caption(f"{model} n’est pas présent dans cette base DuckDB.")


def _render_monthly(database: Path, objects: set[str]) -> None:
    """Display the monthly comparison and its modeled 2012-minus-2011 change."""
    st.markdown("**Comparaison mensuelle · 2011–2012**")
    model = "mart_monthly_rentals"
    if model not in objects:
        _show_missing_model(model)
        return
    frame = _query(database, "SELECT rental_month, rentals_2011, rentals_2012, rental_change, recorded_hours_2011, recorded_hours_2012 FROM main.mart_monthly_rentals ORDER BY rental_month")
    if frame.empty:
        st.caption("Aucune ligne disponible dans le Mart mensuel.")
        return
    figure = go.Figure()
    figure.add_bar(x=frame["rental_month"], y=frame["rentals_2011"], name="2011", marker_color=SECONDARY, hovertemplate="Mois %{x}<br>2011 · %{y:,}<extra></extra>")
    figure.add_bar(x=frame["rental_month"], y=frame["rentals_2012"], name="2012", marker_color=PRIMARY, hovertemplate="Mois %{x}<br>2012 · %{y:,}<extra></extra>")
    figure.add_scatter(x=frame["rental_month"], y=frame["rental_change"], name="Écart 2012 − 2011", mode="lines+markers", line={"color": "#827782", "width": 2, "dash": "dot"}, marker={"size": 6}, yaxis="y2", hovertemplate="Mois %{x}<br>Écart · %{y:,}<extra></extra>")
    figure.update_layout(barmode="group", yaxis={"title": "Locations enregistrées"}, yaxis2={"title": "Écart", "overlaying": "y", "side": "right", "showgrid": False}, xaxis={"title": "Mois", "dtick": 1})
    _chart_layout(figure, 330)
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    _chart_frame("locations mensuelles", frame, model)


def _render_hourly(database: Path, objects: set[str]) -> None:
    """Render the actual hourly Mart without repeating its transformation logic."""
    st.markdown("**Profil horaire**")
    model = "mart_hourly_rentals"
    if model not in objects:
        _show_missing_model(model)
        return
    frame = _query(database, "SELECT rental_hour, avg_rentals, recorded_hours FROM main.mart_hourly_rentals ORDER BY rental_hour")
    if frame.empty:
        st.caption("Aucune observation horaire disponible.")
        return
    figure = px.area(frame, x="rental_hour", y="avg_rentals", labels={"rental_hour": "Heure", "avg_rentals": "Moyenne de locations"}, markers=True)
    figure.update_traces(line={"color": PRIMARY, "width": 2.5}, fillcolor="rgba(163,79,120,.12)", marker={"size": 5, "color": PRIMARY})
    figure.update_xaxes(dtick=2, ticksuffix=" h")
    _chart_layout(figure, 270)
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    _chart_frame("profil horaire", frame, model)


def _render_weekday(database: Path, objects: set[str]) -> None:
    """Render the existing weekday average Mart using a stable French label map."""
    st.markdown("**Locations par jour de semaine**")
    model = "mart_weekday_rentals"
    if model not in objects:
        _show_missing_model(model)
        return
    frame = _query(database, "SELECT day_of_week, avg_daily_rentals, recorded_days FROM main.mart_weekday_rentals ORDER BY day_of_week")
    names = {0: "Dimanche", 1: "Lundi", 2: "Mardi", 3: "Mercredi", 4: "Jeudi", 5: "Vendredi", 6: "Samedi"}
    frame["Jour"] = frame["day_of_week"].map(names).fillna(frame["day_of_week"].astype(str))
    figure = px.bar(frame, x="Jour", y="avg_daily_rentals", labels={"avg_daily_rentals": "Moyenne quotidienne", "Jour": "Jour"}, color="avg_daily_rentals", color_continuous_scale=["#F7EAF0", PRIMARY])
    figure.update_layout(coloraxis_showscale=False)
    _chart_layout(figure, 270)
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    _chart_frame("moyenne par jour", frame[["day_of_week", "Jour", "avg_daily_rentals", "recorded_days"]], model)


def _render_seasonal(database: Path, objects: set[str]) -> None:
    """Display the peak-hour rows the seasonal Mart actually contains."""
    st.markdown("**Heure de pointe par saison**")
    model = "mart_seasonal_hourly_rentals"
    if model not in objects:
        _show_missing_model(model)
        return
    frame = _query(database, "SELECT season_code, peak_hour, avg_rentals, recorded_hours FROM main.mart_seasonal_hourly_rentals ORDER BY season_code, peak_hour")
    if frame.empty:
        st.caption("Aucune heure de pointe saisonnière disponible.")
        return
    seasons = {1: "Printemps", 2: "Été", 3: "Automne", 4: "Hiver"}
    frame["Saison"] = frame["season_code"].map(seasons).fillna(frame["season_code"].astype(str))
    figure = px.bar(frame, x="Saison", y="avg_rentals", color="peak_hour", barmode="group", labels={"avg_rentals": "Moyenne à l’heure de pointe", "peak_hour": "Heure"}, color_discrete_sequence=[PRIMARY, SECONDARY, PALE, "#8B7187"])
    _chart_layout(figure, 280)
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    st.caption("Le Mart conserve les heures de pointe, pas une heatmap saison × heure complète.")
    _chart_frame("pics saisonniers", frame, model)


def _render_weather(database: Path, objects: set[str]) -> None:
    """Compare modeled weather categories at matching hour and day type."""
    st.markdown("**Météo · heure et type de jour comparables**")
    model = "mart_weather_hourly_rentals"
    if model not in objects:
        _show_missing_model(model)
        return
    frame = _query(database, "SELECT rental_hour, day_type, avg_clear, avg_light_rain_or_snow, avg_rental_difference, clear_observations, light_rain_or_snow_observations FROM main.mart_weather_hourly_rentals ORDER BY day_type, rental_hour")
    if frame.empty:
        st.caption("Aucune paire météo comparable dans ce Mart.")
        return
    kinds = sorted(frame["day_type"].dropna().unique().tolist())
    selected = st.multiselect("Type de jour", kinds, default=kinds, key="weather_day_types", label_visibility="collapsed")
    filtered = frame[frame["day_type"].isin(selected)] if selected else frame.iloc[0:0]
    if filtered.empty:
        st.caption("Choisir au moins un type de jour.")
        return
    display = filtered.melt(id_vars=["rental_hour", "day_type"], value_vars=["avg_clear", "avg_light_rain_or_snow"], var_name="Météo", value_name="Moyenne de locations")
    display["Météo"] = display["Météo"].map({"avg_clear": "Ciel dégagé", "avg_light_rain_or_snow": "Pluie légère / neige"})
    figure = px.line(display, x="rental_hour", y="Moyenne de locations", color="Météo", facet_col="day_type", markers=True, labels={"rental_hour": "Heure", "day_type": "Type de jour"}, color_discrete_map={"Ciel dégagé": PRIMARY, "Pluie légère / neige": SECONDARY})
    figure.update_layout(hovermode="x unified")
    _chart_layout(figure, 280)
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    _chart_frame("comparaison météo", filtered, model)


def _render_daily(database: Path, objects: set[str]) -> None:
    """Show real daily trend and casual/registered composition from the daily Mart."""
    st.markdown("**Tendance quotidienne**")
    model = "mart_daily_rentals"
    if model not in objects:
        _show_missing_model(model)
        return
    frame = _query(database, "SELECT rental_date, day_of_week, day_type, daily_casual_rentals, daily_registered_rentals, daily_total_rentals, recorded_hours FROM main.mart_daily_rentals ORDER BY rental_date")
    if frame.empty:
        st.caption("Aucune observation journalière disponible.")
        return
    frame["rental_date"] = pd.to_datetime(frame["rental_date"])
    years = sorted(frame["rental_date"].dt.year.unique().tolist())
    selected_years = st.multiselect("Année", years, default=years, key="daily_years")
    filtered = frame[frame["rental_date"].dt.year.isin(selected_years)] if selected_years else frame.iloc[0:0]
    if filtered.empty:
        st.caption("Choisir au moins une année pour afficher les données.")
        return
    figure = px.line(filtered, x="rental_date", y="daily_total_rentals", color="day_type", labels={"rental_date": "Date", "daily_total_rentals": "Locations par jour", "day_type": "Type de jour"}, color_discrete_sequence=[PRIMARY, SECONDARY, PALE, "#8B7187"])
    figure.update_layout(hovermode="x unified")
    _chart_layout(figure, 280)
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    composition = filtered.melt(id_vars=["rental_date"], value_vars=["daily_casual_rentals", "daily_registered_rentals"], var_name="Type", value_name="Locations")
    composition["Type"] = composition["Type"].map({"daily_casual_rentals": "Casual", "daily_registered_rentals": "Registered"})
    area = px.area(composition, x="rental_date", y="Locations", color="Type", color_discrete_map={"Casual": SECONDARY, "Registered": PRIMARY}, labels={"rental_date": "Date", "Type": "Type de location"})
    area.update_layout(hovermode="x unified")
    _chart_layout(area, 280)
    st.plotly_chart(area, width="stretch", config={"displayModeBar": False})
    _chart_frame("tendance quotidienne", filtered, model)


def _render_maximum(database: Path, objects: set[str]) -> None:
    """Show peak observation details from the existing fact view when available."""
    st.markdown("**Pic de location horaire**")
    if "fct_bike_rentals" not in objects:
        st.caption("fct_bike_rentals n’est pas présent dans cette base.")
        return
    frame = _query(database, "SELECT rental_date, rental_hour, total_rentals, casual_rentals, registered_rentals FROM main.fct_bike_rentals WHERE total_rentals = (SELECT MAX(total_rentals) FROM main.fct_bike_rentals) ORDER BY rental_date, rental_hour")
    if frame.empty:
        st.caption("Aucune observation maximale trouvée.")
        return
    peak = frame.iloc[0]
    st.markdown(f'<div class="studio-peak"><span class="studio-peak-value">{int(peak["total_rentals"]):,}</span><span class="studio-peak-label">locations · observation la plus élevée</span><span class="studio-peak-meta">{peak["rental_date"]} · {int(peak["rental_hour"]):02d}:00</span></div>', unsafe_allow_html=True)
    _chart_frame("observation maximale", frame, "peak_hourly_observations")


def render() -> None:
    """Render one continuous analytics dashboard with lazy data details and cached SQL."""
    header, selector = st.columns([5, 2], vertical_alignment="bottom")
    with header:
        st.markdown('<div class="studio-eyebrow">Bike Sharing · Analyse</div><div class="studio-page-title">Data Analytics</div>', unsafe_allow_html=True)
    with selector:
        database = _selected_database()
    if database is None:
        st.info("Aucune base DuckDB locale n’est disponible. Lance le pipeline depuis DataOps Control Center.")
        return
    refresh_col, meta_col = st.columns([1, 5])
    if refresh_col.button("Refresh analytics", key="analytics_refresh"):
        _read_objects_cached.clear()
        _query_cached.clear()
        _dvc_metadata_cached.clear()
        st.rerun()
    try:
        objects = _read_objects(database)
        stamp = datetime.fromtimestamp(database.stat().st_mtime).astimezone().strftime("%d/%m/%Y %H:%M")
        meta_col.caption(f"Base · `{database.relative_to(PROJECT_ROOT).as_posix()}` · actualisée le {stamp} · lecture seule")
    except (duckdb.Error, OSError, ValueError) as exc:
        st.error(f"Impossible de lire la base DuckDB : {exc}")
        return

    pointer = PROJECT_ROOT / "data" / "raw" / "hour.csv.dvc"
    lockfile = PROJECT_ROOT / "dvc.lock"
    dvc = _dvc_metadata_cached(pointer.stat().st_mtime_ns if pointer.exists() else 0, lockfile.stat().st_mtime_ns if lockfile.exists() else 0)
    st.caption(f"Version DVC attendue de hour.csv · `{str(dvc.get('raw_hash') or 'Non disponible')[:12]}`")

    if "fct_bike_rentals" in objects:
        try:
            summary = _query(database, "SELECT COUNT(*) AS observations, SUM(total_rentals) AS total_rentals, SUM(casual_rentals) AS casual_rentals, SUM(registered_rentals) AS registered_rentals, AVG(total_rentals) AS avg_hourly_rentals, MIN(rental_date) AS first_date, MAX(rental_date) AS last_date FROM main.fct_bike_rentals").iloc[0]
            peak = _query(database, "SELECT rental_hour, avg_rentals FROM main.mart_hourly_rentals ORDER BY avg_rentals DESC LIMIT 1").iloc[0] if "mart_hourly_rentals" in objects else None
            kpis = st.columns(4)
            kpis[0].metric("Observations horaires", f"{int(summary['observations']):,}")
            kpis[1].metric("Locations totales", f"{int(summary['total_rentals']):,}")
            kpis[2].metric("Moyenne / heure", f"{float(summary['avg_hourly_rentals']):.1f}")
            kpis[3].metric("Heure de pointe", f"{int(peak['rental_hour']):02d}:00" if peak is not None else "Non disponible")
            st.caption(f"Période · {summary['first_date']} → {summary['last_date']} · Casual {int(summary['casual_rentals']):,} · Registered {int(summary['registered_rentals']):,}")
        except (duckdb.Error, KeyError, ValueError, TypeError) as exc:
            st.warning(f"KPI analytiques indisponibles pour cette base : {exc}")
    else:
        st.info("La vue fct_bike_rentals n’existe pas dans cette base; les KPI globaux sont indisponibles.")

    with st.container(border=True):
        _render_monthly(database, objects)

    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(border=True):
            _render_hourly(database, objects)
    with right:
        with st.container(border=True):
            _render_weekday(database, objects)

    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(border=True):
            _render_seasonal(database, objects)
    with right:
        with st.container(border=True):
            _render_weather(database, objects)

    left, right = st.columns([1.5, 1], gap="medium")
    with left:
        with st.container(border=True):
            _render_daily(database, objects)
    with right:
        with st.container(border=True):
            _render_maximum(database, objects)
