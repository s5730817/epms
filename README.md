# EPMS

## Run with Docker

Install Docker with the Compose plugin. Create or edit the project-root `.env`
using the settings described below. For the included MongoDB container, set
`mongo_url=mongodb://mongo:27017`; `localhost` inside a container refers to
that container, not the host. Set a persistent, random `SECRET_KEY`. For a
first run without an inference server, set `EPMS_DUMMY_PARSING=1`.

The inference server is not included in the image. To use one running on the
Docker host, disable dummy parsing and set `local_inference_url` to a reachable
address such as `http://host.docker.internal:8080`, and set
`inference_api_key`. The server must listen on an interface reachable from
containers, not just the host's loopback interface.

Build the image and initialize the empty SQLite database once:

```bash
docker compose build
docker compose run --rm web python -c "from epms import create_app; from epms.extensions import db; app = create_app(); app.app_context().push(); db.create_all()"
docker compose up -d
```

Open <http://127.0.0.1:5000>. The web service is bound to the host's loopback
interface; configure a reverse proxy and HTTPS before exposing it remotely.
The MongoDB service is intended for local use and has no authentication or
published host port. Use an appropriately secured MongoDB deployment for
production. The SQLite database, uploads, and MongoDB data are stored in
separate Docker volumes shared where needed by the web and worker services.
These volumes are independent of existing host databases and uploads.
`docker compose down` stops the services without deleting the data; do not use
`docker compose down -v` unless you intend to delete it.

Use the same image and volumes for administrative commands, for example:

```bash
docker compose exec web flask --app epms grant-admin user@example.com
docker compose logs -f web worker
```

Keep only one web worker/process and one datasheet worker because the search
cache is per-process and the queue uses a single-worker lock. The image omits
the local inference runtime and model weights; continue to run the inference
server separately when needed.

### Install an inference server for Docker

The following runs the existing `llama-cpp-python` server on a Windows Docker
host, using the CPU. It is separate from the Docker containers. From a
PowerShell terminal in the project root:

1. Install Python, CMake, and a C/C++ compiler. Create a virtual environment
   and install the pinned dependencies (the native package may take time to
   compile):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Download the model weights if they are not already present:

   ```powershell
   curl.exe --fail -L -o epms\modules\weights\Qwen2.5-7B-Instruct-Q3_K_M.gguf https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/Qwen2.5-7B-Instruct-Q3_K_M.gguf
   ```

3. In the project-root `.env`, set the following alongside `mongo_url` and
   `SECRET_KEY`. Replace the API key with a long, random secret:

   ```dotenv
   EPMS_DUMMY_PARSING=0
   local_inference_url=http://host.docker.internal:8080
   inference_api_key=replace-with-your-inference-api-key
   ```

4. Start the server in the PowerShell terminal. Enter the same API key when
   prompted, and leave the terminal open:

   ```powershell
   $env:API_KEY = Read-Host "Enter the inference API key"
   Remove-Item Env:CONFIG_FILE -ErrorAction SilentlyContinue
   .\.venv\Scripts\python.exe -m llama_cpp.server --model epms\modules\weights\Qwen2.5-7B-Instruct-Q3_K_M.gguf --model_alias local --chat_format chatml --n_gpu_layers 0 --host 0.0.0.0 --port 8080
   ```

   The key is visible while typed. The server listens on all host interfaces so
   Docker can reach it. Restrict port 8080 with your firewall to trusted clients;
   the API key is sent over unencrypted HTTP, so use TLS for untrusted networks.
   The regular `python run_llm.py` launcher binds to localhost by default and
   does not provide this container-accessible configuration.

5. Start or recreate the app containers after changing `.env`:

   ```powershell
   docker compose up -d
   docker compose exec -T worker python -c "from epms import create_app; from epms.services.llm_client import is_alive; app = create_app(); app.app_context().push(); ok = is_alive(); print('Inference server reachable' if ok else 'Inference server unavailable'); raise SystemExit(0 if ok else 1)"
   ```

   If the check fails, confirm that the server is running, the firewall allows
   Docker to reach port 8080, and both API keys match. For GPU setup, see the
   native instructions below; a GPU-enabled build and compatible hardware are
   required, and `--n_gpu_layers 0` must be changed to enable offloading.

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
- `EPMS_GPU_OFFLOAD`: set to `1` to run the local model on a supported GPU, or
  `0` for CPU only (the default). This setting is read by `run_llm.py`.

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
python run_llm.py
```

Set `EPMS_GPU_OFFLOAD=1` in `.env` and restart the server to offload all model
layers to the GPU. The flag requires a GPU-enabled `llama-cpp-python` build;
it cannot add GPU support to a CPU-only installation. The launcher reports an
error if GPU offloading is unavailable instead of silently using the CPU.
Unset `CONFIG_FILE` when using the launcher because it overrides its settings.

For an NVIDIA GPU on Windows, install a compatible NVIDIA driver, CUDA Toolkit,
CMake, and Visual Studio C++ build tools. Open an **x64 Native Tools Command
Prompt for Visual Studio**, activate the project's virtual environment, then
rebuild the pinned package:

```cmd
set CMAKE_GENERATOR=Ninja
set CC=cl.exe
set CXX=cl.exe
python -m pip install --no-cache-dir --force-reinstall --no-deps --no-binary llama-cpp-python -C "cmake.args=-DGGML_CUDA=ON;-DCMAKE_C_COMPILER=cl.exe;-DCMAKE_CXX_COMPILER=cl.exe" llama-cpp-python==0.3.38
```

See the [llama-cpp-python installation guide](https://github.com/abetlen/llama-cpp-python#installation-configuration)
for other GPU backends and prerequisites. Check the server startup logs and
GPU monitoring tools to confirm the model is actually offloaded. Restart your
terminal or VS Code after installing CUDA so it picks up the CUDA runtime paths.
The server must be restarted after changing the flag.

Long datasheet pages are split and retried if they exceed the model's context
limit or produce a truncated response. If parsing fails, check the inference
server logs; a connection error is distinct from an invalid model response.

### Datasheet parsing worker

Start one worker in a separate terminal, using the same environment and
database as the app:

```bash
flask datasheet-worker
```

The worker and inference server must stay running to process uploads. Uploads
are queued in SQLite and saved on disk, so they survive logout, browser reloads,
and app restarts. An interrupted job is retried when the worker restarts.
Admins can see each part's latest job status on its page. Only one job per part
can be queued or running at a time; uploads are processed in queue order. The
page highlights queued and processing jobs, updates the status automatically,
and offers a reload when processing ends.

The worker requires access to the same SQLite database and uploads directory as
the app. Failed uploads and duplicate files are removed; successful files are
retained only when "Keep the uploaded file on the server" is checked. If parsing
fails, correct the problem and upload the file again.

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
