# 告警 BOT 配置中心实现总结

> 基于 `docs/ALERT_BOT_INTERACTION_DESIGN.md` 设计文档的实现完成总结

---

## 一、实现概览

| 模块 | 变更内容 |
|------|----------|
| **ConfigManager** | 新增 `message_strategies` / `monitor_strategies` 两套独立配置 |
| **BotCommands** | 新增 `/config` 命令、配置中心主菜单、策略多选子页、回调处理 |
| **MessageListener** | 消息策略改用 `get_message_strategies`，开盘监测改用 `get_monitor_strategies` |
| **ManualCAMonitor** | `add_ca(ca, user_id)` 支持按用户获取监测策略 |
| **main.py** | 注册 `/config`、备用 MessageHandler（兼容中继转发） |

---

## 二、配置存储（`src/core/config.py`）

### 2.1 新增接口

| 方法 | 说明 |
|------|------|
| `get_message_strategies(user_id)` | 获取消息策略匹配所用策略 |
| `get_monitor_strategies(user_id)` | 获取开盘监测所用策略（默认：外源性爆发二段、PVP金狗、PVP慢起盘） |
| `set_message_strategies(user_id, strategies)` | 设置消息策略 |
| `set_monitor_strategies(user_id, strategies)` | 设置开盘监测策略 |
| `toggle_message_strategy(user_id, name)` | 切换消息策略启用状态 |
| `toggle_monitor_strategy(user_id, name)` | 切换开盘监测策略启用状态 |

### 2.2 兼容性

- `get_user_strategies(user_id)` 优先返回 `message_strategies`，未配置时回退到旧 `strategies` 字段
- 新配置存储在 `params` JSON 的 `message_strategies`、`monitor_strategies` 键下

---

## 三、配置中心交互（`src/bot/commands.py`）

### 3.1 命令

- **`/config`**：打开配置中心主菜单

### 3.2 主菜单（Inline Keyboard）

| 按钮 | callback_data | 行为 |
|------|---------------|------|
| 📨 消息策略配置 | `config:message` | 进入消息策略多选页 |
| 📋 开盘监测配置 | `config:monitor` | 进入开盘监测策略多选页 |
| 📌 当前状态 | `config:status` | 展示当前两项配置 |

### 3.3 策略选择页（两处共用，数据源不同）

| 按钮 | callback_data | 行为 |
|------|---------------|------|
| ✅/⚪ 策略名 | `strat:message:策略名` 或 `strat:monitor:策略名` | 切换启用状态 |
| 完成 | `strat:done:message` 或 `strat:done:monitor` | 保存并返回 |
| ◀️ 返回 | `config:back` | 返回配置中心 |

### 3.4 状态展示

- **`/status`**：展示消息策略、开盘监测、BOT 运行状态
- **当前状态页**：展示两套策略的启用列表及说明

---

## 四、业务逻辑接入（`src/bot/listener.py`）

### 4.1 消息策略匹配

- 原 `get_user_strategies(user_id)` 全部替换为 `get_message_strategies(user_id)`
- 用于：外源性爆发二段、PVP 系列、5 分钟交易量告警、传统策略执行

### 4.2 开盘监测

- 移除硬编码 `_opening_monitor_strategies`
- `_run_opening_monitor_check(ca, user_id)` 使用 `get_monitor_strategies(user_id)`
- CA 录入时传入 `user_id`（与消息策略一致：`from_user.id` 或 `abs(chat.id)`）

---

## 五、ManualCAMonitor 变更（`src/strategies/manual_ca_monitor.py`）

| 变更 | 说明 |
|------|------|
| `add_ca(ca, user_id)` | 新增 `user_id` 参数，用于按用户获取监测策略 |
| `entries: Dict[str, Tuple[datetime, int]]` | 存储 `(添加时间, user_id)` |
| `_check_callback(ca, user_id)` | 回调签名增加 `user_id` |

---

## 六、中继转发兼容（`main.py`）

### 6.1 问题

- 中继用 Pyrogram 用户账号转发消息到处理群
- 转发的 `/config` 无 `bot_command` 实体，`CommandHandler` 不匹配

### 6.2 处理

- 新增备用 `MessageHandler`，匹配 `^/config(\s|$|@)` 文本
- 将匹配到的消息路由到 `commands.config`
- 确保在中转群发送 `/config` 时也能正常响应

---

## 七、使用说明

1. **私聊或群组**：向 Bot 发送 `/config` 进入配置中心
2. **消息策略**：点击「📨 消息策略配置」→ 多选策略 → 完成
3. **开盘监测**：点击「📋 开盘监测配置」→ 多选策略 → 完成
4. **查看状态**：点击「📌 当前状态」或发送 `/status`

---

## 八、注意事项

- **重启 Bot**：修改后需重启 `main.py` 或通过控制面板重启 Bot
- **用户维度**：配置按 `user_id` 存储；群组匿名用户使用 `abs(chat_id)` 作为标识
- **默认策略**：新用户未配置时，消息策略沿用旧 `strategies`；开盘监测默认三项策略

---

## 九、涉及文件清单

| 文件 | 变更类型 |
|------|----------|
| `src/core/config.py` | 修改 |
| `src/bot/commands.py` | 修改 |
| `src/bot/listener.py` | 修改 |
| `src/strategies/manual_ca_monitor.py` | 修改 |
| `main.py` | 修改 |
| `docs/ALERT_BOT_CONFIG_IMPLEMENTATION_SUMMARY.md` | 新增 |
