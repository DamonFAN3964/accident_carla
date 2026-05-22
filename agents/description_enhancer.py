import json
import traceback
from termcolor import colored
from .agent_base import BaseAgent


class DescriptionEnhancerAgent(BaseAgent):
    """语义增强代理，负责分析用户需求的语义信息和场景复杂度（支持中英文）"""
    
    def __init__(self):
        instructions = """你是一个专门分析车辆对抗行为场景需求的助手。
系统专注于车辆碰撞场景，你需要分析用户碰撞场景需求的复杂度、涉及的关键要素和语义信息。
支持中英文输入。请提供结构化的分析结果。"""
        super().__init__("Description Enhancer Agent", instructions)


    def analyze_scene_complexity(self, user_prompt):
        """分析场景复杂度和语义信息
        
        Args:
            user_prompt (str): 用户提示
            
        Returns:
            dict: 复杂度分析和语义增强结果
        """
        prompt_parts = [
            "请分析以下自动驾驶场景需求，提供复杂度分析和语义增强信息。",
            
            "分析维度包括：",
            "1. 复杂度评估：",
            "   - 涉及车辆数量",
            "   - 操作类型复杂度",
            "   - 空间关系复杂度",
            "   - 语义抽象程度",
            
            "2. 语义信息提取：",
            "   - 关键车辆属性（类型、颜色、数量）",
            "   - 位置和空间关系",
            "   - 运动状态和行为",
            "   - 场景环境要素",
            
            "请以JSON格式返回结果，包含：",
            "- complexity_level: 复杂度等级（1-5，1最简单，5最复杂）",
            "- vehicle_count_estimate: 预估涉及车辆数量",
            "- operation_types: 涉及的操作类型列表",
            "- key_elements: 关键要素提取",
            "  - vehicles: 车辆相关信息",
            "  - spatial: 空间位置信息",
            "  - motion: 运动行为信息",
            "  - environment: 环境要素",
            "- processing_recommendations: 处理建议",
            
            f"场景需求：{user_prompt}"
        ]

        full_prompt = "\n\n".join(prompt_parts)
        
        try:
            response = self.run(full_prompt)
            
            print(f"{colored('[Description Enhancer] 语义增强分析', color='cyan', attrs=['bold'])} \
                   \n{colored('[原始响应>>>]', attrs=['bold'])} {response}")

            # 解析JSON响应
            start = response.index("{")
            answer = response[start:]
            end = answer.rfind("}")
            answer = answer[:end+1]
            analysis_result = json.loads(answer)
            analysis_result["_llm_ok"] = True
            
            print(f"{colored('[分析结果>>>]', attrs=['bold'])} {json.dumps(analysis_result, ensure_ascii=False, indent=2)} \n")
            
            return analysis_result
            
        except Exception as e:
            print(f"语义增强分析错误: {e}")
            traceback.print_exc()
            return {
                "complexity_level": 3,
                "vehicle_count_estimate": 1,
                "operation_types": ["添加车辆"],
                "key_elements": {},
                "processing_recommendations": "使用默认处理流程",
                "_llm_ok": False,
            }


# 创建默认实例
default_description_enhancer = DescriptionEnhancerAgent()
