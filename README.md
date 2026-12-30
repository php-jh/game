# 果果碰碰乐

当前工作区包含 Vue 网页版玩法原型、Vue 运营后台和 Flask + MySQL API。目标平台按微信小程序规划。

## 目录

- `src/` 网页版游戏原型
- `miniapp/` uni-app 微信小程序版源码，构建后可导入微信开发者工具
- `admin/` 运营管理后台，可编辑步数礼包价格、步数数量、上下架状态、广告复活参数和游戏规则
- `server/` Flask API，含管理员鉴权、公开配置、商品管理、微信登录入口和统计接口
- `database/schema.sql` MySQL 数据库结构（兼容 5.7.26+）
- `docker-compose.yml` 本地 MySQL 8 服务定义

## 本地开发

1. 按 `database/schema.sql` 初始化 MySQL，然后依次执行 `database/migrations/002_stamina.sql`、`003_stamina_regeneration.sql`、`004_orders_use_stamina_products.sql`、`005_convert_innodb.sql`、`006_powerup_events.sql`、`007_retention_operations.sql` 和 `008_first_charge_gift.sql`。
2. 复制 `server/.env.example` 为 `server/.env`，设置数据库连接和强密码。
3. 创建本机 conda 环境并安装 Flask 依赖，参考 [server/README.md](D:\work\python\game\server\README.md)。
4. 在 `admin` 目录运行 `npm install`、`npm run dev`。后台默认打开 `http://localhost:5174`。
5. `admin` 登录使用 `server/.env` 中的 `ADMIN_USERNAME` 和 `ADMIN_PASSWORD`。首次启动 API 时会初始化管理员。

体力规则默认是每局开始扣 10 点、体力上限 100、每小时恢复 10 点。满体力可玩 10 把，通关不会再次扣体力。首充礼包售价 6 元，默认赠送 60 点体力、5 个锤子、3 个炸弹和 3 个冰冻道具，每个账号仅限成功购买一次。运营后台可配置体力礼包和签到/任务奖励、创建送道具活动、查看排行榜和道具流水，并给玩家补发或扣除道具。玩家领取记录和库存保存在 MySQL。小程序还提供隐私说明和账号注销申请；后台确认后会清除游戏与道具数据并匿名化订单关联。

## 商业化状态

数据库和管理后台支持配置礼包、价格、广告位、签到/任务奖励和游戏规则。Flask 支持微信支付 v3 JSAPI 下单、回调验签与服务端到账；配置商户证书、API v3 密钥、AppID、通知地址后才会启用。未配置时会明确拒绝真实订单。激励广告播放和奖励的微信广告 SDK 仍需广告位 ID 与小程序后台开通配置。

小程序源代码在 `miniapp/`，运行 `npm run build:mp-weixin` 可生成微信开发者工具工程包。上线还需要填写 AppID、合法 HTTPS 域名、微信支付商户配置和广告位 ID。支付私钥和 API v3 密钥只能放在服务端。隐私说明页面需要补齐实际运营主体、联系方式、保存期限和第三方服务商信息后再提交审核。

注意，当前 uni-app 构建依赖的 npm 审计报告有多项已知告警。虽然构建成功，正式发布前需要先升级到已修复且兼容的依赖版本并重新审计。
