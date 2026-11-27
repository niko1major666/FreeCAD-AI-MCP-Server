# 桥接协议

## 1. 传输

- TCP，绑定 `127.0.0.1`（默认）。
- 编码：UTF-8，NDJSON（每行一条 JSON-RPC 2.0 消息）。
- 单行上限：4 MiB；超过则返回 `-32700` 并关闭连接。
- 默认端口 `8765`；被占用时依次尝试 `8766`–`8775`，最后使用临时端口。
- 客户端超时 60 秒；FreeCAD 主线程调度器等待 65 秒，保证客户端先超时。

## 2. 认证

连接后的第一帧必须是 `auth`，且必须在 5 秒内发送：

```json
{"jsonrpc":"2.0","id":1,"method":"auth","params":{"token":"<token>"}}
```

成功：

```json
{"jsonrpc":"2.0","id":1,"result":{"auth":true,"protocol":1,"app":"FreeCAD","version":"1.0.0"}}
```

失败（随后关闭连接）：

```json
{"jsonrpc":"2.0","id":1,"error":{"code":-32005,"message":"Authentication failed"}}
```

token 由插件启动时随机生成（`secrets.token_urlsafe(32)`），写入当前用户的状态文件。

## 3. 请求与响应

请求：

```json
{"jsonrpc":"2.0","id":2,"method":"primitive.create","params":{"kind":"box","length":10}}
```

成功：

```json
{"jsonrpc":"2.0","id":2,"result":{"name":"Box","label":"Box","type":"Part::Box","shape":{"volume":1000.0}}}
```

失败：

```json
{"jsonrpc":"2.0","id":2,"error":{"code":-32001,"message":"Object not found: Foo","data":{"document":"MyDoc"}}}
```

- `id` 由客户端递增分配；响应必须回显同一个 `id`。
- 请求串行执行；同一连接上不要并发发送。
- 参数必须是对象（`params` 省略时视为 `{}`）。

## 4. 错误码

| 码 | 名称 | 说明 |
|---|---|---|
| -32700 | PARSE_ERROR | JSON 解析失败/行过长 |
| -32600 | INVALID_REQUEST | JSON-RPC 结构不合法 |
| -32601 | METHOD_NOT_FOUND | 未知方法 |
| -32602 | INVALID_PARAMS | 参数缺失/类型错误 |
| -32603 | INTERNAL_ERROR | 未捕获异常 |
| -32000 | OPERATION_FAILED | FreeCAD 操作失败 |
| -32001 | NOT_FOUND | 对象/文档/文件不存在 |
| -32002 | CONFLICT | 文件已存在、事务冲突、需要 confirm/force |
| -32003 | UNSUPPORTED | 不支持的类型/操作 |
| -32004 | TIMEOUT | 主线程未及时处理 |
| -32005 | AUTH_FAILED | token 不匹配 |
| -32006 | GUI_REQUIRED | 需要 GUI |
| -32007 | NO_DOCUMENT | 没有活动文档 |
| -32008 | PREVIEW_IN_TRANSACTION | 显式事务内使用 dry_run |
| -32009 | TRANSACTION_ACTIVE | 已有显式事务 |
| -32010 | NO_TRANSACTION | 没有显式事务 |

## 5. 方法列表

| 分组 | 方法 |
|---|---|
| 系统 | `system.ping`, `system.methods` |
| 场景 | `scene.summary`, `scene.object`, `scene.selection` |
| 文档 | `document.list`, `document.create`, `document.open`, `document.save`, `document.close`, `document.activate` |
| 图元 | `primitive.create` |
| 草图 | `sketch.create`, `sketch.add_geometry`, `sketch.add_constraint`, `sketch.validate`, `sketch.summary` |
| Body | `body.create` |
| PartDesign | `partdesign.pad`, `partdesign.pocket`, `partdesign.fillet`, `partdesign.chamfer` |
| 布尔 | `boolean.operate` |
| 变换 | `transform.move`, `transform.rotate`, `transform.set_placement`, `transform.info` |
| 文件 | `export.file`, `import.file` |
| 对象 | `object.properties`, `object.set_property`, `object.delete` |
| 事务 | `transaction.begin`, `transaction.commit`, `transaction.rollback`, `transaction.status` |
| 历史 | `history.undo`, `history.redo`, `history.info` |
| 视图 | `view.fit`, `view.isometric`, `view.set_view`, `view.screenshot` |

共 43 个内部方法，对应 45 个 MCP 工具（`freecad_status` 和 `freecad_reconnect` 只在 MCP 客户端侧工作，不经过桥接）。

## 6. 状态文件

路径：`%APPDATA%\FreeCAD\FreeCADAIMCP\bridge.json`。

```json
{
  "protocol": 1,
  "host": "127.0.0.1",
  "port": 8765,
  "token": "…",
  "pid": 12345,
  "app": "FreeCAD",
  "version": "1.0.0",
  "addon_version": "0.1.0",
  "started_at": "2026-11-27T00:00:00+00:00"
}
```

- 插件启动桥接时原子写入；停止时删除。
- MCP Server 每次重连都会重新读取。
- 可通过 `FREECAD_AI_MCP_STATE_FILE` 或 `FREECAD_AI_MCP_STATE_DIR` 覆盖。

## 7. 版本

- `protocol: 1` 随请求升级；破坏性变更递增。
- 新增方法/字段保持向后兼容。
- MCP Server 不校验 `protocol`（当前只有 1）；如果未来不兼容，会在 `auth` 阶段拒绝。

## 8. 安全

- 只监听 `127.0.0.1`；不提供 TLS。
- token 随机、每次启动重新生成。
- 任何客户端在认证前只能发送一条 `auth`；认证失败立即关闭。
- 远程使用请走 SSH 隧道，不要把端口暴露到公网。
