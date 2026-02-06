"""
Mock LLM for Demo Mode
Provides simulated responses when no OpenAI API key is available
"""

import re
from typing import Dict, List, Any
from datetime import datetime, timedelta
from loguru import logger


class MockLLM:
    """Mock LLM that generates reasonable SQL and explanations without an API."""
    
    # Common query patterns and their SQL templates
    QUERY_PATTERNS = [
        {
            "patterns": ["total revenue", "sum of revenue", "overall revenue"],
            "sql": "SELECT SUM(revenue) AS total_revenue FROM orders WHERE revenue > 0",
            "explanation": "The total revenue from all orders with positive values."
        },
        {
            "patterns": ["revenue last month", "last month revenue", "monthly revenue"],
            "sql": "SELECT SUM(revenue) AS total_revenue FROM orders WHERE order_date >= '{start_date}' AND order_date <= '{end_date}' AND revenue > 0",
            "explanation": "The total revenue for the specified month, excluding refunds."
        },
        {
            "patterns": ["revenue by category", "category revenue", "revenue per category"],
            "sql": "SELECT category, SUM(revenue) AS total_revenue FROM orders WHERE revenue > 0 GROUP BY category ORDER BY total_revenue DESC",
            "explanation": "Revenue breakdown by product category."
        },
        {
            "patterns": ["top customer", "best customer", "highest spending"],
            "sql": "SELECT customer_name, SUM(revenue) AS total_spent FROM orders WHERE revenue > 0 GROUP BY customer_id, customer_name ORDER BY total_spent DESC LIMIT 5",
            "explanation": "Top 5 customers by total spending."
        },
        {
            "patterns": ["average order", "order average", "avg order value"],
            "sql": "SELECT AVG(revenue) AS avg_order_value FROM orders WHERE revenue > 0",
            "explanation": "The average value of orders with positive revenue."
        },
        {
            "patterns": ["order count", "number of orders", "total orders", "how many orders"],
            "sql": "SELECT COUNT(*) AS total_orders FROM orders",
            "explanation": "The total number of orders in the database."
        },
        {
            "patterns": ["negative revenue", "refund", "refunded"],
            "sql": "SELECT * FROM orders WHERE revenue < 0",
            "explanation": "Orders with negative revenue (typically refunds or returns)."
        },
        {
            "patterns": ["missing", "null", "empty email"],
            "sql": "SELECT * FROM orders WHERE customer_email IS NULL OR customer_email = ''",
            "explanation": "Orders with missing customer email addresses."
        },
        {
            "patterns": ["product", "top product", "best selling"],
            "sql": "SELECT product_name, SUM(quantity) AS total_sold, SUM(revenue) AS total_revenue FROM orders WHERE revenue > 0 GROUP BY product_id, product_name ORDER BY total_revenue DESC LIMIT 10",
            "explanation": "Top 10 products by revenue."
        },
        {
            "patterns": ["quantity", "high quantity", "large order"],
            "sql": "SELECT * FROM orders WHERE quantity > 10 ORDER BY quantity DESC",
            "explanation": "Orders with unusually high quantities."
        }
    ]
    
    DEFAULT_SQL = "SELECT * FROM orders LIMIT 10"
    DEFAULT_EXPLANATION = "Showing sample data from the orders table."
    
    def __init__(self):
        logger.info("MockLLM initialized - running in DEMO MODE")
    
    def _get_date_range(self) -> Dict[str, str]:
        """Get last month's date range."""
        today = datetime.now()
        first_of_month = today.replace(day=1)
        last_month_end = first_of_month - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)
        
        return {
            "start_date": last_month_start.strftime("%Y-%m-%d"),
            "end_date": last_month_end.strftime("%Y-%m-%d")
        }
    
    def generate_sql(self, question: str) -> str:
        """Generate SQL based on question patterns."""
        question_lower = question.lower()
        
        for pattern_group in self.QUERY_PATTERNS:
            for pattern in pattern_group["patterns"]:
                if pattern in question_lower:
                    sql = pattern_group["sql"]
                    
                    # Replace date placeholders if needed
                    if "{start_date}" in sql:
                        dates = self._get_date_range()
                        sql = sql.format(**dates)
                    
                    logger.info(f"[DEMO] Generated SQL: {sql}")
                    return sql
        
        logger.info(f"[DEMO] Using default SQL for: {question}")
        return self.DEFAULT_SQL
    
    def generate_explanation(self, question: str, sql: str, results: List[Dict]) -> str:
        """Generate an explanation for the results."""
        question_lower = question.lower()
        
        for pattern_group in self.QUERY_PATTERNS:
            for pattern in pattern_group["patterns"]:
                if pattern in question_lower:
                    base_explanation = pattern_group["explanation"]
                    
                    # Add result context
                    if results:
                        if len(results) == 1 and len(results[0]) == 1:
                            # Single value result
                            key = list(results[0].keys())[0]
                            value = results[0][key]
                            if value is not None:
                                if "revenue" in key.lower():
                                    return f"{base_explanation} The result is ${value:,.2f}."
                                else:
                                    return f"{base_explanation} The result is {value}."
                        return f"{base_explanation} Found {len(results)} matching records."
                    return base_explanation
        
        if results:
            return f"Query returned {len(results)} rows from the database."
        return self.DEFAULT_EXPLANATION
    
    def refine_sql(self, question: str, previous_sql: str, feedback: str) -> str:
        """Refine SQL based on feedback."""
        refined_sql = previous_sql
        feedback_lower = feedback.lower()
        
        # Common refinements based on feedback
        if "negative" in feedback_lower and "WHERE revenue > 0" not in refined_sql:
            if "WHERE" in refined_sql:
                refined_sql = refined_sql.replace("WHERE", "WHERE revenue > 0 AND")
            else:
                refined_sql = refined_sql.replace("FROM orders", "FROM orders WHERE revenue > 0")
        
        if "null" in feedback_lower or "missing" in feedback_lower:
            if "WHERE" in refined_sql:
                refined_sql = refined_sql.replace("WHERE", "WHERE revenue IS NOT NULL AND")
            else:
                refined_sql = refined_sql.replace("FROM orders", "FROM orders WHERE revenue IS NOT NULL")
        
        if "empty" in feedback_lower and "LIMIT" not in refined_sql:
            # If no results, try removing some filters
            refined_sql = re.sub(r"AND order_date.*?(?=AND|GROUP|ORDER|LIMIT|$)", "", refined_sql)
        
        logger.info(f"[DEMO] Refined SQL: {refined_sql}")
        return refined_sql


# Singleton instance
_mock_llm: MockLLM = None


def get_mock_llm() -> MockLLM:
    """Get or create the mock LLM instance."""
    global _mock_llm
    if _mock_llm is None:
        _mock_llm = MockLLM()
    return _mock_llm
