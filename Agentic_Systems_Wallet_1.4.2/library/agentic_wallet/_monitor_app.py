"""Read-only wallet dashboard: presentation over the public wallet query API."""
from datetime import datetime, timedelta
from html import escape
from importlib.resources import files
from zoneinfo import ZoneInfo
import json
import os
import unicodedata

import altair as alt
import pandas as pd
import streamlit as st
import agentic_wallet
from agentic_wallet.errors import NotFoundError

LOGO = files("agentic_wallet").joinpath("assets", "agentic-systems-wallet.png")
STATUS = {"completed": "Completada", "failed": "Con fallos", "exception": "Interrumpida por error",
          "cancelled": "Cancelada", "incomplete": "Sin cierre", "paused": "En pausa"}
KINDS = {"agent": "Agente", "system": "Sistema", "environment": "Entorno"}
st.set_page_config(page_title="Mi wallet · Agentic Systems Wallet", page_icon=str(LOGO),
                   layout="wide", initial_sidebar_state="auto")
st.markdown('''<style>
.stApp{background:#f5f7fc}
[data-testid="stSidebar"]{background:#101d37}
[data-testid="stSidebar"] h3{color:#eef3ff}
[data-testid="stMetric"]{background:#fff;border:1px solid #e1e8f3;border-radius:16px;padding:19px 21px;box-shadow:0 4px 18px #17346a05}
[data-testid="stMetricLabel"]{color:#536783!important;font-size:.84rem}
[data-testid="stMetricValue"]{color:#132b4f;font-weight:650;letter-spacing:-.04em}
h1,h2,h3{color:#142b4b;letter-spacing:-.035em}
h1{font-size:2.7rem!important;font-weight:700!important;margin-bottom:.25rem!important}
h2{font-size:1.45rem!important} h3{font-size:1.13rem!important}
[data-testid="stTabs"] [role="tablist"]{gap:22px}
[data-testid="stTabs"] [role="tab"]{font-weight:550}
[data-testid="stDataFrame"]{border-radius:12px;overflow:hidden}
.block-container{padding-top:4.2rem;padding-bottom:2.5rem;max-width:1460px}
.aw-kicker{font-size:.7rem;color:#446a9f;letter-spacing:.16em;font-weight:700;border-left:3px solid #00bdd7;padding-left:10px;margin-bottom:12px}
.aw-lead{color:#536783;font-size:1.02rem;line-height:1.55;margin:0 0 1.2rem}
.aw-eyebrow{color:#95aaca;font-size:.69rem;letter-spacing:.12em;margin-bottom:4px}
.aw-person{color:#f3f7ff;font-size:1rem;font-weight:650;margin:0 0 3px}
.aw-space{color:#b9c9e0;font-size:.8rem;line-height:1.4;overflow-wrap:anywhere}
.aw-pill{display:inline-block;margin-top:12px;border:1px solid #35516b;border-radius:20px;padding:4px 10px;color:#a4e7e1;font-size:.7rem}
.aw-prose{color:#233b59;line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere;margin:4px 0 16px}
.aw-result{background:#edf5ff;border-left:3px solid #3b75df;border-radius:0 10px 10px 0;padding:16px 18px}
@media(max-width:700px){
 .block-container{padding-top:3.6rem;padding-left:1.1rem;padding-right:1.1rem}
 h1{font-size:2.1rem!important}
 .st-key-wallet_metrics [data-testid="stHorizontalBlock"]{flex-wrap:wrap;gap:10px}
 .st-key-wallet_metrics [data-testid="stColumn"]{min-width:calc(50% - 10px)!important;flex:1 1 calc(50% - 10px)!important}
 [data-testid="stMetric"]{padding:14px 12px;border-radius:12px}
 [data-testid="stMetricValue"]{font-size:1.9rem}
}
</style>''', unsafe_allow_html=True)


def number(value):
    return "—" if value is None else f"{value:,.0f}".replace(",", " ")


def name_label(value):
    return str(value or "Sin nombre").replace("_", " ")


def state_label(value):
    return STATUS.get(value, value or "Sin estado registrado")


def kind_label(value):
    return KINDS.get(value, value or "Sin tipo")


def normalized(value):
    value = unicodedata.normalize("NFKD", str(value))
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.replace("_", " ").casefold().split())


def field_label(value):
    return str(value).replace("_", " ").capitalize()


def prose(value, *, highlight=False):
    # Stored outputs are data. Escape HTML rather than interpreting their markup.
    style = "aw-prose aw-result" if highlight else "aw-prose"
    st.markdown(f'<div class="{style}">{escape(str(value))}</div>', unsafe_allow_html=True)


def render_data(value):
    if value is None:
        st.caption("No hay un valor guardado para este campo.")
    elif (isinstance(value, (dict, list)) and not value) or value == "":
        st.code(json.dumps(value, ensure_ascii=False), language="json")
    elif isinstance(value, dict):
        fields = []
        for key, item in value.items():
            if isinstance(item, (dict, list)) or item is None:
                continue
            if isinstance(item, str) and (len(item) > 72 or "\n" in item):
                st.caption(field_label(key))
                prose(item, highlight=True)
            else:
                label = "Sí" if item is True else "No" if item is False else '""' if item == "" else str(item)
                fields.append({"Dato": field_label(key), "Valor": label})
        if fields:
            st.dataframe(fields, hide_index=True, width="stretch")
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                st.markdown("**" + field_label(key) + "**")
                render_data(item)
    elif isinstance(value, list):
        for index, item in enumerate(value, 1):
            if len(value) > 1:
                st.caption(f"Registro {index}")
            render_data(item)
    else:
        prose(value)


def participants_dot(participants):
    lines = ['digraph activity {', 'rankdir=LR;',
             'graph [bgcolor="transparent",pad="0.15",nodesep="0.3",ranksep="0.55"];',
             'node [shape=box,style="rounded,filled",color="#b5c9e8",fontname="Helvetica",fontsize=11,margin="0.16,0.11"];',
             'edge [color="#91aaca",arrowsize=0.7];']
    ids = {p["id"] for p in participants}
    for participant in participants:
        kind = participant.get("kind")
        label = f"{name_label(participant.get('name'))}\n{kind_label(kind)} · {state_label(participant.get('status'))}"
        fill = {"environment": "#142b4b", "system": "#e9f0ff", "agent": "#eaf8fa"}.get(kind, "#f2f5fb")
        font = "#ffffff" if kind == "environment" else "#183653"
        color = "#db8955" if participant.get("status") in {"failed", "exception"} else "#b5c9e8"
        lines.append(json.dumps(participant["id"]) + ' [label=' + json.dumps(label, ensure_ascii=False)
                     + f',fillcolor="{fill}",fontcolor="{font}",color="{color}"];')
        if participant.get("parent_id") in ids:
            lines.append(json.dumps(participant["parent_id"]) + " -> " + json.dumps(participant["id"]) + ";")
    return "\n".join(lines + ["}"])


def read_selection(wallet, filters, search=""):
    for attempt in range(2):
        page = wallet.history(limit=200, **filters)
        items = list(page)
        while page.has_more:
            page = page.next_page()
            items.extend(page)
        query = normalized(search)
        if query:
            items = [item for item in items if query in normalized(item.name) or query in normalized(item.id)]
        try:
            return items, wallet.usage(run_ids=[item.id for item in items])
        except NotFoundError:
            if attempt:
                raise


def reset_filters():
    st.session_state.update(period="Todo el histórico", status_filter="Todos", name_filter="")


def history_frame(items, zone, *, identifiers=True):
    rows = []
    for item in items:
        row = {"Fecha": datetime.fromisoformat(item.started_at.replace("Z", "+00:00")).astimezone(zone).strftime("%d/%m/%Y · %H:%M"),
               "Ejecución": name_label(item.name), "Tipo": kind_label(item.kind), "Estado": state_label(item.status),
               "Tokens": item.total_tokens, "Llamadas al modelo": item.model_requests}
        if identifiers:
            row["ID"] = item.id
        rows.append(row)
    return pd.DataFrame(rows)


def activity_charts(frame):
    daily = frame.groupby("día").size().rename("ejecuciones").reset_index()
    daily["fecha"] = pd.to_datetime(daily["día"]).dt.strftime("%d/%m/%y")
    chart = alt.Chart(daily).mark_bar(size=26, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color="#3b6fe2").encode(
        x=alt.X("fecha:O", sort=daily["fecha"].tolist(), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("ejecuciones:Q", title=None, axis=alt.Axis(tickMinStep=1)),
        tooltip=[alt.Tooltip("día:N", title="Fecha local"), alt.Tooltip("ejecuciones:Q", title="Ejecuciones")],
    ).properties(height=205).configure_view(stroke=None)
    counts = frame["kind"].fillna("sin tipo").map(kind_label).value_counts().rename_axis("tipo").reset_index(name="ejecuciones")
    ring = alt.Chart(counts).mark_arc(innerRadius=54, outerRadius=79, cornerRadius=3).encode(
        theta=alt.Theta("ejecuciones:Q"),
        color=alt.Color("tipo:N", title=None, scale=alt.Scale(range=["#3b6fe2", "#00a9bc", "#8c8ae8"]),
                        legend=alt.Legend(orient="right", labelFontSize=12)),
        tooltip=[alt.Tooltip("tipo:N", title="Tipo"), alt.Tooltip("ejecuciones:Q", title="Ejecuciones")],
    ).properties(height=205).configure_view(stroke=None)
    return chart, ring


def dashboard():
    try:
        wallet = agentic_wallet.open(s3=os.environ.get("AGENTIC_WALLET_MONITOR_S3"),
                                     path=os.environ.get("AGENTIC_WALLET_MONITOR_PATH"),
                                     timezone=os.environ.get("AGENTIC_WALLET_MONITOR_TIMEZONE"))
        expected = os.environ.get("AGENTIC_WALLET_MONITOR_EXPECTED_SCOPE")
        if expected:
            actual = {"location": wallet.location, "person": wallet.identity.person,
                      "domain": wallet.identity.domain, "space": wallet.identity.space}
            if json.loads(expected) != actual:
                st.error("La identidad de esta sesión no coincide con la wallet. Vuelve a abrir el monitor desde tu notebook.")
                st.stop()
    except Exception as error:
        st.title("Mi wallet")
        st.error("No pudimos abrir tu wallet. Revisa la configuración o vuelve a abrir el monitor desde tu notebook.")
        with st.expander("Ver detalle técnico"):
            st.text(f"{type(error).__name__}: {error}")
        st.stop()
    zone = ZoneInfo(wallet.timezone)
    with st.sidebar:
        st.image(str(LOGO), width=168)
        st.caption("TU MEMORIA DE ACTIVIDAD")
        st.markdown(f'<div class="aw-eyebrow">MI WALLET</div><div class="aw-person">{escape(wallet.identity.person)}</div>'
                    f'<div class="aw-space">Space · {escape(wallet.identity.space)}</div><span class="aw-pill">Solo consulta</span>',
                    unsafe_allow_html=True)
        st.divider()
        st.markdown("### Explorar")
        period = st.selectbox("Período", ["Todo el histórico", "Últimos 7 días", "Últimos 30 días", "Elegir fechas"], key="period")
        filters = {}
        if period.startswith("Últimos"):
            days = 7 if "7" in period else 30
            filters["since"] = (datetime.now(zone).date() - timedelta(days=days - 1)).isoformat()
        elif period == "Elegir fechas":
            today = datetime.now(zone).date()
            dates = st.date_input("Desde / hasta", value=(today - timedelta(days=7), today), key="dates")
            if len(dates) != 2:
                st.info("Selecciona el inicio y el final del período.")
                st.stop()
            filters.update(since=dates[0].isoformat(), until=(dates[1] + timedelta(days=1)).isoformat())
        state = st.selectbox("Estado", ["Todos", "completed", "failed", "exception", "cancelled", "incomplete"],
                             format_func=lambda value: "Todos los estados" if value == "Todos" else state_label(value), key="status_filter")
        if state != "Todos":
            filters["status"] = state
        search = st.text_input("Buscar una ejecución", placeholder="Nombre o ID", key="name_filter")
        refresh = st.button("Actualizar", width="stretch", key="refresh", type="primary")
        with st.expander("Acerca de esta wallet"):
            st.caption("La vista se actualiza cuando lo solicitas. Consultarla no ejecuta agentes ni modifica tus registros.")
            st.caption("Zona horaria: " + wallet.timezone)
            st.caption("Ubicación de la memoria")
            st.text(wallet.location)
    st.markdown('<div class="aw-kicker">AGENTIC SYSTEMS WALLET</div>', unsafe_allow_html=True)
    st.title("Mi wallet")
    st.markdown('<div class="aw-lead">Encuentra lo que ejecutaste y recupera sus resultados.</div>', unsafe_allow_html=True)
    key = (wallet.location, wallet.timezone, json.dumps(filters, sort_keys=True), normalized(search))
    if refresh or st.session_state.get("snapshot_key") != key:
        try:
            with st.spinner("Recuperando tu actividad…"):
                items, usage = read_selection(wallet, filters, search)
            st.session_state.update(snapshot_key=key, snapshot_items=items, snapshot_usage=usage,
                                    refreshed_at=datetime.now(zone).strftime("%d/%m/%Y · %H:%M"))
        except Exception as error:
            st.error("No pudimos actualizar la vista. Tu actividad guardada no se ha modificado.")
            with st.expander("Ver detalle técnico"):
                st.text(f"{type(error).__name__}: {error}")
            st.stop()
    items = st.session_state.snapshot_items
    usage = st.session_state.snapshot_usage
    st.caption(f"{period} · Última consulta: {st.session_state.refreshed_at}")
    unfinished = sum(item.status in {"failed", "exception", "cancelled", "incomplete", "paused"} for item in items)
    with st.container(key="wallet_metrics"):
        cols = st.columns(4)
        values = [("Ejecuciones", len(items), "Cada ejecución incluye el trabajo de sus participantes."),
                  ("Tokens registrados", usage.total_tokens, "Suma de entrada y salida cuando el proveedor informa el consumo."),
                  ("Llamadas al modelo", usage.model_requests, "Invocaciones de inferencia registradas; no incluye las Tools locales."),
                  ("Sin completar", unfinished, "Ejecuciones con fallos, canceladas, en pausa o sin cierre registrado.")]
        for col, (label, value, help_text) in zip(cols, values):
            col.metric(label, number(value), help=help_text)
    if not items:
        filtered = bool(filters or normalized(search))
        st.subheader("No hay coincidencias" if filtered else "Tu wallet está lista para empezar")
        st.info("Prueba otro período, cambia el estado o borra la búsqueda." if filtered else
                "Cuando ejecutes un Agent, un System o un Environment con la wallet activa, sus resultados aparecerán aquí.")
        if filtered:
            st.button("Restablecer filtros", on_click=reset_filters, key="reset_filters")
        else:
            st.caption("Vuelve al notebook para generar tu primera ejecución y después pulsa Actualizar.")
        return
    summary, history, consumption = st.tabs(["Resumen", "Histórico", "Consumo"])
    frame = pd.DataFrame([item.to_dict() for item in items])
    frame["día"] = pd.to_datetime(frame["started_at"], utc=True).dt.tz_convert(wallet.timezone).dt.strftime("%Y-%m-%d")
    with summary:
        left, right = st.columns([1.5, 1])
        daily, kinds = activity_charts(frame)
        with left:
            with st.container(border=True):
                st.subheader("Tu actividad en el tiempo")
                st.altair_chart(daily, width="stretch")
        with right:
            with st.container(border=True):
                st.subheader("Qué has ejecutado")
                st.altair_chart(kinds, width="stretch")
        st.subheader("Actividad reciente")
        st.dataframe(history_frame(items[:5], zone, identifiers=False), hide_index=True, width="stretch")
        st.caption("Las últimas cinco ejecuciones de esta selección. Abre una más abajo para recuperar su resultado.")
    with history:
        st.subheader("Tu histórico")
        table = history_frame(items, zone)
        st.dataframe(table, hide_index=True, width="stretch")
        st.download_button("Descargar CSV", table.to_csv(index=False).encode("utf-8"), "agentic_wallet_history.csv", "text/csv", key="csv")
        st.caption("Cada fila reúne una ejecución y el trabajo de sus participantes.")
    with consumption:
        st.subheader("Entiende tu consumo")
        st.caption("Datos de las ejecuciones incluidas en los filtros actuales.")
        c1, c2, c3 = st.columns(3)
        c1.metric("Tokens de entrada", number(usage.input_tokens))
        c2.metric("Tokens de salida", number(usage.output_tokens))
        c3.metric("Tokens totales", number(usage.total_tokens))
        numeric = frame[["name", "total_tokens", "model_requests"]].copy()
        numeric[["total_tokens", "model_requests"]] = numeric[["total_tokens", "model_requests"]].apply(pd.to_numeric, errors="coerce")
        grouped = numeric.groupby("name")[["total_tokens", "model_requests"]].sum(min_count=1)
        grouped.index = [name_label(value) for value in grouped.index]
        st.dataframe(grouped.rename(columns={"total_tokens": "Tokens", "model_requests": "Llamadas al modelo"}), width="stretch")
        known = grouped["total_tokens"].dropna()
        if not known.empty:
            st.bar_chart(known, color="#3b6fe2", horizontal=True, height=240)
        with st.expander("Cómo leer estos datos"):
            st.write("El total de cada ejecución ya incluye a sus participantes. Así evitamos contar dos veces el mismo consumo.")
            st.write("Un entorno puede procesar varios registros. Ten en cuenta el tamaño del lote al comparar sus totales con los de una sola ejecución.")
            st.caption("Los tokens son uso registrado. Esta vista no calcula una factura de AWS.")
        with st.expander("Contadores técnicos"):
            st.metric("Requests del SDK", number(usage.sdk_requests))
            st.caption("Este contador puede incluir operaciones locales. Las llamadas al modelo se muestran por separado.")
            if st.button("Ver reservas de intentos", key="reservations"):
                raw = wallet.usage().to_dict()["reservations"]
                if raw:
                    st.dataframe([{"Presupuesto": key, "Intentos reservados": value} for key, value in raw.items()], hide_index=True, width="stretch")
                else:
                    st.info("No hay reservas registradas.")
                st.caption("Reservas de todo el histórico, sin aplicar los filtros. Pueden incluir fallos y no se atribuyen a una ejecución concreta.")
    st.divider()
    st.subheader("Explora una ejecución")
    by_id = {item.id: item for item in items}
    selected = st.selectbox("Ejecución", list(by_id),
                            format_func=lambda key: f"{name_label(by_id[key].name)} · {state_label(by_id[key].status)} · {key[-8:]}", key="execution_id")
    try:
        detail = wallet.execution(selected)
    except NotFoundError:
        st.info("Esta ejecución cambió desde la última consulta. Pulsa Actualizar para recuperar su estado actual.")
        return
    st.caption(f"{kind_label(detail.kind)} · {state_label(detail.status)}")
    result, activity_tab, evidence_tab = st.tabs(["Resultado", "Actividad", "Datos originales"])
    with result:
        left, right = st.columns([1, 1.3])
        with left:
            st.markdown("#### Datos de entrada")
            render_data(detail.input)
        with right:
            st.markdown("#### Resultado guardado")
            output = detail.output
            if detail.kind == "environment" and isinstance(output, dict) and "outputs" in output:
                output = output["outputs"]
            render_data(output)
        if not detail.evidence().get("ok", True):
            st.error("La ejecución no se completó. El fallo quedó registrado para que puedas revisarlo.")
            render_data(detail.evidence().get("errors"))
        with st.expander("Identificadores y origen"):
            st.text("Nombre registrado: " + detail.name)
            st.text("ID: " + detail.id)
            st.text("Registro S3: " + detail.source)
    with activity_tab:
        activity = detail.activity()
        st.markdown("#### Quién participó")
        if activity["participants"]:
            st.graphviz_chart(participants_dot(activity["participants"]), width="stretch",
                              height=max(340, min(920, len(activity["participants"]) * 68)))
        st.caption("El grafo muestra cómo se relacionan los participantes. Puedes ampliarlo para revisar el detalle.")
        if activity["participants"]:
            with st.expander("Ver consumo por participante"):
                st.dataframe([{"Participante": name_label(p["name"]), "Tipo": kind_label(p["kind"]), "Estado": state_label(p["status"]),
                               "Tokens": p["total_tokens"], "Llamadas al modelo": p["model_requests"]} for p in activity["participants"]],
                             hide_index=True, width="stretch")
                st.caption("Estos valores ya están incluidos en el consumo de la ejecución; no se vuelven a sumar.")
        st.markdown("#### Mensajes de los agentes")
        if not activity["messages"]:
            st.caption("No se guardaron mensajes de modelo en esta ejecución.")
        for index, message in enumerate(activity["messages"], 1):
            with st.expander(f"{index}. {name_label(message.get('owner') or 'Agente')}", expanded=len(activity["messages"]) <= 3):
                st.caption("RECIBIÓ")
                render_data(message["input"])
                st.caption("RESPONDIÓ")
                render_data(message["output"])
        st.markdown("#### Tools utilizadas")
        if not activity["tools"]:
            st.caption("No se registraron llamadas a Tools en esta ejecución.")
        for index, tool in enumerate(activity["tools"], 1):
            with st.expander(f"{index}. {name_label(tool['name'])} · {'Completada' if tool['ok'] else 'Con error'}"):
                if tool.get("owner"):
                    st.caption("Participante: " + name_label(tool["owner"]))
                left, right = st.columns(2)
                with left:
                    st.caption("ENTRADA")
                    render_data(tool["input"])
                with right:
                    st.caption("RESULTADO")
                    render_data(tool["output"])
                if tool["error"]:
                    render_data(tool["error"])
        st.markdown("#### Skills disponibles")
        if activity["skills"]:
            st.dataframe([{"Participante": name_label(s["owner_name"]), "Skill": name_label(s["skill_name"]),
                           "Tools": ", ".join(name_label(tool) for tool in s["tools"])} for s in activity["skills"]], hide_index=True, width="stretch")
        else:
            st.caption("Este registro no incluye declaraciones de Skills.")
        st.caption("Las Skills indican capacidades declaradas. Las Tools anteriores muestran qué se ejecutó.")
        with st.expander("Consultar conexiones declaradas"):
            for graph in activity["graphs"]:
                st.markdown("**" + name_label(graph["owner_name"]) + "**")
                st.code("\n".join(f"{a} → {b}" for a, b in graph["edges"]), language=None)
            st.caption("Las conexiones describen la estructura del grafo; no son una línea de tiempo medida.")
    with evidence_tab:
        st.caption("Consulta o descarga la evidencia completa tal como quedó guardada.")
        st.download_button("Descargar JSON", json.dumps(detail.evidence(), ensure_ascii=False, indent=2),
                           f"{detail.id}.json", "application/json", key="json")
        with st.expander("Ver evidencia completa (JSON)"):
            st.json(detail.evidence())
        st.caption("Origen: " + detail.source)
    st.divider()
    st.caption("Agentic Systems Wallet · Tu memoria de actividad")


if __name__ == "__main__":
    dashboard()
