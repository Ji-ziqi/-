from typing import List, Dict, Tuple
import aiohttp
import logging
import re
from fastapi import HTTPException
from backend.config import settings

# 配置日志
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class DeepSeekService:
    """DeepSeek API 翻译服务封装类（增强序号约束）"""

    def __init__(self):
        """初始化服务，加载API配置"""
        self.api_key = settings.DEEPSEEK_API_KEY
        self.api_url = settings.DEEPSEEK_API_URL
        self.model = settings.DEEPSEEK_MODEL

        # 验证配置完整性
        if not self.api_key or not self.api_url:
            raise HTTPException(
                status_code=500,
                detail="未配置DeepSeek API密钥或地址，请检查系统设置"
            )

    def _build_headers(self) -> Dict[str, str]:
        """构建API请求头（包含认证信息）"""
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }

    def _build_payload(self, prompt: str, total_count: int, format_examples: str) -> Dict:
        """构建请求体，明确指定翻译规则、总条数和格式示例"""
        return {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": f"""你是专业的中英文翻译助手，必须严格遵守以下规则：
1. 输入文本按序号（如"1. " "2. "）分隔，共{total_count}条，序号从1到{total_count}。
2. 每条翻译必须保留原有序号，且序号与内容严格对应（1对应1，2对应2，直至{total_count}）。
3. 禁止使用/、\符号，仅可使用常规标点（逗号、句号等）。
4. 不得合并、拆分或遗漏任何条目，输出总条数必须为{total_count}条。
5. 每条内容写在同一行，不得换行，不得添加额外文本（包括解释、说明）。
6. 输出格式必须与输入格式一致，例如输入包含类似：
{format_examples}
这样的序号结构，你的翻译结果也必须保持相同的序号格式，每条翻译前明确标注序号（如"1. " "2. "）。
7. 保持翻译的整体性
8. 保留原文的语气和情感色彩
9. 语言风格自然口语化，符合英文表达习惯
"""
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.1,  # 降低随机性，确保指令严格执行
            "max_tokens": 8000  # 增加token上限，适配长文本
        }

    async def _call_api(self, prompt: str, total_count: int, format_examples: str) -> str:
        """调用DeepSeek API，发送拼接后的文本并返回原始响应"""
        try:
            # 创建异步HTTP会话
            async with aiohttp.ClientSession() as session:
                # 发送POST请求
                async with session.post(
                        url=self.api_url,
                        headers=self._build_headers(),
                        json=self._build_payload(prompt, total_count, format_examples),
                        timeout=settings.API_TIMEOUT
                ) as response:
                    # 处理非200状态码
                    if response.status != 200:
                        error_detail = await response.text()
                        logger.error(f"API请求失败 [{response.status}]: {error_detail}")
                        raise HTTPException(
                            status_code=500,
                            detail=f"翻译服务异常（状态码：{response.status}）"
                        )

                    # 解析成功响应
                    result = await response.json()
                    if not result.get("choices"):
                        raise HTTPException(
                            status_code=500,
                            detail="翻译结果为空，未获取到有效内容"
                        )

                    # 返回翻译文本
                    return result["choices"][0]["message"]["content"].strip()

        except aiohttp.ClientError as e:
            logger.error(f"网络请求异常: {str(e)}")
            raise HTTPException(status_code=500, detail="翻译服务网络连接失败")
        except TimeoutError:
            logger.error("API请求超时")
            raise HTTPException(status_code=504, detail="翻译服务请求超时")
        except Exception as e:
            logger.error(f"API调用异常: {str(e)}")
            raise HTTPException(status_code=500, detail="翻译服务内部错误")

    async def translate_batch(self, subtitles: List[Dict]) -> List[Dict]:
        """批量翻译字幕（核心方法：处理文本拼接、API调用和结果解析）"""
        total_count = len(subtitles)
        if total_count == 0:
            logger.warning("传入的字幕列表为空")
            return []

        # 1. 提取原始文本与序号（用于拼接和后续匹配）
        original_texts: List[Tuple[int, str]] = [
            (sub["index"], sub["original"]) for sub in subtitles
        ]
        logger.debug(f"开始处理{total_count}条字幕翻译")

        # 2. 生成格式示例（展示序号格式给API）
        example_size = min(3, total_count)  # 最多展示3条示例
        format_examples = "\n".join([
            f"{idx + 1}. {text[:50]}..."  # 截取前50字符避免示例过长
            for idx, (_, text) in enumerate(original_texts[:example_size])
        ])
        logger.debug(f"生成格式示例: \n{format_examples}")

        # 3. 拼接带序号的批量文本（核心拼接逻辑）
        indexed_texts = [
            f"{idx + 1}. {text}"
            for idx, (_, text) in enumerate(original_texts)
        ]
        merged_text = "\n".join(indexed_texts)
        prompt = f"请翻译以下{total_count}条内容，严格按序号一一对应，确保输出{total_count}条：\n{merged_text}"
        logger.debug(f"生成翻译提示词: \n{prompt[:200]}...")  # 只展示前200字符

        # 4. 调用API上传拼接后的文本
        translated_merged = await self._call_api(prompt, total_count, format_examples)
        logger.debug(f"API返回原始结果: \n{translated_merged}")

        # 5. 解析翻译结果（按序号匹配）
        translated_map = {}
        # 正则匹配序号（1. 到 total_count.）和对应的内容
        pattern = re.compile(rf"(\d+)\.([\s\S]*?)(?=\n\d+\.|$)")
        matches = pattern.findall(translated_merged)

        for idx_str, text in matches:
            try:
                idx = int(idx_str)
                if 1 <= idx <= total_count:
                    # 清洗文本（移除特殊符号和多余空格）
                    cleaned_text = text.strip().replace("\n", "").replace("/", "").replace("\\", "").replace("  ", " ")
                    translated_map[idx] = cleaned_text
                    logger.debug(f"匹配到序号{idx}的翻译结果")
            except ValueError:
                logger.warning(f"无效的序号格式: {idx_str}，跳过该条目")

        # 6. 容错处理：补充缺失的序号
        for idx in range(1, total_count + 1):
            if idx not in translated_map:
                logger.warning(f"序号{idx}的翻译结果缺失，自动补充空值")
                translated_map[idx] = ""  # 可用原文或提示文本替换

        # 7. 最终数量校验
        if len(translated_map) != total_count:
            logger.error(f"翻译结果数量不匹配：原始{total_count}条，实际{len(translated_map)}条")
            raise HTTPException(
                status_code=500,
                detail=f"翻译结果匹配失败，原始{total_count}条，实际{len(translated_map)}条"
            )

        # 8. 构建最终结果（保留原始元数据）
        cleaned_original_map = {idx: text.replace("\n", "") for idx, text in original_texts}
        result = [
            {
                "index": idx,
                "timestamp": subtitles[idx - 1]["timestamp"].replace("\n", ""),
                "original": cleaned_original_map[subtitles[idx - 1]["index"]],
                "translated": translated_map[idx]
            }
            for idx in range(1, total_count + 1)
        ]

        logger.debug(f"{total_count}条字幕翻译处理完成")
        return result


async def translate_content(subtitles: List[Dict]) -> List[Dict]:
    """对外暴露的翻译接口，封装服务初始化和异常处理"""
    try:
        service = DeepSeekService()
        return await service.translate_batch(subtitles)
    except Exception as e:
        logger.error(f"批量翻译失败: {str(e)}")
        raise  # 向上传递异常，由调用方处理







