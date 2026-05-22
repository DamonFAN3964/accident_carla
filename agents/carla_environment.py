from .agent_base import BaseAgent


class CarlaEnvironmentAgent(BaseAgent):
    """CARLA环境代理，负责车辆对抗行为场景的环境配置（天气、光照、地图）支持中英文"""
    
    def __init__(self):
        instructions = """你是一个专门配置CARLA车辆对抗行为场景仿真环境的助手。
你需要根据碰撞场景需求设置天气、光照、地图等环境参数。
支持中英文输入。"""
        super().__init__("CARLA Environment Agent", instructions)
    
    def generate_environment_code(self, scene_data: dict) -> str:
        """根据场景数据生成环境设置代码（支持中英文）
        
        Args:
            scene_data (dict): 场景数据
            
        Returns:
            str: 生成的Python代码
        """
        weather_type = self._resolve_weather_type(scene_data)
        light_type = scene_data['light']['type']
        scene_type = scene_data['scenes']['type']
        map_name = scene_data.get('scenes', {}).get('map_name')
        weather_name_cn, weather_name_en = self._weather_display_name(weather_type)
        
        # 生成天气设置代码
        weather_code = self._generate_weather_code(weather_type, light_type)
        
        # 生成地图选择代码
        map_code = self._generate_map_code(scene_type, map_name)
        
        # 组合代码
        full_code = f'''def setup_environment(world, client):
    """设置CARLA环境
    天气: {weather_name_cn} ({weather_name_en})
    光照: {scene_data['light']['name_cn']} ({scene_data['light']['name_en']})
    场景: {scene_data['scenes']['name_cn']} ({scene_data['scenes']['name_en']})
    """
    import carla
    
{map_code}
    
{weather_code}
    
    print("[OK] 环境设置完成")
    return world
'''
        
        return full_code

    def _resolve_weather_type(self, scene_data: dict) -> str:
        """统一并增强天气识别：优先结构化字段，其次从描述文本提取关键词。"""
        weather = scene_data.get('weather', {}) if isinstance(scene_data, dict) else {}
        raw_type = weather.get('type')
        normalized = self._normalize_weather_type(raw_type)
        if normalized is not None:
            return normalized

        # 兼容 name_cn / name_en 以及 description.text
        text_candidates = [
            weather.get('name_cn', ''),
            weather.get('name_en', ''),
            ((scene_data.get('description') or {}).get('text', '') if isinstance(scene_data, dict) else ''),
            ((scene_data.get('description') or {}).get('causes', '') if isinstance(scene_data, dict) else ''),
        ]
        combined_text = ' '.join([str(x) for x in text_candidates if x]).lower()
        inferred = self._infer_weather_from_text(combined_text)
        return inferred if inferred is not None else 'sunny'

    def _normalize_weather_type(self, weather_type):
        """将输入天气类型归一化为 sunny/rainy/snowy/foggy。"""
        if weather_type in (1, '1'):
            return 'sunny'
        if weather_type in (2, '2'):
            return 'rainy'
        if weather_type in (3, '3'):
            return 'snowy'
        if weather_type in (4, '4'):
            return 'foggy'
        if not isinstance(weather_type, str):
            return None

        text = weather_type.strip().lower()
        alias_map = {
            'sunny': ['sunny', 'clear', 'fine', 'sun', '晴', '晴天', '晴朗', '无雨', '干燥'],
            'rainy': ['rain', 'rainy', 'storm', 'shower', 'drizzle', '下雨', '雨天', '暴雨', '小雨', '雷雨', '阴雨'],
            'snowy': ['snow', 'snowy', 'blizzard', 'sleet', '下雪', '雪天', '暴雪', '雨夹雪', '冰雪'],
            'foggy': ['fog', 'foggy', 'mist', 'haze', 'smog', '大雾', '雾天', '有雾', '雾霾', '薄雾'],
        }
        for canonical, keywords in alias_map.items():
            if text == canonical:
                return canonical
            if any(k in text for k in keywords):
                return canonical
        return None

    def _infer_weather_from_text(self, text: str):
        """从自由文本中推断天气类型。按优先级避免多关键词冲突。"""
        if not text:
            return None
        priority_keywords = [
            ('snowy', ['snow', 'snowy', 'blizzard', 'sleet', '下雪', '雪天', '暴雪', '雨夹雪', '冰雪']),
            ('rainy', ['rain', 'rainy', 'storm', 'shower', 'drizzle', '下雨', '雨天', '暴雨', '小雨', '雷雨', '阴雨']),
            ('foggy', ['fog', 'foggy', 'mist', 'haze', 'smog', '大雾', '雾天', '有雾', '雾霾', '薄雾']),
            ('sunny', ['sunny', 'clear', 'fine', 'sun', '晴', '晴天', '晴朗', '无雨', '干燥']),
        ]
        for weather_type, keywords in priority_keywords:
            if any(k in text for k in keywords):
                return weather_type
        return None

    def _weather_display_name(self, weather_type: str):
        """返回天气中英文字段，避免展示与实际参数不一致。"""
        name_map = {
            'sunny': ('晴天', 'Sunny'),
            'rainy': ('雨天', 'Rainy'),
            'snowy': ('雪天', 'Snowy'),
            'foggy': ('雾天', 'Foggy'),
        }
        return name_map.get(weather_type, ('晴天', 'Sunny'))
    
    def _generate_weather_code(self, weather_type: str, light_type: str) -> str:
        """生成天气设置代码（支持中英文）"""
        
        # 天气参数映射（支持字符串和数字类型）
        weather_params = {
            'sunny': {
                'cloudiness': 10.0,
                'precipitation': 0.0,
                'precipitation_deposits': 0.0,
                'wind_intensity': 10.0,
                'fog_density': 0.0,
                'wetness': 0.0
            },
            1: {  # 数字类型支持
                'cloudiness': 10.0,
                'precipitation': 0.0,
                'precipitation_deposits': 0.0,
                'wind_intensity': 10.0,
                'fog_density': 0.0,
                'wetness': 0.0
            },
            'rainy': {
                'cloudiness': 80.0,
                'precipitation': 80.0,
                'precipitation_deposits': 80.0,
                'wind_intensity': 50.0,
                'fog_density': 0.0,
                'wetness': 80.0
            },
            'snowy': {
                'cloudiness': 100.0,
                'precipitation': 60.0,
                'precipitation_deposits': 60.0,
                'wind_intensity': 30.0,
                'fog_density': 0.0,
                'wetness': 50.0
            },
            'foggy': {
                'cloudiness': 60.0,
                'precipitation': 0.0,
                'precipitation_deposits': 0.0,
                'wind_intensity': 10.0,
                'fog_density': 50.0,
                'wetness': 0.0
            }
        }
        
        params = weather_params.get(weather_type, weather_params['sunny'])
        
        # 光照参数（支持字符串和数字类型）
        if light_type == 'day' or light_type == 1:
            sun_altitude = 70.0
        else:
            sun_altitude = -30.0
        
        code = f'''    # 设置天气: {weather_type}, 光照: {light_type}
    weather = carla.WeatherParameters(
        cloudiness={params['cloudiness']},
        precipitation={params['precipitation']},
        precipitation_deposits={params['precipitation_deposits']},
        wind_intensity={params['wind_intensity']},
        sun_altitude_angle={sun_altitude},
        fog_density={params['fog_density']},
        wetness={params['wetness']}
    )
    world.set_weather(weather)'''
        
        return code
    
    def _generate_map_code(self, scene_type: str, map_name_override: str = None) -> str:
        """生成地图选择代码（支持中英文）"""
        
        # 场景类型到CARLA地图的映射
        scene_to_map = {
            'highway': 'Town04',  # 高速公路
            'tunnel': 'Town03',   # 隧道
            'mountain': 'Town05', # 山区（暂不使用 Town06/7/8）
            'urban': 'Town01',    # 城市
            'rural': 'Town05'     # 乡村（暂不使用 Town06/7/8）
        }
        
        map_name = map_name_override if map_name_override else scene_to_map.get(scene_type, 'Town01')
        
        code = f'''    # 加载地图: {scene_type} -> {map_name}
    current_map = world.get_map().name
    if '{map_name}' not in current_map:
        print(f"正在加载地图: {map_name}...")
        world = client.load_world('{map_name}')
        import time
        time.sleep(3)'''
        
        return code


# 创建默认实例
default_environment_agent = CarlaEnvironmentAgent()
