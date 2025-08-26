# backend/endpoints/translation.py
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
import time
import uuid
import threading
import asyncio
from datetime import datetime
from sqlalchemy.orm import Session
import logging

from backend.services import translate_content, process_subtitle_content
from backend.services import validate_file_size, validate_file_type
from backend.config import settings
from backend.schemas.response import TaskStatusResponse
from backend.db import get_db, SessionLocal
from backend.models import SubtitleFile, TranslationResult, TranslationTask

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter()


def run_async_in_thread(coro):
    """仅用于同步线程中运行异步函数（如后台任务）"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def process_translation_task(file_content, file_name, file_size, task_id):
    """线程安全的翻译任务处理函数（直接处理内存内容）"""
    db = SessionLocal()
    try:
        task = db.query(TranslationTask).filter(TranslationTask.task_id == task_id).first()
        if not task:
            raise Exception(f"任务 {task_id} 不存在")

        task.status = "processing"
        task.progress = 10
        db.commit()

        # 直接在内存中解析字幕内容
        logger.info(f"开始解析字幕内容: {file_name}")
        structured_subs = run_async_in_thread(process_subtitle_content(file_content, file_name))

        # 验证解析结果
        if not structured_subs or not isinstance(structured_subs, list):
            raise Exception("字幕解析失败，未获得有效字幕列表")
        if len(structured_subs) == 0:
            raise Exception("字幕文件中未包含任何有效字幕段")

        logger.info(f"成功解析 {len(structured_subs)} 段字幕")

        # 翻译处理
        task.progress = 30  # 解析完成，开始翻译
        db.commit()

        logger.info(f"开始翻译，共 {len(structured_subs)} 段字幕")
        translated_subtitles = run_async_in_thread(translate_content(structured_subs))

        if not translated_subtitles or len(translated_subtitles) != len(structured_subs):
            raise Exception(
                f"翻译结果不完整，预期 {len(structured_subs)} 段，实际 {len(translated_subtitles) if translated_subtitles else 0} 段")

        # 计算处理时间
        processing_time = time.time() - task.created_at.timestamp()
        current_time = datetime.now()

        # 生成唯一的文件路径（使用task_id确保唯一性）
        unique_file_path = f"memory_{task_id}"  # 修改：使用task_id确保唯一

        # 保存字幕记录（不保存实际文件）
        subtitle_file = SubtitleFile(
            filename=file_name,
            file_path=unique_file_path,  # 修改：使用唯一路径
            file_size=file_size,
            uploaded_at=current_time,
            task_id=task_id,  # 新增：保存关联的task_id
            original_content=file_content.decode('utf-8', errors='ignore') if file_content else None
        )
        db.add(subtitle_file)
        db.commit()
        db.refresh(subtitle_file)

        # 保存翻译结果和时间戳
        task.progress = 70  # 翻译完成，开始保存结果
        db.commit()

        for idx, item in enumerate(translated_subtitles):
            translation = TranslationResult(
                subtitle_file_id=subtitle_file.id,
                original_text=item["original"],
                translated_text=item["translated"],
                timestamp=structured_subs[idx]["timestamp"],  # 保存时间戳
                model_used=settings.DEEPSEEK_MODEL,
                processing_time=round(processing_time, 2),
                created_at=current_time
            )
            db.add(translation)

        db.commit()
        logger.info(f"成功存储 {len(translated_subtitles)} 条翻译结果")

        # 更新任务状态
        task.status = "completed"
        task.progress = 100
        task.result_id = subtitle_file.id
        task.updated_at = datetime.now()  # 更新时间
        db.commit()

        logger.info(f"任务 {task_id} 处理完成")

    except Exception as e:
        logger.error(f"任务 {task_id} 处理失败: {str(e)}")
        try:
            db.rollback()  # 重要：发生错误时先回滚
            # 重新获取任务对象（因为回滚后原对象可能失效）
            task = db.query(TranslationTask).filter(TranslationTask.task_id == task_id).first()
            if task:
                task.status = "failed"
                task.error_message = str(e)
                task.updated_at = datetime.now()
                db.commit()
        except Exception as update_error:
            logger.error(f"更新任务失败状态时出错: {update_error}")
            db.rollback()
    finally:
        db.close()


@router.post(
    "/translate",
    response_model=TaskStatusResponse,
    summary="提交字幕翻译任务",
    description="上传SRT字幕文件并创建翻译任务，返回任务ID用于轮询状态"
)
async def create_translation_task(
        file: UploadFile = File(..., description="上传SRT字幕文件"),
        db: Session = Depends(get_db)
):
    try:
        # 验证文件合法性
        await validate_file_size(file)
        await validate_file_type(file, ['.srt'])

        # 预读取文件内容到内存
        file_content = await file.read()
        file_name = file.filename
        file_size = len(file_content)  # 使用实际内容大小

        # 生成任务ID
        timestamp = int(time.time())
        task_id = f"task_{timestamp}_{uuid.uuid4().hex[:8]}"

        # 创建任务记录
        task = TranslationTask(
            task_id=task_id,
            status="pending",
            progress=0,
            filename=file_name,  # 保存文件名
            file_size=file_size,  # 保存文件大小
            created_at=datetime.now(),
            updated_at=datetime.now()
        )
        db.add(task)
        db.commit()
        logger.info(f"创建翻译任务: {task_id}, 文件: {file_name}, 大小: {file_size} bytes")

        # 启动处理线程
        threading.Thread(
            target=process_translation_task,
            args=(file_content, file_name, file_size, task_id),
            daemon=True
        ).start()

        return {
            "task_id": task_id,
            "status": "pending",
            "progress": 0,
            "message": "翻译任务已创建，正在等待处理"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建任务失败: {str(e)}")
        db.rollback()  # 确保错误时回滚
        raise HTTPException(500, f"创建任务失败: {str(e)}")


@router.get(
    "/translate/status/{task_id}",
    response_model=TaskStatusResponse,
    summary="查询任务状态",
    description="通过任务ID查询翻译进度和结果"
)
async def check_task_status(
        task_id: str,
        db: Session = Depends(get_db)
):
    task = db.query(TranslationTask).filter(TranslationTask.task_id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")

    if task.status == "completed" and task.result_id:
        # 直接从数据库查询结果（包含时间戳）
        results = db.query(TranslationResult).filter(
            TranslationResult.subtitle_file_id == task.result_id
        ).order_by(TranslationResult.id).all()

        result_items = []
        for idx, item in enumerate(results):
            result_items.append({
                "index": idx + 1,
                "timestamp": item.timestamp,  # 直接从数据库获取
                "original": item.original_text,
                "translated": item.translated_text
            })

        return {
            "task_id": task.task_id,
            "status": task.status,
            "progress": task.progress,
            "results": result_items,
            "message": "翻译任务已完成"
        }

    # 返回当前状态
    response = {
        "task_id": task.task_id,
        "status": task.status,
        "progress": task.progress,
        "message": f"翻译任务当前状态: {task.status}"
    }

    if task.status == "failed" and task.error_message:
        response["error"] = task.error_message
        response["message"] = f"翻译任务失败: {task.error_message}"

    return response



