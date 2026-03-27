import time
import re
from pathlib import Path
from typing import Any
from nonebot_plugin_htmlrender import get_new_page
from nonebot.adapters.onebot.v11 import MessageSegment
from nonebot import logger

class HTMLRenderer:
    @staticmethod
    async def render_jinja_template(template_path: str, data: dict) -> str:
        """渲染已有 Jinja2 模板"""
        from jinja2 import Template
        with open(template_path, 'r', encoding='utf-8') as file:
            template = Template(file.read())
        return template.render(timestamp=time.strftime("%Y-%m-%d %H:%M:%S"), **data)

    @staticmethod
    async def html_to_pic(html_path: str, pic_path: str) -> MessageSegment:
        """HTML 文件转图片 (绝对路径强绑定版)"""
        # 1. 强制解析为系统真实的绝对路径
        abs_html = Path(html_path).resolve()
        abs_pic = Path(pic_path).resolve()
        
        # 2. 检查 HTML 模板到底存不存在
        if not abs_html.exists():
            logger.error(f"❌ 找不到 HTML 模板文件: {abs_html}")
            return MessageSegment.text(f"[渲染失败: 找不到文件 {abs_html.name}]")

        # 3. 确保图片保存父目录存在
        abs_pic.parent.mkdir(parents=True, exist_ok=True)
        
        # 4. 生成标准的 file:// 协议 URI (跨平台安全)
        file_uri = abs_html.as_uri()
        
        try:
            async with get_new_page(viewport={"width": 700, "height": 300}, device_scale_factor=2.0) as page:
                # 使用标准的 file_uri 加载页面
                await page.goto(file_uri, wait_until="networkidle", timeout=60000)
                pic = await page.screenshot(full_page=True, path=str(abs_pic))
                return MessageSegment.image(pic)
        except Exception as e:
            logger.error(f"HTML截图失败: {e}")
            return MessageSegment.text(f"[渲染失败: {e}]")

    @classmethod
    def _json_to_html_nodes(cls, data: Any) -> str:
        """递归将 JSON 转换为 HTML 节点"""
        if isinstance(data, dict):
            html = "<ul class='json-dict'>"
            for k, v in data.items():
                html += f"<li><strong>{k}:</strong> {cls._json_to_html_nodes(v)}</li>"
            html += "</ul>"
            return html
        elif isinstance(data, list):
            html = "<div class='json-list'>"
            for item in data:
                html += f"<div class='list-item'>{cls._json_to_html_nodes(item)}</div>"
            html += "</div>"
            return html
        elif isinstance(data, str) and re.match(r'^https?://.*\.(png|jpe?g|gif|webp)(\?.*)?$', data, re.I):
            return f"<img src='{data}' class='dynamic-img' loading='lazy'/>"
        else:
            return f"<span>{str(data)}</span>"

    @classmethod
    async def render_fallback_html(cls, json_data: Any, pic_path: str) -> MessageSegment:
        """万能 JSON 转 HTML 图文兜底渲染器"""
        base_css = """
        <style>
            body { font-family: 'PingFang SC', sans-serif; background: #f4f5f7; padding: 20px; color: #333; }
            .container { background: #fff; border-radius: 12px; padding: 20px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }
            .json-dict { list-style: none; padding-left: 15px; border-left: 2px solid #e1e4e8; }
            .json-dict li { margin-bottom: 8px; font-size: 15px; line-height: 1.6;}
            .json-list { display: flex; flex-direction: column; gap: 15px; }
            .list-item { background: #fafafa; padding: 15px; border-radius: 8px; border: 1px solid #eee; }
            .dynamic-img { max-width: 100%; border-radius: 8px; margin-top: 10px; display: block; }
            h2 { text-align: center; color: #4CAF50; border-bottom: 2px solid #4CAF50; padding-bottom: 10px; }
        </style>
        """
        html_content = f"<!DOCTYPE html><html><head>{base_css}</head><body>" \
                       f"<div class='container'><h2>💡 智能数据推送</h2>{cls._json_to_html_nodes(json_data)}</div>" \
                       f"</body></html>"
                       
        from .config_manager import ConfigManager
        temp_html_path = ConfigManager.html_render_path / f"fallback_{int(time.time())}.html"
        temp_html_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(temp_html_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        
        return await cls.html_to_pic(str(temp_html_path), pic_path)

    @classmethod
    async def render_dynamic_template(cls, tpl_name: str, data: Any) -> MessageSegment:
        """加载用户指定的 HTML 模板，注入数据并渲染为图片"""
        from .config_manager import ConfigManager
        template_path = ConfigManager.html_template_path / tpl_name
        
        if not template_path.exists():
            logger.error(f"自定义模板不存在: {template_path}")
            return MessageSegment.text(f"[模板不存在: {tpl_name}]")
            
        pic_path = str(ConfigManager.image_path / "push" / f"dyn_{int(time.time())}.png")
        temp_html_path = ConfigManager.html_render_path / f"temp_dyn_{int(time.time())}.html"
        
        try:
            render_data = data if isinstance(data, dict) else {"data": data}
            html_text = await cls.render_jinja_template(str(template_path), render_data)
            
            with open(temp_html_path, "w", encoding="utf-8") as f:
                f.write(html_text)
                
            return await cls.html_to_pic(str(temp_html_path), pic_path)
            
        except Exception as e:
            logger.error(f"渲染动态模板 {tpl_name} 失败: {e}")
            return MessageSegment.text(f"[模板渲染异常: {e}]")