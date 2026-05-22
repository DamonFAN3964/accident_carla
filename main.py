#!/usr/bin/env python3
"""
主程序 - 车辆对抗行为场景生成系统（支持中英文）
Main Program - Vehicle Collision Scenario Generation System (Supports Chinese/English)

系统专注于车辆对抗行为（碰撞场景）的生成，支持5种碰撞类型：
1. 直道-直道-迎面相撞
2. 直道-直道-变道剐蹭
3. 直道-直道-追尾
4. 直道-转弯
5. 转弯-转弯

系统架构 / System Architecture:
1. 入口层 / Entry Layer: main.py（文本输入 / Text Input）
2. 数据预处理层 / Data Preprocessing Layer:
   - description_enhancer.py: 语义增强分析 / Semantic enhancement analysis
   - task_scheduler.py: 任务分解和分配 / Task decomposition and assignment
3. 代码生成层 / Code Generation Layer:
   - carla_environment.py: 根据 scene_data 生成环境设置代码 / Generate environment code from scene_data
   - scenario_route_selector_agent.py: 根据碰撞类型/地图选择路径并生成车辆对抗代码 / Generate route and vehicle collision code
   - sensor_data_collection_agent.py: 生成 DeepAccident 对齐数据采集代码 / Generate DeepAccident-aligned sensor code
4. 代码整合层 / Code Integration Layer:
   - carla_code_merger.py: 合并代码并保存到 generated_scenario.py / Merge code and save to generated_scenario.py
"""

import sys
import os
import argparse
from typing import Optional, Tuple, Dict, Any

# 添加当前目录到Python路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agents.description_enhancer import default_description_enhancer
from agents.task_scheduler import default_task_scheduler
from agents.carla_environment import default_environment_agent
from agents.scenario_route_selector_agent import default_scenario_route_selector_agent
from agents.carla_code_merger import default_code_merger
from agents.sensor_data_collection_agent import default_sensor_data_collection_agent


def create_scene_data_from_text(user_prompt: str) -> dict:
    """从用户输入文本创建场景数据结构
    Create scene data structure from user input text
    
    Args:
        user_prompt (str): 用户输入的场景描述 / User input scene description
        
    Returns:
        dict: 场景数据结构 / Scene data structure
    """
    # 根据 prompt 的碰撞类型+语义要素推荐场景与地图（prompt -> map 联动）
    scene_recommendation = default_scenario_route_selector_agent.recommend_scene_and_map(user_prompt)
    scene_type = scene_recommendation.get('scene_type', 'urban')
    map_name = scene_recommendation.get('map_name', 'Town01')
    scene_name_map = {
        'highway': ('高速公路', 'Highway'),
        'tunnel': ('隧道', 'Tunnel'),
        'mountain': ('山区', 'Mountain'),
        'urban': ('城市', 'Urban'),
        'rural': ('乡村', 'Rural'),
    }
    scene_name_cn, scene_name_en = scene_name_map.get(scene_type, ('城市', 'Urban'))

    # 构建场景数据结构
    scene_data = {
        'video_id': 'text_input',
        'description': {
            'text': user_prompt,
            'causes': user_prompt,  # 使用相同文本作为原因
            'measures': ''  # 文本输入没有措施字段
        },
        'weather': {
            'type': 'sunny',
            'name_cn': '晴天',
            'name_en': 'Clear'
        },
        'light': {
            'type': 'day',
            'name_cn': '白天',
            'name_en': 'Day'
        },
        'scenes': {
            'type': scene_type,
            'name_cn': scene_name_cn,
            'name_en': scene_name_en,
            'map_name': map_name
        },
        'linear': {
            'type': 'straight',
            'name_cn': '直道',
            'name_en': 'Arterials/Straight Road'
        },
        'has_accident': True  # 默认认为是事故场景
    }
    
    return scene_data


def generate_scenario_from_text(user_prompt: str, save_path: str = 'generated_scenario.py',
                                route_pair_index: Optional[int] = None,
                                ego_route_file: Optional[str] = None,
                                other_route_file: Optional[str] = None,
                                enable_data_collection: bool = True,
                                strict_llm: bool = False) -> Tuple[bool, Dict[str, Any]]:
    """从文本输入生成车辆对抗行为场景
    Generate vehicle collision scenario from text input

    Args:
        user_prompt (str): 用户输入的场景描述 / User input scene description
        save_path (str): 保存路径 / Save path
        route_pair_index (Optional[int]): 指定路径对索引（从0开始），如果为None则随机选择
        ego_route_file (Optional[str]): 指定自车路径文件名（如 "route_00_00.xml"）
        other_route_file (Optional[str]): 指定另一辆车路径文件名（如 "route_00_01.xml"）
        enable_data_collection (bool): True=合并传感器/DeepAccident 采集代码，False=仅环境与车辆行驶
        strict_llm (bool): True 时若步骤2/3 LLM 失败则返回 (False, meta)，不视为成功

    Returns:
        (saved_ok, meta): meta 含 llm_semantic_ok / llm_task_ok / llm_pipeline_ok
    """
    print(f"\n{'='*60}")
    print("车辆对抗行为场景生成系统 / Vehicle Collision Scenario Generation System")
    print("支持中英文 / Supports Chinese & English")
    print(f"{'='*60}\n")
    
    # 步骤1: 创建场景数据结构
    print("步骤1/8: 解析文本输入...")
    print("Step 1/8: Parsing text input...")
    print("-" * 40)
    
    scene_data = create_scene_data_from_text(user_prompt)
    
    print(f"[OK] 场景数据创建成功 / Scene data created successfully")
    print(f"   用户输入/User Input: {user_prompt}")
    print(f"   场景类型/Scene Type: {scene_data['scenes']['type']}")
    print(f"   地图/Map: {scene_data['scenes'].get('map_name', 'N/A')}")
    
    # 步骤2: 语义增强分析
    print(f"\n步骤2/8: 语义增强分析...")
    print("Step 2/8: Semantic enhancement analysis...")
    print("-" * 40)
    
    analysis_result: Dict[str, Any] = {}
    try:
        analysis_result = default_description_enhancer.analyze_scene_complexity(user_prompt)
        print(f"[OK] 分析完成 / Analysis completed")
        print(f"   复杂度等级/Complexity: {analysis_result.get('complexity_level', 'N/A')}")
    except Exception as e:
        print(f"[WARNING] 分析失败，继续执行 / Analysis failed, continuing: {e}")
        analysis_result = {"_llm_ok": False}

    semantic_llm_ok = bool(analysis_result.get("_llm_ok"))

    # 步骤3: 任务分配
    print(f"\n步骤3/8: 任务分解和分配...")
    print("Step 3/8: Task decomposition and assignment...")
    print("-" * 40)

    task_result: Dict[str, Any] = {"_llm_ok": False, "tasks": {}, "schedule": {}}
    try:
        task_result = default_task_scheduler.decompose_and_schedule(user_prompt)
        _ = default_task_scheduler.assign_tasks_to_carla_agents(
            task_result.get('tasks', {}),
            task_result.get('schedule', {})
        )
        print(f"[OK] 任务分配完成 / Task assignment completed")
    except Exception as e:
        print(f"[WARNING] 任务分配失败，使用默认分配 / Task assignment failed, using defaults: {e}")
        task_result = dict(task_result)
        task_result["_llm_ok"] = False

    task_llm_ok = bool(task_result.get("_llm_ok"))
    llm_pipeline_ok = semantic_llm_ok and task_llm_ok
    if not llm_pipeline_ok:
        print(
            "\n[WARNING] LLM 语义/任务步骤未完全成功（常因 API 额度或网络）；"
            "已用默认分析继续生成路径脚本。/ "
            "LLM semantic/task steps incomplete (quota/network); defaults used.\n"
        )
    
    # 步骤4: 生成环境设置代码
    print(f"\n步骤4/8: 生成环境设置代码...")
    print("Step 4/8: Generating environment setup code...")
    print("-" * 40)
    
    try:
        env_code = default_environment_agent.generate_environment_code(scene_data)
        print(f"[OK] 环境代码生成完成 / Environment code generated")
    except Exception as e:
        print(f"[ERROR] 环境代码生成失败 / Environment code generation failed: {e}")
        env_code = ""
    
    # 步骤5: 生成路径和车辆代码
    print(f"\n步骤5/8: 根据碰撞类型生成路径和车辆代码...")
    print("Step 5/8: Generating route and vehicle code based on collision type...")
    print("-" * 40)
    
    try:
        route_code = default_scenario_route_selector_agent.generate_route_code(
            user_prompt,
            route_pair_index=route_pair_index,
            ego_route_file=ego_route_file,
            other_route_file=other_route_file
        )
        print(f"[OK] 路径和车辆代码生成完成 / Route and vehicle code generated")
    except Exception as e:
        print(f"[ERROR] 路径和车辆代码生成失败 / Route and vehicle code generation failed: {e}")
        import traceback
        traceback.print_exc()
        route_code = ""
    
    # 步骤6: 生成Traffic Manager代码
    print(f"\n步骤6/8: 生成Traffic Manager代码...")
    print("Step 6/8: Generating Traffic Manager code...")
    print("-" * 40)
    
    try:
        traffic_manager_code = default_scenario_route_selector_agent.generate_traffic_manager_code()
        print(f"[OK] Traffic Manager代码生成完成 / Traffic Manager code generated")
    except Exception as e:
        print(f"[WARNING] Traffic Manager代码生成失败，继续执行 / Traffic Manager code generation failed, continuing: {e}")
        traffic_manager_code = ""
    
    # 步骤7: 生成数据采集代码（DeepAccident 对齐输出；可用 --scene 跳过）
    print(f"\n步骤7/8: 生成数据采集代码...")
    print("Step 7/8: Generating data collection (sensor) code...")
    print("-" * 40)
    
    sensor_code = ""
    if enable_data_collection:
        try:
            sensor_code = default_sensor_data_collection_agent.generate_data_collection_code(scene_data)
            print(f"[OK] 数据采集代码生成完成 / Data collection code generated")
        except Exception as e:
            print(f"[WARNING] 传感器代码生成失败，继续执行 / Sensor code generation failed, continuing: {e}")
            sensor_code = ""
    else:
        print("[SKIP] 仅运行场景模式：不注入数据采集代码 / Scene-only: no data collection in script")
    
    # 步骤8: 整合并保存代码
    print(f"\n步骤8/8: 整合并保存代码...")
    print("Step 8/8: Merging and saving code...")
    print("-" * 40)

    meta: Dict[str, Any] = {
        "save_path": save_path,
        "llm_semantic_ok": semantic_llm_ok,
        "llm_task_ok": task_llm_ok,
        "llm_pipeline_ok": llm_pipeline_ok,
        "script_saved": False,
        "strict_llm": strict_llm,
    }

    try:
        code_blocks = {
            'environment_code': env_code,
            'route_code': route_code,
            'traffic_manager_code': traffic_manager_code,
            'sensor_code': sensor_code
        }

        full_script = default_code_merger.merge_code(
            scene_data, code_blocks
        )
        success = default_code_merger.save_to_file(full_script, save_path)
        meta["script_saved"] = success

        if success:
            print(f"[OK] 场景脚本已保存 / Scenario script saved: {save_path}")
            print(f"\n{'='*60}")
            print("生成完成！/ Generation completed!")
            print(f"{'='*60}\n")
            print(f"运行场景 / Run scenario:")
            print(f"  1. 启动CARLA / Start CARLA: ./CarlaUE4.sh")
            print(f"  2. 运行脚本 / Run script: python {save_path}")
            overall_ok = success and (not strict_llm or llm_pipeline_ok)
            if strict_llm and not llm_pipeline_ok:
                print("[ERROR] --strict-llm：LLM 未完全成功，视为失败 / strict LLM required but degraded")
            return overall_ok, meta
        else:
            print(f"[ERROR] 保存失败 / Save failed")
            return False, meta

    except Exception as e:
        print(f"[ERROR] 代码整合失败 / Code merging failed: {e}")
        import traceback
        traceback.print_exc()
        meta["script_saved"] = False
        meta["error"] = str(e)
        return False, meta


def main():
    """主函数 / Main Function"""
    parser = argparse.ArgumentParser(
        description="车辆对抗行为场景生成（支持中英文）。生成 generated_scenario.py 后，在 CARLA 机运行 python generated_scenario.py。"
    )
    parser.add_argument(
        "user_prompt",
        nargs="?",
        default=None,
        help="场景需求描述（可选；不填则提示输入）",
    )
    parser.add_argument("--route-pair-index", type=int, default=None, help="路径对索引（从0开始），默认随机")
    parser.add_argument("--ego-route", type=str, default=None, help="自车路径文件名，如 route_00_00.xml")
    parser.add_argument("--other-route", type=str, default=None, help="另一车路径文件名，如 route_00_01.xml")
    parser.add_argument(
        "--scene",
        action="store_true",
        help="生成的 generated_scenario.py 不含数据采集（仅环境+路径+车辆行驶），适合调试观感",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default="generated_scenario.py",
        help="生成脚本的保存路径（默认 generated_scenario.py）",
    )
    parser.add_argument(
        "--strict-llm",
        action="store_true",
        help="步骤2/3 任一 LLM 失败则退出码 1（仍写入 .py，便于排查）",
    )
    args = parser.parse_args()

    user_prompt = args.user_prompt
    if user_prompt is None:
        user_prompt = input("请输入您的场景需求 / Enter your scene requirement: ").strip()

    if not user_prompt:
        print("错误: 请输入有效的场景需求 / Error: Please enter a valid scene requirement")
        sys.exit(1)

    if args.scene:
        print("[配置] 仅场景运行：输出脚本不含传感器/数据集采集代码 / Scene-only script (no sensor collection)")

    # 生成场景
    success, _meta = generate_scenario_from_text(
        user_prompt,
        save_path=args.output,
        route_pair_index=args.route_pair_index,
        ego_route_file=args.ego_route,
        other_route_file=args.other_route,
        enable_data_collection=not args.scene,
        strict_llm=args.strict_llm,
    )

    if not success:
        print("\n[ERROR] 场景生成失败 / Scenario generation failed")
        sys.exit(1)


if __name__ == '__main__':
    main()
