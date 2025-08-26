# backend/services/subtitle_processor.py
from pathlib import Path
import srt
from fastapi import HTTPException
import logging

logger = logging.getLogger(__name__)


async def process_subtitle_file(file_path: Path) -> list:
    """通过文件路径读取内容并解析SRT（保留以兼容旧代码）"""
    try:
        with open(file_path, 'rb') as f:
            content = f.read()
        return await process_subtitle_content(content, file_path.name)
    except Exception as e:
        logger.error(f"解析文件 {file_path} 失败: {str(e)}")
        raise HTTPException(500, f"解析字幕失败: {str(e)}")


async def process_subtitle_content(content: bytes, filename: str = "subtitle") -> list:
    """直接从内存中解析字幕内容，无需文件路径"""
    try:
        # 验证内容非空
        if len(content) == 0:
            raise HTTPException(400, f"文件 {filename} 内容为空")

        logger.info(f"文件 {filename} 原始内容长度: {len(content)} bytes")

        # 处理BOM和编码
        content = content.lstrip(b'\ufeff\xef\xbb\xbf')  # 去除BOM
        encodings = ['utf-8', 'gbk', 'gb2312', 'utf-16']
        decoded_content = None

        for encoding in encodings:
            try:
                decoded_content = content.decode(encoding)
                logger.info(f"成功使用 {encoding} 编码解析文件")
                break
            except UnicodeDecodeError:
                continue

        if decoded_content is None:
            raise HTTPException(400, f"文件 {filename} 编码无法解析")

        # 解析SRT
        subs = list(srt.parse(decoded_content))
        if not subs:
            raise HTTPException(400, f"文件 {filename} 无有效字幕内容")

        logger.info(f"成功解析 {len(subs)} 段字幕")

        return [
            {
                "index": sub.index,
                "timestamp": f"{sub.start} --> {sub.end}",
                "original": sub.content,
                "text": sub.content  # 兼容性字段
            }
            for sub in subs
        ]
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"解析内容失败: {str(e)}")
        raise HTTPException(500, f"解析字幕失败: {str(e)}")
