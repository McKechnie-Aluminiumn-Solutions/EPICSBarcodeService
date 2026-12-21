from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from .routes import router

app = FastAPI(title="Barcode Platform")

# ✅ Path to UI folder
UI_DIR = Path(__file__).resolve().parent.parent / "ui"

# ✅ Serve static files (JS, CSS)
app.mount("/static", StaticFiles(directory=UI_DIR), name="static")

# ✅ API routes
app.include_router(router)

# ✅ Serve main UI page
@app.get("/")
def serve_ui():
    return FileResponse(UI_DIR / "index.html")
