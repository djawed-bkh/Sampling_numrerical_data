import csv
import io
import json
import os

import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

API = os.getenv("SAMPLER_API", "http://localhost:8000")
st.set_page_config(page_title="Interval Sampling", layout="wide")
header, settings = st.columns([5, 1], vertical_alignment="center")
language = settings.radio(
    "Langue / Language", ["Français", "English"], horizontal=True, key="language"
)


def label(fr, en):
    return fr if language == "Français" else en


def api(method, path, **kwargs):
    response = requests.request(method, f"{API}{path}", timeout=15, **kwargs)
    if not response.ok:
        raise ValueError(response.json().get("detail", response.reason))
    return response.json()


def load(path, name, **kwargs):
    st.session_state.dataset = {**api("POST", path, **kwargs), "name": name}
    st.session_state.pop("job", None)


METHODS = {
    "fips": "FIPS",
    "hfips": "HFIPS",
    "random_covered": label("Aléatoire avec couverture", "Random with coverage"),
    "random_unrestricted": label(
        "Aléatoire sans garantie de couverture", "Random without coverage guarantee"
    ),
    "cfips": "CFIPS",
    "fips_rejection": label("FIPS avec rejet", "FIPS with rejection"),
    "random_rejection": label("Aléatoire avec rejet", "Random with rejection"),
}
OPERATORS = {
    "INCLUDE": label("Contient", "Contains"),
    "EXCLUDE": label("Exclut", "Excludes"),
    "GT": label("Borne inférieure >", "Lower bound >"),
    "GTE": label("Borne inférieure ≥", "Lower bound ≥"),
    "LT": label("Borne supérieure <", "Upper bound <"),
    "LTE": label("Borne supérieure ≤", "Upper bound ≤"),
}
STATUS = {
    "queued": label("En file", "Queued"),
    "running": label("En cours", "Running"),
    "succeeded": label("Terminé", "Complete"),
    "failed": label("Échec", "Failed"),
    "timed_out": label("Temps maximal dépassé", "Timed out"),
}

with header:
    st.title(label("Échantillonnage de motifs en intervalles", "Interval pattern sampling"))
    st.markdown(
        label(
            "Explorez des données numériques en tirant et en comparant des motifs.",
            "Explore numerical data by sampling and comparing interval patterns.",
        )
    )

with st.container(border=True, key="data_source"):
    st.subheader(label("Données", "Data"), anchor=False)
    source = st.segmented_control(
        label("Source des données", "Data source"),
        ["example", "csv", "sqlite", "postgres"],
        default="example",
        format_func={
            "csv": "CSV",
            "sqlite": "SQLite",
            "postgres": "PostgreSQL",
            "example": label("Exemples", "Examples"),
        }.get,
        key="source",
    )
    try:
        if source == "csv":
            file = st.file_uploader("CSV", type=["csv"], key="csv")
            separator = st.selectbox(
                label("Séparateur", "Delimiter"),
                [",", ";", "\t"],
                format_func=lambda value: "TAB" if value == "\t" else value,
            )
            if st.button(label("Charger le CSV", "Load CSV"), disabled=file is None) and file:
                load(
                    "/datasets/csv",
                    file.name,
                    files={"file": (file.name, file.getvalue())},
                    data={"delimiter": separator},
                )
        elif source == "example":
            available = api("GET", "/examples")
            descriptions = {
                "Iris": label("Dimensions des fleurs", "Flower measurements"),
                "Glass": label("Composition du verre", "Glass composition"),
                "Yacht": label("Mesures hydrodynamiques", "Hydrodynamic measurements"),
            }
            if not available:
                st.info(label("Importez un CSV pour commencer.", "Upload a CSV to get started."))
            else:
                for column, name in zip(st.columns(len(available)), available):
                    with column.container(border=True):
                        st.caption(descriptions.get(name, name))
                        if st.button(name, width="stretch"):
                            load(f"/datasets/examples/{name}", name)
        elif source in {"sqlite", "postgres"}:
            file = (
                st.file_uploader("SQLite", type=["sqlite", "sqlite3", "db"])
                if source == "sqlite"
                else None
            )
            files = {"file": (file.name, file.getvalue())} if file else None
            sql_key = (source, file.file_id if file else None)
            if st.session_state.get("sql_key") != sql_key:
                st.session_state.pop("tables", None)
                st.session_state.sql_key = sql_key
            if st.button(
                label("Lister les tables", "List tables"), disabled=source == "sqlite" and not file
            ):
                st.session_state.tables = api("POST", "/sql/tables", files=files)
            if st.session_state.get("tables"):
                table = st.selectbox(label("Table", "Table"), st.session_state.tables)
                if st.button(label("Charger la table", "Load table")):
                    load("/datasets/sql", table, files=files, data={"table": table})
    except (requests.RequestException, ValueError) as error:
        st.error(str(error))

dataset = st.session_state.get("dataset")
if not dataset:
    st.stop()

with st.container(border=True, key="sampling_setup"):
    st.subheader(label("Configuration du tirage", "Sampling setup"), anchor=False)
    name = dataset.get("name", "")
    row_count = dataset["rows"]
    column_count = len(dataset["columns"])
    st.caption(
        f"{name} · "
        + label(
            f"{row_count} lignes · {column_count} colonnes",
            f"{row_count} rows · {column_count} columns",
        )
    )
    attributes = st.multiselect(
        label("Attributs numériques", "Numeric attributes"),
        dataset["columns"],
        default=[column for column in dataset["columns"] if column != "species"][:2],
        key=f"attributes_{dataset['id']}",
        max_selections=12,
    )
    compare = st.toggle(label("Comparer des méthodes", "Compare methods"))
    if compare:
        methods = st.multiselect(
            label("Méthodes", "Methods"),
            list(METHODS),
            default=["fips", "hfips"],
            format_func=METHODS.get,
        )
    else:
        methods = [
            st.selectbox(label("Méthode", "Method"), list(METHODS)[:5], format_func=METHODS.get)
        ]
    count = st.number_input(label("Nombre de motifs", "Number of patterns"), 1, 500, 100)
    with st.expander(
        label("Reproductibilité et normalisation", "Reproducibility and normalization")
    ):
        left, right = st.columns(2, vertical_alignment="center")
        seed = left.number_input(label("Graine", "Seed"), -(2**31), 2**31 - 1, 28)
        normalize = right.checkbox(
            label("Normaliser les attributs (min–max)", "Normalize attributes (min–max)")
        )
    constraints = []
    if attributes and set(methods) & {"cfips", "fips_rejection", "random_rejection"}:
        with st.expander(
            label("Contraintes sur les intervalles", "Interval constraints"), expanded=True
        ):
            size = st.number_input(
                label("Nombre de contraintes", "Number of constraints"), 0, 24, 0
            )
            for index in range(size):
                first, second, third = st.columns(3)
                constraints.append(
                    {
                        "attribute": first.selectbox(
                            label("Attribut", "Attribute"), attributes, key=f"att{index}"
                        ),
                        "operator": second.selectbox(
                            label("Opérateur", "Operator"),
                            list(OPERATORS),
                            format_func=OPERATORS.get,
                            key=f"op{index}",
                        ),
                        "value": third.number_input(
                            label("Valeur", "Value"), key=f"value{index}", format="%.8g"
                        ),
                    }
                )

    if st.button(
        label("Lancer le tirage", "Run sampling"),
        type="primary",
        disabled=not attributes or not methods or st.session_state.get("polling", False),
    ):
        try:
            job = api(
                "POST",
                f"/datasets/{dataset['id']}/jobs",
                json={
                    "methods": methods,
                    "attributes": attributes,
                    "sample_count": count,
                    "seed": seed,
                    "normalize": normalize,
                    "constraints": constraints,
                },
            )
            st.session_state.job = job["id"]
        except (requests.RequestException, ValueError) as error:
            st.error(str(error))


def display(result):
    title = label("Résultats du tirage", "Sampling results")
    if len(result["methods"]) > 1:
        title = label("Résultats comparatifs", "Comparison results")
    st.subheader(title, anchor=False)
    names = result["attributes"]
    summaries, records = [], []
    for method, run in result["methods"].items():
        if "error" in run:
            st.error(f"{METHODS[method]} · {run['error']}")
            continue
        patterns = run["patterns"]
        if not run["complete"]:
            st.warning(
                f"{METHODS[method]} · "
                + label("Limite de tentatives atteinte", "Attempt limit reached")
            )
        covers = [sum(1 << index for index in pattern["coverage"]) for pattern in patterns]
        jaccard = [
            (first & second).bit_count() / (first | second).bit_count() if first | second else 1.0
            for index, first in enumerate(covers)
            for second in covers[:index]
        ]
        summaries.append(
            {
                label("Méthode", "Method"): METHODS[method],
                label("Motifs", "Patterns"): len(patterns),
                label("Préparation (ms)", "Preparation (ms)"): run["preparationNanos"] / 1e6,
                label("ms par motif accepté", "ms per accepted pattern"): run["drawNanos"]
                / 1e6
                / len(patterns)
                if patterns
                else None,
                label("Part distincte", "Distinct share"): len(
                    {tuple(pattern["bounds"]) for pattern in patterns}
                )
                / len(patterns)
                if patterns
                else None,
                label("Jaccard moyen", "Mean Jaccard"): sum(jaccard) / len(jaccard)
                if jaccard
                else None,
                label("Taux de rejet", "Rejection rate"): run["rejections"] / run["attempts"]
                if run["rejections"] is not None and run["attempts"]
                else None,
            }
        )
        for pattern in patterns:
            record = {
                "method": method,
                "frequency": pattern["frequency"],
                "volume": pattern["volume"],
                "coverage": len(pattern["coverage"]),
            }
            for index, name in enumerate(names):
                record[f"lower:{name}"], record[f"upper:{name}"] = pattern["bounds"][
                    2 * index : 2 * index + 2
                ]
            records.append(record)
    metric_labels = [
        label("Part distincte", "Distinct share"),
        label("Jaccard moyen", "Mean Jaccard"),
        label("Taux de rejet", "Rejection rate"),
    ]
    formatting = {name: st.column_config.NumberColumn(format="percent") for name in metric_labels}
    st.dataframe(summaries, hide_index=True, column_config=formatting)
    if not records:
        return
    if result["normalized"]:
        st.caption(
            label(
                "Hypervolumes calculés dans l’espace normalisé.",
                "Volumes measured in normalized space.",
            )
        )
    measures = {
        "frequency": label("Fréquence", "Frequency"),
        "volume": label("Hypervolume", "Hypervolume"),
        "coverage": label("Couverture", "Coverage"),
    }
    projection, distribution, patterns = st.tabs(
        [
            label("Projection", "Projection"),
            label("Distributions", "Distributions"),
            label("Motifs et exports", "Patterns and exports"),
        ]
    )
    with projection:
        if len(names) >= 2:
            left, right, third = st.columns(3)
            x = left.selectbox(label("Axe X", "X axis"), names)
            y = right.selectbox(label("Axe Y", "Y axis"), [name for name in names if name != x])
            method = third.selectbox(
                label("Motifs projetés", "Projected patterns"),
                list(dict.fromkeys(row["method"] for row in records)),
                format_func=METHODS.get,
            )
            limit = st.slider(
                label("Motifs affichés au maximum", "Maximum patterns shown"), 5, 60, 25, step=5
            )
            ix, iy = names.index(x), names.index(y)
            fig = go.Figure(
                go.Scattergl(
                    x=[row[ix] for row in result["rows"]],
                    y=[row[iy] for row in result["rows"]],
                    mode="markers",
                    marker={"size": 6, "opacity": 0.45},
                    name=label("Observations", "Observations"),
                )
            )
            for row in [row for row in records if row["method"] == method][:limit]:
                x0, x1 = row[f"lower:{x}"], row[f"upper:{x}"]
                y0, y1 = row[f"lower:{y}"], row[f"upper:{y}"]
                if x0 == x1 and y0 == y1:
                    fig.add_trace(
                        go.Scatter(
                            x=[x0],
                            y=[y0],
                            mode="markers",
                            marker={"color": "#275d98", "symbol": "circle-open", "size": 10},
                            showlegend=False,
                        )
                    )
                else:
                    fig.add_shape(
                        type="rect",
                        x0=x0,
                        x1=x1,
                        y0=y0,
                        y1=y1,
                        line={"color": "#275d98", "width": 1},
                    )
            fig.update_layout(xaxis_title=x, yaxis_title=y)
            st.plotly_chart(fig)
        else:
            st.info(
                label(
                    "Sélectionnez deux attributs pour afficher une projection.",
                    "Select two attributes to display a projection.",
                )
            )
    with distribution:
        metric = st.selectbox(
            label("Distribution", "Distribution"), list(measures), format_func=measures.get
        )
        st.plotly_chart(
            px.histogram(
                {
                    metric: [row[metric] for row in records],
                    "method": [METHODS[row["method"]] for row in records],
                },
                x=metric,
                color="method",
                barmode="overlay",
                opacity=0.65,
                color_discrete_sequence=["#275d98", "#c26935", "#277966", "#9158a0", "#ac8619"],
                labels={metric: measures[metric], "method": label("Méthode", "Method")},
            ).update_yaxes(title=label("Motifs", "Patterns"))
        )
    with patterns:
        column_labels = {"method": label("Méthode", "Method"), **measures}
        for name in names:
            column_labels[f"lower:{name}"] = label(f"Min. · {name}", f"Lower · {name}")
            column_labels[f"upper:{name}"] = label(f"Max. · {name}", f"Upper · {name}")
        table = [{**row, "method": METHODS[row["method"]]} for row in records]
        st.dataframe(table, hide_index=True, column_config=column_labels)
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
        left, right = st.columns(2)
        left.download_button(
            label("Exporter CSV", "Download CSV"),
            buffer.getvalue(),
            "patterns.csv",
            "text/csv",
            on_click="ignore",
        )
        export = {key: value for key, value in result.items() if key != "rows"}
        right.download_button(
            label("Exporter JSON", "Download JSON"),
            json.dumps(export),
            "patterns.json",
            "application/json",
            on_click="ignore",
        )


@st.fragment(run_every=1 if st.session_state.get("polling") else None)
def results():
    key = st.session_state.get("job")
    if not key:
        return
    try:
        job = api("GET", f"/jobs/{key}")
    except (requests.RequestException, ValueError) as error:
        st.error(str(error))
        return
    active = job["status"] in {"queued", "running"}
    if active != st.session_state.get("polling", False):
        st.session_state.polling = active
        st.rerun()
    if active:
        st.info(STATUS[job["status"]])
    elif job["status"] == "succeeded":
        display(job["result"])
    else:
        st.error(f"{STATUS[job['status']]} · {job['error']}")


results()
