"""
Validation Utilities for Veritas
Business rule validators for data quality checks
"""

from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
import numpy as np
from loguru import logger


class ValidationResult:
    """Result of a validation check."""
    
    def __init__(
        self,
        is_valid: bool,
        issue_type: Optional[str] = None,
        message: Optional[str] = None,
        affected_rows: Optional[List[int]] = None,
        severity: str = "warning"
    ):
        self.is_valid = is_valid
        self.issue_type = issue_type
        self.message = message
        self.affected_rows = affected_rows or []
        self.severity = severity  # "warning", "error", "critical"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "issue_type": self.issue_type,
            "message": self.message,
            "affected_rows": self.affected_rows,
            "severity": self.severity
        }


def check_negative_values(
    data: List[Dict[str, Any]],
    columns: List[str] = ["revenue", "quantity"]
) -> ValidationResult:
    """
    Check for negative values in specified numeric columns.
    
    Args:
        data: Query results as list of dictionaries
        columns: Column names to check for negative values
        
    Returns:
        ValidationResult indicating if negative values were found
    """
    if not data:
        return ValidationResult(is_valid=True)
    
    df = pd.DataFrame(data)
    affected_rows = []
    negative_columns = []
    
    for col in columns:
        if col in df.columns:
            # Handle numeric conversion
            numeric_col = pd.to_numeric(df[col], errors='coerce')
            negative_mask = numeric_col < 0
            if negative_mask.any():
                affected_rows.extend(df[negative_mask].index.tolist())
                negative_columns.append(col)
    
    if negative_columns:
        logger.warning(f"Found negative values in columns: {negative_columns}")
        return ValidationResult(
            is_valid=False,
            issue_type="negative_values",
            message=f"Negative values detected in columns: {', '.join(negative_columns)}. "
                    f"This may indicate refunds, data errors, or require filtering.",
            affected_rows=list(set(affected_rows)),
            severity="warning"
        )
    
    return ValidationResult(is_valid=True)


def check_missing_values(
    data: List[Dict[str, Any]],
    critical_columns: List[str] = ["order_id", "customer_id", "revenue"]
) -> ValidationResult:
    """
    Check for missing/NULL values in critical fields.
    
    Args:
        data: Query results as list of dictionaries
        critical_columns: Columns that should not have NULL values
        
    Returns:
        ValidationResult indicating if missing values were found
    """
    if not data:
        return ValidationResult(is_valid=True)
    
    df = pd.DataFrame(data)
    affected_rows = []
    missing_columns = []
    
    for col in critical_columns:
        if col in df.columns:
            null_mask = df[col].isna() | (df[col].astype(str).str.strip() == '')
            if null_mask.any():
                affected_rows.extend(df[null_mask].index.tolist())
                missing_columns.append(col)
    
    if missing_columns:
        logger.warning(f"Found missing values in critical columns: {missing_columns}")
        return ValidationResult(
            is_valid=False,
            issue_type="missing_values",
            message=f"Missing values in critical columns: {', '.join(missing_columns)}. "
                    f"Consider filtering out NULL values or investigating data quality.",
            affected_rows=list(set(affected_rows)),
            severity="error"
        )
    
    return ValidationResult(is_valid=True)


def check_statistical_anomalies(
    data: List[Dict[str, Any]],
    columns: List[str] = ["revenue", "quantity"],
    z_threshold: float = 3.0
) -> ValidationResult:
    """
    Check for statistical anomalies (outliers) using z-score.
    
    Args:
        data: Query results as list of dictionaries
        columns: Columns to check for outliers
        z_threshold: Z-score threshold for flagging outliers
        
    Returns:
        ValidationResult indicating if outliers were found
    """
    if not data or len(data) < 3:
        return ValidationResult(is_valid=True)
    
    df = pd.DataFrame(data)
    affected_rows = []
    anomaly_details = []
    
    for col in columns:
        if col in df.columns:
            numeric_col = pd.to_numeric(df[col], errors='coerce')
            
            # Skip if all values are NaN
            if numeric_col.isna().all():
                continue
                
            mean = numeric_col.mean()
            std = numeric_col.std()
            
            if std > 0:
                z_scores = np.abs((numeric_col - mean) / std)
                outlier_mask = z_scores > z_threshold
                
                if outlier_mask.any():
                    outlier_indices = df[outlier_mask].index.tolist()
                    affected_rows.extend(outlier_indices)
                    outlier_values = numeric_col[outlier_mask].tolist()
                    anomaly_details.append(
                        f"{col}: values {outlier_values} are {z_threshold}+ std devs from mean"
                    )
    
    if anomaly_details:
        logger.warning(f"Found statistical anomalies: {anomaly_details}")
        return ValidationResult(
            is_valid=False,
            issue_type="statistical_anomaly",
            message=f"Unusually high/low values detected: {'; '.join(anomaly_details)}. "
                    f"These may be outliers or require investigation.",
            affected_rows=list(set(affected_rows)),
            severity="warning"
        )
    
    return ValidationResult(is_valid=True)


def check_empty_results(
    data: List[Dict[str, Any]],
    query_context: Optional[str] = None
) -> ValidationResult:
    """
    Check if query returned empty results.
    
    Args:
        data: Query results as list of dictionaries
        query_context: Optional context about what the query was looking for
        
    Returns:
        ValidationResult indicating if results are empty
    """
    if not data:
        context_msg = f" for query: {query_context}" if query_context else ""
        logger.warning(f"Query returned empty results{context_msg}")
        return ValidationResult(
            is_valid=False,
            issue_type="empty_results",
            message=f"Query returned no results{context_msg}. "
                    f"This might indicate incorrect date ranges, filters, or data availability issues.",
            severity="error"
        )
    
    return ValidationResult(is_valid=True)


def check_business_logic(
    data: List[Dict[str, Any]],
    rules: Optional[Dict[str, Any]] = None
) -> ValidationResult:
    """
    Check for business logic violations.
    
    Args:
        data: Query results as list of dictionaries
        rules: Optional custom business rules to check
        
    Returns:
        ValidationResult indicating if business logic violations were found
    """
    if not data:
        return ValidationResult(is_valid=True)
    
    df = pd.DataFrame(data)
    issues = []
    
    # Check quantity * unit_price ≈ revenue (if applicable)
    if all(col in df.columns for col in ["quantity", "unit_price", "revenue"]):
        df_calc = df.copy()
        df_calc["expected_revenue"] = pd.to_numeric(df_calc["quantity"], errors='coerce') * \
                                       pd.to_numeric(df_calc["unit_price"], errors='coerce')
        df_calc["actual_revenue"] = pd.to_numeric(df_calc["revenue"], errors='coerce')
        
        # Allow 1% tolerance for floating point differences
        mismatch = np.abs(df_calc["expected_revenue"] - df_calc["actual_revenue"]) > \
                   (df_calc["expected_revenue"] * 0.01)
        mismatch = mismatch & df_calc["actual_revenue"].notna()
        
        if mismatch.any():
            issues.append("Revenue doesn't match quantity × unit_price for some rows")
    
    if issues:
        return ValidationResult(
            is_valid=False,
            issue_type="business_logic_violation",
            message=f"Business logic violations: {'; '.join(issues)}",
            severity="warning"
        )
    
    return ValidationResult(is_valid=True)


def run_all_validations(
    data: List[Dict[str, Any]],
    query_context: Optional[str] = None
) -> Tuple[bool, List[ValidationResult]]:
    """
    Run all validation checks on query results.
    
    Args:
        data: Query results as list of dictionaries
        query_context: Optional context about the query
        
    Returns:
        Tuple of (overall_valid, list of ValidationResults)
    """
    results = []
    
    # Run all checks
    results.append(check_empty_results(data, query_context))
    results.append(check_negative_values(data))
    results.append(check_missing_values(data))
    results.append(check_statistical_anomalies(data))
    results.append(check_business_logic(data))
    
    # Determine overall validity - fail if any error/critical issues
    overall_valid = all(
        r.is_valid or r.severity == "warning" 
        for r in results
    )
    
    # Log summary
    issues = [r for r in results if not r.is_valid]
    if issues:
        logger.info(f"Validation found {len(issues)} issues")
    else:
        logger.info("All validation checks passed")
    
    return overall_valid, results
