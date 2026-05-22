import json
import traceback
from termcolor import colored
from .agent_base import BaseAgent


class TaskSchedulerAgent(BaseAgent):
    """任务调度代理，负责任务分解、分类和调度的完整流程"""
    
    def __init__(self):
        instructions = """你是一个专门处理车辆对抗行为场景任务分解和调度的助手。
系统专注于车辆碰撞场景的生成，你需要将用户的碰撞场景需求分解为具体任务，然后分类和调度这些任务。
请严格按照JSON格式返回结果。"""
        super().__init__("Task Scheduler Agent", instructions)

    def decompose_and_schedule(self, user_prompt):
        """将用户提示分解为任务并进行调度
        
        Args:
            user_prompt (str): 用户的自然语言提示
            
        Returns:
            dict: 包含分解任务和调度信息的完整结果
        """
        # 构建详细的提示词进行任务分解
        prompt_parts = [
            "我有一个自动驾驶场景编辑需求，需要你帮助将其分解为一个或多个可支持的操作，并进行调度安排。场景很大，可以容纳很多车辆。",
            
            "支持的五种操作包括：添加车辆、删除车辆、恢复已删除车辆、调整已添加车辆、视角调整。",
            
            "请尽量保留原文中的所有语义和修饰词。每个添加操作只能包含一辆车。关于添加车辆的信息（如类型、位置、驾驶状态、速度、颜色等）应直接包含在添加操作中。",
            
            "请返回JSON格式的结果，包含两个主要部分：",
            "1. tasks: 分解的任务字典，键是操作ID，值是具体操作",
            "2. schedule: 调度信息，包含每个任务的操作类型和优先级",
            
            "操作类型编码：(1) 添加车辆 (2) 删除车辆 (3) 调整视角 (4) 恢复已删除车辆 (5) 操作已添加车辆",
            
            "示例：需求是'替换场景中的红色汽车'，你分解并返回：",
            '{"tasks": {"1": "从场景中删除红色汽车", "2": "在红色汽车被删除的位置添加一辆新车"}, "schedule": {"1": {"operation_type": 2, "priority": 1}, "2": {"operation_type": 1, "priority": 2}}}',
            
            "示例：需求是'删除最远的车并在右前方添加一辆红色奥迪'，你分解并返回：",
            '{"tasks": {"1": "删除最远的车", "2": "在右前方添加一辆红色奥迪"}, "schedule": {"1": {"operation_type": 2, "priority": 1}, "2": {"operation_type": 1, "priority": 2}}}',
            
            "示例：需求是'我希望场景中有几辆车缓慢行驶'，你分析并返回：",
            '{"tasks": {"1": "添加一辆缓慢行驶的车", "2": "添加一辆缓慢行驶的车", "3": "添加一辆缓慢行驶的车", "4": "添加一辆缓慢行驶的车"}, "schedule": {"1": {"operation_type": 1, "priority": 1}, "2": {"operation_type": 1, "priority": 1}, "3": {"operation_type": 1, "priority": 1}, "4": {"operation_type": 1, "priority": 1}}}',
            
            "场景足够大，可以容纳超过20辆车。不要返回任何代码或解释；只需要JSON字典。",
            
            f"需求是：{user_prompt}"
        ]

        full_prompt = "\n\n".join(prompt_parts)
        
        try:
            response = self.run(full_prompt)
            
            print(f"{colored('[用户提示]', color='magenta', attrs=['bold'])} {user_prompt}\n")
            print(f"{colored('[Task Scheduler] 分解和调度任务', color='yellow', attrs=['bold'])} \
                   \n{colored('[原始响应>>>]', attrs=['bold'])} {response}")

            # 解析JSON响应
            start = response.index("{")
            answer = response[start:]
            end = answer.rfind("}")
            answer = answer[:end+1]
            result = json.loads(answer)
            
            # 确保结果包含必要的字段
            if 'tasks' not in result:
                result = {'tasks': result, 'schedule': {}}
            
            # 如果没有调度信息，自动生成
            if 'schedule' not in result or not result['schedule']:
                result['schedule'] = self._auto_generate_schedule(result['tasks'])
            
            # 生成执行计划
            execution_plan = self._generate_execution_plan(result['tasks'], result['schedule'])
            result['execution_plan'] = execution_plan
            result["_llm_ok"] = True
            
            print(f"{colored('[提取的响应>>>]', attrs=['bold'])} {json.dumps(result, ensure_ascii=False, indent=2)} \n")
            
            return result
            
        except Exception as e:
            print(f"任务分解和调度错误: {e}")
            traceback.print_exc()
            return {
                "error": "无法分解和调度需求。",
                "tasks": {},
                "schedule": {},
                "_llm_ok": False,
            }

    def _auto_generate_schedule(self, tasks):
        """自动生成调度信息"""
        schedule = {}
        for task_id, task_desc in tasks.items():
            operation_type = self._classify_single_task(task_desc)
            priority = self._calculate_priority(operation_type)
            schedule[task_id] = {
                'operation_type': operation_type,
                'priority': priority
            }
        return schedule

    def _classify_single_task(self, task_desc):
        """简单的任务分类逻辑"""
        task_lower = task_desc.lower()
        if '添加' in task_lower:
            return 1
        elif '删除' in task_lower and '恢复' not in task_lower and '被删除' not in task_lower:
            return 2
        elif '视角' in task_lower or '视点' in task_lower:
            return 3
        elif '恢复' in task_lower or '放回' in task_lower:
            return 4
        elif '调整' in task_lower or '移动' in task_lower or '修改' in task_lower:
            return 5
        else:
            return 1  # 默认为添加操作

    def _generate_execution_plan(self, tasks, schedule):
        """生成执行计划"""
        task_list = []
        operation_names = {
            1: '添加车辆',
            2: '删除车辆', 
            3: '调整视角',
            4: '恢复已删除车辆',
            5: '操作已添加车辆'
        }
        
        for task_id, task_desc in tasks.items():
            schedule_info = schedule.get(task_id, {})
            task_list.append({
                'id': task_id,
                'description': task_desc,
                'operation_type': schedule_info.get('operation_type', 1),
                'operation_name': operation_names.get(schedule_info.get('operation_type', 1), '未知操作'),
                'priority': schedule_info.get('priority', 3)
            })
        
        # 按优先级排序
        execution_plan = sorted(task_list, key=lambda x: (x['priority'], int(x['id'])))
        return execution_plan

    def classify_task_operation(self, task):
        """对任务进行操作分类
        
        Args:
            task (str): 分解后的任务描述
            
        Returns:
            dict: 包含操作类型的分类结果
        """
        operation_categories = {
            1: '添加车辆',
            2: '删除车辆', 
            3: '调整视角',
            4: '恢复已删除车辆',
            5: '操作已添加车辆'
        }

        prompt_parts = [
            "我将提供一个操作任务，你需要帮我确定这个操作属于哪种操作类型。",
            
            "操作类型包括：",
            "(1) 添加车辆",
            "(2) 删除车辆", 
            "(3) 调整视角",
            "(4) 恢复已删除车辆",
            "(5) 操作已添加车辆",
            
            "请以JSON格式返回信息，包含键名'operation'。",
            
            "示例：给定操作'从场景中移除红色汽车'，你应该返回 {'operation': 2}",
            
            "示例：给定操作'在红色汽车被移除的位置添加一辆绿色保时捷'，你应该返回 {'operation': 1}",
            
            "示例：给定操作'恢复被删除的白色汽车'，你应该返回 {'operation': 4}",
            
            "示例：给定操作'将刚添加的汽车向右移动2米'，你应该返回 {'operation': 5}",
            
            "注意：你不应该返回任何代码或解释，只提供JSON字典。",
            
            f"任务：{task}"
        ]

        full_prompt = "\n\n".join(prompt_parts)
        
        try:
            response = self.run(full_prompt)
            
            print(f"{colored('[Task Scheduler] 分派任务', color='yellow', attrs=['bold'])} \
                   \n{colored('[原始响应>>>]', attrs=['bold'])} {response}")

            # 解析JSON响应
            start = response.index("{")
            answer = response[start:]
            end = answer.rfind("}")
            answer = answer[:end+1]
            operation_result = json.loads(answer)
            operation_type = operation_result['operation']
            
            print(f"{colored('[提取的响应>>>]', attrs=['bold'])} {operation_type}. ({operation_categories[operation_type]}) \n")
            
            return operation_result
            
        except Exception as e:
            print(f"任务分类错误: {e}")
            traceback.print_exc()
            return {"operation": 1}  # 默认返回添加操作

    def schedule_tasks(self, tasks_dict):
        """对任务字典进行调度安排
        
        Args:
            tasks_dict (dict): 任务字典，键为任务ID，值为任务描述
            
        Returns:
            dict: 调度结果，包含每个任务的操作类型和执行优先级
        """
        scheduled_tasks = {}
        
        for task_id, task_description in tasks_dict.items():
            # 分类任务操作
            classification = self.classify_task_operation(task_description)
            
            # 添加调度信息
            scheduled_tasks[task_id] = {
                'description': task_description,
                'operation_type': classification['operation'],
                'priority': self._calculate_priority(classification['operation']),
                'dependencies': self._analyze_dependencies(task_description, tasks_dict),
                'estimated_duration': self._estimate_duration(classification['operation'])
            }
        
        return scheduled_tasks

    def _calculate_priority(self, operation_type):
        """计算任务优先级
        
        Args:
            operation_type (int): 操作类型
            
        Returns:
            int: 优先级（1-5，1最高优先级）
        """
        # 删除操作优先级最高，添加操作次之
        priority_map = {
            2: 1,  # 删除车辆
            4: 2,  # 恢复已删除车辆
            1: 3,  # 添加车辆
            5: 4,  # 操作已添加车辆
            3: 5   # 调整视角
        }
        return priority_map.get(operation_type, 3)

    def _analyze_dependencies(self, current_task, all_tasks):
        """分析任务依赖关系
        
        Args:
            current_task (str): 当前任务描述
            all_tasks (dict): 所有任务字典
            
        Returns:
            list: 依赖的任务ID列表
        """
        dependencies = []
        
        # 简单的依赖关系分析
        if "已添加" in current_task or "刚添加" in current_task:
            # 如果任务涉及已添加的车辆，需要依赖添加操作
            for task_id, task_desc in all_tasks.items():
                if "添加" in task_desc and "已添加" not in task_desc:
                    dependencies.append(task_id)
        
        if "被删除" in current_task or "删除的位置" in current_task:
            # 如果任务涉及被删除车辆的位置，需要依赖删除操作
            for task_id, task_desc in all_tasks.items():
                if "删除" in task_desc and "被删除" not in task_desc:
                    dependencies.append(task_id)
        
        return dependencies

    def _estimate_duration(self, operation_type):
        """估算任务执行时间
        
        Args:
            operation_type (int): 操作类型
            
        Returns:
            str: 估算时间
        """
        duration_map = {
            1: "中等",  # 添加车辆
            2: "短",    # 删除车辆
            3: "短",    # 调整视角
            4: "短",    # 恢复已删除车辆
            5: "长"     # 操作已添加车辆
        }
        return duration_map.get(operation_type, "中等")

    def get_execution_plan(self, scheduled_tasks):
        """生成执行计划
        
        Args:
            scheduled_tasks (dict): 已调度的任务
            
        Returns:
            list: 按执行顺序排列的任务列表
        """
        # 按优先级和依赖关系排序
        task_list = []
        for task_id, task_info in scheduled_tasks.items():
            task_list.append({
                'id': task_id,
                'description': task_info['description'],
                'operation_type': task_info['operation_type'],
                'priority': task_info['priority'],
                'dependencies': task_info['dependencies']
            })
        
        # 简单的拓扑排序（按优先级和依赖关系）
        execution_order = sorted(task_list, key=lambda x: (x['priority'], len(x['dependencies'])))
        
        return execution_order

    def assign_tasks_to_carla_agents(self, tasks, schedule):
        """将任务分配给CARLA agents
        
        Args:
            tasks (dict): 任务字典
            schedule (dict): 调度信息
            
        Returns:
            dict: 包含每个agent分配到的任务
        """
        agent_assignments = {
            'carla_environment': {
                'agent_name': 'CarlaEnvironmentAgent',
                'description': '负责CARLA仿真环境设置，包括天气、时间、地图、场景构建等基础环境配置',
                'tasks': []
            },
            'scenario_route_selector': {
                'agent_name': 'ScenarioRouteSelectorAgent',
                'description': '负责场景路径选择和车辆生成，根据用户输入的碰撞场景需求，自动选择对应的路径对并生成车辆控制代码',
                'tasks': []
            }
        }
        
        # 使用LLM智能分析每个任务，分配给相应的agent
        for task_id, task_desc in tasks.items():
            schedule_info = schedule.get(task_id, {})
            operation_type = schedule_info.get('operation_type', 1)
            
            # 使用LLM进行分类
            assigned_agent = self._classify_task_with_llm(task_desc, operation_type)
            
            # 将任务分配给相应的agent
            if assigned_agent in agent_assignments:
                agent_assignments[assigned_agent]['tasks'].append({
                    'task_id': task_id,
                    'description': task_desc,
                    'operation_type': operation_type,
                    'priority': schedule_info.get('priority', 3)
                })
            else:
                # 默认分配给scenario_route_selector
                agent_assignments['scenario_route_selector']['tasks'].append({
                    'task_id': task_id,
                    'description': task_desc,
                    'operation_type': operation_type,
                    'priority': schedule_info.get('priority', 3)
                })
        
        # 显示分配结果
        self._display_carla_agent_assignments(agent_assignments)
        
        return agent_assignments

    def _classify_task_with_llm(self, task_description, operation_type):
        """使用LLM对任务进行分类，决定分配给哪个agent
        
        Args:
            task_description (str): 任务描述
            operation_type (int): 操作类型
            
        Returns:
            str: 分配的agent名称
        """
        # 暂时将所有任务都分配给 scenario_route_selector
        # 其他 CARLA agents 暂时不工作
        print(f"[任务分配] 将任务分配给 scenario_route_selector: {task_description}")
        return 'scenario_route_selector'

    def _display_carla_agent_assignments(self, agent_assignments):
        """显示CARLA agent任务分配结果
        
        Args:
            agent_assignments (dict): agent任务分配结果
        """
        print(f"\n{colored('=== CARLA Agent 任务分配 ===', color='cyan', attrs=['bold'])}")
        
        for agent_key, agent_info in agent_assignments.items():
            agent_name = agent_info['agent_name']
            description = agent_info['description']
            tasks = agent_info['tasks']
            
            print(f"\n{colored(f'📋 {agent_name}', color='blue', attrs=['bold'])}")
            print(f"{colored('职责:', color='yellow')} {description}")
            print(f"{colored('分配任务数:', color='green')} {len(tasks)}")
            
            if tasks:
                print(f"{colored('具体任务:', color='magenta')}")
                for task in tasks:
                    operation_names = {
                        1: '添加车辆',
                        2: '删除车辆', 
                        3: '调整视角',
                        4: '恢复已删除车辆',
                        5: '操作已添加车辆'
                    }
                    operation_name = operation_names.get(task['operation_type'], '未知操作')
                    print(f"  • 任务{task['task_id']}: {task['description']} ({operation_name}, 优先级{task['priority']})")
            else:
                print(f"{colored('无分配任务', color='white')}")
        
        print(f"\n{colored('=== 任务分配完成 ===', color='cyan', attrs=['bold'])}")

    def select_scenario_routes(self, user_prompt: str):
        """根据用户需求选择场景路径
        
        Args:
            user_prompt (str): 用户输入的场景需求
            
        Returns:
            dict: 路径选择结果
        """
        try:
            # 使用 scenario_route_selector_agent
            from .scenario_route_selector_agent import default_scenario_route_selector_agent
            
            # 选择路径对
            route_result = default_scenario_route_selector_agent.select_route_pair(user_prompt)
            
            if route_result:
                collision_type, ego_route, other_route = route_result
                
                # 获取路径详细信息
                ego_route_info = default_scenario_route_selector_agent.get_route_info("scenario_01", collision_type, ego_route)
                other_route_info = default_scenario_route_selector_agent.get_route_info("scenario_01", collision_type, other_route)
                
                route_selection = {
                    'collision_type': collision_type,
                    'ego_route_file': ego_route,
                    'other_route_file': other_route,
                    'ego_route_info': ego_route_info,
                    'other_route_info': other_route_info,
                    'scenario_id': 'scenario_01'
                }
                
                print(f"\n{colored('=== 场景路径选择完成 ===', color='green', attrs=['bold'])}")
                print(f"碰撞类型: {collision_type}")
                print(f"自车路径: {ego_route}")
                print(f"另一辆车路径: {other_route}")
                
                return route_selection
            else:
                print(f"[ERROR] 无法选择场景路径")
                return None
                
        except Exception as e:
            print(f"[ERROR] 场景路径选择失败: {e}")
            return None


# 创建默认实例
default_task_scheduler = TaskSchedulerAgent()
