"""
Veritas Workflow Orchestration
Self-correction loop between Analyst and Critic agents
"""

import os
import sys
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.analyst import AnalystAgent, AnalystResponse
from agents.critic import CriticAgent, CriticFeedback
from core.database import get_database


@dataclass
class CorrectionStep:
    """Record of a single correction iteration."""
    iteration: int
    sql_query: str
    analyst_response: Dict[str, Any]
    critic_feedback: Dict[str, Any]
    was_corrected: bool
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "iteration": self.iteration,
            "sql_query": self.sql_query,
            "analyst_response": self.analyst_response,
            "critic_feedback": self.critic_feedback,
            "was_corrected": self.was_corrected,
            "timestamp": self.timestamp
        }


@dataclass
class VeritasResult:
    """Final result from the Veritas workflow."""
    success: bool
    question: str
    final_answer: Dict[str, Any]
    final_sql: str
    explanation: str
    correction_history: List[Dict[str, Any]]
    total_iterations: int
    total_time_ms: float
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "question": self.question,
            "final_answer": self.final_answer,
            "final_sql": self.final_sql,
            "explanation": self.explanation,
            "correction_history": self.correction_history,
            "total_iterations": self.total_iterations,
            "total_time_ms": self.total_time_ms
        }


class VeritasWorkflow:
    """
    Orchestrates the self-correcting workflow between Analyst and Critic agents.
    
    The workflow:
    1. Analyst generates SQL and executes query
    2. Critic validates the results
    3. If validation fails, Critic provides feedback
    4. Analyst refines query based on feedback
    5. Repeat until valid or max iterations reached
    """
    
    def __init__(
        self,
        max_iterations: int = 3,
        db_path: str = "veritas.db"
    ):
        """
        Initialize the Veritas workflow.
        
        Args:
            max_iterations: Maximum correction attempts before giving up
            db_path: Path to the SQLite database
        """
        self.max_iterations = max_iterations
        self.db = get_database(db_path)
        self.analyst = AnalystAgent(self.db)
        self.critic = CriticAgent()
        
        # Configure logging
        self._setup_logging()
        
        logger.info(f"VeritasWorkflow initialized with max_iterations={max_iterations}")
    
    def _setup_logging(self):
        """Configure structured logging for the workflow."""
        logger.remove()  # Remove default handler
        logger.add(
            sys.stderr,
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
                   "<level>{level: <8}</level> | "
                   "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
                   "<level>{message}</level>",
            level="INFO"
        )
        logger.add(
            "veritas_workflow.log",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
            level="DEBUG",
            rotation="10 MB"
        )
    
    def run(self, question: str) -> VeritasResult:
        """
        Execute the self-correcting workflow for a business question.
        
        Args:
            question: Natural language business question
            
        Returns:
            VeritasResult containing the final answer and correction history
        """
        import time
        start_time = time.time()
        
        logger.info(f"Starting Veritas workflow for question: {question}")
        
        correction_history: List[CorrectionStep] = []
        current_sql = ""
        analyst_response: Optional[AnalystResponse] = None
        critic_feedback: Optional[CriticFeedback] = None
        
        for iteration in range(1, self.max_iterations + 1):
            logger.info(f"=== Iteration {iteration}/{self.max_iterations} ===")
            
            # Step 1: Analyst generates/refines query and executes it
            if iteration == 1:
                logger.info("Analyst: Generating initial query")
                analyst_response = self.analyst.analyze(question)
            else:
                logger.info("Analyst: Refining query based on feedback")
                feedback_msg = critic_feedback.suggested_fix or critic_feedback.feedback_message
                analyst_response = self.analyst.analyze_with_refinement(
                    question=question,
                    previous_sql=current_sql,
                    feedback=feedback_msg
                )
            
            current_sql = analyst_response.sql_query
            
            # Check for analyst failure
            if not analyst_response.success:
                logger.error(f"Analyst failed: {analyst_response.error_message}")
                correction_history.append(CorrectionStep(
                    iteration=iteration,
                    sql_query=current_sql,
                    analyst_response=analyst_response.to_dict(),
                    critic_feedback={"error": "Analyst failed before validation"},
                    was_corrected=False
                ))
                continue
            
            # Step 2: Critic validates the results
            logger.info("Critic: Validating results")
            critic_feedback = self.critic.validate(analyst_response, question)
            
            # Record this iteration
            correction_step = CorrectionStep(
                iteration=iteration,
                sql_query=current_sql,
                analyst_response=analyst_response.to_dict(),
                critic_feedback=critic_feedback.to_dict(),
                was_corrected=not critic_feedback.is_valid
            )
            correction_history.append(correction_step)
            
            # Step 3: Check if we're done
            if critic_feedback.is_valid:
                logger.info("✓ Validation passed! Workflow complete.")
                break
            else:
                logger.warning(f"✗ Validation failed: {critic_feedback.feedback_message}")
                if iteration < self.max_iterations:
                    logger.info("Requesting correction from Analyst...")
        
        # Prepare final result
        total_time = (time.time() - start_time) * 1000
        
        if analyst_response and analyst_response.success:
            final_result = VeritasResult(
                success=critic_feedback.is_valid if critic_feedback else False,
                question=question,
                final_answer={
                    "data": analyst_response.results,
                    "columns": analyst_response.columns,
                    "row_count": len(analyst_response.results)
                },
                final_sql=analyst_response.sql_query,
                explanation=analyst_response.explanation,
                correction_history=[step.to_dict() for step in correction_history],
                total_iterations=len(correction_history),
                total_time_ms=total_time
            )
        else:
            final_result = VeritasResult(
                success=False,
                question=question,
                final_answer={"data": [], "columns": [], "row_count": 0},
                final_sql=current_sql,
                explanation="Failed to generate a valid answer after all attempts.",
                correction_history=[step.to_dict() for step in correction_history],
                total_iterations=len(correction_history),
                total_time_ms=total_time
            )
        
        logger.info(f"Workflow complete in {total_time:.2f}ms with {len(correction_history)} iterations")
        
        return final_result


def run_cli():
    """Run Veritas from command line."""
    import argparse
    from dotenv import load_dotenv
    
    load_dotenv()
    
    parser = argparse.ArgumentParser(description="Veritas - Self-Correcting Research System")
    parser.add_argument("question", nargs="?", help="Business question to analyze")
    parser.add_argument("--max-iterations", type=int, default=3, help="Max correction iterations")
    parser.add_argument("--db-path", default="veritas.db", help="Path to database file")
    
    args = parser.parse_args()
    
    if not args.question:
        # Interactive mode
        print("\n" + "="*60)
        print("  VERITAS - Self-Correcting Multi-Agent Research System")
        print("="*60 + "\n")
        
        question = input("Enter your business question: ").strip()
        if not question:
            print("No question provided. Exiting.")
            return
    else:
        question = args.question
    
    # Initialize and run workflow
    workflow = VeritasWorkflow(
        max_iterations=args.max_iterations,
        db_path=args.db_path
    )
    
    result = workflow.run(question)
    
    # Display results
    print("\n" + "="*60)
    print("  RESULTS")
    print("="*60)
    print(f"\n✓ Question: {result.question}")
    print(f"\n✓ SQL Query:\n  {result.final_sql}")
    print(f"\n✓ Explanation:\n  {result.explanation}")
    print(f"\n✓ Data ({result.final_answer['row_count']} rows):")
    
    for row in result.final_answer['data'][:10]:
        print(f"  {row}")
    
    if result.final_answer['row_count'] > 10:
        print(f"  ... and {result.final_answer['row_count'] - 10} more rows")
    
    print(f"\n✓ Correction History: {result.total_iterations} iteration(s)")
    for step in result.correction_history:
        status = "✓ Valid" if not step['was_corrected'] else "✗ Corrected"
        print(f"  Iteration {step['iteration']}: {status}")
    
    print(f"\n✓ Total Time: {result.total_time_ms:.2f}ms")
    print("="*60 + "\n")


if __name__ == "__main__":
    run_cli()
