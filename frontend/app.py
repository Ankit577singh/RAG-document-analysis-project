import streamlit as st
import requests
import os

st.set_page_config(page_title="AI Doc Assistant", layout="wide", page_icon="🤖")

API_URL = os.getenv("API_URL", "https://rag-document-analysis.onrender.com")

st.markdown("""
<style>
    .stChatMessage {
        padding: 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
    }
</style>
""", unsafe_allow_html=True)

st.title("🤖 AI Document Assistant")
st.caption("Powered by RAG + Gemini Pro + Local Embeddings")

# --- SIDEBAR ---
with st.sidebar:
    st.header("📂 Upload Document")
    uploaded_file = st.file_uploader("Upload PDF / DOCX", type=['pdf', 'docx'])

    if uploaded_file and st.button("Process Document"):
        with st.spinner("Reading & memorizing the document..."):
            files = {"file": (uploaded_file.name, uploaded_file, uploaded_file.type)}
            try:
                res = requests.post(f"{API_URL}/upload", files=files)
                if res.status_code == 200:
                    st.success("✅ Success! Document learned.")
                    # Reset chat history when a new file is uploaded
                    st.session_state.messages = []
                else:
                    st.error(f"Failed: {res.text}")
            except Exception as e:
                st.error(f"Connection Error: {e}")

    st.divider()
    mode = st.radio("Select Mode:", ["💬 Chat with Document", "📝 Grammar Check"])

# --- MODE 1: CHAT WITH DOCUMENT ---
if mode == "💬 Chat with Document":
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # 1. RENDER LOOP (show old chat + its sources)
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            
            # Show sources if present in history
            if "sources" in message and message["sources"]:
                with st.expander("📚 References (History)"):
                    for s in message["sources"]:
                        st.caption(f"• {s}")

    # 2. USER INPUT
    if prompt := st.chat_input("Ask something... (Made by Besto)"):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Send to the backend & show the AI's answer
        with st.chat_message("assistant"):
            with st.spinner("AI is recalling context & reading..."):
                try:
                    # Prepare history (drop the 'sources' key to keep it light, keep only role & content)
                    clean_history = [
                        {"role": m["role"], "content": m["content"]} 
                        for m in st.session_state.messages
                    ]
                    
                    # Send query + history
                    payload = {"query": prompt, "history": clean_history}
                    res = requests.post(f"{API_URL}/chat", json=payload)

                    if res.status_code == 200:
                        data = res.json()
                        answer_text = data.get('answer', "Sorry, no answer.")
                        sources = data.get('sources', [])

                        st.markdown(answer_text)

                        if sources:
                            with st.expander("📚 References"):
                                for s in sources:
                                    st.caption(f"• {s}")

                        # Save to history
                        st.session_state.messages.append({
                            "role": "assistant", 
                            "content": answer_text,
                            "sources": sources
                        })
                    else:
                        st.error(f"⚠️ Backend error: {res.text}")
                except Exception as e:
                    st.error(f"🔌 Could not connect to the backend. Make sure uvicorn is running! Error: {e}")

# --- MODE 2: GRAMMAR ---
elif mode == "📝 Grammar Check":
    st.subheader("Grammar Analysis")
    text = st.text_area("Enter text:", height=150)
    if st.button("Check"):
        if text:
            with st.spinner("Analyzing..."):
                res = requests.post(f"{API_URL}/grammar", json={"text": text})
                if res.status_code == 200:
                    st.info(res.json()['analysis'])