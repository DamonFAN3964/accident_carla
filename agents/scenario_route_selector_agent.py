from .agent_base import BaseAgent
import os
import xml.etree.ElementTree as ET
import random
from typing import Optional, Tuple, Dict, List
from termcolor import colored


class ScenarioRouteSelectorAgent(BaseAgent):
    """车辆对抗行为场景路径选择器代理，负责根据用户需求选择碰撞场景路径并生成车辆对抗代码"""
    
    def __init__(self):
        instructions = """你是一个专门负责场景路径选择的助手。
你需要根据用户输入的碰撞场景需求，自动识别碰撞类型并选择对应的路径对。"""
        super().__init__("Scenario Route Selector Agent", instructions)
        self.scenario_data_dir = "scenario_data/route_new_map"
        # 默认静默启动扫描日志，避免 main.py 启动时刷屏；
        # 需要排查时可设置环境变量 SRTP_VERBOSE_SCENARIO_SCAN=1
        self.verbose_scan = os.getenv("SRTP_VERBOSE_SCENARIO_SCAN", "0") == "1"
        self.available_scenarios = self._scan_available_scenarios()

    def _scan_available_scenarios(self) -> Dict[str, Dict[str, List[str]]]:
        """扫描可用的场景路径"""
        scenarios = {}
        
        if not os.path.exists(self.scenario_data_dir):
            print(f"[WARNING] 场景数据目录不存在: {self.scenario_data_dir}")
            return scenarios
            
        # 扫描所有 scenario_xx_routes 目录
        for item in sorted(os.listdir(self.scenario_data_dir)):
            if not (item.startswith("scenario_") and item.endswith("_routes")):
                continue
            scenario_dir = os.path.join(self.scenario_data_dir, item)
            if not os.path.isdir(scenario_dir):
                continue
            scenario_id = item.replace("_routes", "")
            scenarios[scenario_id] = {}

            for collision_item in os.listdir(scenario_dir):
                type_dir = os.path.join(scenario_dir, collision_item)
                if os.path.isdir(type_dir):
                    xml_files = [f for f in os.listdir(type_dir) if f.endswith('.xml')]
                    if xml_files:
                        scenarios[scenario_id][collision_item] = sorted(xml_files)
                        if self.verbose_scan:
                            print(f"[INFO] {scenario_id} 发现 {collision_item}: {len(xml_files)} 个路径文件")
        
        return scenarios

    def _map_name_to_scenario_id(self, map_name: str) -> str:
        """TownXX -> scenario_XX（不存在时回退到 scenario_01）。"""
        town_to_scenario = {
            "Town01": "scenario_01",
            "Town02": "scenario_02",
            "Town03": "scenario_03",
            "Town04": "scenario_04",
            "Town05": "scenario_05",
        }
        candidate = town_to_scenario.get(map_name, "scenario_01")
        return candidate if candidate in self.available_scenarios else "scenario_01"

    def _map_prompt_to_town(self, user_prompt: str) -> str:
        """将输入 prompt 映射到前五张地图（Town01~Town05）。

        统一规则：五种碰撞类型都使用同一套映射逻辑，不做类型特判。
        """
        text = (user_prompt or "").lower()

        keyword_to_town = [
            # Town04: 高速/快速路语义
            (("高速", "高架", "快速路", "highway", "expressway", "freeway"), "Town04"),
            # Town03: 典型路口/主城区语义
            (("路口", "十字路口", "主干道", "intersection", "downtown", "city center"), "Town03"),
            # Town05: 居住区/混合道路语义
            (("居民区", "商圈", "学校", "医院", "suburb", "mixed", "roadside"), "Town05"),
            # Town02: 小镇/支路语义
            (("小镇", "次干道", "支路", "town road", "local road"), "Town02"),
            # Town01: 常规城市道路语义
            (("城市道路", "普通道路", "urban road", "city road"), "Town01"),
        ]
        for keywords, town in keyword_to_town:
            if any(k in text for k in keywords):
                return town

        # 无法匹配时兜底到前五范围内的 Town03（不固定首图）
        return "Town03"
    
    def classify_collision_type(self, user_prompt: str) -> str:
        """识别碰撞类型（支持中英文）
        
        Args:
            user_prompt (str): 用户输入的场景描述
            
        Returns:
            str: 碰撞类型
        """
        text = (user_prompt or "").lower()

        # 1) 明确类型优先（避免被 intersection 等场景词误导）
        head_on_keywords = ["迎面", "对撞", "正面碰撞", "head-on", "head on", "frontal collision", "opposite direction"]
        lane_change_keywords = [
            "变道", "剐蹭", "刮擦", "并线", "lane change", "changes lane",
            "side-swipe", "sideswipe", "side swipe", "adjacent lane"
        ]
        rear_end_keywords = ["追尾", "追撞", "后撞", "rear-end", "rear end", "fails to stop in time", "stops suddenly"]

        if any(kw in text for kw in head_on_keywords):
            return "straight_straight_head_on_collision"
        if any(kw in text for kw in lane_change_keywords):
            return "straight_straight_lane_change_scrape"
        if any(kw in text for kw in rear_end_keywords):
            return "straight_straight_same_dir_rear_end"

        # 2) 转弯相关兜底
        both_turn_keywords = [
            "两车转弯", "两辆车转弯", "都转弯", "都在转弯", "转弯相撞", "两车都转", "双方转弯",
            "both turn", "both turning", "both vehicles turn", "two vehicles turn", "both cars turn",
            "turn turn", "both making turns", "turning collision"
        ]
        if any(kw in text for kw in both_turn_keywords):
            return "turn_turn"

        turn_keywords = ["转弯", "转向", "拐弯", "turn", "turning", "curve", "corner"]
        straight_keywords = ["直道", "直线", "直行", "straight", "go straight", "straight road", "drives straight"]
        has_turn = any(kw in text for kw in turn_keywords)
        has_straight = any(kw in text for kw in straight_keywords)

        if has_turn and has_straight:
            return "straight_turn"
        if has_turn:
            return "straight_turn"

        # 默认返回迎面相撞
        return "straight_straight_head_on_collision"

    def _extract_prompt_features(self, user_prompt: str) -> Dict[str, str]:
        """从 prompt 提取可用于路线选择的关键要素。"""
        text = (user_prompt or "").lower()
        features = {
            "location": "urban_road",
            "lane_context": "normal",
            "turn_direction": "any",
        }

        # non-signalized 必须先判定，避免被 signalized 子串误匹配
        if "non-signalized intersection" in text or "无信号灯路口" in text or "无信号路口" in text:
            features["location"] = "non_signalized_intersection"
        elif "signalized intersection" in text or "有信号灯路口" in text or "红绿灯路口" in text:
            features["location"] = "signalized_intersection"
        elif "intersection" in text or "路口" in text:
            features["location"] = "intersection"
        elif "crosswalk" in text or "人行横道" in text:
            features["location"] = "crosswalk"
        elif "roadside" in text or "路边" in text:
            features["location"] = "roadside"
        elif "urban road" in text or "城市道路" in text:
            features["location"] = "urban_road"

        if "adjacent lane" in text or "相邻车道" in text:
            features["lane_context"] = "adjacent_lane"

        if "turns left" in text or "左转" in text:
            features["turn_direction"] = "left"
        elif "turns right" in text or "右转" in text:
            features["turn_direction"] = "right"

        return features

    def _preferred_route_indices(self, collision_type: str, pair_count: int, features: Dict[str, str]) -> List[int]:
        """根据要素生成优先路由索引集合（超出范围会自动裁剪）。"""
        if pair_count <= 0:
            return []

        # 通过“场景槽位”将 prompt 要素映射到路由下标区间
        location_order = [
            "urban_road",
            "intersection",
            "signalized_intersection",
            "non_signalized_intersection",
            "crosswalk",
            "roadside",
        ]
        slot = location_order.index(features["location"]) if features["location"] in location_order else 0
        base = int((slot / max(1, len(location_order))) * pair_count)
        width = max(1, pair_count // len(location_order))

        candidates = list(range(base, min(pair_count, base + width)))
        if not candidates:
            candidates = list(range(pair_count))

        # 细分语义：相邻车道优先偶数/奇数切片；左右转按奇偶切分
        if features.get("lane_context") == "adjacent_lane":
            adj = [i for i in candidates if i % 2 == 1]
            if adj:
                candidates = adj
        if collision_type in ("straight_turn", "turn_turn"):
            if features.get("turn_direction") == "left":
                left = [i for i in candidates if i % 2 == 0]
                if left:
                    candidates = left
            elif features.get("turn_direction") == "right":
                right = [i for i in candidates if i % 2 == 1]
                if right:
                    candidates = right

        return candidates

    def extract_prompt_features(self, user_prompt: str) -> Dict[str, str]:
        """对外暴露的 prompt 要素提取接口。"""
        return self._extract_prompt_features(user_prompt)

    def recommend_scene_and_map(self, user_prompt: str) -> Dict[str, str]:
        """根据 prompt 的碰撞类型与场景要素推荐 scene_type 和 Town。"""
        collision_type = self.classify_collision_type(user_prompt)
        features = self._extract_prompt_features(user_prompt)

        # 默认场景环境
        scene_type = "urban"
        map_name = "Town03"

        # 高速同向/对向冲突更适配 Town04
        if collision_type in ("straight_straight_head_on_collision", "straight_straight_same_dir_rear_end"):
            scene_type = "highway"
            map_name = "Town04"

        # 路口冲突：优先 Town03/Town05（路网和路口更丰富）
        if features["location"] in ("intersection", "signalized_intersection"):
            scene_type = "urban"
            map_name = "Town03"
        elif features["location"] == "non_signalized_intersection":
            scene_type = "urban"
            map_name = "Town05"
        elif features["location"] == "crosswalk":
            scene_type = "urban"
            map_name = "Town01"
        elif features["location"] == "roadside":
            scene_type = "urban"
            map_name = "Town05"

        # 变道剐蹭通常在城市场景更自然，覆盖高速默认
        if collision_type == "straight_straight_lane_change_scrape" and features["location"] == "urban_road":
            scene_type = "urban"
            map_name = "Town05"

        # 五种碰撞类型统一：按输入语句映射地图，并严格限制在前五张地图（Town01~Town05）
        mapped_town = self._map_prompt_to_town(user_prompt)
        allowed = {"Town01", "Town02", "Town03", "Town04", "Town05"}
        map_name = mapped_town if mapped_town in allowed else "Town03"

        return {
            "collision_type": collision_type,
            "scene_type": scene_type,
            "map_name": map_name,
            "location": features["location"],
            "lane_context": features["lane_context"],
            "turn_direction": features["turn_direction"],
        }

    def select_route_pair(self, user_prompt: str, scenario_id: str = "scenario_01",
                          route_pair_index: Optional[int] = None,
                          ego_route_file: Optional[str] = None,
                          other_route_file: Optional[str] = None) -> Optional[Tuple[str, str, str]]:
        """选择路径对
        
        Args:
            user_prompt (str): 用户输入的场景需求
            scenario_id (str): 场景ID，默认为"scenario_01"
            route_pair_index (Optional[int]): 指定路径对索引（从0开始），如果为None则随机选择
            ego_route_file (Optional[str]): 指定自车路径文件名（如 "route_00_00.xml"），如果指定则优先使用
            other_route_file (Optional[str]): 指定另一辆车路径文件名（如 "route_00_01.xml"），如果指定则优先使用
            
        Returns:
            Tuple[str, str, str]: (碰撞类型, 自车路径文件, 另一辆车路径文件) 或 None
        """
        print(f"\n{colored('=== 场景路径选择 ===', color='cyan', attrs=['bold'])}")
        print(f"用户需求: {user_prompt}")
        
        # 检查场景是否存在
        if scenario_id not in self.available_scenarios:
            print(f"[ERROR] 场景 {scenario_id} 不存在")
            return None
        
        # 识别碰撞类型
        collision_type = self.classify_collision_type(user_prompt)
        print(f"识别的碰撞类型: {collision_type}")
        prompt_features = self._extract_prompt_features(user_prompt)
        print(f"提取的场景要素: {prompt_features}")
        
        # 检查碰撞类型是否存在
        if collision_type not in self.available_scenarios[scenario_id]:
            print(f"[ERROR] 碰撞类型 {collision_type} 不存在")
            return None
        
        # 获取该类型的所有路径文件
        route_files = self.available_scenarios[scenario_id][collision_type]
        if not route_files:
            print(f"[ERROR] 碰撞类型 {collision_type} 没有可用的路径文件")
            return None
        
        # 按对分组路径文件（_00和_01配对）
        route_pairs = self._group_route_pairs(route_files)
        if not route_pairs:
            print(f"[ERROR] 没有找到有效的路径对")
            return None
        
        # 选择路径对
        selected_pair = None
        
        # 方式1: 如果指定了具体的路径文件名，优先使用
        if ego_route_file and other_route_file:
            # 验证文件是否存在
            if ego_route_file in route_files and other_route_file in route_files:
                # 检查是否是一个有效的配对
                for pair in route_pairs:
                    if pair[0] == ego_route_file and pair[1] == other_route_file:
                        selected_pair = pair
                        print(f"[INFO] 使用指定的路径对: {ego_route_file} + {other_route_file}")
                        break
                if not selected_pair:
                    print(f"[WARNING] 指定的路径文件不是有效的配对，将使用指定的文件名")
                    selected_pair = (ego_route_file, other_route_file)
            else:
                print(f"[WARNING] 指定的路径文件不存在，将使用索引或随机选择")
        
        # 方式2: 如果指定了路径对索引
        if not selected_pair and route_pair_index is not None:
            if 0 <= route_pair_index < len(route_pairs):
                selected_pair = route_pairs[route_pair_index]
                print(f"[INFO] 使用指定索引 {route_pair_index} 的路径对")
            else:
                print(f"[WARNING] 路径对索引 {route_pair_index} 超出范围 (0-{len(route_pairs)-1})，将随机选择")
        
        # 方式3: 未指定索引时，在当前路由库中随机选择一对（默认）
        if not selected_pair and route_pair_index is None:
            selected_pair = random.choice(route_pairs)
            print(f"[INFO] 在 {scenario_id}/{collision_type} 下随机选择路径对")
        # 方式4: 兜底随机（理论上不会进入）
        if not selected_pair:
            selected_pair = random.choice(route_pairs)
            print(f"[INFO] 随机选择路径对（兜底）")
        
        ego_route, other_route = selected_pair
        
        print(f"[OK] 选择的路径对:")
        print(f"  自车路径: {ego_route}")
        print(f"  另一辆车路径: {other_route}")
        print(f"  可用路径对总数: {len(route_pairs)}")
        
        return collision_type, ego_route, other_route
    
    def _group_route_pairs(self, route_files: List[str]) -> List[Tuple[str, str]]:
        """将路径文件按对分组
        
        Args:
            route_files (List[str]): 路径文件列表
            
        Returns:
            List[Tuple[str, str]]: 路径对列表
        """
        pairs = []
        
        # 按文件名前缀分组
        route_groups = {}
        for file in route_files:
            # 提取文件名前缀（如route_00）
            parts = file.split('_')
            if len(parts) >= 3:
                prefix = '_'.join(parts[:2])  # route_00
                if prefix not in route_groups:
                    route_groups[prefix] = []
                route_groups[prefix].append(file)
        
        # 为每个前缀创建配对
        for prefix, files in route_groups.items():
            if len(files) >= 2:
                # 查找_00和_01文件
                file_00 = None
                file_01 = None
                
                for file in files:
                    if file.endswith('_00.xml'):
                        file_00 = file
                    elif file.endswith('_01.xml'):
                        file_01 = file
                
                if file_00 and file_01:
                    pairs.append((file_00, file_01))
        
        return pairs
    
    def parse_route_xml(self, xml_path: str) -> Optional[Dict]:
        """解析路径XML文件
        
        Args:
            xml_path (str): XML文件路径
            
        Returns:
            Dict: 路径信息字典
        """
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            
            route_info = {
                'file_path': xml_path,
                'town': root.find('.//route').get('town', 'Town01') if root.find('.//route') is not None else 'Town01',
                'waypoints': [],
                'weather': {}
            }
            
            # 解析天气信息
            weather_elem = root.find('.//weather')
            if weather_elem is not None:
                route_info['weather'] = weather_elem.attrib
            
            # 解析路径点
            for wp in root.findall('.//waypoint'):
                waypoint = {
                    'x': float(wp.get('x', 0)),
                    'y': float(wp.get('y', 0)),
                    'z': float(wp.get('z', 0)),
                    'yaw': float(wp.get('yaw', 0)),
                    'pitch': float(wp.get('pitch', 0)),
                    'roll': float(wp.get('roll', 0))
                }
                route_info['waypoints'].append(waypoint)
            
            return route_info
                
        except Exception as e:
            print(f"[ERROR] 解析XML文件失败: {e}")
            return None
    
    def get_route_info(self, scenario_id: str, collision_type: str, route_file: str) -> Optional[Dict]:
        """获取路径文件的详细信息
        
        Args:
            scenario_id (str): 场景ID
            collision_type (str): 碰撞类型
            route_file (str): 路径文件名
            
        Returns:
            Dict: 路径信息字典
        """
        route_path = os.path.join(
            self.scenario_data_dir, 
            f"{scenario_id}_routes", 
            collision_type, 
            route_file
        )
        
        return self.parse_route_xml(route_path)
    
    def display_available_scenarios(self):
        """显示可用的场景信息"""
        print(f"\n{colored('=== 可用场景信息 ===', color='cyan', attrs=['bold'])}")
        
        for scenario_id, collision_types in self.available_scenarios.items():
            print(f"\n场景: {scenario_id}")
            for collision_type, route_files in collision_types.items():
                pairs = self._group_route_pairs(route_files)
                print(f"  {collision_type}: {len(pairs)} 个路径对 ({len(route_files)} 个文件)")
    
    def generate_route_code(self, user_prompt: str,
                           route_pair_index: Optional[int] = None,
                           ego_route_file: Optional[str] = None,
                           other_route_file: Optional[str] = None) -> str:
        """根据用户输入生成路径代码

        Args:
            user_prompt (str): 用户输入的场景需求
            route_pair_index (Optional[int]): 指定路径对索引（从0开始），如果为None则随机选择
            ego_route_file (Optional[str]): 指定自车路径文件名（如 "route_00_00.xml"）
            other_route_file (Optional[str]): 指定另一辆车路径文件名（如 "route_00_01.xml"）
        Returns:
            str: 生成的Python代码
        """
        # 由 prompt 推荐 map，再映射到对应 scenario_xx_routes
        map_info = self.recommend_scene_and_map(user_prompt)
        scenario_id = self._map_name_to_scenario_id(map_info.get("map_name", "Town01"))
        print(f"[INFO] 路径库选择: map={map_info.get('map_name')} -> {scenario_id}")

        # 选择路径对
        route_result = self.select_route_pair(
            user_prompt,
            scenario_id=scenario_id,
            route_pair_index=route_pair_index,
            ego_route_file=ego_route_file,
            other_route_file=other_route_file
        )
        
        if not route_result:
            print(f"[ERROR] 无法选择路径")
            return ""
        
        collision_type, ego_route, other_route = route_result
        
        # 构建完整路径
        collision_dir = os.path.join(
            self.scenario_data_dir, 
            f"{scenario_id}_routes",
            collision_type
        )
        
        ego_xml_path = os.path.join(collision_dir, ego_route)
        other_xml_path = os.path.join(collision_dir, other_route)
        
        # 解析XML文件
        ego_route_info = self.parse_route_xml(ego_xml_path)
        other_route_info = self.parse_route_xml(other_xml_path)
        
        if not ego_route_info or not other_route_info:
            print(f"[ERROR] 无法解析路径文件")
            return ""
        
        # 生成代码
        code = self._generate_vehicle_route_code(
            ego_route_info, other_route_info, collision_type
        )

        print(f"[OK] 路径代码生成完成")
        
        return code
    
    def _generate_vehicle_route_code(self, ego_route: Dict, other_route: Dict, collision_type: str) -> str:
        """生成车辆路径代码

        Args:
            ego_route (Dict): 自车路径信息
            other_route (Dict): 另一辆车路径信息
            collision_type (str): 碰撞类型
        Returns:
            str: 生成的Python代码
        """
        # 生成自车路径点列表
        ego_waypoints_str = "[\n"
        for wp in ego_route['waypoints']:
            ego_waypoints_str += f"        carla.Location(x={wp['x']:.2f}, y={wp['y']:.2f}, z={wp['z']:.2f}),\n"
        ego_waypoints_str += "    ]"
        
        # 生成另一辆车路径点列表
        other_waypoints_str = "[\n"
        for wp in other_route['waypoints']:
            other_waypoints_str += f"        carla.Location(x={wp['x']:.2f}, y={wp['y']:.2f}, z={wp['z']:.2f}),\n"
        other_waypoints_str += "    ]"
        
        # 计算两条路径的总长度
        import math
        
        def calculate_path_length(waypoints):
            """计算路径总长度"""
            total_length = 0.0
            for i in range(len(waypoints) - 1):
                dx = waypoints[i+1]['x'] - waypoints[i]['x']
                dy = waypoints[i+1]['y'] - waypoints[i]['y']
                dz = waypoints[i+1]['z'] - waypoints[i]['z']
                total_length += math.sqrt(dx**2 + dy**2 + dz**2)
            return total_length
        
        ego_path_length = calculate_path_length(ego_route['waypoints'])
        other_path_length = calculate_path_length(other_route['waypoints'])
        
        # 设定基准速度（m/s）
        base_speed = 15.0
        
        # 根据路径长度比例计算速度，使两车到达终点的时间相同
        # 时间 = 距离 / 速度，要让时间相同：L1/v1 = L2/v2 => v1/v2 = L1/L2
        if ego_path_length > other_path_length:
            ego_speed = base_speed
            other_speed = base_speed * (other_path_length / ego_path_length)
        else:
            other_speed = base_speed
            ego_speed = base_speed * (ego_path_length / other_path_length)
        
        # 计算预计到达时间
        ego_time = ego_path_length / ego_speed
        other_time = other_path_length / other_speed
        
        print(f"[路径分析]")
        print(f"  自车路径长度: {ego_path_length:.2f} m，速度: {ego_speed:.2f} m/s ({ego_speed * 3.6:.1f} km/h)")
        print(f"  另一辆车路径长度: {other_path_length:.2f} m，速度: {other_speed:.2f} m/s ({other_speed * 3.6:.1f} km/h)")
        print(f"  预计运动时间: {ego_time:.2f} 秒")
        
        # 碰撞类型中文名称映射
        collision_names = {
            "straight_straight_head_on_collision": "直道-直道-迎面相撞",
            "straight_straight_lane_change_scrape": "直道-直道-变道剐蹭",
            "straight_straight_same_dir_rear_end": "直道-直道-追尾",
            "straight_turn": "直道-转弯",
            "turn_turn": "转弯-转弯"
        }
        collision_name_cn = collision_names.get(collision_type, collision_type)

        # 已不再使用在线风险覆盖，路径跟随不插入风险制动检查
        risk_check_block = ""

        code = f'''def setup_vehicles_and_routes(world, client=None):
    """设置车辆和路径
    碰撞类型: {collision_name_cn} ({collision_type})
    车辆将按照指定路径点精确行驶（非自动驾驶模式）
    
    场景包含四辆车:
    - 前两辆车（红色和蓝色）: 按照文本输入解析沿着路径行驶
    - 后两辆车（绿色和黄色）: 分别在前两辆车出发点的后7米出发，按照前两辆车的路径行驶
    
    路径分析:
    - 自车路径长度: {ego_path_length:.2f} m，速度: {ego_speed:.2f} m/s ({ego_speed * 3.6:.1f} km/h)
    - 另一辆车路径长度: {other_path_length:.2f} m，速度: {other_speed:.2f} m/s ({other_speed * 3.6:.1f} km/h)
    - 预计同步到达时间: {ego_time:.2f} 秒
    
    速度已根据路径长度自动调整，确保前两车同时到达终点以产生碰撞。
    后两辆车使用相同的路径和速度，保持在前两辆车后7米的位置。
    """
    collision_type = {repr(collision_type)}
    import carla
    import time
    import threading
    import math

    actors = []
    blueprint_library = world.get_blueprint_library()
    
    # 获取地图
    carla_map = world.get_map()
    
    # 自车路径点
    ego_waypoints = {ego_waypoints_str}
    
    # 另一辆车路径点
    other_waypoints = {other_waypoints_str}
    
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
            print(f"[INFO] 使用车辆蓝图: {{preferred}}")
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
        ego_yaw = {ego_route['waypoints'][0]['yaw']:.2f}
    
    # 尝试在路径点生成自车
    ego_vehicle = None
    ego_spawn_transform = carla.Transform(
        ego_waypoints[0],
        carla.Rotation(yaw=ego_yaw)
    )
    
    print(f"[INFO] 尝试在位置生成自车: ({{ego_spawn_transform.location.x:.2f}}, {{ego_spawn_transform.location.y:.2f}}, {{ego_spawn_transform.location.z:.2f}}), 朝向: {{ego_yaw:.2f}}°")
    
    # 尝试多次生成，调整Z坐标
    for z_offset in [0.0, 0.5, 1.0, 2.0]:
        ego_spawn_transform.location.z = ego_waypoints[0].z + z_offset
        ego_vehicle = world.try_spawn_actor(ego_bp, ego_spawn_transform)
        if ego_vehicle:
            print(f"[OK] 自车（红色）已生成，位置: ({{ego_spawn_transform.location.x:.2f}}, {{ego_spawn_transform.location.y:.2f}}, {{ego_spawn_transform.location.z:.2f}})")
            break
        else:
            if z_offset < 2.0:
                print(f"[INFO] Z坐标 {{ego_waypoints[0].z + z_offset:.2f}} 生成失败，尝试调整...")
    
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
                    print(f"[OK] 自车在调整后的位置生成成功: ({{ego_spawn_transform.location.x:.2f}}, {{ego_spawn_transform.location.y:.2f}}, {{ego_spawn_transform.location.z:.2f}})")
        except Exception as e:
            print(f"[ERROR] 使用地图查找生成点失败: {{e}}")
    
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
        other_yaw = {other_route['waypoints'][0]['yaw']:.2f}
    
    # 尝试在路径点生成另一辆车
    other_vehicle = None
    other_spawn_transform = carla.Transform(
        other_waypoints[0],
        carla.Rotation(yaw=other_yaw)
    )
    
    print(f"[INFO] 尝试在位置生成另一辆车: ({{other_spawn_transform.location.x:.2f}}, {{other_spawn_transform.location.y:.2f}}, {{other_spawn_transform.location.z:.2f}}), 朝向: {{other_yaw:.2f}}°")
    
    # 尝试多次生成，调整Z坐标
    for z_offset in [0.0, 0.5, 1.0, 2.0]:
        other_spawn_transform.location.z = other_waypoints[0].z + z_offset
        other_vehicle = world.try_spawn_actor(other_bp, other_spawn_transform)
        if other_vehicle:
            print(f"[OK] 另一辆车（蓝色）已生成，位置: ({{other_spawn_transform.location.x:.2f}}, {{other_spawn_transform.location.y:.2f}}, {{other_spawn_transform.location.z:.2f}})")
            break
        else:
            if z_offset < 2.0:
                print(f"[INFO] Z坐标 {{other_waypoints[0].z + z_offset:.2f}} 生成失败，尝试调整...")
    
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
                    print(f"[OK] 另一辆车在调整后的位置生成成功: ({{other_spawn_transform.location.x:.2f}}, {{other_spawn_transform.location.y:.2f}}, {{other_spawn_transform.location.z:.2f}})")
        except Exception as e:
            print(f"[ERROR] 使用地图查找生成点失败: {{e}}")
    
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
                    print(f"[OK] 自车跟随车辆（绿色）已生成，位置: ({{ego_follower_spawn_transform.location.x:.2f}}, {{ego_follower_spawn_transform.location.y:.2f}}, {{ego_follower_spawn_transform.location.z:.2f}})")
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
                    print(f"[WARNING] 自车跟随车辆生成失败: {{e}}")
            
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
                    print(f"[OK] 另一辆车跟随车辆（黄色）已生成，位置: ({{other_follower_spawn_transform.location.x:.2f}}, {{other_follower_spawn_transform.location.y:.2f}}, {{other_follower_spawn_transform.location.z:.2f}})")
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
                    print(f"[WARNING] 另一辆车跟随车辆生成失败: {{e}}")
            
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
            print(f"  [路径跟随] 开始跟随路径，共 {{len(self.waypoints)}} 个路径点")
            
            while self.is_running and self.current_waypoint_index < len(self.waypoints):
                if not self.vehicle or not self.vehicle.is_alive:
                    break
                {risk_check_block}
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
                        print(f"  [路径跟随] 到达路径点 {{self.current_waypoint_index}}/{{len(self.waypoints)}}")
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
        ego_follower = VehiclePathFollower(ego_vehicle, ego_wp, target_speed={ego_speed:.2f}, vehicle_index=0)
        path_followers_info.append(('自车', ego_follower, {ego_speed:.2f}))
    
    if other_vehicle and other_wp:
        other_follower = VehiclePathFollower(other_vehicle, other_wp, target_speed={other_speed:.2f}, vehicle_index=1)
        path_followers_info.append(('另一辆车', other_follower, {other_speed:.2f}))
    
    if ego_follower_vehicle and ego_waypoints:
        ego_follower_follower = VehiclePathFollower(ego_follower_vehicle, ego_waypoints, target_speed={ego_speed:.2f}, vehicle_index=2)
        path_followers_info.append(('自车跟随车辆', ego_follower_follower, {ego_speed:.2f}))
    
    if other_follower_vehicle and other_waypoints:
        other_follower_follower = VehiclePathFollower(other_follower_vehicle, other_waypoints, target_speed={other_speed:.2f}, vehicle_index=3)
        path_followers_info.append(('另一辆车跟随车辆', other_follower_follower, {other_speed:.2f}))
    
    print(f"[INFO] 路径跟随控制器已准备，等待所有车辆生成完成后再启动...")
    
    time.sleep(1)
    
    print(f"\\n[场景信息]")
    print(f"  碰撞类型: {collision_name_cn}")
    print(f"  控制模式: 路径跟随控制（非自动驾驶）")
    print(f"  自车路径点数: {{len(ego_waypoints)}}")
    print(f"  另一辆车路径点数: {{len(other_waypoints)}}")
    print(f"  已生成车辆数: {{len(actors)}} (前两辆车 + 后两辆跟随车辆)")
    print(f"  自车速度: {ego_speed:.2f} m/s ({ego_speed * 3.6:.1f} km/h)")
    print(f"  另一辆车速度: {other_speed:.2f} m/s ({other_speed * 3.6:.1f} km/h)")
    print(f"  预计同步到达时间: {ego_time:.2f} 秒")
    print(f"  后两辆车分别在前两辆车出发点的后7米出发，按照相同路径行驶")
    
    # 保存主要4辆车列表（用于Traffic Manager设置碰撞忽略）
    main_vehicles = [ego_vehicle, other_vehicle, ego_follower_vehicle, other_follower_vehicle]
    main_vehicles = [v for v in main_vehicles if v is not None and v.is_alive]
    print(f"  [INFO] 主要车辆列表已保存，共 {{len(main_vehicles)}} 辆车（将在Traffic Manager中设置碰撞忽略）")
    
    # 为4辆车添加传感器（RGB相机和LiDAR）
    # --scene 模式下不会注入 setup_vehicle_sensors，此处需兼容跳过
    sensors = []
    data_collection_flag = None
    if 'setup_vehicle_sensors' in globals():
        print(f"\\n  [INFO] 开始为4辆车添加传感器...")
        sensors, data_collection_flag = setup_vehicle_sensors(world, blueprint_library, main_vehicles, collision_type)
        actors.extend(sensors)
        print(f"  [OK] 传感器设置完成，共添加 {{len(sensors)}} 个传感器")
        print(f"  [INFO] 传感器已安装，但数据收集尚未启动（等待所有车辆启动）")
    else:
        print(f"\\n  [SKIP] 未注入传感器采集代码（scene-only 模式）")
    
    # 注意：path_followers 不是 CARLA actors，不需要添加到 actors 列表
    # 它们会在程序结束时自动停止（daemon线程）
    
    # 返回actors和主要车辆列表（用于Traffic Manager）
    # actors 只包含真正的 CARLA actors（车辆对象）
    main_vehicles_list = [ego_vehicle, other_vehicle, ego_follower_vehicle, other_follower_vehicle]
    main_vehicles_list = [v for v in main_vehicles_list if v is not None and v.is_alive]
    
    # 如果提供了client，立即生成外围车辆（与4辆车同时生成）
    if client and len(main_vehicles_list) >= 4:
        print("\\n[INFO] 开始同时生成外围交通流车辆...")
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
                    print(f"  [INFO] 已识别碰撞区域，将在碰撞区域周围{{collision_zone_distance}}米内排除外围车辆")
            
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
                    print(f"  [进度] 已生成 {{len(traffic_vehicles)}}/{{num_vehicles}} 辆外围车辆（车辆生成中...）")
            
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
                    print(f"  [进度] 已启动 {{i + 1}}/{{len(traffic_vehicles)}} 辆外围车辆的运动")
            
            if traffic_vehicles:
                actors.extend(traffic_vehicles)
                print(f"[OK] 外围车辆已与主要4辆车同时生成，共 {{len(traffic_vehicles)}} 辆")
        except Exception as e:
            print(f"[WARNING] 同时生成外围车辆失败: {{e}}")
            import traceback
            traceback.print_exc()
    
    # 所有车辆生成完成后，统一启动路径跟随（确保所有车辆同时开始运动）
    print(f"\\n[INFO] 所有车辆已生成完成，正在统一启动运动...")
    for name, follower, speed in path_followers_info:
        thread = threading.Thread(target=follower.follow_path, daemon=True)
        thread.start()
        speed_kmh = speed * 3.6
        print(f"[OK] {{name}} 路径跟随已启动（目标速度: {{speed:.2f}} m/s = {{speed_kmh:.1f}} km/h）")
    
    print(f"[OK] 所有车辆已启动，场景开始运行")
    
    # 所有车辆启动后，启用数据收集（从此时开始记录数据）
    if data_collection_flag is not None:
        print(f"\\n[INFO] 启用传感器数据收集（从此时开始记录数据）...")
        data_collection_flag[0] = True
        print(f"[OK] 传感器数据收集已启用，开始记录数据")
    
    return actors, main_vehicles_list
'''
        
        return code
    
    def generate_traffic_manager_code(self) -> str:
        """生成Traffic Manager设置代码
        
        Returns:
            str: 生成的Python代码
        """
        code = '''def setup_traffic_manager(world, client, main_vehicles):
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
'''
        return code
    

# 创建默认实例
default_scenario_route_selector_agent = ScenarioRouteSelectorAgent()
