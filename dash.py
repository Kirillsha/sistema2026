import streamlit as st
import pandas as pd
import json
import plotly.express as px

st.set_page_config(page_title="Эмоциональный контур", layout="wide", page_icon="🏨")

@st.cache_data
def load_data():
    try:
        with open('data2.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        df = pd.DataFrame(data)
        
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df['family_id'] = df['family_id'].fillna(0).astype(int)
        
        df['tags'] = df['tags'].apply(lambda x: x if isinstance(x, list) else [])
        df['date'] = df['timestamp'].dt.date
        
        return df
    except FileNotFoundError:
        st.error("⚠️ Ошибка: Файл `data2.json` не найден! Убедитесь, что он лежит в папке с `app.py`.")
        st.stop()
    except Exception as e:
        st.error(f"⚠️ Ошибка при чтении JSON: {e}")
        st.stop()

df = load_data()

st.sidebar.header("Фильтры")
segments = st.sidebar.multiselect("Тип гостя", options=df['author_type'].unique(), default=df['author_type'].unique())
touchpoints = st.sidebar.multiselect("Точка контакта", options=df['touchpoint'].unique(), default=df['touchpoint'].unique())

filtered_df = df[
    (df['author_type'].isin(segments)) & 
    (df['touchpoint'].isin(touchpoints))
]

if filtered_df.empty:
    st.warning("По выбранным фильтрам нет данных.")
    st.stop()

st.title("🏨 Дашборд: Эмоциональный контур гостя")
st.markdown("Интерактивный макет для визуализации сбора эмоций (взрослые и дети).")

col1, col2, col3, col4 = st.columns(4)

avg_adult = filtered_df[filtered_df['author_type']=='adult']['emotion_score'].mean()
avg_child = filtered_df[filtered_df['author_type']=='child']['emotion_score'].mean()

col1.metric("Всего отзывов", len(filtered_df))
col2.metric("Средняя эмоция (Взрослые)", round(avg_adult, 1) if pd.notna(avg_adult) else "-")
col3.metric("Средняя эмоция (Дети)", round(avg_child, 1) if pd.notna(avg_child) else "-")
col4.metric("Семей с отзывами", filtered_df[filtered_df['family_id'] != 0]['family_id'].nunique())

st.divider()

col_chart1, col_chart2 = st.columns(2)

with col_chart1:
    st.subheader("Средняя эмоция по точкам контакта")
    chart_data = filtered_df.groupby(['touchpoint', 'author_type'])['emotion_score'].mean().reset_index()
    fig1 = px.bar(
        chart_data, x='touchpoint', y='emotion_score', color='author_type',
        barmode='group', labels={'emotion_score': 'Средний балл', 'touchpoint': 'Точка контакта'},
        color_discrete_map={'adult': '#4C78A8', 'child': '#F58518'},
        text_auto='.1f'
    )
    st.plotly_chart(fig1, width='stretch')

with col_chart2:
    st.subheader("Топ причин (теги)")
    tags_exploded = filtered_df.explode('tags').dropna(subset=['tags'])
    
    if not tags_exploded.empty:
        tag_counts = tags_exploded['tags'].value_counts().reset_index()
        tag_counts.columns = ['tag', 'count']
        
        fig2 = px.bar(
            tag_counts.head(10), x='count', y='tag', orientation='h',
            labels={'count': 'Количество упоминаний', 'tag': 'Причина/Тег'},
            color='count', color_continuous_scale='Blues'
        )
        fig2.update_layout(yaxis={'categoryorder':'total ascending'})
        st.plotly_chart(fig2, width='stretch')
    else:
        st.info("Нет данных с тегами.")

st.divider()
st.subheader("🚨 Требуют внимания (Негативные эмоции)")
st.markdown("Гости, которые поставили низкие оценки. Управляющий должен взять их в работу.")

critical_df = filtered_df[
    ((filtered_df['author_type'] == 'adult') & (filtered_df['emotion_score'] <= 2)) |
    ((filtered_df['author_type'] == 'child') & (filtered_df['emotion_score'] == 1))
]

if not critical_df.empty:
    display_critical = critical_df[['timestamp', 'family_id', 'author_type', 'touchpoint', 'emotion_score', 'text', 'status']].copy()
    
    status_map = {'new': '🔴 Новое', 'in_progress': '🟡 В работе', 'resolved': '🟢 Решено'}
    display_critical['status'] = display_critical['status'].map(status_map)
    
    # Переименовываем для красоты
    display_critical.columns = ['Дата', 'Семья ID', 'Тип гостя', 'Точка контакта', 'Оценка', 'Комментарий', 'Статус']
    
    st.dataframe(display_critical, width='stretch', hide_index=True)
else:
    st.success("✅ Отлично! Нет критически низких оценок.")

st.divider()
st.subheader("👨‍👩‍👧‍👦 Семейный отчет (Связка отзывов)")
st.markdown("Здесь видно, как отличаются впечатления взрослых и детей из одной семьи.")

family_df = filtered_df[filtered_df['family_id'] != 0]

if not family_df.empty:
    pivot_df = family_df.pivot_table(
        index=['family_id', 'touchpoint'], 
        columns='author_type', 
        values='emotion_score', 
        aggfunc='mean'
    ).reset_index()
    
    rename_dict = {}
    if 'adult' in pivot_df.columns:
        rename_dict['adult'] = 'Оценка взрослого (1-5)'
    if 'child' in pivot_df.columns:
        rename_dict['child'] = 'Оценка ребенка (1-3)'
        
    pivot_df = pivot_df.rename(columns=rename_dict)
    
    st.dataframe(pivot_df, width='stretch', hide_index=True)
else:
    st.info("Нет данных с привязкой к семейному профилю (family_id).")

st.divider()
st.subheader("📈 Динамика средних оценок по дням")
st.markdown("Показывает, как меняется настроение гостей в течение недели.")

daily_dynamics = filtered_df.groupby(['date', 'author_type'])['emotion_score'].mean().reset_index()

fig3 = px.line(
    daily_dynamics, x='date', y='emotion_score', color='author_type',
    markers=True,
    labels={'emotion_score': 'Средний балл', 'date': 'Дата', 'author_type': 'Тип гостя'},
    color_discrete_map={'adult': '#4C78A8', 'child': '#F58518'}
)
st.plotly_chart(fig3, width='stretch')

st.divider()
st.subheader("🎁 Награды геймификации")

col_rew1, col_rew2 = st.columns(2)

with col_rew1:
    rewards_count = filtered_df['reward'].value_counts().reset_index()
    rewards_count.columns = ['Тип награды', 'Количество']
    
    rewards_count['Тип награды'] = rewards_count['Тип награды'].replace({
        '10_points': 'Баллы (Взрослые)', 
        'sticker': 'Наклейки (Дети)'
    })
    
    fig4 = px.pie(
        rewards_count, values='Количество', names='Тип награды',
        hole=0.4,
        color_discrete_sequence=['#F58518', '#4C78A8']
    )
    fig4.update_traces(textposition='inside', textinfo='percent+label')
    st.plotly_chart(fig4, width='stretch')

with col_rew2:
    st.info("💡 **Как это работает:**\n\n"
            "1. Гость оставляет эмоцию.\n"
            "2. Бот автоматически начисляет награду (баллы или наклейки).\n"
            "3. Данные о наградах попадают в дашборд.\n\n")

st.divider()
st.subheader("📋 Все записи (Сырые данные)")

columns_to_show = ['timestamp', 'author_type', 'touchpoint', 'emotion_score', 'tags', 'text', 'family_id', 'status', 'reward']
st.dataframe(
    filtered_df[[col for col in columns_to_show if col in filtered_df.columns]],
    width='stretch',
    hide_index=True
)
