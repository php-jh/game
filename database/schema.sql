-- Fruit game schema (MySQL 5.7.26+)
CREATE DATABASE IF NOT EXISTS fruit_game DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE fruit_game;

CREATE TABLE IF NOT EXISTS players (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  openid VARCHAR(64) NOT NULL,
  unionid VARCHAR(64) NULL,
  nickname VARCHAR(64) NULL,
  avatar_url VARCHAR(512) NULL,
  status ENUM('active','blocked') NOT NULL DEFAULT 'active',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_players_openid (openid),
  KEY idx_players_created (created_at)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS admin_users (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(64) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('owner','operator','viewer') NOT NULL DEFAULT 'operator',
  status ENUM('active','disabled') NOT NULL DEFAULT 'active',
  last_login_at TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_admin_username (username)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS step_products (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(32) NOT NULL,
  title VARCHAR(80) NOT NULL,
  step_count INT UNSIGNED NOT NULL,
  price_fen INT UNSIGNED NOT NULL,
  status ENUM('active','inactive') NOT NULL DEFAULT 'active',
  sort_order INT NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_product_code (code),
  KEY idx_product_status_sort (status, sort_order)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS game_sessions (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  session_no CHAR(36) NOT NULL,
  player_id BIGINT UNSIGNED NOT NULL,
  score INT UNSIGNED NOT NULL DEFAULT 0,
  steps_used INT UNSIGNED NOT NULL DEFAULT 0,
  revived_by_ad TINYINT(1) NOT NULL DEFAULT 0,
  started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  ended_at TIMESTAMP NULL,
  UNIQUE KEY uq_session_no (session_no),
  KEY idx_sessions_player_started (player_id, started_at),
  CONSTRAINT fk_sessions_player FOREIGN KEY (player_id) REFERENCES players(id)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS payment_orders (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  order_no VARCHAR(40) NOT NULL,
  player_id BIGINT UNSIGNED NOT NULL,
  product_id BIGINT UNSIGNED NOT NULL,
  product_title_snapshot VARCHAR(80) NOT NULL,
  step_count_snapshot INT UNSIGNED NOT NULL,
  amount_fen INT UNSIGNED NOT NULL,
  status ENUM('pending','paid','closed','refunded','failed') NOT NULL DEFAULT 'pending',
  wx_transaction_id VARCHAR(64) NULL,
  paid_at TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_order_no (order_no),
  UNIQUE KEY uq_wx_transaction_id (wx_transaction_id),
  KEY idx_orders_player_created (player_id, created_at),
  KEY idx_orders_status_created (status, created_at),
  CONSTRAINT fk_orders_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_orders_product FOREIGN KEY (product_id) REFERENCES step_products(id)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS step_ledger (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  amount INT NOT NULL,
  balance_after INT UNSIGNED NOT NULL,
  event_type ENUM('purchase','rewarded_ad','admin_adjustment','consumption','refund') NOT NULL,
  reference_no VARCHAR(64) NOT NULL,
  note VARCHAR(255) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_ledger_event_ref (event_type, reference_no),
  KEY idx_ledger_player_created (player_id, created_at),
  CONSTRAINT fk_ledger_player FOREIGN KEY (player_id) REFERENCES players(id)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ad_reward_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  session_id BIGINT UNSIGNED NOT NULL,
  provider VARCHAR(32) NOT NULL DEFAULT 'wechat',
  provider_reward_id VARCHAR(128) NULL,
  reward_steps INT UNSIGNED NOT NULL,
  status ENUM('pending','verified','rejected') NOT NULL DEFAULT 'pending',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  verified_at TIMESTAMP NULL,
  UNIQUE KEY uq_ad_provider_reward (provider, provider_reward_id),
  KEY idx_ad_player_created (player_id, created_at),
  CONSTRAINT fk_ad_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_ad_session FOREIGN KEY (session_id) REFERENCES game_sessions(id)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS app_settings (
  setting_key VARCHAR(64) NOT NULL PRIMARY KEY,
  setting_value JSON NOT NULL,
  updated_by BIGINT UNSIGNED NULL,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_settings_admin FOREIGN KEY (updated_by) REFERENCES admin_users(id)
 ) ENGINE=InnoDB;

INSERT INTO step_products (code, title, step_count, price_fen, sort_order)
VALUES ('steps_10', '轻松补给', 10, 100, 10), ('steps_35', '畅玩补给', 35, 300, 20)
ON DUPLICATE KEY UPDATE code = VALUES(code);

INSERT INTO app_settings (setting_key, setting_value) VALUES
('ad_revive', JSON_OBJECT('enabled', true, 'reward_steps', 5, 'daily_limit', 3)),
('game_rules', JSON_OBJECT('initial_steps', 25, 'revive_limit_per_round', 1))
ON DUPLICATE KEY UPDATE setting_key = VALUES(setting_key);
