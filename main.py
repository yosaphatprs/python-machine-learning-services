import uuid
import sys
from io import StringIO
from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel
import pandas as pd
import numpy as np
# Import library ML populer biar siap pakai di dalam exec()
import statsmodels.api as sm
from statsmodels.tsa.arima.model import ARIMA
from sklearn.linear_model import LinearRegression

app = FastAPI()

# --- KEAMANAN & MEMORI ---
MY_SECRET_KEY = "rahasia-local-123" # Ganti nanti kalau deploy
active_sessions = {}

# --- DEPENDENCY: VERIFY KEY ---
async def verify_key(x_api_key: str = Header(...)):
    if x_api_key != MY_SECRET_KEY:
        raise HTTPException(status_code=401, detail="API Key Salah")

# --- DATA MODELS ---
class DynamicCodeRequest(BaseModel):
    session_id: str
    code_string: str 

# --- ENDPOINTS ---

@app.get("/")
def health_check():
    return {"status": "Online", "message": "Python Service Ready"}

@app.post("/start-session", dependencies=[Depends(verify_key)])
def start_session():
    """Langkah 0: Bikin Tiket Sesi Baru"""
    new_id = str(uuid.uuid4())
    active_sessions[new_id] = {} 
    return {"session_id": new_id, "message": "Session created"}

@app.post("/load-data", dependencies=[Depends(verify_key)])
def load_data(session_id: str, csv_string: str):
    """Langkah 1: Load Data CSV ke Memori"""
    try:
        df = pd.read_csv(StringIO(csv_string))
        if session_id not in active_sessions: active_sessions[session_id] = {}
        
        # Simpan di memori
        active_sessions[session_id]["dataset"] = df
        
        return {
            "status": "success",
            "rows": len(df),
            "columns": list(df.columns),
            "preview": df.head(3).to_dict(orient="records")
        }
    except Exception as e:
        raise HTTPException(500, str(e))

@app.post("/exec-dynamic", dependencies=[Depends(verify_key)])
def execute_dynamic_code(payload: DynamicCodeRequest):
    """Langkah 2, 3, dst: Jalankan Kodingan dari LLM"""
    sess_id = payload.session_id
    if sess_id not in active_sessions:
        raise HTTPException(404, "Session not found")
    
    # Ambil data dari memori
    df = active_sessions[sess_id].get("dataset")
    model = active_sessions[sess_id].get("model") # Ambil model kalau ada (untuk step predict)
    
    if df is None:
        raise HTTPException(400, "Data belum di-load")

    # Siapkan 'Kotak Pasir' (Environment Variabel)
    local_scope = {
        "df": df,
        "model": model,
        "pd": pd,
        "np": np,
        "sm": sm,
        "ARIMA": ARIMA,
        "LinearRegression": LinearRegression,
        "result": None # Ini keranjang untuk hasil akhir
    }

    try:
        # EKSEKUSI KODE DARI STRING!
        exec(payload.code_string, {}, local_scope)
        
        # Ambil hasilnya dari keranjang 'result'
        output_data = local_scope.get("result")
        
        # Jika kode menghasilkan model baru, simpan ke memori sesi
        # (Misal user menamai variabel modelnya 'trained_model')
        if local_scope.get("trained_model"):
             active_sessions[sess_id]["model"] = local_scope.get("trained_model")

        return {
            "status": "success",
            "data": output_data
        }

    except Exception as e:
        return {
            "status": "code_error",
            "error_message": str(e),
            "hint": "Coba perbaiki syntax pythonnya"
        }
