import time
import re
from typing import Tuple, Any, List
from nonebot import logger
from nonebot.adapters.onebot.v11 import Message, MessageSegment

from ..config_manager import ConfigManager
from ..html_renderer import HTMLRenderer
from ..api_fetcher import APIFetcher

# 引入基础工具
from src.utils.basic_fx import get_mday, timeStamp, get_now_timenum
from src.utils.ai_tools_fx import news_ai_analyzing

class BuiltInTasks:
    # 基础纯截图推送列表
    BASIC_PUSH_LIST = ['bl_hns', 'csdn', 'tieba', 'zhihu', 'it_home', 
                       'it_home_hot', 'it_home_weekly', 'it_home_monthly', 
                       'wx', 'td_in_hsry', 'hitokoto']

    @classmethod
    async def handle(cls, tp: str, config: dict) -> Tuple[bool, Any]:
        """处理内置类型推送"""
        now_date = get_mday(tp='ymd')
        
        # 1. 基础纯截图推送
        if tp in cls.BASIC_PUSH_LIST:
            html_path = ConfigManager.html_template_path / f"{tp}.html"
            pic_path = ConfigManager.image_path / "push" / tp / f"{now_date}-{time.time()}.png"
            ConfigManager.init_dirs()
            try:
                img_seg = await HTMLRenderer.html_to_pic(str(html_path), str(pic_path))
                return True, [img_seg]
            except Exception as e:
                logger.error(f"渲染基础推送 {tp} 失败: {e}")
                return True, [MessageSegment.text(f"渲染基础推送 {tp} 失败")]

        # 2. 语音及纯文本类
        if tp == 'audio_60s':
            audio = await cls._get_60s_audio()
            return True, [audio] if audio else [MessageSegment.text("获取60s新闻语音失败")]
            
        elif tp == 'day_info':
            return True, [MessageSegment.text(f"七七简报 [{now_date}]\n㊗️{now_date}生日的大小朋友们生日快乐！\n新版WEB简报已经上线，戳链接看每日热点~\nhttps://cchelper.cczo.cc/QBulletin/")]
            
        elif tp == 'author_words':
            return True, [MessageSegment.text("")]

        # 3. Epic 游戏
        elif tp == 'epic':
            game_info = await cls._fetch_data(['https://60s-api.viki.moe/v2/epic', "https://api.loccai.top/60s/v2/epic"], None)
            if game_info:
                return True, cls._build_epic_message(game_info)
            return True, [MessageSegment.text("获取EPIC游戏数据失败")]

        # 4. 复杂 HTML 模板渲染类
        elif tp == 'qq-day':
            return True, await cls._render_qq_day(now_date)
            
        elif tp == 'toutiao':
            data = await cls._fetch_data(['https://60s-api.viki.moe/v2/toutiao', "https://api.loccai.top/60s/v2/toutiao"], "data")
            return True, await cls._render_list_html(now_date, tp, data)
            
        elif tp == 'dy_hns':
            data = await cls._fetch_data(["https://api.loccai.top/60s/v2/douyin", "https://60s-api.viki.moe/v2/douyin"], "data")
            return True, await cls._render_list_html(now_date, "douyin", data, tp)
            
        elif tp == 'wb_hns':
            data = await cls._fetch_data(["https://api.loccai.top/hot_news/index.php?format=json&numbers=50&type=weibo"], None)
            if not data:
                data = await cls._fetch_data(["https://api.loccai.top/60s/v2/weibo"], "data")
            return True, await cls._render_list_html(now_date, "weibo", data, tp)
            
        elif tp == 'bd_hns':
            data = await cls._fetch_data(["https://api.loccai.top/hot_news/index.php?format=json&numbers=50&type=baidu"], None)
            return True, await cls._render_list_html(now_date, "baidu", data, tp)
            
        elif tp == '60s':
            data = await cls._fetch_data(["https://60s-api.viki.moe/v2/60s", "https://api.loccai.top/60s/v2/60s"], "data")
            if data and isinstance(data, dict) and data.get('news'):
                return True, await cls._render_60s_html(now_date, data['news'])
            return True, [MessageSegment.text("获取60S新闻数据失败")]

        elif tp == 'ai-news':
            return True, await cls._render_ai_news(now_date)

        return False, []

    # ================= 数据获取与组件处理 =================

    @staticmethod
    async def _fetch_data(urls: List[str], extract_path: str):
        """复用新版 APIFetcher 获取内置数据，确保正确解包返回值"""
        for url in urls:
            try:
                # 【终极修复点】：必须使用 render_mode, data 来接收并解包元组
                render_mode, data = await APIFetcher.fetch_custom_api(
                    "builtin", 
                    {"url": url, "extract_path": extract_path}
                )
                if render_mode != "error" and data is not None:
                    return data
            except Exception as e:
                logger.error(f"内置 API 请求异常 {url}: {e}")
        return None

    @classmethod
    async def _get_60s_audio(cls):
        info = await cls._fetch_data(['https://60s-api.viki.moe/v2/60s', "https://api.loccai.top/60s/v2/60s"], "data.audio.news")
        return MessageSegment.record(info) if info else None

    @classmethod
    def _build_epic_message(cls, data: dict) -> list:
        segments = []
        for game in data.get("data", []):
            current_price = "免费" if game.get("is_free_now") else game.get("original_price_desc")
            is_free = "是" if game.get("is_free_now") else "否"
            text_content = (
                f"游戏：{game.get('title')}\n"
                f"发行商：{game.get('seller')}\n"
                f"简介：{game.get('description')}\n"
                f"[IMG:{game.get('cover')}]\n"
                f"原价：{game.get('original_price_desc')}\n"
                f"现价：{current_price}\n"
                f"当前是否免费：{is_free}\n"
                f"免费开始时间：{game.get('free_start')}\n"
                f"免费结束时间：{game.get('free_end')}\n"
                f"🔗 直达链接：{game.get('link')}"
            )
            # 使用新版的富文本解析器，完美支持 [IMG:url]
            segments.append(APIFetcher.parse_rich_text(text_content))
        return segments

    # ================= HTML 模板渲染核心 =================

    @classmethod
    async def _render_qq_day(cls, now_date: str) -> list:
        day_info = await cls._fetch_data(["https://api.loccai.top/tyme/index.php?format=json"], "data")
        hitokoto = await cls._fetch_data(["https://api-hitokoto.loccai.top/?min_length=12&max_length=32&encode=json"], None)
        tih_info = await cls._fetch_data([f"https://api.loccai.top/today_in_history/index.php?format=json&date={get_mday(tp='md')}"], None)

        if not day_info: return [MessageSegment.text("获取七七日报数据失败")]
        if not hitokoto: hitokoto = {"hitokoto": "越想贴近事实，不明白的事情就越多。", "from": "宝石之国"}
            
        processed = cls._process_calendar_data(day_info, hitokoto, tih_info or [])
        return await cls._save_and_render_pic("qq-day", now_date, processed)

    @classmethod
    async def _render_list_html(cls, now_date: str, tp_type: str, data: list, folder_name: str = None) -> list:
        if not data: return [MessageSegment.text(f"获取 {tp_type} 数据失败")]
        folder = folder_name or tp_type
        processed = cls._process_list_data(data, tp_type)
        return await cls._save_and_render_pic(folder, now_date, processed, f"{tp_type}.html")

    @classmethod
    async def _render_60s_html(cls, now_date: str, news_list: list) -> list:
        list_items = [f'<li class="item"><div class="desc">{item}</div></li>' for item in news_list]
        processed = {"read_world_data": '<ul class="list">\n' + '\n'.join(list_items) + '\n</ul>'}
        return await cls._save_and_render_pic("60s", now_date, processed)

    @classmethod
    async def _render_ai_news(cls, now_date: str) -> list:
        hot_data = await cls._fetch_data(["https://api.loccai.top/hot_news/index.php?format=json&numbers=50&type=all"], None)
        if not hot_data: return [MessageSegment.text("获取AI新闻热搜数据失败")]
        
        ai_html_text = await news_ai_analyzing(hot_search_data=hot_data, is_refresh=False)
        if not ai_html_text: return [MessageSegment.text("AI生成总结失败")]
        
        original_file = ConfigManager.html_template_path / "ai-news.html"
        html_wait_file = ConfigManager.html_render_path / "ai_news" / f"{now_date}.html"
        pic_path = ConfigManager.image_path / "push" / "ai-news" / f"{now_date}-{time.time()}.png"
        
        ConfigManager.init_dirs()
        html_wait_file.parent.mkdir(parents=True, exist_ok=True)
        pic_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(original_file, 'r', encoding='utf-8') as f:
            html = f.read()
        html = html.replace("{{news_desc}}", '').replace('id="60rds-desc">', f'id="60rds-desc"><ul>{ai_html_text}</ul>')
        
        with open(html_wait_file, 'w', encoding='utf-8') as f:
            f.write(html)
            
        img_seg = await HTMLRenderer.html_to_pic(str(html_wait_file), str(pic_path))
        return [img_seg]

    @classmethod
    async def _save_and_render_pic(cls, folder: str, now_date: str, data: dict, template_name: str = None) -> list:
        template_name = template_name or f"{folder}.html"
        original_file = ConfigManager.html_template_path / template_name
        html_wait_file = ConfigManager.html_render_path / folder / f"{now_date}.html"
        pic_path = ConfigManager.image_path / "push" / folder / f"{now_date}-{time.time()}.png"
        
        html_wait_file.parent.mkdir(parents=True, exist_ok=True)
        pic_path.parent.mkdir(parents=True, exist_ok=True)
        
        html_text = await HTMLRenderer.render_jinja_template(str(original_file), data)
        with open(html_wait_file, 'w', encoding='utf-8') as f:
            f.write(html_text)
            
        img_seg = await HTMLRenderer.html_to_pic(str(html_wait_file), str(pic_path))
        return [img_seg]

    @staticmethod
    def _process_list_data(raw_data: list, tp: str) -> dict:
        list_items = []
        for i, item in enumerate(raw_data):
            hot_val = item.get('hot_value')
            hot_number = f"{int(hot_val)/10000:.1f}万" if str(hot_val).isdigit() else str(hot_val or '404')
            cover = item.get('cover', '')
            event_time = item.get('event_time', timeStamp(get_now_timenum(n=13)))
            title = item.get('title', '')
            link = item.get('link', '')
            desc = f">>> {item['desc']}" if item.get('desc') else ""
            
            li_html = f'''
            <li class="item">
                <div class="title">
                    <a href="{link}" target="_blank">{title}</a><div class="time">{event_time} | {desc}</div>
                </div>
                <div class="hot-value" onmouseover="adjustPreviewPosition(this)">
                    <div class="preview-trigger"></div>
                    <div class="preview-container">
                        <img src="{cover}" class="preview-image" loading="lazy">
                    </div>
                    <span class="hot-number">{hot_number}</span>
                </div>
            </li>'''
            list_items.append(li_html)

        js_code = '''<script>
        function adjustPreviewPosition(el) {
            const container = el.querySelector('.preview-container');
            const img = container.querySelector('img');
            const rect = el.getBoundingClientRect();
            container.classList.remove('preview-top', 'preview-bottom');
            if (window.innerHeight - rect.bottom > 200) { container.classList.add('preview-bottom'); } 
            else { container.classList.add('preview-top'); }
            container.style.opacity = '1'; container.style.visibility = 'visible';
        }
        document.querySelectorAll('.hot-value').forEach(el => {
            el.addEventListener('mouseleave', () => {
                const c = el.querySelector('.preview-container');
                c.style.opacity = '0'; c.style.visibility = 'hidden';
            });
        });
        </script>'''

        html_ul = f'<ul class="list">\n' + '\n'.join(list_items) + '\n</ul>'
        if tp in ['toutiao', 'douyin', 'baidu']:
            return {f"{tp}_data": html_ul, f"{tp}_js": js_code}
        return {f"{tp}_data": html_ul}

    @staticmethod
    def _process_calendar_data(data, hitokoto_data, tih_data) -> dict:
        result = {}
        try:
            pengzu_text = data['lunar']['pengZu'].replace(" ", "")
            result['day_info_desc_date_pengzu_text'] = "<br />".join([pengzu_text[i:i+4] for i in range(0, len(pengzu_text), 4)])
            
            lunar = data['lunar']
            solar_term = f"{lunar['solarTerm']}<b>第{lunar['solarTerm_DayIndex']}天</b>"
            phenology = lunar['phenologyDay'].replace("第", "<b>第").replace("天", "天</b>")
            result['day_info_desc_date_today_info'] = f"{solar_term} {phenology}"
            
            t_data = data['time']
            solar = data['solar']
            parts = list(filter(None, re.split(r'[年月日]', solar['solarDay'])))
            result['ymday'] = f"{parts[0]}-{parts[1].zfill(2)}-{parts[2].zfill(2)}<br /> {t_data['hour']}:{t_data['minute']}:{t_data['second']}"
            result['week'] = f"星<br />期<br /><b>{solar['week']}</b>"
            
            l_parts = list(filter(None, re.split(r'[年月日]', re.sub(r'^农历', '', lunar['LunarDay']))))
            result['day_info_desc_date_today_lunar'] = (
                f"{lunar['sixtyCycle']}{lunar['zodiac']}年<b>[{l_parts[0]}]</b><br />"
                f"{lunar['MonthSixtyCycle']}月<b>[{l_parts[1]}]</b><br />"
                f"{lunar['DaySixtyCycle']}日<b>[{l_parts[2]}]</b>"
            )
            
            result['day_info_desc_date_good'] = " ".join([f"<span>{i}</span> " for i in lunar.get('good_taboos', [])]) or "无"
            result['day_info_desc_date_bad'] = " ".join([f"<span>{i}</span> " for i in lunar.get('bad_taboos', [])]) or "无"
            festivals = [f"距<span>{f['name']}</span>还有<span>{f['days_until']+1}</span>天<br />" for f in data['more_festival']['all_Festival'][:6]]
            result['day_info_desc_text'] = "\n".join(festivals)
        except Exception as e:
            logger.error(f"解析日历核心数据出错: {e}")
        
        hk = {}
        if hitokoto_data and isinstance(hitokoto_data, dict): 
            hk = {'hitokoto_text': hitokoto_data.get('hitokoto',''), 'hitokoto_from': f"—— {hitokoto_data.get('from','')}"}
        th = {}
        if tih_data and isinstance(tih_data, list): 
            items = [f'<div class="history-item-year">{str(i.get("year","")).zfill(4)}</div><div class="history-item-title">{i.get("title","")}</div>' for i in tih_data]
            th['tih_info_desc_text_array'] = "<div class='history'>\n" + "\n".join(items) + "\n</div>"

        return {"day_info": result, "hitokoto_info": hk, "tih_info": th}