# EPMS

## How to run

### 1. Prerequisites

- Python 3 with `venv`
- A running MongoDB instance (used for storing parsed part data)
- A C/C++ compiler and CMake (needed to build `llama_cpp_python` from source, unless dummy parsing is enabled)

### 2. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Create the `.env` file

Create a `.env` file in the project root, or set these environment variables.
The `.env` file is git-ignored:

- `mongo_url`: required MongoDB connection URI, starting with `mongodb://` or `mongodb+srv://`.
- `local_inference_url`: required HTTP(S) base URL of the LLM server unless dummy parsing is enabled. Do not include `/v1`; the client adds it.
- `inference_api_key`: required non-empty string for the local server unless dummy parsing is enabled.
- `SECRET_KEY`: required long, random value used to sign sessions and CSRF tokens.
  Keep it consistent across process restarts.
- `EPMS_COOKIE_SECURE`: set to `1` behind HTTPS so session and remember-me
  cookies are only sent over secure connections. Leave it unset for local HTTP.
- `EPMS_DUMMY_PARSING`: set to `1` to start without an LLM server. Datasheet
  parsing will return clearly labeled dummy component data.

The app loads the project-root `.env` on every process start and gives its
values precedence over stale values inherited from the shell. Configuration is
validated on startup; this does not verify that MongoDB or the LLM server is reachable.

### 4. Optional: download the LLM weights

Skip this step when `EPMS_DUMMY_PARSING` is enabled.

Download `Qwen2.5-7B-Instruct-Q3_K_M.gguf` into `epms/modules/weights/`:

```bash
curl -L -o epms/modules/weights/Qwen2.5-7B-Instruct-Q3_K_M.gguf \
  https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/Qwen2.5-7B-Instruct-Q3_K_M.gguf
```

### 5. Optional: start the LLM server

Skip this step when `EPMS_DUMMY_PARSING` is enabled.

In a separate terminal, from the project root with the virtual environment activated:

```bash
python3 -m llama_cpp.server \
  --model epms/modules/weights/Qwen2.5-7B-Instruct-Q3_K_M.gguf \
  --chat_format chatml \
  --n_gpu_layers -1 \
  --port 8080
```

Use `--n_gpu_layers 0` if you do not have a supported GPU.

### 6. Seed the database (optional)

This creates test categories, parts, users, and stock entries:

```bash
flask seed
```

Seeding replaces the SQLite tables after confirmation but does not reset MongoDB.
Existing extracted datasheets can therefore refer to different parts after seeding.
Back up both databases and reconcile or reset the MongoDB `epms.parts` collection
separately before relying on seeded part data. The existing tracked SQLite file is
potentially local data and should be handled accordingly.

### 7. Start the web app

```bash
flask run
```

`.flaskenv` already sets `FLASK_APP=epms` and debug mode. The app is then available at
<http://127.0.0.1:5000>.

### Part search cache

Part suggestions use a per-process, in-memory cache of part names and IDs. The
first search loads it from the main database; subsequent searches use the cache.
Parts added through the app are available after their transaction commits.
Run a single app process: changes made directly to the database or by another
process are not synchronized and require a restart to appear in search.

The application still accepts the original part and search URLs. New links use
`/parts/<id>`, `/parts/new`, `/parts/<id>/quantity`,
`/parts/<id>/documentation`, and `/parts/<id>/datasheet`.

Routes are grouped by feature in `epms/routes`; datasheet processing, inference,
and part search live in `epms/services`. The application factory configures the
MongoDB and inference clients for each app instance.

### Account passwords

New accounts require a 12-128 character password containing uppercase and
lowercase letters, a number, and a symbol. Registration also requires the
password to be entered twice.

### Manage administrator access

Create the account first, then run this command from the project root using the
same configuration and database as the app to grant access:

```bash
flask grant-admin user@example.com
```

To revoke access, run:

```bash
flask revoke-admin user@example.com
```

Only give server access to trusted operators: these commands manage full
administrator privileges. They do not create or delete accounts. The last
administrator can be revoked; use `grant-admin` to restore access if needed.

### Deletion

Remove a part from its detail page to delete only your stock entry; the shared
part and other users' stock remain available. On the Account page, users can
delete their own account and stock. Administrators can also delete other users
and their stock. Account deletion does not delete shared parts.
Existing users must log in again after this update; sessions are tied to the
account's password hash so a deleted user's session cannot access a new account
that reuses the same database ID.
