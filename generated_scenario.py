#!/usr/bin/env python3
"""
自动生成的 CARLA 场景脚本
Generated CARLA Scenario Script


场景 #text_input
- 描述: 路口车辆转弯时，行人横穿马路，车辆避让不及撞上行人
- 天气: 晴天
- 光照: 黄昏
- 场景: 城市
- 道路: 路口/转弯
- 事故: 是


Scene #text_input
- Description: a turning vehicle at an intersection hits a crossing pedestrian
- Weather: Clear
- Light: Dusk
- Scene: Urban
- Road: Intersection/Turning
- Accident: Yes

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


def spawn_ghost_pedestrian(world, main_vehicles, actors):
    """生成鬼探头行人并启动横穿动作 / Spawn a sudden-jaywalking pedestrian."""
    if not main_vehicles:
        print("[WARNING] 无主要车辆，跳过行人生成 / No main vehicles, skip pedestrian")
        return None

    try:
        crossing_hint = globals().get("_pedestrian_crossing_hint")
        if crossing_hint is not None:
            # 路口固定横穿：更稳定复现“转弯撞行人”
            hint_wp = world.get_map().get_waypoint(
                crossing_hint,
                project_to_road=True,
                lane_type=carla.LaneType.Driving,
            )
            base = hint_wp.transform.location if hint_wp else crossing_hint
            if hint_wp:
                # 使用车道右向向量构造横穿方向，避免“沿路走”
                right_vec = hint_wp.transform.get_right_vector()
                cross_half_width = 6.0
                spawn_loc = carla.Location(
                    x=base.x + right_vec.x * cross_half_width,
                    y=base.y + right_vec.y * cross_half_width,
                    z=base.z + 0.5,
                )
                target_loc = carla.Location(
                    x=base.x - right_vec.x * cross_half_width,
                    y=base.y - right_vec.y * cross_half_width,
                    z=base.z + 0.5,
                )
            else:
                spawn_loc = carla.Location(x=base.x + 5.0, y=base.y, z=base.z + 0.5)
                target_loc = carla.Location(x=base.x - 5.0, y=base.y, z=base.z + 0.5)
        else:
            ref_vehicle = main_vehicles[0]
            ref_tf = ref_vehicle.get_transform()
            ref_loc = ref_tf.location
            fwd = ref_tf.get_forward_vector()
            right = ref_tf.get_right_vector()

            # 回退：在车辆前方右侧路边突然出现，横穿到左侧
            spawn_loc = carla.Location(
                x=ref_loc.x + fwd.x * 10.0 + right.x * 7.0,
                y=ref_loc.y + fwd.y * 10.0 + right.y * 7.0,
                z=ref_loc.z + 0.5,
            )
            target_loc = carla.Location(
                x=spawn_loc.x - right.x * 14.0,
                y=spawn_loc.y - right.y * 14.0,
                z=spawn_loc.z,
            )

        ped_blueprints = world.get_blueprint_library().filter("walker.pedestrian.*")
        if not ped_blueprints:
            print("[WARNING] 未找到行人蓝图 / No pedestrian blueprint found")
            return None

        ped_bp = ped_blueprints[0]
        if ped_bp.has_attribute("is_invincible"):
            ped_bp.set_attribute("is_invincible", "false")

        walker = world.try_spawn_actor(ped_bp, carla.Transform(spawn_loc, carla.Rotation()))
        if walker is None:
            print("[WARNING] 行人生成失败 / Failed to spawn pedestrian")
            return None

        actors.append(walker)
        print("[OK] 鬼探头行人已生成 / Ghost pedestrian spawned")

        def _walker_cross():
            speed = 2.4
            while walker.is_alive:
                loc = walker.get_location()
                dx = target_loc.x - loc.x
                dy = target_loc.y - loc.y
                dist = math.sqrt(dx * dx + dy * dy)
                if dist < 0.8:
                    walker.apply_control(carla.WalkerControl(speed=0.0, direction=carla.Vector3D(0, 0, 0)))
                    break
                walker.apply_control(
                    carla.WalkerControl(
                        speed=speed,
                        direction=carla.Vector3D(dx / max(dist, 1e-6), dy / max(dist, 1e-6), 0.0),
                    )
                )
                time.sleep(0.05)

        def _collision_watch():
            reported = False
            while walker.is_alive and not reported:
                wloc = walker.get_location()
                for veh in main_vehicles:
                    if veh is None or (hasattr(veh, "is_alive") and not veh.is_alive):
                        continue
                    vloc = veh.get_location()
                    d = math.sqrt((wloc.x - vloc.x) ** 2 + (wloc.y - vloc.y) ** 2)
                    if d < 1.8:
                        print("[ALERT] 检测到车辆-行人碰撞（鬼探头场景）")
                        reported = True
                        break
                time.sleep(0.05)

        import threading

        threading.Thread(target=_walker_cross, daemon=True).start()
        threading.Thread(target=_collision_watch, daemon=True).start()
        return walker
    except Exception as e:
        print(f"[WARNING] 生成鬼探头行人失败 / Failed to add ghost pedestrian: {e}")
        return None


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
    光照: 黄昏 (Dusk)
    场景: 城市 (Urban, Town03)
    """
    import carla
    
    # 加载地图: urban -> Town03
    current_map = world.get_map().name
    if 'Town03' not in current_map:
        print(f"正在加载地图: Town03...")
        world = client.load_world('Town03')
        import time
        time.sleep(3)
    
    # 设置天气: clear, 光照: dusk
    weather = carla.WeatherParameters(
        cloudiness=35.0,
        precipitation=0.0,
        precipitation_deposits=0.0,
        wind_intensity=8.0,
        sun_altitude_angle=8.0,
        fog_density=5.0,
        wetness=0.0
    )
    world.set_weather(weather)
    
    print("[OK] 环境设置完成")
    return world



# ========== 车辆和路径设置 / Vehicles and Routes Setup ==========

def setup_vehicles_and_routes(world, client=None):
    """设置车辆和路径
    碰撞类型: 路口转弯-行人碰撞 (intersection_turn_pedestrian_collision)
    车辆将按照指定路径点精确行驶（非自动驾驶模式）
    
    场景包含四辆车:
    - 前两辆车（红色和蓝色）: 按照文本输入解析沿着路径行驶
    - 后两辆车（绿色和黄色）: 分别在前两辆车出发点的后7米出发，按照前两辆车的路径行驶
    
    路径分析:
    - 自车路径长度: 82.52 m，速度: 15.00 m/s (54.0 km/h)
    - 另一辆车路径长度: 81.58 m，速度: 14.83 m/s (53.4 km/h)
    - 预计同步到达时间: 5.50 秒
    
    速度已根据路径长度自动调整，确保前两车同时到达终点以产生碰撞。
    后两辆车使用相同的路径和速度，保持在前两辆车后7米的位置。
    """
    collision_type = 'intersection_turn_pedestrian_collision'
    import carla
    import time
    import threading
    import math

    actors = []
    blueprint_library = world.get_blueprint_library()
    
    # 获取地图
    carla_map = world.get_map()
    
    # 路口锚点（Town03 常见路口区域），用于选择“驶入路口再转弯”的真实车道
    junction_hint = carla.Location(x=106.0, y=2.0, z=0.0)

    def align_waypoints_to_driving_lane(raw_waypoints, route_name):
        """将路径点吸附到最近可行驶车道中心，避免车辆生在车道外。"""
        aligned = []
        moved_count = 0
        for pt in raw_waypoints:
            wp = carla_map.get_waypoint(
                pt,
                project_to_road=True,
                lane_type=carla.LaneType.Driving,
            )
            if wp is None:
                aligned.append(carla.Location(x=pt.x, y=pt.y, z=pt.z))
                continue

            lane_loc = wp.transform.location
            aligned.append(carla.Location(x=lane_loc.x, y=lane_loc.y, z=lane_loc.z))
            if math.hypot(lane_loc.x - pt.x, lane_loc.y - pt.y) > 0.25:
                moved_count += 1

        if moved_count > 0:
            print(
                f"[INFO] {route_name} 路径已吸附到车道中心: "
                f"{moved_count}/{len(raw_waypoints)} 个点发生平移"
            )
        return aligned

    def build_same_side_parallel_waypoints(base_waypoints):
        """从基准路径生成同侧平行路径，优先使用同向相邻车道。"""
        parallel = []
        fallback_shift = 3.6
        for pt in base_waypoints:
            base_wp = carla_map.get_waypoint(
                pt,
                project_to_road=True,
                lane_type=carla.LaneType.Driving,
            )
            if base_wp is None:
                parallel.append(carla.Location(x=pt.x, y=pt.y - fallback_shift, z=pt.z))
                continue

            candidate = None
            left_wp = base_wp.get_left_lane()
            right_wp = base_wp.get_right_lane()

            # 同侧判定：lane_id 同号代表同向同侧车道
            if left_wp and left_wp.lane_type == carla.LaneType.Driving and (left_wp.lane_id * base_wp.lane_id > 0):
                candidate = left_wp
            elif right_wp and right_wp.lane_type == carla.LaneType.Driving and (right_wp.lane_id * base_wp.lane_id > 0):
                candidate = right_wp

            if candidate:
                loc = candidate.transform.location
                parallel.append(carla.Location(x=loc.x, y=loc.y, z=loc.z))
            else:
                # 没有同向相邻车道时，沿车道右向做小横移，再吸附到可行驶车道
                right_vec = base_wp.transform.get_right_vector()
                shifted = carla.Location(
                    x=base_wp.transform.location.x + right_vec.x * fallback_shift,
                    y=base_wp.transform.location.y + right_vec.y * fallback_shift,
                    z=base_wp.transform.location.z,
                )
                snapped = carla_map.get_waypoint(
                    shifted,
                    project_to_road=True,
                    lane_type=carla.LaneType.Driving,
                )
                if snapped:
                    loc = snapped.transform.location
                    parallel.append(carla.Location(x=loc.x, y=loc.y, z=loc.z))
                else:
                    parallel.append(carla.Location(x=shifted.x, y=shifted.y, z=shifted.z))
        return parallel

    def normalize_angle_deg(deg):
        while deg > 180.0:
            deg -= 360.0
        while deg < -180.0:
            deg += 360.0
        return deg

    def choose_turn_branch(current_wp, turn="left"):
        """在路口内分支中优先选择明显转弯分支（默认左转）。"""
        next_wps = current_wp.next(4.0)
        if not next_wps:
            return None
        base_yaw = current_wp.transform.rotation.yaw
        candidates = []
        for cand in next_wps:
            dyaw = normalize_angle_deg(cand.transform.rotation.yaw - base_yaw)
            candidates.append((dyaw, cand))

        # 显式按左右转挑选，避免分支误判导致右转变左转
        if turn == "right":
            right_turns = [(dyaw, cand) for dyaw, cand in candidates if dyaw < -8.0]
            if right_turns:
                # 选择“角度最负”的候选（最明显右转）
                return min(right_turns, key=lambda x: x[0])[1]
        else:
            left_turns = [(dyaw, cand) for dyaw, cand in candidates if dyaw > 8.0]
            if left_turns:
                return max(left_turns, key=lambda x: x[0])[1]

        # 回退：选与当前方向最接近的分支
        return min(candidates, key=lambda x: abs(x[0]))[1]

    def build_intersection_turn_route(turn="left"):
        """基于真实车道拓扑构造‘驶入路口->转弯->驶离’路径。"""
        junc_candidates = [
            wp for wp in carla_map.generate_waypoints(2.0)
            if wp.is_junction and wp.lane_type == carla.LaneType.Driving
        ]
        if not junc_candidates:
            return []

        jwp = min(
            junc_candidates,
            key=lambda wp: math.hypot(
                wp.transform.location.x - junction_hint.x,
                wp.transform.location.y - junction_hint.y,
            ),
        )

        # 取路口前 12m 作为出生点，保证“驶入路口方向”
        prev_chain = jwp.previous(12.0)
        if prev_chain:
            start_wp = prev_chain[0]
        else:
            prev_short = jwp.previous(6.0)
            start_wp = prev_short[0] if prev_short else jwp

        route_wps = [start_wp]

        # 进入路口前
        cur = start_wp
        for _ in range(4):
            nxts = cur.next(3.0)
            if not nxts:
                break
            # 选择最靠近目标路口中心的分支
            cur = min(
                nxts,
                key=lambda w: math.hypot(
                    w.transform.location.x - jwp.transform.location.x,
                    w.transform.location.y - jwp.transform.location.y,
                ),
            )
            route_wps.append(cur)
            if cur.is_junction:
                break

        # 路口内执行转弯（连续选择转弯分支，避免“只轻微偏转看起来像直行”）
        if route_wps:
            turn_seed = route_wps[-1]
            turn_wp = choose_turn_branch(turn_seed, turn=turn)
            if turn_wp is not None:
                route_wps.append(turn_wp)
                cur = turn_wp
                # 在路口内继续沿同方向分支推进几步，强化转弯轨迹
                for _ in range(3):
                    if not cur.is_junction:
                        break
                    nxt_turn = choose_turn_branch(cur, turn=turn)
                    if nxt_turn is None:
                        break
                    route_wps.append(nxt_turn)
                    cur = nxt_turn

        # 路口后继续行驶
        for _ in range(7):
            nxts = cur.next(4.0)
            if not nxts:
                break
            # 出路口后选最平滑方向
            cur_yaw = cur.transform.rotation.yaw
            cur = min(
                nxts,
                key=lambda w: abs(normalize_angle_deg(w.transform.rotation.yaw - cur_yaw)),
            )
            route_wps.append(cur)

        return [wp.transform.location for wp in route_wps]

    def map_to_opposite_direction_lane(route_waypoints):
        """将路径映射到对向车道，并保持几何形状尽量一致。"""
        opposite_route = []
        lateral_shift = 7.2  # 双向道路横向跨越量（约两个车道宽）
        for pt in route_waypoints:
            base_wp = carla_map.get_waypoint(
                pt,
                project_to_road=True,
                lane_type=carla.LaneType.Driving,
            )
            if base_wp is None:
                opposite_route.append(carla.Location(x=pt.x, y=pt.y, z=pt.z))
                continue

            # 先尝试直接找对向车道（lane_id 符号相反）
            candidate = None
            probe = base_wp.get_left_lane()
            hop = 0
            while probe and hop < 4:
                if probe.lane_type == carla.LaneType.Driving and (probe.lane_id * base_wp.lane_id < 0):
                    candidate = probe
                    break
                probe = probe.get_left_lane()
                hop += 1

            if candidate is None:
                probe = base_wp.get_right_lane()
                hop = 0
                while probe and hop < 4:
                    if probe.lane_type == carla.LaneType.Driving and (probe.lane_id * base_wp.lane_id < 0):
                        candidate = probe
                        break
                    probe = probe.get_right_lane()
                    hop += 1

            if candidate is None:
                # 若当前位置找不到明确对向车道，则做横移后再吸附
                right_vec = base_wp.transform.get_right_vector()
                shifted = carla.Location(
                    x=base_wp.transform.location.x + right_vec.x * lateral_shift,
                    y=base_wp.transform.location.y + right_vec.y * lateral_shift,
                    z=base_wp.transform.location.z,
                )
                snapped = carla_map.get_waypoint(
                    shifted,
                    project_to_road=True,
                    lane_type=carla.LaneType.Driving,
                )
                if snapped:
                    candidate = snapped

            if candidate:
                loc = candidate.transform.location
                opposite_route.append(carla.Location(x=loc.x, y=loc.y, z=loc.z))
            else:
                opposite_route.append(carla.Location(x=pt.x, y=pt.y, z=pt.z))

        return opposite_route

    def heading_delta_deg(route_points):
        if len(route_points) < 4:
            return 0.0
        h1 = math.degrees(math.atan2(route_points[1].y - route_points[0].y, route_points[1].x - route_points[0].x))
        h2 = math.degrees(math.atan2(route_points[-1].y - route_points[-2].y, route_points[-1].x - route_points[-2].x))
        return normalize_angle_deg(h2 - h1)

    ego_waypoints = build_intersection_turn_route(turn="right")
    if len(ego_waypoints) < 4:
        # 兜底：极端情况下仍有可运行路径
        ego_waypoints = [
            carla.Location(x=114.0, y=-2.0, z=0.0),
            carla.Location(x=110.5, y=-2.0, z=0.0),
            carla.Location(x=108.5, y=-1.2, z=0.0),
            carla.Location(x=106.8, y=1.0, z=0.0),
            carla.Location(x=105.8, y=4.0, z=0.0),
            carla.Location(x=105.2, y=8.0, z=0.0),
        ]

    # 若拓扑分支依然不明显右转，则强制使用明确右转兜底路径
    if abs(heading_delta_deg(ego_waypoints)) < 25.0:
        print("[WARNING] 右转轨迹不明显，使用强制右转兜底路径")
        ego_waypoints = [
            carla.Location(x=114.0, y=-2.0, z=0.0),
            carla.Location(x=110.5, y=-2.0, z=0.0),
            carla.Location(x=108.8, y=-1.2, z=0.0),
            carla.Location(x=107.2, y=-0.2, z=0.0),
            carla.Location(x=105.6, y=1.6, z=0.0),
            carla.Location(x=104.8, y=4.0, z=0.0),
            carla.Location(x=104.3, y=7.5, z=0.0),
        ]

    ego_waypoints = align_waypoints_to_driving_lane(ego_waypoints, "自车(路口右转)")
    other_waypoints = build_same_side_parallel_waypoints(ego_waypoints)
    other_waypoints = align_waypoints_to_driving_lane(other_waypoints, "另一辆车(同侧平行)")

    # 路口人车冲突点（供行人横穿逻辑使用）
    globals()["_pedestrian_crossing_hint"] = ego_waypoints[min(3, len(ego_waypoints) - 1)]
    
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
        ego_yaw = -179.99
    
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
    
    # 仅生成红车：关闭蓝车、绿车、黄车
    other_vehicle = None
    ego_follower_vehicle = None
    other_follower_vehicle = None
    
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
        other_follower = VehiclePathFollower(other_vehicle, other_wp, target_speed=14.83, vehicle_index=1)
        path_followers_info.append(('另一辆车', other_follower, 14.83))
    
    if ego_follower_vehicle and ego_waypoints:
        ego_follower_follower = VehiclePathFollower(ego_follower_vehicle, ego_waypoints, target_speed=15.00, vehicle_index=2)
        path_followers_info.append(('自车跟随车辆', ego_follower_follower, 15.00))
    
    if other_follower_vehicle and other_waypoints:
        other_follower_follower = VehiclePathFollower(other_follower_vehicle, other_waypoints, target_speed=14.83, vehicle_index=3)
        path_followers_info.append(('另一辆车跟随车辆', other_follower_follower, 14.83))
    
    print(f"[INFO] 路径跟随控制器已准备，等待所有车辆生成完成后再启动...")
    
    time.sleep(1)
    
    print(f"\n[场景信息]")
    print(f"  碰撞类型: 直道-直道-变道剐蹭")
    print(f"  控制模式: 路径跟随控制（非自动驾驶）")
    print(f"  自车路径点数: {len(ego_waypoints)}")
    print(f"  已生成车辆数: {len(actors)} (仅红车)")
    print(f"  自车速度: 15.00 m/s (54.0 km/h)")
    
    # 保存主要4辆车列表（用于Traffic Manager设置碰撞忽略）
    main_vehicles = [ego_vehicle]
    main_vehicles = [v for v in main_vehicles if v is not None and v.is_alive]
    print(f"  [INFO] 主要车辆列表已保存，共 {len(main_vehicles)} 辆车（将在Traffic Manager中设置碰撞忽略）")
    
    # 注意：path_followers 不是 CARLA actors，不需要添加到 actors 列表
    # 它们会在程序结束时自动停止（daemon线程）
    
    # 返回actors和主要车辆列表（用于Traffic Manager）
    # actors 只包含真正的 CARLA actors（车辆对象）
    main_vehicles_list = [ego_vehicle]
    main_vehicles_list = [v for v in main_vehicles_list if v is not None and v.is_alive]
    
    # 如果提供了client，立即生成外围车辆（与4辆车同时生成）
    if client and len(main_vehicles_list) >= 1:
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

    # 增加行人鬼探头：四车+交通流基础上增加横穿行人
    spawn_ghost_pedestrian(world, main_vehicles_list, actors)
    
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


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f"错误 / Error: {e}")
        import traceback
        traceback.print_exc()
