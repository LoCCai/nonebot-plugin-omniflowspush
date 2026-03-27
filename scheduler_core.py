import time
from typing import Tuple
from nonebot import logger, get_bot
from nonebot_plugin_apscheduler import scheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from nonebot.adapters.onebot.v11 import MessageSegment, Message

from .config_manager import ConfigManager
from .api_fetcher import APIFetcher
from .html_renderer import HTMLRenderer
from .message_builder import MessageBuilder
from .tasks.built_in import BuiltInTasks
from .tasks.heartbeats import HeartbeatTasks

# 导入用户群组验证依赖
from src.utils.user_group_fx import filter_groups_by_member_count, check_send_valid

class SchedulerManager:
    @classmethod
    def reload_all(cls):
        """重载所有推送和心跳配置"""
        for job in scheduler.get_jobs():
            if job.id.startswith("qipi_"): job.remove()

        push_configs = ConfigManager.get_push_config()
        for task_name, conf in push_configs.items():
            if not isinstance(conf, dict): continue
            cron_expr = conf.get("time")
            if cron_expr:
                scheduler.add_job(
                    cls.execute_push, CronTrigger.from_crontab(cron_expr),
                    args=[task_name, conf], id=f"qipi_push_{task_name}",
                    replace_existing=True, misfire_grace_time=360
                )

        heart_configs = ConfigManager.get_heart_config()
        for hb_name, hb_conf in heart_configs.items():
            if not isinstance(hb_conf, dict): continue
            mins = int(hb_conf.get("check_time", 2))
            scheduler.add_job(
                cls.execute_heartbeat, IntervalTrigger(minutes=mins),
                args=[hb_name, hb_conf], id=f"qipi_hb_{hb_name}",
                replace_existing=True
            )
        logger.info("✅ 推送调度器与心跳服务重载完成")

    # ================= 🚀 核心修复：纯整数集合运算，拒绝一切字符串类型污染 =================
    @classmethod
    async def _get_valid_contacts(cls, bot) -> tuple:
        """获取所有真实的群/好友（整型集合）"""
        group_list = await bot.get_group_list(no_cache=True)
        friend_list = await bot.get_friend_list(no_cache=True)
        return {int(g["group_id"]) for g in group_list}, {int(f["user_id"]) for f in friend_list}

    @classmethod
    async def _generate_preliminary_lists(cls, config: dict, valid_groups: set, valid_users: set, bot) -> tuple:
        check_type = config.get("check_type", "default")
        min_numbers = config.get("min_numbers", 0)
        max_numbers = config.get("max_numbers", 9999)

        # 确保 JSON 配置里的群/用户也是整型集合
        config_groups = {int(gid) for gid in config.get("group", []) if str(gid).isdigit()}
        config_users = {int(uid) for uid in config.get("user", []) if str(uid).isdigit()}
        
        if check_type == "numbers":
            # 人数筛选（需要传入字典列表给原函数，取出后再转整型）
            filtered = await filter_groups_by_member_count(bot, [{"group_id": g} for g in valid_groups], min_numbers, max_numbers)
            return [int(g['group_id']) for g in filtered], []
            
        elif check_type == "blacklist":
            # 反转群与用户：有效池 - 黑名单
            return list(valid_groups - config_groups), list(valid_users - config_users)
            
        elif check_type == "blackgroup":
            # 反转群：有效池 - 黑名单。白名单用户：有效池 ∩ 配置用户
            return list(valid_groups - config_groups), list(config_users & valid_users)
            
        else: # whitelist / default / whitegroup
            # 纯白名单：有效池 ∩ 配置目标
            return list(config_groups & valid_groups), list(config_users & valid_users)

    @classmethod
    async def _validate_accessibility(cls, bot, group_list: list, user_list: list) -> tuple:
        """调用底层的真实发送检测，返回整型列表"""
        valid_groups = await check_send_valid(bot=bot, tp="group", info_list=[int(g) for g in group_list])
        valid_users = await check_send_valid(bot=bot, tp="user", info_list=[int(u) for u in user_list])
        
        # 统一转为整型以备后续使用
        v_groups_int = [int(g) for g in valid_groups]
        v_users_int = [int(u) for u in valid_users]
        
        modified = len(v_groups_int) != len(group_list) or len(v_users_int) != len(user_list)
        return v_groups_int, v_users_int, modified

    @classmethod
    def _update_config_lists(cls, push_name: str, config: dict, final_groups: list, final_users: list):
        check_type = config.get("check_type", "default")
        
        if check_type in ["default", "whitelist", "whitegroup"]:
            config["group"] = list(set(final_groups))
            config["user"] = list(set(final_users))
        elif check_type == "blackgroup":
            config["user"] = list(set(final_users))
        else:
            return # blacklist 或 numbers 模式不修改配置里的名单
            
        all_configs = ConfigManager.get_push_config()
        all_configs[push_name] = config
        ConfigManager.write_json(ConfigManager.push_config_path, all_configs)
        logger.info(f"已清理不可达目标并更新配置: {push_name}")

    # ================= 流水线核心 =================
    @classmethod
    async def execute_push(cls, push_name: str, config: dict, is_test: bool = False):
        try: bot = get_bot()
        except ValueError: return

        # 1. 铁桶防御级的发送目标确定
        groups_to_send = []
        users_to_send = []

        if is_test:
            # 【测试模式】：无脑使用 config 里传进来的 group 和 user，绝对不进行任何反转计算和探活！
            logger.info(f"🔧 进入测试模式，忽略黑白名单限制，强制定向发送")
            groups_to_send = [int(g) for g in config.get("group", []) if str(g).isdigit()]
            users_to_send = [int(u) for u in config.get("user", []) if str(u).isdigit()]
        else:
            # 【生产模式】：执行极其严格的群组有效性和黑白名单校验
            try:
                valid_groups, valid_users = await cls._get_valid_contacts(bot)
                pre_groups, pre_users = await cls._generate_preliminary_lists(config, valid_groups, valid_users, bot)
                
                # 进行主动发送探活
                g_send, u_send, modified = await cls._validate_accessibility(bot, pre_groups, pre_users)
                
                # 赋值给最终发送变量
                groups_to_send = g_send
                users_to_send = u_send
                
                if modified: 
                    cls._update_config_lists(push_name, config, groups_to_send, users_to_send)
            except Exception as e:
                logger.error(f"联系人校验崩溃: {e}")
                return

        if not groups_to_send and not users_to_send:
            logger.warning(f"推送任务 [{push_name}] 最终无可用发送目标，跳过流水线。")
            return

        # 2. 准备执行流水线
        push_list = config.get("push_list", [])
        if not push_list and "push_tp" in config:
            push_list = [{"name": tp, "get": f"builtin://{tp}", "rendering": "builtin", "send": "single_0"} for tp in config["push_tp"]]

        send_groups = {}
        logger.info(f"🚀 开始执行流水线: {push_name} (目标群:{len(groups_to_send)} 目标用户:{len(users_to_send)})")

        for item in push_list:
            get_rule = item.get("get", "")
            render_rule = item.get("rendering", "text")
            send_rule = item.get("send", "single_0")

            raw_data = None
            elements = []

            # ================= 阶段 A: 获取数据 (GET) =================
            try:
                if get_rule.startswith("builtin://"):
                    tp_name = get_rule.replace("builtin://", "")
                    _, raw_data = await BuiltInTasks.handle(tp_name, config)
                    
                elif get_rule.startswith("api://"):
                    api_name = get_rule.replace("api://", "")
                    api_conf = ConfigManager.get_api_config().get(api_name)
                    if api_conf:
                        render_mode, raw_data = await APIFetcher.fetch_custom_api(api_name, api_conf, force_render=render_rule)
                        if render_mode == "error":
                            logger.error(str(raw_data[0]))
                            continue
                        render_rule = render_mode
                        
                elif get_rule.startswith("text://"):
                    raw_text = APIFetcher.replace_variables(get_rule.replace("text://", "", 1))
                    raw_data = APIFetcher.parse_rich_text(raw_text)
                    
                elif get_rule.startswith("http") or get_rule.startswith("file://") or get_rule.startswith("base64://"):
                    if get_rule.startswith("file://"): raw_data = get_rule[7:] 
                    else: raw_data = get_rule
            except Exception as e:
                logger.error(f"节点 [{item.get('name')}] GET失败: {e}")
                continue
                
            if not raw_data: continue

            # ================= 阶段 B: 渲染数据 (RENDERING) =================
            try:
                if isinstance(raw_data, (Message, MessageSegment)) and render_rule in ["text", "builtin"]:
                    elements = [raw_data]
                elif isinstance(raw_data, list) and len(raw_data) > 0 and isinstance(raw_data[0], Message) and render_rule in ["text", "builtin"]:
                    elements = raw_data
                elif render_rule == "pic":
                    elements = [MessageSegment.image(str(raw_data))]
                elif render_rule == "html" and isinstance(raw_data, dict) and "template" in raw_data:
                    img_seg = await HTMLRenderer.render_dynamic_template(raw_data["template"], raw_data["data"])
                    elements = [img_seg]
                elif render_rule == "fallback":
                    pic_path = str(ConfigManager.image_path / "push" / f"fallback_{int(time.time())}.png")
                    img_seg = await HTMLRenderer.render_fallback_html(raw_data, pic_path)
                    elements = [img_seg]
                elif render_rule == "text":
                    elements = [MessageSegment.text(str(raw_data))]
                elif render_rule == "builtin":
                    elements = raw_data if isinstance(raw_data, list) else [raw_data]
            except Exception as e:
                logger.error(f"节点 [{item.get('name')}] RENDERING失败: {e}")
                continue

            if not elements: continue

            # ================= 阶段 C: 归类分组 =================
            if send_rule not in send_groups:
                send_groups[send_rule] = {"is_forward": send_rule.startswith("forward"), "elements": []}
            send_groups[send_rule]["elements"].extend(elements)

        # ================= 阶段 D: 交由 MessageBuilder 发送 =================
        for rule_name, group_data in send_groups.items():
            if not group_data["elements"]: continue
            temp_config = config.copy()
            temp_config["is_forward"] = group_data["is_forward"]
            
            logger.info(f"➡️ 正在发送 [{rule_name}] (合并: {group_data['is_forward']})")
            
            # 【注意】：必须使用我们前面安全隔离出来的 groups_to_send！
            await MessageBuilder.push_to_targets(bot, groups_to_send, "group", group_data["elements"], temp_config)
            await MessageBuilder.push_to_targets(bot, users_to_send, "private", group_data["elements"], temp_config)

    @classmethod
    async def execute_heartbeat(cls, hb_name: str, config: dict):
        try: bot = get_bot()
        except ValueError: return
        if hb_name == "4399_push": await HeartbeatTasks.check_4399_db_heartbeat(bot, config)
        elif hb_name == "check_group_card": await HeartbeatTasks.check_and_fix_bot_group_card(bot, config)
        elif hb_name == "refresh_group_cache": await HeartbeatTasks.refresh_group_cache(bot, config)
        elif hb_name == "ds_push": await HeartbeatTasks.check_ds_dynamic_heartbeat(bot, config)