import streamlit as st
from backend import stream_answer, greeting

st.title("Ask anything")

if "history" not in st.session_state:
    st.session_state.history = [("assistant", greeting())]

for role, text in st.session_state.history:
    st.chat_message(role).write(text)

if q := st.chat_input("Ask me anything..."):
    st.chat_message("user").write(q)
    st.session_state.history.append(("user", q))
    with st.chat_message("assistant"):
        answer = st.write_stream(stream_answer(st.session_state.history))
    st.session_state.history.append(("assistant", answer))