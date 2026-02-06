"""
FastAPI Endpoint for Veritas
REST API interface for the self-correcting research system
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from loguru import logger
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.workflow import VeritasWorkflow, VeritasResult
from core.database import get_database


# =====================
# Pydantic Models
# =====================

class QueryRequest(BaseModel):
    """Request model for submitting a business question."""
    question: str = Field(..., description="Natural language business question", min_length=3)
    max_iterations: int = Field(default=3, ge=1, le=10, description="Maximum correction iterations")


class CorrectionHistoryItem(BaseModel):
    """Model for a single correction iteration."""
    iteration: int
    sql_query: str
    was_corrected: bool
    timestamp: str
    issues: Optional[List[str]] = None


class QueryResponse(BaseModel):
    """Response model for query results."""
    success: bool
    question: str
    sql: str
    answer: Dict[str, Any]
    explanation: str
    corrections: List[CorrectionHistoryItem]
    total_iterations: int
    processing_time_ms: float


class HealthResponse(BaseModel):
    """Response model for health check."""
    status: str
    database: str
    tables: List[str]


class SchemaResponse(BaseModel):
    """Response model for database schema."""
    tables: Dict[str, List[Dict[str, str]]]


# =====================
# FastAPI App
# =====================

app = FastAPI(
    title="Veritas API",
    description="Self-Correcting Multi-Agent Research System API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =====================
# Startup / Shutdown
# =====================

@app.on_event("startup")
async def startup_event():
    """Initialize database on startup."""
    logger.info("Starting Veritas API...")
    
    # Check for OpenAI API key
    if not os.getenv("OPENAI_API_KEY"):
        logger.warning("OPENAI_API_KEY not set. API calls will fail.")
    
    # Initialize database with CSV data
    try:
        db = get_database()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    logger.info("Shutting down Veritas API...")


# =====================
# API Endpoints
# =====================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Veritas API",
        "version": "1.0.0",
        "description": "Self-Correcting Multi-Agent Research System",
        "endpoints": {
            "query": "POST /query - Submit a business question",
            "health": "GET /health - Check API health",
            "schema": "GET /schema - View database schema",
            "docs": "GET /docs - Interactive API documentation"
        }
    }


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Check the health of the API and database connection."""
    try:
        db = get_database()
        schema = db.get_schema()
        tables = list(schema.keys())
        
        return HealthResponse(
            status="healthy",
            database="connected",
            tables=tables
        )
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail=f"Service unhealthy: {str(e)}")


@app.get("/schema", response_model=SchemaResponse, tags=["System"])
async def get_schema():
    """Get the database schema information."""
    try:
        db = get_database()
        schema = db.get_schema()
        return SchemaResponse(tables=schema)
    except Exception as e:
        logger.error(f"Failed to get schema: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/query", response_model=QueryResponse, tags=["Query"])
async def submit_query(request: QueryRequest):
    """
    Submit a natural language business question for analysis.
    
    The system will:
    1. Convert the question to SQL
    2. Execute the query
    3. Validate the results
    4. Self-correct if needed (up to max_iterations times)
    5. Return the validated answer with correction history
    """
    logger.info(f"Received query: {request.question}")
    
    # Check for API key
    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(
            status_code=500, 
            detail="OPENAI_API_KEY not configured. Please set the environment variable."
        )
    
    try:
        # Initialize and run workflow
        workflow = VeritasWorkflow(max_iterations=request.max_iterations)
        result: VeritasResult = workflow.run(request.question)
        
        # Convert correction history to response format
        corrections = []
        for step in result.correction_history:
            issues = None
            if step.get("critic_feedback", {}).get("issues"):
                issues = [
                    issue.get("message", "Unknown issue") 
                    for issue in step["critic_feedback"]["issues"]
                ]
            
            corrections.append(CorrectionHistoryItem(
                iteration=step["iteration"],
                sql_query=step["sql_query"],
                was_corrected=step["was_corrected"],
                timestamp=step["timestamp"],
                issues=issues
            ))
        
        return QueryResponse(
            success=result.success,
            question=result.question,
            sql=result.final_sql,
            answer=result.final_answer,
            explanation=result.explanation,
            corrections=corrections,
            total_iterations=result.total_iterations,
            processing_time_ms=result.total_time_ms
        )
        
    except Exception as e:
        logger.error(f"Query processing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/sample-data", tags=["Data"])
async def get_sample_data(table: str = "orders", limit: int = 10):
    """Get sample data from a table."""
    try:
        db = get_database()
        sample = db.get_sample_data(table, limit)
        return {
            "table": table,
            "row_count": len(sample),
            "data": sample
        }
    except Exception as e:
        logger.error(f"Failed to get sample data: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =====================
# Main Entry Point
# =====================

if __name__ == "__main__":
    import uvicorn
    
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    
    logger.info(f"Starting Veritas API on {host}:{port}")
    
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=True,
        log_level="info"
    )
