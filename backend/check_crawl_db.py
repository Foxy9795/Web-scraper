import sqlite3

conn = sqlite3.connect('pricehound.db')
c = conn.cursor()
c.execute('SELECT count(*) FROM products')
print('Products in DB:', c.fetchone()[0])
c.execute('SELECT count(*) FROM store_products')
print('StoreProducts in DB:', c.fetchone()[0])
c.execute("SELECT count(*) FROM stores WHERE status = 'SUPPORTED'")
print('Supported Stores in DB:', c.fetchone()[0])
c.execute('''
    SELECT s.name, p.title, sp.current_price, sp.currency, sp.scrape_layer_used
    FROM store_products sp
    JOIN stores s ON sp.store_id = s.id
    JOIN products p ON sp.product_id = p.id
    ORDER BY sp.id DESC
    LIMIT 12
''')
print('\nLatest 12 authentic live scrapes:')
for row in c.fetchall():
    print(f'  {row[0]}: {row[1][:40]} | {row[3]} {row[2]} via {row[4]}')
conn.close()
