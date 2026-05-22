#!/usr/bin/env python3
"""
自动生成的 CARLA 场景脚本
Generated CARLA Scenario Script


场景 #text_input
- 描述: a vehicle merges into another lane at a non-signalized intersection while an ego-car drives straight at a non-signalized intersection in the adjacent lane, causing a side-swipe collision.
- 天气: 晴天
- 光照: 白天
- 场景: 城市
- 道路: 直道
- 事故: 是


Scene #text_input
- Description: a vehicle merges into another lane at a non-signalized intersection while an ego-car drives straight at a non-signalized intersection in the adjacent lane, causing a side-swipe collision.
- Weather: Clear
- Light: Day
- Scene: Urban
- Road: Arterials/Straight Road
- Accident: Yes

"""

import time
import sys
import os
import math

# 添加 CARLA Python API 到路径 / Add CARLA Python API to path (cross-platform)
# 注意：numpy 和 PIL 在传感器代码中导入
carla_paths = [
    '/mnt/datacenter1/srtp/data/CARLA_0.9.12/PythonAPI/carla/dist/carla-0.9.12-py3.7-linux-x86_64.egg',  # Linux
    'C:\\CARLA_0.9.12\\PythonAPI\\carla\\dist\\carla-0.9.12-py3.7-win-amd64.egg',  # Windows
    './CARLA_0.9.12/PythonAPI/carla/dist/carla-0.9.12-py3.7-linux-x86_64.egg',  # Local Linux
    './CARLA_0.9.12/PythonAPI/carla/dist/carla-0.9.12-py3.7-win-amd64.egg'  # Local Windows

    '/media/srtp/DATACENTER1/srtp/data/CARLA_0.9.12/PythonAPI/carla/dist/carla-0.9.12-py3.7-linux-x86_64.egg',]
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
        
        print(f"[INFO] 发现 {vehicle_count} 辆车, {walker_count} 个行人, {sensor_count} 个传感器")
        print(f"[INFO] Found {vehicle_count} vehicles, {walker_count} walkers, {sensor_count} sensors")
        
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
        
        print(f"[OK] 已清理 {total_count} 个要素 / Cleaned up {total_count} elements")
        
    except Exception as e:
        print(f"[WARNING] 清理过程中出现错误 / Error during cleanup: {e}")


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
        print("\n正在清理之前的要素... / Cleaning up previous elements...")
        cleanup_previous_actors(world)
        
        # 3. 设置环境 / Setup Environment
        print("\n正在设置环境... / Setting up environment...")
        world = setup_environment(world, client)
        
        # 4. 生成车辆和路径（同时生成外围车辆）/ Setup Vehicles and Routes (with Traffic Manager)
        print("\n正在生成车辆和路径（同时生成外围交通流）... / Setting up vehicles and routes (with traffic)...")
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
        
        # 风险覆盖已禁用（仅路径控制）
        
        # 注意：Traffic Manager车辆已在setup_vehicles_and_routes中生成，这里不再重复生成
        
        # 6. 运行场景 / Run Scenario
        print("\n场景运行中... / Scenario running...")
        print("按 Ctrl+C 停止 / Press Ctrl+C to stop")
        
        # 设置观察者视角 / Setup spectator view
        # 不固定视角，完全由用户控制
        print("\n[镜头控制] 摄像头视角完全由您控制")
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
        print("\n\n用户中断... / User interrupted...")
    
    finally:
        # 退出前写回 meta.json（更新 total_frames、collision_occurred、collision_frame_id、collision_vehicles）
        try:
            finalize_sensor_meta()
        except Exception as _e:
            pass
        # 清理 / Cleanup
        print("\n正在清理... / Cleaning up...")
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

def setup_environment(world, client):
    """设置CARLA环境
    天气: 晴天 (Sunny)
    光照: 白天 (Day)
    场景: 城市 (Urban)
    """
    import carla
    
    # 加载地图: urban -> Town01
    current_map = world.get_map().name
    if 'Town01' not in current_map:
        print(f"正在加载地图: Town01...")
        world = client.load_world('Town01')
        import time
        time.sleep(3)
    
    # 设置天气: sunny, 光照: day
    weather = carla.WeatherParameters(
        cloudiness=10.0,
        precipitation=0.0,
        precipitation_deposits=0.0,
        wind_intensity=10.0,
        sun_altitude_angle=70.0,
        fog_density=0.0,
        wetness=0.0
    )
    world.set_weather(weather)
    
    print("[OK] 环境设置完成")
    return world



# ========== 车辆和路径设置 / Vehicles and Routes Setup ==========

def setup_vehicles_and_routes(world, client=None):
    """设置车辆和路径
    碰撞类型: 直道-直道-变道剐蹭 (straight_straight_lane_change_scrape)
    车辆将按照指定路径点精确行驶（非自动驾驶模式）
    
    场景包含四辆车:
    - 前两辆车（红色和蓝色）: 按照文本输入解析沿着路径行驶
    - 后两辆车（绿色和黄色）: 分别在前两辆车出发点的后7米出发，按照前两辆车的路径行驶
    
    路径分析:
    - 自车路径长度: 68.22 m，速度: 15.00 m/s (54.0 km/h)
    - 另一辆车路径长度: 65.83 m，速度: 14.48 m/s (52.1 km/h)
    - 预计同步到达时间: 4.55 秒
    
    速度已根据路径长度自动调整，确保前两车同时到达终点以产生碰撞。
    后两辆车使用相同的路径和速度，保持在前两辆车后7米的位置。
    """
    collision_type = 'straight_straight_lane_change_scrape'
    import carla
    import time
    import threading
    import math

    actors = []
    blueprint_library = world.get_blueprint_library()
    
    # 获取地图
    carla_map = world.get_map()
    
    # 自车路径点
    ego_waypoints = [
        carla.Location(x=125.39, y=59.50, z=0.00),
        carla.Location(x=133.39, y=59.49, z=0.00),
        carla.Location(x=141.39, y=59.49, z=0.00),
        carla.Location(x=144.99, y=59.49, z=0.00),
        carla.Location(x=152.99, y=59.49, z=0.00),
        carla.Location(x=153.82, y=57.54, z=0.00),
        carla.Location(x=156.02, y=55.04, z=0.00),
        carla.Location(x=160.99, y=55.49, z=0.00),
        carla.Location(x=164.49, y=55.48, z=0.00),
        carla.Location(x=167.17, y=55.49, z=0.00),
        carla.Location(x=175.17, y=55.49, z=0.00),
        carla.Location(x=183.17, y=55.49, z=0.00),
        carla.Location(x=191.17, y=55.49, z=0.00),
    ]
    
    # 另一辆车路径点
    other_waypoints = [
        carla.Location(x=125.39, y=55.50, z=0.00),
        carla.Location(x=133.39, y=55.49, z=0.00),
        carla.Location(x=141.39, y=55.49, z=0.00),
        carla.Location(x=144.99, y=55.49, z=0.00),
        carla.Location(x=147.78, y=55.49, z=0.00),
        carla.Location(x=152.99, y=55.49, z=0.00),
        carla.Location(x=156.02, y=55.04, z=0.00),
        carla.Location(x=160.99, y=55.49, z=0.00),
        carla.Location(x=164.49, y=55.48, z=0.00),
        carla.Location(x=167.17, y=55.49, z=0.00),
        carla.Location(x=175.17, y=55.49, z=0.00),
        carla.Location(x=183.17, y=55.49, z=0.00),
        carla.Location(x=191.17, y=55.49, z=0.00),
    ]
    
    # 生成自车（红色车辆）
    # 选择一个常见的小型车辆
    vehicle_bps = blueprint_library.filter('vehicle.*')
    
    # 优先选择小型车辆
    preferred_vehicles = [
        'vehicle.tesla.model3',
        'vehicle.audi.a2',
        'vehicle.nissan.micra',
        'vehicle.toyota.prius',
        'vehicle.seat.leon'
    ]
    
    ego_bp = None
    for preferred in preferred_vehicles:
        try:
            ego_bp = blueprint_library.find(preferred)
            print(f"[INFO] 使用车辆蓝图: {preferred}")
            break
        except:
            continue
    
    if ego_bp is None:
        ego_bp = vehicle_bps[0]
        print(f"[INFO] 使用默认车辆蓝图")
    
    if ego_bp.has_attribute('color'):
        ego_bp.set_attribute('color', '255,0,0')  # 红色
    
    # 计算自车的初始朝向（从第一个路径点指向第二个路径点）
    if len(ego_waypoints) >= 2:
        dx = ego_waypoints[1].x - ego_waypoints[0].x
        dy = ego_waypoints[1].y - ego_waypoints[0].y
        ego_yaw = math.degrees(math.atan2(dy, dx))
    else:
        ego_yaw = -0.01
    
    # 尝试在路径点生成自车
    ego_vehicle = None
    ego_spawn_transform = carla.Transform(
        ego_waypoints[0],
        carla.Rotation(yaw=ego_yaw)
    )
    
    print(f"[INFO] 尝试在位置生成自车: ({ego_spawn_transform.location.x:.2f}, {ego_spawn_transform.location.y:.2f}, {ego_spawn_transform.location.z:.2f}), 朝向: {ego_yaw:.2f}°")
    
    # 尝试多次生成，调整Z坐标
    for z_offset in [0.0, 0.5, 1.0, 2.0]:
        ego_spawn_transform.location.z = ego_waypoints[0].z + z_offset
        ego_vehicle = world.try_spawn_actor(ego_bp, ego_spawn_transform)
        if ego_vehicle:
            print(f"[OK] 自车（红色）已生成，位置: ({ego_spawn_transform.location.x:.2f}, {ego_spawn_transform.location.y:.2f}, {ego_spawn_transform.location.z:.2f})")
            break
        else:
            if z_offset < 2.0:
                print(f"[INFO] Z坐标 {ego_waypoints[0].z + z_offset:.2f} 生成失败，尝试调整...")
    
    if not ego_vehicle:
        # 尝试使用carla_map找到最近的生成点
        print(f"[WARNING] 原始位置生成失败，尝试使用地图查找生成点...")
        try:
            waypoint = carla_map.get_waypoint(ego_waypoints[0], project_to_road=True, lane_type=carla.LaneType.Driving)
            if waypoint:
                ego_spawn_transform = waypoint.transform
                ego_spawn_transform.location.z += 0.5
                ego_vehicle = world.try_spawn_actor(ego_bp, ego_spawn_transform)
                if ego_vehicle:
                    print(f"[OK] 自车在调整后的位置生成成功: ({ego_spawn_transform.location.x:.2f}, {ego_spawn_transform.location.y:.2f}, {ego_spawn_transform.location.z:.2f})")
        except Exception as e:
            print(f"[ERROR] 使用地图查找生成点失败: {e}")
    
    if ego_vehicle:
        actors.append(ego_vehicle)
    else:
        print(f"[ERROR] 自车生成失败，已尝试所有方法")
        print(f"[DEBUG] 请检查CARLA服务器是否正常运行，地图是否加载正确")
        return []
    
    # 生成另一辆车（蓝色车辆）
    # 使用相同的车辆蓝图但颜色不同
    other_bp = None
    for preferred in preferred_vehicles:
        try:
            other_bp = blueprint_library.find(preferred)
            break
        except:
            continue
    
    if other_bp is None:
        other_bp = vehicle_bps[0]
    
    if other_bp.has_attribute('color'):
        other_bp.set_attribute('color', '0,0,255')  # 蓝色
    
    # 计算另一辆车的初始朝向（从第一个路径点指向第二个路径点）
    if len(other_waypoints) >= 2:
        dx = other_waypoints[1].x - other_waypoints[0].x
        dy = other_waypoints[1].y - other_waypoints[0].y
        other_yaw = math.degrees(math.atan2(dy, dx))
    else:
        other_yaw = 179.99
    
    # 尝试在路径点生成另一辆车
    other_vehicle = None
    other_spawn_transform = carla.Transform(
        other_waypoints[0],
        carla.Rotation(yaw=other_yaw)
    )
    
    print(f"[INFO] 尝试在位置生成另一辆车: ({other_spawn_transform.location.x:.2f}, {other_spawn_transform.location.y:.2f}, {other_spawn_transform.location.z:.2f}), 朝向: {other_yaw:.2f}°")
    
    # 尝试多次生成，调整Z坐标
    for z_offset in [0.0, 0.5, 1.0, 2.0]:
        other_spawn_transform.location.z = other_waypoints[0].z + z_offset
        other_vehicle = world.try_spawn_actor(other_bp, other_spawn_transform)
        if other_vehicle:
            print(f"[OK] 另一辆车（蓝色）已生成，位置: ({other_spawn_transform.location.x:.2f}, {other_spawn_transform.location.y:.2f}, {other_spawn_transform.location.z:.2f})")
            break
        else:
            if z_offset < 2.0:
                print(f"[INFO] Z坐标 {other_waypoints[0].z + z_offset:.2f} 生成失败，尝试调整...")
    
    if not other_vehicle:
        # 尝试使用carla_map找到最近的生成点
        print(f"[WARNING] 原始位置生成失败，尝试使用地图查找生成点...")
        try:
            waypoint = carla_map.get_waypoint(other_waypoints[0], project_to_road=True, lane_type=carla.LaneType.Driving)
            if waypoint:
                other_spawn_transform = waypoint.transform
                other_spawn_transform.location.z += 0.5
                other_vehicle = world.try_spawn_actor(other_bp, other_spawn_transform)
                if other_vehicle:
                    print(f"[OK] 另一辆车在调整后的位置生成成功: ({other_spawn_transform.location.x:.2f}, {other_spawn_transform.location.y:.2f}, {other_spawn_transform.location.z:.2f})")
        except Exception as e:
            print(f"[ERROR] 使用地图查找生成点失败: {e}")
    
    if other_vehicle:
        actors.append(other_vehicle)
    else:
        print(f"[WARNING] 另一辆车生成失败")
        print(f"[INFO] 将只运行一辆车的场景")
    
    # 生成后两辆车（跟随前两辆车，在前一辆车7米后出发）
    # 计算自车跟随车辆的起始位置（在自车起始点后7米）
    ego_follower_vehicle = None
    if ego_vehicle and len(ego_waypoints) >= 2:
        # 计算从第二个路径点指向第一个路径点的方向（反向）
        dx = ego_waypoints[0].x - ego_waypoints[1].x
        dy = ego_waypoints[0].y - ego_waypoints[1].y
        distance = math.sqrt(dx**2 + dy**2)
        if distance > 0:
            # 标准化方向向量
            dx /= distance
            dy /= distance
            # 在起始点后7米的位置
            offset_distance = 7.0
            ego_follower_start = carla.Location(
                x=ego_waypoints[0].x + dx * offset_distance,
                y=ego_waypoints[0].y + dy * offset_distance,
                z=ego_waypoints[0].z
            )
            
            # 使用相同的车辆蓝图但颜色不同（绿色）
            ego_follower_bp = None
            for preferred in preferred_vehicles:
                try:
                    ego_follower_bp = blueprint_library.find(preferred)
                    break
                except:
                    continue
            
            if ego_follower_bp is None:
                ego_follower_bp = vehicle_bps[0]
            
            if ego_follower_bp.has_attribute('color'):
                ego_follower_bp.set_attribute('color', '0,255,0')  # 绿色
            
            # 使用相同的朝向
            ego_follower_spawn_transform = carla.Transform(
                ego_follower_start,
                carla.Rotation(yaw=ego_yaw)
            )
            
            # 尝试生成跟随车辆
            for z_offset in [0.0, 0.5, 1.0, 2.0]:
                ego_follower_spawn_transform.location.z = ego_follower_start.z + z_offset
                ego_follower_vehicle = world.try_spawn_actor(ego_follower_bp, ego_follower_spawn_transform)
                if ego_follower_vehicle:
                    print(f"[OK] 自车跟随车辆（绿色）已生成，位置: ({ego_follower_spawn_transform.location.x:.2f}, {ego_follower_spawn_transform.location.y:.2f}, {ego_follower_spawn_transform.location.z:.2f})")
                    break
            
            if not ego_follower_vehicle:
                # 尝试使用地图查找生成点
                try:
                    waypoint = carla_map.get_waypoint(ego_follower_start, project_to_road=True, lane_type=carla.LaneType.Driving)
                    if waypoint:
                        ego_follower_spawn_transform = waypoint.transform
                        ego_follower_spawn_transform.location.z += 0.5
                        ego_follower_vehicle = world.try_spawn_actor(ego_follower_bp, ego_follower_spawn_transform)
                        if ego_follower_vehicle:
                            print(f"[OK] 自车跟随车辆在调整后的位置生成成功")
                except Exception as e:
                    print(f"[WARNING] 自车跟随车辆生成失败: {e}")
            
            if ego_follower_vehicle:
                actors.append(ego_follower_vehicle)
    
    # 计算另一辆车跟随车辆的起始位置（在另一辆车起始点后7米）
    other_follower_vehicle = None
    if other_vehicle and len(other_waypoints) >= 2:
        # 计算从第二个路径点指向第一个路径点的方向（反向）
        dx = other_waypoints[0].x - other_waypoints[1].x
        dy = other_waypoints[0].y - other_waypoints[1].y
        distance = math.sqrt(dx**2 + dy**2)
        if distance > 0:
            # 标准化方向向量
            dx /= distance
            dy /= distance
            # 在起始点后7米的位置
            offset_distance = 7.0
            other_follower_start = carla.Location(
                x=other_waypoints[0].x + dx * offset_distance,
                y=other_waypoints[0].y + dy * offset_distance,
                z=other_waypoints[0].z
            )
            
            # 使用相同的车辆蓝图但颜色不同（黄色）
            other_follower_bp = None
            for preferred in preferred_vehicles:
                try:
                    other_follower_bp = blueprint_library.find(preferred)
                    break
                except:
                    continue
            
            if other_follower_bp is None:
                other_follower_bp = vehicle_bps[0]
            
            if other_follower_bp.has_attribute('color'):
                other_follower_bp.set_attribute('color', '255,255,0')  # 黄色
            
            # 使用相同的朝向
            other_follower_spawn_transform = carla.Transform(
                other_follower_start,
                carla.Rotation(yaw=other_yaw)
            )
            
            # 尝试生成跟随车辆
            for z_offset in [0.0, 0.5, 1.0, 2.0]:
                other_follower_spawn_transform.location.z = other_follower_start.z + z_offset
                other_follower_vehicle = world.try_spawn_actor(other_follower_bp, other_follower_spawn_transform)
                if other_follower_vehicle:
                    print(f"[OK] 另一辆车跟随车辆（黄色）已生成，位置: ({other_follower_spawn_transform.location.x:.2f}, {other_follower_spawn_transform.location.y:.2f}, {other_follower_spawn_transform.location.z:.2f})")
                    break
            
            if not other_follower_vehicle:
                # 尝试使用地图查找生成点
                try:
                    waypoint = carla_map.get_waypoint(other_follower_start, project_to_road=True, lane_type=carla.LaneType.Driving)
                    if waypoint:
                        other_follower_spawn_transform = waypoint.transform
                        other_follower_spawn_transform.location.z += 0.5
                        other_follower_vehicle = world.try_spawn_actor(other_follower_bp, other_follower_spawn_transform)
                        if other_follower_vehicle:
                            print(f"[OK] 另一辆车跟随车辆在调整后的位置生成成功")
                except Exception as e:
                    print(f"[WARNING] 另一辆车跟随车辆生成失败: {e}")
            
            if other_follower_vehicle:
                actors.append(other_follower_vehicle)
    
    # 路径跟随控制器类
    class VehiclePathFollower:
        """车辆路径跟随控制器"""
        
        def __init__(self, vehicle, waypoints, target_speed=15.0, vehicle_index=0):
            self.vehicle = vehicle
            self.waypoints = waypoints
            self.vehicle_index = vehicle_index
            # 目标速度（m/s）
            self.target_speed = target_speed  # m/s
            self.current_waypoint_index = 0
            self.is_running = True
            self.waypoint_tolerance = 2.0  # 到达路径点的容差距离（米）
            
        def calculate_distance(self, loc1, loc2):
            """计算两点之间的距离"""
            return math.sqrt((loc1.x - loc2.x)**2 + (loc1.y - loc2.y)**2)
        
        def calculate_steering(self, vehicle_transform, target_location):
            """计算转向角度"""
            # 获取车辆当前位置和朝向
            vehicle_location = vehicle_transform.location
            vehicle_forward = vehicle_transform.get_forward_vector()
            
            # 计算目标方向向量
            target_vector = carla.Vector3D(
                x=target_location.x - vehicle_location.x,
                y=target_location.y - vehicle_location.y,
                z=0.0
            )
            
            # 标准化向量
            target_magnitude = math.sqrt(target_vector.x**2 + target_vector.y**2)
            if target_magnitude > 0:
                target_vector.x /= target_magnitude
                target_vector.y /= target_magnitude
            
            # 计算叉积来确定转向方向
            cross_product = vehicle_forward.x * target_vector.y - vehicle_forward.y * target_vector.x
            
            # 计算点积来确定转向幅度
            dot_product = vehicle_forward.x * target_vector.x + vehicle_forward.y * target_vector.y
            
            # 转向角度（范围 -1 到 1）
            steer = max(-1.0, min(1.0, cross_product * 2.0))
            
            return steer
        
        def follow_path(self):
            """沿路径行驶的主循环"""
            print(f"  [路径跟随] 开始跟随路径，共 {len(self.waypoints)} 个路径点")
            
            while self.is_running and self.current_waypoint_index < len(self.waypoints):
                if not self.vehicle or not self.vehicle.is_alive:
                    break
                
                # 获取当前目标路径点
                target_waypoint = self.waypoints[self.current_waypoint_index]
                vehicle_transform = self.vehicle.get_transform()
                vehicle_location = vehicle_transform.location
                
                # 计算到目标点的距离
                distance = self.calculate_distance(vehicle_location, target_waypoint)
                
                # 如果接近当前路径点，切换到下一个
                if distance < self.waypoint_tolerance:
                    self.current_waypoint_index += 1
                    if self.current_waypoint_index < len(self.waypoints):
                        print(f"  [路径跟随] 到达路径点 {self.current_waypoint_index}/{len(self.waypoints)}")
                    else:
                        print(f"  [路径跟随] 完成所有路径点")
                        break
                    continue
                
                # 计算控制命令
                steer = self.calculate_steering(vehicle_transform, target_waypoint)
                
                # 获取当前速度
                velocity = self.vehicle.get_velocity()
                current_speed = math.sqrt(velocity.x**2 + velocity.y**2 + velocity.z**2)
                
                # 简单的速度控制
                if current_speed < self.target_speed:
                    throttle = 0.7
                    brake = 0.0
                else:
                    throttle = 0.3
                    brake = 0.0
                
                # 应用控制命令
                control = carla.VehicleControl()
                control.steer = steer
                control.throttle = throttle
                control.brake = brake
                control.hand_brake = False
                control.manual_gear_shift = False
                
                self.vehicle.apply_control(control)
                
                time.sleep(0.05)  # 20Hz 控制频率
            
            # 路径完成后停车
            if self.vehicle and self.vehicle.is_alive:
                control = carla.VehicleControl()
                control.throttle = 0.0
                control.brake = 1.0
                self.vehicle.apply_control(control)
                print(f"  [路径跟随] 车辆已停止")
        
        def stop(self):
            """停止路径跟随"""
            self.is_running = False
    
    # 创建路径跟随控制器（但不立即启动，等所有车辆生成完成后再启动）
    path_followers_info = []
    
    # waypoints 不能为空否则路径跟随 while 不进入、车不动；蓝/黄与红/绿一致用非空列表
    ego_wp = ego_waypoints[1:] if len(ego_waypoints) > 1 else list(ego_waypoints)
    other_wp = other_waypoints[1:] if len(other_waypoints) > 1 else list(other_waypoints)
    # 准备路径跟随控制器（但不启动）；vehicle_index 与 main_vehicles 顺序一致，供风险制动按车索引
    if ego_vehicle and ego_wp:
        ego_follower = VehiclePathFollower(ego_vehicle, ego_wp, target_speed=15.00, vehicle_index=0)
        path_followers_info.append(('自车', ego_follower, 15.00))
    
    if other_vehicle and other_wp:
        other_follower = VehiclePathFollower(other_vehicle, other_wp, target_speed=14.48, vehicle_index=1)
        path_followers_info.append(('另一辆车', other_follower, 14.48))
    
    if ego_follower_vehicle and ego_waypoints:
        ego_follower_follower = VehiclePathFollower(ego_follower_vehicle, ego_waypoints, target_speed=15.00, vehicle_index=2)
        path_followers_info.append(('自车跟随车辆', ego_follower_follower, 15.00))
    
    if other_follower_vehicle and other_waypoints:
        other_follower_follower = VehiclePathFollower(other_follower_vehicle, other_waypoints, target_speed=14.48, vehicle_index=3)
        path_followers_info.append(('另一辆车跟随车辆', other_follower_follower, 14.48))
    
    print(f"[INFO] 路径跟随控制器已准备，等待所有车辆生成完成后再启动...")
    
    time.sleep(1)
    
    print(f"\n[场景信息]")
    print(f"  碰撞类型: 直道-直道-变道剐蹭")
    print(f"  控制模式: 路径跟随控制（非自动驾驶）")
    print(f"  自车路径点数: {len(ego_waypoints)}")
    print(f"  另一辆车路径点数: {len(other_waypoints)}")
    print(f"  已生成车辆数: {len(actors)} (前两辆车 + 后两辆跟随车辆)")
    print(f"  自车速度: 15.00 m/s (54.0 km/h)")
    print(f"  另一辆车速度: 14.48 m/s (52.1 km/h)")
    print(f"  预计同步到达时间: 4.55 秒")
    print(f"  后两辆车分别在前两辆车出发点的后7米出发，按照相同路径行驶")
    
    # 保存主要4辆车列表（用于Traffic Manager设置碰撞忽略）
    main_vehicles = [ego_vehicle, other_vehicle, ego_follower_vehicle, other_follower_vehicle]
    main_vehicles = [v for v in main_vehicles if v is not None and v.is_alive]
    print(f"  [INFO] 主要车辆列表已保存，共 {len(main_vehicles)} 辆车（将在Traffic Manager中设置碰撞忽略）")
    
    # 为4辆车添加传感器（RGB相机和LiDAR）
    print(f"\n  [INFO] 开始为4辆车添加传感器...")
    sensors, data_collection_flag = setup_vehicle_sensors(world, blueprint_library, main_vehicles, collision_type)
    actors.extend(sensors)
    print(f"  [OK] 传感器设置完成，共添加 {len(sensors)} 个传感器")
    print(f"  [INFO] 传感器已安装，但数据收集尚未启动（等待所有车辆启动）")
    
    # 注意：path_followers 不是 CARLA actors，不需要添加到 actors 列表
    # 它们会在程序结束时自动停止（daemon线程）
    
    # 返回actors和主要车辆列表（用于Traffic Manager）
    # actors 只包含真正的 CARLA actors（车辆对象）
    main_vehicles_list = [ego_vehicle, other_vehicle, ego_follower_vehicle, other_follower_vehicle]
    main_vehicles_list = [v for v in main_vehicles_list if v is not None and v.is_alive]
    
    # 如果提供了client，立即生成外围车辆（与4辆车同时生成）
    if client and len(main_vehicles_list) >= 4:
        print("\n[INFO] 开始同时生成外围交通流车辆...")
        try:
            # 直接在这里生成Traffic Manager车辆，而不是调用外部函数
            import random
            import math
            
            # 获取Traffic Manager
            traffic_manager = client.get_trafficmanager(8000)
            traffic_manager.set_global_distance_to_leading_vehicle(2.5)
            traffic_manager.set_synchronous_mode(False)
            traffic_manager.set_random_device_seed(0)
            traffic_manager.set_hybrid_physics_mode(True)
            traffic_manager.set_hybrid_physics_radius(70.0)
            
            # 获取地图和蓝图库
            carla_map = world.get_map()
            blueprint_library = world.get_blueprint_library()
            
            # 获取主要车辆的位置
            main_vehicle_locations = [v.get_transform().location for v in main_vehicles_list if v and v.is_alive]
            
            # 获取所有可用的spawn点
            spawn_points = carla_map.get_spawn_points()
            safe_spawn_points = []
            
            # 避免在4辆车的轨迹附近生成外围车辆，但允许更接近以增加场景真实性
            # 策略：在碰撞区域使用更大的排除距离，在其他区域使用较小的排除距离
            
            # 识别碰撞区域（两条路径最接近的区域）
            collision_zone_distance = 40.0  # 碰撞区域排除距离40米（保护碰撞点）
            normal_trajectory_distance = 20.0  # 正常轨迹排除距离20米（允许更接近，增加真实性）
            min_distance_from_vehicles = 5.0  # 距离主要车辆当前位置至少5米（允许更接近）
            
            def find_collision_zone(waypoints1, waypoints2, zone_radius):
                """找到两条路径最接近的区域（碰撞区域）"""
                if not waypoints1 or not waypoints2:
                    return []
                collision_zones = []
                min_global_distance = float('inf')
                collision_center = None
                
                # 找到两条路径最接近的点
                for wp1 in waypoints1:
                    for wp2 in waypoints2:
                        distance = math.sqrt((wp1.x - wp2.x)**2 + (wp1.y - wp2.y)**2)
                        if distance < min_global_distance:
                            min_global_distance = distance
                            collision_center = carla.Location(
                                x=(wp1.x + wp2.x) / 2,
                                y=(wp1.y + wp2.y) / 2,
                                z=(wp1.z + wp2.z) / 2
                            )
                
                # 如果找到了碰撞中心，返回碰撞区域
                if collision_center and min_global_distance < 100.0:  # 如果两条路径在100米内接近
                    collision_zones.append((collision_center, zone_radius))
                
                return collision_zones
            
            def is_in_collision_zone(spawn_loc, collision_zones):
                """检查spawn点是否在碰撞区域内"""
                for zone_center, zone_radius in collision_zones:
                    distance = math.sqrt((spawn_loc.x - zone_center.x)**2 + (spawn_loc.y - zone_center.y)**2)
                    if distance < zone_radius:
                        return True
                return False
            
            def is_near_trajectory(spawn_loc, waypoints_list, exclusion_distance):
                """检查spawn点是否在轨迹附近"""
                for waypoints in waypoints_list:
                    if not waypoints:
                        continue
                    # 检查距离每个路径点的距离
                    for wp in waypoints:
                        distance = math.sqrt((spawn_loc.x - wp.x)**2 + (spawn_loc.y - wp.y)**2)
                        if distance < exclusion_distance:
                            return True
                    # 检查距离路径段的距离（相邻路径点之间的线段）
                    for i in range(len(waypoints) - 1):
                        wp1 = waypoints[i]
                        wp2 = waypoints[i + 1]
                        # 计算点到线段的距离
                        dx = wp2.x - wp1.x
                        dy = wp2.y - wp1.y
                        px = spawn_loc.x - wp1.x
                        py = spawn_loc.y - wp1.y
                        segment_length_sq = dx*dx + dy*dy
                        if segment_length_sq < 0.01:
                            continue
                        t = max(0, min(1, (px*dx + py*dy) / segment_length_sq))
                        closest_x = wp1.x + t * dx
                        closest_y = wp1.y + t * dy
                        distance = math.sqrt((spawn_loc.x - closest_x)**2 + (spawn_loc.y - closest_y)**2)
                        if distance < exclusion_distance:
                            return True
                return False
            
            # 收集所有轨迹路径点（4辆车的路径）
            all_trajectory_waypoints = []
            if ego_waypoints:
                all_trajectory_waypoints.append(ego_waypoints)
            if other_waypoints:
                all_trajectory_waypoints.append(other_waypoints)
            
            # 识别碰撞区域
            collision_zones = []
            if ego_waypoints and other_waypoints:
                collision_zones = find_collision_zone(ego_waypoints, other_waypoints, collision_zone_distance)
                if collision_zones:
                    print(f"  [INFO] 已识别碰撞区域，将在碰撞区域周围{collision_zone_distance}米内排除外围车辆")
            
            # 过滤spawn点：在碰撞区域使用大排除距离，在其他区域使用小排除距离
            for spawn_point in spawn_points:
                # 首先检查是否在碰撞区域内（使用更大的排除距离）
                if is_in_collision_zone(spawn_point.location, collision_zones):
                    continue  # 跳过碰撞区域内的spawn点
                
                # 检查是否在轨迹附近（使用较小的排除距离，允许更接近）
                if is_near_trajectory(spawn_point.location, all_trajectory_waypoints, normal_trajectory_distance):
                    continue  # 跳过在轨迹附近的spawn点
                
                # 检查是否太接近主要车辆当前位置（允许更接近，5米即可）
                is_safe = True
                for main_loc in main_vehicle_locations:
                    distance = math.sqrt((spawn_point.location.x - main_loc.x)**2 + (spawn_point.location.y - main_loc.y)**2)
                    if distance < min_distance_from_vehicles:
                        is_safe = False
                        break
                
                if is_safe:
                    safe_spawn_points.append(spawn_point)
            
            if not safe_spawn_points:
                # 如果没有安全点，放宽正常轨迹排除距离到15米
                print(f"  [WARNING] 没有找到远离轨迹的spawn点，放宽排除距离到15米...")
                normal_trajectory_distance = 15.0
                for spawn_point in spawn_points:
                    if is_in_collision_zone(spawn_point.location, collision_zones):
                        continue
                    if is_near_trajectory(spawn_point.location, all_trajectory_waypoints, normal_trajectory_distance):
                        continue
                    is_safe = True
                    for main_loc in main_vehicle_locations:
                        distance = math.sqrt((spawn_point.location.x - main_loc.x)**2 + (spawn_point.location.y - main_loc.y)**2)
                        if distance < min_distance_from_vehicles:
                            is_safe = False
                            break
                    if is_safe:
                        safe_spawn_points.append(spawn_point)
                
                if not safe_spawn_points:
                    # 如果还是没有，至少排除碰撞区域和车辆当前位置附近
                    print(f"  [WARNING] 仍然没有找到安全点，至少排除碰撞区域和车辆附近...")
                    for spawn_point in spawn_points:
                        if is_in_collision_zone(spawn_point.location, collision_zones):
                            continue
                        is_safe = True
                        for main_loc in main_vehicle_locations:
                            distance = math.sqrt((spawn_point.location.x - main_loc.x)**2 + (spawn_point.location.y - main_loc.y)**2)
                            if distance < min_distance_from_vehicles:
                                is_safe = False
                                break
                        if is_safe:
                            safe_spawn_points.append(spawn_point)
                    
                    if not safe_spawn_points:
                        safe_spawn_points = spawn_points
            
            # 生成外围车辆
            vehicle_bps = blueprint_library.filter('vehicle.*')
            num_vehicles = min(150, len(safe_spawn_points))
            selected_spawn_points = random.sample(safe_spawn_points, num_vehicles) if len(safe_spawn_points) >= num_vehicles else safe_spawn_points
            
            traffic_vehicles = []
            # 减小批量大小，提高生成速度
            batch_size = 10
            
            # 先快速生成所有车辆，不设置autopilot（提高生成速度）
            print(f"  [INFO] 快速生成外围车辆（不启动运动）...")
            for batch_start in range(0, len(selected_spawn_points), batch_size):
                batch_spawn_points = selected_spawn_points[batch_start:batch_start + batch_size]
                batch_vehicles = []
                
                for spawn_point in batch_spawn_points:
                    bp = random.choice(vehicle_bps)
                    if bp.id in ['vehicle.tesla.model3', 'vehicle.audi.a2', 'vehicle.nissan.micra', 'vehicle.toyota.prius', 'vehicle.seat.leon']:
                        other_bps = [b for b in vehicle_bps if b.id not in ['vehicle.tesla.model3', 'vehicle.audi.a2', 'vehicle.nissan.micra', 'vehicle.toyota.prius', 'vehicle.seat.leon']]
                        if other_bps:
                            bp = random.choice(other_bps)
                    
                    if bp.has_attribute('color'):
                        color = random.choice(['0,0,0', '255,255,255', '128,128,128', '200,200,200', '100,100,100', '150,150,150', '50,50,50'])
                        bp.set_attribute('color', color)
                    
                    vehicle = world.try_spawn_actor(bp, spawn_point)
                    if vehicle:
                        batch_vehicles.append(vehicle)
                
                traffic_vehicles.extend(batch_vehicles)
                if (batch_start // batch_size + 1) % 5 == 0 or batch_start + batch_size >= len(selected_spawn_points):
                    print(f"  [进度] 已生成 {len(traffic_vehicles)}/{num_vehicles} 辆外围车辆（车辆生成中...）")
            
            # 所有车辆生成完成后，统一设置Traffic Manager控制（批量处理，提高效率）
            print(f"  [INFO] 所有外围车辆已生成，正在统一启动运动...")
            for i, vehicle in enumerate(traffic_vehicles):
                vehicle.set_autopilot(True, traffic_manager.get_port())
                try:
                    speed_diff = random.uniform(-20, 20)
                    traffic_manager.vehicle_percentage_speed_difference(vehicle, speed_diff)
                except:
                    pass
                # 每50辆车显示一次进度
                if (i + 1) % 50 == 0 or i + 1 == len(traffic_vehicles):
                    print(f"  [进度] 已启动 {i + 1}/{len(traffic_vehicles)} 辆外围车辆的运动")
            
            if traffic_vehicles:
                actors.extend(traffic_vehicles)
                print(f"[OK] 外围车辆已与主要4辆车同时生成，共 {len(traffic_vehicles)} 辆")
        except Exception as e:
            print(f"[WARNING] 同时生成外围车辆失败: {e}")
            import traceback
            traceback.print_exc()
    
    # 所有车辆生成完成后，统一启动路径跟随（确保所有车辆同时开始运动）
    print(f"\n[INFO] 所有车辆已生成完成，正在统一启动运动...")
    for name, follower, speed in path_followers_info:
        thread = threading.Thread(target=follower.follow_path, daemon=True)
        thread.start()
        speed_kmh = speed * 3.6
        print(f"[OK] {name} 路径跟随已启动（目标速度: {speed:.2f} m/s = {speed_kmh:.1f} km/h）")
    
    print(f"[OK] 所有车辆已启动，场景开始运行")
    
    # 所有车辆启动后，启用数据收集（从此时开始记录数据）
    print(f"\n[INFO] 启用传感器数据收集（从此时开始记录数据）...")
    if data_collection_flag is not None:
        data_collection_flag[0] = True
        print(f"[OK] 传感器数据收集已启用，开始记录数据")
    
    return actors, main_vehicles_list


# ========== Traffic Manager 设置 / Traffic Manager Setup ==========

def setup_traffic_manager(world, client, main_vehicles):
    """设置Traffic Manager生成外围交通流
    外围车辆不会影响主要4辆车的碰撞
    
    Args:
        world: CARLA世界对象
        client: CARLA客户端对象
        main_vehicles: 主要4辆车的列表（这些车辆不受Traffic Manager控制）
    """
    import carla
    import random
    import math
    
    try:
        # 获取Traffic Manager
        traffic_manager = client.get_trafficmanager(8000)
        traffic_manager.set_global_distance_to_leading_vehicle(2.5)
        traffic_manager.set_synchronous_mode(False)  # 异步模式
        
        # 设置Traffic Manager参数，使车辆行为更自然
        traffic_manager.set_random_device_seed(0)
        traffic_manager.set_hybrid_physics_mode(True)
        traffic_manager.set_hybrid_physics_radius(70.0)
        
        # 设置更自然的驾驶行为
        # 注意：set_global_percentage_speed_difference 可能不存在，使用全局速度差异设置
        try:
            traffic_manager.set_global_percentage_speed_difference(0.0)  # 默认速度差异为0
        except AttributeError:
            # 如果API不存在，跳过此设置
            pass
        try:
            traffic_manager.set_respawn_dormant_vehicles(False)  # 不自动重生休眠车辆
        except AttributeError:
            # 如果API不存在，跳过此设置
            pass
        
        # 为主要车辆设置，使外围车辆不会影响它们
        # 注意：主要车辆使用路径跟随控制，不受Traffic Manager控制
        # 外围车辆由Traffic Manager控制，会自动避让主要车辆
        print(f"  [INFO] 主要车辆不受Traffic Manager控制，使用路径跟随模式")
        print(f"  [INFO] 外围车辆由Traffic Manager控制，会自动避让主要车辆")
        
        # 获取地图和蓝图库
        carla_map = world.get_map()
        blueprint_library = world.get_blueprint_library()
        
        # 获取主要车辆的位置，用于避开这些区域
        main_vehicle_locations = []
        for vehicle in main_vehicles:
            if vehicle and vehicle.is_alive:
                main_vehicle_locations.append(vehicle.get_transform().location)
        
        # 获取所有可用的spawn点
        spawn_points = carla_map.get_spawn_points()
        print(f"  [DEBUG] 地图共有 {len(spawn_points)} 个spawn点")
        
        # 过滤掉距离主要车辆太近的spawn点（让外围车辆更接近主要车辆）
        safe_spawn_points = []
        min_distance = 3.0  # 最小距离3米，让外围车辆更接近主要车辆，增加可用spawn点
        
        if main_vehicle_locations:
            print(f"  [DEBUG] 主要车辆位置数量: {len(main_vehicle_locations)}")
            for spawn_point in spawn_points:
                is_safe = True
                for main_loc in main_vehicle_locations:
                    distance = math.sqrt(
                        (spawn_point.location.x - main_loc.x)**2 + 
                        (spawn_point.location.y - main_loc.y)**2
                    )
                    if distance < min_distance:
                        is_safe = False
                        break
                if is_safe:
                    safe_spawn_points.append(spawn_point)
            
            print(f"  [DEBUG] 过滤后剩余 {len(safe_spawn_points)} 个安全spawn点（距离主要车辆{min_distance}米外）")
            
            if not safe_spawn_points:
                print(f"[WARNING] 没有找到安全的spawn点（距离主要车辆{min_distance}米外），将使用所有spawn点")
                safe_spawn_points = spawn_points
        else:
            print(f"  [WARNING] 主要车辆位置为空，将使用所有spawn点")
            safe_spawn_points = spawn_points
        
        # 选择车辆蓝图（排除主要车辆使用的类型）
        vehicle_bps = blueprint_library.filter('vehicle.*')
        
        # 生成外围车辆（与主要4辆车同时生成）
        traffic_vehicles = []
        # 增加车辆数量，最多生成150辆外围车辆（或所有可用的spawn点）
        num_vehicles = min(150, len(safe_spawn_points))  # 最多生成150辆外围车辆
        
        print(f"  [INFO] 开始生成外围交通流车辆，目标数量: {num_vehicles}（可用spawn点: {len(safe_spawn_points)}）")
        
        # 随机打乱spawn点顺序
        if len(safe_spawn_points) >= num_vehicles:
            selected_spawn_points = random.sample(safe_spawn_points, num_vehicles)
        else:
            selected_spawn_points = safe_spawn_points
            num_vehicles = len(safe_spawn_points)
            print(f"  [INFO] spawn点数量不足，将生成 {num_vehicles} 辆外围车辆")
        
        # 批量生成车辆，提高效率
        batch_size = 20  # 每批生成20辆车
        
        for batch_start in range(0, len(selected_spawn_points), batch_size):
            batch_spawn_points = selected_spawn_points[batch_start:batch_start + batch_size]
            batch_vehicles = []
            
            # 批量生成车辆
            for spawn_point in batch_spawn_points:
                # 随机选择车辆蓝图
                bp = random.choice(vehicle_bps)
                
                # 确保不是主要车辆使用的类型
                if bp.id in ['vehicle.tesla.model3', 'vehicle.audi.a2', 'vehicle.nissan.micra', 
                            'vehicle.toyota.prius', 'vehicle.seat.leon']:
                    # 随机选择其他类型
                    other_bps = [b for b in vehicle_bps if b.id not in 
                                ['vehicle.tesla.model3', 'vehicle.audi.a2', 'vehicle.nissan.micra',
                                 'vehicle.toyota.prius', 'vehicle.seat.leon']]
                    if other_bps:
                        bp = random.choice(other_bps)
                
                # 设置随机颜色
                if bp.has_attribute('color'):
                    color = random.choice([
                        '0,0,0', '255,255,255', '128,128,128', '200,200,200',
                        '100,100,100', '150,150,150', '50,50,50'
                    ])
                    bp.set_attribute('color', color)
                
                # 尝试生成车辆
                try:
                    vehicle = world.try_spawn_actor(bp, spawn_point)
                    if vehicle:
                        batch_vehicles.append(vehicle)
                    else:
                        print(f"  [DEBUG] 在spawn点 ({spawn_point.location.x:.2f}, {spawn_point.location.y:.2f}) 生成车辆失败")
                except Exception as e:
                    print(f"  [WARNING] 生成车辆时出错: {e}")
            
            # 批量设置Traffic Manager控制（提高效率）
            for vehicle in batch_vehicles:
                # 设置车辆由Traffic Manager控制（确保车辆能够移动）
                vehicle.set_autopilot(True, traffic_manager.get_port())
                # 设置随机速度差异（-20%到+20%），使行为更自然
                # 注意：vehicle_percentage_speed_difference 需要传入 Actor 对象，不是 vehicle.id
                try:
                    speed_diff = random.uniform(-20, 20)
                    traffic_manager.vehicle_percentage_speed_difference(vehicle, speed_diff)
                except Exception as e:
                    print(f"  [WARNING] 设置车辆速度差异失败: {e}")
                # 设置车辆忽略红绿灯和停车标志（使交通更流畅）
                # 注意：这些API可能不存在，如果报错可以注释掉
                try:
                    traffic_manager.ignore_lights_percentage(vehicle, random.uniform(0, 5))  # 0-5%的车辆会闯红灯
                    traffic_manager.ignore_signs_percentage(vehicle, random.uniform(0, 5))  # 0-5%的车辆会忽略停车标志
                except:
                    pass  # 如果API不存在，忽略错误
            
            traffic_vehicles.extend(batch_vehicles)
            
            # 每批显示一次进度
            print(f"  [进度] 已生成 {len(traffic_vehicles)}/{num_vehicles} 辆外围车辆")
        
        # 设置全局Traffic Manager参数（所有车辆共享）
        traffic_manager.set_global_distance_to_leading_vehicle(2.5)  # 设置跟车距离
        
        # 确保所有车辆都开始移动（通过world tick）
        import time
        for _ in range(5):  # 执行5次tick，确保车辆初始化完成
            world.tick()
            time.sleep(0.1)
        
        print(f"[OK] Traffic Manager已启动，成功生成了 {len(traffic_vehicles)} 辆外围车辆（目标: {num_vehicles}）")
        if len(traffic_vehicles) == 0:
            print(f"[ERROR] 没有生成任何外围车辆！请检查spawn点是否可用")
        elif len(traffic_vehicles) < num_vehicles:
            print(f"[WARNING] 只生成了 {len(traffic_vehicles)}/{num_vehicles} 辆外围车辆，可能spawn点不足或生成失败")
        else:
            print(f"[INFO] 外围车辆与主要4辆车同时生成，不会影响主要车辆的碰撞")
            print(f"[INFO] 所有外围车辆已设置为自动行驶模式")
        
        return traffic_vehicles
        
    except Exception as e:
        print(f"[WARNING] Traffic Manager设置失败: {e}")
        return []


# ========== 传感器设置 / Sensor Setup ==========

_sensor_meta_info = None

def setup_vehicle_sensors(world, blueprint_library, vehicles, collision_type=""):
    """为 4 辆车 + 路侧节点挂载传感器并写入 DeepAccident 所需数据。"""
    import carla
    import os
    import math
    import time
    import threading
    import numpy as np
    from datetime import datetime
    from PIL import Image

    sensors = []
    script_dir = os.path.dirname(os.path.abspath(__file__))

    # DeepAccident 原始数据根目录（示例）：与 srtp 工程同级的 deepaccident_raw 子目录
    deepacc_root = os.path.join(script_dir, "deepaccident_raw")
    os.makedirs(deepacc_root, exist_ok=True)

    # DeepAccident 的 scenario_type：直接使用 collision_type（如 straight_turn）
    scenario_type = collision_type if collision_type else "default"

    session_timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    sequence_id = f"sequence_{session_timestamp}"
    print(f"  [INFO] DeepAccident 序列ID: {sequence_id} (collision_type={collision_type or '无'})")

    # DeepAccident 中用于标识一段序列的 file_prefix（如 run_0001），此处直接复用 sequence_id
    file_prefix = sequence_id

    vehicle_names = [
        'vehicle_01_ego_red',
        'vehicle_02_other_blue',
        'vehicle_03_ego_follower_green',
        'vehicle_04_other_follower_yellow'
    ]

    # srtp 车辆名 -> DeepAccident agent 名的映射
    da_agent_map = {
        "vehicle_01_ego_red": "ego_vehicle",
        "vehicle_02_other_blue": "other_vehicle",
        "vehicle_03_ego_follower_green": "ego_vehicle_behind",
        "vehicle_04_other_follower_yellow": "other_vehicle_behind",
    }
    class_alias_map = {
        "car": "car",
        "truck": "truck",
        "bus": "truck",
        "van": "van",
        "motorcycle": "motorcycle",
        "bike": "cyclist",
        "bicycle": "cyclist",
        "walker": "pedestrian",
        "pedestrian": "pedestrian",
    }

    frame_counters = {}
    sensor_frame_counters = {}
    vehicle_to_name = {}
    for i, vehicle in enumerate(vehicles):
        if vehicle and vehicle.is_alive:
            vehicle_name = vehicle_names[i] if i < len(vehicle_names) else f"vehicle_{i}"
            vehicle_to_name[vehicle.id] = (vehicle, vehicle_name)

    data_collection_started = [False]

    # 用于 meta.json（scene_description 由生成时注入），必须先于碰撞检测线程定义
    meta_info = {
        "sequence_id": sequence_id,
        "session_id": f"session_{session_timestamp}",
        "scene_description": 'a vehicle merges into another lane at a non-signalized intersection while an ego-car drives straight at a non-signalized intersection in the adjacent lane, causing a side-swipe collision.',
        "collision_type": collision_type if collision_type else "",
        "collision_occurred": None,
        "collision_frame_id": None,
        "collision_vehicles": [],
        "vehicle_names": vehicle_names,
        "total_frames": 0,
        "collection_stopped_reason": None,
        "collection_stopped_at_frame": None
    }

    COLLISION_DISTANCE_M = 6.0
    # 自动停止采集标准（满足任一即停止写入，total_frames 由最后一次落盘帧数决定）
    MAX_TOTAL_FRAMES = 5000
    STOP_AFTER_COLLISION_FRAMES = 10
    # 图像采样策略：碰撞前帧帧保存，碰撞发生后可按间隔下采样以减轻 I/O 负载
    def _check_collision_once(meta_info, vehicle_to_name, frame_counters, frame_id=None):
        if meta_info.get("collision_occurred") is True:
            return
        try:
            alive = [(v, n) for (v, n) in vehicle_to_name.values() if v and v.is_alive and not str(n).startswith("infrastructure")]
            for i in range(len(alive)):
                for j in range(i + 1, len(alive)):
                    v1, n1 = alive[i]
                    v2, n2 = alive[j]
                    loc1 = v1.get_transform().location
                    loc2 = v2.get_transform().location
                    d = math.sqrt((loc1.x - loc2.x)**2 + (loc1.y - loc2.y)**2 + (loc1.z - loc2.z)**2)
                    if d < COLLISION_DISTANCE_M:
                        meta_info["collision_occurred"] = True
                        meta_info["collision_frame_id"] = frame_id if frame_id is not None else (max(frame_counters.values()) if frame_counters else 0)
                        meta_info["collision_vehicles"] = [n1, n2]
                        print(f"  [INFO] 碰撞记录: frame_id={meta_info['collision_frame_id']}, 车辆={n1}, {n2}, 距离={d:.2f}m")
                        return
        except Exception as _:
            pass

    def _collision_check_loop():
        while meta_info.get("collision_occurred") is not True:
            time.sleep(0.08)
            if not data_collection_started[0]:
                continue
            _check_collision_once(meta_info, vehicle_to_name, frame_counters, frame_id=None)

    _collision_thread = threading.Thread(target=_collision_check_loop, daemon=True)
    _collision_thread.start()
    print("  [INFO] 碰撞检测线程已启动（每 0.08s 检查一次，阈值 {}m）".format(COLLISION_DISTANCE_M))

    def _transform_to_matrix(transform):
        """将 CARLA Transform 转为 4x4 齐次变换矩阵（世界或车体坐标），供 DeepAccident calib 使用。"""
        import math as _m
        # 注意：CARLA 的 rotation 单位是度
        yaw = _m.radians(transform.rotation.yaw)
        pitch = _m.radians(transform.rotation.pitch)
        roll = _m.radians(transform.rotation.roll)

        cy, sy = _m.cos(yaw), _m.sin(yaw)
        cp, sp = _m.cos(pitch), _m.sin(pitch)
        cr, sr = _m.cos(roll), _m.sin(roll)

        # 近似使用 Yaw-Pitch-Roll 的乘法顺序（满足标定用途即可）
        R = [
            [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
            [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
            [-sp,     cp * sr,                cp * cr],
        ]
        M = np.array(
            [
                [R[0][0], R[0][1], R[0][2], transform.location.x],
                [R[1][0], R[1][1], R[1][2], transform.location.y],
                [R[2][0], R[2][1], R[2][2], transform.location.z],
                [0.0,     0.0,     0.0,     1.0],
            ],
            dtype=np.float32,
        )
        return M

    def _camera_intrinsic(width, height, fov_deg):
        """根据图像尺寸和水平 FOV 计算相机内参矩阵（简化模型，足够 DeepAccident 使用）。"""
        import math as _m
        fov_rad = _m.radians(float(fov_deg))
        fx = 0.5 * width / _m.tan(0.5 * fov_rad)
        fy = fx
        cx = width / 2.0
        cy = height / 2.0
        K = np.array(
            [
                [fx, 0.0, cx],
                [0.0, fy, cy],
                [0.0, 0.0, 1.0],
            ],
            dtype=np.float32,
        )
        return K

    def _class_from_actor(actor):
        actor_type = actor.type_id.lower()
        for key, mapped in class_alias_map.items():
            if key in actor_type:
                return mapped
        return "car"

    def _write_bev_ground_truth(bev_path, owner_transform, actor_items, grid_extent=50.0, resolution=0.5):
        """生成与 DeepAccident 兼容的 BEV npz（含占位 bev + 语义/实例图）。"""
        grid_size = int((2.0 * grid_extent) / resolution)
        semantic = np.zeros((grid_size, grid_size), dtype=np.uint8)
        instance = np.zeros((grid_size, grid_size), dtype=np.int32)
        class_id_map = {"background": 0, "car": 1, "truck": 2, "van": 3, "cyclist": 4, "motorcycle": 5, "pedestrian": 6}
        class_id_lut = {"car": 1, "truck": 2, "van": 3, "cyclist": 4, "motorcycle": 5, "pedestrian": 6}

        oyaw = math.radians(owner_transform.rotation.yaw)
        cos_y, sin_y = math.cos(oyaw), math.sin(oyaw)
        ox, oy = owner_transform.location.x, owner_transform.location.y

        for aid, (act, actor_name) in actor_items:
            if act is None or (hasattr(act, "is_alive") and not act.is_alive):
                continue
            if str(actor_name).startswith("infrastructure"):
                continue
            tf = act.get_transform()
            bb = act.bounding_box
            bb_world = tf.transform(bb.location)
            dx = bb_world.x - ox
            dy = bb_world.y - oy
            x_ego = dx * cos_y + dy * sin_y
            y_ego = -dx * sin_y + dy * cos_y
            if abs(x_ego) > grid_extent or abs(y_ego) > grid_extent:
                continue
            ix = int((x_ego + grid_extent) / resolution)
            iy = int((y_ego + grid_extent) / resolution)
            half_l = max(1, int((2.0 * bb.extent.x) / resolution / 2.0))
            half_w = max(1, int((2.0 * bb.extent.y) / resolution / 2.0))
            x0, x1 = max(0, ix - half_l), min(grid_size, ix + half_l + 1)
            y0, y1 = max(0, iy - half_w), min(grid_size, iy + half_w + 1)
            cls = _class_from_actor(act)
            semantic[y0:y1, x0:x1] = class_id_lut.get(cls, 1)
            instance[y0:y1, x0:x1] = int(aid)

        np.savez_compressed(
            bev_path,
            bev=semantic.astype(np.uint8),
            semantic=semantic,
            instance=instance,
            class_id_map=class_id_map,
            resolution=np.array([resolution, resolution], dtype=np.float32),
            grid_extent=np.array([grid_extent, grid_extent], dtype=np.float32),
        )


    # 每辆车的相机标定缓存：vehicle_id -> { cam_name: (lidar_to_cam(4x4), intrinsic(3x3)) }
    camera_calib_by_vehicle = {}

    def create_sensor_callback(vehicle_id, vehicle_name, sensor_type, lidar_to_ego_matrix=None):
        sensor_counter_key = f"{vehicle_name}_{sensor_type}"
        unified_counter_key = vehicle_name

        def callback(data):
            if not data_collection_started[0]:
                return
            try:
                if sensor_counter_key not in sensor_frame_counters:
                    sensor_frame_counters[sensor_counter_key] = 0
                sensor_frame_counters[sensor_counter_key] += 1
                sensor_frame_id = sensor_frame_counters[sensor_counter_key]
                if unified_counter_key not in frame_counters:
                    frame_counters[unified_counter_key] = 0
                current_unified = frame_counters.get(unified_counter_key, 0)
                if sensor_frame_id > current_unified:
                    frame_counters[unified_counter_key] = sensor_frame_id
                frame_id = sensor_frame_id

                if sensor_frame_id % 50 == 0:
                    print(f"  [DEBUG] {vehicle_name} {sensor_type} 已收集 {sensor_frame_id} 帧")

                if vehicle_id not in vehicle_to_name:
                    return
                vehicle, _ = vehicle_to_name[vehicle_id]
                if not vehicle or not vehicle.is_alive:
                    return

                vehicle_transform = vehicle.get_transform()
                vehicle_velocity = vehicle.get_velocity()
                vehicle_location = vehicle_transform.location
                vehicle_rotation = vehicle_transform.rotation
                if sensor_type == 'lidar':
                    try:
                        points = np.frombuffer(data.raw_data, dtype=np.dtype('f4'))
                        points = np.reshape(points, (int(points.shape[0] / 4), 4))
                        points = points[:, :3]
                        if frame_id % 50 == 0:
                            print(f"  [DEBUG] {vehicle_name} LiDAR已采集第 {frame_id} 帧 ({len(points)} 点)")

                        # === DeepAccident: 同步写入 lidar01/*.npz 和 calib/*.pkl（基础版） ===
                        agent_name = da_agent_map.get(vehicle_name, vehicle_name)
                        da_agent_root = os.path.join(deepacc_root, scenario_type, agent_name)
                        da_lidar_dir = os.path.join(da_agent_root, "lidar01", file_prefix)
                        da_calib_dir = os.path.join(da_agent_root, "calib", file_prefix)
                        os.makedirs(da_lidar_dir, exist_ok=True)
                        os.makedirs(da_calib_dir, exist_ok=True)

                        frame_stem = f"frame_{frame_id:06d}"
                        # 1) LiDAR 点云：.npz，键名 'points'
                        da_lidar_path = os.path.join(da_lidar_dir, frame_stem + ".npz")
                        np.savez_compressed(da_lidar_path, points=points.astype(np.float32))

                        # 2) 标定矩阵：lidar_to_ego & ego_to_world 以及各相机的外参/内参
                        ego_to_world = _transform_to_matrix(vehicle_transform)
                        # 若未传入 lidar_to_ego_matrix，则退化为单位矩阵
                        if lidar_to_ego_matrix is None:
                            lidar_to_ego_used = np.eye(4, dtype=np.float32)
                        else:
                            lidar_to_ego_used = lidar_to_ego_matrix
                        calib_dict = {
                            "lidar_to_ego": lidar_to_ego_used,
                            "ego_to_world": ego_to_world,
                        }
                        # 若已有该车的相机标定，则一并写入（键名与 DeepAccident carla_converter.py 一致）
                        cam_dict = camera_calib_by_vehicle.get(vehicle_id, {})
                        for cam_name, (lidar_to_cam, intrinsic) in cam_dict.items():
                            calib_dict["lidar_to_" + cam_name] = lidar_to_cam
                            calib_dict["intrinsic_" + cam_name] = intrinsic
                        da_calib_path = os.path.join(da_calib_dir, frame_stem + ".pkl")
                        import pickle as _pkl
                        with open(da_calib_path, "wb") as _f:
                            _pkl.dump(calib_dict, _f)

                        # 3) BEV_instance_camera：写入 bev/semantic/instance 等键
                        da_bev_dir = os.path.join(da_agent_root, "BEV_instance_camera", file_prefix)
                        os.makedirs(da_bev_dir, exist_ok=True)
                        bev_path = os.path.join(da_bev_dir, frame_stem + ".npz")
                        _write_bev_ground_truth(bev_path, vehicle_transform, vehicle_to_name.items())

                        # 4) label：自动标注（类别、3D框、速度、ID、点数、可见性）
                        da_label_dir = os.path.join(da_agent_root, "label", file_prefix)
                        os.makedirs(da_label_dir, exist_ok=True)
                        label_path = os.path.join(da_label_dir, frame_stem + ".txt")
                        with open(label_path, "w", encoding="utf-8") as lf:
                            yaw_rad = math.radians(vehicle_rotation.yaw)
                            cos_y, sin_y = math.cos(yaw_rad), math.sin(yaw_rad)
                            vwx, vwy = vehicle_velocity.x, vehicle_velocity.y
                            v_forward = vwx * cos_y + vwy * sin_y
                            v_side = -vwx * sin_y + vwy * cos_y
                            lf.write(f"{v_forward:.4f} {v_side:.4f}\n")

                            for vid, (v_other, n_other) in vehicle_to_name.items():
                                if vid == vehicle_id or not v_other or not v_other.is_alive or str(n_other).startswith("infrastructure"):
                                    continue
                                bb = v_other.bounding_box
                                t_other = v_other.get_transform()
                                loc_bb_world = t_other.transform(bb.location)
                                dx = loc_bb_world.x - vehicle_location.x
                                dy = loc_bb_world.y - vehicle_location.y
                                dz = loc_bb_world.z - vehicle_location.z
                                x_ego = dx * cos_y + dy * sin_y
                                y_ego = -dx * sin_y + dy * cos_y
                                z_ego = dz
                                l = 2.0 * bb.extent.x
                                w = 2.0 * bb.extent.y
                                h = 2.0 * bb.extent.z
                                yaw_other = math.radians(v_other.get_transform().rotation.yaw)
                                yaw_rel = yaw_other - yaw_rad
                                v_ov = v_other.get_velocity()
                                vx_ego = v_ov.x * cos_y + v_ov.y * sin_y
                                vy_ego = -v_ov.x * sin_y + v_ov.y * cos_y
                                cls_label = _class_from_actor(v_other)

                                # 粗略统计点数：将点云转换到目标框局部坐标后计数
                                rel_pts = points[:, :3] - np.array([x_ego, y_ego, z_ego], dtype=np.float32)
                                cyaw, syaw = math.cos(-yaw_rel), math.sin(-yaw_rel)
                                local_x = rel_pts[:, 0] * cyaw - rel_pts[:, 1] * syaw
                                local_y = rel_pts[:, 0] * syaw + rel_pts[:, 1] * cyaw
                                local_z = rel_pts[:, 2]
                                inside = (
                                    (np.abs(local_x) <= (l / 2.0)) &
                                    (np.abs(local_y) <= (w / 2.0)) &
                                    (np.abs(local_z) <= (h / 2.0))
                                )
                                num_pts = int(np.sum(inside))
                                visible_flag = bool((x_ego > 0.0) and (num_pts > 0))

                                lf.write(
                                    f"{cls_label} {x_ego:.4f} {y_ego:.4f} {z_ego:.4f} "
                                    f"{l:.4f} {w:.4f} {h:.4f} {yaw_rel:.4f} "
                                    f"{vx_ego:.4f} {vy_ego:.4f} {int(v_other.id)} {num_pts:d} {visible_flag}\n"
                                )

                    except Exception as lidar_error:
                        print(f"  [ERROR] {vehicle_name} LiDAR处理失败 (frame {frame_id}): {lidar_error}")

                # 更新总帧数（用于 meta.json）
                meta_info["total_frames"] = max(meta_info["total_frames"], frame_id)

                # 碰撞检测（回调内）：仅当尚未记录时，检查 4 辆车两两距离（阈值 6m，与后台线程一致）
                _check_collision_once(meta_info, vehicle_to_name, frame_counters, frame_id)

                # 自动停止采集：满足任一标准即停止后续写入
                if meta_info.get("collection_stopped_reason") is not None:
                    pass
                elif meta_info["total_frames"] >= MAX_TOTAL_FRAMES:
                    data_collection_started[0] = False
                    meta_info["collection_stopped_reason"] = "max_frames"
                    meta_info["collection_stopped_at_frame"] = meta_info["total_frames"]
                    print(f"  [INFO] 采集自动停止: 已达最大帧数 {MAX_TOTAL_FRAMES} (total_frames={meta_info['total_frames']})")
                elif meta_info.get("collision_occurred") and meta_info["total_frames"] >= (meta_info.get("collision_frame_id") or 0) + STOP_AFTER_COLLISION_FRAMES:
                    data_collection_started[0] = False
                    meta_info["collection_stopped_reason"] = "collision_post"
                    meta_info["collection_stopped_at_frame"] = meta_info["total_frames"]
                    print(f"  [INFO] 采集自动停止: 碰撞后已多采 {STOP_AFTER_COLLISION_FRAMES} 帧 (collision_frame_id={meta_info.get('collision_frame_id')}, total_frames={meta_info['total_frames']})")
            except Exception as e:
                print(f"  [WARNING] 传感器数据保存失败 ({vehicle_name}, {sensor_type}): {e}")

        return callback

    for i, vehicle in enumerate(vehicles):
        if not vehicle or not vehicle.is_alive:
            continue
        vehicle_name = vehicle_names[i] if i < len(vehicle_names) else f"vehicle_{i}"

        # === LiDAR（先挂载，用于后续相机标定） ===
        lidar_bp = blueprint_library.find('sensor.lidar.ray_cast')
        lidar_bp.set_attribute('channels', '64')
        lidar_bp.set_attribute('points_per_second', '100000')
        lidar_bp.set_attribute('rotation_frequency', '10')
        lidar_bp.set_attribute('range', '100')
        lidar_bp.set_attribute('upper_fov', '15')
        lidar_bp.set_attribute('lower_fov', '-25')
        lidar_bp.set_attribute('sensor_tick', '0.033')
        lidar_transform = carla.Transform(carla.Location(x=0, z=2.5), carla.Rotation(pitch=0, yaw=0, roll=0))
        lidar = world.spawn_actor(lidar_bp, lidar_transform, attach_to=vehicle)
        lidar_to_ego_matrix = _transform_to_matrix(lidar_transform)
        lidar.listen(create_sensor_callback(vehicle.id, vehicle_name, 'lidar', lidar_to_ego_matrix=lidar_to_ego_matrix))
        sensors.append(lidar)
        print(f"  [OK] {vehicle_name} 已挂载 LiDAR（同步写入 DeepAccident 风格的 lidar01 + calib）")

        # === DeepAccident 多相机：仅用于写 Camera_* 目录与标定（不写入 srtp CSV） ===
        agent_name = da_agent_map.get(vehicle_name, vehicle_name)
        da_agent_root = os.path.join(deepacc_root, scenario_type, agent_name)

        # 6 个视角的相机相对 ego 的 transform
        cam_setups = {
            "Camera_Front": carla.Transform(carla.Location(x=2.5, z=0.7),
                                            carla.Rotation(pitch=0.0, yaw=0.0, roll=0.0)),
            "Camera_FrontLeft": carla.Transform(carla.Location(x=2.5, z=0.7),
                                                carla.Rotation(pitch=0.0, yaw=-45.0, roll=0.0)),
            "Camera_FrontRight": carla.Transform(carla.Location(x=2.5, z=0.7),
                                                 carla.Rotation(pitch=0.0, yaw=45.0, roll=0.0)),
            "Camera_Back": carla.Transform(carla.Location(x=-2.0, z=0.7),
                                           carla.Rotation(pitch=0.0, yaw=180.0, roll=0.0)),
            "Camera_BackLeft": carla.Transform(carla.Location(x=-2.0, z=0.7),
                                               carla.Rotation(pitch=0.0, yaw=135.0, roll=0.0)),
            "Camera_BackRight": carla.Transform(carla.Location(x=-2.0, z=0.7),
                                                carla.Rotation(pitch=0.0, yaw=-135.0, roll=0.0)),
        }

        # 为该车准备相机标定缓存
        cam_calib_this_vehicle = {}
        img_w = 1920
        img_h = 1080
        fov_deg = 110.0
        K = _camera_intrinsic(img_w, img_h, fov_deg)

        # 为每个 DeepAccident 相机挂载传感器，并仅写入 DeepAccident 的 Camera_* 目录
        for cam_name, cam_tf in cam_setups.items():
            cam_bp = blueprint_library.find('sensor.camera.rgb')
            cam_bp.set_attribute('image_size_x', str(img_w))
            cam_bp.set_attribute('image_size_y', str(img_h))
            cam_bp.set_attribute('fov', str(fov_deg))
            cam_bp.set_attribute('sensor_tick', '0.033')

            cam_actor = world.spawn_actor(cam_bp, cam_tf, attach_to=vehicle)

            # 计算该相机相对于 ego 的变换与 lidar_to_camera 矩阵
            cam_to_ego = _transform_to_matrix(cam_tf)
            # lidar_to_camera = cam_to_ego^{-1} @ lidar_to_ego
            cam_to_ego_inv = np.linalg.inv(cam_to_ego)
            lidar_to_cam = cam_to_ego_inv @ lidar_to_ego_matrix
            cam_calib_this_vehicle[cam_name] = (lidar_to_cam, K)

            # DeepAccident 相机图像输出目录
            da_cam_dir = os.path.join(da_agent_root, cam_name, file_prefix)
            os.makedirs(da_cam_dir, exist_ok=True)

            def _make_da_cam_callback(v_id, v_name, c_name, out_dir):
                def _cb_cam(data):
                    # 独立计数器（不影响 srtp 原有 CSV）
                    key = f"{v_name}_{c_name}"
                    cnt = sensor_frame_counters.get(key, 0) + 1
                    sensor_frame_counters[key] = cnt
                    frame_stem = f"frame_{cnt:06d}"
                    try:
                        arr = np.frombuffer(data.raw_data, dtype=np.dtype("uint8"))
                        arr = np.reshape(arr, (data.height, data.width, 4))
                        arr = arr[:, :, :3][:, :, ::-1]  # BGRA -> RGB
                        img = Image.fromarray(arr, 'RGB')
                        out_path = os.path.join(out_dir, frame_stem + ".jpg")
                        img.save(out_path, format="JPEG")
                    except Exception as _e:
                        print(f"  [WARNING] 写入 DeepAccident 相机图像失败 ({v_name}, {c_name}): {_e}")
                return _cb_cam

            cam_actor.listen(_make_da_cam_callback(vehicle.id, vehicle_name, cam_name, da_cam_dir))
            sensors.append(cam_actor)
            print(f"  [OK] {vehicle_name} 已挂载 DeepAccident 相机 {cam_name} -> {da_cam_dir}/frame_*.jpg")

        camera_calib_by_vehicle[vehicle.id] = cam_calib_this_vehicle

        # === DeepAccident BEV_instance_camera ===
        da_bev_dir = os.path.join(da_agent_root, "BEV_instance_camera", file_prefix)
        os.makedirs(da_bev_dir, exist_ok=True)
        # 在 LiDAR 回调中按帧写入 .npz

    # === 路侧 infrastructure 采集 ===
    try:
        if len(vehicles) > 0 and vehicles[0] is not None and vehicles[0].is_alive:
            base_tf = vehicles[0].get_transform()
            infra_tf = carla.Transform(
                carla.Location(x=base_tf.location.x + 8.0, y=base_tf.location.y + 8.0, z=3.0),
                carla.Rotation(pitch=0.0, yaw=base_tf.rotation.yaw - 45.0, roll=0.0),
            )
            infra_bp = blueprint_library.find('vehicle.audi.a2')
            if infra_bp.has_attribute('color'):
                infra_bp.set_attribute('color', '255,255,255')
            infra_actor = world.try_spawn_actor(infra_bp, infra_tf)
            if infra_actor is not None and infra_actor.is_alive:
                sensors.append(infra_actor)
                infra_actor.set_simulate_physics(False)
                infra_vehicle_name = "infrastructure_stationary"
                da_agent_map[infra_vehicle_name] = "infrastructure"
                vehicle_to_name[infra_actor.id] = (infra_actor, infra_vehicle_name)

                lidar_bp = blueprint_library.find('sensor.lidar.ray_cast')
                lidar_bp.set_attribute('channels', '64')
                lidar_bp.set_attribute('points_per_second', '100000')
                lidar_bp.set_attribute('rotation_frequency', '10')
                lidar_bp.set_attribute('range', '100')
                lidar_bp.set_attribute('upper_fov', '15')
                lidar_bp.set_attribute('lower_fov', '-25')
                lidar_bp.set_attribute('sensor_tick', '0.033')
                lidar_tf = carla.Transform(carla.Location(x=0, z=4.5), carla.Rotation(pitch=-10, yaw=0, roll=0))
                infra_lidar = world.spawn_actor(lidar_bp, lidar_tf, attach_to=infra_actor)
                sensors.append(infra_lidar)
                infra_lidar_to_ego = _transform_to_matrix(lidar_tf)
                infra_lidar.listen(create_sensor_callback(infra_actor.id, infra_vehicle_name, 'lidar', lidar_to_ego_matrix=infra_lidar_to_ego))

                cam_setups = {
                    "Camera_Front": carla.Transform(carla.Location(x=0.0, z=4.0), carla.Rotation(pitch=-10.0, yaw=0.0, roll=0.0)),
                    "Camera_FrontLeft": carla.Transform(carla.Location(x=0.0, z=4.0), carla.Rotation(pitch=-10.0, yaw=-45.0, roll=0.0)),
                    "Camera_FrontRight": carla.Transform(carla.Location(x=0.0, z=4.0), carla.Rotation(pitch=-10.0, yaw=45.0, roll=0.0)),
                    "Camera_Back": carla.Transform(carla.Location(x=0.0, z=4.0), carla.Rotation(pitch=-10.0, yaw=180.0, roll=0.0)),
                    "Camera_BackLeft": carla.Transform(carla.Location(x=0.0, z=4.0), carla.Rotation(pitch=-10.0, yaw=135.0, roll=0.0)),
                    "Camera_BackRight": carla.Transform(carla.Location(x=0.0, z=4.0), carla.Rotation(pitch=-10.0, yaw=-135.0, roll=0.0)),
                }
                infra_cam_calib = {}
                K = _camera_intrinsic(1920, 1080, 110.0)
                infra_agent_root = os.path.join(deepacc_root, scenario_type, "infrastructure")
                for cam_name, cam_tf in cam_setups.items():
                    cam_bp = blueprint_library.find('sensor.camera.rgb')
                    cam_bp.set_attribute('image_size_x', '1920')
                    cam_bp.set_attribute('image_size_y', '1080')
                    cam_bp.set_attribute('fov', '110')
                    cam_bp.set_attribute('sensor_tick', '0.033')
                    cam_actor = world.spawn_actor(cam_bp, cam_tf, attach_to=infra_actor)
                    sensors.append(cam_actor)
                    cam_to_ego = _transform_to_matrix(cam_tf)
                    cam_to_ego_inv = np.linalg.inv(cam_to_ego)
                    lidar_to_cam = cam_to_ego_inv @ infra_lidar_to_ego
                    infra_cam_calib[cam_name] = (lidar_to_cam, K)
                    da_cam_dir = os.path.join(infra_agent_root, cam_name, file_prefix)
                    os.makedirs(da_cam_dir, exist_ok=True)

                    def _make_da_cam_callback(v_name, c_name, out_dir):
                        def _cb_cam(data):
                            key = f"{v_name}_{c_name}"
                            cnt = sensor_frame_counters.get(key, 0) + 1
                            sensor_frame_counters[key] = cnt
                            frame_stem = f"frame_{cnt:06d}"
                            try:
                                arr = np.frombuffer(data.raw_data, dtype=np.dtype("uint8"))
                                arr = np.reshape(arr, (data.height, data.width, 4))
                                arr = arr[:, :, :3][:, :, ::-1]
                                Image.fromarray(arr, 'RGB').save(os.path.join(out_dir, frame_stem + ".jpg"), format="JPEG")
                            except Exception as _e:
                                print(f"  [WARNING] 写入 DeepAccident 相机图像失败 ({v_name}, {c_name}): {_e}")
                        return _cb_cam

                    cam_actor.listen(_make_da_cam_callback(infra_vehicle_name, cam_name, da_cam_dir))
                camera_calib_by_vehicle[infra_actor.id] = infra_cam_calib
                os.makedirs(os.path.join(infra_agent_root, "BEV_instance_camera", file_prefix), exist_ok=True)
                print("  [OK] infrastructure 路侧传感器已挂载")
    except Exception as _infra_e:
        print(f"  [WARNING] infrastructure 采集挂载失败: {_infra_e}")

    global _sensor_meta_info
    _sensor_meta_info = meta_info
    print(f"  [INFO] DeepAccident 数据写入根目录: {os.path.abspath(deepacc_root)}")
    return sensors, data_collection_started


def finalize_sensor_meta():
    """保留兼容接口：当前不再写 sensor_data 下的 meta.json。"""
    return


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f"错误 / Error: {e}")
        import traceback
        traceback.print_exc()
