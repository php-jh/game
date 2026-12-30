USE fruit_game;

CREATE TABLE IF NOT EXISTS powerup_catalog (
  code VARCHAR(32) NOT NULL PRIMARY KEY,
  title VARCHAR(80) NOT NULL,
  description VARCHAR(255) NOT NULL,
  icon VARCHAR(16) NOT NULL,
  status ENUM('active','inactive') NOT NULL DEFAULT 'active',
  sort_order INT NOT NULL DEFAULT 0
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS player_powerups (
  player_id BIGINT UNSIGNED NOT NULL,
  item_code VARCHAR(32) NOT NULL,
  quantity INT UNSIGNED NOT NULL DEFAULT 0,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (player_id,item_code),
  CONSTRAINT fk_inventory_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_inventory_item FOREIGN KEY (item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS game_events (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(40) NOT NULL,
  title VARCHAR(100) NOT NULL,
  description VARCHAR(255) NOT NULL,
  starts_at DATETIME NOT NULL,
  ends_at DATETIME NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  claim_mode ENUM('once','daily') NOT NULL DEFAULT 'once',
  status ENUM('active','inactive') NOT NULL DEFAULT 'active',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_game_event_code (code),
  KEY idx_game_event_active_dates (status,starts_at,ends_at),
  CONSTRAINT fk_event_reward_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS event_claims (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  event_id BIGINT UNSIGNED NOT NULL,
  claim_date DATE NOT NULL,
  reward_item_code VARCHAR(32) NOT NULL,
  reward_quantity INT UNSIGNED NOT NULL,
  claimed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_event_player_day (event_id,player_id,claim_date),
  KEY idx_event_claims_player (player_id,claimed_at),
  CONSTRAINT fk_event_claim_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_event_claim_event FOREIGN KEY (event_id) REFERENCES game_events(id),
  CONSTRAINT fk_event_claim_item FOREIGN KEY (reward_item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS powerup_ledger (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  player_id BIGINT UNSIGNED NOT NULL,
  item_code VARCHAR(32) NOT NULL,
  delta INT NOT NULL,
  balance_after INT UNSIGNED NOT NULL,
  event_type ENUM('event_reward','consumption','admin_adjustment','purchase') NOT NULL,
  reference_no VARCHAR(64) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_powerup_event_ref (event_type,reference_no),
  KEY idx_powerup_ledger_player (player_id,created_at),
  CONSTRAINT fk_powerup_ledger_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_powerup_ledger_item FOREIGN KEY (item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

INSERT INTO powerup_catalog (code,title,description,icon,sort_order) VALUES
('hammer','锤子','敲掉一个水果','🔨',10),
('bomb','炸弹','清除目标附近的水果','💣',20),
('freeze','冰冻','冻结水果下落 5 秒','❄️',30)
ON DUPLICATE KEY UPDATE title=VALUES(title),description=VALUES(description),icon=VALUES(icon);

INSERT INTO game_events (code,title,description,starts_at,ends_at,reward_item_code,reward_quantity,claim_mode,status) VALUES
('welcome_powerups','新手见面礼','首次领取锤子道具，熟悉游戏玩法','2026-01-01 00:00:00','2099-12-31 23:59:59','hammer',3,'once','active'),
('daily_powerup_gift','每日道具礼','每天可领取一个炸弹道具','2026-01-01 00:00:00','2099-12-31 23:59:59','bomb',1,'daily','active')
ON DUPLICATE KEY UPDATE title=VALUES(title),description=VALUES(description),reward_item_code=VALUES(reward_item_code),reward_quantity=VALUES(reward_quantity),claim_mode=VALUES(claim_mode),status=VALUES(status);
