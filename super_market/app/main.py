# app/main.py
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from contextlib import asynccontextmanager
from sqlalchemy.orm import Session
import uvicorn

from app.database import engine, get_db, Base
from app import models, schemas, auth, inventory, sales, admin, admission, ai_agent, analytics
from app.config import settings

# Create all tables
Base.metadata.create_all(bind=engine)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("Starting Supermarket AI Management System...")
    # Initialize AI models
    await ai_agent.initialize_ai_models()
    yield
    # Shutdown
    print("Shutting down...")

app = FastAPI(
    title="Supermarket AI Management System",
    description="AI-powered supermarket management with admission control, inventory, sales, and analytics",
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(admission.router, prefix="/admission", tags=["Admission Control"])
app.include_router(inventory.router, prefix="/inventory", tags=["Inventory"])
app.include_router(sales.router, prefix="/sales", tags=["Sales"])
app.include_router(admin.router, prefix="/admin", tags=["Admin"])
app.include_router(ai_agent.router, prefix="/ai", tags=["AI Agent"])
app.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])


@app.get("/")
async def root():
    return {
        "message": "Supermarket AI Management System",
        "version": "2.0.0",
        "features": [
            "AI-powered inventory management",
            "Smart pricing optimization",
            "Demand forecasting",
            "Fraud detection",
            "Real-time analytics",
            "Admission control system"
        ]
    }

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)