from pydantic import BaseModel
from typing import List, Optional, Dict
from enum import Enum

class TaskStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"

class SubtitleItem(BaseModel):
    index: int
    timestamp: str
    original: str
    translated: str

class SubtitleResult(BaseModel):
    index: int
    timestamp: str
    original: str
    translated: str

class TranslationResponse(BaseModel):
    results: List[SubtitleItem]  # 仅包含字幕结果列表

class FileUploadResponse(BaseModel):
    file_id: int
    filename: str
    message: str
    status: str

class TaskStatusResponse(BaseModel):
    task_id: str
    status: TaskStatus
    message: str
    results: Optional[List[SubtitleItem]] = None  # 任务完成时返回结果