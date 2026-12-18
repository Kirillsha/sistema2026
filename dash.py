from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
BOT_DIR = ROOT_DIR / "bot"
DEFAULT_CONFIG_PATH = BOT_DIR / "config" / "bot_config.json"
REFRESH_SECONDS = 5

st.set_page_config(page_title="Эмоциональный контур", layout="wide", page_icon="🏨")


def load_panel_config() -> dict[str, Any]:
    override = os.getenv("BOT_CONFIG_PATH")
    config_path = Path(override).expanduser() if override else DEFAULT_CONFIG_PATH
    try:
        with config_path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Не найден конфиг {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Ошибка JSON в {config_path}: {exc}") from exc


def resolve_db_path(config: dict[str, Any]) -> Path:
    override = os.getenv("FEEDBACK_DB_PATH")
    if override:
        return Path(override).expanduser().resolve()
    raw_path = Path(config["storage"]["sqlite_path"])
    return raw_path.resolve() if raw_path.is_absolute() else (BOT_DIR / raw_path).resolve()


def parse_tags(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed]


def load_feedback(db_path: Path) -> pd.DataFrame:
    if not db_path.exists():
        raise FileNotFoundError(str(db_path))

    connection = sqlite3.connect(db_path, timeout=5.0)
    try:
        connection.execute("PRAGMA query_only = ON")
        df = pd.read_sql_query(
            """
            SELECT
                id, guest_id, family_id, author_type, touchpoint,
                emotion_score, tags, text, timestamp, consent_flag,
                status, reward
            FROM feedback_events
            ORDER BY timestamp, id
            """,
            connection,
        )
    finally:
        connection.close()

    if df.empty:
        return df

    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["family_id"] = pd.to_numeric(df["family_id"], errors="coerce").astype("Int64")
    df["tags"] = df["tags"].apply(parse_tags)
    df["date"] = df["timestamp"].dt.date
    df["text"] = df["text"].fillna("")
    return df


def format_timestamp(value: Any) -> str:
    if pd.isna(value):
        return "—"
    return value.strftime("%d.%m.%Y %H:%M")


def format_family_id(value: Any) -> str:
    if pd.isna(value):
        return "—"
    return str(int(value))


def attach_labels(
    df: pd.DataFrame, config: dict[str, Any]
) -> tuple[pd.DataFrame, dict[str, str], dict[str, str]]:
    data = df.copy()
    branch_labels = {key: str(value) for key, value in config["labels"]["author_type"].items()}
    touchpoint_labels = {key: str(value) for key, value in config["touchpoints"].items()}
    tag_labels = {key: str(value) for key, value in config["tags"].items()}
    reward_labels = {item["id"]: item["label"] for item in config["rewards"].values()}
    status_labels = {key: str(value) for key, value in config["labels"]["status"].items()}

    data["author_label"] = data["author_type"].map(branch_labels).fillna(data["author_type"])
    data["touchpoint_label"] = (
        data["touchpoint"].map(touchpoint_labels).fillna(data["touchpoint"])
    )
    data["reward_label"] = data["reward"].map(reward_labels).fillna(data["reward"])
    data["status_label"] = data["status"].map(status_labels).fillna(data["status"])
    return data, tag_labels, branch_labels


@st.fragment(run_every=f"{REFRESH_SECONDS}s")
def render_dashboard(config: dict[str, Any], db_path: Path) -> None:
    try:
        df = load_feedback(db_path)
    except FileNotFoundError:
        st.error(
            f"⚠️ База данных не найдена: `{db_path}`.\n\n"
            "Запустите один раз `python bot/init_db.py` из корня проекта — "
            "скрипт создаст таблицу и добавит тестовые данные."
        )
        st.stop()
    except Exception as exc:
        st.error(f"⚠️ Не удалось прочитать SQLite: {exc}")
        st.stop()

    if df.empty:
        st.warning("В базе пока нет ни одного отзыва. Пройдите опрос в боте — запись появится здесь.")
        st.stop()

    df, tag_labels, branch_labels = attach_labels(df, config)

    st.title("🏨 Дашборд: Эмоциональный контур гостя")
    st.markdown(
        "Интерактивная панель для визуализации эмоций взрослых и детей. "
        f"Данные читаются из SQLite и обновляются автоматически каждые {REFRESH_SECONDS} секунд."
    )

    st.sidebar.header("Фильтры")
    segment_options = list(df["author_label"].drop_duplicates())
    touchpoint_options = list(df["touchpoint_label"].drop_duplicates())
    segments = st.sidebar.multiselect(
        "Тип гостя",
        options=segment_options,
        default=segment_options,
        key="filter_author_type",
    )
    touchpoints = st.sidebar.multiselect(
        "Точка контакта",
        options=touchpoint_options,
        default=touchpoint_options,
        key="filter_touchpoint",
    )
    st.sidebar.caption(f"Обновление каждые {REFRESH_SECONDS} сек.")

    filtered_df = df[
        df["author_label"].isin(segments) & df["touchpoint_label"].isin(touchpoints)
    ].copy()

    if filtered_df.empty:
        st.warning("По выбранным фильтрам нет данных.")
        st.stop()

    adult_label = branch_labels.get("adult", "adult")
    child_label = branch_labels.get("child", "child")
    status_icons = {"new": "🔴", "in_progress": "🟡", "resolved": "🟢"}
    author_colors = {adult_label: "#4C78A8", child_label: "#F58518"}

    col1, col2, col3, col4 = st.columns(4)
    avg_adult = filtered_df[filtered_df["author_type"] == "adult"]["emotion_score"].mean()
    avg_child = filtered_df[filtered_df["author_type"] == "child"]["emotion_score"].mean()

    col1.metric("Всего отзывов", len(filtered_df))
    col2.metric(
        "Средняя эмоция (взрослые)",
        round(avg_adult, 1) if pd.notna(avg_adult) else "-",
    )
    col3.metric(
        "Средняя эмоция (дети)",
        round(avg_child, 1) if pd.notna(avg_child) else "-",
    )
    col4.metric(
        "Семей с отзывами",
        int(filtered_df["family_id"].dropna().nunique()),
    )

    st.divider()

    col_chart1, col_chart2 = st.columns(2)

    with col_chart1:
        st.subheader("Средняя эмоция по точкам контакта")
        chart_data = (
            filtered_df.groupby(["touchpoint_label", "author_label"])["emotion_score"]
            .mean()
            .reset_index()
        )
        fig1 = px.bar(
            chart_data,
            x="touchpoint_label",
            y="emotion_score",
            color="author_label",
            barmode="group",
            labels={
                "emotion_score": "Средний балл",
                "touchpoint_label": "Точка контакта",
                "author_label": "Тип гостя",
            },
            color_discrete_map=author_colors,
            text_auto=".1f",
        )
        fig1.update_layout(xaxis={"categoryorder": "category ascending"})
        st.plotly_chart(fig1, width="stretch")

    with col_chart2:
        st.subheader("Топ причин (теги)")
        tags_exploded = filtered_df.explode("tags").dropna(subset=["tags"])
        if tags_exploded.empty:
            st.info("Нет данных с тегами.")
        else:
            tag_counts = (
                tags_exploded["tags"].value_counts().reset_index()
            )
            tag_counts.columns = ["tag", "count"]
            tag_counts["tag_label"] = tag_counts["tag"].map(tag_labels).fillna(tag_counts["tag"])
            fig2 = px.bar(
                tag_counts.head(10),
                x="count",
                y="tag_label",
                orientation="h",
                labels={"count": "Количество упоминаний", "tag_label": "Причина / тег"},
                color="count",
                color_continuous_scale="Blues",
            )
            fig2.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig2, width="stretch")

    st.divider()
    st.subheader("🚨 Требуют внимания (негативные эмоции)")
    st.markdown(
        "Гости, которые поставили низкие оценки. Управляющий должен взять их в работу."
    )

    critical_df = filtered_df[
        ((filtered_df["author_type"] == "adult") & (filtered_df["emotion_score"] <= 2))
        | ((filtered_df["author_type"] == "child") & (filtered_df["emotion_score"] == 1))
    ].copy()

    if not critical_df.empty:
        critical_df["status_display"] = critical_df.apply(
            lambda row: f"{status_icons.get(row['status'], '')} {row['status_label']}".strip(),
            axis=1,
        )
        critical_df["timestamp_display"] = critical_df["timestamp"].apply(format_timestamp)
        display_critical = pd.DataFrame(
            {
                "Дата": critical_df["timestamp_display"],
                "Семья ID": critical_df["family_id"].apply(format_family_id),
                "Тип гостя": critical_df["author_label"],
                "Точка контакта": critical_df["touchpoint_label"],
                "Оценка": critical_df["emotion_score"],
                "Комментарий": critical_df["text"],
                "Статус": critical_df["status_display"],
            }
        )
        st.dataframe(display_critical, width="stretch", hide_index=True)
    else:
        st.success("✅ Отлично! Нет критически низких оценок.")

    st.divider()
    st.subheader("👨‍👩‍👧‍👦 Семейный отчёт (связка отзывов)")
    st.markdown(
        "Здесь видно, как отличаются впечатления взрослых и детей из одной семьи."
    )

    family_df = filtered_df[filtered_df["family_id"].notna()]
    if not family_df.empty:
        pivot_df = family_df.pivot_table(
            index=["family_id", "touchpoint_label"],
            columns="author_label",
            values="emotion_score",
            aggfunc="mean",
        ).reset_index()
        rename_dict: dict[str, str] = {}
        if adult_label in pivot_df.columns:
            rename_dict[adult_label] = f"{adult_label} (1–5)"
        if child_label in pivot_df.columns:
            rename_dict[child_label] = f"{child_label} (1–3)"
        pivot_df = pivot_df.rename(columns=rename_dict)
        numeric_columns = [column for column in pivot_df.columns if column not in {"family_id", "touchpoint_label"}]
        pivot_df[numeric_columns] = pivot_df[numeric_columns].round(1)
        pivot_df = pivot_df.rename(
            columns={"family_id": "Семья ID", "touchpoint_label": "Точка контакта"}
        )
        st.dataframe(pivot_df, width="stretch", hide_index=True)
    else:
        st.info(
            "Нет данных с привязкой к семейному профилю (family_id). "
            "Привяжите family_id в боте командой /family."
        )

    st.divider()
    st.subheader("📈 Динамика средних оценок по дням")
    st.markdown("Показывает, как меняется настроение гостей по датам.")

    daily_dynamics = (
        filtered_df.groupby(["date", "author_label"])["emotion_score"]
        .mean()
        .reset_index()
    )
    fig3 = px.line(
        daily_dynamics,
        x="date",
        y="emotion_score",
        color="author_label",
        markers=True,
        labels={
            "emotion_score": "Средний балл",
            "date": "Дата",
            "author_label": "Тип гостя",
        },
        color_discrete_map=author_colors,
    )
    st.plotly_chart(fig3, width="stretch")

    st.divider()
    st.subheader("🎁 Награды геймификации")

    col_rew1, col_rew2 = st.columns(2)
    with col_rew1:
        rewards_count = (
            filtered_df["reward_label"].value_counts().reset_index()
        )
        rewards_count.columns = ["Тип награды", "Количество"]
        fig4 = px.pie(
            rewards_count,
            values="Количество",
            names="Тип награды",
            hole=0.4,
            color_discrete_sequence=["#F58518", "#4C78A8"],
        )
        fig4.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(fig4, width="stretch")

    with col_rew2:
        st.info(
            "💡 **Как это работает:**\n\n"
            "1. Гость оставляет эмоцию.\n"
            "2. Бот автоматически начисляет награду (баллы или наклейки).\n"
            "3. Данные о наградах попадают в дашборд.\n\n"
            "Статусы записей в пилоте меняются только в базе данных; "
            "панель показывает их в режиме просмотра."
        )

    st.divider()
    st.subheader("📋 Все записи (сырые данные)")

    records = filtered_df.copy()
    records["timestamp_display"] = records["timestamp"].apply(format_timestamp)
    records["tags_display"] = records["tags"].apply(
        lambda tags: ", ".join(tag_labels.get(tag, tag) for tag in tags) if tags else "—"
    )
    records["family_display"] = records["family_id"].apply(format_family_id)
    records["status_display"] = records.apply(
        lambda row: f"{status_icons.get(row['status'], '')} {row['status_label']}".strip(),
        axis=1,
    )
    display_records = pd.DataFrame(
        {
            "Дата": records["timestamp_display"],
            "Тип гостя": records["author_label"],
            "Точка контакта": records["touchpoint_label"],
            "Оценка": records["emotion_score"],
            "Теги": records["tags_display"],
            "Комментарий": records["text"],
            "Семья ID": records["family_display"],
            "Статус": records["status_display"],
            "Награда": records["reward_label"],
        }
    )
    st.dataframe(display_records, width="stretch", hide_index=True)


def main() -> None:
    try:
        config = load_panel_config()
        db_path = resolve_db_path(config)
    except Exception as exc:
        st.error(f"⚠️ Ошибка конфигурации панели: {exc}")
        st.stop()
        return

    render_dashboard(config, db_path)


main()
