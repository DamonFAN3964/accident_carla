from .agent_base import BaseAgent
from typing import Dict


class CarlaCodeMergerAgent(BaseAgent):
    """CARLA代码整合代理，负责整合所有agent生成的车辆对抗行为场景代码（支持中英文）"""
    
    def __init__(self):
        instructions = """你是一个专门整合CARLA车辆对抗行为场景代码的助手。
你需要将各个agent生成的代码片段整合成一个完整可执行的CARLA碰撞场景脚本。
支持中英文输入。"""
        super().__init__("CARLA Code Merger Agent", instructions)
    
    def merge_code(self, scene_data: dict, code_blocks: Dict[str, str]) -> str:
        """整合所有代码块（支持中英文）

        Args:
            scene_data (dict): 场景数据
            code_blocks (dict): 各agent生成的代码块
                - environment_code: 环境设置代码
                - route_code: 路径和车辆代码
        Returns:
            str: 完整的Python脚本
        """
        # 提取各部分代码
        env_code = code_blocks.get('environment_code', '')
        route_code = code_blocks.get('route_code', '')
        traffic_manager_code = code_blocks.get('traffic_manager_code', '')
        sensor_code = (code_blocks.get('sensor_code') or '').strip()
        # main() 的 finally 会调用 finalize_sensor_meta(); 无采集代码时必须提供空实现
        if not sensor_code:
            sensor_code = '''def finalize_sensor_meta():
    """Scene-only mode: no DeepAccident/sensor export. / 仅运行场景，无数据采集。"""
    pass
'''

        # 在线风险覆盖已移除，合并后的 generated_scenario 仅使用路径和 Traffic Manager 控制
        risk_override_section = """# 风险覆盖已禁用（仅路径控制）"""

        # 构建场景描述
        scene_desc_cn = f"""
场景 #{scene_data['video_id']}
- 描述: {scene_data['description']['text']}
- 天气: {scene_data['weather']['name_cn']}
- 光照: {scene_data['light']['name_cn']}
- 场景: {scene_data['scenes']['name_cn']}
- 道路: {scene_data['linear']['name_cn']}
- 事故: {'是' if scene_data['has_accident'] else '否'}
"""
        
        scene_desc_en = f"""
Scene #{scene_data['video_id']}
- Description: {scene_data['description']['text']}
- Weather: {scene_data['weather']['name_en']}
- Light: {scene_data['light']['name_en']}
- Scene: {scene_data['scenes']['name_en']}
- Road: {scene_data['linear']['name_en']}
- Accident: {'Yes' if scene_data['has_accident'] else 'No'}
"""
        
        # 生成完整脚本
        full_script = f'''#!/usr/bin/env python3
"""
自动生成的 CARLA 场景脚本
Generated CARLA Scenario Script

{scene_desc_cn}
{scene_desc_en}
"""

import time
import sys
import os
import math

# 添加 CARLA Python API 到路径 / Add CARLA Python API to path (cross-platform)
# 注意：numpy 和 PIL 在传感器代码中导入
carla_paths = [
    '/media/srtp/DATACENTER1/srtp/data/CARLA_0.9.12/PythonAPI/carla/dist/carla-0.9.12-py3.7-linux-x86_64.egg'
]
for path in carla_paths:
    if os.path.exists(path):
        sys.path.append(path)
        break

import carla


def cleanup_previous_actors(world):
    """清理之前生成的所有要素 / Cleanup all previous elements"""
    try:
        actor_list = world.get_actors()
        
        # 筛选出需要清理的actor类型
        vehicles = actor_list.filter('vehicle.*')
        walkers = actor_list.filter('walker.*')
        sensors = actor_list.filter('sensor.*')
        
        # 统计数量
        vehicle_count = len(vehicles)
        walker_count = len(walkers)
        sensor_count = len(sensors)
        
        total_count = vehicle_count + walker_count + sensor_count
        
        if total_count == 0:
            print("[INFO] 没有需要清理的要素 / No elements to cleanup")
            return
        
        print(f"[INFO] 发现 {{vehicle_count}} 辆车, {{walker_count}} 个行人, {{sensor_count}} 个传感器")
        print(f"[INFO] Found {{vehicle_count}} vehicles, {{walker_count}} walkers, {{sensor_count}} sensors")
        
        # 清理车辆
        for vehicle in vehicles:
            try:
                vehicle.destroy()
            except:
                pass
        
        # 清理行人
        for walker in walkers:
            try:
                walker.destroy()
            except:
                pass
        
        # 清理传感器
        for sensor in sensors:
            try:
                sensor.destroy()
            except:
                pass
        
        print(f"[OK] 已清理 {{total_count}} 个要素 / Cleaned up {{total_count}} elements")
        
    except Exception as e:
        print(f"[WARNING] 清理过程中出现错误 / Error during cleanup: {{e}}")


def main():
    """主函数 / Main Function"""
    actors = []  # 存储所有生成的actors
    
    try:
        # 1. 连接CARLA服务器 / Connect to CARLA Server
        print("正在连接CARLA服务器... / Connecting to CARLA server...")
        client = carla.Client('localhost', 2000)
        client.set_timeout(10.0)
        world = client.get_world()
        print("[OK] 已连接到CARLA / Connected to CARLA")
        
        # 2. 清理之前的所有要素 / Cleanup previous elements
        print("\\n正在清理之前的要素... / Cleaning up previous elements...")
        cleanup_previous_actors(world)
        
        # 3. 设置环境 / Setup Environment
        print("\\n正在设置环境... / Setting up environment...")
        world = setup_environment(world, client)
        
        # 4. 生成车辆和路径（同时生成外围车辆）/ Setup Vehicles and Routes (with Traffic Manager)
        print("\\n正在生成车辆和路径（同时生成外围交通流）... / Setting up vehicles and routes (with traffic)...")
        result = setup_vehicles_and_routes(world, client)
        # 处理返回值：可能是(actors, main_vehicles)或只有actors
        if isinstance(result, tuple) and len(result) == 2:
            vehicles, main_vehicles = result
        else:
            vehicles = result
            main_vehicles = []
            # 如果没有返回main_vehicles，尝试从vehicles中提取
            for v in vehicles:
                if v is not None and hasattr(v, 'get_transform') and hasattr(v, 'is_alive'):
                    try:
                        if v.is_alive:
                            main_vehicles.append(v)
                    except:
                        pass
                if len(main_vehicles) >= 4:
                    break
        
        actors.extend(vehicles)
        
        {risk_override_section}
        
        # 注意：Traffic Manager车辆已在setup_vehicles_and_routes中生成，这里不再重复生成
        
        # 6. 运行场景 / Run Scenario
        print("\\n场景运行中... / Scenario running...")
        print("按 Ctrl+C 停止 / Press Ctrl+C to stop")
        
        # 设置观察者视角 / Setup spectator view
        # 不固定视角，完全由用户控制
        print("\\n[镜头控制] 摄像头视角完全由您控制")
        print("[Camera Control] Camera view is fully under your control")
        print("提示：使用鼠标或WASD键自由移动和调整视角")
        print("Tip: Use mouse or WASD keys to freely move and adjust the camera view")
        
        # 完全由用户控制，不设置任何固定位置
        while True:
            time.sleep(0.1)
        else:
            # 没有车辆时保持运行 / Keep running without vehicles
            while True:
                time.sleep(1.0)
        
    except KeyboardInterrupt:
        print("\\n\\n用户中断... / User interrupted...")
    
    finally:
        # 退出前写回 meta.json（更新 total_frames、collision_occurred、collision_frame_id、collision_vehicles）
        try:
            finalize_sensor_meta()
        except Exception as _e:
            pass
        # 清理 / Cleanup
        print("\\n正在清理... / Cleaning up...")
        for actor in actors:
            # 只清理真正的 CARLA actors（有 is_alive 属性的对象）
            if actor is not None and hasattr(actor, 'is_alive'):
                try:
                    if actor.is_alive:
                        actor.destroy()
                except:
                    pass
        print("[OK] 清理完成 / Cleanup completed")


# ========== 环境设置 / Environment Setup ==========

{env_code}


# ========== 车辆和路径设置 / Vehicles and Routes Setup ==========

{route_code}

# ========== Traffic Manager 设置 / Traffic Manager Setup ==========

{traffic_manager_code}

# ========== 传感器设置 / Sensor Setup ==========

{sensor_code}


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f"错误 / Error: {{e}}")
        import traceback
        traceback.print_exc()
'''
        
        return full_script
    
    def save_to_file(self, code: str, filepath: str = 'generated_scenario.py'):
        """保存代码到文件
        
        Args:
            code (str): 生成的代码
            filepath (str): 保存路径
        """
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(code)
            print(f"[OK] 代码已保存到: {filepath}")
            return True
        except Exception as e:
            print(f"[ERROR] 保存代码失败: {e}")
            return False


# 创建默认实例
default_code_merger = CarlaCodeMergerAgent()

