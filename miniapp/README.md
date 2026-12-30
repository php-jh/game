# 微信小程序客户端

使用 uni-app + Vue 3。微信开发者工具导入 `dist/build/mp-weixin` 目录进行预览。

## 构建

```powershell
npm install
npm run build:mp-weixin
```

## 发布前需要配置

1. 在 `src/manifest.json` 的 `mp-weixin.appid` 填入真实小程序 AppID。
2. 在 `src/config.js` 把 API 地址改成已备案的 HTTPS 域名，并将域名配置到小程序后台的 request 合法域名。
3. 微信开发者工具里真机测试 canvas、触控和屏幕尺寸后再上传审核。
4. 后台商品可读，真实支付暂未接入。支付需要商户号、证书/APIv3 密钥、下单和通知验签实现。
5. 广告复活入口目前提示待配置。绑定广告位并完成奖励校验后才应发放步数。

本次 `npm audit` 对 DCloud/uni-app 构建链报告 45 项依赖告警，其中 1 项 critical。虽然小程序编译成功，当前依赖树不应直接作为生产构建链使用。发布前要升级到已修复的兼容工具链并重新编译、复查审计报告。
