.PHONY: install test sample check serve ui

install:
	python3 -m pip install -e "./backend[dev]"
	cd frontend && npm install

test:
	cd backend && python3 -m pytest -q
	cd frontend && npm test

sample:
	cd backend && python3 -m situation_room generate-sample && python3 -m situation_room ingest --sample

check:
	cd backend && python3 -m situation_room check

serve:
	cd backend && python3 -m situation_room serve

ui:
	cd frontend && npm run dev
