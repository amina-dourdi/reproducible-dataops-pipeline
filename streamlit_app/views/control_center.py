"""DataOps Control Center: real project state, execution, quality, versions, and rollback lab."""

from __future__ import annotations

import json
import os
from datetime import datetime
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from streamlit_app.services.execution import read_history, run_pipeline
from streamlit_app.services.project_state import (
    PROJECT_ROOT,
    database_candidates,
    dbt_state,
    dataset_quality,
    dvc_metadata_state,
    dvc_state,
    duckdb_state,
    github_state,
    git_state,
)
from streamlit_app.services.reports import execution_report, lab_report
from streamlit_app.services.rollback_lab import (
    cleanup_lab,
    inject_data_error,
    inject_sql_error,
    prepare_lab,
    rollback_lab,
    run_lab_pipeline,
)


@st.cache_data(ttl=20, show_spinner=False)
def _cached_git_state() -> dict:
    return git_state()


@st.cache_data(ttl=30, show_spinner=False)
def _cached_dvc_metadata(pointer_mtime: int, lock_mtime: int) -> dict:
    del pointer_mtime, lock_mtime
    return dvc_metadata_state()


def _fast_dvc_metadata() -> dict:
    """Key the cached DVC metadata by the current pointer and lock file timestamps."""
    pointer = PROJECT_ROOT / "data" / "raw" / "hour.csv.dvc"
    lockfile = PROJECT_ROOT / "dvc.lock"
    return _cached_dvc_metadata(pointer.stat().st_mtime_ns if pointer.exists() else 0, lockfile.stat().st_mtime_ns if lockfile.exists() else 0)


@st.cache_data(ttl=20, show_spinner=False)
def _cached_dvc_check(check_remote: bool = False) -> dict:
    return dvc_state(check_remote=check_remote)


@st.cache_data(ttl=45, show_spinner=False)
def _cached_dbt_state(manifest_mtime: int, results_mtime: int) -> dict:
    del manifest_mtime, results_mtime
    return dbt_state()


@st.cache_data(ttl=30, show_spinner=False)
def _cached_quality(path: str, mtime_ns: int, size: int) -> dict:
    del path, mtime_ns, size
    return dataset_quality()


@st.cache_data(ttl=30, show_spinner=False)
def _cached_duckdb_state(path: str, mtime_ns: int, size: int) -> dict:
    del mtime_ns, size
    return duckdb_state(Path(path), include_row_counts=False)


@st.cache_data(ttl=120, show_spinner=False)
def _cached_github_state() -> dict:
    return github_state()


def _clear_dashboard_cache() -> None:
    """Drop cached project snapshots after a pipeline run or explicit refresh."""
    for cached in (_cached_git_state, _cached_dvc_metadata, _cached_dvc_check, _cached_dbt_state, _cached_quality, _cached_duckdb_state, _cached_github_state):
        cached.clear()


def _display_time(value) -> str:
    if not value:
        return "Non disponible"
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return stamp.astimezone().strftime("%d/%m/%Y %H:%M:%S %Z")
    except ValueError:
        return str(value)


def _db_choice() -> Path:
    candidates = database_candidates()
    if not candidates:
        default = PROJECT_ROOT / "database" / "bike_sharing.duckdb"
        default.parent.mkdir(parents=True, exist_ok=True)
        return default
    labels = {str(path): path.relative_to(PROJECT_ROOT).as_posix() for path in candidates}
    preferred = str((PROJECT_ROOT / "database" / "bike_sharing.duckdb").resolve())
    current = st.session_state.get("dataops_database")
    if current not in labels:
        current = preferred if preferred in labels else str(candidates[0])
    selected = st.selectbox(
        "Base DuckDB inspectée",
        options=[str(path) for path in candidates],
        index=[str(path) for path in candidates].index(current),
        format_func=lambda item: labels[item],
        key="dataops_database",
        help="Choisis une base existante. Run Pipeline écrit dans la base sélectionnée.",
    )
    return Path(selected)


def _run_with_progress(label: str, function, *args):
    lines: list[str] = []
    progress = st.progress(0, text=label)
    log_area = st.empty()
    with st.status(label, expanded=True) as panel:
        def consume(line: str) -> None:
            lines.append(line)
            step = None
            for index in range(1, 5):
                if f"STEP {index}/4" in line or f"ÉTAPE {index}/4" in line:
                    step = index
                    break
            if step:
                progress.progress(step * 20, text=f"Pipeline — étape {step}/4")
                panel.update(label=f"Pipeline — étape {step}/4", state="running")
            elif len(lines) % 4 == 0:
                progress.progress(min(90, max(5, len(lines) // 4)), text="Exécution réelle — détails dans les logs")
            log_area.code("\n".join(lines[-45:]), language="text")

        try:
            result = function(*args, on_line=consume)
            record = result.get("record") if isinstance(result, dict) else None
            if record:
                success = record.get("status") == "success"
            else:
                outcome = result.get("status") if isinstance(result, dict) else None
                success = outcome not in {"rollback_failed", "recovery_mismatch"}
            panel.update(label="Opération terminée" if success else "Opération terminée avec échec", state="complete" if success else "error")
            progress.progress(100 if success else min(95, len(lines)), text="Terminé" if success else "Échec — consulte les logs")
            return result
        except Exception as exc:
            panel.update(label=f"Échec : {exc}", state="error")
            st.error(str(exc))
            return None


def _show_metric_row(database: Path, dvc: dict, dbt: dict, history: list[dict], ci: dict, quality: dict) -> dict:
    db = duckdb_state(database)
    latest_local = next((item for item in history if item.get("kind") == "pipeline"), None)
    test_results = dbt.get("tests", [])
    dbt_pass = sum(row.get("status") in {"pass", "passed"} for row in test_results)
    dbt_fail = sum(row.get("status") in {"fail", "error", "runtime error"} for row in test_results)
    stable = ci.get("latest_success") if ci.get("available") else None
    status_label = latest_local.get("status", "Non exécuté dans DataOps Studio") if latest_local else "Non exécuté dans DataOps Studio"
    cols = st.columns(4)
    cols[0].metric("Dernière exécution Studio", status_label)
    cols[1].metric("Tests dbt — dernier artefact", f"{dbt_pass} réussis / {dbt_fail} échoués" if dbt.get("results_available") else "Non exécuté")
    cols[2].metric("Lignes brutes", f"{quality['rows']:,}" if quality.get("available") else "Non disponible")
    cols[3].metric("Branche / commit", f"{(git_state().get('branch') or 'Non disponible')} · {(git_state().get('commit') or {}).get('sha', '')[:7]}")
    cols2 = st.columns(4)
    cols2[0].metric("Version stable validée", stable.get("sha", "")[:7] if stable else "Non disponible")
    local_text = dvc.get("local_status", {}).get("stdout") if dvc.get("local_status") else None
    cols2[1].metric("DVC local", "À jour" if local_text and "up to date" in local_text.lower() else ("État consultable" if local_text else "Non disponible"))
    cols2[2].metric("DuckDB", "Disponible" if db.get("exists") and not db.get("error") else ("Accès indisponible" if db.get("exists") else "Absent"))
    cols2[3].metric("Rollback", "À évaluer" if latest_local and latest_local.get("status") == "failed" else ("Non requis" if latest_local and latest_local.get("status") == "success" else "Non évalué"))
    return db


def _render_overview(database: Path, dvc: dict, dbt: dict, history: list[dict], ci: dict, quality: dict, db: dict) -> None:
    st.subheader("État général")
    if not history:
        st.info("DataOps Studio n'a pas encore enregistré de lancement du pipeline. Les artefacts dbt existants sont affichés séparément avec leur date.")
    elif history[0].get("status") == "failed":
        st.error("Le dernier lancement enregistré par DataOps Studio a échoué. Consulte les logs et valide la cause avant toute restauration.")
    else:
        st.success("Le dernier lancement du pipeline depuis DataOps Studio s'est terminé avec succès.")
    if dbt.get("generated_at"):
        st.caption(f"Artefacts dbt générés le {_display_time(dbt['generated_at'])}. Ils décrivent la dernière commande dbt, pas nécessairement une exécution complète récente de l'orchestrateur.")
    if db.get("error"):
        st.warning(f"La base existe, mais DuckDB ne peut pas la lire : {db['error']}")
    if dvc.get("local_status", {}).get("available") and dvc["local_status"].get("returncode") not in (0, None):
        st.warning("La vérification DVC locale a retourné un code d'erreur. Ouvre Versions pour le message exact.")
    if ci.get("available") and ci.get("latest"):
        latest = ci["latest"]
        st.caption(f"GitHub Actions — dernier run : {latest.get('status')} / {latest.get('conclusion') or 'en cours'}, commit {str(latest.get('sha') or '')[:7]}.")
    st.caption(f"Base analysée : `{database.relative_to(PROJECT_ROOT).as_posix()}` · {db.get('size', 0):,} octets" if db.get("exists") else f"Base analysée : `{database.relative_to(PROJECT_ROOT).as_posix()}` — absente")
    if history:
        st.subheader("Dernière exécution enregistrée par l'application")
        record = next((item for item in history if item.get("kind") == "pipeline"), None)
        if record:
            cols = st.columns(4)
            cols[0].write(f"**Identifiant**\n\n{record.get('id')}")
            cols[1].write(f"**Date**\n\n{_display_time(record.get('started_at'))}")
            cols[2].write(f"**Durée**\n\n{record.get('duration_seconds', 'Non disponible')} s")
            cols[3].write(f"**Tests pytest**\n\n{(record.get('pytest') or {}).get('passed', 'Non disponible')} réussis")


def _render_quality(dbt: dict, quality: dict, history: list[dict]) -> None:
    st.subheader("Qualité des données")
    st.caption("Les validations Python sont recalculées sur le CSV local. Les résultats dbt proviennent de `run_results.json`. Les tests pytest sont affichés uniquement pour un lancement de Studio qui a capturé leur sortie.")
    if not quality.get("available"):
        st.warning(quality.get("error", "Validation indisponible"))
    else:
        a, b, c = st.columns(3)
        a.metric("Lignes vérifiées", f"{quality['rows']:,}")
        a.metric("Colonnes", quality["columns"])
        for check in quality.get("checks", []):
            if check["passed"]:
                st.success(f"Python · {check['name']} : PASS")
            else:
                st.error(f"Python · {check['name']} : FAIL")
                for detail in check.get("details", []):
                    st.code(detail)
        dupes = quality.get("duplicate_date_hour")
        if dupes is not None:
            st.write(f"Doublons date/heure observés dans le CSV : **{dupes}**. Le contrôle bloquant correspondant est le test dbt `assert_unique_rental_date_hour`.")
    st.markdown("#### Tests dbt — dernier run_results.json")
    if dbt.get("results_available"):
        st.caption(f"Généré le {_display_time(dbt.get('generated_at'))}")
        passed = sum(row.get("status") in {"pass", "passed"} for row in dbt["tests"])
        failed = sum(row.get("status") in {"fail", "error", "runtime error"} for row in dbt["tests"])
        skipped = sum(row.get("status") in {"skipped", "warn", "no-op"} for row in dbt["tests"])
        x, y, z, total = st.columns(4)
        x.metric("Réussis", passed)
        y.metric("Échoués", failed)
        z.metric("Ignorés / avertissements", skipped)
        total.metric("Total réellement présent", len(dbt["tests"]))
        if dbt["tests"]:
            st.dataframe(pd.DataFrame(dbt["tests"]), width="stretch", hide_index=True)
    else:
        st.info("Aucun artefact dbt récent n'est disponible; les tests dbt ne sont pas marqués comme réussis.")
    pipeline_record = next((item for item in history if item.get("kind") == "pipeline"), None)
    st.markdown("#### Tests pytest")
    if pipeline_record and pipeline_record.get("pytest", {}).get("passed") is not None:
        p = pipeline_record["pytest"]
        st.write(f"Dernière exécution Studio : {p.get('passed')} réussis, {p.get('failed')} échoués, {p.get('skipped')} ignorés.")
    else:
        st.info("Résultat pytest : Non exécuté ou non enregistré par DataOps Studio. Consulte GitHub Actions pour la CI distante.")


def _render_pipeline(dbt: dict, history: list[dict]) -> None:
    st.subheader("Représentations du pipeline")
    mode = st.radio("Visualisation", ["Architecture générale", "DAG dbt dynamique", "Pipeline d'exécution"], horizontal=True, label_visibility="collapsed")
    if mode == "Architecture générale":
        _architecture_diagram()
    elif mode == "DAG dbt dynamique":
        _dbt_dag(dbt)
    else:
        dvc = _fast_dvc_metadata()
        st.markdown("##### Commandes DVC déclarées")
        cmds = dvc.get("stage_command") or []
        for command in cmds:
            st.code(command, language="bash")
        st.caption("dvc.yaml appelle l'orchestrateur; les étapes internes ci-dessous viennent de scripts/run_pipeline.py.")
        record = next((item for item in history if item.get("kind") == "pipeline"), None)
        known_steps = ["Ingestion & validation", "Transformations dbt", "Tests dbt", "Tests pytest", "Export mensuel (DVC stage)"]
        if record:
            rows = [{"Étape": step["name"], "Statut": step["status"], "Durée (s)": step.get("duration_seconds")} for step in record.get("steps", [])]
            export_status = "success" if record.get("status") == "success" else "not reached"
            rows.append({"Étape": "Export mensuel (hors orchestrateur, appelé par le stage DVC)", "Statut": export_status, "Durée (s)": "Non chronométrée séparément"})
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
            if record.get("error_summary"):
                st.error(record["error_summary"])
        else:
            st.dataframe(pd.DataFrame([{"Étape": name, "Statut": "Non exécuté dans Studio", "Durée (s)": "Non disponible"} for name in known_steps]), width="stretch", hide_index=True)
        if record and record.get("log_path") and Path(record["log_path"]).is_file():
            with st.expander("Logs complets de la dernière exécution"):
                st.code(Path(record["log_path"]).read_text(encoding="utf-8", errors="replace")[-30000:], language="text")


def _architecture_diagram() -> None:
    st.caption("Architecture déduite des fichiers et commandes présents dans le dépôt. Bronze = données brutes, Silver = vues de préparation, Gold = Marts matérialisés.")
    nodes = [
        ("Git / GitHub", 0, 0.8, "#A34F78"), ("DVC", 1, 0.8, "#A34F78"), ("Backblaze B2", 2, 0.8, "#A34F78"),
        ("hour.csv\nBronze file", 0, 0.15, "#b77a32"), ("Python ingestion\n+ validation", 1, 0.15, "#b77a32"),
        ("DuckDB\nraw_bike_hour", 2, 0.15, "#b77a32"), ("dbt staging +\nintermediate views", 3, 0.15, "#B6A2C9"),
        ("Fact view\nSilver", 4, 0.15, "#B6A2C9"), ("dbt Marts\nGold tables", 5, 0.15, "#d0aa33"),
        ("monthly_rentals.csv\nDVC reference", 6, 0.15, "#d0aa33"), ("pytest + dbt tests", 3, 0.8, "#16805D"),
        ("GitHub Actions\nCI", 4, 0.8, "#16805D"), ("DataOps Studio", 5, 0.8, "#A34F78"),
    ]
    edges = [(0,1),(1,2),(3,4),(4,5),(5,6),(6,7),(7,8),(8,9),(4,10),(8,10),(10,11),(11,0),(12,5),(12,9)]
    fig = go.Figure()
    for left, right in edges:
        a, b = nodes[left], nodes[right]
        fig.add_trace(go.Scatter(x=[a[1], b[1]], y=[a[2], b[2]], mode="lines", line={"color": "#DCC5D6", "width": 2}, hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(
        x=[item[1] for item in nodes], y=[item[2] for item in nodes], mode="markers+text",
        text=[item[0] for item in nodes], textposition="bottom center", textfont={"size": 10, "color": "#302735"},
        marker={"size": 28, "color": [item[3] for item in nodes], "line": {"color": "white", "width": 2}},
        hovertext=[item[0] for item in nodes], hoverinfo="text", showlegend=False,
    ))
    fig.update_layout(height=320, margin={"l": 10, "r": 10, "t": 10, "b": 48}, xaxis={"visible": False}, yaxis={"visible": False, "range": [-0.25, 1.15]}, plot_bgcolor="white", paper_bgcolor="white", font={"color": "#302735"})
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption("CI valide le code via pytest et dbt compile. Streamlit lit DuckDB et les artefacts; il n'est pas un composant de transformation.")


def _dbt_dag(dbt: dict) -> None:
    if not dbt.get("manifest_available"):
        st.warning("dbt_project/target/manifest.json est absent. Exécute dbt run ou dbt compile pour le générer.")
        return
    manifest_path = PROJECT_ROOT / "dbt_project" / "target" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entities: dict[str, dict] = {}
    for source in manifest.get("sources", {}).values():
        entities[source["unique_id"]] = {"name": f"{source.get('source_name')}.{source.get('name')}", "kind": "source", "materialized": "source", "deps": []}
    for model in dbt.get("models", []):
        layer = "gold" if model["name"].startswith("mart_") else ("bronze" if model["name"] == "raw_bike_hour" else "silver")
        entities[model["unique_id"]] = {"name": model["name"], "kind": layer, "materialized": model["materialized"], "deps": model["depends_on"]}
    if not entities:
        st.info("Aucun modèle dbt n'est présent dans le manifest.")
        return
    memo: dict[str, int] = {}
    def depth(uid: str, trail: set[str] | None = None) -> int:
        if uid in memo:
            return memo[uid]
        trail = trail or set()
        if uid in trail:
            return 0
        parents = [parent for parent in entities[uid]["deps"] if parent in entities]
        memo[uid] = 0 if not parents else 1 + max(depth(parent, trail | {uid}) for parent in parents)
        return memo[uid]
    groups: dict[int, list[str]] = {}
    for uid in entities:
        groups.setdefault(depth(uid), []).append(uid)
    positions: dict[str, tuple[float, float]] = {}
    for x, ids in groups.items():
        for index, uid in enumerate(sorted(ids, key=lambda item: entities[item]["name"])):
            positions[uid] = (float(x), (len(ids) - 1) / 2 - index)
    fig = go.Figure()
    for uid, item in entities.items():
        x2, y2 = positions[uid]
        for parent in item["deps"]:
            if parent not in positions:
                continue
            x1, y1 = positions[parent]
            fig.add_annotation(x=x2, y=y2, ax=x1, ay=y1, xref="x", yref="y", axref="x", ayref="y", showarrow=True, arrowhead=3, arrowsize=1, arrowwidth=1.2, arrowcolor="#DCC5D6")
    colors = {"bronze": "#b77a32", "silver": "#B6A2C9", "gold": "#d0aa33", "source": "#b77a32"}
    for kind in ("source", "bronze", "silver", "gold"):
        members = [(uid, item) for uid, item in entities.items() if item["kind"] == kind]
        if not members:
            continue
        fig.add_trace(go.Scatter(
            x=[positions[uid][0] for uid, _ in members], y=[positions[uid][1] for uid, _ in members],
            text=[item["name"] for _, item in members], mode="markers+text", textposition="bottom center",
            marker={"size": 30, "color": colors[kind], "line": {"color": "white", "width": 2}},
            customdata=[[item["materialized"], item["kind"]] for _, item in members],
            hovertemplate="%{text}<br>Layer: %{customdata[1]}<br>Materialization: %{customdata[0]}<extra></extra>",
            name=kind.title(),
        ))
    fig.update_layout(height=min(380, max(290, len(entities) * 30)), margin={"l": 15, "r": 15, "t": 20, "b": 35}, xaxis={"visible": False}, yaxis={"visible": False}, plot_bgcolor="white", paper_bgcolor="white", legend={"orientation": "h"}, font={"color": "#302735"})
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(f"Graphe lu automatiquement depuis manifest.json — {len(dbt['models'])} modèles. Les couleurs sont dérivées du type de modèle et de la matérialisation réelle.")
    st.dataframe(pd.DataFrame([{"Modèle": row["name"], "Matérialisation": row["materialized"], "Dépendances": ", ".join(row["depends_on"])} for row in dbt["models"]]), width="stretch", hide_index=True)


def _render_history(history: list[dict]) -> None:
    st.subheader("Historique local des exécutions DataOps Studio")
    if not history:
        st.info("Aucun historique Studio n'est encore enregistré. Les logs historiques de la console ne sont pas reconstruits ni simulés.")
        return
    table = [{
        "ID": row.get("id"), "Type": row.get("kind"), "Statut": row.get("status"),
        "Début": _display_time(row.get("started_at")), "Durée (s)": row.get("duration_seconds"),
        "Commit": str(row.get("commit") or "")[:7] or "Non disponible",
        "Version des données": str(row.get("data_hash") or "")[:12] or "Non disponible",
        "Résumé erreur": row.get("error_summary") or "—",
    } for row in history]
    st.dataframe(pd.DataFrame(table), width="stretch", hide_index=True)
    options = {f"{row.get('id')} · {row.get('kind')} · {row.get('status')}": row for row in history}
    chosen = st.selectbox("Consulter une exécution", list(options))
    selected = options[chosen]
    with st.expander("Détails de l'exécution sélectionnée", expanded=True):
        st.json(selected, expanded=False)
        log_path = selected.get("log_path")
        if log_path and Path(log_path).is_file():
            st.code(Path(log_path).read_text(encoding="utf-8", errors="replace")[-40000:], language="text")


def _redact(text: str) -> str:
    """Redact known local credential values before displaying subprocess output."""
    from dotenv import dotenv_values
    secrets = [str(value) for key, value in dotenv_values(PROJECT_ROOT / ".env").items() if value and any(term in key.lower() for term in ("key", "secret", "token", "password"))]
    secrets.extend(value for key, value in os.environ.items() if value and any(term in key.lower() for term in ("key", "secret", "token", "password")))
    for secret in secrets:
        text = text.replace(secret, "[REDACTED]")
    return text


@st.dialog("Détails des versions", width="large")
def _render_versions(dvc: dict, dbt: dict, database: Path, db: dict, ci: dict, git: dict) -> None:
    """Show detailed Git, DVC, DuckDB, dbt, and CI metadata in a focused modal."""
    commit = git.get("commit") or {}
    st.markdown("### ◈ Git")
    git_cols = st.columns(3)
    git_cols[0].metric("Branche", git.get("branch") or "Non disponible")
    git_cols[1].metric("Commit", str(commit.get("sha") or "Non disponible")[:7])
    git_cols[2].metric("État local", "Modifié" if git.get("dirty") else "Propre")
    st.caption(f"Dernier message · {commit.get('subject') or 'Non disponible'}")
    with st.expander("Hash complet, modifications, historique et tags"):
        st.code(commit.get("sha") or "Hash complet non disponible", language="text")
        dirty = git.get("dirty") or []
        st.write("**Modifications locales**")
        st.code("\n".join(dirty) if dirty else "Aucune modification locale détectée.", language="text")
        if git.get("recent_commits"):
            st.dataframe(pd.DataFrame(git["recent_commits"]), width="stretch", hide_index=True, height=220)
        st.caption("Tags · " + (", ".join(git.get("tags", [])) if git.get("tags") else "Aucun tag Git"))

    st.markdown("### ◈ DVC et Backblaze B2")
    raw_available = bool(dvc.get("raw_exists"))
    monthly_available = bool((PROJECT_ROOT / "data" / "processed" / "monthly_rentals.csv").is_file())
    dvc_rows = [
        {"Fichier suivi": "data/raw/hour.csv", "Disponible localement": "Oui" if raw_available else "Non", "Empreinte DVC": dvc.get("raw_hash") or "Non disponible"},
        {"Fichier suivi": "data/processed/monthly_rentals.csv", "Disponible localement": "Oui" if monthly_available else "Non", "Empreinte DVC": dvc.get("monthly_hash") or "Non disponible"},
    ]
    st.dataframe(pd.DataFrame(dvc_rows), width="stretch", hide_index=True, height=110)
    local_status = dvc.get("local_status")
    remote_status = dvc.get("remote_status")
    dvc_cols = st.columns(2)
    if dvc_cols[0].button("Vérifier le statut DVC local", key="modal_check_dvc_local"):
        with st.spinner("Vérification locale DVC…"):
            dvc = _cached_dvc_check()
            st.session_state["studio_local_dvc_state"] = dvc
        local_status = dvc.get("local_status")
    if dvc_cols[1].button("Vérifier le remote B2", key="modal_check_dvc_remote", help="Vérifie le remote en lecture seule; aucun push n'est lancé."):
        with st.spinner("Vérification du remote B2…"):
            dvc = _cached_dvc_check(check_remote=True)
            st.session_state["studio_local_dvc_state"] = dvc
        local_status, remote_status = dvc.get("local_status"), dvc.get("remote_status")
    if local_status:
        st.caption("DVC local · " + _redact(local_status.get("stdout") or local_status.get("stderr") or "Statut sans détail."))
    else:
        st.caption("DVC local · Non vérifié")
    if remote_status:
        st.caption("Backblaze B2 · " + ("Vérifié" if remote_status.get("available") and remote_status.get("returncode") == 0 else "Non vérifié"))
        detail = remote_status.get("stdout") or remote_status.get("stderr")
        if detail:
            with st.expander("Détail du statut remote"):
                st.code(_redact(detail), language="text")
    else:
        st.caption("Backblaze B2 · Non vérifié à l'ouverture")

    st.markdown("### ◈ DuckDB")
    relative_db = database.relative_to(PROJECT_ROOT).as_posix() if database.is_relative_to(PROJECT_ROOT) else database.name
    db_cols = st.columns(3)
    db_cols[0].metric("Base", database.name)
    size = db.get("size")
    size_text = f"{size / (1024 * 1024):.2f} Mo" if isinstance(size, (int, float)) and size >= 1024 * 1024 else (f"{size / 1024:.1f} Ko" if isinstance(size, (int, float)) else "Non calculé")
    db_cols[1].metric("Taille", size_text)
    db_cols[2].metric("État", "Disponible" if db.get("exists") and not db.get("error") else ("Lecture impossible" if db.get("exists") else "Absente"))
    st.caption(f"Chemin relatif · `{relative_db}`")
    with st.expander("Chemin absolu et état technique"):
        st.code(str(database), language="text")
        if db.get("error"):
            st.error(str(db["error"]))
    objects = db.get("objects") or []
    if objects:
        rows = [{key: ("Non calculé" if value is None and key in {"row_count", "rows"} else ("Non disponible" if value is None else value)) for key, value in row.items()} for row in objects]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=min(300, 42 + 34 * len(rows)))
    elif db.get("exists") and not db.get("error"):
        st.caption("Aucune table ou vue répertoriée dans cette base.")
    st.caption("La provenance commit ↔ base n'est pas enregistrée dans le projet.")

    st.markdown("### ◈ dbt")
    if dbt.get("manifest_available"):
        st.caption(f"Manifest · {len(dbt.get('models') or [])} modèles · dbt {dbt.get('dbt_version') or 'Non disponible'} · {_display_time(dbt.get('generated_at'))}")
        models = [{"Modèle": item.get("name") or "Non disponible", "Matérialisation": item.get("materialized") or "Non disponible", "Type": "Table" if item.get("materialized") == "table" else "Vue" if item.get("materialized") == "view" else "Autre"} for item in dbt.get("models", [])]
        if models:
            st.dataframe(pd.DataFrame(models), width="stretch", hide_index=True, height=min(260, 42 + 34 * len(models)))
    else:
        st.caption("Manifest dbt · Non disponible")

    st.markdown("### ◈ GitHub Actions")
    latest = ci.get("latest")
    if latest:
        st.caption(f"Dernier run · {latest.get('status') or 'Non disponible'} / {latest.get('conclusion') or 'En cours'} · {str(latest.get('sha') or '')[:7] or 'Commit indisponible'} · {_display_time(latest.get('created_at'))}")
        if latest.get("html_url"):
            st.link_button("Ouvrir le run CI", latest["html_url"])
    else:
        st.caption("GitHub Actions · Non chargé ou indisponible")
    stable = ci.get("latest_success")
    st.caption("Dernier succès sur main · " + (str(stable.get("sha", ""))[:7] if stable else "Non disponible"))
    if st.button("Fermer", key="close_versions_dialog"):
        st.rerun()


def _render_github(ci: dict) -> None:
    if not ci.get("available"):
        st.info(f"CI distante non disponible : {ci.get('error', 'cause inconnue')}")
        return
    st.caption(f"Dépôt interrogé via GitHub Actions API : {ci.get('repo')}")
    latest = ci.get("latest")
    if latest:
        st.write(f"Dernier run : **{latest.get('status')} / {latest.get('conclusion') or 'en cours'}** · branche `{latest.get('branch')}` · commit `{str(latest.get('sha') or '')[:7]}` · {_display_time(latest.get('created_at'))}")
        st.link_button("Ouvrir le run GitHub Actions", latest["html_url"])
    stable = ci.get("latest_success")
    if stable:
        st.success(f"Dernier commit main avec CI réussie : `{stable['sha'][:7]}` ({_display_time(stable.get('updated_at'))}).")
    else:
        st.info("Aucun run réussi sur main n'est disponible dans les 20 derniers runs; aucune version stable n'est déclarée ici.")
    if ci.get("runs"):
        st.dataframe(pd.DataFrame([{ "Date": _display_time(item.get("created_at")), "Branche": item.get("branch"), "Commit": str(item.get("sha") or "")[:7], "Statut": item.get("status"), "Résultat": item.get("conclusion"), "Événement": item.get("event"), "URL": item.get("html_url")} for item in ci["runs"]]), width="stretch", hide_index=True)


def _lab_detection_confirmed(lab: dict) -> bool:
    """Confirm the intended injected failure from its real diagnostic evidence."""
    if lab.get("scenario") == "data":
        output = str(lab.get("pipeline_output") or "").lower()
        return "business rule violated:" in output and "data schema validation failed:" in output
    regression = lab.get("regression") or {}
    return bool(regression and not regression.get("matches_reference"))


def _render_lab_stepper(lab: dict) -> None:
    """Render preparation, injection, execution, detection, rollback, and recovery states."""
    status = lab.get("status")
    detection = _lab_detection_confirmed(lab)
    prepared = True
    injected = status != "prepared"
    attempted = lab.get("pipeline_returncode") is not None
    recovered = lab.get("recovery_comparison")
    rollback_attempted = lab.get("rollback_returncode") is not None
    stages = [
        ("Préparation", "success" if prepared else "neutral"),
        ("Injection", "success" if injected else "neutral"),
        ("Pipeline", ("success" if lab.get("pipeline_returncode") == 0 or detection else "error") if attempted else "neutral"),
        ("Détection", ("success" if detection else "error") if attempted else "neutral"),
        ("Rollback", ("error" if status == "rollback_failed" else "success") if rollback_attempted and status != "rollback_failed" else ("error" if rollback_attempted else "neutral")),
        ("Récupération", ("success" if recovered and recovered.get("matches_reference") else "error") if recovered else "neutral"),
    ]
    cards = []
    for index, (label, state) in enumerate(stages, 1):
        icon = {"success": "✓", "error": "!", "neutral": str(index)}[state]
        cards.append(f'<div class="studio-lab-step"><span class="studio-lab-node studio-lab-node-{state}">{icon}</span><div class="studio-lab-step-label">{escape(label)}</div></div>')
    st.markdown('<div class="studio-flow studio-flow-six">' + "".join(cards) + '</div>', unsafe_allow_html=True)


def _render_sql_comparison(lab: dict) -> None:
    """Compare stable, injected SQL, and recovered output from their actual CSV files."""
    if not lab.get("regression"):
        return
    stable_path = Path(lab["reference"])
    wrong_path = Path(lab["regression"].get("actual_path", ""))
    recovered = lab.get("recovery_comparison") or {}
    recovered_path = Path(recovered["actual_path"]) if recovered.get("actual_path") else None
    if not stable_path.is_file() or not wrong_path.is_file():
        st.caption("Les fichiers de comparaison ne sont pas disponibles dans le worktree.")
        return
    try:
        stable = pd.read_csv(stable_path)
        wrong = pd.DataFrame(lab["regression_rows"]) if lab.get("regression_rows") else pd.read_csv(wrong_path)
        frame = pd.DataFrame({"Mois": stable["rental_month"], "Référence stable · 2012": stable["rentals_2012"], "Résultat SQL injecté · 2012": wrong["rentals_2012"]})
        if recovered_path and recovered_path.is_file():
            recovered_frame = pd.DataFrame(lab["recovery_rows"]) if lab.get("recovery_rows") else pd.read_csv(recovered_path)
            frame["Après rollback · 2012"] = recovered_frame["rentals_2012"]
        figure = go.Figure()
        for column, color in (("Référence stable · 2012", "#B6A2C9"), ("Résultat SQL injecté · 2012", "#A34F78"), ("Après rollback · 2012", "#16805D")):
            if column in frame:
                figure.add_scatter(x=frame["Mois"], y=frame[column], name=column, mode="lines+markers", line={"color": color, "width": 2}, marker={"size": 6})
        figure.update_layout(template="plotly_white", height=270, margin={"l": 10, "r": 10, "t": 34, "b": 10}, font={"color": "#302735", "size": 10}, paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF", legend={"orientation": "h", "y": 1.15, "font": {"size": 9}})
        st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    except (OSError, ValueError, KeyError, pd.errors.ParserError) as exc:
        st.caption(f"Comparaison graphique indisponible : {exc}")


def _resolve_stable_candidate(ci: dict | None, git: dict, history: list[dict]) -> dict | None:
    """Select the GitHub main CI success commit, or fall back to a locally validated commit."""
    ci_success = (ci or {}).get("latest_success") if (ci or {}).get("available") else None
    if ci_success and ci_success.get("sha"):
        return {"sha": ci_success["sha"], "source": "GitHub Actions CI (main)"}

    for item in history:
        if item.get("kind") == "pipeline" and item.get("status") == "success" and item.get("commit"):
            return {"sha": item["commit"], "source": "Validation locale (pipeline Studio réussi)"}

    local_sha = (git.get("commit") or {}).get("sha")
    cache_dir = PROJECT_ROOT / ".dvc" / "cache"
    if local_sha and (PROJECT_ROOT / "dvc.lock").is_file() and cache_dir.is_dir() and any(cache_dir.iterdir()):
        return {"sha": local_sha, "source": "Baseline locale (HEAD + dvc.lock)"}
    return None


def _render_lab(ci: dict, git: dict, history: list[dict]) -> None:
    st.caption("Scénario exécuté dans un worktree temporaire isolé. Les données originales, la branche principale et le remote B2 restent hors de la démonstration.")
    stable = _resolve_stable_candidate(ci, git, history)
    lab = st.session_state.get("dataops_lab")
    local_commit = (git.get("commit") or {}).get("sha")
    if not stable:
        st.info("Prérequis manquant : aucune version stable CI ni validation locale (pipeline réussi / dvc.lock) n'est disponible.")
    elif stable.get("sha") != local_commit:
        st.info(f"Version stable ({stable['source']}) : `{stable['sha'][:7]}`. Commit local : `{(local_commit or '')[:7]}`. Le laboratoire vérifie la présence locale des fichiers DVC.")
    else:
        st.caption(f"Référence stable active · `{stable['sha'][:7]}` · {stable['source']}")

    if not lab:
        scenario = st.radio("Scénario", ["Erreur dans les données", "Régression SQL du Mart mensuel"], horizontal=True)
        scenario_key = "data" if scenario.startswith("Erreur") else "sql"
        can_prepare = bool(stable and stable.get("sha"))
        if st.button("Prepare Scenario", type="primary", disabled=not can_prepare):
            try:
                with st.spinner("Création du worktree isolé et vérification du DVC cache local…"):
                    prepared = prepare_lab(stable["sha"], scenario_key)
                st.session_state["dataops_lab"] = prepared
                st.success("Scénario préparé. Les données et artefacts stables sont disponibles dans la copie temporaire.")
                st.rerun()
            except Exception as exc:
                st.error(f"Préparation interrompue sans contacter Backblaze : {exc}")
        return

    st.write(f"Scénario : **{'Data Error' if lab['scenario']=='data' else 'SQL Regression'}** · État : **{lab['status']}**")
    _render_lab_stepper(lab)
    with st.expander("Détails techniques du scénario", expanded=False):
        st.caption(f"Commit de référence · `{lab['stable_commit'][:7]}` · Worktree isolé · `{lab['worktree']}`")
        st.caption(f"Hash CSV mensuel attendu · `{lab['monthly_hash']}`")
    if lab["scenario"] == "data":
        if st.button("Inject Data Error", disabled=lab["status"] != "prepared"):
            try:
                st.session_state["dataops_lab"] = inject_data_error(lab)
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
        if lab.get("injected_row_before"):
            st.caption("Règle métier · cnt = casual + registered")
            before, after = st.columns(2)
            for column, label, values in ((before, "Avant injection", lab["injected_row_before"]), (after, "Après injection", lab["injected_row_after"])):
                with column:
                    st.markdown(f"**{label}** · instant {values.get('instant')} · heure {values.get('hr')}")
                    metrics = st.columns(3)
                    for metric, key in zip(metrics, ("cnt", "casual", "registered")):
                        metric.metric(key, values.get(key, "—"))
    else:
        if st.button("Inject SQL Error", disabled=lab["status"] != "prepared"):
            try:
                st.session_state["dataops_lab"] = inject_sql_error(lab)
                st.success(lab.get("sql_change"))
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    if lab["status"] in {"data_error_injected", "sql_error_injected"}:
        if st.button("Run Pipeline in Isolated Lab", type="primary"):
            result = _run_with_progress("Pipeline dans le worktree isolé", run_lab_pipeline, lab)
            if result:
                if result.get("scenario") == "sql" and result.get("regression", {}).get("actual_path"):
                    try:
                        result["regression_rows"] = pd.read_csv(result["regression"]["actual_path"]).to_dict(orient="records")
                    except (OSError, ValueError, pd.errors.ParserError):
                        result["regression_rows"] = []
                st.session_state["dataops_lab"] = result
                st.rerun()
    if lab.get("pipeline_output"):
        with st.expander("Voir les logs réels du scénario", expanded=False):
            st.code(_redact(lab["pipeline_output"][-30000:]), language="text")
    if lab.get("scenario") == "data" and lab.get("pipeline_returncode") not in (None, 0):
        if _lab_detection_confirmed(lab):
            st.success("Détection confirmée par le message réel de validation : la règle cnt = casual + registered a échoué avant le chargement DuckDB.")
        else:
            st.error("Le pipeline a échoué, mais les logs ne confirment pas que l’erreur métier injectée a causé l’échec. Le scénario est marqué comme non concluant.")
    if lab.get("regression"):
        if lab["regression"]["matches_reference"]:
            st.error("Le CSV calculé correspond à la référence; la régression SQL n'a pas été détectée. Vérifie les logs avant le rollback.")
        else:
            st.warning(f"Régression détectée par comparaison réelle : {lab['regression']['actual_rows']} lignes calculées comparées aux {lab['regression']['expected_rows']} lignes stables.")
        _render_sql_comparison(lab)

    ready_for_rollback = lab.get("status") in {"pipeline_failed", "regression_detected", "no_regression_detected", "pipeline_succeeded"}
    if ready_for_rollback:
        st.caption("Le rollback utilise le script existant, uniquement dans le worktree temporaire et sa base DuckDB de laboratoire.")
        confirmed = st.checkbox("Je confirme l'exécution du rollback dans le worktree temporaire isolé.", key=f"confirm_lab_{lab['id']}")
        if st.button("Restore Stable Version", type="primary", disabled=not confirmed):
            result = _run_with_progress("Rollback isolé et reconstruction", rollback_lab, lab, True)
            if result:
                if result.get("recovery_comparison", {}).get("actual_path"):
                    try:
                        result["recovery_rows"] = pd.read_csv(result["recovery_comparison"]["actual_path"]).to_dict(orient="records")
                    except (OSError, ValueError, pd.errors.ParserError):
                        result["recovery_rows"] = []
                st.session_state["dataops_lab"] = result
                st.rerun()
    if lab.get("recovery_comparison"):
        if lab["recovery_comparison"]["matches_reference"]:
            st.success("Récupération vérifiée : l'export reconstruit correspond exactement au CSV stable restauré par DVC.")
        else:
            st.error("La récupération n'a pas reproduit la référence stable. Le rollback n'est pas déclaré réussi.")
    elif lab.get("rollback_output"):
        with st.expander("Logs du rollback"):
            st.code(_redact(lab["rollback_output"][-30000:]), language="text")

    if lab.get("recovery_comparison") or lab.get("rollback_returncode") is not None:
        st.download_button("Télécharger le rapport HTML du scénario", lab_report(lab), file_name=f"dataops-rollback-{lab['id']}.html", mime="text/html")
    with st.expander("Nettoyer le worktree temporaire", expanded=False):
        clean_confirmed = st.checkbox("Je confirme la suppression du worktree isolé de ce scénario.", key=f"cleanup_lab_{lab['id']}")
        if st.button("Reset Scenario / Clean isolated worktree", disabled=not clean_confirmed):
            try:
                cleanup_lab(lab)
                st.session_state.pop("dataops_lab", None)
                st.success("Worktree temporaire supprimé. Le dépôt principal n’a pas été touché.")
                st.rerun()
            except Exception as exc:
                st.error(f"Nettoyage non effectué : {exc}")


def _pipeline_steps(record: dict | None) -> list[dict]:
    """Build the execution strip only from a recorded run and its actual output."""
    names = ["Ingestion & validation", "dbt run", "dbt test", "pytest"]
    if not record:
        return [{"name": name, "status": "Not executed", "duration": None} for name in names]
    captured = record.get("steps") or []
    by_name = {str(step.get("name", "")).lower(): step for step in captured}
    log = ""
    log_path = record.get("log_path")
    if log_path and Path(log_path).is_file():
        try:
            log = Path(log_path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    started = {int(value) for value in __import__("re").findall(r"(?i)(?:ÉTAPE|STEP)\s+(\d)/4", log)}
    completed = {int(value) for value in __import__("re").findall(r"(?i)(?:étape|step)\s+(\d)\s+terminée", log)}
    output = []
    for index, name in enumerate(names, 1):
        step = captured[index - 1] if index <= len(captured) else None
        if step:
            status = "Success" if step.get("status") in {"success", "completed", "pass", "passed"} else ("Failed" if step.get("status") in {"failed", "fail", "error"} else "Pending")
            duration = step.get("duration_seconds")
        elif record.get("status") == "success":
            status, duration = "Success", None
        elif index in completed:
            status, duration = "Success", None
        elif index in started and record.get("status") == "failed":
            status, duration = "Failed", None
        elif started and index > max(started):
            status, duration = "Skipped", None
        else:
            status, duration = "Not available", None
        output.append({"name": name, "status": status, "duration": duration})
    return output


def _status_class(value: str) -> str:
    """Map actual execution or validation states to the dashboard's visual palette."""
    normalized = value.lower()
    if normalized in {"success", "pass", "passed", "valide", "à jour", "verified", "présent", "versionné"}:
        return "success"
    if normalized in {"failed", "fail", "error", "à corriger"}:
        return "error"
    if normalized in {"running", "pending", "in progress"}:
        return "warning"
    return "neutral"


_ICON_SVG = {
    "pipeline": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="7" height="6" rx="1.5"/><rect x="14" y="14" width="7" height="6" rx="1.5"/><path d="M10 7h5a2 2 0 0 1 2 2v5M14 17H9a2 2 0 0 1-2-2v-5"/></svg>',
    "quality": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 2.5 2.5L16.5 9"/></svg>',
    "dataset": '<svg viewBox="0 0 24 24" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>',
    "stable": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 20 6v5c0 5-3.2 8.2-8 10-4.8-1.8-8-5-8-10V6z"/><path d="m8.5 12 2.2 2.2 4.8-4.8"/></svg>',
    "git": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="6" cy="5" r="2"/><circle cx="18" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M6 7v10a2 2 0 0 0 2 2h8M8 5h8M12 5v5a3 3 0 0 0 3 3h1"/></svg>',
    "dvc": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/></svg>',
    "b2": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 18a4 4 0 0 1-.4-8A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9z"/><path d="M8 14h8M10 11v6M14 11v6"/></svg>',
    "duckdb": '<svg viewBox="0 0 24 24" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>',
}


def _kpi_card(title: str, value: str, detail: str, icon: str, status: str) -> str:
    """Render one compact KPI card with escaped values and a semantic status badge."""
    badge_class = _status_class(status)
    return (
        '<div class="studio-card"><div class="studio-card-head">'
        f'<span class="studio-icon">{_ICON_SVG.get(icon, "")}</span><span class="studio-card-title">{escape(title)}</span>'
        '</div><div class="studio-card-value">' + escape(value) + '</div>'
        f'<div class="studio-card-meta">{escape(detail)}</div>'
        f'<span class="studio-badge studio-badge-{badge_class}">{escape(status)}</span></div>'
    )


def _render_execution_strip(record: dict | None) -> None:
    """Show actual orchestrator stages and durations without implying missing runs."""
    steps = _pipeline_steps(record)
    cards = []
    for index, step in enumerate(steps, 1):
        state = step["status"]
        badge_class = _status_class(state)
        duration = f"{step['duration']:.2f} s" if isinstance(step.get("duration"), (int, float)) else "Durée non disponible"
        state_icon = {"success": "✓", "error": "!", "warning": "…", "neutral": str(index)}[badge_class]
        cards.append(
            '<div class="studio-step">'
            f'<div class="studio-step-node studio-step-node-{badge_class}">{state_icon}</div>'
            f'<div class="studio-step-name">{escape(step["name"])}</div>'
            f'<div class="studio-step-meta">{escape(state)} · {escape(duration)}</div></div>'
        )
    st.markdown('<div class="studio-flow">' + "".join(cards) + '</div>', unsafe_allow_html=True)


def _test_counts_for_run(record: dict | None) -> dict | None:
    """Return test counts only when they were captured by the same Studio pipeline run."""
    if not record:
        return None
    dbt = record.get("dbt_tests") or {}
    pytest_result = record.get("pytest") or {}
    counts = {"passed": 0, "failed": 0, "skipped": 0, "dbt": None, "pytest": None}
    available = False
    for name, source in (("dbt", dbt), ("pytest", pytest_result)):
        if source.get("passed") is not None:
            available = True
            counts["passed"] += int(source.get("passed") or 0)
            counts["failed"] += int(source.get("failed") or 0)
            counts["skipped"] += int(source.get("skipped") or 0)
            counts[name] = source
    return counts if available else None


def _render_quality_block(quality: dict, record: dict | None) -> None:
    """Present current CSV checks separately from tests captured during one execution."""
    st.markdown('<div class="studio-panel-title">Data Quality</div>', unsafe_allow_html=True)
    checks = quality.get("checks", []) if quality.get("available") else []
    passed = sum(bool(check.get("passed")) for check in checks)
    failed = sum(not bool(check.get("passed")) for check in checks)
    executed_checks = quality.get("available") and bool(checks)
    status = "Valide" if executed_checks and not failed else ("À corriger" if failed else "Non exécuté")
    chart_col, summary_col = st.columns([1.15, 1.7], vertical_alignment="center")
    if executed_checks:
        remainder = max(0, len(checks) - passed)
        labels, values, colors = ["Réussis", "Restants"], [passed, remainder], ["#A34F78", "#EDE3E9"]
        center = f"{passed}/{len(checks)}"
        hovertemplate, hoverinfo = "%{label}: %{value}<extra></extra>", "all"
    else:
        labels, values, colors, center = ["Non exécuté"], [1], ["#EDE3E9"], "—"
        hovertemplate, hoverinfo = None, "skip"
    donut = go.Figure(go.Pie(labels=labels, values=values, hole=.76, sort=False, marker={"colors": colors}, textinfo="none", hovertemplate=hovertemplate, hoverinfo=hoverinfo))
    donut.update_layout(width=145, height=145, autosize=False, margin={"l": 10, "r": 10, "t": 10, "b": 10}, showlegend=False, paper_bgcolor="rgba(0,0,0,0)", annotations=[{"text": center, "x": .5, "y": .54, "font": {"size": 22, "color": "#302735"}, "showarrow": False}, {"text": "contrôles CSV", "x": .5, "y": .35, "font": {"size": 9, "color": "#6B5F6B"}, "showarrow": False}])
    with chart_col:
        st.plotly_chart(donut, width="content", config={"displayModeBar": False})
    with summary_col:
        st.markdown(f'<span class="studio-badge studio-badge-{_status_class(status)}">{escape(status)}</span>', unsafe_allow_html=True)
        if quality.get("available"):
            st.markdown(f'<div class="studio-quality-summary"><span><b>{quality.get("rows", 0):,}</b> lignes</span><span><b>{quality.get("columns", 0)}</b> colonnes</span><span class="studio-quality-pass">✓ {passed} réussis</span><span class="studio-quality-fail">× {failed} échoués</span></div>', unsafe_allow_html=True)
        elif quality.get("error"):
            st.caption("Dataset · Non disponible")
        else:
            st.caption("Contrôles CSV · Non exécutés")

    counts = _test_counts_for_run(record)
    if counts:
        st.markdown('<div class="studio-quality-run-label">Tests de la dernière exécution Studio</div>', unsafe_allow_html=True)
        for label, source in (("dbt", counts["dbt"]), ("pytest", counts["pytest"])):
            if source is None:
                st.caption(f"{label} · Non exécuté ou résultat non capturé")
                continue
            total = int(source.get("passed") or 0) + int(source.get("failed") or 0)
            ratio = int(source.get("passed") or 0) / total if total else 0
            st.progress(ratio, text=f"{label} · {source.get('passed', 0)}/{total} réussis" if total else f"{label} · Aucun test exécuté")
    else:
        st.caption("Tests dbt / pytest · Non exécutés ou résultats non enregistrés")
    if st.button("View Quality Details", key="studio_quality_details"):
        _render_quality_details_dialog(quality, record)


@st.dialog("Détails Data Quality", width="large")
def _render_quality_details_dialog(quality: dict, record: dict | None) -> None:
    """Show compact, separated Python, dbt, and pytest evidence in a modal."""
    checks = quality.get("checks", []) if quality.get("available") else []
    passed = sum(bool(check.get("passed")) for check in checks)
    failed = sum(not bool(check.get("passed")) for check in checks)
    st.caption(f"Contrôles CSV Python · {passed} réussis · {failed} échoués" if checks else "Contrôles CSV Python · Non exécutés")
    if checks:
        for check in checks:
            success = bool(check.get("passed"))
            icon = "✓" if success else "×"
            badge = "PASS" if success else "FAIL"
            color = "#166534" if success else "#B91C1C"
            bg = "#E4F3EB" if success else "#FDECEC"
            st.markdown(f'<div class="studio-check-row"><span class="studio-check-icon" style="color:{color}">{icon}</span><span class="studio-check-name">{escape(str(check.get("name") or "Validation"))}</span><span class="studio-check-badge" style="color:{color};background:{bg}">{badge}</span></div>', unsafe_allow_html=True)
            details = check.get("details") or []
            if not success and details:
                with st.expander("Détail de l’erreur"):
                    st.code("\n".join(str(item) for item in details), language="text")
    elif quality.get("error"):
        st.error(str(quality["error"]))
    if quality.get("duplicate_date_hour") is not None:
        st.caption(f"Doublons date/heure · {quality['duplicate_date_hour']} (contrôle dbt distinct)")

    st.markdown("#### Tests du pipeline")
    if not record:
        st.caption("dbt et pytest · Non exécutés ou résultats non enregistrés dans DataOps Studio.")
    else:
        st.caption(f"Exécution · {_display_time(record.get('started_at'))} · commit {str(record.get('commit') or '')[:7] or 'Non disponible'}")
        for label, key in (("dbt", "dbt_tests"), ("pytest", "pytest")):
            source = record.get(key)
            st.markdown(f"**{label}**")
            if not source:
                st.caption("Non exécuté / non disponible")
                continue
            if isinstance(source, dict):
                values = [f"{name} · {value if value is not None else 'Non calculé'}" for name, value in source.items()]
                st.caption(" · ".join(values))
            else:
                st.caption(str(source))
            errors = source.get("errors") if isinstance(source, dict) else None
            if errors:
                with st.expander(f"Erreurs {label}"):
                    st.code("\n".join(str(item) for item in errors), language="text")
    if st.button("Fermer", key="close_quality_dialog"):
        st.rerun()


def _verified_stable_commit(ci: dict | None, history: list[dict]) -> dict | None:
    """Require a matching reconstructed DVC reference before displaying a stable version."""
    candidates: list[tuple[str, str]] = []
    ci_success = (ci or {}).get("latest_success")
    if ci_success and ci_success.get("sha"):
        candidates.append((ci_success["sha"], "CI main + comparaison DVC"))
    for item in history:
        if item.get("kind") == "pipeline" and item.get("status") == "success" and item.get("commit"):
            candidates.append((item["commit"], "Validation locale + comparaison DVC"))
            break

    for row in history:
        comparison = row.get("comparison") or {}
        if row.get("kind") == "rollback_lab_comparison" and comparison.get("matches_reference"):
            row_commit = row.get("commit")
            for sha, source in candidates:
                if row_commit == sha:
                    return {"sha": sha, "source": source}
            if row_commit:
                return {"sha": row_commit, "source": "Rollback Lab + comparaison DVC"}
    return None


def _render_version_block(git: dict, dvc: dict, db: dict, ci: dict | None, history: list[dict], dbt: dict, database: Path) -> None:
    """Display fast local version metadata; defer DVC and GitHub network checks."""
    st.markdown('<div class="studio-panel-title">Version Management</div>', unsafe_allow_html=True)
    stable = _verified_stable_commit(ci, history)
    branch = git.get("branch") or "Branche indisponible"
    commit = (git.get("commit") or {}).get("sha") or ""
    dirty = bool(git.get("dirty"))
    local_status = dvc.get("local_status")
    remote = (dvc.get("remote_status") or {}).get("stdout") if dvc.get("remote_status") else None
    db_status = "Disponible" if db.get("exists") and not db.get("error") else ("Lecture impossible" if db.get("exists") else "Absent")
    rows = [
        ("git", "Git", f"{branch} · {commit[:7] or 'HEAD indisponible'}", "Modifications locales" if dirty else "Dossier propre", "Modifié" if dirty else "Présent"),
        ("dvc", "DVC", "hour.csv" if dvc.get("raw_exists") else "Dataset absent", str(dvc.get("raw_hash") or "Hash indisponible")[:12], "Présent" if dvc.get("raw_exists") else "Absent"),
        ("b2", "Backblaze B2", "Vérifié" if remote else "Non vérifié", "Remote consulté à la demande", "Vérifié" if remote else "Non vérifié"),
        ("duckdb", "DuckDB", db_status, f"{db.get('size', 0):,} octets" if db.get("exists") else "Aucune base trouvée", db_status),
    ]
    cells = []
    for icon, name, value, detail, state in rows:
        cells.append(f'<div class="studio-tech-row"><span class="studio-tech-icon">{_ICON_SVG[icon]}</span><div class="studio-tech-copy"><strong>{escape(name)}</strong><span>{escape(value)}</span><small>{escape(detail)}</small></div><span class="studio-badge studio-badge-{_status_class(state)}">{escape(state)}</span></div>')
    cells.append(f'<div class="studio-stable-row"><span class="studio-tech-icon">{_ICON_SVG["stable"]}</span><div class="studio-tech-copy"><strong>Stable Version</strong><span>{escape(stable.get("sha", "")[:7] if stable else "Non validée")}</span><small>{"CI main + comparaison DVC" if stable else "Aucune comparaison stable prouvée"}</small></div><span class="studio-badge studio-badge-{_status_class("Verified" if stable else "Non validée")}">{"Verified" if stable else "Non validée"}</span></div>')
    st.markdown('<div class="studio-tech-grid">' + "".join(cells) + '</div>', unsafe_allow_html=True)
    if local_status:
        status_text = local_status.get("stdout") or local_status.get("stderr") or "DVC status returned no text."
        st.caption("DVC cache · " + status_text[:110].replace("\n", " "))
    else:
        st.caption("DVC cache et remote · non vérifiés à l'ouverture")
    if st.button("View Version Details", key="studio_version_details"):
        dvc_details = dict(dvc)
        dvc_details.update(st.session_state.get("studio_local_dvc_state", {}))
        _render_versions(dvc_details, dbt, database, db, ci or {}, git)


def _render_lab_cards(ci: dict | None, git: dict, history: list[dict]) -> None:
    """Offer the two isolated scenarios using CI main or a locally validated stable commit."""
    st.markdown('<div class="studio-panel-title">Validation & Rollback Lab</div>', unsafe_allow_html=True)
    candidate = _resolve_stable_candidate(ci, git, history)
    if candidate:
        st.caption(f"Version stable prête · `{candidate['sha'][:7]}` · {candidate['source']}")
    else:
        st.caption("Aucune version stable disponible : exécute d'abord le pipeline localement ou charge la CI.")
    first, second = st.columns(2)
    cards = [
        (first, "Scenario A · Data Quality Failure", "Injecter une incohérence cnt ≠ casual + registered dans la copie isolée, puis vérifier le rejet par la validation.", "data", "quality"),
        (second, "Scenario B · SQL Transformation Regression", "Modifier la formule mensuelle dans le worktree, comparer au résultat DVC, puis vérifier la reconstruction.", "sql", "pipeline"),
    ]
    for column, title, copy, scenario, icon in cards:
        with column:
            st.markdown(f'<div class="studio-lab-card"><div class="studio-card-head"><span class="studio-icon">{_ICON_SVG[icon]}</span><span class="studio-lab-title">{escape(title)}</span></div><div class="studio-lab-copy">{escape(copy)}</div></div>', unsafe_allow_html=True)
            if st.button("Start Scenario", key=f"start_lab_{scenario}", type="primary"):
                with st.spinner("Vérification de la version stable et des prérequis DVC locaux…"):
                    active_ci = ci or _cached_github_state()
                    st.session_state["studio_ci"] = active_ci
                    selected = _resolve_stable_candidate(active_ci, git, history)
                    if not selected:
                        st.session_state["studio_lab_error"] = "Aucune version stable trouvée (ni CI GitHub sur main, ni pipeline local réussi). Exécute d'abord Run Pipeline."
                    else:
                        try:
                            st.session_state["dataops_lab"] = prepare_lab(selected["sha"], scenario)
                            st.session_state.pop("studio_lab_error", None)
                        except Exception as exc:
                            st.session_state["studio_lab_error"] = str(exc)
                st.rerun()
    if st.session_state.get("studio_lab_error"):
        st.warning(st.session_state["studio_lab_error"])


def _render_recent_executions(history: list[dict]) -> None:
    """Show a compact run table and lazy-load one selected run's logs and report."""
    st.markdown('<div class="studio-panel-title">Recent Executions</div>', unsafe_allow_html=True)
    if not history:
        st.caption("Aucune exécution DataOps Studio enregistrée.")
        return
    rows = [{
        "Exécution": str(item.get("id") or "")[:12],
        "Date": _display_time(item.get("started_at")),
        "Durée": f"{item.get('duration_seconds'):.2f} s" if isinstance(item.get("duration_seconds"), (float, int)) else "—",
        "Version": str(item.get("commit") or "")[:7] or "—",
        "Statut": item.get("status", "Non disponible"),
    } for item in history[:5]]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    options = {f"{str(item.get('id') or '')[:12]} · {item.get('kind')} · {item.get('status')}": item for item in history[:20]}
    chosen = st.selectbox("Détails d’une exécution", ["Aucune sélection", *options], key="studio_selected_run")
    if chosen != "Aucune sélection":
        selected = options[chosen]
        left, right = st.columns([1, 1])
        with left:
            st.download_button("Télécharger le rapport HTML", execution_report(selected), file_name=f"dataops-report-{selected.get('id', 'run')}.html", mime="text/html", key="studio_report_download")
        with right:
            if st.button("View Logs", key="studio_view_logs"):
                st.session_state["studio_log_run"] = None if st.session_state.get("studio_log_run") == selected.get("id") else selected.get("id")
        if st.session_state.get("studio_log_run") == selected.get("id"):
            log_path = selected.get("log_path")
            if log_path and Path(log_path).is_file():
                st.code(_redact(Path(log_path).read_text(encoding="utf-8", errors="replace")[-30000:]), language="text")
            elif selected.get("output"):
                st.code(_redact(str(selected["output"])[-30000:]), language="text")
            else:
                st.caption("Aucun log conservé pour cette exécution.")


def _render_ci_summary() -> None:
    """Load GitHub Actions only on a deliberate request and keep its result in session."""
    st.markdown('<div class="studio-panel-title">GitHub Actions</div>', unsafe_allow_html=True)
    ci = st.session_state.get("studio_ci")
    if ci and ci.get("available") and ci.get("latest"):
        latest = ci["latest"]
        badge = latest.get("conclusion") or latest.get("status") or "Non disponible"
        st.write(f"Dernier run · **{badge}** · commit `{str(latest.get('sha') or '')[:7]}` · {_display_time(latest.get('created_at'))}")
        st.link_button("Ouvrir le run", latest["html_url"])
        if st.button("Afficher les détails CI", key="studio_ci_details"):
            st.session_state["studio_show_ci"] = not st.session_state.get("studio_show_ci", False)
        if st.session_state.get("studio_show_ci"):
            _render_github(ci)
    elif ci:
        st.caption("CI distante indisponible · " + str(ci.get("error", "cause non précisée"))[:150])
    else:
        st.caption("CI non chargée pour préserver la rapidité de l’ouverture.")
    if st.button("Charger / actualiser CI", key="studio_load_ci"):
        with st.spinner("Lecture du dernier run GitHub Actions…"):
            st.session_state["studio_ci"] = _cached_github_state()
        st.rerun()


def render() -> None:
    """Render a compact monitoring dashboard with cached, mostly local snapshots."""
    now = datetime.now().astimezone()
    if "studio_refreshed_at" not in st.session_state:
        st.session_state["studio_refreshed_at"] = now.strftime("%d/%m/%Y %H:%M:%S %Z")
    database = _db_choice()
    actions = st.columns([6, 1.25, 1.7])
    with actions[0]:
        st.markdown('<div class="studio-eyebrow">Bike Sharing · DataOps Monitoring</div><div class="studio-page-title">Pipeline Overview</div>', unsafe_allow_html=True)
        st.caption(f"Actualisé · {st.session_state['studio_refreshed_at']} · Base · {database.relative_to(PROJECT_ROOT).as_posix()}")
    if actions[1].button("Refresh", key="studio_refresh", width="stretch"):
        _clear_dashboard_cache()
        st.session_state.pop("studio_ci", None)
        st.session_state.pop("studio_local_dvc_state", None)
        st.session_state["studio_refreshed_at"] = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M:%S %Z")
        st.rerun()
    if actions[2].button("Run Pipeline", type="primary", key="studio_run_pipeline", width="stretch"):
        raw = PROJECT_ROOT / "data" / "raw" / "hour.csv"
        result = _run_with_progress("Lancement du pipeline existant", run_pipeline, raw, database)
        _clear_dashboard_cache()
        st.session_state["studio_refreshed_at"] = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M:%S %Z")
        if result:
            st.rerun()

    git = _cached_git_state()
    dvc = _fast_dvc_metadata()
    manifest = PROJECT_ROOT / "dbt_project" / "target" / "manifest.json"
    results = PROJECT_ROOT / "dbt_project" / "target" / "run_results.json"
    dbt = _cached_dbt_state(manifest.stat().st_mtime_ns if manifest.exists() else 0, results.stat().st_mtime_ns if results.exists() else 0)
    raw = PROJECT_ROOT / "data" / "raw" / "hour.csv"
    quality = _cached_quality(str(raw), raw.stat().st_mtime_ns if raw.exists() else 0, raw.stat().st_size if raw.exists() else 0)
    db_file = database if database.is_file() else Path(str(database))
    db = _cached_duckdb_state(str(db_file), db_file.stat().st_mtime_ns if db_file.exists() else 0, db_file.stat().st_size if db_file.exists() else 0)
    history = read_history()
    last_pipeline = next((item for item in history if item.get("kind") == "pipeline"), None)
    ci = st.session_state.get("studio_ci")
    checks = quality.get("checks", []) if quality.get("available") else []
    quality_failed = any(not check.get("passed") for check in checks)
    pipeline_status = (last_pipeline or {}).get("status")
    pipeline_value = {"success": "Success", "failed": "Failed"}.get(pipeline_status, "Not executed")
    dataset_value = f"{quality.get('rows'):,} rows" if quality.get("available") else "Unavailable"
    stable = _verified_stable_commit(ci, history)
    kpis = st.columns(4)
    with kpis[0]:
        st.markdown(_kpi_card("Pipeline Status", pipeline_value, "Dernier run DataOps Studio" if last_pipeline else "Aucun run Studio enregistré", "pipeline", pipeline_value), unsafe_allow_html=True)
    with kpis[1]:
        dq_status = "À corriger" if quality_failed else ("Valide" if checks else "Non disponible")
        st.markdown(_kpi_card("Data Quality", f"{sum(bool(c.get('passed')) for c in checks)}/{len(checks)}" if checks else "—", "Contrôles du CSV local", "quality", dq_status), unsafe_allow_html=True)
    with kpis[2]:
        st.markdown(_kpi_card("Dataset", dataset_value, f"hour.csv · {str(dvc.get('raw_hash') or 'Hash indisponible')[:12]}", "dataset", "Présent" if dvc.get("raw_exists") else "Absent"), unsafe_allow_html=True)
    with kpis[3]:
        st.markdown(_kpi_card("Stable Version", stable.get("sha", "")[:7] if stable else "Non validée", "CI main + comparaison du résultat DVC" if stable else "Une CI verte seule ne suffit pas", "stable", "Verified" if stable else "Non validée"), unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown('<div class="studio-panel-title">Pipeline Execution</div>', unsafe_allow_html=True)
        _render_execution_strip(last_pipeline)
        if last_pipeline and last_pipeline.get("error_summary"):
            st.error(str(last_pipeline["error_summary"])[:300])
        if st.button("View Pipeline", key="studio_pipeline_details"):
            st.session_state["studio_show_pipeline"] = not st.session_state.get("studio_show_pipeline", False)
    if st.session_state.get("studio_show_pipeline"):
        _render_pipeline(dbt, history)

    quality_col, version_col = st.columns([1, 1.08], gap="medium")
    with quality_col:
        with st.container(border=True):
            _render_quality_block(quality, last_pipeline)
    with version_col:
        with st.container(border=True):
            _render_version_block(git, dvc, db, ci, history, dbt, database)

    with st.container(border=True):
        if st.session_state.get("dataops_lab"):
            _render_lab(ci or {"available": False}, git, history)
        else:
            _render_lab_cards(ci, git, history)

    left, right = st.columns([1.45, 1], gap="medium")
    with left:
        with st.container(border=True):
            _render_recent_executions(history)
    with right:
        with st.container(border=True):
            _render_ci_summary()

