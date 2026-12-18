

import streamlit as st
from datetime import datetime

st.set_page_config(
    page_title="University AI Assistant",
    page_icon="🎓",
    layout="wide"
)

# Initial budget settings
AZURE_MONTHLY_LIMIT = 25.00
CLAUDE_MONTHLY_LIMIT = 6.00
DAILY_LIMIT = 5.00

st.title("🎓 University AI Assistant")
st.caption("Your personal AI workspace for university, coding and projects.")

# Session state
if "messages" not in st.session_state:
    st.session_state.messages = []

if "provider" not in st.session_state:
    st.session_state.provider = "Azure"

if "usage" not in st.session_state:
    st.session_state.usage = {
        "azure": 0.0,
        "claude": 0.0,
        "daily": 0.0
    }

# Sidebar
with st.sidebar:
    st.title("⚙️ Settings")

    provider = st.selectbox(
        "AI Provider",
        ["Azure", "Claude"],
        key="provider"
    )

    st.divider()
    st.subheader("💰 Budget limits")

    st.metric("Azure monthly limit", "$25.00")
    st.metric("Claude monthly limit", "$6.00")
    st.metric("Combined daily limit", "$5.00")

    st.divider()
    st.subheader("📊 Usage")

    st.metric(
        "Azure estimated usage",
        f"${st.session_state.usage['azure']:.2f}"
    )
    st.metric(
        "Claude estimated usage",
        f"${st.session_state.usage['claude']:.2f}"
    )
    st.metric(
        "Today's estimated usage",
        f"${st.session_state.usage['daily']:.2f}"
    )

    st.caption("Live provider usage and persistent budget enforcement will be connected next.")

# Main interface
st.subheader("Ask your university assistant")

st.info(
    "Your workspace is ready. Provider connections, permanent memory, "
    "file uploads and verified cost tracking are the next setup steps."
)

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Ask a question about your lessons or projects...")

if prompt:
    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        st.write(
            "Your AI provider isn't connected yet. "
            "We'll configure Azure and Claude API access next."
        )

    st.session_state.messages.append({
        "role": "assistant",
        "content": "Your AI provider isn't connected yet. We'll configure Azure and Claude API access next."
    })

st.divider()
st.caption(f"University AI Assistant • {datetime.now().year}")
