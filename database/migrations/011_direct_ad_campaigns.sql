USE fruit_game;

CREATE TABLE IF NOT EXISTS ad_campaigns (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  advertiser_name VARCHAR(120) NOT NULL,
  campaign_name VARCHAR(120) NOT NULL,
  placement VARCHAR(48) NOT NULL DEFAULT 'home_sponsor',
  creative_title VARCHAR(120) NOT NULL,
  creative_text VARCHAR(255) NOT NULL DEFAULT '',
  image_url VARCHAR(1024) NULL,
  target_app_id VARCHAR(64) NOT NULL,
  target_path VARCHAR(512) NOT NULL DEFAULT '',
  contracted_amount_fen INT UNSIGNED NOT NULL DEFAULT 0,
  impression_limit INT UNSIGNED NOT NULL DEFAULT 0,
  impressions INT UNSIGNED NOT NULL DEFAULT 0,
  clicks INT UNSIGNED NOT NULL DEFAULT 0,
  status ENUM('draft','active','paused','ended') NOT NULL DEFAULT 'draft',
  starts_at DATETIME NOT NULL,
  ends_at DATETIME NOT NULL,
  created_by BIGINT UNSIGNED NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_ad_campaign_delivery (placement,status,starts_at,ends_at),
  CONSTRAINT fk_ad_campaign_admin FOREIGN KEY (created_by) REFERENCES admin_users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ad_campaign_deliveries (
  delivery_id CHAR(36) NOT NULL PRIMARY KEY,
  campaign_id BIGINT UNSIGNED NOT NULL,
  shown_at DATETIME NULL,
  clicked_at DATETIME NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_ad_delivery_campaign (campaign_id,created_at),
  CONSTRAINT fk_ad_delivery_campaign FOREIGN KEY (campaign_id) REFERENCES ad_campaigns(id)
) ENGINE=InnoDB;
