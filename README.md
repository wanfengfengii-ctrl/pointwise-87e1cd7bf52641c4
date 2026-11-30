# 河埠社区电台联排服务

导播为两名访谈发言者建立场次并配置具名发送，场务交接返听席。值班员提交一整拍同步整数样值，服务发布公共节目，发言者从同一拍领听排除本人发送后的余声。收场后，接班员复盘正式节目和收场时已有的首执。

## 运行与核验

使用 Python 3.11 标准库。平台工作树中的完整回归入口是 `python3 -B check_project.py`。独立源码副本可直接发现同一套件。

```sh
python3 -B -m unittest discover -s tests -t . -v
python3 -B seed_demo.py demo
```

演示启动环回 HTTP 服务，以独立临时库完成播出、改线、换席、收场和同库重开。样例位于 `samples/rehearsal.json`。正式拍 12 的背景为 70，甲两路各 30，公值为 100，甲领 70，换席后的乙领 100。第二拍用新版线路发布为 −80。复盘顺序为 12、4，绝对峰值为 100。

手动发请求时，可在同一终端中创建独立临时目录、导入样例并启动服务。

```sh
scratch=$(mktemp -d)
python3 -B seed_demo.py seed --db "$scratch/rehearsal.sqlite3"
python3 -B -m show.http --db "$scratch/rehearsal.sqlite3" --port 8765
```

服务只绑定 `127.0.0.1`，`--port 0` 由系统分配端口。初始化补建缺失表。种子标记与样例场次、线路和席位同事务提交，重复导入返回 `imported: false` 并保留随后修改的线路和席位。首次导入遇到现存场号返回 `show_exists` 并以非零状态退出。服务重开时指定同一个 `--db`。

## HTTP 接口

POST 发送 UTF-8 JSON 对象。字段名固定，重名字段、无效 JSON 及非对象请求均被拒绝。请求体上限为 1 MiB，整数输入受 Python JSON 解析器的十进制数字长度限制。场次、发送、席位、发言者和请求号都是非空白字符串，按原字符串匹配。拍号是非负整数，正式位置从 1 起按成功发布顺序递增。以下请求可用于空库新场；若已导入样例，可直接从 `hebu` 的发拍开始。

| 方法和路径 | 请求示例 | 成功结果 |
| --- | --- | --- |
| `POST /shows` | `{"show":"studio","speakers":["jia","yi"]}` | 201，场号、固定名单和 `state: "open"` |
| `POST /routing` | `{"show":"studio","channels":[{"name":"bed","speaker":null,"enabled":true,"gain":1}]}` | 200，场号、`revision` 和完整 `channels`；带 `replay` 的回放线路另附来源回执 |
| `POST /seats/bind` | `{"show":"studio","seat":"headset","speaker":"jia"}` | 200，`show`、`seat` 和当前 `speaker` |
| `POST /air` | `{"show":"studio","tick":12,"samples":{"bed":70}}` | 201，`show`、`tick`、`position`、`revision`、`public` |
| `POST /monitor/listen` | `{"show":"studio","tick":12,"seat":"headset","request":"listen-1"}` | 200，原 `show`、`request`、`tick`、`seat`、`speaker`、`sample` 及 `receipt`，首执标识由场号和请求号组成 |
| `POST /shows/close` | `{"show":"studio"}` | 200，固定复盘。重投取回同一份复盘 |
| `GET /review?show=studio` | 一个 `show` 查询参数 | 200，`show`、`state`、`final_position`、`summary`、`program` 和 `receipts` |

线路每次提交非空完整清单。`speaker: null` 表示公共背景，其他归属必须是本场发言者。启用标志为布尔值，增益为有符号整数，可为零。允许一版线路内全部发送停用。已配置的停用发送可以省略样值，若提交仍须给整数。启用的每一路必须有显式整数样值，零样值有效。每路贡献为样值乘以增益，求和后才限幅到 `[-100,100]`。旧拍保存实际配置和当拍贡献，同拍重复发拍返回冲突。

新号领取同时校验正式拍和席位现任绑定，从当拍总贡献扣除该发言者全部有符号贡献后再限幅。之后更改线路不会改变旧拍，交席会改变未来新号领取所用的身份。原号同拍同席复领持久化的原首执，改拍或改席冲突。拍未正式播出或席位未绑定时，失败的请求号仍可重试。

`POST /routing` 可在普通字段外只多带一个 `replay: {"source_tick": n}` 来启用回放：来源须为本场已正式播出且自身未使用回放的普通拍，找不到原拍返回 404 `tick_not_published`，原拍本身是回放拍返回 409 `source_tick_is_replay`，遭拒时生效线路不变。回放启用、发拍、返听、削峰归属口径与复盘字段的完整契约见 `REPLAY.md`。全服务统一口径标识为 `hebu-proportional-retain-v1`：仅与限幅方向同号的组按绝对原值比例向零削减，先整商取整、余数按固定组序（背景、首位发言者、次位发言者）补一，三组保留值之和恒等于原拍公值。

收场后拒绝新发拍，原已播拍仍可办理历史首领。复盘的 `program` 按播出位置排序并附实际线路配置，`receipts` 按播出位置与请求号排序，只含收场时已有的首执。`summary.tick_count` 含正式零值拍，`summary.peak` 为公共样值绝对峰值。空场的 `final_position` 和 `peak` 为 `null`。闭场后产生的新首执仍可按原号复领。

业务错误返回 JSON `error` 和 `message`。400 包括 `invalid_fields`、`invalid_roster`、`invalid_identifier`、`invalid_tick`、`invalid_channels`、`duplicate_channel`、`unknown_speaker`、`invalid_group`、`invalid_gain`、`invalid_samples`、`invalid_sample`、`unknown_channel`、`missing_samples` 及请求体解析错误。404 包括 `show_not_found`、`tick_not_published`、`seat_unbound` 和 `route_not_found`。409 包括 `show_exists`、`no_routing`、`tick_exists`、`show_closed`、`show_not_closed`、`receipt_conflict` 和 `source_tick_is_replay`。超长请求为 413 `body_too_large`，SQLite 操作失败为 500 `storage_error`。写请求在响应前完成提交，遭拒的写事务回滚。
