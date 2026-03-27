

import os,time,datetime,httpx,aiohttp,asyncio,json,re,threading,uuid
from pathlib import Path
from typing import Tuple, Any, Union, Optional, List, Dict, Callable
from contextlib import suppress

import nonebot
from nonebot import get_driver, logger, require, get_bot
from nonebot.adapters.onebot.v11 import Message, MessageEvent, Bot, GroupMessageEvent,MessageSegment
from nonebot.adapters.onebot.v11.message import Message
from nonebot.adapters.onebot.v11.event import  MessageEvent
scheduler = require("nonebot_plugin_apscheduler").scheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.schedulers.asyncio import AsyncIOScheduler
# 引入analyzing 下崽器
require("src.plugins.nonebot_plugin_parser")
from src.plugins.nonebot_plugin_parser.download import StreamDownloader
StreamDownloader = StreamDownloader()
download_img = StreamDownloader.download_img
from src.utils.basic_fx import read_json,write_json,error_info,visit_url,get_mday,safe_check_file,timeStamp,get_now_timenum,get_bot_nickname
from src.utils.message_fx import send_forward_msg
from src.utils.ai_tools_fx import news_ai_analyzing
from src.utils.user_group_fx import *

'''从 Nonebot 库'''
require("nonebot_plugin_htmlrender")
from nonebot_plugin_htmlrender import (
    get_new_page,
)

module_name = "CC-Push-依赖"
# 全局任务存储
current_jobs = {}  # 推送名称 -> 任务ID的映射
su_group = 850991896
su_user = 1143785758

# 全局锁，防止多个任务同时修改配置文件
config_lock = threading.Lock()


# 配置路径
original_path = Path("/app/qi-dev")
data_path = original_path / "data"
image_path = original_path / "images"
# 推送配置
config_json_path = data_path / "push_config.json"
# 新闻
news_path = data_path / "QIQI-Bulletin" / "ai_news"
# 推送渲染
push_rendering_html_path = data_path / "html" / "rendering_html" / "push"
original_html_path = data_path  / "html" / "template" / "push"
# 更新
original_update_html_path = data_path  / "html" / "template" / "bot" / "update.html"
push_update_html_path = data_path / "html" / "rendering_html" / "bot" / "update"
archieves_image_path = image_path / "bot" / "update" / "archives"
update_image_path = image_path / "bot" / "update"


# 确保目录存在
# 确保目标目录存在
for path in [data_path, image_path, push_rendering_html_path, original_html_path, push_update_html_path, archieves_image_path, update_image_path]:
    safe_check_file(path, create_missing_dirs=True, is_directory=True)
for path in [config_json_path,original_update_html_path]:
    safe_check_file(path, create_missing_dirs=True, is_directory=False)

push_tp_list = ['qq-day','60s','ai-news','wb_hns','bd_hns','bl_hns','dy_hns','csdn','tieba','zhihu','it_home','wx','td_in_hsry','hitokoto','audio_60s','it_home','it_home_hot','it_home_weekly','it_home_monthly']
'''
推送类型列表
qq-day: 七七日报
60s: 60秒新闻
ai-news: AI资讯
wb_hns: 微博热点
bd_hns: 百度热点
bl_hns: 知乎热点
dy_hns: 豆瓣热点
csdn: CSDN资讯
tieba: 贴吧热点
zhihu: 知乎热门
it_home: IT日报资讯
wx: 微信公众号图片
td_in_hsry: 历史上的今天
hitokoto: 一言
audio_60s: 60秒新闻语音
'''

def generate_unique_filename(prefix: str) -> str:
    timestamp = timeStamp(get_now_timenum())
    return f"{prefix}_{timestamp}.jpg"

def build_epic_message(data: dict) -> list:
    message_segments = []
    
    for game in data["data"]:
        # 处理价格信息
        current_price = "免费" if game["is_free_now"] else game["original_price_desc"]
        is_free = "是" if game["is_free_now"] else "否"
        
        # 构建文本消息
        text_content = (
            f"游戏：{game['title']}\n"
            f"发行商：{game['seller']}\n"
            f"简介：{game['description']}\n"
            f"{MessageSegment.image(game['cover'])}\n"
            f"原价：{game['original_price_desc']}\n"
            f"现价：{current_price}\n"
            f"当前是否免费：{is_free}\n"
            f"免费开始时间：{game['free_start']}\n"
            f"免费结束时间：{game['free_end']}\n"
            f"戳我查看：{game['link']}"
        )
        
        # 创建消息段
        message_segments.append(Message(text_content))
    
    return message_segments

def read_config(tp):
    '''读取全局推送配置'''
    if tp =="" or tp == None:
        return None
    try:
        config_json = read_json(tp=tp,file_adress=config_json_path)
        return config_json
    except:
        error_info(error_list=[f"读取全局推送配置失败"])
        return None
def write_config(tp,config_json):
    '''写入全局推送配置'''
    if tp =="" or tp == None:
        return None
    try:
        write_json(tp=tp,file_adress=config_json_path,data=config_json)
        return True
    except:
        error_info(error_list=[f"写入全局推送配置失败"])

def reboot_push_service():
    """重启推送服务"""
    global current_jobs
    
    # 取消所有现有任务
    for job_id in list(current_jobs.values()):
        try:
            scheduler.remove_job(job_id)
        except Exception as e:
            logger.error(f"移除任务失败: {e}")
    current_jobs.clear()
    
    # 读取所有推送配置
    try:
        all_configs = read_json(file_adress=config_json_path) or {}
    except Exception as e:
        logger.info(f"读取推送配置失败: {e}")
        return
    
    # 添加新任务
    for push_name, config in all_configs.items():
        #对confif预检
        if isinstance(config,dict) and "push_tp" in config and "group" in config and "user" in config and "template" in config and "time" in config:
            # 读取推送数据
            try:
                cron_time = config.get("time", "")
                if not cron_time:
                    logger.info(f"推送配置 {push_name} 时间配置错误\n{config}")
                    continue
                else:
                    logger.info(f"推送配置 {push_name} 已读取")
                    try:
                        # 添加定时任务
                        job = scheduler.add_job(
                            execute_push,  # 实际执行推送的函数
                            CronTrigger.from_crontab(cron_time),
                            args=[push_name, config],
                            id=f"push_job_{push_name}",
                            max_instances=3,          # 允许最多3个并发实例
                            misfire_grace_time=360,  # 允许延迟6分钟内执行
                            coalesce=True,            # 合并多次未执行的任务
                            replace_existing=True     # 覆盖同名任务
                        )
                        current_jobs[push_name] = job.id
                        logger.info(f"推送任务 {push_name} \n执行时间: {cron_time} \n任务ID: {job.id} \n配置: {config.get('template','None')} \n群组: {config.get('group',[])} \n用户: {config.get('user',[])} \n")
                    except Exception as e:
                        logger.info(f"添加推送任务 {push_name} 失败: {e}")
            except Exception as e:
                logger.info(f"读取推送配置 {push_name} 失败: {e}")
        else:
            logger.info(f"推送配置 {push_name} 格式错误\n{config}")

# 更新任务函数
async def get_update_msg(version: str, update_contents: list, fix_contents: list):
    """
    获取更新日志内容
    :param version: 版本号
    :param update_contents: 更新内容列表
    :param fix_contents: 修复内容列表
    :return: 更新日志内容
    """
    # 处理更新内容
    processed = {
        "version": version,
        "contents": [
            {
                "title": "✨ 更新内容 ✨",
                "infos": update_contents
            },
            {
                "title": "🐞 修复内容 🐞",
                "infos": fix_contents if fix_contents else [{"text": "优化了部分函数内容", "image": ""}]
            }
        ]
    }
    # 保存渲染后的HTML文件
    html_path = push_update_html_path / f"{version}-{timeStamp(get_now_timenum())}.html"
    pic_path = update_image_path / f"{version}-{timeStamp(get_now_timenum())}.jpg"
    html_text = await render_template(original_update_html_path, processed)
    with open(html_path, 'w', encoding='utf-8') as file:
        file.write(html_text)
    # 保存渲染后的图片
    pic = await html_to_pic(html_path=html_path,pic_path=pic_path)
    return pic

async def save_images(images: list, content_type: str, index: int) -> list:
    """
    保存图片到本地
    :param images: 图片消息段列表
    :param content_type: 内容类型（update | fix）
    :param index: 所属内容序号
    :return: 保存路径列表
    """
    # 初始化变量
    saved_paths = []
    # 遍历图片消息段
    for i, img in enumerate(images):
        if img.type == "image":
            img_url = img.data.get("url", "")
            if not img_url:
                continue
            filename = generate_unique_filename(f"{index}_{content_type}_{i}")
            # 保存图片到本地
            '''
            async def download_img(
                url: str,
                *,
                img_name: str | None = None,
                proxy: str | None = None,
                ext_headers: dict[str, str] | None = None,
            ) -> Path:
            '''
            file_path = await download_img(url=img_url,img_name=filename)
            # 复制文件到指定目录
            save_path = archieves_image_path / filename
            try:
                file_path.rename(save_path)
            except Exception as e:
                logger.error(f"Path 方案 保存 图片失败: {e}")
                try:
                    import shutil
                    shutil.move(str(file_path), str(save_path))
                except Exception as e:
                    logger.error(f"Shutil 方案 保存 图片失败: {e}")
            saved_paths.append(str(save_path))
    return saved_paths

# 推送任务函数
async def execute_push(push_name: str, config: dict):
    """执行推送任务，并在推送前检查群组/用户有效性"""
    # 判断bot
    try:
        bot = get_bot()
    except Exception as e:
        logger.error(f"获取bot失败，本次推送失败 | {e}")
        return

    # 1. 获取当前有效的群组和好友列表（基础筛选）
    try:
        valid_groups, valid_users = await get_valid_contacts(bot)
    except Exception as e:
        logger.error(f"获取有效联系人失败: {e}")
        return

    # 2. 根据检查类型生成初步推送列表（应用黑名单/白名单/人数模式）
    preliminary_group_list, preliminary_user_list = await generate_preliminary_lists(
        config, valid_groups, valid_users, bot
    )
    
    if not preliminary_group_list and not preliminary_user_list:
        logger.warning(f"推送任务 {push_name} 无初步推送目标，跳过执行")
        return

    # 3. 对初步列表进行发送可达性验证，去除不可达的目标
    final_group_list, final_user_list, modified = await validate_send_accessibility(
        bot, preliminary_group_list, preliminary_user_list
    )
    
    # 4. 如果配置有变化，更新配置文件
    if modified:
        await update_config_with_final_lists(push_name, config, final_group_list, final_user_list)

    if not final_group_list and not final_user_list:
        logger.warning(f"推送任务 {push_name} 无有效推送目标，跳过执行")
        return

    # 5. 获取推送内容
    push_content = await get_push_content(config)
    if not push_content['re_content'] and not push_content['single_content']:
        logger.warning(f"推送任务 {push_name} 无推送内容，跳过执行")
        return

    # 6. 执行推送
    await execute_actual_push(
        push_name, config, final_group_list, final_user_list, 
        push_content, bot
    )
    
    logger.info(f"推送任务 {push_name} 完成 (模式: {config.get('check_type', 'default')})")

async def get_valid_contacts(bot) -> tuple:
    """获取当前有效的群组和好友列表（基础筛选）"""
    try:
        group_list = await bot.get_group_list(no_cache=True)
        friend_list = await bot.get_friend_list(no_cache=True)
        
        # 统一转为字符串格式便于比较
        valid_groups = {str(g["group_id"]) for g in group_list}
        valid_users = {str(f["user_id"]) for f in friend_list}
        
        logger.info(f"获取到 {len(valid_groups)} 个有效群组和 {len(valid_users)} 个有效用户")
        return valid_groups, valid_users
    except Exception as e:
        logger.error(f"获取有效联系人失败: {str(e)}")
        raise e

async def generate_preliminary_lists(config: dict, valid_groups: set, valid_users: set, bot) -> tuple:
    """根据检查类型生成初步推送列表"""
    check_type = config.get("check_type", "default")
    min_numbers = config.get("min_numbers", 0)
    max_numbers = config.get("max_numbers", 9999)

    # 配置中的群组和用户列表（转为字符串）
    config_groups = {str(gid) for gid in config.get("group", [])}
    config_users = {str(uid) for uid in config.get("user", [])}
    
    preliminary_group_list = []
    preliminary_user_list = []

    if check_type == "numbers":
        # 人数模式：使用所有有效群进行人数筛选
        logger.info(f"使用人数筛选模式: min={min_numbers}, max={max_numbers}")
        
        # 先过滤掉配置中已退出/无效的群
        available_groups = list(valid_groups)
        
        # 按人数筛选
        filtered_groups = await filter_groups_by_member_count(
            bot, available_groups, min_numbers, max_numbers
        )
        preliminary_group_list = [str(group['group_id']) for group in filtered_groups]
        # 人数模式忽略用户配置
        preliminary_user_list = []
        
        logger.info(f"人数模式筛选后: {len(preliminary_group_list)} 个群")

    elif check_type == "blacklist":
        # 黑名单模式：配置中的群和用户是黑名单，最终列表为有效群/用户减去黑名单
        # 先去除已退出/无效的黑名单项
        valid_blacklist_groups = config_groups & valid_groups
        valid_blacklist_users = config_users & valid_users
        
        preliminary_group_list = list(valid_groups - valid_blacklist_groups)
        preliminary_user_list = list(valid_users - valid_blacklist_users)
        
        logger.info(f"黑名单模式: 排除了 {len(valid_blacklist_groups)} 个群和 {len(valid_blacklist_users)} 个用户，初步推送 {len(preliminary_group_list)} 个群和 {len(preliminary_user_list)} 个用户")

    elif check_type == "whitelist":
        # 白名单模式：只有配置中的群和用户有效，且需要去除已退出/无效的项
        preliminary_group_list = list(config_groups & valid_groups)
        preliminary_user_list = list(config_users & valid_users)
        
        logger.info(f"白名单模式: 初步选择 {len(preliminary_group_list)} 个群和 {len(preliminary_user_list)} 个用户")

    else:  # default模式
        # 使用配置中的群和用户列表，但去除已退出/无效的项
        preliminary_group_list = list(config_groups & valid_groups)
        preliminary_user_list = list(config_users & valid_users)
        
        logger.info(f"默认模式: 初步选择 {len(preliminary_group_list)} 个群和 {len(preliminary_user_list)} 个用户")

    return preliminary_group_list, preliminary_user_list

async def validate_send_accessibility(bot, group_list: list, user_list: list) -> tuple:
    """对初步列表进行发送可达性验证"""
    valid_group_list = []
    valid_user_list = []
    modified = False

    # 群组可达性验证
    valid_group_list = await check_send_valid(bot=bot, tp="group", info_list=group_list)

    # 用户可达性验证
    valid_user_list = await check_send_valid(bot=bot, tp="user", info_list=user_list)
    
    # 检查是否有变化
    if len(valid_group_list) != len(group_list) or len(valid_user_list) != len(user_list):
        modified = True
        removed_groups = len(group_list) - len(valid_group_list)
        removed_users = len(user_list) - len(valid_user_list)
        logger.debug(f"可达性验证: 移除 {removed_groups} 个不可达群组和 {removed_users} 个不可达用户")
    
    logger.debug(f"最终推送列表: {len(valid_group_list)} 个群和 {len(valid_user_list)} 个用户")
    return valid_group_list, valid_user_list, modified

async def update_config_with_final_lists(
    push_name: str,
    original_config: dict, 
    final_group_list: list, 
    final_user_list: list
    ):
    """使用最终列表更新配置"""
    new_config = original_config.copy()
    new_config["group"] = final_group_list
    new_config["user"] = final_user_list
    
    with config_lock:
        try:
            with open(config_json_path, "r", encoding="utf-8") as f:
                all_configs = json.load(f)
            
            all_configs[push_name] = new_config
            
            with open(config_json_path, "w", encoding="utf-8") as f:
                json.dump(all_configs, f, indent=2, ensure_ascii=False)
            
            logger.info(f"已更新 {push_name} 配置并保存（移除了不可达目标）")
        except Exception as e:
            logger.error(f"保存配置失败: {str(e)}")

async def get_push_content(config: dict) -> dict:
    """获取推送内容"""
    push_tp = config.get("push_tp", [])
    re_content = []
    single_content = []
    
    for tp in push_tp:
        try:
            is_single, wait_text = await get_push_data(tp=tp)
        except Exception as e:
            logger.error(f"获取{tp}数据失败: {e}")
            continue
        
        if isinstance(wait_text, list):
            target_list = single_content if is_single else re_content
            target_list.extend(wait_text)
        elif wait_text:
            target_list = single_content if is_single else re_content
            target_list.append(wait_text)
    
    logger.info(f"获取到 {len(re_content)} 条合并消息和 {len(single_content)} 条单条消息")
    return {'re_content': re_content, 'single_content': single_content}

async def execute_actual_push(push_name: str, config: dict, group_list: list, 
                            user_list: list, content: dict, bot):
    """执行实际的推送操作"""
    logger.info(f"开始执行推送 {push_name} 到 {len(group_list)} 个群和 {len(user_list)} 个用户")
    
    re_content = content['re_content']
    single_content = content['single_content']
    
    # 推送合并消息
    await push_forward_messages(bot, re_content, group_list, user_list)
    
    # 推送单条消息
    await push_single_messages(bot, single_content, group_list, user_list)

async def push_forward_messages(bot, re_content: list, group_list: list, user_list: list):
    """推送合并消息"""
    if not re_content:
        logger.info("无合并消息可发送")
        return
    
    # 并行推送群组消息
    group_tasks = []
    for group_id in group_list:
        task = send_forward_to_group(bot, re_content, group_id)
        group_tasks.append(task)
    
    # 并行推送用户消息
    user_tasks = []
    for user_id in user_list:
        task = send_forward_to_user(bot, re_content, user_id)
        user_tasks.append(task)
    
    # 等待所有任务完成
    results = []
    if group_tasks:
        results.extend(await asyncio.gather(*group_tasks, return_exceptions=True))
    if user_tasks:
        results.extend(await asyncio.gather(*user_tasks, return_exceptions=True))
    
    # 统计成功/失败情况
    success_count = sum(1 for r in results if r is True)
    fail_count = len(results) - success_count
    if fail_count > 0:
        logger.warning(f"合并消息推送完成: 成功 {success_count}, 失败 {fail_count}")

async def send_forward_to_group(bot, re_content: list, group_id: int) -> bool:
    """向群组发送合并消息"""
    try:
        await send_forward_msg(
            bot=bot, uin=bot.self_id, 
            msgs=re_content, gid=group_id, timeout=600
        )
        logger.debug(f"群组 {group_id} 合并消息发送成功")
        return True
    except Exception as e:
        logger.error(f"群组 {group_id} 合并消息失败: {e}")
        # 失败时转为单条消息发送给这个群
        await send_single_to_group(bot, re_content, group_id)
        return False

async def send_forward_to_user(bot, re_content: list, user_id: int) -> bool:
    """向用户发送合并消息"""
    try:
        await send_forward_msg(
            bot=bot, uin=bot.self_id, 
            msgs=re_content, uid=user_id, timeout=600
        )
        logger.debug(f"用户 {user_id} 合并消息发送成功")
        return True
    except Exception as e:
        logger.error(f"用户 {user_id} 合并消息失败: {e}")
        # 失败时转为单条消息发送给这个用户
        await send_single_to_user(bot, re_content, user_id)
        return False

async def push_single_messages(bot, single_content: list, group_list: list, user_list: list):
    """推送单条消息"""
    if not single_content:
        logger.info("无单条消息可发送")
        return
    
    total_messages = len(single_content)
    logger.info(f"开始推送 {total_messages} 条单条消息")
    
    # 为每条消息创建推送任务
    for i, content in enumerate(single_content):
        logger.debug(f"推送单条消息 {i+1}/{total_messages}")
        
        # 并行发送给所有群组
        group_tasks = [
            send_single_message_to_group(bot, content, group_id)
            for group_id in group_list
        ]
        
        # 并行发送给所有用户
        user_tasks = [
            send_single_message_to_user(bot, content, user_id)
            for user_id in user_list
        ]
        
        # 等待当前消息的所有发送任务完成
        results = []
        if group_tasks:
            results.extend(await asyncio.gather(*group_tasks, return_exceptions=True))
        if user_tasks:
            results.extend(await asyncio.gather(*user_tasks, return_exceptions=True))
        
        # 记录当前消息的发送结果
        success_count = sum(1 for r in results if r is True)
        if success_count < len(results):
            logger.warning(f"消息 {i+1} 推送: 成功 {success_count}, 失败 {len(results) - success_count}")

async def send_single_message_to_group(bot, message: str, group_id: int) -> bool:
    """向群组发送单条消息"""
    try:
        await bot.send_group_msg(group_id=group_id, message=Message(message))
        return True
    except Exception as e:
        logger.error(f"群组 {group_id} 单条消息失败: {e}")
        return False

async def send_single_message_to_user(bot, message: str, user_id: int) -> bool:
    """向用户发送单条消息"""
    try:
        await bot.send_private_msg(user_id=user_id, message=Message(message))
        return True
    except Exception as e:
        logger.error(f"用户 {user_id} 单条消息失败: {e}")
        return False

# Push 中间件函数

async def html_to_pic(html_path: str, pic_path: str):
    """将HTML文件渲染为图片"""
    try:
        async with get_new_page(viewport={"width": 700, "height": 300},device_scale_factor=2.0) as page:
            await page.goto(
                f"file://{html_path}",
                wait_until="networkidle",
                timeout=240000
            )
            #写入接口区
            pic = await page.screenshot(full_page=True, path=pic_path)
            return MessageSegment.image(pic)
    except Exception as e:
        return MessageSegment.text(await error_info(error_list=[f"渲染HTML文件失败：{e}"]))

def convert_lunar_date(lunar_day_str):
    """转换农历日期格式"""
    try:
        parts = lunar_day_str.replace("日", "").split("年")
        year = parts[0]
        month_day = parts[1].split("月")
        return [year, month_day[0], month_day[1]]
    except:
        return ["", "", ""]


async def render_template(template_path, data):
    """渲染HTML模板"""
    from jinja2 import Template  # 运行时导入减少依赖
    try:
        with open(template_path, 'r',encoding='utf-8') as file:
            HTML_TEMPLATE = file.read()
        template = Template(HTML_TEMPLATE)
        html_content = template.render(
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            **data
        )
        return html_content
    except Exception as e:
        logger.info(f"模板渲染失败: {e}")
        return ""

def convert_date_format(date_string):
    try:
        parts = list(filter(None, re.split(r'[年月日]', date_string)))
        if len(parts) != 3:
            raise ValueError("Invalid date format")
            
        return f"{parts[0]}-{parts[1].zfill(2)}-{parts[2].zfill(2)}<br />"
    except Exception as e:
        print(f"Date format error: {str(e)}")
        return f"{date_string}<br />" if date_string else "<br />"

def convert_lunar_date_format(date_string, returninfo="text"):
    """
    农历日期格式转换函数
    示例输入："农历乙巳年三月十五"
    输出： 
    - returninfo="text" 时："乙巳年 三月 十五<br />"
    - returninfo="array" 时：["乙巳", "三月", "十五"]
    """
    try:
        # 移除开头的"农历"字样（只匹配开头的农历）
        cleaned = re.sub(r'^农历', '', date_string.strip())
        
        # 分割字符串并过滤空值
        parts = list(filter(None, re.split(r'[年月日]', cleaned)))
        
        # 确保分割后有三个部分
        if len(parts) != 3:
            raise ValueError("Invalid lunar date format")
        
        year, month, day = parts[0], parts[1], parts[2]
        
        # 根据参数返回不同类型
        if returninfo == "text":
            return f"{year}年 {month}月 {day}日<br />"
        elif returninfo == "array":
            return [year, month, day]
        else:
            raise ValueError("Invalid returninfo parameter")
            
    except Exception as e:
        print(f"Error processing lunar date: {str(e)}")
        # 异常时返回安全值
        if returninfo == "text":
            return f"{date_string}<br />" if date_string else "<br />"
        else:
            return ["", "", ""]

def process_hitokoto_data(hitokoto_data):
    """处理一言数据"""
    result = {}
    
    try:
        # 提取核心字段
        text = hitokoto_data.get('hitokoto', '')
        source = hitokoto_data.get('from', '未知')
        
        # 构造模板数据
        result['hitokoto_text'] = text
        result['hitokoto_from'] = f"—— {source}"
        
    except Exception as e:
        print(f"处理一言数据时出错: {str(e)}")
        # 异常时返回空数据
        result['hitokoto_text'] = ''
        result['hitokoto_from'] = ''
    
    return result

def process_tih_data(tih_data):
    """处理历史今日数据"""
    result = {}
    html_parts = ["<div class='history'>"]  # 用列表提高拼接效率
    
    try:
        if not isinstance(tih_data, list):
            raise ValueError("历史今日数据格式错误，应为列表")
        
        for item in tih_data:
            # 提取年份和标题
            year = str(item.get('year', '')).zfill(4)  # 年份补全到4位
            title = item.get('title', '')
            
            # 构造HTML片段
            html_parts.append(
                f'<div class="history-item-year">{year}</div><div class="history-item-title">{title}</div>'
            )
        
        # 闭合标签并拼接
        html_parts.append("</div>")
        result['tih_info_desc_text_array'] = "\n".join(html_parts)
        
    except Exception as e:
        print(f"处理历史今日数据时出错: {str(e)}")
        # 返回空段落
        result['tih_info_desc_text_array'] = "<div class='history'></div>"
    
    return result

def process_calendar_data(data,hitokoto_data=None,tih_data=None):
    result = {}
    
    # 处理彭祖信息（每4字换行）
    pengzu_text = data['lunar']['pengZu'].replace(" ", "")
    formatted_pengzu = "<br />".join([pengzu_text[i:i+4] for i in range(0, len(pengzu_text), 4)])
    result['day_info_desc_date_pengzu_text'] = formatted_pengzu

    # 处理节气信息
    lunar = data['lunar']
    solar_term = f"{lunar['solarTerm']}<b>第{lunar['solarTerm_DayIndex']}天</b>"
    phenology = lunar['phenologyDay'].replace("第", "<b>第").replace("天", "天</b>")
    result['day_info_desc_date_today_info'] = f"{solar_term} {phenology}"

    # 处理阳历日期和时间
    time_data = data['time']
    date_time = f"{convert_date_format(data['solar']['solarDay'])} {time_data['hour']}:{time_data['minute']}:{time_data['second']}"
    result['ymday'] = date_time

    # 处理星期信息
    result['week'] = f"星<br />期<br /><b>{data['solar']['week']}</b>"

    # 处理农历信息
    lunar_info = convert_lunar_date_format(data['lunar']['LunarDay'],returninfo="array")
    lunar_data = data['lunar']
    result['day_info_desc_date_today_lunar'] = (
        f"{lunar_data['sixtyCycle']}{lunar_data['zodiac']}年<b>[{lunar_info[0]}]</b><br />"
        f"{lunar_data['MonthSixtyCycle']}月<b>[{lunar_info[1]}]</b><br />"
        f"{lunar_data['DaySixtyCycle']}日<b>[{lunar_info[2]}]</b>"
    )

    # 处理宜忌事项
    def process_taboos(items):
        if not isinstance(items, list):
            return "无"
        return " ".join([f"<span>{item}</span> " for i, item in enumerate(items)]).strip()

    result['day_info_desc_date_good'] = f"{process_taboos(data['lunar']['good_taboos'])}"
    result['day_info_desc_date_bad'] = f"{process_taboos(data['lunar']['bad_taboos'])}"

    # 处理节日信息
    festivals = []
    for fest in data['more_festival']['all_Festival'][:6]:
        festivals.append(f"距<span>{fest['name']}</span>还有<span>{fest['days_until']+1}</span>天<br />")
    result['day_info_desc_text'] = "\n".join(festivals)

    hitokoto_info = {}
    tih_info = {}
    # 处理一言信息
    if hitokoto_data:
        hitokoto_info = process_hitokoto_data(hitokoto_data)
    # 处理历史今日信息
    if tih_data:
        tih_info = process_tih_data(tih_data)
    # 合并数据
    return {
        "day_info" : result,
        "hitokoto_info" : hitokoto_info,
        "tih_info" : tih_info
    }

async def get_qq_day(date: str = None):
    """获取七七日报"""
    # 获取七七日报数据
    if not date:
        date = get_mday(tp='ymd')
    day_info_data, hitokoto_data, tih_data = await get_day_info_data()
    if not day_info_data:
        return await error_info(error_list=["获取七七日报数据失败"])
    #兜底一言数据
    if not hitokoto_data:
        hitokoto_data = {
        "id": 8534,
        "uuid": "39f7d56e-d3ca-45e5-a490-fb6b56e71b8a",
        "hitokoto": "越想贴近事实，不明白的事情就越多。",
        "type": "b",
        "from": "宝石之国",
        "from_who": "法斯",
        "creator": "朱佳熠",
        "creator_uid": 9963,
        "reviewer": 1,
        "commit_from": "web",
        "created_at": "1628268915",
        "length": 17
    }
    # 兜底历史今日数据
    if not tih_data:
        tih_data = []
    # 处理数据
    processed = process_calendar_data(day_info_data,hitokoto_data,tih_data)
    logger.debug(f"七七日报数据处理结果: {processed}")
    # 保存模板
    html_wait_file_adress = push_rendering_html_path / "qq-day"
    pic_wait_file_adress = image_path / "push" / "qq-day"
    safe_check_file(html_wait_file_adress, create_missing_dirs=True, is_directory=True)
    safe_check_file(pic_wait_file_adress, create_missing_dirs=True, is_directory=True)
    file_adress = html_wait_file_adress / f"{date}.html"
    QI_Bfile_path = f'{pic_wait_file_adress}/{date}-{time.time()}.png'
    original_file_adress = original_html_path / "qq-day.html"
    # 保存渲染后的HTML文件
    html_text = await render_template(original_file_adress, processed)
    with open(file_adress, 'w', encoding='utf-8') as file:
        file.write(html_text)
    # 保存渲染后的图片
    pic = await html_to_pic(html_path=file_adress,pic_path=QI_Bfile_path)
    # 返回数据
    if pic:
        return pic
    else:
        return await error_info(error_list=["渲染七七日报失败"])

def process_data(raw_data,tp='toutiao'):
    """
    处理头条数据为模板字典，包含智能视口定位
    """
    list_items = []
    
    for i,item in enumerate(raw_data):
        #logger.debug(f"处理数据{i+1}: {item}")
        try:
            hot_number = f"{int(item['hot_value'])/10000:.1f}万"
        except Exception as e:
            if item.get('hot_value') != "":
                hot_number = item['hot_value']
                logger.warning(f"获取 {i+1} 特殊热度: {hot_number}")
            else:
                hot_number = "404NOTFOUND"
                logger.error(f"获取 {i+1} 热度失败: {e}")
        try:
            cover = item['cover']
        except Exception as e:
            cover = ""
            logger.error(f"获取 {i+1} 封面失败: {e}")
        try:
            if item['event_time'] != "":
                event_time = item['event_time']
            else:
                event_time = timeStamp(get_now_timenum(n=13))
                logger.error(f"获取 到 的 {i+1} 时间 为 空值")
        except Exception as e:
            event_time = timeStamp(get_now_timenum(n=13))
            logger.error(f"获取 {i+1} 时间失败: {e}")
        try:
            title = item['title']
        except Exception as e:
            title = ""
            logger.error(f"获取 {i+1} 标题失败: {e}")
        try:
            link = item['link']
        except Exception as e:
            link = ""
            logger.error(f"获取 {i+1} 链接失败: {e}")
        try:
            desc = item['desc']
            if desc != "":
                desc = f">>> {desc}"
            else:
                desc = ""
        except Exception as e:
            desc = ""
            logger.error(f"获取 {i+1} 描述失败: {e}")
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
    wait_re_js = '''
        <script>
        function adjustPreviewPosition(element) {
            const container = element.querySelector('.preview-container');
            const img = container.querySelector('img');
            const triggerRect = element.getBoundingClientRect();
            
            // 重置样式
            container.classList.remove('preview-top', 'preview-bottom');
            container.style.maxHeight = '';
            img.style.transform = '';

            // 计算基础参数
            const screenHeight = window.innerHeight;
            const minMargin = 20; // 最小留空距离
            const baseWidth = 521;
            
            // 动态计算图片高度
            const naturalRatio = img.naturalWidth / img.naturalHeight;
            let previewHeight = baseWidth / naturalRatio;
            
            // 响应式调整
            if (previewHeight > screenHeight * 0.7) {
                previewHeight = screenHeight * 0.7;
                container.style.maxHeight = previewHeight + 'px';
            }
            
            // 计算可用空间
            const spaceBelow = screenHeight - triggerRect.bottom - minMargin;
            const spaceAbove = triggerRect.top - minMargin;
            
            // 自动选择最佳位置
            if (spaceBelow >= previewHeight || (spaceBelow > spaceAbove && spaceBelow > 100)) {
                container.classList.add('preview-bottom');
                container.style.top = '0';
                container.style.bottom = 'auto';
            } else {
                container.classList.add('preview-top');
                container.style.bottom = '0';
                container.style.top = 'auto';
            }
            
            // 处理小屏幕横向溢出
            if (baseWidth > window.innerWidth * 0.9) {
                const scale = window.innerWidth * 0.9 / baseWidth;
                img.style.transform = `scale(${scale})`;
                img.style.transformOrigin = 'left top';
            }
            
            // 显示容器
            container.style.opacity = '1';
            container.style.visibility = 'visible';
        }

        // 优化窗口变化处理
        let resizeTimer;
        window.addEventListener('resize', () => {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(() => {
                document.querySelectorAll('.preview-container').forEach(container => {
                    container.style.opacity = '0';
                    container.style.visibility = 'hidden';
                });
            }, 100);
        });

        // 鼠标移出处理
        document.querySelectorAll('.hot-value').forEach(el => {
            el.addEventListener('mouseleave', () => {
                const container = el.querySelector('.preview-container');
                container.style.opacity = '0';
                container.style.visibility = 'hidden';
            });
        });
        </script>
        '''
    if tp == 'toutiao':
        wait_re_dict = {
            "toutiao_data": f'<ul class="list">\n' + '\n'.join(list_items) + '\n</ul>',
            "toutiao_js": f"{wait_re_js}"
        }
    elif tp == "douyin":
        wait_re_dict = {
            "douyin_data": f'<ul class="list">\n' + '\n'.join(list_items) + '\n</ul>',
            "douyin_js": f"{wait_re_js}"
        }
    elif tp == "weibo":
        wait_re_dict = {
            "weibo_data": f'<ul class="list">\n' + '\n'.join(list_items) + '\n</ul>'
        }
    elif tp == "baidu":
        wait_re_dict = {
            "baidu_data": f'<ul class="list">\n' + '\n'.join(list_items) + '\n</ul>',
            "baidu_js": f"{wait_re_js}"
        }
    return wait_re_dict

async def get_toutiao(date: str = None):
    """获取今日头条"""
    # 获取今日头条数据
    if not date:
        date = get_mday(tp='ymd')
    data = await get_toutiao_data()
    if not data:
        return await error_info(error_list=["获取今日头条数据失败"])
    # 保存模板
    html_wait_file_adress = push_rendering_html_path / "toutiao"
    pic_wait_file_adress = image_path / "push" / "toutiao"
    safe_check_file(html_wait_file_adress, create_missing_dirs=True, is_directory=True)
    safe_check_file(pic_wait_file_adress, create_missing_dirs=True, is_directory=True)
    file_adress = html_wait_file_adress / f"{date}.html"
    QI_Bfile_path = f'{pic_wait_file_adress}/{date}-{time.time()}.png'
    original_file_adress = original_html_path / "toutiao.html"
    # 保存渲染后的HTML文件
    html_text = await render_template(original_file_adress, process_data(data,"toutiao"))
    with open(file_adress, 'w', encoding='utf-8') as file:
        file.write(html_text)
    # 保存渲染后的图片
    pic = await html_to_pic(html_path=file_adress,pic_path=QI_Bfile_path)
    # 返回数据
    if pic:
        return pic
    else:
        return await error_info(error_list=["渲染今日头条失败"])

def process_60s_data(raw_data):
    """
    处理60秒新闻数据为模板字典
    """
    list_items = []
    
    for item in raw_data:
        li_html = f'''
        <li class="item">
            <div class="desc">{item}</div>
        </li>'''
        list_items.append(li_html)
    
    return {
        "read_world_data": f'<ul class="list">\n' + '\n'.join(list_items) + '\n</ul>'
    }

async def get_60s_day(date: str = None):
    """获取60秒新闻"""
    # 获取60秒新闻数据
    if not date:
        date = get_mday(tp='ymd')
    data,error_text = await get_60s_day_data(date)
    if not data:
        return await error_info(error_list=["获取60秒新闻数据失败",error_text])
    # 此时成功获取data为数组型新闻条目
    # 保存模板
    html_wait_file_adress = push_rendering_html_path / "60s"
    pic_wait_file_adress = image_path / "push" / "60s"
    safe_check_file(html_wait_file_adress, create_missing_dirs=True, is_directory=True)
    safe_check_file(pic_wait_file_adress, create_missing_dirs=True, is_directory=True)
    file_adress = html_wait_file_adress / f"{date}.html"
    QI_Bfile_path = f'{pic_wait_file_adress}/{date}-{time.time()}.png'
    original_file_adress = original_html_path / "60s.html"
    # 保存渲染后的HTML文件
    html_text = await render_template(original_file_adress, process_60s_data(data))
    with open(file_adress, 'w', encoding='utf-8') as file:
        file.write(html_text)
    # 保存渲染后的图片
    pic = await html_to_pic(html_path=file_adress,pic_path=QI_Bfile_path)
    # 返回数据
    if pic:
        return pic
    else:
        return await error_info(error_list=["渲染60秒新闻失败"])

async def get_douyin():
    """获取抖音热点"""
    # 获取抖音热点数据
    data = await get_douyin_data()
    if not data:
        return await error_info(error_list=["获取抖音热点数据失败"])
    # 保存模板
    html_wait_file_adress = push_rendering_html_path / "dy_hns"
    pic_wait_file_adress = image_path / "push" / "dy_hns"
    safe_check_file(html_wait_file_adress, create_missing_dirs=True, is_directory=True)
    safe_check_file(pic_wait_file_adress, create_missing_dirs=True, is_directory=True)
    file_adress = html_wait_file_adress / f"{get_mday(tp='ymd')}.html"
    QI_Bfile_path = f'{pic_wait_file_adress}/{get_mday(tp="ymd")}-{time.time()}.png'
    original_file_adress = original_html_path / "dy_hns.html"
    # 保存渲染后的HTML文件
    html_text = await render_template(original_file_adress, process_data(data,"douyin"))
    with open(file_adress, 'w', encoding='utf-8') as file:
        file.write(html_text)
    # 保存渲染后的图片
    pic = await html_to_pic(html_path=file_adress,pic_path=QI_Bfile_path)
    # 返回数据
    if pic:
        return pic
    else:
        return await error_info(error_list=["渲染抖音热点失败"])

async def get_weibo():
    """获取微博热搜"""
    # 获取微博热搜数据
    data = await get_weibo_data()
    if not data:
        return await error_info(error_list=["获取微博热搜数据失败"])
    # 保存模板
    html_wait_file_adress = push_rendering_html_path / "wb_hns"
    pic_wait_file_adress = image_path / "push" / "wb_hns"
    safe_check_file(html_wait_file_adress, create_missing_dirs=True, is_directory=True)
    safe_check_file(pic_wait_file_adress, create_missing_dirs=True, is_directory=True)
    file_adress = html_wait_file_adress / f"{get_mday(tp='ymd')}.html"
    QI_Bfile_path = f'{pic_wait_file_adress}/{get_mday(tp="ymd")}-{time.time()}.png'
    original_file_adress = original_html_path / "wb_hns.html"
    # 保存渲染后的HTML文件
    html_text = await render_template(original_file_adress, process_data(data,"weibo"))
    with open(file_adress, 'w', encoding='utf-8') as file:
        file.write(html_text)
    # 保存渲染后的图片
    pic = await html_to_pic(html_path=file_adress,pic_path=QI_Bfile_path)
    # 返回数据
    if pic:
        return pic
    else:
        return await error_info(error_list=["渲染微博热搜失败"])

async def get_baidu():
    """获取百度热搜"""
    # 获取百度热搜数据
    data = await get_baidu_data()
    if not data:
        return await error_info(error_list=["获取百度热搜数据失败"])
    # 保存模板
    html_wait_file_adress = push_rendering_html_path / "bd_hns"
    pic_wait_file_adress = image_path / "push" / "bd_hns"
    safe_check_file(html_wait_file_adress, create_missing_dirs=True, is_directory=True)
    safe_check_file(pic_wait_file_adress, create_missing_dirs=True, is_directory=True)
    file_adress = html_wait_file_adress / f"{get_mday(tp='ymd')}.html"
    QI_Bfile_path = f'{pic_wait_file_adress}/{get_mday(tp="ymd")}-{time.time()}.png'
    original_file_adress = original_html_path / "bd_hns.html"
    # 保存渲染后的HTML文件
    html_text = await render_template(original_file_adress, process_data(data,"baidu"))
    with open(file_adress, 'w', encoding='utf-8') as file:
        file.write(html_text)
    # 保存渲染后的图片
    pic = await html_to_pic(html_path=file_adress,pic_path=QI_Bfile_path)
    # 返回数据
    if pic:
        return pic
    else:
        return await error_info(error_list=["渲染百度热搜失败"])

async def get_push_data(tp:str,ai_is_refresh=False):
    '''
    获取推送数据
    :param tp: 推送类型
    :return: 推送内容
    '''
    #
    wait_return = ""
    now_date = get_mday(tp='ymd')
    is_single = False
    basic_push_list = ['bl_hns','csdn','tieba','zhihu','it_home','it_home_hot','it_home_weekly','it_home_monthly','wx','td_in_hsry','hitokoto']
    if tp in basic_push_list:
        # 基础推送
        html_path = original_html_path / f"{tp}.html"
        try:
            #写入接口区
            QI_Bfile_path = f'{image_path}/push/{tp}/{now_date}-{time.time()}.png'
            return is_single,await html_to_pic(html_path=html_path,pic_path=QI_Bfile_path)
        except Exception as e:
            return is_single,await error_info(error_list=[f"获取{tp}数据失败：{e}"])
    #处理特殊推送
    else:
        if tp == 'audio_60s':
            # 60秒新闻语音
            audio = await get_60s_audio()
            if audio:
                return True,audio
            else:
                return False,await error_info(error_list=["获取60s新闻语音失败"])
        elif tp == 'ai-news':
            # AI资讯
            file_adress = push_rendering_html_path / "ai_news" / f"{now_date}.html"
            original_file_adress = original_html_path / f"{tp}.html"
            QI_Bfile_path = f'{image_path}/push/{tp}/{now_date}-{time.time()}.png'
            #获取今日数据
            logger.info(f"获取今日新闻热搜数据")
            hot_search_data = await get_ai_data()
            if hot_search_data:
                logger.info(f"获取今日新闻热搜数据 || 成功")
                # 分析数据并生成html
                logger.info(f"AI分析数据并生成html")
                ai_html_text = await news_ai_analyzing(hot_search_data=hot_search_data,is_refresh=ai_is_refresh)
                if ai_html_text:
                    #写出html文件
                    with open(original_file_adress, 'r', encoding='utf-8') as file:
                        html = file.read()
                    html = html.replace("{{news_desc}}",'').replace('id="60rds-desc">', f'id="60rds-desc"><ul>{ai_html_text}</ul>')
                    with open(file_adress, 'w', encoding='utf-8') as file:
                        file.write(html)
                    #发送消息
                    return is_single,await html_to_pic(html_path=file_adress,pic_path=QI_Bfile_path)
                else:
                    return is_single,await error_info(error_list=[f"获取AI新闻总结失败"])
            else:
                return is_single,await error_info(error_list=["获取AI新闻总结失败"])
        elif tp == 'epic':
            # EPIC游戏
            game_info = await get_epic_data()
            if game_info:
                # 调用函数构造消息
                game_msg = build_epic_message(game_info)
                return is_single,game_msg
            else:
                return is_single,await error_info(error_list=["获取EPIC游戏数据失败"])
        elif tp == 'toutiao':
            # 今日头条
            return is_single,await get_toutiao(date=now_date)
        elif tp == 'qq-day':
            # 七七日报
            return True,await get_qq_day(date=now_date)
        elif tp == 'day_info':
            return True,f"七七简报 [{get_mday(tp='ymd')}]\n㊗️{get_mday(tp='ymd')}生日的大小朋友们生日快乐！\n⚠️以下内容由AI智能体生成，不代表任何人的任何立场，仅供参考！！！！！"
        elif tp == '60s':
            # 60s新闻
            return is_single,await get_60s_day(date=now_date)
        elif tp == 'dy_hns':
            # 抖音热点
            return is_single,await get_douyin()
        elif tp == 'wb_hns':
            # 微博热搜
            return is_single,await get_weibo()
        elif tp == 'bd_hns':
            # 百度热搜
            return is_single,await get_baidu()
        elif tp == 'check_and_fix_bot_group_card':
            # 七七定时心跳事项
            return True,await check_and_fix_groupcard()
        elif tp == 'refresh_group_cache':
            # 七七定时心跳事项
            return True,await refresh_groupcache()
        elif tp == 'author_words':
            # 七七作者语录
            return True,""

'''七七定时心跳事项'''
async def check_and_fix_groupcard():
    """七七定时心跳事项，执行多个周期任务并返回处理记录"""
    bot = get_bot()
    tasks = [
        check_and_fix_bot_group_card(bot),
        # 在此添加其他周期任务...
        # example_task(bot),
    ]
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return process_task_results(results)

async def refresh_groupcache():
    """七七定时心跳事项，执行多个周期任务并返回处理记录"""
    bot = get_bot()
    tasks = [
        refresh_group_cache(bot),
        # 在此添加其他周期任务...
        # example_task(bot),
    ]
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return process_task_results(results)

async def check_and_fix_bot_group_card(bot) -> list:
    """任务1：检查并修复机器人群名片（支持多昵称配置）"""
    records = []
    
    # 读取配置信息
    config = read_json(tp="change_card_config")
    
    # 如果没有配置信息，初始化默认配置
    if not config:
        config = {
            "send_warning": True,  # 发送警告信息的总开关
            "default_nickname_list": ["小天才七七", "小可爱七七", "七七小天才", "七七小可爱"],  # 默认群名片列表
            "send_warning_failed": [],  # 发送警告失败的群ID列表
            "last_run_timestamp": time.time()  # 第一次运行时记录当前时间戳
        }
        write_json(tp="change_card_config", data=config)
    
    # 检查并更新执行时间
    current_time = time.time()
    last_run_time = config.get("last_run_timestamp", 0)
    
    # 如果距离上次执行超过1天，清空失败列表
    if current_time - last_run_time > 24 * 60 * 60:  # 24小时
        config["send_warning_failed"] = []
        config["last_run_timestamp"] = current_time
        write_json(tp="change_card_config", data=config)
        logger.info("已清空发送失败列表（超过24小时）")
    
    # 获取配置项
    send_warning_enabled = config.get("send_warning", True)
    default_nickname_list = config.get("default_nickname_list", ["小天才七七", "小可爱七七", "七七小天才", "七七小可爱"])
    send_warning_failed = config.get("send_warning_failed", [])
    default_nickname = default_nickname_list[0]  # 默认使用第一个昵称
    
    try:
        # 获取当前机器人在的所有群列表
        group_list = await bot.get_group_list(no_cache=True)
        logger.info(f"开始检查 {len(group_list)} 个群的群名片")
    except Exception as e:
        return [f"❌ 获取群列表失败: {str(e)}"]
    
    # 读取记录文件
    record_data = read_json(tp="change_card_record")
    current_year = str(get_mday(tp='y'))
    current_date = str(get_mday(tp='ymd'))
    
    # 确保记录结构存在
    if current_year not in record_data:
        record_data[current_year] = {}
    if current_date not in record_data[current_year]:
        record_data[current_year][current_date] = []
    
    # 标记配置是否需要更新
    config_updated = False
    
    for group in group_list:
        group_id = group['group_id']
        group_name = group.get('group_name', '未知群组')
        
        # 获取该群的特定配置（如果有）
        group_config = config.get(str(group_id), {})
        group_send_warning = group_config.get("send_warning", send_warning_enabled)
        group_nickname_list = group_config.get("nickname_list", default_nickname_list)
        
        # 使用该群的昵称列表，如果没有则使用默认列表
        nickname_list = group_nickname_list if group_nickname_list else default_nickname_list
        group_default_nickname = nickname_list[0] if nickname_list else default_nickname
        
        # 检查是否在发送失败列表中，如果是则跳过发送警告
        skip_warning = group_id in send_warning_failed

        if skip_warning:
            logger.debug(f"机器人可能已不在群 {group_id} 中，忽略此群")
            continue
        try:
            # 获取机器人在该群的成员信息
            member_info = await bot.get_group_member_info(
                group_id=group_id,
                user_id=bot.self_id,
                no_cache=True
            )
            
            # 验证机器人是否确实在群中
            if not member_info or str(member_info.get('user_id')) != str(bot.self_id):
                logger.debug(f"{member_info} 不在群 {group_name}({group_id}) 中") if member_info else logger.debug(f"没有获取到机器人在群 {group_name}({group_id}) 中的信息")
                continue
                
            current_card = member_info.get('card', '')
            
            # 检查当前名片是否在允许的昵称列表中
            if current_card not in nickname_list:
                # 尝试修改群名片
                try:
                    await bot.set_group_card(
                        group_id=group_id,
                        user_id=bot.self_id,
                        card=group_default_nickname
                    )
                    
                    # 记录修改成功信息
                    record = (
                        f"🔄 触发群: {group_name}({group_id})\n"
                        f"🔄 触发时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                        f"🔄 原昵称: {current_card or '空'}\n"
                        f"🔄 新昵称: {group_default_nickname}\n"
                        f"✅ 群名片已修复（允许列表: {', '.join(nickname_list)}）"
                    )
                    records.append(record)
                    
                    # 更新记录文件
                    wait_write_info = {
                        "id": str(uuid.uuid4()),
                        "group_id": group_id,
                        "group_name": group_name,
                        "old_card": current_card,
                        "new_card": group_default_nickname,
                        "change_time": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        "reason": "昵称不在允许列表中",
                        "status": "success",
                        "used_nickname_list": nickname_list
                    }
                    
                    record_data[current_year][current_date].append(wait_write_info)
                    
                    # 发送群警告（如果启用且不在失败列表中）
                    logger.debug(f"当前处理群聊状态 {group_send_warning} && {skip_warning}")
                    if group_send_warning and current_card != "" and not skip_warning:
                        warning_msg = f"⚠️ 检测到非法昵称！已重置为: {group_default_nickname}"
                        try:
                            await bot.send_group_msg(group_id=group_id, message=warning_msg)
                            logger.debug(f"警告消息发送成功: {group_name}({group_id})")
                            wait_write_info["warning_sent"] = True
                        except Exception as e:
                            # 发送失败，添加到失败列表
                            error_msg = str(e).lower()
                            if "移出" in error_msg or "not in group" in error_msg or "failed" in error_msg:
                                logger.debug(f"警告发送失败，机器人可能已不在群 {group_id} 中，添加到失败列表")
                                if group_id not in send_warning_failed:
                                    send_warning_failed.append(group_id)
                                    config_updated = True
                                wait_write_info["warning_sent"] = False
                                wait_write_info["warning_fail_reason"] = "可能已退群"
                            else:
                                # 其他类型的错误也忽略，但记录调试信息
                                logger.debug(f"警告发送失败({group_id}): {str(e)}")
                                wait_write_info["warning_sent"] = False
                                wait_write_info["warning_fail_reason"] = str(e)
                    elif skip_warning:
                        logger.debug(f"群 {group_id} 在失败列表中，跳过发送警告")
                        wait_write_info["warning_sent"] = False
                        wait_write_info["warning_fail_reason"] = "在失败列表中"
                    
                except Exception as e:
                    # 修改群名片失败，通常是因为已经退群，忽略这个错误
                    error_msg = str(e).lower()
                    if "移出" in error_msg or "not in group" in error_msg or "failed" in error_msg:
                        logger.debug(f"修改群名片失败，机器人可能已不在群 {group_id} 中，忽略此错误")
                    else:
                        # 其他类型的错误也忽略，但记录调试信息
                        logger.debug(f"修改群名片失败({group_id}): {str(e)}")
                    
        except Exception as e:
            # 获取成员信息失败，通常是因为已经退群，忽略这个错误
            error_msg = str(e).lower()
            if "移出" in error_msg or "not in group" in error_msg or "failed" in error_msg:
                logger.debug(f"获取成员信息失败，机器人可能已不在群 {group_id} 中，忽略此错误")
            else:
                # 其他类型的错误也忽略，但记录调试信息
                logger.debug(f"获取成员信息失败({group_id}): {str(e)}")
            continue
    
    # 保存记录文件
    try:
        write_json(tp="change_card_record", data=record_data)
        logger.debug("成功保存修改记录")
    except Exception as e:
        logger.error(f"保存修改记录失败: {e}")
        records.append(f"❌ 保存记录失败: {str(e)}")
    
    # 如果配置有更新，保存配置
    if config_updated:
        config["send_warning_failed"] = send_warning_failed
        try:
            write_json(tp="change_card_config", data=config)
            logger.info(f"更新配置，失败列表现有 {len(send_warning_failed)} 个群")
        except Exception as e:
            logger.error(f"保存配置失败: {e}")
            records.append(f"❌ 保存配置失败: {str(e)}")
    
    # 如果有记录，则汇总信息
    if records:
        logger.debug(f"✅ 共检查 {len(group_list)} 个群，共修复 {len(records)} 个群的群名片")
    else:
        logger.debug(f"✅ 共检查 {len(group_list)} 个群，没有发现需要修复的群名片")
            
    return records

async def refresh_group_cache(bot) -> list:
    """任务2：定时刷新群组缓存，清理无效数据"""
    records = []
    
    try:
        # 获取有效的群组和好友列表（强制刷新）
        group_list = await bot.get_group_list(no_cache="true")
        friend_list = await bot.get_friend_list(no_cache="true")
        
        logger.debug(f"✅ 成功获取有效群组 {len(group_list)} 个，好友 {len(friend_list)} 个")
        
    except Exception as e:
        error_msg = f"❌ 获取有效列表失败: {str(e)}"
        logger.error(error_msg)
    
    # 记录缓存刷新完成
    logger.debug(f"🔄 缓存刷新完成于 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    return records

def process_task_results(results: list) -> list:
    """处理所有任务结果，合并为字符串块"""
    all_records = []
    
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            # 异常处理为单个字符串块
            error_block = (
                f"===== 任务{i+1}记录 =====\n"
                f"🚨 任务崩溃: {str(result)}"
            )
            all_records.append(error_block)
            
        elif isinstance(result, tuple):
            # 特殊格式任务（如清理任务）
            modified, records = result
            task_block = (
                f"===== 任务{i+1}记录 =====\n"
                + "\n".join(records)
            )
            all_records.append(task_block)
            
        elif isinstance(result, list):
            # 普通任务返回列表
            if result:
                task_block = (
                    f"===== 任务{i+1}记录 =====\n"
                    + "\n".join(result)
                )
                all_records.append(task_block)
            # 空列表不添加
            
        elif isinstance(result, str):
            # 直接返回字符串的任务
            task_block = (
                f"===== 任务{i+1}记录 =====\n"
                + result
            )
            all_records.append(task_block)
    logger.info(f"任务执行记录输出: {all_records}")
    return all_records

# 示例其他任务模板
async def example_task(bot) -> list:
    """示例任务模板"""
    records = []
    try:
        # 任务逻辑...
        records.append("✅ 示例任务执行成功")
    except Exception as e:
        records.append(f"❌ 示例任务错误: {str(e)}")
    return records



'''获取数据'''

async def get_baidu_data():
    '''
    获取百度热搜数据
    :return: 百度热搜数据
    '''
    return await get_data_range(url=["https://api.loccai.top/hot_news/index.php?format=json&numbers=50&type=baidu"],method=0,code=5210,module_name="获取百度热搜数据")


async def get_weibo_data():
    '''
    获取微博热搜数据
    :return: 微博热搜数据
    '''
    try:
        data = await get_data_range(url=["https://api.loccai.top/hot_news/index.php?format=json&numbers=50&type=weibo"],method=0,code=5210,module_name="获取微博热搜数据")
        if data:
            return data
        else:
            return await get_data_range(url=["https://api.loccai.top/60s/v2/weibo","https://cc.loccai.top:60001/v2/weibo","https://60s-api.viki.moe/v2/weibo"],method=0,module_name="获取微博热搜数据",key_path="data")
    except Exception as e:
        logger.error(f"获取微博热搜数据失败: {e}")
        return None

async def get_douyin_data():
    '''
    获取抖音热榜数据
    :return: 抖音热榜数据
    '''
    return await get_data_range(url=["https://api.loccai.top/60s/v2/douyin","https://cc.loccai.top:60001/v2/douyin","https://60s-api.viki.moe/v2/douyin"],method=0,module_name="获取抖音热榜数据",key_path="data")


async def get_ai_data():
    '''
    获取AI数据
    :return: AI数据
    '''
    return await get_data_range(url="https://api.loccai.top/hot_news/index.php?format=json&numbers=50&type=all",method=0,module_name="获取今日数据")

async def get_60s_audio():
    '''
    获取60s新闻语音
    :return: 60s新闻语音
    '''
    info = await get_data_range(url=['https://60s-api.viki.moe/v2/60s',"https://cc.loccai.top:60001/v2/60s","https://api.loccai.top/60s/v2/60s"],method=0,module_name="获取60s新闻语音",key_path="data.audio.news")
    if info:
        return MessageSegment.record(info)
    else:
        return MessageSegment.text(await error_info(error_list=["获取60s新闻语音失败"]))

async def get_toutiao_data():
    '''
    获取今日头条数据
    :return: 今日头条数据
    '''
    return await get_data_range(url=['https://60s-api.viki.moe/v2/toutiao',"https://cc.loccai.top:60001/v2/toutiao","https://api.loccai.top/60s/v2/toutiao"],method=0,module_name="获取今日头条数据",key_path="data")

async def get_epic_data():
    '''
    获取EPIC游戏数据
    :return: EPIC游戏数据
    '''
    return await get_data_range(url=['https://60s-api.viki.moe/v2/epic',"https://cc.loccai.top:60001/v2/epic","https://api.loccai.top/60s/v2/epic"],method=0,module_name="获取EPIC游戏数据")

async def get_60s_day_data(date: str = None):
    '''
    获取60s新闻数据
    :return: 60s新闻数据
    '''
    if not date:
        date = get_mday(tp='ymd')
    data = await get_data_range(url=[f"https://60s-api.viki.moe/v2/60s","https://cc.loccai.top:60001/v2/60s","https://api.loccai.top/60s/v2/60s"],method=0,module_name="获取60s新闻数据",key_path="data")
    # 进行数据校验
    if not data:
        return None,"未获取到60S新闻数据"
    else:
        # 进行日期校验
        get_info_date = data.get('date', None)
        if not get_info_date:
            logger.info(f"获取60s新闻数据失败: 未获取到日期\n{data}")
            return None,"获取到的60S新闻数据未包含日期参数"
        else:
            logger.info(f"获取60s新闻日期参数: {get_info_date}")
            if get_info_date == date:
                return data['news'],f"获取60S新闻数据成功：日期匹配 {get_info_date}"
            else:
                logger.info(f"获取60s新闻数据失败: 日期不匹配\n{data}")
                return None,"获取到的60S新闻数据日期不匹配"


async def get_leetcode_data():
    '''
    获取力扣数据
    :return: 力扣数据
    '''
    return await get_data_range(url=['https://api.loccai.top/leetcode/index.php?type=everyday'],method=0,module_name="获取力扣数据",key_path="detail_info")


async def get_day_info_data():
    '''
    获取七七日报数据
    :return: 七七日报数据
    '''
    day_info = await get_data_range(url="https://api.loccai.top/tyme/index.php?format=json",method=0,module_name="获取七七日报数据",key_path="data")
    hitokoto_info = await get_data_range(url="https://api-hitokoto.loccai.top/?min_length=12&max_length=32&encode=json",method=0,code=5210,module_name="获取一言数据")
    tih_info = await get_data_range(url=f"https://api.loccai.top/today_in_history/index.php?format=json&date={get_mday(tp='md')}",method=0,code=5210,module_name="获取历史今日数据")
    return day_info,hitokoto_info,tih_info

async def get_data_range(
    url: Union[str, List[str]],  # 支持单个 URL 或 URL 列表
    method: int,
    module_name: str,
    key_path: Optional[str] = None,
    code: Optional[int] = 200,
) -> Any:
    """
    获取数据并根据指定路径提取嵌套字段（支持多 URL 并发尝试）

    :param url: 请求URL或URL列表
    :param method: 请求方法标识
    :param module_name: 模块名称（用于日志）
    :param key_path: 嵌套键路径（如 'data.results'），使用点号分隔层级
    :return: 第一个验证成功的响应数据（获取失败时返回None）
    """
    urls = [url] if isinstance(url, str) else url
    tasks = [asyncio.create_task(
        _process_single_url(u, method, module_name, key_path, code))
        for u in urls
    ]

    try:
        # 并发执行所有任务，获取第一个成功结果
        for future in asyncio.as_completed(tasks):
            try:
                result = await future
                if result is not None:
                    # 取消其他仍在执行的任务
                    _cancel_all_tasks(tasks)
                    return result
            except Exception as e:
                logger.debug(f"任务执行异常: {str(e)}")

        return None
    finally:
        # 清理所有任务
        _cancel_all_tasks(tasks)
        await _wait_for_tasks_cleanup(tasks)

async def _process_single_url(
    url: str,
    method: int,
    module_name: str,
    key_path: Optional[str],
    code: Optional[int],
) -> Any:
    """处理单个 URL 的重试逻辑"""
    max_retries = 5
    retry_delay = 1

    for attempt in range(1, max_retries + 1):
        try:
            result = await _try_get_data(
                url,
                method,
                module_name,
                key_path,
                code,
                attempt
            )
            if result is not None:
                return result

            # 指数退避等待
            if attempt < max_retries:
                await asyncio.sleep(retry_delay * attempt)

        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            logger.info(f"第 {attempt} 次网络请求失败: {str(e)}")
        except Exception as e:
            logger.info(f"第 {attempt} 次发生未知错误: {str(e)}", exc_info=True)

    logger.info(f"所有 {max_retries} 次尝试均失败: {url}")
    return None

async def _try_get_data(
    url: str,
    method: int,
    module_name: str,
    key_path: Optional[str],
    code: int,
    attempt: int
) -> Any:
    """单次数据获取尝试"""
    # 尝试获取数据
    raw_resp = await visit_url(
        module_name=module_name,
        url=url,
        method=method
    )

    if not raw_resp:
        logger.info(f"第 {attempt} 次尝试收到空响应 [{url}]")
        return None

    try:
        resp = json.loads(raw_resp)
    except json.JSONDecodeError as e:
        logger.info(f"第 {attempt} 次尝试JSON解析失败 [{url}]: {str(e)}")
        logger.info(f"响应片段: {raw_resp[:200]}...")
        return None

    # 状态码验证
    if int(code) != 5210 and int(resp.get('code')) != code:
        logger.info(f"第 {attempt} 次尝试收到异常状态码 [{url}]: {resp.get('code')}")
        logger.debug(f"完整响应: {resp}")
        return None

    logger.info(f"第 {attempt} 次尝试通过基础验证 [{url}]")

    # 返回完整响应或提取指定路径
    return _extract_data(resp, key_path) if key_path else resp

def _extract_data(resp: dict, key_path: str) -> Any:
    """递归提取嵌套数据"""
    current = resp
    for key in key_path.split('.'):
        if not isinstance(current, dict) or key not in current:
            logger.info(f"路径解析失败: '{key_path}' (层级: '{key}')")
            return None
        current = current[key]
    logger.info(f"成功提取路径数据: {key_path}")
    return current

def _cancel_all_tasks(tasks: List[asyncio.Task]):
    """安全取消所有任务"""
    for t in tasks:
        if not t.done():
            t.cancel()

async def _wait_for_tasks_cleanup(tasks: List[asyncio.Task]):
    """等待所有任务结束（忽略取消异常）"""
    await asyncio.gather(*tasks, return_exceptions=True)

'''推送配置相关'''

async def change_push_config(push_name:str,push_tp:list=[],push_group:list=[],push_user:list=[],push_template:str="html",push_time:str="1 9 * * *"):
    '''
    修改全局推送配置
    :param push_name: 推送名称
    :param push_tp: 推送类型("各类推送服务")
    :param push_group: 推送群组(群组列表)
    :param push_user: 推送用户(用户列表)
    :param push_template: 推送模板(模板类型)
    :param push_time: 推送时间(cron表达式)
    '''
    if push_name == None:
        logger.info("没有找到需要修改的推送配置")
        return await error_info(error_list=["❌没有找到需要修改的推送配置"],module_name=module_name)
    else:
        config_json = read_config(tp=push_name)
        if config_json == None:
            config_json = {"push_tp":[],"group":[],"user":[],"template":"text","time":""}
        config_json["push_tp"] = push_tp
        config_json["group"].remove(push_group)
        config_json["group"] = push_group
        config_json["user"].remove(push_user)
        config_json["user"] = push_user
        config_json["template"] = push_template
        config_json["time"] = push_time
        write_config(tp=push_name,config_json=config_json)
        re_text = f"✅修改推送配置成功\n名称：{push_name}\n推送类型：{push_tp}\n群组：{push_group}\n用户：{push_user}\n模板：{push_template}\n时间：{push_time}"
        logger.info(re_text)
        reboot_push_service()
        return re_text

async def add_push_config(push_name:str,push_tp:list=[],push_group:list=[],push_user:list=[],push_template:str="html",push_time:str="1 9 * * *"):
    '''
    添加全局推送配置
    :param push_name: 推送名称
    :param push_tp: 推送类型("各类推送服务")
    :param push_group: 推送群组(群组列表)
    :param push_user: 推送用户(用户列表)
    :param push_template: 推送模板(模板类型)
    :param push_time: 推送时间(cron表达式)
    '''
    if push_name == None:
        logger.info("没有找到需要添加的推送配置")
        return await error_info(error_list=["❌没有找到需要添加的推送配置"],module_name=module_name)
    else:
        config_json = read_config(tp=push_name)
        config_json = {"push_tp":push_tp,"group":push_group,"user":push_user,"template":push_template,"time":push_time}
        write_config(tp=push_name,config_json=config_json)
        re_text = f"✅添加推送配置成功\n名称：{push_name}\n推送类型：{push_tp}\n群组：{push_group}\n用户：{push_user}\n模板：{push_template}\n时间：{push_time}"
        logger.info(re_text)
        reboot_push_service()
        return re_text

async def del_push_config(push_name:str):
    '''
    删除全局推送配置
    :param push_name: 推送名称
    '''
    if push_name == None:
        logger.info("没有找到需要删除的推送配置名称")
        return await error_info(error_list=["❌没有找到需要删除的推送配置名称"],module_name=module_name)
    else:
        config_json = read_config(tp=push_name)
        if config_json == None:
            logger.info("没有找到需要删除的推送配置")
            return await error_info(error_list=["❌没有找到需要删除的推送配置"],module_name=module_name)
        else:
            write_config(tp=push_name,config_json={})
            re_text = f"✅删除推送配置成功\n名称：{push_name}"
            logger.info(re_text)
            reboot_push_service()
            return re_text


########## 群组自定义推送配置 ##########

# 默认配置结构
DEFAULT_CONFIG = {
    'name': 'message',
    'text_list': ['123', '456'],
    "img_list": ['https://blog.loccai.top/usr/uploads/2023/03/424932489.png', 'file:///.......'],
    "composition": [0, 1, 0, 1],  # 0为文本消息，1为图片消息
    "is_forward": False,  # 是否为合并转发消息
    "target_type": "group",  # group 或 private
    "target_id": 123456,  # 群号或QQ号
    "cron_expression": "0 * * * *",  # 每小时执行一次
    "enabled": True  # 是否启用
}

# 全局变量存储定时任务
scheduled_tasks: Dict[str, asyncio.Task] = {}
task_configs: Dict[str, dict] = {}

async def heartbeat_scheduler():
    """定时心跳调度器，每小时读取配置并更新任务"""
    while True:
        try:
            await asyncio.sleep(3600)  # 等待1小时
            await reload_scheduled_tasks()
        except Exception as e:
            logger.error(f"心跳调度器错误: {e}")
            await asyncio.sleep(300)  # 出错时等待5分钟重试

async def reload_scheduled_tasks():
    """重新加载定时任务配置"""
    global scheduled_tasks, task_configs
    
    try:
        # 读取配置文件
        config_data = read_scheduler_config()
        if not config_data:
            logger.info("未找到定时任务配置")
            return
        
        current_tasks = set(scheduled_tasks.keys())
        new_tasks = set(config_data.keys())
        
        # 删除不再存在的任务
        for task_id in current_tasks - new_tasks:
            if task_id in scheduled_tasks:
                scheduled_tasks[task_id].cancel()
                del scheduled_tasks[task_id]
                del task_configs[task_id]
                logger.info(f"已删除定时任务: {task_id}")
        
        # 添加新任务或更新现有任务
        for task_id, config in config_data.items():
            '''
            if not config.get("enabled", True):
                # 如果任务被禁用，删除它
                if task_id in scheduled_tasks:
                    scheduled_tasks[task_id].cancel()
                    del scheduled_tasks[task_id]
                    del task_configs[task_id]
                continue
            '''
            if task_id not in scheduled_tasks:
                # 新任务
                task = asyncio.create_task(
                    scheduled_message_sender(task_id, config)
                )
                scheduled_tasks[task_id] = task
                task_configs[task_id] = config
                logger.info(f"已添加定时任务: {task_id}")
            else:
                # 检查配置是否有更新
                if task_configs[task_id] != config:
                    # 配置有变化，重启任务
                    scheduled_tasks[task_id].cancel()
                    task = asyncio.create_task(
                        scheduled_message_sender(task_id, config)
                    )
                    scheduled_tasks[task_id] = task
                    task_configs[task_id] = config
                    logger.info(f"已更新定时任务: {task_id}")
        
        logger.info(f"定时任务重载完成，当前运行任务数: {len(scheduled_tasks)}")
        
    except Exception as e:
        logger.error(f"重载定时任务失败: {e}")

async def scheduled_message_sender(task_id: str, config: dict):
    """定时消息发送器"""
    bot = get_bot()
    
    while True:
        try:
            # 检查cron表达式，判断是否应该发送
            if should_send_now(config.get("cron_expression", "0 * * * *")):
                await send_scheduled_message(bot, config)
            
            # 每分钟检查一次
            await asyncio.sleep(60)
            
        except asyncio.CancelledError:
            # 任务被取消，正常退出
            break
        except Exception as e:
            logger.error(f"定时任务 {task_id} 执行错误: {e}")
            await asyncio.sleep(60)  # 出错后等待1分钟继续

def should_send_now(cron_expression: str) -> bool:
    """根据cron表达式判断当前是否应该发送消息"""
    try:
        # 处理多个cron表达式用分号分隔的情况
        cron_expressions = [expr.strip() for expr in cron_expression.split(';')]
        
        for expr in cron_expressions:
            if not expr:
                continue
                
            parts = expr.split()
            if len(parts) != 5:
                logger.warning(f"无效的cron表达式: {expr}")
                continue
                
            minute, hour, day, month, weekday = parts
            
            now = datetime.datetime.now()
            current_minute = now.minute
            current_hour = now.hour
            current_day = now.day
            current_month = now.month
            current_weekday = now.weekday()  # 0=周一, 6=周日
            
            # 检查分钟
            if not _match_cron_field(minute, current_minute):
                continue
                
            # 检查小时
            if not _match_cron_field(hour, current_hour):
                continue
                
            # 检查日期
            if not _match_cron_field(day, current_day):
                continue
                
            # 检查月份
            if not _match_cron_field(month, current_month):
                continue
                
            # 检查星期（特殊处理：cron中0和7都表示周日）
            if not _match_weekday_field(weekday, current_weekday):
                continue
                
            # 所有条件都匹配
            return True
            
        return False
        
    except Exception as e:
        logger.error(f"解析cron表达式失败 {cron_expression}: {e}")
        return False

def _match_cron_field(cron_field: str, current_value: int) -> bool:
    """匹配cron字段"""
    if cron_field == '*':
        return True
        
    # 处理逗号分隔的列表
    if ',' in cron_field:
        parts = cron_field.split(',')
        return any(_match_cron_field(part.strip(), current_value) for part in parts)
    
    # 处理范围 1-5
    if '-' in cron_field:
        start_str, end_str = cron_field.split('-')
        start = int(start_str.strip())
        end = int(end_str.strip())
        return start <= current_value <= end
    
    # 处理步长 */5 (简单支持)
    if '/' in cron_field:
        # 这里简化处理，只支持 */n 形式
        if cron_field.startswith('*/'):
            step = int(cron_field[2:])
            return current_value % step == 0
        return False
    
    # 简单数字匹配
    return current_value == int(cron_field)

def _match_weekday_field(weekday_field: str, current_weekday: int) -> bool:
    """特殊处理星期字段，支持cron的星期表示法（0和7=周日）"""
    if weekday_field == '*':
        return True
        
    # 将当前星期转换为cron格式（0=周日, 1=周一, ..., 6=周六）
    # 注意：我们的current_weekday是 0=周一, 6=周日
    # 转换为cron格式：0=周日, 1=周一, ..., 6=周六
    cron_weekday = (current_weekday + 1) % 7  # 将周一到周日(0-6)转换为周日到周六(0-6)
    
    if ',' in weekday_field:
        parts = weekday_field.split(',')
        return any(_match_weekday_field(part.strip(), current_weekday) for part in parts)
    
    if '-' in weekday_field:
        start_str, end_str = weekday_field.split('-')
        start = int(start_str.strip())
        end = int(end_str.strip())
        # 处理周日的情况（0和7都表示周日）
        if start == 7:
            start = 0
        if end == 7:
            end = 0
        return start <= cron_weekday <= end
    
    # 简单数字匹配，处理7表示周日的情况
    weekday_num = int(weekday_field)
    if weekday_num == 7:
        weekday_num = 0
    return cron_weekday == weekday_num

def parse_text_message(text):
    """
    处理文本消息，将<at:xxx>等特殊标记转换为对应的MessageSegment
    并返回合并后的MessageSegment对象
    
    Args:
        str[text]: 原始文本消息
        
    Returns:
        List[MessageSegment]: 合并后的消息段对象列表
    """
    # 正则表达式匹配 <at:xxx> 格式的标记
    pattern = r'(<at:(.*?)>)'

    logger.debug(f"自定义推送消息处理前文本: {text}")

    result = []
    last_end = 0
    
    # 查找所有匹配的at标记
    for match in re.finditer(pattern, text):
        # 添加标记前的普通文本
        if match.start() > last_end:
            normal_text = text[last_end:match.start()]
            result.append(MessageSegment.text(normal_text))
        
        # 处理at标记
        at_content = match.group(2)  # 获取:后面的内容
        if at_content == 'all':
            # @全体成员
            result.append(MessageSegment.at("all"))
        elif at_content.isdigit():
            # @具体用户
            result.append(MessageSegment.at(int(at_content)))
        else:
            # 如果不是数字也不是all，保持原样作为普通文本
            result.append(MessageSegment.text(match.group(0)))
        
        last_end = match.end()
    
    # 添加最后剩余的普通文本
    if last_end < len(text):
        remaining_text = text[last_end:]
        result.append(MessageSegment.text(remaining_text))
    
    # 如果文本为空，返回空文本段
    if not result:
        return [MessageSegment.text("")]
    
    logger.debug(f"自定义推送消息处理后: {str(result)}")

    return result

async def send_scheduled_message(bot, config: dict):
    """发送定时消息"""
    try:
        target_type = config.get("target_type", "group")
        target_id = config.get("target_id")
        
        if not target_id:
            logger.error("未指定目标ID")
            return
        
        # 构建消息
        message = await build_message_from_config(config)
        
        # 发送消息
        if target_type == "group":
            await bot.send_group_msg(group_id=target_id, message=message)
        elif target_type == "private":
            await bot.send_private_msg(user_id=target_id, message=message)
        else:
            logger.error(f"不支持的目标类型: {target_type}")
            return
            
        logger.info(f"定时消息发送成功: {config.get('name', '未知任务')} -> {target_type}:{target_id}")
        
        # 记录发送日志
        await record_message_sent(config)
        
    except Exception as e:
        logger.error(f"发送定时消息失败: {e}")

async def build_message_from_config(config: dict) -> Message:
    """根据配置构建消息"""
    composition = config.get("composition", [])
    text_list = config.get("text_list", [])
    img_list = config.get("img_list", [])
    is_forward = config.get("is_forward", False)
    
    if is_forward:
        # 构建合并转发消息
        return await build_forward_message(bot, composition, text_list, img_list, config)
    else:
        # 构建普通消息
        return build_normal_message(composition, text_list, img_list)

def build_normal_message(composition: List[int], text_list: List[str], img_list: List[str]) -> Message:
    """构建普通消息"""
    message = Message()
    
    text_index = 0
    img_index = 0
    
    for msg_type in composition:
        if msg_type == 0 and text_index < len(text_list):
            # 文本消息
            #message.append(MessageSegment.text(text_list[text_index]))
            message.extend(parse_text_message(text_list[text_index]))
            text_index += 1
        elif msg_type == 1 and img_index < len(img_list):
            # 图片消息
            img_url = img_list[img_index]
            if img_url.startswith('http'):
                message.append(MessageSegment.image(img_url))
            elif img_url.startswith('file://'):
                message.append(MessageSegment.image(img_url[7:]))  # 去掉file://前缀
            else:
                message.append(MessageSegment.image(img_url))
            img_index += 1
    
    return message

async def build_forward_message(bot, composition: List[int], text_list: List[str], 
                               img_list: List[str], config: dict) -> Message:
    """构建合并转发消息"""
    # 这里需要根据实际平台API实现合并转发
    # 以下为示例实现
    messages = []
    
    text_index = 0
    img_index = 0
    
    for i, msg_type in enumerate(composition):
        if msg_type == 0 and text_index < len(text_list):
            messages.append({
                "type": "node",
                "data": {
                    "name": "七七小天才",
                    "uin": bot.self_id,
                    "content": Message(parse_text_message(text_list[text_index]))
                }
            })
            text_index += 1
        elif msg_type == 1 and img_index < len(img_list):
            img_url = img_list[img_index]
            messages.append({
                "type": "node",
                "data": {
                    "name": "七七小天才", 
                    "uin": bot.self_id,
                    "content": Message(MessageSegment.image(img_url))
                }
            })
            img_index += 1
    
    # 返回合并转发消息
    return Message(MessageSegment.forward(messages))

async def record_message_sent(config: dict):
    """记录消息发送日志"""
    try:
        log_data = read_json(tp="scheduled_messages_log") or {}
        current_date = datetime.datetime.now().strftime('%Y-%m-%d')
        
        if current_date not in log_data:
            log_data[current_date] = []
        
        log_entry = {
            "id": str(uuid.uuid4()),
            "task_name": config.get('name', '未知'),
            "target_type": config.get('target_type'),
            "target_id": config.get('target_id'),
            "send_time": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "composition": config.get('composition', []),
            "is_forward": config.get('is_forward', False)
        }
        
        log_data[current_date].append(log_entry)
        write_json(tp="scheduled_messages_log", data=log_data)
        
    except Exception as e:
        logger.error(f"记录消息发送日志失败: {e}")

def read_scheduler_config() -> Dict[str, dict]:
    """读取定时任务配置"""
    try:
        return read_json(tp="scheduler_config") or {}
    except Exception as e:
        logger.error(f"读取定时任务配置失败: {e}")
        return {}

def write_scheduler_config(config: Dict[str, dict]):
    """写入定时任务配置"""
    try:
        write_json(tp="scheduler_config", data=config)
        return True
    except Exception as e:
        logger.error(f"写入定时任务配置失败: {e}")
        return False

# 管理函数
async def add_scheduled_task(task_config: dict) -> str:
    """添加定时任务"""
    task_id = str(uuid.uuid4())
    
    # 读取现有配置
    config_data = read_scheduler_config()
    config_data[task_id] = task_config
    
    # 保存配置
    if write_scheduler_config(config_data):
        # 触发重载
        await reload_scheduled_tasks()
        return task_id
    else:
        raise Exception("保存配置失败")

async def remove_scheduled_task(task_id: str) -> bool:
    """删除定时任务"""
    config_data = read_scheduler_config()
    
    if task_id in config_data:
        del config_data[task_id]
        if write_scheduler_config(config_data):
            await reload_scheduled_tasks()
            return True
    
    return False

async def enable_scheduled_task(task_id: str) -> bool:
    """启用定时任务"""
    config_data = read_scheduler_config()
    
    if task_id in config_data:
        config_data[task_id]["enabled"] = True
        if write_scheduler_config(config_data):
            await reload_scheduled_tasks()
            return True
    
    return False

async def disable_scheduled_task(task_id: str) -> bool:
    """禁用定时任务"""
    config_data = read_scheduler_config()
    
    if task_id in config_data:
        config_data[task_id]["enabled"] = False
        if write_scheduler_config(config_data):
            await reload_scheduled_tasks()
            return True
    
    return False

async def update_scheduled_task(task_id: str, new_config: dict) -> bool:
    """更新定时任务"""
    config_data = read_scheduler_config()
    
    if task_id in config_data:
        config_data[task_id] = new_config
        if write_scheduler_config(config_data):
            await reload_scheduled_tasks()
            return True
    
    return False

def get_scheduled_tasks() -> Dict[str, dict]:
    """获取所有定时任务"""
    return read_scheduler_config()


async def check_scheduler_health():
    """检查定时任务调度器健康状态"""
    try:
        active_tasks = len(scheduled_tasks)
        total_configs = len(read_scheduler_config() or {})
        
        logger.info(f"定时任务调度器状态: 运行中 {active_tasks}/{total_configs}")
        
        # 检查是否有任务异常
        for task_id, task in scheduled_tasks.items():
            if task.done():
                logger.warning(f"定时任务 {task_id} 已结束，正在重启...")
                config = task_configs.get(task_id)
                if config:
                    new_task = asyncio.create_task(
                        scheduled_message_sender(task_id, config)
                    )
                    scheduled_tasks[task_id] = new_task
        
        return [f"✅ 定时任务调度器正常 (运行: {active_tasks}, 配置: {total_configs})"]
        
    except Exception as e:
        return [f"❌ 定时任务调度器检查失败: {str(e)}"]

# 启动函数
async def start_heartbeat_scheduler():
    """启动心跳调度器"""
    # 初始加载配置
    await reload_scheduled_tasks()
    
    # 启动调度器
    asyncio.create_task(heartbeat_scheduler())
    logger.info("自定义定时任务心跳调度器已启动")



# 在插件顶部获取驱动实例
driver = get_driver()

@driver.on_startup
async def start_push_service():
    """NoneBot启动后自动启动推送服务"""
    logger.info("NoneBot已启动，正在启动推送服务...")
    #启动推送服务
    reboot_push_service()
    logger.info("默认推送服务已成功启动")
    await start_heartbeat_scheduler()
    logger.info("所有推送服务已成功启动")

