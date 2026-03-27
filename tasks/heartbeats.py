import sqlite3
import json
import asyncio
import time
import random
import os
import re
from nonebot import logger
from nonebot.adapters.onebot.v11 import Message, MessageSegment, GroupMessageEvent
from nonebot_plugin_htmlrender import get_new_page

from ..config_manager import ConfigManager
from ..message_builder import MessageBuilder

# 引入大神工具
from src.utils.basic_fx import read_json, write_json
from src.plugins.ds_analyzing.utils import get_ds_archives_info, get_ds_user_dynamic
from src.plugins.ds_analyzing import send_message_check

# ================= 辅助解析函数 =================
def parse_text_with_emo(text_str: str) -> Message:
    msg = Message()
    parts = re.split(r'(\[EMO:.*?\])', text_str)
    for part in parts:
        if part.startswith('[EMO:') and part.endswith(']'):
            msg += MessageSegment.image(part[5:-1])
        elif part:
            msg += MessageSegment.text(part)
    return msg

def get_media_segment(block: dict, base_dir: str, is_video: bool = False):
    local_file = block.get('local_file')
    src = block.get('src')
    if local_file and os.path.exists(os.path.join(base_dir, local_file)):
        path = f"file://{os.path.join(base_dir, local_file)}"
        logger.debug(f"媒体文件路径：{path}")
        return MessageSegment.video(path) if is_video else MessageSegment.image(path)
    if src:
        logger.debug(f"媒体文件链接：{path}")
        return MessageSegment.video(src.replace('http://', 'https://')) if is_video else MessageSegment.image(src)
    return None

class HeartbeatTasks:
    
    @classmethod
    async def render_thread_to_pic(cls, tid: str) -> MessageSegment:
        """访问外部网页渲染 4399 帖子长图"""
        url = f"https://cchelper.cczo.cc/bbs/4399/?tid={tid}"
        pic_save_dir = ConfigManager.image_path / "push" / "4399"
        pic_save_dir.mkdir(parents=True, exist_ok=True)
        pic_path = str(pic_save_dir / f"{tid}_{int(time.time())}.png")
        
        try:
            async with get_new_page(viewport={"width": 700, "height": 300}, device_scale_factor=2.0) as page:
                await page.goto(url, wait_until="networkidle", timeout=120000)
                await asyncio.sleep(1.5)  # 等待图片和图标加载完毕
                pic = await page.screenshot(full_page=True, path=pic_path)
                return MessageSegment.image(pic)
        except Exception as e:
            logger.error(f"渲染 4399 帖子 {tid} 长图失败: {e}")
            return None

    @classmethod
    async def check_4399_db_heartbeat(cls, bot, config: dict):
        """Pub/Sub 架构下的 4399 心跳"""
        db_path = ConfigManager.db_4399_path
        if not os.path.exists(db_path): return

        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute("SELECT tid FROM threads WHERE is_pushed = 0")
            update_tids = list(set([row['tid'] for row in cursor.fetchall()]))
            if not update_tids: return

            subs = config.get("subscriptions", {})
            
            # 从 ConfigManager 获取最新的绝对路径
            img_dir = str(ConfigManager.image_path / "4399")
            vid_dir = str(ConfigManager.media_path / "4399")
            
            for tid in update_tids:
                # 告警拦截
                if tid == "SYS_ALERT_COOKIE_EXPIRED":
                    await bot.send_group_msg(group_id=850991896, message=Message("⚠️ 【系统告警】 4399 爬虫 Cookie 已失效！请管理员更新！"))
                    cursor.execute("UPDATE threads SET is_pushed = 1 WHERE tid = ?", (tid,))
                    conn.commit()
                    continue

                cursor.execute("SELECT t.*, u.nickname FROM threads t LEFT JOIN users u ON t.author_uid = u.uid WHERE t.tid = ?", (tid,))
                thread = dict(cursor.fetchone() or {})
                if not thread: continue

                title = thread.get('title', '')
                author_name = thread.get('nickname') or '佚名'
                author_uid = str(thread.get('author_uid', ''))
                
                content_blocks = json.loads(thread.get('content_blocks', '[]'))
                full_text_for_check = title + "".join([b['text'] for b in content_blocks if b.get('type') == 'text'])

                # 提取节点
                forward_nodes = []
                video_msgs = []
                
                # 1. 渲染网页长图
                screenshot_msg = await cls.render_thread_to_pic(tid)
                
                # 2. 正文提取 (放入 forward_nodes)
                main_msg = Message(f"【{title}】\n作者：{author_name}\n\n")
                for b in content_blocks:
                    if b.get('type') == 'text': 
                        main_msg += parse_text_with_emo(b['text'] + "\n")
                    elif b.get('type') == 'image': 
                        img = get_media_segment(b, img_dir)
                        if img: forward_nodes.append(Message([img]))
                    elif b.get('type') == 'video':
                        vid = get_media_segment(b, vid_dir, True)
                        if vid: video_msgs.append(vid)
                if main_msg: forward_nodes.insert(0, main_msg)

                # 3. 评论提取 (放入 forward_nodes)
                cursor.execute("SELECT r.*, u.nickname FROM replies r LEFT JOIN users u ON r.author_uid = u.uid WHERE r.tid = ? ORDER BY r.publish_time ASC", (tid,))
                for reply_row in cursor.fetchall():
                    if len(forward_nodes) >= 20: break
                    reply = dict(reply_row)
                    rm = Message(f"💬 {reply.get('nickname') or '佚名'}：\n")
                    for b in json.loads(reply.get('content_blocks', '[]')):
                        if b.get('type') == 'text': rm += parse_text_with_emo(b['text'] + "\n")
                        elif b.get('type') == 'image': 
                            img = get_media_segment(b, img_dir)
                            if img: rm += img
                    forward_nodes.append(rm)

                # ================== 分发给订阅了该作者的群 ==================
                target_groups = {}
                if author_uid in subs: target_groups.update(subs[author_uid].get("groups", {}))
                if "3742399688" in subs: target_groups.update(subs["3742399688"].get("groups", {})) # 兼容写死的主键

                for str_gid, g_conf in target_groups.items():
                    gid = int(str_gid)
                    
                    # 黑名单过滤
                    if any(kw in full_text_for_check for kw in g_conf.get("black_words", [])):
                        logger.info(f"群 {gid} 触发黑名单过滤，跳过 4399 帖子 {tid}")
                        continue
                    
                    # 动态判定消息类型
                    v_cnt, i_cnt = thread.get('video_count', 0), thread.get('image_count', 0)
                    info_type = "视频" if v_cnt > 0 else "图文" if i_cnt > 0 else "文本"
                    
                    # -------- 阶段 A：组装并发送【第一条】（艾特 + Header + 长图） --------
                    first_msg = Message()
                    if g_conf.get("at_group_all_user"): 
                        first_msg += MessageSegment.at("all") + "\n"
                        
                    first_msg += Message(f"📢 来自 {author_name} 的 {info_type} 消息\n标题：{title}\n🔗 链接：https://cchelper.cczo.cc/bbs/4399/?tid={tid}")
                    
                    if screenshot_msg:
                        first_msg += Message("\n") + screenshot_msg

                    # 直接单条发送第一条消息
                    await MessageBuilder.push_to_targets(
                        bot, [gid], "group", [first_msg], 
                        {"is_forward": False, "separate_video": False}
                    )
                    await asyncio.sleep(1)

                    # -------- 阶段 B：组装并发送【第二条】（合并转发的图文及评论） --------
                    if g_conf.get("all_info_send", True) and forward_nodes:
                        await MessageBuilder.push_to_targets(
                            bot, [gid], "group", forward_nodes, 
                            {"is_forward": True, "separate_video": False}
                        )
                        await asyncio.sleep(1)
                        
                    # -------- 阶段 C：发送【第三条】（独立发送视频） --------
                    if g_conf.get("send_video", True) and video_msgs:
                        # 视频不能被放进合并转发，调用 MessageBuilder 逐条独立发送
                        await MessageBuilder.push_to_targets(
                            bot, [gid], "group", video_msgs, 
                            {"is_forward": False, "separate_video": True}
                        )
                        await asyncio.sleep(1)

                # 标记该帖的所有相关数据已推
                cursor.execute("UPDATE threads SET is_pushed = 1 WHERE tid = ?", (tid,))
                cursor.execute("UPDATE replies SET is_pushed = 1 WHERE tid = ?", (tid,))
                cursor.execute("UPDATE sub_replies SET is_pushed = 1 WHERE tid = ?", (tid,))
                conn.commit()
                logger.info(f"4399帖子 {tid} 已推送完毕")
                
        except Exception as e:
            logger.error(f"4399 心跳异常: {e}", exc_info=True)
        finally:
            if 'conn' in locals(): conn.close()

    @classmethod
    async def check_ds_dynamic_heartbeat(cls, bot, config: dict, update_mode=0):
        """Pub/Sub 架构下的大神动态监控"""
        subs = config.get("subscriptions", {})
        if not subs: return

        intro_data = read_json(tp="Introduction_v2") or {}
        
        for author_key, author_info in subs.items():
            author_name = author_info.get("name", "未知作者")
            groups_conf = author_info.get("groups", {})
            if not groups_conf: continue
            
            info = await get_ds_user_dynamic(user_key=author_key, tp="json")
            if '出错惹' in info or not info: continue
            
            last_time = intro_data.get(author_key, 0)
            new_time = int(info[0]['createTime'])
            message_list = []
            
            if update_mode == -1:
                intro_data[author_key] = new_time
                continue
                
            if last_time == 0 or update_mode == 1:
                msg_dict = await get_ds_archives_info(archives_key=info[0]['id'])
                message_list.append(msg_dict)
                intro_data[author_key] = new_time
            elif last_time < new_time:
                intro_data[author_key] = new_time
                for dynamic in info:
                    if int(dynamic['createTime']) > last_time:
                        msg_dict = await get_ds_archives_info(archives_key=dynamic['id'])
                        message_list.append(msg_dict)
            
            if not message_list: continue

            # ================== 分发给订阅了该作者的群 ==================
            for str_gid, g_conf in groups_conf.items():
                gid = int(str_gid)
                group_msg_list = []
                
                # 处理 @全体成员
                if g_conf.get("at_group_all_user"):
                    group_msg_list.append(MessageSegment.at("all"))
                
                # 遍历消息处理黑名单和视频过滤
                for m in message_list:
                    # 避免黑名单导致报错，先强转为 str 验证
                    if any(kw in str(m) for kw in g_conf.get("black_words", [])):
                        logger.info(f"大神推送群 {gid} 触发黑名单，跳过该条")
                        continue
                    
                    if isinstance(m, dict) and not g_conf.get("send_video", True):
                        import copy
                        m_copy = copy.deepcopy(m)
                        m_copy.pop("video", None) 
                        m_copy.pop("video_list", None)
                        group_msg_list.append(m_copy)
                    else:
                        group_msg_list.append(m)

                if not group_msg_list: continue

                # 构造虚拟事件调用你的专属发送组件
                fake_event = GroupMessageEvent(
                    time=int(time.time()), self_id=bot.self_id, post_type="message", sub_type="normal",
                    user_id=bot.self_id, message_type="group", message_id=random.randint(900000000, 999999999),
                    group_id=gid, message=Message("网易大神 定时推送"), raw_message="网易大神 定时推送",
                    font=0, sender={"user_id": bot.self_id, "nickname": "定时任务"}
                )
                await send_message_check(bot=bot, event=fake_event, matcher=None, message=group_msg_list)
                await asyncio.sleep(1)

        write_json(tp="Introduction_v2", data=intro_data)

    @classmethod
    async def check_and_fix_bot_group_card(cls, bot, config: dict):
        """心跳 2：检查并修复机器人群名片"""
        card_config_path = ConfigManager.data_path / "change_card_config.json"
        card_record_path = ConfigManager.data_path / "change_card_record.json"
        
        card_config = ConfigManager.read_json(card_config_path)
        if not card_config:
            card_config = {
                "send_warning": True,
                "default_nickname_list": ["小天才七七", "小可爱七七", "七七小天才", "七七小可爱"],
                "send_warning_failed": [],
                "last_run_timestamp": time.time()
            }
            ConfigManager.write_json(card_config_path, card_config)

        current_time = time.time()
        if current_time - card_config.get("last_run_timestamp", 0) > 86400:
            card_config["send_warning_failed"] = []
            card_config["last_run_timestamp"] = current_time
            ConfigManager.write_json(card_config_path, card_config)

        default_names = card_config.get("default_nickname_list", ["小天才七七"])
        failed_groups = card_config.get("send_warning_failed", [])
        
        try:
            group_list = await bot.get_group_list(no_cache=True)
        except Exception:
            return

        for group in group_list:
            gid = group['group_id']
            if gid in failed_groups: continue
            
            try:
                member_info = await bot.get_group_member_info(group_id=gid, user_id=bot.self_id, no_cache=True)
                if not member_info: continue
                
                current_card = member_info.get('card', '')
                if current_card not in default_names:
                    await bot.set_group_card(group_id=gid, user_id=bot.self_id, card=default_names[0])
                    
                    if card_config.get("send_warning", True) and current_card != "":
                        try:
                            await bot.send_group_msg(group_id=gid, message=f"⚠️ 检测到非法昵称！已重置为: {default_names[0]}")
                        except Exception as e:
                            failed_groups.append(gid)
                            ConfigManager.write_json(card_config_path, card_config)
            except Exception:
                continue

    @classmethod
    async def refresh_group_cache(cls, bot, config: dict):
        """心跳 3：刷新群缓存"""
        try:
            await bot.get_group_list(no_cache="true")
            await bot.get_friend_list(no_cache="true")
            logger.debug(f"✅ 缓存刷新完成")
        except Exception as e:
            logger.error(f"❌ 缓存刷新失败: {e}")