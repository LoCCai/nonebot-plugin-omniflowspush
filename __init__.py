#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
====qiqi-bot|Push====
60S观世界/易即今日/Moyu/QIQI-Bulletin/Read/Yitoday/Hot_News
@Author：LoCCai
@Processe:LoCCai
@API:iyk0/2xb/soyiji
@time: 2022年5月31日
@last_change: 2025年4月13日
@version: 3.0 (重构流水线版)
技术栈：Regx|Await|Eval|PIL|os
"""
module_name = "QIQI-Push"

import re, uuid, random, time, datetime
from typing import Tuple, Any, Dict, List
from nonebot.plugin import PluginMetadata

# ================= 菜单卡片部分 =================
__plugin_meta__ = PluginMetadata(
    name='七七综合推送系统',
    description='支持自定义API、多平台热榜、动态卡片渲染的高级推送系统 | 技术栈：OneBot V11',
    usage='使用命令前缀触发对应指令，或依靠定时调度器被动触发',
    extra={
        'menu_data': [
            # ========== 基础内容获取 ==========
            {
                'func': '获取各类简报/新闻',
                'trigger_method': '正则触发',
                'trigger_condition': '![支持的名称] 或 /[支持的名称]',
                'brief_des': '<ft color=green>获取指定新闻热榜</ft>',
                'detail_des': '<ft size=40 color=green>内置支持：60s、读世界、IT资讯、微博热搜等，且支持自动匹配您配置的自定义API</ft>'
            },
            {
                'func': 'IT资讯/微博热点',
                'trigger_method': '命令触发',
                'trigger_condition': '<命令前缀>IT资讯 或 <命令前缀>微博热搜',
                'brief_des': '<ft color=green>获取指定平台的热门</ft>',
                'detail_des': '<ft size=40 color=green>拉取对应平台的资讯长图</ft>'
            },
            # ========== 全局推送管理 ==========
            {
                'func': '添加推送配置',
                'trigger_method': '命令触发(交互式)',
                'trigger_condition': '<命令前缀>add_push_config [参数]',
                'brief_des': '<ft color=green>添加一条全局流水线推送</ft>',
                'detail_des': '<ft size=40 color=green>可单行带参数触发，也可无参数触发后跟随机器人向导进行配置</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            {
                'func': '修改推送配置',
                'trigger_method': '命令触发(正则解析)',
                'trigger_condition': '<命令前缀>change_push_config [名称] [字段=值]',
                'brief_des': '<ft color=green>修改现有的推送参数</ft>',
                'detail_des': '<ft size=40 color=green>例如：change_push_config 测试 time="30 8 * * *" group=123,456</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            {
                'func': '删除推送配置',
                'trigger_method': '命令触发',
                'trigger_condition': '<命令前缀>del_push_config [名称]',
                'brief_des': '<ft color=green>删除一条全局推送</ft>',
                'detail_des': '<ft size=40 color=green>删除对应的流水线配置，并立即刷新调度器</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            {
                'func': '重载七七推送',
                'trigger_method': '命令触发',
                'trigger_condition': '<命令前缀>reboot_push_service 或 重载七七推送',
                'brief_des': '<ft color=green>重新加载所有配置与调度</ft>',
                'detail_des': '<ft size=40 color=green>重新读取配置文件并刷新所有定时任务与心跳任务</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            # ========== 自定义API管理 ==========
            {
                'func': '设置API',
                'trigger_method': '命令触发',
                'trigger_condition': '<命令前缀>设置API [名称] [键=值]',
                'brief_des': '<ft color=green>挂载一个外部API数据源</ft>',
                'detail_des': '<ft size=40 color=green>示例：/设置API 新闻 url=http://xxx extract_path=data.list</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            {
                'func': '删除API',
                'trigger_method': '命令触发',
                'trigger_condition': '<命令前缀>删除API [名称]',
                'brief_des': '<ft color=green>删除外部API数据源</ft>',
                'detail_des': '<ft size=40 color=green>从配置库中删除指定的API配置</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            # ========== 自定义定时任务 ==========
            {
                'func': '自定义定时任务管理',
                'trigger_method': '命令触发(交互式)',
                'trigger_condition': '<命令前缀>添加定时任务 / 删除定时任务 / 查看定时任务 / 开启定时任务 / 关闭定时任务 / 取消添加定时任务',
                'brief_des': '<ft color=green>高度自由的私人/群组定时发送机</ft>',
                'detail_des': '<ft size=40 color=green>支持多段图文拼接、合并转发设定，可随时开启或关闭</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            # ========== 手动干预与广播 ==========
            {
                'func': '超级推送(su_push)',
                'trigger_method': '命令触发(交互式)',
                'trigger_condition': '<命令前缀>su_push [群号] [用户] [推送内容]',
                'brief_des': '<ft color=green>临时广播推送内容</ft>',
                'detail_des': '<ft size=40 color=green>支持同时向多个群和多个好友推送指定的流水线内容</ft>\n<ft color=red>权限：仅超级用户</ft>'
            },
            {
                'func': '更新日志记录',
                'trigger_method': '命令触发(状态机)',
                'trigger_condition': '<命令前缀>更新日志 [版本号]',
                'brief_des': '<ft color=green>进入更新日志录入模式</ft>',
                'detail_des': '<ft size=40 color=green>逐步记录更新和修复内容，最终生成长图日志并推送</ft>\n<ft color=red>权限：仅超级用户</ft>'
            }
        ],
        'menu_template': 'default'
    }
)

'''从 基础 库'''
import nonebot
from nonebot import get_driver, on_regex, on_command, logger, on_message
from nonebot.matcher import Matcher
from nonebot.adapters.onebot.v11 import Message, MessageEvent, Bot, GroupMessageEvent, MessageSegment, PrivateMessageEvent
from nonebot.typing import T_State
from nonebot.params import CommandArg, Arg, RegexGroup
from nonebot.permission import SUPERUSER
from nonebot.exception import FinishedException
from nonebot_plugin_waiter import waiter

from nonebot_plugin_apscheduler import scheduler
from apscheduler.triggers.cron import CronTrigger

'''从 QIQI 工具库'''
from src.utils.basic_fx import read_json,write_json,error_info,FindKey,basic_text,is_json,visit_url,get_mday,GetMiddleStr,download_image,process_ids,universal_prompt,safe_check_file
from src.utils.message_fx import send_forward_msg,send_combined_message
'''从 新架构 库'''
from .config_manager import ConfigManager
from .scheduler_core import SchedulerManager
from .api_fetcher import APIFetcher
from .tasks.built_in import BuiltInTasks
from .tasks.heartbeats import HeartbeatTasks
from .html_renderer import HTMLRenderer
from .message_builder import MessageBuilder

# ================= 启动初始化 =================
driver = get_driver()

@driver.on_startup
async def _():
    ConfigManager.init_dirs()
    SchedulerManager.reload_all()
    await reload_scheduled_tasks() 
    logger.info(f"{module_name} 模块加载完毕，流水线与心跳服务启动成功。")

def _is_cancel(text: str) -> bool: return text.strip().lower() in ["取消", "cancel", "exit"]
def _is_all(text: str) -> bool: return text.strip().lower() in ["全部", "all"]

async def fetch_data_for_manual(name: str, force_render: str = None) -> Tuple[bool, Any]:
    """辅助：手动触发推送时，通过双视图架构获取数据并渲染"""
    is_builtin, elements = await BuiltInTasks.handle(name, {})
    if is_builtin: return True, elements
    
    api_conf = ConfigManager.get_api_config().get(name)
    if api_conf:
        # APIFetcher 现在返回：(渲染模式, 处理后的数据字典或图文列表)
        render_mode, result_data = await APIFetcher.fetch_custom_api(name, api_conf, force_render)
        
        if render_mode == "error":
            return False, result_data
            
        # 1. HTML 模板渲染模式
        if render_mode == "html":
            tpl_name = result_data["template"]
            json_payload = result_data["data"]
            img_seg = await HTMLRenderer.render_dynamic_template(tpl_name, json_payload)
            return True, [img_seg]
            
        # 2. 文本/图文模板映射模式
        elif render_mode == "text":
            return True, result_data
            
        # 3. 万能排版兜底模式 (fallback)
        elif render_mode == "fallback":
            pic_path = str(ConfigManager.image_path / "push" / f"fallback_{int(time.time())}.png")
            img_seg = await HTMLRenderer.render_fallback_html(result_data, pic_path)
            return True, [img_seg]
            
    return False, [f"❌ 推送源 [{name}] 不存在或获取失败"]

# ================= 1. 日常触发指令 (升级参数支持) =================
get_push = on_regex(r"^[/！!](.*)$", priority=99, block=False)
@get_push.handle()
async def _(bot: Bot, event: MessageEvent, reg_group: Tuple[Any, ...] = RegexGroup()):
    # 解析指令，支持：!epic_api、!epic_api 合并、!epic_api 分割
    raw_cmd = reg_group[0].strip().split()
    if not raw_cmd:
        return
        
    get = raw_cmd[0]
    send_mode = raw_cmd[1] if len(raw_cmd) > 1 else "追加" # 默认模式：追加
    
    msg_elements = []
    
    if get in ['今日简报', '每日简报', "简报", '每日新闻']:
        msg_elements = [MessageSegment.text(await universal_prompt(state="warning", message=['每日 简报 模块 已 下线...','原作者 停更 较久 且 后续 未开放 API 接口...'], module_name="七七PUSH"))]
    elif get in ['read60s', 'read', "读世界", '60秒读世界', '60s读世界']:
        _, msg_elements = await BuiltInTasks.handle("60s", {})
    elif get in ['60s播音', '60s播报', '读世界播报', '读世界播音']:
        _, msg_elements = await BuiltInTasks.handle("audio_60s", {})
    elif get in ['moyu', '摸鱼', "摸鱼日历", '摸鱼简报', '摸鱼推送']:
        msg_elements = [MessageSegment.text(await universal_prompt(state="warning", message=['摸鱼日历 模块 已 下线...','旧版 接口 已经 被 弃用...'], module_name="七七PUSH"))]
    else:
        # 尝试匹配自定义 API 热词
        _, msg_elements = await fetch_data_for_manual(get)
        if not msg_elements or "获取失败" in str(msg_elements[0]):
            await get_push.finish()

    if not msg_elements:
        return

    # ================= 🚀 利用 MessageBuilder 执行智能发送 =================
    target_id = event.group_id if isinstance(event, GroupMessageEvent) else event.user_id
    target_type = "group" if isinstance(event, GroupMessageEvent) else "private"
    
    # 模式 1：追加拼接（把多条组合成一个超大号的单条图文，用分隔符隔开）
    if send_mode in ["追加", "追加拼接", "add"]:
        final_msg = Message()
        for i, ele in enumerate(msg_elements):
            if isinstance(ele, Message):
                final_msg += ele
                if i < len(msg_elements) - 1:
                    final_msg += MessageSegment.text("\n" + "═"*18 + "\n")
            elif isinstance(ele, MessageSegment):
                final_msg += Message(ele)
            else:
                final_msg += MessageSegment.text(str(ele))
        await send_combined_message(bot=bot, event=event, message=final_msg)

    # 模式 2：分割发送（连发多条独立消息）
    elif send_mode in ["分割", "多条", "split"]:
        await MessageBuilder.push_to_targets(
            bot, [target_id], target_type, msg_elements, 
            {"is_forward": False, "separate_video": True}
        )
        
    # 模式 默认 3：合并转发聊天记录
    else:
        await MessageBuilder.push_to_targets(
            bot, [target_id], target_type, msg_elements, 
            {"is_forward": True, "separate_video": True}
        )

# ================= 2. 管理员测试与 SU推送 =================
push_test_Command = on_command("test_push", priority=10, block=True, permission=SUPERUSER)
@push_test_Command.handle()
async def push_test(bot: Bot, event: MessageEvent, args: Message = CommandArg()):
    key = args.extract_plain_text().strip()
    push_configs = ConfigManager.get_push_config()
    if key in push_configs:
        test_config = push_configs[key].copy()
        if isinstance(event, GroupMessageEvent): test_config["group"], test_config["user"] = [event.group_id], []
        else: test_config["group"], test_config["user"] = [], [event.user_id]
        await SchedulerManager.execute_push(key, test_config)
        await push_test_Command.finish(f"✅ 流水线 [{key}] 测试已投递。")
    else:
        _, wait_pic = await fetch_data_for_manual(key)
        final_msg = Message(f"当前测试推送：{key}\n内容：\n")
        
        wait_list = wait_pic if isinstance(wait_pic, list) else [wait_pic]
        for i, ele in enumerate(wait_list):
            if isinstance(ele, Message):
                final_msg += ele
                if i < len(wait_list) - 1:
                    final_msg += MessageSegment.text("\n" + "="*15 + "\n")
            else:
                final_msg += ele
                
        await send_combined_message(bot=bot, event=event, message=final_msg)

ds_test_cmd = on_command("introduction_msg_Push", aliases={"测试大神推送"}, priority=10, block=True, permission=SUPERUSER)
@ds_test_cmd.handle()
async def _(bot: Bot, args: Message = CommandArg()):
    mode = args.extract_plain_text().strip()
    update_val = 0 if mode == "test" else 1 if mode == "update" else -1
    ds_config = ConfigManager.get_heart_config().get("ds_push", {})
    await HeartbeatTasks.check_ds_dynamic_heartbeat(bot, ds_config, update_mode=update_val)
    await ds_test_cmd.finish("✅ 大神监控状态指令已发送")

su_push_Command = on_command("su_push", aliases={"su推送", "push"}, priority=10, block=True, permission=SUPERUSER)
@su_push_Command.handle()
async def su_push(bot: Bot, matcher: Matcher, event: MessageEvent, args: Message = CommandArg()):
    msg = args.extract_plain_text().strip()
    if msg:
        parts = msg.split(maxsplit=2)
        if len(parts) >= 3:
            matcher.set_arg("group", Message(parts[0]))
            matcher.set_arg("friends", Message(parts[1]))
            matcher.set_arg("push_type", Message(parts[2]))
        elif len(parts) == 2:
            matcher.set_arg("group", Message(parts[0]))
            matcher.set_arg("friends", Message(parts[1]))
        elif len(parts) == 1:
            matcher.set_arg("group", Message(parts[0]))
    else:
        await su_push_Command.send("⚠️ 请按提示输入（可随时回复【取消】中断）")

@su_push_Command.got("group", prompt="请输入要发送的群号（多个逗号分隔，全部回复all）：")
async def _(event: MessageEvent, state: T_State):
    t = event.get_plaintext().strip()
    if _is_cancel(t): await su_push_Command.finish("❌ 取消")
    state["group"] = [str(g["group_id"]) for g in await nonebot.get_bot().get_group_list()] if _is_all(t) else t

@su_push_Command.got("friends", prompt="请输入要发送的好友QQ（全部回复all）：")
async def _(event: MessageEvent, state: T_State):
    t = event.get_plaintext().strip()
    if _is_cancel(t): await su_push_Command.finish("❌ 取消")
    state["friends"] = [str(f["user_id"]) for f in await nonebot.get_bot().get_friend_list()] if _is_all(t) else t

@su_push_Command.got("push_type", prompt="请输入推送名称（可多个逗号分隔）：")
async def _(bot: Bot, event: MessageEvent, state: T_State):
    t = event.get_plaintext().strip()
    if _is_cancel(t): await su_push_Command.finish("❌ 取消")
    state["push_type"] = t
    
    await su_push_Command.send(f"📢 临时推送: \n群:{process_ids(state['group'])}\n用户:{process_ids(state['friends'])}\n内容:{t}\n请回复 yes 确认发送。")
    @waiter(waits=["message"], keep_session=True)
    async def check(e: MessageEvent): return e.get_plaintext()
    
    resp = await check.wait(timeout=120)
    if resp and resp.strip().lower() in ["yes", "是", "确认", "确定"]:
        wait_content = Message()
        for name in [i for i in re.split(r'[,，\s]+', t) if i]:
            try:
                _, content = await fetch_data_for_manual(name)
                c_list = content if isinstance(content, list) else [content]
                for ele in c_list:
                    if isinstance(ele, Message): wait_content += ele + MessageSegment.text("\n")
                    else: wait_content += ele
            except Exception as e:
                wait_content += MessageSegment.text(f"获取失败：{str(e)}\n")
        
        # 为了兼容 send_forward_msg，这里包成列表传过去
        for g in process_ids(state["group"]): await send_forward_msg(bot, bot.self_id, [wait_content], gid=int(g))
        for f in process_ids(state["friends"]): await send_forward_msg(bot, bot.self_id, [wait_content], uid=int(f))
        await su_push_Command.finish("✅ 发送完毕！")
    else:
        await su_push_Command.finish("❌ 已取消")

# ================= 3. 推送配置与 API 管理指令 =================
add_push_config_Command = on_command("add_push_config", aliases={"添加推送配置"}, priority=10, block=True, permission=SUPERUSER)
@add_push_config_Command.handle()
async def _(bot: Bot, event: MessageEvent, args: Message = CommandArg()):
    raw = args.extract_plain_text().strip()
    if raw:
        pattern = r'^("?)([^"\s]+)\1\s+([\w,-]+)\s+([\d,]+)\s+([\d,]+)\s+"?([^"\s]+)"?\s+"?([^"]+)"?$'
        match = re.match(pattern, raw, re.VERBOSE)
        if match:
            _, name, push_tp, group, user, template, time_str = match.groups()
            configs = ConfigManager.get_push_config()
            configs[name] = {
                "group": [] if group == "0" else list(map(int, group.split(','))),
                "user": [] if user == "0" else list(map(int, user.split(','))),
                "time": time_str,
                "push_list": [{"name": tp, "get": f"builtin://{tp}" if tp in BuiltInTasks.BASIC_PUSH_LIST or tp in ['qq-day','60s','epic'] else f"api://{tp}", "rendering": template, "send": "single_0"} for tp in push_tp.split(',')]
            }
            ConfigManager.write_json(ConfigManager.push_config_path, configs)
            SchedulerManager.reload_all()
            await add_push_config_Command.finish(f"✅ 配置 {name} 添加成功并重载！")
        else:
            await add_push_config_Command.send("⚠️ 格式错误，将进入向导模式：")
    else:
        await add_push_config_Command.send("📝 请按提示输入：")

@add_push_config_Command.got("push_name", prompt="配置名称：")
@add_push_config_Command.got("push_tp", prompt="推送内容（逗号分隔，如 qq-day,60s）：")
@add_push_config_Command.got("push_group", prompt="群组ID（逗号分隔，0无）：")
@add_push_config_Command.got("push_user", prompt="用户ID（逗号分隔，0无）：")
@add_push_config_Command.got("push_template", prompt="渲染方式（默认 builtin 或 fallback_html）：")
@add_push_config_Command.got("push_time", prompt="定时表达式（如 30 9 * * *）：")
async def _(pn: str=Arg("push_name"), ptp: str=Arg("push_tp"), pg: str=Arg("push_group"), pu: str=Arg("push_user"), pt: str=Arg("push_template"), ptime: str=Arg("push_time")):
    if _is_cancel(pn): await add_push_config_Command.finish("取消")
    configs = ConfigManager.get_push_config()
    configs[pn.strip('"')] = {
        "group": [] if pg == "0" else list(map(int, pg.split(','))), 
        "user": [] if pu == "0" else list(map(int, pu.split(','))), 
        "time": ptime.strip('"') or "1 9 * * *",
        "push_list": [{"name": tp, "get": f"builtin://{tp}" if tp in BuiltInTasks.BASIC_PUSH_LIST or tp in ['qq-day','60s','epic'] else f"api://{tp}", "rendering": pt.strip('"') or "builtin", "send": "single_0"} for tp in ptp.split(',')]
    }
    ConfigManager.write_json(ConfigManager.push_config_path, configs)
    SchedulerManager.reload_all()
    await add_push_config_Command.finish("✅ 配置添加成功并已应用！")

del_push_config_Command = on_command("del_push_config", aliases={"删除推送配置"}, priority=10, block=True, permission=SUPERUSER)
@del_push_config_Command.handle()
async def _(args: Message = CommandArg()):
    name = args.extract_plain_text().strip()
    if not name: await del_push_config_Command.finish("请提供名称")
    configs = ConfigManager.get_push_config()
    if name in configs:
        del configs[name]
        ConfigManager.write_json(ConfigManager.push_config_path, configs)
        SchedulerManager.reload_all()
        await del_push_config_Command.finish("✅ 推送配置已删除并重载")
    else: await del_push_config_Command.finish("❌ 不存在此配置")

change_push_config_Command = on_command("change_push_config", aliases={"修改推送配置"}, priority=10, block=True, permission=SUPERUSER)
@change_push_config_Command.handle()
async def handle_change_push(bot: Bot, event: MessageEvent, args: Message = CommandArg()):
    raw_input = args.extract_plain_text().strip()
    if not raw_input:
        await change_push_config_Command.finish("⚠️ 请使用正则格式: [配置名] [参数=值]（如 test time=\"30 8 * * *\" group=123）")
        
    pattern = r'^(\S+?)(?:\s+(?:(push_tp|group|user|template|time)=(?:"((?:\\"|[^"])*)"|(\S+))))+$'
    match = re.match(pattern, raw_input, re.VERBOSE)
    if not match:
        await change_push_config_Command.finish("❌ 格式解析失败。")
        
    configs = ConfigManager.get_push_config()
    push_name = raw_input.split()[0]
    
    if push_name not in configs:
        await change_push_config_Command.finish(f"❌ 找不到配置: {push_name}")
        
    param_dict = {}
    parts = raw_input.split(maxsplit=1)[1]
    for param_str in re.findall(r'(push_tp|group|user|template|time)=(?:"([^"]+)"|(\S+))', parts):
        key, val1, val2 = param_str
        val = val1 or val2
        
        if key in ["group", "user"]:
            configs[push_name][key] = [] if val == "0" else list(map(int, val.split(',')))
        elif key == "time":
            configs[push_name][key] = val
        elif key == "push_tp" or key == "template":
            # 兼容转为 push_list
            tps = val.split(',') if key == "push_tp" else [p["name"] for p in configs[push_name].get("push_list", [])]
            tmpl = val if key == "template" else "builtin"
            configs[push_name]["push_list"] = [
                {"name": tp, "get": f"builtin://{tp}" if tp in BuiltInTasks.BASIC_PUSH_LIST or tp in ['qq-day','60s','epic'] else f"api://{tp}", "rendering": tmpl, "send": "single_0"} 
                for tp in tps
            ]

    ConfigManager.write_json(ConfigManager.push_config_path, configs)
    SchedulerManager.reload_all()
    await change_push_config_Command.finish(f"✅ 配置 {push_name} 更新成功并重载！")

api_cmd = on_command("设置API", aliases={"添加API", "修改API"}, priority=10, block=True, permission=SUPERUSER)
@api_cmd.handle()
async def _(args: Message = CommandArg()):
    raw = args.extract_plain_text().split()
    if len(raw) < 2: await api_cmd.finish("格式：/设置API 名称 url=xxx extract_path=xxx")
    api_name = raw[0]
    conf = ConfigManager.get_api_config().get(api_name, {})
    for arg in raw[1:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            conf[k] = v
    apis = ConfigManager.get_api_config()
    apis[api_name] = conf
    ConfigManager.write_json(ConfigManager.api_config_path, apis)
    await api_cmd.finish(f"✅ 自定义API [{api_name}] 已保存。")

del_api_cmd = on_command("删除API", priority=10, block=True, permission=SUPERUSER)
@del_api_cmd.handle()
async def _(args: Message = CommandArg()):
    name = args.extract_plain_text().strip()
    apis = ConfigManager.get_api_config()
    if name in apis:
        del apis[name]
        ConfigManager.write_json(ConfigManager.api_config_path, apis)
        await del_api_cmd.finish("✅ API 删除成功。")

reboot_push_service_Command = on_command("reboot_push_service", aliases={"重启推送服务", "重载七七推送"}, priority=10, block=True, permission=SUPERUSER)
@reboot_push_service_Command.handle()
async def _():
    SchedulerManager.reload_all()
    await reboot_push_service_Command.finish("✅ 流水线与心跳配置重载完毕！")

# ================= 4. 更新日志交互 =================
update_cmd = on_command("更新日志", priority=10, block=True, permission=SUPERUSER)
update_data = {"state": "idle", "version": "", "update_contents": [], "fix_contents": [], "current_images": []}

@update_cmd.handle()
async def _(bot: Bot, event: MessageEvent, args: Message = CommandArg()):
    version = args.extract_plain_text().strip()
    if not version or _is_cancel(version): await update_cmd.finish("无效版本号")
    update_data.update({"state": "updating", "version": version, "update_contents": [], "fix_contents": [], "current_images": []})
    await update_cmd.send("开始记录更新内容，发'提交更新内容完毕'结束")

@update_cmd.receive()
async def _(bot: Bot, event: MessageEvent):
    if update_data["state"] == "idle": return
    text = event.get_plaintext().strip()
    
    if update_data["state"] == "updating":
        if text == "提交更新内容完毕":
            update_data["state"] = "fixing"
            await update_cmd.send("开始记录修复内容，发'提交修复内容完毕'完成")
            return
        if text:
            update_data["update_contents"].append({"text": text, "image": ""})
            await update_cmd.send(f"已添加更新: {text}")
            
    elif update_data["state"] == "fixing":
        if text == "提交修复内容完毕":
            res = f"版本 {update_data['version']} 更新日志收录完毕。\n新特性: {len(update_data['update_contents'])} 条\n修复: {len(update_data['fix_contents'])} 条"
            await send_combined_message(bot, event, Message(res))
            update_data["state"] = "idle"
            await update_cmd.finish()
        if text:
            update_data["fix_contents"].append({"text": text})
            await update_cmd.send(f"已添加修复: {text}")
    await update_cmd.reject()

# ================= 5. 定时任务自定义交互 =================
user_states: Dict[str, Dict] = {}

add_task_cmd = on_command("添加定时任务", aliases={"新建定时任务"}, priority=5, block=True, permission=SUPERUSER)
cancel_task_cmd = on_command("取消添加定时任务", aliases={"取消定时任务"}, priority=5, block=True, permission=SUPERUSER)
show_tasks_cmd = on_command("查看定时任务", aliases={"查看定时任务列表"}, priority=5, block=True, permission=SUPERUSER)
delete_task_cmd = on_command("删除定时任务", aliases={"删除定时任务"}, priority=5, block=True, permission=SUPERUSER)
open_task_cmd = on_command("开启定时任务", priority=5, block=True, permission=SUPERUSER)
close_task_cmd = on_command("关闭定时任务", priority=5, block=True, permission=SUPERUSER)
reboot_task_cmd = on_command("重启定时任务", priority=5, block=True, permission=SUPERUSER)
task_interaction = on_message(priority=10, block=False)

def read_scheduler_config(): return read_json(tp="scheduler_config") or {}
def write_scheduler_config(c): return write_json(tp="scheduler_config", data=c)

async def reload_scheduled_tasks():
    config = read_scheduler_config()
    for job in scheduler.get_jobs():
        if job.id.startswith("qi_user_push_"): job.remove()
    for tid, c in config.items():
        if c.get("enabled", True):
            p = c.get("cron_expression", "0 9 * * *").split()
            if len(p) == 5:
                scheduler.add_job(
                    send_scheduled_message, CronTrigger(minute=p[0], hour=p[1], day=p[2], month=p[3], day_of_week=p[4]),
                    args=[c], id=tid, replace_existing=True
                )

async def send_scheduled_message(c: dict):
    bot = nonebot.get_bot()
    msg = Message()
    for i, t in enumerate(c.get("composition", [])):
        if t == 0 and i < len(c.get("text_list", [])): msg += MessageSegment.text(c["text_list"][i])
        elif t == 1 and i < len(c.get("img_list", [])): msg += MessageSegment.image(c["img_list"][i])
    
    tid = c.get("target_id")
    if c.get("is_forward", False):
        if c.get("target_type") == "group": await send_forward_msg(bot, bot.self_id, [msg], gid=tid)
        else: await send_forward_msg(bot, bot.self_id, [msg], uid=tid)
    else:
        if c.get("target_type") == "group": await bot.send_group_msg(group_id=tid, message=msg)
        else: await bot.send_private_msg(user_id=tid, message=msg)

@reboot_task_cmd.handle()
async def _():
    await reload_scheduled_tasks()
    await reboot_task_cmd.finish("✅ 自定义定时任务已重启")

@open_task_cmd.handle()
async def _(args: Message = CommandArg()):
    name = args.extract_plain_text().strip()
    t = read_scheduler_config()
    for tid, c in t.items():
        if c.get('name') == name:
            t[tid]['enabled'] = True
            write_scheduler_config(t)
            await reload_scheduled_tasks()
            await open_task_cmd.finish(f"✅ 已开启: {name}")
    await open_task_cmd.finish("❌ 未找到指定的定时任务")

@close_task_cmd.handle()
async def _(args: Message = CommandArg()):
    name = args.extract_plain_text().strip()
    t = read_scheduler_config()
    for tid, c in t.items():
        if c.get('name') == name:
            t[tid]['enabled'] = False
            write_scheduler_config(t)
            await reload_scheduled_tasks()
            await close_task_cmd.finish(f"✅ 已关闭: {name}")
    await close_task_cmd.finish("❌ 未找到指定的定时任务")

@add_task_cmd.handle()
async def _(event: MessageEvent):
    user_states[str(event.user_id)] = {'step': 1, 'config': {'name': '', 'text_list': [], 'img_list': [], 'composition': [], 'is_forward': False, 'target_type': 'group', 'target_id': '', 'cron_expression': '', 'enabled': True}}
    await add_task_cmd.send("🤖 开始配置私人定时任务\n第1步：任务名")

@cancel_task_cmd.handle()
async def _(event: MessageEvent):
    if str(event.user_id) in user_states:
        del user_states[str(event.user_id)]
        await cancel_task_cmd.finish("❌ 已取消添加")

@show_tasks_cmd.handle()
async def _():
    t = read_scheduler_config()
    if not t: await show_tasks_cmd.finish("📭 当前没有配置任何自定义定时任务")
    msg = "📋 当前定时任务列表：\n\n"
    for tid, c in t.items():
        msg += f"🔹 {c.get('name')} ({tid[:8]})\n   目标: {c.get('target_type')} {c.get('target_id')}\n   时间: {c.get('cron_expression')}\n   状态: {'✅' if c.get('enabled') else '❌'}\n\n"
    await show_tasks_cmd.finish(msg.strip())

@delete_task_cmd.handle()
async def _(args: Message = CommandArg()):
    name = args.extract_plain_text().strip()
    t = read_scheduler_config()
    for tid, c in t.items():
        if c.get('name') == name:
            del t[tid]
            write_scheduler_config(t)
            await reload_scheduled_tasks()
            await delete_task_cmd.finish(f"✅ 已删除: {name}")
    await delete_task_cmd.finish("❌ 未找到")

@task_interaction.handle()
async def _(event: MessageEvent):
    uid = str(event.user_id)
    if uid not in user_states: return
    
    s = user_states[uid]
    step, c = s['step'], s['config']
    txt = event.get_plaintext().strip()
    
    try:
        if step == 1:
            c['name'] = txt
            s['step'] = 2
            await task_interaction.send("第2步：输入多行文本消息，完成发'完成'")
        elif step == 2:
            if txt.lower() == '完成':
                s['step'] = 3
                await task_interaction.send("第3步：发图片链接或直传图片，完成发'完成'")
            else:
                c['text_list'].append(txt)
                await task_interaction.send("✅ 已添加文本")
        elif step == 3:
            if txt.lower() in ['完成', '跳过']:
                s['step'] = 4
                await task_interaction.send("第4步：组合顺序 (0=文本,1=图，空格分隔如 0 1 0)")
            else:
                imgs = [i.data.get('url', '') for i in event.message if i.type == 'image']
                c['img_list'].extend(imgs)
                if txt.startswith('http'): c['img_list'].append(txt)
                await task_interaction.send(f"✅ 已添加图片，共 {len(c['img_list'])} 张")
        elif step == 4:
            c['composition'] = [int(x) for x in txt.split()]
            s['step'] = 5
            await task_interaction.send("第5步：合并转发？(是/否)")
        elif step == 5:
            c['is_forward'] = txt in ['是', 'yes', 'y']
            s['step'] = 6
            await task_interaction.send("第6步：群组/私聊？")
        elif step == 6:
            c['target_type'] = 'group' if txt in ['群组', 'group'] else 'private'
            s['step'] = 7
            await task_interaction.send("第7步：目标群号/QQ号")
        elif step == 7:
            c['target_id'] = int(txt)
            s['step'] = 8
            await task_interaction.send("第8步：cron定时，如 0 9 * * *")
        elif step == 8:
            c['cron_expression'] = txt
            s['step'] = 9
            await task_interaction.send(f"第9步：确认保存？\n配置预览:\n名称:{c['name']}\n目标:{c['target_id']}\n时间:{txt}\n(回复'确认'/'取消')")
        elif step == 9:
            if txt in ['确认', '确定']:
                # ================== 核心大变动！转入流水线 ==================
                push_list = []
                t_idx = 0
                i_idx = 0
                send_rule = "forward_1" if c.get('is_forward') else "single_0"
                
                # 遍历 composition 组合成 push_list
                for comp in c.get('composition', []):
                    if comp == 0 and t_idx < len(c.get('text_list', [])):
                        text_content = c['text_list'][t_idx]
                        push_list.append({
                            "name": f"文本段{t_idx}", 
                            "get": f"text://{text_content}", 
                            "rendering": "text", 
                            "send": send_rule
                        })
                        t_idx += 1
                    elif comp == 1 and i_idx < len(c.get('img_list', [])):
                        img_url = c['img_list'][i_idx]
                        push_list.append({
                            "name": f"图片段{i_idx}", 
                            "get": img_url, 
                            "rendering": "pic", 
                            "send": send_rule
                        })
                        i_idx += 1
                
                # 存入全局 push_config
                task_id = f"custom_task_{uuid.uuid4().hex[:8]}"
                configs = ConfigManager.get_push_config()
                
                group_list = [c['target_id']] if c['target_type'] == 'group' else []
                user_list = [c['target_id']] if c['target_type'] == 'private' else []
                
                configs[task_id] = {
                    "name": c['name'], # 存个别名方便查看
                    "group": group_list,
                    "user": user_list,
                    "time": c['cron_expression'],
                    "push_list": push_list
                }
                
                ConfigManager.write_json(ConfigManager.push_config_path, configs)
                SchedulerManager.reload_all() # 刷新全局调度器！
                
                del user_states[uid]
                await task_interaction.send("✅ 定时任务已成功并入全局流水线！")
            elif txt == '取消':
                del user_states[uid]
                await task_interaction.send("❌ 已取消")
    except Exception as e:
        del user_states[uid]
        await task_interaction.send(f"❌ 出错已退出：{e}")