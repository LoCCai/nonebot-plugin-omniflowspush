import httpx
import json
import random
import time
import re
from typing import Any, Optional, Tuple, Union, List
from nonebot import logger
from nonebot.adapters.onebot.v11 import Message, MessageSegment

class APIFetcher:
    @staticmethod
    def replace_variables(text: str) -> str:
        """替换文本中的全局动态变量"""
        if not isinstance(text, str): return text
        text = text.replace("{timestamp}", str(int(time.time())))
        def rand_repl(match):
            return str(random.randint(int(match.group(1)), int(match.group(2))))
        text = re.sub(r"\{rand:(\d+)-(\d+)\}", rand_repl, text)
        return text

    @staticmethod
    def extract_json_path(data: Any, path: str) -> Any:
        """安全提取 JSON 嵌套路径"""
        if not path: return data
        for key in path.split('.'):
            if isinstance(data, dict) and key in data: data = data[key]
            elif isinstance(data, list) and key.isdigit() and int(key) < len(data): data = data[int(key)]
            else: return None
        return data

    @classmethod
    def parse_rich_text(cls, text: str) -> Message:
        """
        核心解析引擎：
        解析包含 [IMG:url], [EMO:url], <at:all>, <at:QQ号> 的字符串，转为 OneBot Message 对象
        """
        msg = Message()
        if not text:
            return msg
            
        # 匹配所有特殊标记
        pattern = r'(\[IMG:.*?\]|\[EMO:.*?\]|<at:.*?>)'
        parts = re.split(pattern, text)
        
        for part in parts:
            if not part:
                continue
            if part.startswith('[IMG:') and part.endswith(']'):
                msg += MessageSegment.image(part[5:-1])
            elif part.startswith('[EMO:') and part.endswith(']'):
                msg += MessageSegment.image(part[5:-1]) # 兼容 EMO 标签
            elif part.startswith('<at:') and part.endswith('>'):
                at_target = part[4:-1]
                if at_target.lower() == 'all':
                    msg += MessageSegment.at("all")
                elif at_target.isdigit():
                    msg += MessageSegment.at(int(at_target))
                else:
                    msg += MessageSegment.text(part) # 解析失败则原样输出
            else:
                msg += MessageSegment.text(part)
        return msg

    @classmethod
    def format_item(cls, item: Any, template: str) -> Message:
        """根据 text_template 将 JSON 映射并组装为 QQ 消息"""
        def replace_var(match):
            path = match.group(1).strip()
            val = item if not path or path in ["$", "this"] else cls.extract_json_path(item, path)
            if val is None: return ""
            if isinstance(val, bool): return "是" if val else "否"
            return str(val)

        # 1. 先进行 JSON 字段替换
        formatted_text = re.sub(r'\{([^{}]*)\}', replace_var, template)
        # 2. 将替换后的文本交给富文本解析引擎
        return cls.parse_rich_text(formatted_text)

    @classmethod
    async def fetch_custom_api(cls, api_name: str, api_config: dict, force_render: str = None) -> Tuple[str, Union[Any, List[Message], Message]]:
        """执行请求，统一返回：(渲染模式, 对应数据)"""
        url = cls.replace_variables(api_config.get("url", ""))
        method = api_config.get("method", "GET").upper()
        headers = {k: cls.replace_variables(v) for k, v in api_config.get("headers", {}).items()}
        params = {k: cls.replace_variables(v) for k, v in api_config.get("params", {}).items()}
        
        async with httpx.AsyncClient() as client:
            try:
                if method == "GET":
                    resp = await client.get(url, headers=headers, params=params, timeout=15)
                else:
                    data_str = cls.replace_variables(json.dumps(api_config.get("data", {})))
                    resp = await client.post(url, headers=headers, data=data_str, timeout=15)
                resp.raise_for_status()
                json_data = resp.json()
                
                # 鉴权
                if api_config.get("auth_path") and str(cls.extract_json_path(json_data, api_config.get("auth_path"))) != str(api_config.get("auth_value")):
                    return "error", [MessageSegment.text(f"API [{api_name}] 鉴权失败")]
                
                target_data = cls.extract_json_path(json_data, api_config.get("extract_path", ""))
                if target_data is None: target_data = json_data
                
                render_rule = force_render or api_config.get("default_rendering", "fallback")
                
                if render_rule.startswith("template://"):
                    html_tpl = render_rule.replace("template://", "")
                    return "html", {"template": html_tpl, "data": target_data}
                elif render_rule == "html":
                    html_tpl = api_config.get("html_template")
                    if html_tpl: return "html", {"template": html_tpl, "data": target_data}
                    return "fallback", target_data
                elif render_rule == "text":
                    text_tpl = api_config.get("text_template")
                    if text_tpl:
                        if isinstance(target_data, list):
                            return "text", [cls.format_item(item, text_tpl) for item in target_data]
                        return "text", [cls.format_item(target_data, text_tpl)]
                    if isinstance(target_data, list) and len(target_data) > 0 and isinstance(target_data[0], str):
                        return "text", [cls.format_item(item, "🔹 {$}") for item in target_data]
                    return "fallback", target_data
                return "fallback", target_data
                
            except Exception as e:
                logger.error(f"自定义 API {api_name} 请求异常: {e}")
                return "error", [MessageSegment.text(f"API 请求异常: {e}")]