USE fruit_game;

ALTER TABLE stamina_products
  ADD COLUMN is_first_charge TINYINT(1) NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS stamina_product_bonus_items (
  product_id BIGINT UNSIGNED NOT NULL,
  item_code VARCHAR(32) NOT NULL,
  quantity INT UNSIGNED NOT NULL,
  PRIMARY KEY (product_id,item_code),
  CONSTRAINT fk_product_bonus_product FOREIGN KEY (product_id) REFERENCES stamina_products(id),
  CONSTRAINT fk_product_bonus_item FOREIGN KEY (item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS payment_order_bonus_items (
  order_id BIGINT UNSIGNED NOT NULL,
  item_code VARCHAR(32) NOT NULL,
  quantity INT UNSIGNED NOT NULL,
  PRIMARY KEY (order_id,item_code),
  CONSTRAINT fk_order_bonus_order FOREIGN KEY (order_id) REFERENCES payment_orders(id),
  CONSTRAINT fk_order_bonus_item FOREIGN KEY (item_code) REFERENCES powerup_catalog(code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS first_charge_claims (
  player_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
  order_id BIGINT UNSIGNED NOT NULL,
  claimed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_first_charge_order (order_id),
  CONSTRAINT fk_first_charge_player FOREIGN KEY (player_id) REFERENCES players(id),
  CONSTRAINT fk_first_charge_order FOREIGN KEY (order_id) REFERENCES payment_orders(id)
) ENGINE=InnoDB;

INSERT INTO stamina_products (code,title,stamina_amount,price_fen,status,sort_order,is_first_charge)
VALUES ('first_charge_6','首充大礼包',60,600,'active',1,1)
ON DUPLICATE KEY UPDATE title=VALUES(title),stamina_amount=VALUES(stamina_amount),price_fen=600,status='active',is_first_charge=1;

INSERT INTO stamina_product_bonus_items (product_id,item_code,quantity)
SELECT p.id,v.item_code,v.quantity FROM stamina_products p
JOIN (SELECT 'hammer' AS item_code,5 AS quantity UNION ALL SELECT 'bomb',3 UNION ALL SELECT 'freeze',3) v
WHERE p.code='first_charge_6'
ON DUPLICATE KEY UPDATE quantity=VALUES(quantity);
