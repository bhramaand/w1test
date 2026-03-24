"""In-memory task state management for long-running automation pipelines."""
import asyncio
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"
    SKIPPED = "skipped"


@dataclass
class StepState:
    name: str
    label: str
    status: StepStatus = StepStatus.PENDING
    message: str = ""
    artifacts: list[str] = field(default_factory=list)  # URLs or file paths


@dataclass
class Task:
    id: str
    prompt: str
    status: str = "running"          # running | done | error
    error: str = ""
    steps: list[StepState] = field(default_factory=list)
    result_url: str = ""             # final video URL served by FastAPI
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "prompt": self.prompt,
            "status": self.status,
            "error": self.error,
            "result_url": self.result_url,
            "steps": [
                {
                    "name": s.name,
                    "label": s.label,
                    "status": s.status,
                    "message": s.message,
                    "artifacts": s.artifacts,
                }
                for s in self.steps
            ],
        }


class TaskManager:
    """Singleton registry of running/completed tasks."""

    _tasks: dict[str, Task] = {}

    @classmethod
    def create(cls, prompt: str) -> Task:
        task_id = uuid.uuid4().hex
        task = Task(
            id=task_id,
            prompt=prompt,
            steps=[
                StepState("script", "Generate Script (ChatGPT)"),
                StepState("images", "Generate Images (Gemini)"),
                StepState("animate", "Animate with Lip Sync (Grok)"),
                StepState("assemble", "Assemble Final Video (CapCut)"),
            ],
        )
        cls._tasks[task_id] = task
        return task

    @classmethod
    def get(cls, task_id: str) -> Task | None:
        return cls._tasks.get(task_id)

    @classmethod
    def update_step(
        cls,
        task: Task,
        step_name: str,
        status: StepStatus,
        message: str = "",
        artifacts: list[str] | None = None,
    ) -> None:
        for step in task.steps:
            if step.name == step_name:
                step.status = status
                step.message = message
                if artifacts:
                    step.artifacts = artifacts
                break
        # Push update to SSE queue
        task.queue.put_nowait(task.to_dict())
