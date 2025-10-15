.PHONY: install lint test run api seed chat

install:
pip install -e .

lint:
ruff check .
black --check .
mypy .

test:
pytest -q

run:
ace-roleplay chat

api:
uvicorn ace_roleplay.api:app --reload

seed:
ace-roleplay seed

chat:
ace-roleplay chat
