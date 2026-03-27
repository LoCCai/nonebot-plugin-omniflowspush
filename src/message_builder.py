import asyncio
from typing import List, Union, Any
from nonebot import logger
from nonebot.adapters.onebot.v11 import Message, MessageSegment, Bot
from src.utils.message_fx import send_combined_message

class MessageBuilder:
    @staticmethod
    def _create_node(bot_id: int, name: str, content: Union[str, MessageSegment, Message]) -> MessageSegment:
        return MessageSegment.node_custom(user_id=bot_id, nickname=name, content=content)

    @classmethod
    async def push_to_targets(cls, bot: Bot, targets: List[int], target_type: str, 
                              elements: List[Any], config: dict):
        """执行发送逻辑 (支持 Epic 的嵌套 List 展平，提取视频/合并转发)"""
        if not targets or not elements: return

        is_forward = config.get("is_forward", False)
        separate_video = config.get("separate_video", True)

        # 展平嵌套的列表 (比如 Epic 返回的是 [Message, Message])
        flat_elements = []
        for e in elements:
            if isinstance(e, list): flat_elements.extend(e)
            else: flat_elements.append(e)

        videos = [e for e in flat_elements if isinstance(e, MessageSegment) and e.type == 'video']
        others = [e for e in flat_elements if not (isinstance(e, MessageSegment) and e.type == 'video')]

        for target_id in targets:
            try:
                # 1. 独立发送视频
                if separate_video and videos:
                    for v in videos:
                        msg = Message([v])
                        if target_type == 'group': await bot.send_group_msg(group_id=target_id, message=msg)
                        else: await bot.send_private_msg(user_id=target_id, message=msg)
                        await asyncio.sleep(1.5)

                if not others: continue

                # 2. 合并转发
                if is_forward:
                    # 将所有图文包装为合并节点
                    nodes = [cls._create_node(bot.self_id, "七七推送", e) for e in others]
                    if target_type == 'group':
                        await bot.call_api("send_group_forward_msg", group_id=target_id, messages=nodes)
                    else:
                        await bot.call_api("send_private_forward_msg", user_id=target_id, messages=nodes)
                # 3. 追加拼接（图文混排）
                else:
                    msg = Message()
                    for e in others:
                        if isinstance(e, Message):
                            msg += e
                        elif isinstance(e, MessageSegment):
                            msg += Message([e])
                        else:
                            msg += MessageSegment.text(str(e))
                            
                    # 将同一组 (single_x) 内的所有元素拼成了一条超级 Message 后，一次性发送！
                    if target_type == 'group': 
                        await bot.send_group_msg(group_id=target_id, message=msg)
                    else: 
                        await bot.send_private_msg(user_id=target_id, message=msg)
                        
            except Exception as e:
                logger.error(f"发送至 {target_type}:{target_id} 失败: {e}")