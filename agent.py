import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import requests
from bs4 import BeautifulSoup
import paho.mqtt.client as mqtt

# Configuration

OLLAMA_URL = "http://127.0.0.1:11434"
EMBED_MODEL = "nomic-embed-text"
CODING_MODEL = "ollama_chat/qwen2.5-coder:3b"

DATABASE = Path("knowledge.json")
CONTEXT = Path("rag_context.md")

CHUNK_SIZE = 1200
TOP_K = 3
MAX_ATTEMPTS = 3

MQTT_BROKER = "192.168.232.253"
MQTT_PORT = 1883
MQTT_TOPICS = [
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons"
]

DOCUMENTATION = [
    # Python documentation
    "https://docs.python.org/3.12/tutorial/controlflow.html",
    "https://docs.python.org/3.12/tutorial/datastructures.html",
    "https://docs.python.org/3.12/tutorial/errors.html",
    "https://docs.python.org/3.12/library/json.html",

    # MQTT communication using Python
    "https://eclipse.dev/paho/files/paho.mqtt.python/html/index.html",

    # Flask web application development
    "https://flask.palletsprojects.com/en/stable/quickstart/",
    "https://flask.palletsprojects.com/en/stable/testing/",

    # Concurrent execution and thread safety
    "https://docs.python.org/3.12/library/threading.html",
    "https://docs.python.org/3.12/library/queue.html",
    "https://docs.python.org/3.12/library/concurrent.futures.html",

    # Real-time web-based visualization
    "https://www.chartjs.org/docs/latest/",
    "https://flask-socketio.readthedocs.io/en/latest/",

    # Automated software testing
    "https://docs.pytest.org/en/stable/how-to/assert.html",
    "https://docs.pytest.org/en/stable/how-to/fixtures.html"
]


os.chdir(Path(__file__).resolve().parent)
os.environ["OLLAMA_API_BASE"] = OLLAMA_URL


# Generate embeddings using Ollama

def embed(texts):
    response = requests.post(
        OLLAMA_URL + "/api/embed",
        json={
            "model": EMBED_MODEL,
            "input": texts
        },
        timeout=300
    )

    response.raise_for_status()

    return response.json()["embeddings"]


# Download and index documentation

def build_knowledge():

    records = []

    for url in DOCUMENTATION:

        print("Downloading:", url)

        response = requests.get(url, timeout=60)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        for tag in soup.select(
            "script, style, nav, header, footer"
        ):
            tag.decompose()

        main = soup.find("main") or soup.body
        text = main.get_text(" ", strip=True)

        chunks = [
            text[i:i + CHUNK_SIZE]
            for i in range(0, len(text), CHUNK_SIZE - 200)
        ]

        for start in range(0, len(chunks), 16):

            batch = chunks[start:start + 16]

            vectors = embed([
                "search_document: " + chunk
                for chunk in batch
            ])

            for chunk, vector in zip(batch, vectors):

                records.append({
                    "source": url,
                    "text": chunk,
                    "embedding": vector
                })

    DATABASE.write_text(
        json.dumps(records),
        encoding="utf-8"
    )

    print("Indexed chunks:", len(records))


# Retrieve relevant documentation

def retrieve(task):

    records = json.loads(
        DATABASE.read_text(encoding="utf-8")
    )

    query = np.array(
        embed(["search_query: " + task])[0]
    )

    vectors = np.array([
        record["embedding"]
        for record in records
    ])

    scores = (vectors @ query) / (
        np.linalg.norm(vectors, axis=1)
        * np.linalg.norm(query)
        + 1e-12
    )

    indexes = np.argsort(scores)[-TOP_K:][::-1]

    sections = [
        "# Retrieved Technical Documentation"
    ]

    for index in indexes:

        record = records[index]

        print("Retrieved:", record["source"])

        sections.append(
            "Source: " + record["source"]
            + "\n\n" + record["text"]
        )

    CONTEXT.write_text(
        "\n\n---\n\n".join(sections),
        encoding="utf-8"
    )


# MQTT client setup

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Connected to MQTT Broker")
        for topic in MQTT_TOPICS:
            client.subscribe(topic)
    else:
        print("Failed to connect, return code:", rc)

def on_message(client, userdata, msg):
    print(f"Received message on topic {msg.topic}: {msg.payload.decode()}")

mqtt_client = mqtt.Client()
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message





# Execute a shell command

def run(command):
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            check=False
        )
        output = result.stdout + result.stderr
        if output:
            print(output)
        return result.returncode, output

    except FileNotFoundError as error:
        message = f"Command not found: {error}"
        print(message)
        return 1, message


# Validate the generated IoT project

def test_project():

    # Allow the first application build.
    if not Path("app.py").is_file():
        message = "Initial IoT application build: no app.py yet."
        print(message)
        return 0, message

    required_files = [
        "app.py",
        "mqtt_service.py",
        "sensor_store.py",
        "templates/index.html",
        "static/js/dashboard.js",
        "tests/test_app.py",
        "tests/test_mqtt.py",
        "requirements.txt"
    ]

    missing = [
        name for name in required_files
        if not Path(name).is_file()
    ]

    if missing:
        message = "Missing required files: " + ", ".join(missing)
        print(message)
        return 1, message

    python_files = [
        name for name in required_files
        if name.endswith(".py")
    ]

    code, output = run([
        sys.executable,
        "-m",
        "py_compile",
        *python_files
    ])

    if code != 0:
        return code, output

    code, output = run([
        sys.executable,
        "-m",
        "pytest",
        "-q"
    ])

    if code != 0:
        return code, output

    return run([
        sys.executable,
        "-c",
        "from app import app; "
        "assert app.test_client().get('/').status_code == 200"
    ])


# Invoke Aider to generate the IoT application

def generate_code(task):

    for directory in ("templates", "static/js", "tests"):
        Path(directory).mkdir(parents=True, exist_ok=True)

    command = [
        "aider",
        "--model", CODING_MODEL,
        "--edit-format", "whole",
        "--map-tokens", "0",
        "--no-analytics",
        "--no-auto-commits",
        "--no-dirty-commits",
        "--yes-always"
    ]

    # Read only files that already exist.
    for filename in (
        "rag_context.md",
        "mqtt_service.py",
        "sensor_store.py",
        "tests/test_app.py",
        "tests/test_mqtt.py"
    ):
        if Path(filename).is_file():
            command.extend(["--read", filename])

    command.extend([
        "--message", task,
        "app.py",
        "mqtt_service.py",
        "sensor_store.py",
        "templates/index.html",
        "static/js/dashboard.js",
        "tests/test_app.py",
        "tests/test_mqtt.py",
        "requirements.txt"
    ])

    try:
        result = subprocess.run(command, check=False)
        return result.returncode
    except FileNotFoundError:
        print("Aider executable was not found.")
        return 1







# Main agent workflow

def main():

    if "--index" in sys.argv:

        build_knowledge()
        return

    code, status = run([
        "git", "status", "--porcelain"
    ])

    if code != 0 or status.strip():

        print("Start with a clean Git working tree.")
        return

    if not DATABASE.exists():

        build_knowledge()

    print("\nChecking existing project...")

    code, output = test_project()

    if code != 0:

        print("Fix existing errors before starting.")
        return

    task = input("\nEnter development task: ")

    if not task.strip():
        return

    print("\nRetrieving documentation...")

    retrieve(task)

    prompt = (
        task
        + "\nUse the retrieved documentation as reference."
        + "\nPreserve existing functionality."
        + "\nDo not modify the existing tests."
        + "\n\nMQTT Configuration:\n"
        + f"Broker: {MQTT_BROKER}\n"
        + f"Port: {MQTT_PORT}\n"
        + f"Topics: {', '.join(MQTT_TOPICS)}"
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):

        print(f"\nAttempt {attempt}/{MAX_ATTEMPTS}")

        code = generate_code(prompt)

        if code != 0:

            print("Aider execution failed.")
            return

        code, output = test_project()

        if code == 0:

            print("\nAll automated checks passed.")
            break

        prompt = (
            task
            + "\nCorrect the following errors:\n"
            + output[-4000:]
            + "\nDo not modify the existing tests."
            + "\n\nMQTT Configuration:\n"
            + f"Broker: {MQTT_BROKER}\n"
            + f"Port: {MQTT_PORT}\n"
            + f"Topics: {', '.join(MQTT_TOPICS)}"
        )

    else:

        print("Maximum correction attempts reached.")
        print("Changes were not pushed to GitHub.")
        return


    # Check Git remote
    code, remote_url = run([
        "git", "remote", "get-url", "origin"
    ])

    if code != 0 or not remote_url.strip():
        print("No Git remote 'origin' configured.")
        print("Changes remain local.")
        return

    files = [
        "app.py",
        "mqtt_service.py",
        "sensor_store.py",
        "templates/index.html",
        "static/js/dashboard.js",
        "tests/test_app.py",
        "tests/test_mqtt.py",
        "requirements.txt"
    ]

    missing = [
        filename for filename in files
        if not Path(filename).is_file()
    ]

    if missing:
        print("Missing application files:", missing)
        return

    code, output = run(["git", "add", *files])

    if code != 0:
        print("Git add failed.")
        return

    print("\nReviewing staged changes...")
    run(["git", "--no-pager", "diff", "--cached"])
    run(["git", "status", "--short"])

    answer = input(
        "\nCommit and push changes to GitHub? (y/n): "
    )

    if answer.strip().lower() != "y":
        run(["git", "reset"])
        print("Changes remain local.")
        return

    code, branch = run([
        "git", "branch", "--show-current"
    ])

    if code != 0 or not branch.strip():
        print("Unable to determine Git branch.")
        return

    commands = [
        ["git", "commit", "-m", "RAG IoT agent: " + task],
        ["git", "push", "origin", branch.strip()]
    ]

    for command in commands:
        code, output = run(command)

        if code != 0:
            print("Git operation failed.")
            return

    print("Code pushed successfully.")
    print("Jenkins will detect the repository update.")


if __name__ == "__main__":

    main()
