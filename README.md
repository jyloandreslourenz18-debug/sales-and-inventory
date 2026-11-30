# Stockwise Inventory and Sales Management

A Flask application for a small retail business. Python handles validation, calculations, database queries, and stock processing; MySQL stores the catalog, inventory movement history, sales, and sale-item price snapshots.

## Architecture

- `app.py` creates the Flask app and registers the page blueprints.
- `routes/` handles HTTP requests and renders templates.
- `services/` contains authentication, product, inventory, sales, and reporting rules.
- `database.py` opens MySQL connections and ensures cursors/connections are closed. Failed operations are rolled back.
- `templates/` contains the responsive dashboard and module pages.
- `static/` contains page styling and small browser-side form helpers. JavaScript improves the sales review but does not calculate the saved transaction amount.
- `database/inventory_sales_db.sql` creates the relational schema and inserts fictional sample products.

## Database relationships

- One product can appear in many `sale_items`; its product record is archived rather than deleted.
- One sale has many `sale_items`. Each line stores quantity, the original unit price, and its subtotal. The sale also records the amount received and change due for its receipt.
- One product has many `stock_movements`. Sales movements reference the related sale and stock changes are committed with the sale.
- All tables use InnoDB. Foreign keys preserve transaction history and prevent accidental deletion of referenced records.

## Setup on Windows with XAMPP

1. Install Python 3.10+ and XAMPP. In the XAMPP Control Panel, start **MySQL** (Apache is not needed).
2. Open `http://localhost/phpmyadmin`, select **Import**, choose `database/inventory_sales_db.sql`, and run the import. This creates `inventory_sales_db`; new databases start with an empty product catalog. Re-importing safely adds the brand, amount-received, and change fields to existing databases without erasing products or sales. Older sales are backfilled with the sale total as the amount received and zero change.
3. In the project folder, create a local `.env` file based on `.env.example`. The project already ignores `.env`; keep the real password and secret key there, not in source control. For the standard XAMPP root account, set `DB_USER=root`, `DB_PASSWORD=` (empty) unless you configured a password.
4. Open a terminal in the project folder and create/activate a virtual environment:

   ```powershell
   py -m venv venv
   .\venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

5. Create an administrator account (the password is hashed; there is no default login). If you are updating an existing database, re-import the SQL file to add the `users` table; the script does not reset existing product or sales data.

   ```powershell
   .\venv\Scripts\flask.exe --app app create-admin
   ```

   Enter a username and a password of at least 10 characters when prompted. To run this against the active environment's Flask executable instead, use `python -m flask --app app create-admin`. Use a stronger password than the requested demo password outside local testing.

6. Run the application:

   ```powershell
   python app.py
   ```

7. Open `http://127.0.0.1:5000` and sign in with the admin account. Verify database connectivity at `http://127.0.0.1:5000/api/health`.

If MySQL uses a different host, port, account, or password, update the corresponding `DB_*` values in `.env`. Never use Flask debug mode on a public or production server.

## Main functions

- **Overview:** live product, stock, low-stock, daily/monthly sales totals, recent sales, and restock alerts.
- **Admin sign-in:** admin-only access, hashed passwords, CSRF-protected forms, and sign out. Create admins from the Flask CLI; public account registration is disabled.
- **Products:** add, search, edit, and archive products. Choose Black, Black Elite, or Mamba (Other is available for existing or miscellaneous items) and enter a category such as Disposable Pods or Battery. Existing products are labeled Other until updated. New products receive a unique `PROD-000001`-style code automatically; existing product codes are preserved. The database `product_id` remains an internal key for sales and inventory relationships. Names, prices, and stock are validated by Python and database constraints.
- **Inventory:** filter active stock, view current quantities and the fixed low-stock threshold (10 units), restock, and review movements.
- **Sales:** add multiple lines, review calculated subtotals, and submit. The server reloads locked product rows, checks current stock, calculates totals from database prices, stores sale and items, decrements stock, and writes movements in one transaction. Failure rolls back the full operation.
- **Sales history:** search transaction IDs, filter by dates, open and print the saved receipt.
- **Reports:** current inventory, low-stock, date-range daily sales, and monthly sales with totals, transaction counts, and best sellers.

## Testing checklist

Add representative products through the product page, then inspect both the UI and MySQL tables (`products`, `sales`, `sale_items`, `stock_movements`). The listed checks below were executed against the configured MySQL database. Temporary integration-test products and transactions were removed afterward.

| Test | Expected result | Actual result |
|---|---|---|
| Add a product with a new code and valid fields | Product is saved and appears in product and inventory lists | Passed: product saved and read back; low-stock inventory query returned the test item |
| Add another product using the same code | Form reports a duplicate code; no second product is created | Passed: duplicate rejected |
| Submit a negative or invalid price | Validation rejects the value; product is not saved | Passed: negative price rejected |
| Set stock to 10 or fewer units | Inventory and dashboard identify the stock alert; stock above 10 remains available | Verified by the focused low-stock threshold tests; MySQL integration was not rerun |
| Sell a valid quantity | Sale, sale items, and movement records are saved; stock decreases by the sold quantity | Passed: database sale and movement records saved; stock deduction verified |
| Sell more than available stock | Sale is rejected and stock remains unchanged | Passed: rejection left stock and transaction count unchanged |
| Sell multiple different products | Each line and total equal quantity × saved unit price | Passed: two-line transaction total matched PHP 17.00 |
| Change a product's price after a sale | Existing receipt retains its original line price | Passed: receipt retained saved sale-time price |
| Force a failure during a sale transaction | Sale, items, movements, and stock updates all roll back | Passed: injected write error triggered transaction rollback in unit test; no live schema fault was induced |
| Compare daily/monthly report totals with saved sales | Counts and sums match completed transactions in the selected period | Passed: both report totals increased by the test sale amount |
| Refresh after saving a product or sale | Saved records remain present in MySQL and in the application | Passed: committed transaction loaded on a subsequent receipt request; browser reload not automated |

Automated validation also passed 10 unit tests, including admin-only access, valid/invalid login, CSRF checks, logout, and open-redirect rejection. A temporary admin account was authenticated against MySQL and removed after testing; no default admin credentials were left in the database. All templates and the CLI account-creation prompt were checked. The local database received additive `stock_movements` and `users` tables without deleting or resetting existing product or sales data.

`/api/health` returns the configured database name only when a MySQL connection can be established. For full behavioral verification, run the cases above against a disposable local database before the project demonstration.
