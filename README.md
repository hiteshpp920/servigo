# ServiGo

**Live demo:** https://servigo-7d7a.onrender.com

A local services marketplace built with Flask and MySQL. Customers find and book nearby professionals (electricians, plumbers, cleaners) and online freelancers (web developers, app developers, designers). Providers list their own services with price ranges, and an admin verifies providers.

## Features

- **Customers:** browse providers by category, book on-site or online, track bookings, leave reviews after a job is completed
- **Providers:** manage their profile, add their own services with a min and max price, accept and complete bookings
- **Admin:** verify or unverify providers, block or unblock them, delete a provider and all linked data
- **Custom categories:** providers can type their own category if it is not in the list
- **Security:** passwords are hashed, secrets live in `.env`, Aadhaar/PAN numbers are encrypted at rest (Fernet) and only the admin sees them decrypted, database errors are never shown to users

## Tech stack

Python, Flask, Jinja2, MySQL (mysql-connector-python), python-dotenv, cryptography, HTML/CSS/JavaScript

## Setup

1. Clone the repository and open the folder.
2. Create a virtual environment and install the dependencies:

   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Create a MySQL database named `servigo_db` and create the tables (`users`, `providers`, `provider_services`, `bookings`, `reviews`). See `schema.sql` if it is included.
4. Copy `.env.example` to `.env` and fill in your values. Generate the encryption key with:

   ```
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Keep a backup of `ID_ENCRYPTION_KEY`. If it is lost, the stored IDs cannot be decrypted.
5. Run the app:

   ```
   python app.py
   ```

   Open http://127.0.0.1:5000

## Creating an admin

Register a normal account, then promote it in MySQL:

```sql
UPDATE users SET role = 'admin' WHERE email = 'you@example.com';
```

Log out and log in again for the role change to apply.

## Roles

| Role | What they can do |
|------|------------------|
| Customer | Browse, book, review |
| Provider | Manage own profile, services and bookings |
| Admin | Verify, block and delete providers |