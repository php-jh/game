# Linux deployment layout

The Nginx site serves the web game at `https://game.nihao365.cn/`, the admin at `https://game.nihao365.cn/admin/`, and forwards `/api/` to Flask on `127.0.0.1:8080`.

Copy the contents of the root `dist/` directory to `/home/wwwroot/game/web/`. Copy the contents of `admin/dist/` to `/home/wwwroot/game/admin/`. Keep the Flask project in `/home/wwwroot/game/server/`, including its persistent `uploads/support/` directory. Do not expose the `server/` directory as a static Nginx path.

Before building, the production env files in `admin/.env.production` and `miniapp/.env.production` set the API base to the domain above. Build the admin with `npm run build` from `admin/`. Build the web game with `npm run build` from the repository root. Build the mini program with `npm run build:mp-weixin` from `miniapp/`, then upload it through WeChat DevTools.

Install Miniconda to `/opt/miniconda3` and create the `fruit-game` environment with Python 3.12. Install `server/requirements.txt` into that environment, create the production `.env`, and apply `database/schema.sql` followed by migrations 002 through 014. Use the included `fruit-game-api.service`. Create the `web/` and `admin/` directories before copying build output.

Copy `nginx-game.conf` to `/etc/nginx/conf.d/game.nihao365.cn.conf`, then run `sudo nginx -t` and `sudo systemctl reload nginx`. This file starts with HTTP so Certbot can issue a certificate. After the DNS A record points to the server and ports 80/443 are open, run `sudo certbot --nginx -d game.nihao365.cn` to enable HTTPS and redirect HTTP.

Set `ADMIN_ORIGIN=https://game.nihao365.cn` and `WECHAT_PAY_NOTIFY_URL=https://game.nihao365.cn/api/payments/wechat/notify` in the production `server/.env`. Keep MySQL bound to localhost, use a production-only database user and strong secrets, and run Flask behind Gunicorn through a systemd service. The WeChat mini-program request and upload-file legal domains must both include `https://game.nihao365.cn`.
