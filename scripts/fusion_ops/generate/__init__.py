"""Lightweight operator generation pipeline.

Replaces the deprecated driver (scripts/driver/) with a clean,
single-file pipeline that reuses sub-agent prompts by path reference.
"""

from .pipeline import run_pipeline, PipelineConfig, PipelineResult, StepResult
