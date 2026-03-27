import json
import threading
import os
from pathlib import Path
from nonebot import logger

class ConfigManager:
    _lock = threading.Lock()
    
    # ================= 强制使用绝对路径 =================
    # 使用 .resolve() 确保它是一个真正的系统绝对路径
    original_path = Path("/app/qi-dev").resolve()
    
    data_path = original_path / "data"
    image_path = original_path / "images"
    media_path = original_path / "media"
    
    # 配置文件路径
    push_config_path = data_path / "config_json" / "push_config.json"
    heart_config_path = data_path / "config_json" / "heart_push.json"
    api_config_path = data_path / "config_json" / "api_config.json"
    db_4399_path = data_path / "database" / "bbs_4399.db"
    
    # 渲染与模板路径
    html_template_path = data_path / "html" / "template" / "qspush"
    html_render_path = data_path / "html" / "rendering_html" / "push"

    @classmethod
    def init_dirs(cls):
        """初始化必要目录"""
        for path in [cls.data_path, cls.image_path, cls.media_path, cls.html_template_path, cls.html_render_path]:
            path.mkdir(parents=True, exist_ok=True)
            
        for file_path in [cls.push_config_path, cls.heart_config_path, cls.api_config_path]:
            if not file_path.exists():
                cls.write_json(file_path, {})

    @classmethod
    def read_json(cls, path: Path) -> dict:
        with cls._lock:
            try:
                if not path.exists(): return {}
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"读取配置失败 {path}: {e}")
                return {}

    @classmethod
    def write_json(cls, path: Path, data: dict):
        with cls._lock:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            except Exception as e:
                logger.error(f"写入配置失败 {path}: {e}")

    # 快捷读取方法
    @classmethod
    def get_push_config(cls): return cls.read_json(cls.push_config_path)
    @classmethod
    def get_heart_config(cls): return cls.read_json(cls.heart_config_path)
    @classmethod
    def get_api_config(cls): return cls.read_json(cls.api_config_path)