"""
Critic Agent for Veritas
Validates Analyst output and provides feedback for corrections
"""

import os
from typing import Any, Dict, List, Optional
from dataclasses import dataclass

from loguru import logger

from agents.analyst import AnalystResponse
from utils.validators import (
    ValidationResult,
    run_all_validations,
    check_empty_results,
    check_negative_values,
    check_missing_values,
    check_statistical_anomalies
)


# Check for demo mode
DEMO_MODE = not os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY") == "your_openai_api_key_here"


@dataclass
class CriticFeedback:
    """Structured feedback from the Critic Agent."""
    is_valid: bool
    issues: List[Dict[str, Any]]
    feedback_message: str
    suggested_fix: Optional[str] = None
    severity: str = "info"  # "info", "warning", "error", "critical"
    demo_mode: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "issues": self.issues,
            "feedback_message": self.feedback_message,
            "suggested_fix": self.suggested_fix,
            "severity": self.severity,
            "demo_mode": self.demo_mode
        }


class CriticAgent:
    """
    Critic Agent that validates Analyst output and provides corrective feedback.
    
    This agent:
    1. Validates query results against business rules
    2. Checks for data quality issues
    3. Provides actionable feedback for query refinement
    4. Determines if results are acceptable or need correction
    """
    
    VALIDATION_PROMPT = """You are a data quality expert reviewing SQL query results for business validity.

Original Question: {question}
SQL Query: {sql}
Results Summary: {results_summary}
Number of rows: {row_count}

Validation Issues Found:
{validation_issues}

Based on the validation issues, provide:
1. A clear explanation of what's wrong (if anything)
2. Specific suggestions to fix the SQL query
3. Whether the results can be trusted as-is

Format your response as:
ASSESSMENT: [VALID/NEEDS_CORRECTION/CANNOT_ANSWER]
EXPLANATION: [Brief explanation of issues]
SUGGESTED_FIX: [Specific SQL modifications needed, or "None" if valid]
"""

    def __init__(self):
        """Initialize the Critic Agent."""
        self.demo_mode = DEMO_MODE
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        
        if self.demo_mode:
            self.client = None
            logger.info("CriticAgent initialized in DEMO MODE (no API key)")
        else:
            from openai import OpenAI
            self.client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            logger.info(f"CriticAgent initialized with model: {self.model}")
    
    def _call_llm(self, prompt: str) -> str:
        """Make an LLM API call for validation reasoning."""
        if self.demo_mode:
            raise RuntimeError("Cannot call LLM in demo mode")
            
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system", 
                        "content": "You are a strict data quality validator. Be thorough but fair in your assessments."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=500
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"LLM API call failed in Critic: {e}")
            raise
    
    def _run_validations(
        self, 
        results: List[Dict[str, Any]], 
        question: str
    ) -> List[ValidationResult]:
        """Run all validation checks on the results."""
        _, validations = run_all_validations(results, question)
        return validations
    
    def _summarize_results(self, results: List[Dict[str, Any]]) -> str:
        """Create a summary of results for LLM context."""
        if not results:
            return "Empty result set"
        
        # Show first few rows
        sample = results[:5]
        summary_lines = []
        for i, row in enumerate(sample):
            summary_lines.append(f"Row {i+1}: {row}")
        
        if len(results) > 5:
            summary_lines.append(f"... and {len(results) - 5} more rows")
        
        return "\n".join(summary_lines)
    
    def _format_validation_issues(self, validations: List[ValidationResult]) -> str:
        """Format validation issues for LLM context."""
        issues = [v for v in validations if not v.is_valid]
        
        if not issues:
            return "No validation issues found."
        
        lines = []
        for issue in issues:
            lines.append(f"- [{issue.severity.upper()}] {issue.issue_type}: {issue.message}")
        
        return "\n".join(lines)
    
    def _parse_llm_response(self, response: str) -> Dict[str, str]:
        """Parse the structured LLM response."""
        result = {
            "assessment": "VALID",
            "explanation": "",
            "suggested_fix": "None"
        }
        
        lines = response.strip().split("\n")
        current_key = None
        current_value = []
        
        for line in lines:
            if line.startswith("ASSESSMENT:"):
                if current_key and current_value:
                    result[current_key.lower()] = " ".join(current_value).strip()
                current_key = "assessment"
                current_value = [line.replace("ASSESSMENT:", "").strip()]
            elif line.startswith("EXPLANATION:"):
                if current_key and current_value:
                    result[current_key.lower()] = " ".join(current_value).strip()
                current_key = "explanation"
                current_value = [line.replace("EXPLANATION:", "").strip()]
            elif line.startswith("SUGGESTED_FIX:"):
                if current_key and current_value:
                    result[current_key.lower()] = " ".join(current_value).strip()
                current_key = "suggested_fix"
                current_value = [line.replace("SUGGESTED_FIX:", "").strip()]
            elif current_key:
                current_value.append(line.strip())
        
        # Don't forget the last key
        if current_key and current_value:
            result[current_key.lower()] = " ".join(current_value).strip()
        
        return result
    
    def _generate_demo_feedback(self, issues: List[Dict[str, Any]]) -> Dict[str, str]:
        """Generate feedback in demo mode without LLM."""
        if not issues:
            return {
                "assessment": "VALID",
                "explanation": "All validation checks passed.",
                "suggested_fix": "None"
            }
        
        # Analyze issues and generate appropriate feedback
        issue_types = [i.get("issue_type", "") for i in issues]
        explanations = []
        fixes = []
        
        if "negative_values" in issue_types:
            explanations.append("Found negative values in revenue/quantity columns")
            fixes.append("Add WHERE revenue > 0 to filter out refunds")
        
        if "missing_values" in issue_types:
            explanations.append("Missing values in critical columns")
            fixes.append("Add WHERE column IS NOT NULL for critical fields")
        
        if "empty_results" in issue_types:
            explanations.append("Query returned no results")
            fixes.append("Check date ranges or remove restrictive filters")
        
        if "statistical_anomaly" in issue_types:
            explanations.append("Detected statistical outliers in the data")
            fixes.append("Consider adding constraints to filter extreme values")
        
        return {
            "assessment": "NEEDS_CORRECTION" if explanations else "VALID",
            "explanation": "; ".join(explanations) if explanations else "No issues found",
            "suggested_fix": "; ".join(fixes) if fixes else "None"
        }
    
    def validate(
        self, 
        analyst_response: AnalystResponse, 
        question: str
    ) -> CriticFeedback:
        """
        Validate the Analyst's response.
        
        Args:
            analyst_response: Response from the Analyst Agent
            question: Original business question
            
        Returns:
            CriticFeedback with validation results and suggestions
        """
        logger.info("Critic validating Analyst response")
        
        # Check if analyst response itself failed
        if not analyst_response.success:
            logger.warning("Analyst response indicates failure")
            return CriticFeedback(
                is_valid=False,
                issues=[{
                    "type": "analyst_error",
                    "message": analyst_response.error_message
                }],
                feedback_message=f"The Analyst encountered an error: {analyst_response.error_message}",
                suggested_fix="Check the SQL syntax and ensure the query is valid for SQLite.",
                severity="error",
                demo_mode=self.demo_mode
            )
        
        # Run validation checks
        validations = self._run_validations(analyst_response.results, question)
        
        # Collect issues
        issues = []
        max_severity = "info"
        severity_order = {"info": 0, "warning": 1, "error": 2, "critical": 3}
        
        for v in validations:
            if not v.is_valid:
                issues.append(v.to_dict())
                if severity_order.get(v.severity, 0) > severity_order.get(max_severity, 0):
                    max_severity = v.severity
        
        # If there are issues, get feedback (LLM or demo mode)
        if issues:
            logger.info(f"Found {len(issues)} validation issues")
            
            if self.demo_mode:
                # Use rule-based feedback in demo mode
                parsed = self._generate_demo_feedback(issues)
            else:
                # Use LLM for more sophisticated feedback
                prompt = self.VALIDATION_PROMPT.format(
                    question=question,
                    sql=analyst_response.sql_query,
                    results_summary=self._summarize_results(analyst_response.results),
                    row_count=len(analyst_response.results),
                    validation_issues=self._format_validation_issues(validations)
                )
                
                llm_response = self._call_llm(prompt)
                parsed = self._parse_llm_response(llm_response)
            
            is_valid = parsed["assessment"] == "VALID"
            suggested_fix = parsed["suggested_fix"] if parsed["suggested_fix"] != "None" else None
            
            return CriticFeedback(
                is_valid=is_valid,
                issues=issues,
                feedback_message=parsed["explanation"],
                suggested_fix=suggested_fix,
                severity=max_severity,
                demo_mode=self.demo_mode
            )
        
        # No issues found
        logger.info("Validation passed with no issues")
        return CriticFeedback(
            is_valid=True,
            issues=[],
            feedback_message="Results validated successfully. No issues found.",
            severity="info",
            demo_mode=self.demo_mode
        )
    
    def generate_correction_guidance(
        self, 
        question: str,
        sql: str,
        issues: List[Dict[str, Any]]
    ) -> str:
        """
        Generate specific guidance for correcting the query.
        
        Args:
            question: Original question
            sql: Current SQL query
            issues: List of issues found
            
        Returns:
            Correction guidance string for the Analyst
        """
        issue_descriptions = []
        for issue in issues:
            issue_descriptions.append(f"- {issue.get('issue_type', 'unknown')}: {issue.get('message', '')}")
        
        guidance = f"""
The query needs correction due to the following issues:
{chr(10).join(issue_descriptions)}

Please modify the query to:
1. Filter out problematic data (e.g., WHERE revenue >= 0 for non-negative revenue)
2. Handle NULL values appropriately (e.g., WHERE column IS NOT NULL)
3. Add appropriate constraints to avoid returning anomalous data
4. Ensure the query logic matches the business intent of: "{question}"
"""
        
        return guidance.strip()
