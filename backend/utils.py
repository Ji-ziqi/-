# backend/utils.py
import uuid
import time

def generate_task_id():
    """生成唯一任务ID，格式: 时间戳-随机UUID"""
    timestamp = int(time.time())
    unique_id = uuid.uuid4().hex[:8]
    return f"task_{timestamp}_{unique_id}"