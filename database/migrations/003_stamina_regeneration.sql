USE fruit_game;

ALTER TABLE players MODIFY stamina_balance INT UNSIGNED NOT NULL DEFAULT 100;
ALTER TABLE players ADD COLUMN stamina_updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP;

UPDATE app_settings
SET setting_value=JSON_REMOVE(
  JSON_SET(setting_value,
    '$.initial_stamina', 100,
    '$.max_stamina', 100,
    '$.stamina_regen_amount', 10,
    '$.stamina_regen_interval_hours', 1,
    '$.stamina_per_game', 10
  ),
  '$.daily_free_plays'
)
WHERE setting_key='game_rules';
