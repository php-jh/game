USE fruit_game;

ALTER TABLE payment_orders DROP FOREIGN KEY fk_orders_product;
ALTER TABLE payment_orders
  ADD CONSTRAINT fk_orders_stamina_product FOREIGN KEY (product_id) REFERENCES stamina_products(id);
