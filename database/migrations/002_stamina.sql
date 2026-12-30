USE fruit_game;

ALTER TABLE players
  ADD COLUMN stamina_balance INT UNSIGNED NOT NULL DEFAULT 100;

ALTER TABLE game_sessions
  ADD COLUMN used_free_play TINYINT(1) NOT NULL DEFAULT 0,
  ADD COLUMN paid_stamina_cost INT UNSIGNED NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS daily_play_stats (
  player_id BIGINT UNSIGNED NOT NULL,
  play_date DATE NOT NULL,
  free_plays_used INT UNSIGNED NOT NULL DEFAULT 0,
  total_plays INT UNSIGNED NOT NULL DEFAULT 0,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (player_id, play_date),
  CONSTRAINT fk_daily_stats_player FOREIGN KEY (player_id) REFERENCES players(id)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS stamina_products (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(32) NOT NULL,
  title VARCHAR(80) NOT NULL,
  stamina_amount INT UNSIGNED NOT NULL,
  price_fen INT UNSIGNED NOT NULL,
  status ENUM('active','inactive') NOT NULL DEFAULT 'active',
  sort_order INT NOT NULL DEFAULT 0,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_stamina_product_code (code),
  KEY idx_stamina_product_status_sort (status, sort_order)
 ) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS stamina_ledger (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  amount INT NOT NULL,
  balance_after INT UNSIGNED NOT NULL,
  event_type ENUM('purchase','consumption','refund','admin_adjustment') NOT NULL,
  reference_no VARCHAR(64) NOT NULL,
  note VARCHAR(255) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_stamina_ledger_event_ref (event_type, reference_no),
  KEY idx_stamina_ledger_player_created (player_id, created_at),
  CONSTRAINT fk_stamina_ledger_player FOREIGN KEY (player_id) REFERENCES players(id)
 ) ENGINE=InnoDB;


INSERT INTO stamina_products (code, title, stamina_amount, price_fen, sort_order)
VALUES ('stamina_10', '体力补充包', 10, 100, 10), ('stamina_35', '畅玩体力包', 35, 300, 20)
ON DUPLICATE KEY UPDATE code=VALUES(code);

UPDATE app_settings
SET setting_value=JSON_SET(setting_value, '$.daily_free_plays', 10, '$.stamina_per_game', 1)
WHERE setting_key='game_rules';
