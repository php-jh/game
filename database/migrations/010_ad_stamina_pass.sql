USE fruit_game;

ALTER TABLE players
  ADD COLUMN stamina_unlimited_until DATETIME NULL;

CREATE TABLE IF NOT EXISTS ad_stamina_pass_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  provider_reward_id VARCHAR(128) NOT NULL,
  granted_minutes SMALLINT UNSIGNED NOT NULL,
  starts_at DATETIME NOT NULL,
  ends_at DATETIME NOT NULL,
  status ENUM('verified','rejected') NOT NULL DEFAULT 'verified',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_ad_stamina_provider_reward (provider_reward_id),
  KEY idx_ad_stamina_player_created (player_id, created_at),
  KEY idx_ad_stamina_player_until (player_id, ends_at),
  CONSTRAINT fk_ad_stamina_player FOREIGN KEY (player_id) REFERENCES players(id)
) ENGINE=InnoDB;

INSERT INTO app_settings (setting_key, setting_value)
VALUES ('ad_stamina_pass', JSON_OBJECT('enabled', true, 'reward_minutes', 60, 'daily_limit', 3, 'ad_unit_id', ''))
ON DUPLICATE KEY UPDATE setting_key=VALUES(setting_key);
