USE fruit_game;

CREATE TABLE IF NOT EXISTS admin_login_events (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(64) NOT NULL,
  remote_addr VARCHAR(64) NOT NULL,
  succeeded TINYINT(1) NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_admin_login_ip_time (remote_addr, created_at),
  KEY idx_admin_login_user_time (username, created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS admin_audit_logs (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  admin_id BIGINT UNSIGNED NULL,
  method VARCHAR(10) NOT NULL,
  endpoint VARCHAR(255) NOT NULL,
  status_code SMALLINT UNSIGNED NOT NULL,
  remote_addr VARCHAR(64) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_admin_audit_created (created_at),
  KEY idx_admin_audit_actor_time (admin_id, created_at),
  CONSTRAINT fk_admin_audit_actor FOREIGN KEY (admin_id) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS payment_refund_records (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  order_id BIGINT UNSIGNED NOT NULL,
  requested_by BIGINT UNSIGNED NULL,
  amount_fen INT UNSIGNED NOT NULL,
  reason VARCHAR(255) NOT NULL,
  status ENUM('requested','completed','rejected') NOT NULL DEFAULT 'requested',
  provider_refund_id VARCHAR(64) NULL,
  provider_reference VARCHAR(128) NULL,
  handled_by BIGINT UNSIGNED NULL,
  handled_at TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_refund_order (order_id),
  KEY idx_refund_status_created (status, created_at),
  CONSTRAINT fk_refund_order FOREIGN KEY (order_id) REFERENCES payment_orders(id),
  CONSTRAINT fk_refund_requester FOREIGN KEY (requested_by) REFERENCES players(id) ON DELETE SET NULL,
  CONSTRAINT fk_refund_handler FOREIGN KEY (handled_by) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT INTO app_settings (setting_key, setting_value)
VALUES ('release_controls', JSON_OBJECT('enabled', false, 'rollout_percent', 100, 'allowlist_player_ids', JSON_ARRAY(), 'maintenance_message', '游戏正在维护，请稍后再来。'))
ON DUPLICATE KEY UPDATE setting_key=VALUES(setting_key);
