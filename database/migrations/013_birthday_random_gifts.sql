USE fruit_game;

ALTER TABLE players
  ADD COLUMN birthday_mmdd CHAR(5) NULL;

ALTER TABLE game_events
  ADD COLUMN reward_pool JSON NULL;

CREATE TABLE IF NOT EXISTS birthday_gift_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  reward_year SMALLINT UNSIGNED NOT NULL,
  birthday_mmdd CHAR(5) NOT NULL,
  reward_items JSON NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_birthday_player_year (player_id,reward_year),
  CONSTRAINT fk_birthday_gift_player FOREIGN KEY (player_id) REFERENCES players(id)
) ENGINE=InnoDB;

ALTER TABLE powerup_ledger
  MODIFY COLUMN event_type ENUM('event_reward','consumption','admin_adjustment','purchase','friend_daily_reward','birthday_reward') NOT NULL;

INSERT INTO app_settings (setting_key,setting_value) VALUES
('birthday_gift_pool',JSON_OBJECT('packages',JSON_ARRAY(
  JSON_OBJECT('items',JSON_ARRAY(JSON_OBJECT('item_code','hammer','quantity',2),JSON_OBJECT('item_code','bomb','quantity',1))),
  JSON_OBJECT('items',JSON_ARRAY(JSON_OBJECT('item_code','freeze','quantity',2),JSON_OBJECT('item_code','hammer','quantity',1))),
  JSON_OBJECT('items',JSON_ARRAY(JSON_OBJECT('item_code','bomb','quantity',2),JSON_OBJECT('item_code','freeze','quantity',1)))
)))
ON DUPLICATE KEY UPDATE setting_key=VALUES(setting_key);
