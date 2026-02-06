"""
Analyst Agent for Veritas
Converts natural language questions to SQL and executes queries
"""

import os
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime

from loguru import logger

from core.database import get_database, DatabaseManager


# Check for demo mode
DEMO_MODE = not os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY") == "your_openai_api_key_here"


@dataclass
class AnalystResponse:
    """Structured response from the Analyst Agent."""
    sql_query: str
    results: List[Dict[str, Any]]
    columns: List[str]
    explanation: str
    success: bool
    error_message: Optional[str] = None
    execution_time_ms: float = 0.0
    demo_mode: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "sql_query": self.sql_query,
            "results": self.results,
            "columns": self.columns,
            "explanation": self.explanation,
            "success": self.success,
            "error_message": self.error_message,
            "execution_time_ms": self.execution_time_ms,
            "demo_mode": self.demo_mode
        }


class AnalystAgent:
    """
    Analyst Agent that converts natural language to SQL and executes queries.
    
    This agent:
    1. Receives a natural language business question
    2. Converts it into an SQL query using an LLM (or mock in demo mode)
    3. Executes the query on the e-commerce database
    4. Returns structured results with an explanation
    """
    
    SYSTEM_PROMPT = """You are an expert SQL analyst. Your job is to convert natural language business questions into valid SQLite SQL queries.

You have access to a database with the following schema:

{schema}

IMPORTANT RULES:
1. Generate ONLY valid SQLite SQL syntax
2. Use appropriate date functions for SQLite (e.g., date(), strftime())
3. Handle NULL values appropriately
4. Use aliases for calculated columns
5. Be conservative with data - don't make assumptions about date ranges unless specified
6. For "last month" queries, use the appropriate date range based on today's date which is {today}
7. Return ONLY the SQL query, no explanations
8. For aggregate queries, always name the result column (e.g., SUM(revenue) AS total_revenue)

Sample data from the orders table:
{sample_data}
"""

    REFINEMENT_PROMPT = """The previous query had issues and needs to be refined.

Previous SQL query:
{previous_sql}

Issues found by the Critic:
{feedback}

Original question: {question}

Database schema:
{schema}

Please generate a corrected SQL query that addresses these issues. Return ONLY the SQL query.
"""

    EXPLANATION_PROMPT = """Given this SQL query and its results, provide a brief, clear explanation for a business user.

Question: {question}
SQL Query: {sql}
Results: {results}

Provide a 1-2 sentence explanation of what the query does and what the results mean. Be concise and business-focused.
"""

    def __init__(self, db: Optional[DatabaseManager] = None):
        """
        Initialize the Analyst Agent.
        
        Args:
            db: Optional DatabaseManager instance. If not provided, uses global instance.
        """
        self.db = db or get_database()
        self.demo_mode = DEMO_MODE
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        
        if self.demo_mode:
            from utils.mock_llm import get_mock_llm
            self.mock_llm = get_mock_llm()
            self.client = None
            logger.info("AnalystAgent initialized in DEMO MODE (no API key)")
        else:
            from openai import OpenAI
            self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            self.mock_llm = None
            logger.info(f"AnalystAgent initialized with model: {self.model}")
    
    def _get_schema_context(self) -> Tuple[str, str]:
        """Get schema and sample data for LLM context."""
        schema = self.db.get_schema_string()
        sample_data = self.db.get_sample_data("orders", limit=3)
        sample_str = "\n".join([str(row) for row in sample_data])
        return schema, sample_str
    
    def _call_llm(self, system_prompt: str, user_prompt: str) -> str:
        """Make an LLM API call and return the response."""
        if self.demo_mode:
            raise RuntimeError("Cannot call LLM in demo mode")
            
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                max_tokens=1000
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"LLM API call failed: {e}")
            raise
    
    def generate_sql(self, question: str) -> str:
        """
        Convert a natural language question to SQL.
        
        Args:
            question: Natural language business question
            
        Returns:
            SQL query string
        """
        logger.info(f"Generating SQL for question: {question}")
        
        if self.demo_mode:
            return self.mock_llm.generate_sql(question)
        
        schema, sample_data = self._get_schema_context()
        today = datetime.now().strftime("%Y-%m-%d")
        
        system_prompt = self.SYSTEM_PROMPT.format(
            schema=schema,
            sample_data=sample_data,
            today=today
        )
        
        sql = self._call_llm(system_prompt, question)
        
        # Clean up the SQL (remove markdown code blocks if present)
        sql = sql.replace("```sql", "").replace("```", "").strip()
        
        logger.info(f"Generated SQL: {sql}")
        return sql
    
    def execute_query(self, sql: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        Execute a SQL query and return results.
        
        Args:
            sql: SQL query to execute
            
        Returns:
            Tuple of (results, column_names)
        """
        logger.info(f"Executing SQL query")
        return self.db.execute_query(sql)
    
    def generate_explanation(
        self, 
        question: str, 
        sql: str, 
        results: List[Dict[str, Any]]
    ) -> str:
        """
        Generate a business-friendly explanation of the results.
        
        Args:
            question: Original question
            sql: SQL query executed
            results: Query results
            
        Returns:
            Explanation string
        """
        if self.demo_mode:
            return self.mock_llm.generate_explanation(question, sql, results)
        
        # Limit results shown to LLM to avoid context issues
        results_sample = results[:10] if len(results) > 10 else results
        results_str = str(results_sample)
        if len(results) > 10:
            results_str += f"\n... and {len(results) - 10} more rows"
        
        prompt = self.EXPLANATION_PROMPT.format(
            question=question,
            sql=sql,
            results=results_str
        )
        
        return self._call_llm(
            "You are a helpful business analyst. Provide clear, concise explanations.",
            prompt
        )
    
    def refine_query(self, question: str, previous_sql: str, feedback: str) -> str:
        """
        Refine a query based on Critic feedback.
        
        Args:
            question: Original question
            previous_sql: The SQL query that had issues
            feedback: Feedback from the Critic about what to fix
            
        Returns:
            Refined SQL query
        """
        logger.info(f"Refining query based on feedback: {feedback}")
        
        if self.demo_mode:
            return self.mock_llm.refine_sql(question, previous_sql, feedback)
        
        schema, _ = self._get_schema_context()
        
        prompt = self.REFINEMENT_PROMPT.format(
            previous_sql=previous_sql,
            feedback=feedback,
            question=question,
            schema=schema
        )
        
        sql = self._call_llm(
            "You are an expert SQL analyst. Fix the query based on the feedback provided.",
            prompt
        )
        
        # Clean up the SQL
        sql = sql.replace("```sql", "").replace("```", "").strip()
        
        logger.info(f"Refined SQL: {sql}")
        return sql
    
    def analyze(self, question: str) -> AnalystResponse:
        """
        Complete analysis pipeline: generate SQL, execute, and explain.
        
        Args:
            question: Natural language business question
            
        Returns:
            AnalystResponse with query, results, and explanation
        """
        import time
        start_time = time.time()
        
        try:
            # Generate SQL
            sql = self.generate_sql(question)
            
            # Execute query
            results, columns = self.execute_query(sql)
            
            # Generate explanation
            explanation = self.generate_explanation(question, sql, results)
            
            execution_time = (time.time() - start_time) * 1000
            
            logger.info(f"Analysis complete. {len(results)} rows in {execution_time:.2f}ms")
            
            return AnalystResponse(
                sql_query=sql,
                results=results,
                columns=columns,
                explanation=explanation,
                success=True,
                execution_time_ms=execution_time,
                demo_mode=self.demo_mode
            )
            
        except Exception as e:
            logger.error(f"Analysis failed: {e}")
            return AnalystResponse(
                sql_query="",
                results=[],
                columns=[],
                explanation="",
                success=False,
                error_message=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
                demo_mode=self.demo_mode
            )
    
    def analyze_with_refinement(
        self, 
        question: str, 
        previous_sql: str, 
        feedback: str
    ) -> AnalystResponse:
        """
        Analysis with query refinement based on feedback.
        
        Args:
            question: Original question
            previous_sql: Previous query that failed validation
            feedback: Critic's feedback
            
        Returns:
            AnalystResponse with refined query and results
        """
        import time
        start_time = time.time()
        
        try:
            # Refine the SQL based on feedback
            sql = self.refine_query(question, previous_sql, feedback)
            
            # Execute refined query
            results, columns = self.execute_query(sql)
            
            # Generate explanation
            explanation = self.generate_explanation(question, sql, results)
            
            execution_time = (time.time() - start_time) * 1000
            
            logger.info(f"Refined analysis complete. {len(results)} rows in {execution_time:.2f}ms")
            
            return AnalystResponse(
                sql_query=sql,
                results=results,
                columns=columns,
                explanation=explanation,
                success=True,
                execution_time_ms=execution_time,
                demo_mode=self.demo_mode
            )
            
        except Exception as e:
            logger.error(f"Refined analysis failed: {e}")
            return AnalystResponse(
                sql_query=previous_sql,
                results=[],
                columns=[],
                explanation="",
                success=False,
                error_message=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
                demo_mode=self.demo_mode
            )
