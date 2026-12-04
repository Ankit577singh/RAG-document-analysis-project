from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import shutil
import os


class _LazyRag:
    """Import the heavy AI module only on first use, so the server port opens quickly."""
    def __getattr__(self, name):
        from .rag import processor as real
        return getattr(real, name)


processor = _LazyRag()

app = FastAPI(title="AI Doc Assistant")

# Create a folder to store uploaded files
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Request data models
class QueryRequest(BaseModel):
    query: str
    history: List[dict] = [] 

class GrammarRequest(BaseModel):
    text: str

@app.get("/")
def read_root():
    return {"message": "Backend AI RAG Ready!"}

@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    # Save the uploaded file to the local folder first
    file_location = f"{UPLOAD_DIR}/{file.filename}"
    with open(file_location, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    try:
        # Send to the AI processor
        msg = processor.process_document(file_location)
        return {"status": "success", "message": msg, "filename": file.filename}
    except Exception as e:
        # Delete the file on failure to keep things clean
        if os.path.exists(file_location):
            os.remove(file_location)
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/chat")
async def chat(request: QueryRequest):
    try:
        result = processor.ask_question(request.query, request.history)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/grammar")
async def grammar_check(request: GrammarRequest):
    try:
        analysis = processor.analyze_grammar(request.text)
        return {"analysis": analysis}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))