
import streamlit as st
from openai import OpenAI

st.set_page_config(
    page_title="University AI Assistant",
    page_icon="🎓",
    layout="wide"
)

# Azure credentials from Streamlit Secrets
endpoint = st.secrets["AZURE_OPENAI_ENDPOINT"]
api_key = st.secrets["AZURE_OPENAI_API_KEY"]

client = OpenAI(
    api_key=api_key,
    base_url=endpoint
)

MODELS = {
    "GPT-6.1 Sol": st.secrets["AZURE_SOL_DEPLOYMENT"],
    "GPT-6 Astra": st.secrets["AZURE_ASTRA_DEPLOYMENT"]
}

SYSTEM_PROMPT = """
You are a personal university AI assistant.

Help the student with:
- University lessons and explanations.
- Mathematics, statistics and problem solving.
- C#, Python, SQL and programming.
- Research and academic projects.
- Step-by-step learning with practical examples.

Use clear, simple English by default.
Explain difficult concepts step by step.
Do not invent facts or pretend to have read files that were not provided.
"""

# Session state
if "messages" not in st.session_state:
    st.session_state.messages = []

if "input_tokens" not in st.session_state:
    st.session_state.input_tokens = 0

if "output_tokens" not in st.session_state:
    st.session_state.output_tokens = 0

if "requests" not in st.session_state:
    st.session_state.requests = 0

# Sidebar
with st.sidebar:
    st.title("🎓 University AI")

    selected_model = st.selectbox(
        "Choose your AI model",
        list(MODELS.keys())
    )

    st.divider()
    st.subheader("📊 Session usage")

    st.metric("Requests", st.session_state.requests)
    st.metric("Input tokens", st.session_state.input_tokens)
    st.metric("Output tokens", st.session_state.output_tokens)

    st.caption("Token totals are for this session only.")

    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# Main interface
st.title("🎓 University AI Assistant")
st.caption("Your personal workspace for studying, research and coding.")

st.info(f"Selected model: {selected_model}")

# Display conversation
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Chat input
prompt = st.chat_input("Ask your university assistant...")

if prompt:
    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner(f"{selected_model} is thinking..."):
            try:
                response = client.chat.completions.create(
                    model=MODELS[selected_model],
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        *st.session_state.messages
                    ]
                )

                answer = response.choices[0].message.content
                if not answer:
                    answer = "The model returned an empty response."

                st.markdown(answer)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer
                })

                if response.usage:
                    st.session_state.input_tokens += (
                        response.usage.prompt_tokens or 0
                    )
                    st.session_state.output_tokens += (
                        response.usage.completion_tokens or 0
                    )

                st.session_state.requests += 1

            except Exception as e:
                st.error(f"Azure API error: {e}")

st.divider()
st.caption("University AI Assistant | Powered by Azure OpenAI")


