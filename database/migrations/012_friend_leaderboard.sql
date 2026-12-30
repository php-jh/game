USE fruit_game;

ALTER TABLE players
  ADD COLUMN friend_code CHAR(12) NULL,
  ADD UNIQUE KEY uq_players_friend_code (friend_code);

CREATE TABLE IF NOT EXISTS player_friendships (
  player_low_id BIGINT UNSIGNED NOT NULL,
  player_high_id BIGINT UNSIGNED NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (player_low_id,player_high_id),
  CONSTRAINT fk_friendship_low FOREIGN KEY (player_low_id) REFERENCES players(id),
  CONSTRAINT fk_friendship_high FOREIGN KEY (player_high_id) REFERENCES players(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS friend_daily_rewards (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  reward_date DATE NOT NULL,
  reward_items JSON NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_friend_daily_reward (player_id,reward_date),
  CONSTRAINT fk_friend_daily_reward_player FOREIGN KEY (player_id) REFERENCES players(id)
) ENGINE=InnoDB;

ALTER TABLE powerup_ledger
  MODIFY COLUMN event_type ENUM('event_reward','consumption','admin_adjustment','purchase','friend_daily_reward') NOT NULL;

INSERT INTO app_settings (setting_key,setting_value) VALUES
('friend_daily_reward',JSON_OBJECT('items',JSON_ARRAY(JSON_OBJECT('item_code','hammer','quantity',2),JSON_OBJECT('item_code','bomb','quantity',1),JSON_OBJECT('item_code','freeze','quantity',1))))
ON DUPLICATE KEY UPDATE setting_key=VALUES(setting_key);
