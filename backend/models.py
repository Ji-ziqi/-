from datetime import datetime
import enum
from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey, Float
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class SubtitleFile(Base):
    __tablename__ = "subtitle_files"
    __table_args__ = {'extend_existing': True}

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, index=True)
    # 移除 unique=True 约束，或改为与task_id组合唯一
    file_path = Column(String, index=True)  # 移除了 unique=True
    file_size = Column(Float)
    original_content = Column(Text, nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    task_id = Column(String, index=True, nullable=True)  # 新增：关联到具体任务


class TranslationResult(Base):
    __tablename__ = "translation_results"
    __table_args__ = {'extend_existing': True}

    id = Column(Integer, primary_key=True, index=True)
    subtitle_file_id = Column(Integer, ForeignKey("subtitle_files.id"))
    original_text = Column(Text)
    translated_text = Column(Text)
    model_used = Column(String)
    processing_time = Column(Float)
    timestamp = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class TranslationTask(Base):
    __tablename__ = "translation_tasks"
    __table_args__ = {'extend_existing': True}

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String, unique=True, index=True, nullable=False)
    status = Column(String, default=TaskStatus.PENDING.value)
    progress = Column(Integer, default=0)
    result_id = Column(Integer, ForeignKey("subtitle_files.id"))
    filename = Column(String, nullable=True)
    file_size = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    error_message = Column(Text, nullable=True)

