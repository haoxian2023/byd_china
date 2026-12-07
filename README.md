# BYD China

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

[![hacs][hacsbadge]][hacs]
[![HomeAssistant][ha-badge]][hass]

_Home Assistant 自定义组件，用于接入比亚迪（中国区）车辆数据。_

## 功能

- 车辆实时状态（续航里程、电量、总里程等）
- 空调控制（开关、温度、风量、除霜等）
- 门锁/车窗/天窗状态
- 胎压监测
- GPS 定位追踪
- 远程控制（锁车/解锁、开关空调、开关窗等）
- 电池加热控制
- 方向盘加热控制

## 本 Fork 与主线的区别

本 Fork 基于主线，额外包含以下功能（已通过 [PR #8](https://github.com/BeYourDreams/byd_china/pull/8) 提交给上游，等待合并）。

### 1. 自适应轮询与在场唤醒

主线使用固定轮询间隔，本 Fork 改为**状态感知**：

- 按车辆状态（泊车 / 行驶 / 充电）使用不同间隔，减少对车辆 T-BOX 的唤醒次数
- 新增 `PresenceWatcher`：车主手机离开或回到附近时提前唤醒，避免点火后长时间看不到车辆
- 新增两个传感器：`轮询状态`、`当前生效间隔`
- 新增配置项：自适应开关、泊车/行驶/充电间隔、在场追踪者、在场半径、唤醒窗口

### 2. 附近充电站与加油站

新增 6 个实体：

| 实体 | 说明 |
| --- | --- |
| `sensor.*_cheapest_charging_station` | 半径内综合单价最低的充电站（电费 + 服务费） |
| `sensor.*_nearest_charging_station` | 最近的充电站 |
| `sensor.*_cheapest_fuel_station` | 半径内 92# 渠道价最低的加油站 |
| `sensor.*_nearest_fuel_station` | 最近的加油站 |
| `sensor.*_all_nearby_charging_stations` | 全部充电站（诊断实体） |
| `sensor.*_all_nearby_fuel_stations` | 全部加油站（诊断实体） |

- 属性字段名按 Home Assistant 语言自动输出中文或英文
- 加油实体只输出 **92# / 95# / 98# 的渠道价**
- 充电实体输出电费 + 服务费的**综合单价**
- 新增配置项：搜索半径（0.5–50 km，默认 10 km）、仅快充（最低电压 > 220 V）

### 3. 轮询与数据库适配

- 附近站点的轮询**跟随车辆数据**，不新增独立定时器，与遥测在同一轮云端请求内完成，不会额外消耗请求配额
- **泊车与充电状态不刷新**附近站点数据，避免无意义的云端请求
- 全量实体的站点列表**不写入 recorder**（超过 HA 的 16 KB 属性上限，会被丢弃），但站点数、半径、位置等元数据仍正常记录

### 版本

主线为 `2026.08.13.3`，本 Fork 基于 `2026.08.13.5`。

## 安装

### HACS（推荐）

1. 在 HACS 中点击「自定义仓库」，添加此仓库 URL
2. 类别选择「Integration」
3. 点击「下载」
4. 重启 Home Assistant

### 手动安装

1. 将 `custom_components/byd_china/` 目录复制到 Home Assistant 的 `custom_components/` 目录下
2. 重启 Home Assistant

## 配置

1. 重启后，前往「配置」→「设备与服务」→「添加集成」
2. 搜索「BYD China」
3. 输入账号信息：
   - **手机号**：比亚迪 App 注册手机号
   - **密码**：比亚迪 App 密码
   - **控制 PIN**：6 位数字 PIN（如未设置可留空）
   - **品牌**：王朝/海洋/腾势/仰望/方程豹

## 服务

该集成提供以下服务：

- `byd_china.fetch_realtime` — 手动刷新车辆实时数据
- `byd_china.fetch_gps` — 手动刷新 GPS 定位

## 语言

默认简体中文（zh-Hans），界面文本随 Home Assistant 语言设置自动切换。

## 免责声明

本项目与比亚迪股份有限公司无关。使用本组件需自行承担风险。

[hacs]: https://github.com/hacs/integration
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[ha-badge]: https://img.shields.io/badge/Home%20Assistant-2024.6-%2341BDF5
[hass]: https://home-assistant.io
[license-shield]: https://img.shields.io/github/license/qq458249269/byd_china
[releases-shield]: https://img.shields.io/github/v/release/qq458249269/byd_china
[releases]: https://github.com/qq458249269/byd_china/releases
[commits-shield]: https://img.shields.io/github/commit-activity/y/qq458249269/byd_china
[commits]: https://github.com/qq458249269/byd_china/commits/main
