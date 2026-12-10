"""Local Streamlit chat for the Polimi study regulations."""

import streamlit as st

from webapp import agent

st.set_page_config(page_title="Polimi Study Plan", page_icon="📚", layout="centered")

st.markdown(
    """
    <style>
    .stApp { background: #f7f8f6; color: #172f30; }
    [data-testid="stMainBlockContainer"] { max-width: 860px; padding-top: 3rem; }
    [data-testid="stSidebar"] { background: #e6eeea; }
    [data-testid="stChatMessage"] {
        background: #ffffff; border: 1px solid #dfe8e3; border-radius: 14px;
        margin: 0.6rem 0; padding: 1rem;
    }
    [data-testid="stChatMessage"] p { color: #172f30; }
    h1 { letter-spacing: -0.035em; color: #173b36; }
    [data-testid="stCaptionContainer"] { color: #526761; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def regulations():
    # Keep one shared corpus and lazy model setup across chat sessions.
    from webapp import polimi_search

    polimi_search.load_corpus()
    return polimi_search


def reset_chat():
    st.session_state.conversation = agent.new_conversation()
    st.session_state.messages = []


def show_message(message):
    with st.chat_message(message["role"]):
        st.text(message["answer"])
        if message.get("action"):
            st.caption(message["action"])
        for source in message.get("sources", []):
            st.caption(f"[{source['number']}] {source['pdf']} · page {source['page']} · {source['section']}")


def ask(question):
    with st.spinner("Searching the regulations…"):
        search = regulations()
        result = agent.respond(
            question, st.session_state.conversation, search.question_scope,
            search.PROGRAMME_NAMES, search.lookup_course, search.search_and_answer,
        )
    st.session_state.messages.append({"role": "assistant", **result})


if "conversation" not in st.session_state:
    reset_chat()

with st.sidebar:
    st.header("Study regulations")
    st.caption("Academic year 2026/27")
    st.write("Computer Science and Engineering · T2A, T2I, T2D")
    st.write("Architecture")
    st.write("Electrical Engineering")
    st.divider()
    st.button("New question", on_click=reset_chat, use_container_width=True)
    programme = st.session_state.conversation["programme"]
    if programme:
        st.caption(f"Current programme · {programme}")

st.title("Polimi Study Plan")
st.write("Ask about course credits, semesters, and programme rules.")
for message in st.session_state.messages:
    show_message(message)

question = st.chat_input("Ask in English or Italian", max_chars=1000)
if not st.session_state.messages:
    st.caption("Try a question")
    examples = [
        "How many credits do I need to graduate?",
        "How many credits is Machine Learning in T2I, and when is it taught?",
    ]
    for example in examples:
        if st.button(example, use_container_width=True):
            question = example

if question and question.strip():
    question = question.strip()
    st.session_state.messages.append({"role": "user", "answer": question})
    show_message(st.session_state.messages[-1])
    try:
        ask(question)
    except (OSError, RuntimeError) as error:
        st.session_state.messages.append({
            "role": "assistant", "answer": f"The local setup could not complete the request. {error}"
        })
    st.rerun()
