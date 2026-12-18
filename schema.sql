PRAGMA foreign_keys = ON;
CREATE TABLE store(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE supplier(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, lead_days INTEGER NOT NULL CHECK(lead_days BETWEEN 1 AND 10));
CREATE TABLE sku(id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, department TEXT NOT NULL,
  supplier_id TEXT NOT NULL REFERENCES supplier(id), pack INTEGER NOT NULL CHECK(pack>0), sparse INTEGER NOT NULL CHECK(sparse IN (0,1)));
CREATE TABLE assortment(store_id TEXT REFERENCES store(id), sku_id TEXT REFERENCES sku(id),
  PRIMARY KEY(store_id,sku_id)) WITHOUT ROWID;
CREATE TABLE daily_stock(
  store_id TEXT NOT NULL, sku_id TEXT NOT NULL, day TEXT NOT NULL CHECK(length(day)=10),
  available INTEGER NOT NULL CHECK(available>=0), sold INTEGER NOT NULL CHECK(sold BETWEEN 0 AND available),
  promo INTEGER NOT NULL CHECK(promo IN (0,1)),
  PRIMARY KEY(store_id,sku_id,day), FOREIGN KEY(store_id,sku_id) REFERENCES assortment(store_id,sku_id)
) WITHOUT ROWID;
CREATE TABLE snapshot(
  store_id TEXT NOT NULL, sku_id TEXT NOT NULL, on_hand INTEGER NOT NULL CHECK(on_hand>=0),
  inbound INTEGER NOT NULL CHECK(inbound>=0), eta_days INTEGER NOT NULL CHECK(eta_days BETWEEN 1 AND 10),
  PRIMARY KEY(store_id,sku_id), FOREIGN KEY(store_id,sku_id) REFERENCES assortment(store_id,sku_id)
) WITHOUT ROWID;
CREATE VIEW signal AS SELECT *, (sold=available) AS censored FROM daily_stock;
CREATE VIEW planning_keys AS SELECT store.id store_id,store.name store,sku.id sku_id,sku.name sku,
  sku.department,sku.sparse,sku.pack,supplier.name supplier,supplier.lead_days,snapshot.on_hand,snapshot.inbound,snapshot.eta_days
  FROM assortment JOIN store ON assortment.store_id=store.id JOIN sku ON assortment.sku_id=sku.id
  JOIN supplier ON sku.supplier_id=supplier.id LEFT JOIN snapshot USING(store_id,sku_id);
