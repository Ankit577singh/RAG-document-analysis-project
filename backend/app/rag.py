import os
from dotenv import load_dotenv
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_community.document_loaders import PDFPlumberLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
from langchain.chains.retrieval_qa.base import RetrievalQA
import shutil 
from langchain.prompts import PromptTemplate

load_dotenv()

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_PATH = os.path.join(CURRENT_DIR, "..", "chroma_db")

class DocumentProcessor:
    def __init__(self):
        if not os.getenv("GOOGLE_API_KEY"):
            raise ValueError("GOOGLE_API_KEY not found. Check your .env file")

        print("Loading Local Embedding Model... (downloaded only once, on first run)")
        self.embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

        # Use the stable Gemini model
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.1-flash-lite",
            temperature=0.3,
            timeout=15,
            max_retries=2,
            convert_system_message_to_human=True
        )
        self.vector_store = None

    def process_document(self, file_path: str):
        # --- CLEANUP STEP ---
        # Delete the old database so the AI focuses only on the NEW file
        if os.path.exists(CHROMA_PATH):
            try:
                # Force-delete the database folder
                shutil.rmtree(CHROMA_PATH)
                print("Old memory cleared successfully.")
            except Exception as e:
                print(f"Failed to clear old memory (ignore on first run): {e}")

        # Reset the in-memory vector_store variable
        self.vector_store = None

        # Use PDFPlumberLoader so font spacing doesn't get messed up
        if file_path.endswith(".pdf"):
            loader = PDFPlumberLoader(file_path)
        elif file_path.endswith(".docx"):
            loader = Docx2txtLoader(file_path)
        else:
            raise ValueError("Unsupported file format")

        docs = loader.load()

        print(f"Total pages: {len(docs)}")
        if len(docs) > 0:
            print("Peek at page 1 (cover):")
            print(docs[0].page_content[:500])

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200
        )
        splits = text_splitter.split_documents(docs)

        self.vector_store = Chroma.from_documents(
            documents=splits,
            embedding=self.embeddings,
            persist_directory=CHROMA_PATH
        )
        return f"Success! Memory reset & learned {len(splits)} new text chunks."

    def get_qa_chain(self):
        if not self.vector_store:
            # Load the existing database if the variable is empty
            self.vector_store = Chroma(persist_directory=CHROMA_PATH, embedding_function=self.embeddings)

        retriever = self.vector_store.as_retriever(search_kwargs={"k": 10})

        template = """You are a smart document assistant.
        Use the following pieces of context to answer the question at the end.
        If you don't know the answer from the context, just say "Sorry, that information was not found in this document", and do not try to make up an answer.

        Context:
        {context}

        Question: {question}

        Helpful Answer:"""
        
        QA_CHAIN_PROMPT = PromptTemplate.from_template(template)
        
        qa_chain = RetrievalQA.from_chain_type(
            llm=self.llm,
            chain_type="stuff",
            retriever=retriever,
            return_source_documents=True # So we can build a citation feature later
        )
        return qa_chain

    # Accepts chat history to support follow-up questions
    def ask_question(self, query: str, history: list = []):

        # 1. CONTEXTUAL REPHRASING (if there is history)
        final_query = query

        if history:
            # Format the history as a text string
            chat_history_str = ""
            for chat in history[-4:]: # Only take the last 4 messages to save tokens
                role = "User" if chat['role'] == 'user' else "Assistant"
                chat_history_str += f"{role}: {chat['content']}\n"
            
            # Ask the LLM to rephrase the question
            prompt_rephrase = f"""
            Based on the following conversation history, rewrite the user's question as a complete, standalone question.
            Do not answer the question, just rewrite it so the subject is clear.

            History:
            {chat_history_str}

            User Question: {query}

            New Question (Standalone):"""

            # Use the LLM to do the rewriting
            rephrased = self.llm.invoke(prompt_rephrase).content
            print(f"Rephrasing: '{query}' -> '{rephrased}'") # Check in the terminal
            final_query = rephrased

        # 2. Find the answer using the rephrased query
        chain = self.get_qa_chain()
        response = chain.invoke({"query": final_query})
        
        # 3. Format output
        answer_text = response["result"]
        source_documents = response["source_documents"]
        source_list = []

        for doc in source_documents:
            page_num = doc.metadata.get("page", 0) + 1
            file_name = os.path.basename(doc.metadata.get("source", "Document"))
            source_list.append(f"{file_name} (Page {page_num})")

        unique_sources = list(set(source_list))
        
        return {
            "answer": answer_text,
            "sources": unique_sources,
            "debug_query": final_query # Sent back so we can see it (optional)
        }

    def analyze_grammar(self, text: str):
        prompt = f"Analyze the grammar of the following text. Point out what is wrong and provide the corrected version:\n\n{text}"
        return self.llm.invoke(prompt).content

# Global instance (created lazily so the server opens its port quickly on start)
_processor = None


class _LazyProcessor:
    def __getattr__(self, name):
        global _processor
        if _processor is None:
            _processor = DocumentProcessor()
        return getattr(_processor, name)


processor = _LazyProcessor()