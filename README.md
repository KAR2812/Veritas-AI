# Veritas 🔍

**Self-Correcting Multi-Agent Research System**

Veritas is a production-style AI system that uses two cooperating agents (Analyst and Critic) to answer natural language business questions by converting them to SQL, executing queries, validating results, and self-correcting through feedback loops.

## ✨ Features

- **Natural Language → SQL**: Ask business questions in plain English
- **Self-Correction Loop**: Automatic query refinement based on validation feedback
- **Data Quality Validation**: Checks for negative values, missing data, outliers, and business logic violations
- **Structured Logging**: Comprehensive logging of agent decisions
- **REST API**: FastAPI endpoint for integration
- **CLI Interface**: Command-line tool for quick queries

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      VERITAS WORKFLOW                        │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐    SQL + Results    ┌──────────────┐      │
│  │              │ ─────────────────► │              │      │
│  │   ANALYST    │                     │    CRITIC    │      │
│  │    Agent     │ ◄───────────────── │    Agent     │      │
│  │              │    Feedback         │              │      │
│  └──────────────┘                     └──────────────┘      │
│         │                                    │               │
│         │ NL → SQL                          │ Validation    │
│         │ Query Execution                   │ Business Rules│
│         │ Result Explanation                │ LLM Reasoning │
│         ▼                                    ▼               │
│  ┌──────────────────────────────────────────────────────┐   │
│  │                    SQLite Database                    │   │
│  │                  (E-commerce Dataset)                 │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## 📁 Project Structure

```
veritas/
├── agents/
│   ├── analyst.py      # Natural language to SQL agent
│   └── critic.py       # Validation and feedback agent
├── api/
│   └── main.py         # FastAPI REST endpoints
├── core/
│   ├── database.py     # SQLAlchemy database manager
│   └── workflow.py     # Self-correction orchestration
├── data/
│   └── ecommerce.csv   # Sample messy dataset
├── utils/
│   └── validators.py   # Data quality validation utilities
├── .env.example        # Environment variables template
├── requirements.txt    # Python dependencies
└── README.md
```

## 🚀 Quick Start

### 1. Clone and Setup

```bash
cd veritas

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy environment template
cp .env.example .env

# Edit .env and add your OpenAI API key
# OPENAI_API_KEY=sk-your-api-key-here
```

### 3. Run CLI

```bash
cd veritas
python -m core.workflow "What was the total revenue last month?"
```

### 4. Run API Server

```bash
cd veritas
python -m uvicorn api.main:app --reload --port 8000
```

Then visit: http://localhost:8000/docs

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/query` | Submit a business question |
| `GET` | `/health` | Health check |
| `GET` | `/schema` | View database schema |
| `GET` | `/sample-data` | Get sample data |
| `GET` | `/docs` | Interactive API docs |

### Example Request

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What was the total revenue last month?"}'
```

### Example Response

```json
{
  "success": true,
  "question": "What was the total revenue last month?",
  "sql": "SELECT SUM(revenue) AS total_revenue FROM orders WHERE order_date >= '2026-01-01'",
  "answer": {
    "data": [{"total_revenue": 34567.89}],
    "columns": ["total_revenue"],
    "row_count": 1
  },
  "explanation": "The total revenue for January 2026 was $34,567.89.",
  "corrections": [],
  "total_iterations": 1,
  "processing_time_ms": 1234.56
}
```

## 🧪 Sample Queries

Try these example questions:

1. **Revenue Analysis**
   - "What was the total revenue last month?"
   - "Show me revenue by product category"

2. **Customer Insights**
   - "Who are the top 5 customers by order count?"
   - "What is the average order value?"

3. **Product Performance**
   - "Which products have the highest revenue?"
   - "Show me orders with quantity greater than 5"

4. **Data Quality (triggers corrections)**
   - "Show me all orders with negative revenue"
   - "List orders with missing customer emails"

## 🧠 How Self-Correction Works

1. **Analyst Agent** receives the question and generates SQL
2. **Query executes** on the e-commerce database
3. **Critic Agent** validates results:
   - Checks for negative values
   - Detects missing critical data
   - Identifies statistical anomalies
   - Validates business logic
4. **If issues found**: Critic provides feedback, Analyst refines query
5. **Loop continues** until valid or max iterations (default: 3) reached

## 📊 Sample Dataset

The included `ecommerce.csv` contains 50 orders with intentional data quality issues:

| Issue | Example |
|-------|---------|
| Negative revenue | Refunded orders with negative values |
| Missing values | NULL customer emails, missing revenue |
| Outliers | Order with quantity of 1000 |
| Duplicate customers | Same customer with multiple orders |

## ⚙️ Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | (required) | Your OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model to use |
| `MAX_ITERATIONS` | `3` | Max correction attempts |
| `PORT` | `8000` | API server port |

## 📝 License

MIT License
