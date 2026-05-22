# -*- coding: utf-8 -*-
"""数据采集 Agent：生成 DeepAccident 目录所需的传感器落盘代码。"""

from .agent_base import BaseAgent
from typing import Dict, Any, Optional


class SensorDataCollectionAgent(BaseAgent):
    """生成 DeepAccident 采集代码的 Agent。"""

    def __init__(self):
        instructions = """你负责生成 CARLA 场景的数据采集代码。
        不要生成 sensor_data 文件夹及其任何文件，只输出 DeepAccident 所需目录。"""
        super().__init__("Sensor Data Collection Agent", instructions)

    def generate_data_collection_code(self, scene_data: Optional[Dict[str, Any]] = None) -> str:
        """生成数据采集代码（传感器挂载 + 按帧写入 DeepAccident 数据）。

        Args:
            scene_data: 可选场景信息。

        Returns:
            生成的 setup_vehicle_sensors 等 Python 代码字符串。
        """
        scene_desc = ""
        if scene_data and isinstance(scene_data.get("description"), dict):
            scene_desc = scene_data["description"].get("text", "") or ""
        elif scene_data and isinstance(scene_data.get("description"), str):
            scene_desc = scene_data["description"]

        code = '''_sensor_meta_info = None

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

    # 采集数据按运行时工作目录的相对路径写入（默认 ./dataset）
    # 在本项目的批量运行脚本中，cwd 默认是项目根，因此会落到 <项目根>/dataset
    deepacc_root = os.path.abspath(os.path.join(os.getcwd(), "dataset"))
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
        "scene_description": ''' + repr(scene_desc) + ''',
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
                            lf.write(f"{v_forward:.4f} {v_side:.4f}\\n")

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
                                    f"{vx_ego:.4f} {vy_ego:.4f} {int(v_other.id)} {num_pts:d} {visible_flag}\\n"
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
'''
        return code


# 创建默认实例
default_sensor_data_collection_agent = SensorDataCollectionAgent()
