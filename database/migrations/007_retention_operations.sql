USE fruit_game;

CREATE TABLE IF NOT EXISTS daily_checkins (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  checkin_date DATE NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_daily_checkin_player_date (player_id,checkin_date),
  CONSTRAINT fk_daily_checkin_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_daily_checkin_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS daily_task_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  task_date DATE NOT NULL,
  task_code VARCHAR(32) NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  claimed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_daily_task_claim (player_id,task_date,task_code),
  CONSTRAINT fk_task_claim_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_task_claim_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS player_deletion_requests (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  status ENUM('pending','completed','cancelled') NOT NULL DEFAULT 'pending',
  requested_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  completed_at TIMESTAMP NULL,
  UNIQUE KEY uq_player_deletion_request (player_id,status),
  CONSTRAINT fk_deletion_player FOREIGN KEY (player_id) REFERENCES players(id)
) ENGINE=InnoDB;

ALTER TABLE payment_orders
  ADD COLUMN prepay_id VARCHAR(128) NULL;

INSERT INTO app_settings (setting_key,setting_value) VALUES
('retention_rewards', JSON_OBJECT('checkin_item','hammer','checkin_quantity',1,'task_play_item','bomb','task_play_quantity',1,'task_score_item','freeze','task_score_quantity',1))
ON DUPLICATE KEY UPDATE setting_key=VALUES(setting_key);
