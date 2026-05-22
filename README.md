# 多智能体协作下场景生成工作流总览（端到端）

本项目从自然语言 prompt 出发，生成并运行 CARLA 场景脚本，再按 DeepAccident 目录落盘数据。  
可分为 4 个阶段：

1. **Prompt 预处理（可选）**
   - 脚本：`prompt_to_dataset/analyze_vehicle_prompts.py`
   - 作用：从 `collision_prompt_dataset_v2.xlsx` 过滤出车-车 prompt，输出 `vehicle_vehicle_prompts.csv`
2. **场景脚本生成**
   - 单条：`main.py`
   - 批量：`prompt_to_dataset/batch_run_vehicle_prompts.py`
   - 作用：根据碰撞类型、地图与路径库生成 `*.py` 场景脚本
3. **场景批量执行（CARLA 采集）**
   - 脚本：`prompt_to_dataset/batch_run_scenarios.py`
   - 作用：顺序执行场景脚本；默认检测到“采集自动停止”日志后切到下一个
4. **数据集整理与训练对接**
   - 输出目录：`deepaccident_raw/`
   - split：`train.txt` / `val.txt`（当前手动维护）

---

## 命令参数总表（按类别）

### A) `main.py`（单条生成）

- 位置参数：`user_prompt`
- 路径对控制：`--route-pair-index`、`--ego-route`、`--other-route`
- 输出控制：`--output/-o`
- 生成模式：`--scene`（仅场景，不注入采集代码）
- LLM 严格模式：`--strict-llm`（步骤2/3失败时返回非零）

示例：

```bash
python main.py "两车在直道上迎面相撞" --route-pair-index 2 --output scenarios/demo.py
```

### B) `prompt_to_dataset/analyze_vehicle_prompts.py`（Excel→CSV）

- `--excel`：输入 Excel（默认 `prompt_to_dataset/collision_prompt_dataset_v2.xlsx`）
- `--output`：输出 CSV（默认 `prompt_to_dataset/vehicle_vehicle_prompts.csv`）
- `--show-samples`：打印样例条数

示例：

```bash
python prompt_to_dataset/analyze_vehicle_prompts.py --show-samples 20
```

### C) `prompt_to_dataset/batch_run_vehicle_prompts.py`（批量生成）

- 输入：`--csv`
- 生成范围：`--skip`、`--limit`
- 输出：`--out-dir`、`--run-name`
- 生成模式：`--scene`
- 失败策略：`--fail-fast`
- LLM 严格模式：`--strict-llm`

示例（从第 167 行开始生成到末尾）：

```bash
python prompt_to_dataset/batch_run_vehicle_prompts.py --skip 166
```

### D) `prompt_to_dataset/batch_run_scenarios.py`（批量运行）

- 目录：`--dir/-d`（默认项目根 `scenarios/`）
- 范围：`--from`、`--to`、`--skip`、`--limit`
- 执行策略：`--wait-full-exit`（关闭“采集停止即切换”）
- 标记与超时：`--collection-marker`、`--terminate-timeout`
- 失败策略：`--fail-fast`
- 演练模式：`--dry-run`

示例（运行 301~408）：

```bash
python prompt_to_dataset/batch_run_scenarios.py --from 301 --to 408
```

---

## 输入 Prompt 与碰撞类型

运行入口：

```bash
python main.py "你的场景描述"
```

系统会先根据 prompt 识别碰撞类型（`classify_collision_type`），再据此选择地图与路径库。

## 支持的 5 种碰撞类型

- `straight_straight_head_on_collision`：直道-直道-迎面相撞
- `straight_straight_lane_change_scrape`：直道-直道-变道剐蹭
- `straight_straight_same_dir_rear_end`：直道-直道-同向追尾
- `straight_turn`：直道-转弯
- `turn_turn`：转弯-转弯

## 常见关键词示例

- 迎面相撞：`迎面`、`对撞`、`head-on`、`frontal collision`
- 变道剐蹭：`变道`、`剐蹭`、`lane change`、`sideswipe`
- 追尾：`追尾`、`后撞`、`rear-end`
- 转弯-转弯：`两车都转弯`、`both turning`
- 直道-转弯：包含 `直行/straight` 与 `转弯/turn` 的组合描述

## 每种碰撞类型的 prompt 例句

### 1) `straight_straight_head_on_collision`（迎面相撞）

- 两车在直道上迎面相撞
- 对向来车与自车发生正面碰撞
- head-on collision on a straight road

### 2) `straight_straight_lane_change_scrape`（变道剐蹭）

- 一辆车变道时与相邻车道车辆发生剐蹭
- 并线过程中发生侧向刮擦
- lane change sideswipe collision on urban road

### 3) `straight_straight_same_dir_rear_end`（同向追尾）

- 直道同向行驶时后车追尾前车
- 前车急减速导致后车追尾
- rear-end collision on straight road

### 4) `straight_turn`（直道-转弯）

- 直行车辆与转弯车辆在路口发生碰撞
- 一辆车右转时与直行车相撞
- straight-going car collides with a turning vehicle

### 5) `turn_turn`（转弯-转弯）

- 两辆车都在转弯时发生碰撞
- 路口双方转弯发生碰撞
- both vehicles turning collision at intersection

## 识别优先级（从高到低）

1. 迎面相撞关键词
2. 变道剐蹭关键词
3. 追尾关键词
4. “两车都转弯”关键词（`turn_turn`）
5. 一般转弯规则（多数落到 `straight_turn`）
6. 都未命中时默认 `straight_straight_head_on_collision`

---

## 路径对指定说明（仅传参）

只需要给 `main.py` 传这三个参数中的一种/两种：

- `--route-pair-index N`：按索引指定路径对（从 0 开始）
- `--ego-route route_XX_00.xml`：指定自车路径文件
- `--other-route route_XX_01.xml`：指定另一车路径文件

## 1) 按索引指定

```bash
python main.py "两车在直道上迎面相撞" --route-pair-index 3
```

## 2) 按文件名指定（推荐精确复现）

```bash
python main.py "车辆变道时发生剐蹭" \
  --ego-route route_05_00.xml \
  --other-route route_05_01.xml
```

## 3) 与输出路径一起用

```bash
python main.py "..." --route-pair-index 1 --output generated_scenarios/demo.py
```

## 说明

- 文件名指定优先级高于索引指定。
- 若参数不合法（文件不存在/索引越界），系统会回退到随机选择。

## DeepAccident 数据集构成说明（按当前代码）

本文档按当前采集代码 `agents/sensor_data_collection_agent.py` 说明  
`D:\SRTP\20260214\srtp\deepaccident_raw` 的结构与字段。

## 1. 输出根目录与命名

- 根目录：`deepaccident_raw/`
- `scenario_type`：直接使用碰撞类型 `collision_type`（例如 `straight_turn`）
- `sequence_id`：运行时自动生成 `sequence_YYYYMMDD_HHMMSS`
- `file_prefix`：当前等于 `sequence_id`

目录形态：

`deepaccident_raw/<scenario_type>/<agent_name>/<modality>/<sequence_id>/frame_xxxxxx.*`

## 2. split 文件

顶层维护：

- `train.txt`
- `val.txt`

格式：每行两列

`<scenario_type> <sequence_id>`

示例：

`straight_turn sequence_20260320_230500`

> 当前代码不会自动改写 `train.txt/val.txt`，仍需手动维护。

## 3. agent 目录（5 个）

每个场景类型下包含：

- `ego_vehicle`
- `other_vehicle`
- `ego_vehicle_behind`
- `other_vehicle_behind`
- `infrastructure`

前四个来自 4 辆车；`infrastructure` 来自独立路侧站点（非复制）。

## 4. 每个 agent 的模态目录

- `label/<sequence_id>/frame_xxxxxx.txt`
- `lidar01/<sequence_id>/frame_xxxxxx.npz`
- `calib/<sequence_id>/frame_xxxxxx.pkl`
- `BEV_instance_camera/<sequence_id>/frame_xxxxxx.npz`
- `Camera_Front/<sequence_id>/frame_xxxxxx.jpg`
- `Camera_FrontLeft/<sequence_id>/frame_xxxxxx.jpg`
- `Camera_FrontRight/<sequence_id>/frame_xxxxxx.jpg`
- `Camera_Back/<sequence_id>/frame_xxxxxx.jpg`
- `Camera_BackLeft/<sequence_id>/frame_xxxxxx.jpg`
- `Camera_BackRight/<sequence_id>/frame_xxxxxx.jpg`

## 5. 文件内容定义

### 5.1 `lidar01/*.npz`

- 键：`points`
- 形状：`N x 3`，`float32`，列为 `x,y,z`

### 5.2 `calib/*.pkl`

固定键：

- `lidar_to_ego` (4x4)
- `ego_to_world` (4x4)

每个相机还会写：

- `lidar_to_Camera_*` (4x4)
- `intrinsic_Camera_*` (3x3)

### 5.3 `label/*.txt`

- 第 1 行：`v_forward v_side`
- 后续每个目标一行：

`class x y z l w h yaw vx vy id num_pts visible`

其中：

- `num_pts`：由当前帧 LiDAR 点云粗略统计的框内点数
- `visible`：当前规则为 `x_ego > 0` 且 `num_pts > 0`

### 5.4 `BEV_instance_camera/*.npz`

键：

- `bev`
- `semantic`
- `instance`
- `class_id_map`
- `resolution`
- `grid_extent`

当前 `bev` 与 `semantic` 一致（兼容字段保留）。

### 5.5 `Camera_*/*.jpg`

- RGB 图像，按各相机独立计数命名 `frame_000001.jpg`...
- 由车端/路侧各自挂载相机直接写入，不再写入旧 `sensor_data` CSV。

## 6. 采集停止规则（当前实现）

在传感器回调中自动停止写入，满足任一条件即停止：

- `total_frames >= 5000`
- 记录到碰撞后，再额外采集 `10` 帧

碰撞判定：

- 后台线程每 `0.08s` 检查一次
- 4 辆主车两两距离阈值 `6.0m`
- `infrastructure` 不参与碰撞判定

## 7. 运行时 meta 信息说明

代码里维护了 `_sensor_meta_info/meta_info`（含 `sequence_id`、`collision_type`、`collision_frame_id` 等），  
但当前 `finalize_sensor_meta()` 是空实现，**不会额外写出 meta.json 文件**。

## 8. 与 DeepAccident 转换对齐

转换器常用输入仍是：

- split：`train.txt` / `val.txt`
- 每 agent：`label`、`lidar01`、`calib`、`BEV_instance_camera`、`Camera_*`

与当前目录/字段保持对齐，可用于 `create_data` 与训练流程。

## 9. 最小检查清单

- split 是否包含本次 `scenario_type + sequence_id`
- 5 个 agent 目录是否齐全
- 每个 agent 的 `label/lidar01/calib/BEV_instance_camera/6xCamera` 是否存在同一 `sequence_id`
- `calib` 是否含每路相机的 `lidar_to_Camera_*` 和 `intrinsic_Camera_*`
- `label` 是否包含首行速度与目标行
- `BEV_instance_camera` 是否包含 `semantic/instance` 等键
