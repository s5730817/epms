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

Copy the template to `.env` in the project root. The real `.env` is git-ignored:

```bash
cp .env.example .env
```

Then edit `.env` as needed:

- `mongo_url`: connection string for your MongoDB instance.
- `local_inference_url`: base URL of the LLM server. Do not include `/v1`; the client adds it.
- `inference_api_key`: any non-empty string for the local server.
- `SECRET_KEY`: a long, random value used to sign sessions and CSRF tokens. Set
  this in every deployment so sessions remain valid across process restarts.
  During local development, if it is unset, EPMS generates and stores a key in
  `instance/.secret_key`.
- `EPMS_COOKIE_SECURE`: set to `1` behind HTTPS so session and remember-me
  cookies are only sent over secure connections. Leave it unset for local HTTP.
- `EPMS_DUMMY_PARSING`: set to `1` to start without an LLM server. Datasheet
  parsing will return clearly labeled dummy component data.

The app loads the project-root `.env` on every process start and gives its
values precedence over stale values inherited from the shell.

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

### 7. Start the web app

```bash
flask run
```

`.flaskenv` already sets `FLASK_APP=epms` and debug mode. The app is then available at
<http://127.0.0.1:5000>.

### Account passwords

New accounts require a 12-128 character password containing uppercase and
lowercase letters, a number, and a symbol. Registration also requires the
password to be entered twice.
