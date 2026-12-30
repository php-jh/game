USE fruit_game;

ALTER TABLE game_sessions
  ADD COLUMN max_fruit_level TINYINT UNSIGNED NOT NULL DEFAULT 0,
  ADD COLUMN review_status ENUM('normal','flagged','approved','rejected') NOT NULL DEFAULT 'normal',
  ADD COLUMN review_reason VARCHAR(255) NULL,
  ADD COLUMN reviewed_by BIGINT UNSIGNED NULL,
  ADD COLUMN reviewed_at TIMESTAMP NULL,
  ADD CONSTRAINT fk_session_review_admin FOREIGN KEY (reviewed_by) REFERENCES admin_users(id),
  ADD KEY idx_session_review (review_status,ended_at);

CREATE TABLE IF NOT EXISTS player_achievement_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  achievement_code VARCHAR(40) NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_player_achievement (player_id,achievement_code),
  CONSTRAINT fk_achievement_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_achievement_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS daily_challenge_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  challenge_date DATE NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_daily_challenge_player (player_id,challenge_date),
  CONSTRAINT fk_challenge_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_challenge_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS redeem_codes (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(32) NOT NULL,
  title VARCHAR(100) NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  max_claims INT UNSIGNED NOT NULL DEFAULT 0,
  claim_count INT UNSIGNED NOT NULL DEFAULT 0,
  starts_at DATETIME NOT NULL,
  ends_at DATETIME NOT NULL,
  status ENUM('active','inactive') NOT NULL DEFAULT 'active',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_redeem_code (code),
  CONSTRAINT fk_redeem_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS redeem_code_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code_id BIGINT UNSIGNED NOT NULL,
  player_id BIGINT UNSIGNED NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_redeem_code_player (code_id,player_id),
  CONSTRAINT fk_redeem_claim_code FOREIGN KEY (code_id) REFERENCES redeem_codes(id),
  CONSTRAINT fk_redeem_claim_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_redeem_claim_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS game_announcements (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(120) NOT NULL,
  body TEXT NOT NULL,
  status ENUM('active','inactive') NOT NULL DEFAULT 'active',
  starts_at DATETIME NOT NULL,
  ends_at DATETIME NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_announcement_status_date (status,starts_at,ends_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS support_tickets (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  message VARCHAR(2000) NOT NULL,
  attachment_path VARCHAR(255) NULL,
  attachment_name VARCHAR(255) NULL,
  status ENUM('open','in_progress','resolved') NOT NULL DEFAULT 'open',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_support_status_created (status,created_at),
  CONSTRAINT fk_support_player FOREIGN KEY (player_id) REFERENCES players(id)
) ENGINE=InnoDB;

ALTER TABLE powerup_ledger
  MODIFY COLUMN event_type ENUM('event_reward','consumption','admin_adjustment','purchase','friend_daily_reward','birthday_reward','achievement_reward','challenge_reward','redeem_reward') NOT NULL;

INSERT INTO app_settings (setting_key,setting_value) VALUES
('daily_challenge',JSON_OBJECT('score_target',1000,'reward_item','freeze','reward_quantity',1))
ON DUPLICATE KEY UPDATE setting_key=VALUES(setting_key);
