# Flask API 服务

Python Flask + MySQL。推荐用本机 conda 环境 `fruit-game` 运行。

```powershell
conda create -n fruit-game python=3.12 -y
conda run -n fruit-game pip install -r requirements.txt
conda run -n fruit-game python app.py
```

先执行 `database/schema.sql`，再按顺序执行 `database/migrations/002_stamina.sql` 到 `014_growth_features.sql`。可用 `conda run -n fruit-game python migrate.py ../database/migrations/014_growth_features.sql` 执行单个迁移。需要 `server/.env` 配置数据库和管理员信息。微信支付需配置 AppID、商户号、商户私钥路径、商户证书序列号、平台证书路径、API v3 密钥和 HTTPS 通知地址；具体变量见 `.env.example`。服务默认监听 `127.0.0.1:8080`。Vue 后台默认运行于 `http://localhost:5174`。

接口包含管理员登录限流与安全审计、玩家订单状态查询和退款申请、退款处理留档、体力商品编辑、节日随机奖池、好友日榜、生日随机礼包、成就与水果图鉴、每日挑战、兑换码、游戏公告、带截图客服反馈、运营指标和异常成绩复核。好友日榜以 UTC 日期统计，次日由昨日第一名领取一次礼包；生日信息仅保存月日并可清除；生日礼包池通过 `app_settings.birthday_gift_pool` 配置。异常高分会暂时排除出榜，管理员通过后恢复显示。反馈截图保存在 `server/uploads/support/`，该目录已加入忽略文件且只通过管理员鉴权接口读取。首充订单在支付成功回调中一次性发放体力和道具；支付通知验签并按订单锁定处理，重复通知不会重复发放。退款处理页记录处理结果，管理员需要先在微信商户平台实际完成退款，再填写微信退款单号；后台登记不会代替微信发起退款。

## 备份与恢复

在 Windows 机器装好 MySQL `mysqldump` 并加入 PATH 后，手动运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\backup_mysql.ps1
```

默认保留 14 天备份，文件放在 `server/backups/`（已忽略，不进入 Git）。可以在 Windows 任务计划程序中每天运行该命令，并把备份复制到另一台受控机器或加密云盘。恢复前先确认目标库，下面的命令会覆盖目标库现有数据：

可用下面的命令创建每天凌晨 2 点运行的当前 Windows 用户计划任务（任务计划程序中可修改时间或删除任务）：

```powershell
powershell -ExecutionPolicy Bypass -File .\install_backup_task.ps1
```

```powershell
$env:MYSQL_PWD = '数据库密码'
cmd /c "mysql --host=127.0.0.1 --user=fruit_app fruit_game < .\backups\fruit_game-YYYYMMDD-HHMMSS.sql"
Remove-Item Env:\MYSQL_PWD
```

上线前应把备份恢复到独立的临时数据库做一次恢复演练，不要直接对线上库试恢复。备份文件含玩家和订单数据，必须加密并限制访问。

## 小范围试运营

后台“广告与规则”中的“灰度发布与维护开关”可维护体验玩家 ID 和 0–100% 固定灰度比例。默认关闭限制。开启后，名单玩家始终可开局；其他玩家按稳定分桶比例开放。建议先配置小比例和体验玩家名单，核对登录、支付、广告奖励、体力流水与备份恢复后，再逐步扩大。

服务端增加管理员登录失败限速、登录事件记录和后台写操作审计。生产环境仍应部署在 HTTPS 反向代理之后，使用独立低权限数据库账号，配置网络防火墙，并用正式微信账号完成真机支付和广告验证。

小程序还提供限时免体力：每完整观看 1 条激励广告可获 60 分钟免体力，每日最多 3 条并可延长时长；后台可调整时长、次数和广告位。该时段只免除每局体力消耗，不改变道具、步数与对局记录。奖励由小程序播放完成回调触发，仍需真机验证并按微信广告正式凭证能力加固。

## 接广告主投放

后台“广告投放”支持运营人员登记广告主、创意、目标小程序、排期、合同金额和曝光上限；小程序首页展示赞助卡片并统计展示与点击。广告合同与结算当前线下处理，后台展示数不是微信流量主结算数。每个目标小程序 AppID 需加入 miniapp/manifest.json 的 navigateToMiniProgramAppIdList 并重新构建提审；素材图片域名需加入小程序合法下载域名。微信流量主广告仍需在微信公众平台开通并使用微信分配的广告位 ID。
