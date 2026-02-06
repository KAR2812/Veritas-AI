"""
Database Manager for Veritas
Handles SQLite database operations and CSV data loading
"""

import os
from typing import Any, Dict, List, Optional, Tuple
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import Engine
from loguru import logger


class DatabaseManager:
    """Manages database connections and query execution for Veritas."""
    
    def __init__(self, db_path: str = "veritas.db"):
        """
        Initialize the DatabaseManager.
        
        Args:
            db_path: Path to the SQLite database file
        """
        self.db_path = db_path
        self.engine: Optional[Engine] = None
        self._initialized = False
        
    def init_db(self) -> None:
        """Initialize the database connection."""
        try:
            self.engine = create_engine(f"sqlite:///{self.db_path}", echo=False)
            self._initialized = True
            logger.info(f"Database initialized at {self.db_path}")
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise
    
    def load_csv(self, csv_path: str, table_name: str = "orders") -> int:
        """
        Load CSV data into a database table.
        
        Args:
            csv_path: Path to the CSV file
            table_name: Name of the table to create/replace
            
        Returns:
            Number of rows loaded
        """
        if not self._initialized:
            self.init_db()
            
        try:
            df = pd.read_csv(csv_path)
            df.to_sql(table_name, self.engine, if_exists='replace', index=False)
            row_count = len(df)
            logger.info(f"Loaded {row_count} rows from {csv_path} into table '{table_name}'")
            return row_count
        except Exception as e:
            logger.error(f"Failed to load CSV: {e}")
            raise
    
    def execute_query(self, sql: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        Execute a SQL query and return results.
        
        Args:
            sql: SQL query string
            
        Returns:
            Tuple of (results as list of dicts, column names)
        """
        if not self._initialized:
            self.init_db()
            
        try:
            with self.engine.connect() as conn:
                result = conn.execute(text(sql))
                columns = list(result.keys())
                rows = [dict(zip(columns, row)) for row in result.fetchall()]
                logger.info(f"Query executed successfully, returned {len(rows)} rows")
                return rows, columns
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            raise
    
    def get_schema(self) -> Dict[str, List[Dict[str, str]]]:
        """
        Get the database schema information.
        
        Returns:
            Dictionary mapping table names to their column info
        """
        if not self._initialized:
            self.init_db()
            
        schema = {}
        inspector = inspect(self.engine)
        
        for table_name in inspector.get_table_names():
            columns = []
            for column in inspector.get_columns(table_name):
                columns.append({
                    "name": column["name"],
                    "type": str(column["type"])
                })
            schema[table_name] = columns
            
        logger.debug(f"Retrieved schema for {len(schema)} tables")
        return schema
    
    def get_schema_string(self) -> str:
        """
        Get a formatted string representation of the database schema.
        
        Returns:
            Human-readable schema string
        """
        schema = self.get_schema()
        lines = []
        
        for table_name, columns in schema.items():
            lines.append(f"Table: {table_name}")
            for col in columns:
                lines.append(f"  - {col['name']} ({col['type']})")
            lines.append("")
            
        return "\n".join(lines)
    
    def get_sample_data(self, table_name: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Get sample data from a table.
        
        Args:
            table_name: Name of the table
            limit: Number of rows to return
            
        Returns:
            List of sample rows as dictionaries
        """
        rows, _ = self.execute_query(f"SELECT * FROM {table_name} LIMIT {limit}")
        return rows
    
    def close(self) -> None:
        """Close the database connection."""
        if self.engine:
            self.engine.dispose()
            logger.info("Database connection closed")


# Global database instance
_db_instance: Optional[DatabaseManager] = None


def get_database(db_path: str = "veritas.db") -> DatabaseManager:
    """
    Get or create the global database instance.
    
    Args:
        db_path: Path to the database file
        
    Returns:
        DatabaseManager instance
    """
    global _db_instance
    
    if _db_instance is None:
        _db_instance = DatabaseManager(db_path)
        _db_instance.init_db()
        
        # Auto-load CSV if it exists
        data_dir = Path(__file__).parent.parent / "data"
        csv_path = data_dir / "ecommerce.csv"
        
        if csv_path.exists():
            _db_instance.load_csv(str(csv_path), "orders")
            
    return _db_instance
